"""Evidence for an agent: locate glyphs and compare text on identical tiles."""

import numpy as np
from .geometry import samples
from .mixed import contribution
from .model import score


def window(image, phase, y, bg, left, right, sd, bank):
    a, xx, yy = samples(image, phase)
    ix = (xx >= left) & (xx < right)
    iy = (yy - y >= -6) & (yy - y <= 28)
    if not ix.any() or not iy.any():
        raise ValueError("No tiles in comparison window")
    observed = np.maximum(0, 1 - a[iy][:, ix].T / bg)

    def loss(positions):
        ink = contribution(bank, xx[ix], yy[iy] - y, positions)
        err = (ink / (9 * 242) - observed[:, :, None, None]) / sd
        return float(-np.log(0.0005 + np.exp(-0.5 * err**2).mean((2, 3))).sum())

    return loss


def verify(
    image, phase, line, sd, bank, chars, widths, texts, span=None, radius=1, space=None
):
    x, y, n, bg, slack = line
    left, right = span or (x, x + n * 28.5 + slack)
    if not 0 <= left < right <= image.shape[1]:
        raise ValueError("Expected --span LEFT RIGHT inside image")
    lookup = {c: h for h, c in enumerate(chars)}
    loss = window(image, phase, y, bg, left - 6, right + 2, sd, bank)
    results = []
    for text in dict.fromkeys([*texts, ""]):
        missing = set(text) - lookup.keys()
        if missing:
            raise ValueError(f"Unsupported characters: {sorted(missing)}")
        trials = []
        for dx in np.arange(-radius, radius + 0.01, 0.25):
            pos = left + dx
            glyphs = []
            for c in text:
                h = lookup[c]
                glyphs.append((pos, h))
                pos += space if c == " " and space is not None else widths[h]
            if text and (pos > right + 3 or left + dx < 0):
                continue
            trials.append((loss(glyphs), abs(dx), float(dx), pos))
        if not trials:
            results.append(dict(text=text, status="overflow"))
            continue
        cost, _, shift, end = min(trials)
        results.append(
            dict(text=text, loss=round(cost, 4), dx=shift, end=round(float(end), 3))
        )
    results.sort(key=lambda row: row.get("loss", np.inf))
    for row in results:
        if "loss" in row:
            row["delta"] = round(row["loss"] - results[0]["loss"], 4)
    return dict(span=[left, right], hypotheses=results)


def anchors(image, phase, line, sd, bank, chars, step, limit):
    x, y, n, bg, slack = line
    end = x + n * 28.5 + slack
    points = np.arange(max(0, x - 2), min(image.shape[1] - 27, end - 21), step)
    hits = []
    for k in range(0, len(points), 64):
        chunk = points[k : k + 64]
        scores = score(image, [[u, y, 1, bg] for u in chunk], bank, sd, phase)
        for u, row in zip(chunk, scores):
            ids = np.argpartition(row, 4)[:4]
            ids = ids[row[ids].argsort()]
            if chars[ids[0]].isspace():
                continue
            gap = float(row[ids[1]] - row[ids[0]])
            hits.append(
                dict(
                    x=float(u),
                    char=chars[ids[0]],
                    gap=round(gap, 3),
                    candidates=[
                        [chars[h], round(float(row[h] - row[ids[0]]), 3)] for h in ids
                    ],
                )
            )
    # Reward neighbouring full-width matches at a consistent origin.
    by_x = {hit["x"]: hit for hit in hits}
    for hit in hits:
        neighbours = []
        for direction in (-1, 1):
            for k in (1, 2):
                expected = hit["x"] + direction * k * 28.5
                candidates = [by_x.get(expected + dx) for dx in (0, -0.5, 0.5)]
                other = max(
                    (p for p in candidates if p), key=lambda p: p["gap"], default=None
                )
                if other is None or other["gap"] < 2:
                    break
                neighbours.append((other["x"], other["char"]))
        hit["support"] = sorted(neighbours)
    chosen = []
    for hit in sorted(hits, key=lambda h: -(h["gap"] + len(h["support"]))):
        if all(abs(hit["x"] - other["x"]) >= 12 for other in chosen):
            chosen.append(hit)
            if len(chosen) >= limit:
                break
    return sorted(chosen, key=lambda h: h["x"])


def tail(image, phase, line, bank, chars, sd):
    if len(bank) != 4:
        return
    x = line["slots"][-1]["x"]
    loss = window(image, phase, line["y"], line["background"], x - 6, x + 30, sd, bank)
    path = [
        (slot["x"], chars.index(t)) for slot, t in zip(line["slots"], line["visual"])
    ]
    delta = loss(path[:-1]) - loss(path)
    line["tail_blank_delta"] = round(delta, 3)
    if delta <= 0:
        line["trim_suggestion"] = line["visual"][:-1]
