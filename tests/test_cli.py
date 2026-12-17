import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from mosaic_reader.__main__ import layout
from mosaic_reader.demo import simulate
from mosaic_reader.geometry import grid
from mosaic_reader.joint import joint
from mosaic_reader.model import load, prepare


class WorkflowTest(unittest.TestCase):
    def test_bad_layout(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "input.json"
            for data in (
                {"lines": [[1, 2, 3, 242]], "grid": [6, 0]},
                {"lines": [[0, 0, 0, 238]]},
                {"lines": [[1.1, 0, 1, 238]]},
            ):
                file.write_text(json.dumps(data), "utf8")
                with self.assertRaises(ValueError):
                    layout(None, file, (60, 120))

    def test_portable_round_trip(self):
        chars = list("青山绿水春夏秋冬白云，。！？、…～：；（）“”《》【】—")
        rng = np.random.default_rng(123)
        green = rng.integers(22, 243, size=(2, len(chars), 28, 29), dtype=np.uint8)
        green[:, :, :, :2] = 242
        green[:, :, :, -2:] = 242
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fake.npz"
            np.savez(path, chars=chars, green=green)
            letters, masks = load(path)
        _, image, rows, ids = simulate(masks, rng, 1)
        self.assertEqual(grid(image), (0, 0))
        x, y, n, bg = rows[0]
        visual, _, _, _ = joint(
            image, x + 28.5 * np.arange(n), y, bg, prepare(masks), letters, 0.003
        )
        self.assertEqual(visual, "".join(chars[h] for h in ids))
