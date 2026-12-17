"""Synthetic fixtures only. No system fonts or captured images required."""

import unittest
import numpy as np
from mosaic_reader.evidence import anchors, tail, verify
from mosaic_reader.model import prepare


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.chars = list("@Ab !")
        self.widths = np.array([20.0, 18.0, 16.0, 8.0, 9.0])
        masks = np.full((4, 5, 28, 29), 242, dtype=np.uint8)
        rng = np.random.default_rng(21)
        for h, w in enumerate(self.widths.astype(int)):
            if h != 3:
                masks[:, h, :, :w] = rng.integers(22, 241, (4, 28, w))
        self.bank = prepare(masks)
        raw = np.full((72, 132), 242, dtype=np.uint8)
        for h, x in [(0, 18), (1, 38), (2, 64)]:
            raw[18:46, x : x + int(self.widths[h])] = masks[
                0, h, :, : int(self.widths[h])
            ]
        y, x = np.mgrid[:72:6, :132:6]
        windows = np.lib.stride_tricks.sliding_window_view(raw, (3, 3)).mean((-1, -2))
        self.image = windows[y + 2, x + 2].repeat(6, 0).repeat(6, 1)
        self.base = (
            self.image,
            (0, 0),
            [18, 18, 3, 242, 0],
            0.003,
            self.bank,
            self.chars,
        )

    def test_empty_and_word(self):
        result = verify(*self.base, self.widths, ["@A b!", "@A b", "@Ab", "AAAAAA"])
        rows = result["hypotheses"]
        self.assertEqual(rows[0]["text"], "@A b")
        self.assertEqual(rows[-1]["status"], "overflow")
        self.assertEqual(
            verify(*self.base, self.widths, ["!"], [90, 110])["hypotheses"][0]["text"],
            "",
        )
        self.assertEqual(
            verify(*self.base, self.widths, ["A", "b"], [38, 56])["hypotheses"][0][
                "text"
            ],
            "A",
        )

    def test_unknown(self):
        with self.assertRaises(ValueError):
            verify(*self.base, self.widths, ["?"])

    def test_trim(self):
        line = dict(
            y=18,
            background=242,
            visual="@A b!",
            slots=[dict(x=x) for x in [18, 38, 56, 64, 80]],
        )
        tail(self.image, (0, 0), line, self.bank, self.chars, 0.003)
        self.assertEqual(line["trim_suggestion"], "@A b")

    def test_scan(self):
        hits = anchors(*self.base, 0.5, 3)
        self.assertTrue(0 < len(hits) <= 3)
        self.assertTrue(all("support" in hit for hit in hits))
