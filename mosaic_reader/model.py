"""Windows 微信自动字模和逐字排名。"""

from pathlib import Path
import os
import string
import numpy as np
from numba import njit, prange
from .geometry import grid, samples
from .dwrite import DWrite

# Green channel for 0..16 covered subpixels in the outgoing bubble.
LUT = np.array(
    [242, 228, 216, 203, 191, 178, 164, 151, 138, 125, 112, 98, 84, 69, 54, 39, 22],
    dtype=np.uint8,
)
CACHE = Path.home() / ".cache" / "mosaic-reader" / "directwrite_v3.npz"


def generate(cache=CACHE):
    if os.name != "nt":
        raise ValueError("DirectWrite requires Windows. Supply a compatible --cache.")
    cache.parent.mkdir(exist_ok=True, parents=True)
    face = DWrite(Path(os.environ["WINDIR"]) / "Fonts/msyh.ttc")
    letters, masks, advances = [], [], []
    for c in (
        "".join(map(chr, range(0x4E00, 0xA000)))
        + string.ascii_letters
        + string.digits
        + string.punctuation
        + " "
        + "，。！？、…～：；（）“”《》【】—"
    ):
        try:
            raw = np.stack(
                [face.glyph(c, 28.5, x=x)[10:38, 4:33] for x in (0, 0.25, 0.5, 0.75)]
            )
        except ValueError:
            continue
        if not raw.any() and c != " ":
            continue
        letters.append(c)
        advances.append(face.advance(c, 28.5) if c.isascii() else 28.5)
        masks.append(LUT[(raw.astype("uint16") + 8) // 16])
    face.close()
    with cache.open("wb") as f:
        np.savez(f, chars=letters, advances=advances, green=np.stack(masks, axis=1))


def load(cache=CACHE, with_widths=False):
    if not cache.exists():
        generate(cache)
    with np.load(cache, allow_pickle=False) as f:
        chars, green = f["chars"].tolist(), f["green"]
        advances = f["advances"] if "advances" in f else np.full(len(chars), 28.5)
    if (
        green.shape not in [(m, len(chars), 28, 29) for m in (2, 4)]
        or advances.shape != (len(chars),)
        or not np.all((advances >= 6) & (advances <= 35))
        or green.dtype != np.uint8
        or green.min() < 22
        or green.max() > 242
        or len(chars) < 19
        or "".join(chars[-18:]) != "，。！？、…～：；（）“”《》【】—"
    ):
        raise ValueError("Incompatible glyph cache")
    return (chars, green, advances) if with_widths else (chars, green)


def prepare(green):
    # Exact 3x3 ink sums, including padding for outer tiles.
    a = np.pad(242 - green, ((0, 0), (0, 0), (10, 10), (10, 10)))
    b = a[:, :, :-2].astype("uint16") + a[:, :, 1:-1] + a[:, :, 2:]
    return b[:, :, :, :-2] + b[:, :, :, 1:-1] + b[:, :, :, 2:]


@njit(parallel=True, cache=True)
def rank(bank, offsets, weights, kernel):
    result = np.zeros((len(offsets), bank.shape[1]))
    for t in prange(len(offsets) * bank.shape[1]):
        p, h = t // bank.shape[1], t % bank.shape[1]
        score = 0.0
        for k in range(len(weights[p])):
            if weights[p, k] == 0:
                break
            frac, y, x = offsets[p, k]
            v = 0.0
            for j in range(y, y + 6):
                for i in range(x, x + 6):
                    v += kernel[p, k, bank[frac, h, j, i]]
            score -= weights[p, k] * np.log(0.0005 + v / 36)
        result[p, h] = score
    return result


def score(image, lines, bank, sd, phase=None):
    ph = grid(image) if phase is None else phase
    a, xx0, yy0 = samples(image, ph)
    count = sum(r[2] for r in lines)
    offsets = np.zeros((count, 56, 3), dtype="int32")
    weights = np.zeros((count, 56))
    obs = np.zeros_like(weights)
    p = 0
    for x0, y, n, bg in lines:
        for h in range(n):
            x = x0 + 28.5 * h
            u = xx0 - int(x)
            v = yy0 - y
            k = 0
            for j in np.where((v >= -6) & (v <= 28))[0]:
                for i in np.where((u >= -3) & (u < 26))[0]:
                    offsets[p, k] = int(x % 1 * len(bank)), v[j] + 9, u[i] + 9
                    weights[p, k] = min(1, (u[i] + 4) / 5, (29 - u[i]) / 5)
                    obs[p, k] = max(0, 1 - a[j, i] / bg)
                    k += 1
            p += 1
    kernel = np.exp(
        -0.5 * ((np.arange(1981) / (9 * 242) - obs[:, :, None]) / sd) ** 2
    ).astype("f")
    return rank(bank, offsets, weights, kernel)
