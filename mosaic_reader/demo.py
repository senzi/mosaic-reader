import numpy as np


def simulate(green, rng, count):
    ids = rng.choice(green.shape[1] - 18, (count, 10), replace=False)
    original = np.full((count * 39 + 36 + (-count * 39) % 6, 330), 242, dtype=np.uint8)
    lines = []
    for i, row in enumerate(ids):
        x, y = int(rng.integers(16, 22)), 18 + 39 * i
        lines.append([x, y, 10, 242])
        for j, h in enumerate(row):
            u = x + int(28.5 * j)
            view = original[y : y + 28, u : u + 29]
            np.minimum(view, green[j % 2, h], out=view)
    # Every tile gets an independent 3x3 sample inside its 6x6 neighborhood.
    a = np.pad(original, 1, mode="edge")
    patches = np.lib.stride_tricks.sliding_window_view(a, (3, 3)).mean((-2, -1))
    yy, xx = np.mgrid[0 : original.shape[0] : 6, 0 : original.shape[1] : 6]
    dy, dx = rng.integers(0, 6, (2, *yy.shape))
    masked = (
        np.rint(patches[yy + dy, xx + dx]).astype("uint8").repeat(6, 0).repeat(6, 1)
    )
    return original, masked, lines, ids.ravel()
