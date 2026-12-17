"""Shortlist reranking with shared boundary tiles and exact chain minimization."""

import numpy as np
from numba import njit
from .geometry import samples, grid
from .model import score


@njit(cache=True)
def pair_cost(left, right, kernels):
    dst = np.empty((len(left), len(right)))
    for i in range(len(left)):
        for j in range(len(right)):
            loss = 0.0
            for t in range(len(kernels)):
                val = 0.0
                for k in range(36):
                    val += kernels[t, left[i, t, k] + right[j, t, k]]
                loss -= np.log(0.0005 + val / 36)
            dst[i, j] = loss
    return dst


def solve(unary, pairs):
    # Min-marginals: best whole-line cost conditional on each character.
    f = [unary[0]]
    back = []
    for edge, u in zip(pairs, unary[1:]):
        m = f[-1][:, None] + edge
        back.append(m.argmin(0))
        f.append(u + m.min(0))
    path = [f[-1].argmin()]
    suffix = np.zeros_like(f[-1])
    costs = [f[-1]]
    for j in reversed(range(len(pairs))):
        path.append(back[j][path[-1]])
        suffix = (pairs[j] + (unary[j + 1] + suffix)[None, :]).min(1)
        costs.append(f[j] + suffix)
    return path[::-1], costs[::-1]


def joint(
    image, xs, y, bg, bank, chars, sd=0.009, width=48, phase=None, bounds=None, extra=""
):
    ph = grid(image) if phase is None else phase
    a, xx0, yy0 = samples(image, ph)
    e = score(image, [[x, y, 1, bg] for x in xs], bank, sd, ph)
    # Narrow marks cannot occupy a full CJK slot. Score them in mixed
    # search or via an explicit include, not as full-width punctuation.
    narrow = [
        h for h, c in enumerate(chars) if c.isascii() and not c.isalnum() and c != "@"
    ]
    e[:, narrow] = np.inf
    forced = [chars.index(c) for c in extra if c in chars and c != " "]
    ids = [
        np.unique(
            [*row.argsort()[:width], *range(len(chars) - 18, len(chars)), *forced]
        )
        for row in e
    ]
    unary = [np.zeros(len(h)) for h in ids]
    pairs = [np.zeros((len(h), len(g))) for h, g in zip(ids, ids[1:])]
    xx = np.asarray(xs, dtype=int)
    lo, hi = bounds or (xx[0] - 6, xx[-1] + 29)
    v = yy0 - y
    js = np.where((v >= -6) & (v <= 28))[0]
    for i, u in enumerate(xx0):
        if not lo <= u <= hi:
            continue
        active = np.where((u - xx >= -6) & (u - xx <= 29))[0]
        z = np.maximum(0, 1 - a[js, i] / bg)
        kernels = np.exp(
            -0.5 * ((np.arange(3961) / (9 * 242) - z[:, None]) / sd) ** 2
        ).astype("f")
        if not len(active):
            unary[0] -= np.log(0.0005 + kernels[:, 0]).sum()
            continue

        def tiles(k):
            x = u - xx[k] + 9
            mode = int(xs[k] % 1 * len(bank))
            return np.stack(
                [
                    bank[mode, ids[k], j + 9 : j + 15, x : x + 6].reshape(
                        len(ids[k]), 36
                    )
                    for j in v[js]
                ],
                axis=1,
            )

        k = active[0]
        left = tiles(k)
        if len(active) == 1:
            likelihood = kernels[np.arange(len(js))[None, :, None], left].mean(2)
            unary[k] -= np.log(0.0005 + likelihood).sum(1)
        else:
            pairs[k] += pair_cost(left, tiles(k + 1), kernels)
    path, values = solve(unary, pairs)
    ranks = [
        [(chars[h[t]], float(row[t] - row.min())) for t in row.argsort()]
        for row, h in zip(values, ids)
    ]
    return (
        "".join(chars[h[t]] for h, t in zip(ids, path)),
        float(values[0].min()),
        ranks,
        e,
    )
