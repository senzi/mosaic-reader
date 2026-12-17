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
                [x, yy, length, bg, max(0, width - 36 - n * 28.5) if count == 1 else 0]
            )
    if not lines:
        raise ValueError("无法识别气泡，请使用 --layout 手工定位")
    return lines
