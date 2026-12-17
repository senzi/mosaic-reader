import numpy as np


def simulate(green, rng, count, pool=None):
    ids = rng.choice(
        green.shape[1] - 18 if pool is None else pool, (count, 10), replace=False
    )
    original = np.full((count * 39 + 36 + (-count * 39) % 6, 330), 242, dtype=np.uint8)
    lines = []
    for i, row in enumerate(ids):
        x, y = int(rng.integers(16, 22)), 18 + 39 * i
        lines.append([x, y, 10, 242])
        for j, h in enumerate(row):
            u = x + int(28.5 * j)
            view = original[y : y + 28, u : u + 29]
            np.minimum(view, green[(j % 2) * (len(green) // 2), h], out=view)
    # Every tile gets an independent 3x3 sample inside its 6x6 neighborhood.
    a = np.pad(original, 1, mode="edge")
    patches = np.lib.stride_tricks.sliding_window_view(a, (3, 3)).mean((-2, -1))
    yy, xx = np.mgrid[0 : original.shape[0] : 6, 0 : original.shape[1] : 6]
    dy, dx = rng.integers(0, 6, (2, *yy.shape))
    masked = (
        np.rint(patches[yy + dy, xx + dx]).astype("uint8").repeat(6, 0).repeat(6, 1)
    )
    return original, masked, lines, ids.ravel()


def simulate_mixed(chars, green, widths, rng):
    if len(green) != 4:
        raise ValueError("Mixed demo requires v2 cache")
    words = ["春日A38号", "天晴B7山谷", "山河K92。"]
    rows = []
    image = np.full((156, 216), 242, dtype=np.uint8)
    for j, word in enumerate(words):
        x, y = 18, 18 + j * 39
        for ch in word:
            h = chars.index(ch)
            q = int(x * 4 + 0.5)
            target = image[y : y + 28, q // 4 : q // 4 + 29]
            np.minimum(target, green[q % 4, h], out=target)
            x += widths[h]
        rows.append([18, y, round((x - 18) / 28.5), 242, x - 18])
    patches = np.lib.stride_tricks.sliding_window_view(
        np.pad(image, 1, mode="edge"), (3, 3)
    ).mean((-1, -2))
    out = np.zeros_like(image)
    for y in np.rint(np.arange(0, image.shape[0], 5.91)).astype(int):
        for x in np.rint(np.arange(0, image.shape[1], 5.94)).astype(int):
            dy, dx = rng.integers(6, size=2)
            out[y : y + 6, x : x + 6] = round(
                patches[min(y + dy, len(image) - 1), min(x + dx, image.shape[1] - 1)]
            )
    return out, rows, words
