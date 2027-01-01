import unittest

import numpy as np

import critic_evidence as ce


def image(tint):
    light = np.tile(np.arange(55, 215), (96, 1))
    return (light[..., None] + [tint, 0, -tint]).astype(np.uint8)


class SourceColorTest(unittest.TestCase):
    def compare(self, pairs):
        return ce.source_report(pairs, 30)

    def test_color_difference_without_adjacent_control(self):
        for after, kind in [(0, "color_loss"), (5, "reduced_chroma"),
                            (-20, "cast_shift"), (40, "increased_chroma")]:
            result = self.compare([(image(20), image(after))] * 20)
            self.assertEqual(result["compared"], 20)
            self.assertEqual([(f["start"], f["end"], f["kind"])
                              for f in result["candidates"]], [(0, 20, kind)])

    def test_controls_and_incompatible_picture(self):
        a, b = image(20), image(0)
        result = self.compare([(a, a + 5)] * 10 + [(b, b)] * 10 +
                              [(a, b[:, ::-1])] * 20 + [(a, b)] * 2)
        self.assertEqual(result["compared"], 22)
        self.assertEqual(result["mismatched"], 20)
        self.assertFalse(result["candidates"])
