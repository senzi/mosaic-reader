"""Beam search with fractional font advances and shared observations."""

import numpy as np
from numba import njit
from .geometry import samples


@njit(cache=True)
def extend(bank, starts, ys, kernel, prior, stops):
    # Only settle columns which cannot receive ink from the next glyph.
    out = np.zeros(len(bank))
    for h in range(len(bank)):
        total = 0.0
        for i in range(stops[h]):
            x = starts[i] + 9
            for j in range(len(ys)):
                y = ys[j] + 9
                likelihood = 0.0
                for v in range(6):
                    for u in range(6):
                        idx = prior[i, j, v, u]
                        if 3 <= x <= 38:
                            idx += int(bank[h, y + v, x + u])
                        likelihood += kernel[i, j, min(3960, idx)]
                total -= np.log(0.0005 + likelihood / 36)
        out[h] = total
    return out


def raster(x):
    return int(np.floor(x * 4 + 0.5))


def contribution(bank, xx, yy, positions):
    ink = np.zeros((len(xx), len(yy), 6, 6), dtype=np.int32)
    for x, h in positions:
        q = raster(x)
        for i, d in enumerate(xx - q // 4):
            if -6 <= d <= 29:
                for j, y in enumerate(yy):
                    ink[i, j] += bank[q % 4, h, y + 9 : y + 15, d + 9 : d + 15]
    return ink


def search(
    image,
    phase,
    y,
    bg,
    origins,
    end,
    chars,
    bank,
    widths,
    sd,
    beam,
    probe=False,
    bounds=None,
):
    if len(bank) != 4 or np.all(widths == 28.5):
        raise ValueError(
            "Mixed search requires a v2 cache. Run build with a fresh cache."
        )
    a, xx, yy = samples(image, phase)
    lo, hi = bounds or (int(min(origins)) - 6, end + 3)
    ix = (xx >= lo) & (xx <= hi)
    iy = (yy - y >= -6) & (yy - y <= 28)
    xx = xx[ix]
    yy = yy[iy] - y
    obs = np.maximum(0, 1 - a[iy][:, ix].T / bg)
    kernel = np.exp(
        -0.5 * ((np.arange(3961) / (9 * 242) - obs[:, :, None]) / sd) ** 2
    ).astype("f")
    # Subtract an observation-only reference when comparing prefixes of
    # different pixel lengths. It cancels on completed paths.
    ref = np.r_[0, np.cumsum(np.where(obs > 2 * sd, 3.9, 0.55).sum(1))]
    states = [(0.0, 0.0, float(x), []) for x in origins]
    complete = []
    while states:
        pending = []
        for _, loss, x, path in states:
            q = raster(x)
            start = np.searchsorted(xx, q // 4 - 6) if path else 0
            ends = x + widths
            finished = np.abs(ends - end) <= 3.0
            stops = np.searchsorted(xx, np.floor(ends + 0.125) - 6)
            stops[finished] = len(xx)
            valid = (ends <= end + 3) & (finished | (ends <= end - 5))
            if not valid.any():
                continue
            stop = stops[valid].max()
            region = xx[start:stop]
            prior = contribution(bank, region, yy, path[-2:])
            costs = extend(
                bank[q % 4],
                region - q // 4,
                yy,
                kernel[start:stop],
                prior,
                np.clip(stops - start, 0, len(region)),
            )
            costs += loss
            priority = costs - ref[stops]
            priority[~valid] = np.inf
            for h in np.argsort(priority)[: beam * 3]:
                if not valid[h]:
                    break
                seq = path + [(x, int(h))]
                if finished[h]:
                    complete.append((float(costs[h]), seq))
                else:
                    pending.append((priority[h], costs[h], ends[h], seq))
        states = []
        counts = {}
        for item in sorted(pending):
            key = raster(item[2])
            if counts.get(key, 0) >= 2:
                continue
            states.append(item)
            counts[key] = counts.get(key, 0) + 1
            if len(states) >= beam:
                break
        if complete and states and states[0][0] > min(complete)[0] - ref[-1] + 20:
            break
    if not complete:
        return None
    complete.sort()
    loss, path = complete[0]
    # Re-evaluate substitutions of equal advance with their neighbours fixed.
    ranks = []
    probes = {}
    for k, (x, h) in enumerate(path):
        q = raster(x)
        mask = (xx >= q // 4 - 6) & (xx <= q // 4 + 29)
        ids = np.flatnonzero(widths == widths[h])
        prior = contribution(
            bank, xx[mask], yy, path[max(0, k - 2) : k] + path[k + 1 : k + 3]
        )
        subset = bank[q % 4] if len(ids) > 1000 else bank[q % 4, ids]
        costs = extend(
            subset,
            xx[mask] - q // 4,
            yy,
            kernel[mask],
            prior,
            np.full(len(subset), mask.sum()),
        )
        if len(ids) > 1000:
            costs = costs[ids]
        order = costs.argsort()
        minimum = costs.min()
        ranks.append([(chars[ids[j]], float(costs[j] - minimum)) for j in order])
        if probe and any(t in chars[-18:] for t, d in ranks[-1][:3]):
            opts = []
            area = (xx >= q // 4 - 8) & (xx <= q // 4 + 31)
            others = contribution(
                bank, xx[area], yy, path[max(0, k - 3) : k] + path[k + 1 : k + 4]
            )

            def local(z, indices):
                return extend(
                    bank[z % 4, indices],
                    xx[area] - z // 4,
                    yy,
                    kernel[area],
                    others,
                    np.full(len(indices), area.sum()),
                )

            base = local(q, [h])[0]
            for shift in range(-8, 9, 2):
                scores = local(q + shift, np.arange(len(chars) - 18, len(chars)))
                opts.extend(
                    (round(float(cost - base), 3), t, shift / 4)
                    for t, cost in zip(chars[-18:], scores)
                )
            probes[k] = [dict(char=t, dx=dx, delta=d) for d, t, dx in sorted(opts)[:10]]
    return (
        path,
        loss,
        ranks,
        probes,
        [
            dict(text="".join(chars[h] for x, h in seq), delta=round(v - loss, 3))
            for v, seq in complete[:8]
        ],
    )
