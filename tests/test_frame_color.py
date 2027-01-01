import unittest

import numpy as np

import critic_evidence as ce


def frame(tint=0, exposure=0):
    gray = np.tile(np.arange(40, 200, dtype=int), (96, 1))
    return (gray[..., None] + exposure + [tint, 0, -tint]).astype(np.uint8)


def detect(values, cuts=()):
    detector = ce.FrameColor()
    for value in values:
        detector.add(value)
    return detector.report(30, cuts)["candidates"]


class FrameColorTest(unittest.TestCase):
    def test_neutral_spans_with_adjacent_color_even_at_cuts(self):
        for left, right in [(0, 20), (20, 0), (20, 20)]:
            rows = detect([frame(15)] * left + [frame()] * 20 + [frame(-15)] * right,
                          [20, 40] if left and right else [20])
            self.assertEqual(len(rows), 1)
            row = rows[0]
            self.assertEqual((row["start"], row["end"], row["kind"]),
                             (left, left + 20, "near_monochrome"))
            self.assertFalse(left <= row["reference"] < left + 20)

    def test_controls(self):
        for middle in [[frame()] * 3, [frame(20, 20)] * 20,
                       [np.zeros_like(frame())] * 20, [np.full_like(frame(), 90)] * 20]:
            self.assertEqual(detect([frame(20)] * 20 + middle + [frame(20)] * 20), [])
        self.assertEqual(detect([frame()] * 60), [])
        self.assertEqual(detect([frame(20)] * 20 + [frame(-20)] * 20, [20]), [])

    def test_sustained_changes_inside_shot(self):
        for tint, kind in [(4, "chroma_step"), (-20, "cast_step")]:
            rows = detect([frame(20)] * 20 + [frame(tint)] * 20)
            self.assertEqual([(r["start"], r["kind"]) for r in rows], [(20, kind)])
