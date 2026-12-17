import unittest
import numpy as np
from mosaic_reader.geometry import adaptive, samples
from mosaic_reader.mixed import search
from mosaic_reader.model import prepare


class MixedTests(unittest.TestCase):
    def test_fractional_grid(self):
        rng = np.random.default_rng(65)
        x = np.rint(np.arange(0, 480, 5.94)).astype(int)
        y = np.rint(np.arange(0, 240, 5.92)).astype(int)

        def indexes(p, size):
            return np.searchsorted(p, np.arange(size), side="right") - 1

        raw = rng.integers(0, 240, (len(y), len(x)))
        image = raw[np.ix_(indexes(y, 240), indexes(x, 480))]
        rows = [[5, i, 16, 242, 0] for i in range(3, 210, 32)]
        phase = adaptive(image, rows)
        values, xx, yy = samples(image, phase)
        np.testing.assert_array_equal(xx, x[x <= 475])
        np.testing.assert_array_equal(yy, y[y <= 235])
        np.testing.assert_array_equal(values, raw[: len(yy), : len(xx)])

    def test_variable_width_path(self):
        letters = list("中a8")
        widths = np.array([28.5, 14.25, 16.75])
        rng = np.random.default_rng(9)
        masks = np.full((4, 3, 28, 29), 242, np.uint8)
        for h, w in enumerate(widths):
            masks[:, h, :, : int(w)] = rng.integers(22, 243, (4, 28, int(w)))
        image = np.full((66, 108), 242, np.uint8)
        x = 18.0
        for h in [0, 1, 2]:
            view = image[18:46, int(x) : int(x) + 29]
            np.minimum(view, masks[int(x % 1 * 4), h], out=view)
            x += widths[h]
        y0, x0 = np.mgrid[:66:6, :108:6]
        means = np.lib.stride_tricks.sliding_window_view(image, (3, 3)).mean((-1, -2))
        mosaic = means[y0 + 1, x0 + 1].repeat(6, 0).repeat(6, 1)
        path, _, _, _, alts = search(
            mosaic, (0, 0), 18, 242, [18], x, letters, prepare(masks), widths, 0.003, 6
        )
        self.assertEqual(alts[0]["text"], "中a8")
        self.assertEqual([p for p, h in path], [18, 46.5, 60.75])
