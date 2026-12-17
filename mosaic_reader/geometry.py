import math
import numpy as np
from PIL import Image


def grid(im):
    def phase(a):
        return int((np.argmax([np.abs(a[j::6]).mean() for j in range(6)]) + 1) % 6)

    return phase(np.diff(im, axis=1).T), phase(np.diff(im, axis=0))


def cells(im, phase):
    x, y = phase
    h, w = (im.shape[0] - y) // 6, (im.shape[1] - x) // 6
    return (
        im[y : y + 6 * h, x : x + 6 * w]
        .reshape(h, 6, w, 6)[:, 1:5, :, 1:5]
        .mean((1, 3))
    )


def detect(file):
    """Seed layout for full width Chinese text, light mode, current scale."""
    from scipy.ndimage import label, find_objects

    r, g, b = np.asarray(Image.open(file).convert("RGB"), dtype="i").transpose(2, 0, 1)
    boxes = []
    for mask, bg in [
        ((g > 210) & (g - r > 49) & (g - b > 43), 242),
        ((g >= 229) & (g <= 244) & (abs(r - g) < 5) & (abs(b - g) < 8), 238),
    ]:
        for sy, sx in find_objects(label(mask)[0]):
            h = sy.stop - sy.start
            if sx.stop - sx.start < 60 or h < 58:
                continue
            cols = np.where(mask[sy, sx].sum(0) > 0.50 * h)[0]
            if not len(cols):
                continue
            left = sx.start + int(cols[0])
            width = int(cols[-1] - cols[0]) + 1
            count = round((h - 63) / 39) + 1
            if abs(h - 63 - (count - 1) * 39) > 4 or width < 60:
                continue
            n = max(1, round((width - 36) / 28.5))
            boxes.append((sy.start + 18, left + 18, count, n, bg, width))
    lines = []
    for y, x, count, n, bg, width in sorted(boxes):
        for j in range(count):
            yy = y + 39 * j
            row = g[yy - 3 : yy + 32, x : x + round(n * 28.5)]
            ink = np.where((row < bg - 24).sum(0) >= 3)[0]
            if not len(ink):
                continue
            length = (
                n
                if count == 1
                else min(n, max(1, math.ceil((int(ink[-1]) - 2) / 28.5)))
            )
            lines.append(
                [x, yy, length, bg, width - 36 - n * 28.5 if count == 1 else 0]
            )
    if not lines:
        raise ValueError("无法识别气泡，请使用 --layout 手工定位")
    return lines


def fit_axis(weights):
    """Fit rounded affine tile starts, then snap to reliable local edges."""
    pos = np.flatnonzero(weights > 0) + 1
    if not len(pos):
        return 6.0, 0
    strength = weights[pos - 1].astype(float)
    strength /= strength.sum()
    best = (-1, None, None)
    for step in np.linspace(5.75, 6.25, max(251, len(weights) // 2)):
        z = np.dot(strength, np.exp(2j * np.pi * pos / step))
        if abs(z) > best[0]:
            best = abs(z), step, np.angle(z) * step / (2 * np.pi)
    _, step, start = best
    fixed = np.bincount(pos % 6, weights=strength, minlength=6)
    if fixed.max() > 0.95 or len(pos) < 4:
        return 6.0, float(fixed.argmax())
    return float(step), float(start)


def adaptive(image, rows):
    """Measure edges only in text regions, excluding avatars and bubble borders."""
    wx = np.zeros(image.shape[1] - 1)
    wy = np.zeros(image.shape[0] - 1)
    for x, y, n, _, slack in rows:
        u = max(0, int(x) - 3)
        v = max(0, y - 3)
        region = image[v : y + 32, u : int(x + n * 28.5 + slack) + 4].astype(float)
        wx[u : u + region.shape[1] - 1] += np.abs(np.diff(region, axis=1)).sum(0)
        wy[v : v + region.shape[0] - 1] += np.abs(np.diff(region, axis=0)).sum(1)
    axes = []
    for weights in (wx, wy):
        step, origin = fit_axis(weights)
        starts = np.rint(np.arange(-2, len(weights) / step + 2) * step + origin).astype(
            int
        )
        starts = starts[(starts >= 0) & (starts + 5 <= len(weights) + 1)]
        if step != 6:
            for k, s in enumerate(starts):
                if 2 <= s < len(weights):
                    around = weights[s - 2 : s + 1]
                    if around.max() > max(around[1] * 3, weights.max() * 0.015):
                        starts[k] += int(around.argmax()) - 1
        axes.append(dict(period=round(step, 6), starts=starts.tolist()))
    return dict(x=axes[0], y=axes[1])


def samples(image, phase):
    if isinstance(phase, dict):
        xx, yy = (np.asarray(phase[k]["starts"], dtype=int) for k in ("x", "y"))
        a = np.mean(
            [image[yy[:, None] + j, xx + i] for i in range(1, 5) for j in range(1, 5)],
            axis=0,
        )
        return a, xx, yy
    a = cells(image, phase)
    return a, np.arange(a.shape[1]) * 6 + phase[0], np.arange(a.shape[0]) * 6 + phase[1]
