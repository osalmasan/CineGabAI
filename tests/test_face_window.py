import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/resolve-colorist/scripts"))
from window_check import check


class WindowTest(unittest.TestCase):
    def setUp(self):
        self.base = np.full((4, 10, 20, 3), 65, dtype=np.uint8)
        self.grade = self.base.copy()
        for i in range(3):
            self.grade[i, 4:6, 4+4*i:6+4*i] += 30
        self.plan = dict(centers=[[0, 5, 5], [2, 13, 5]], radius=[3, 3],
                         subject=[[0, 5, 5, 1], [2, 13, 5, 1]], frames=4)

    def run_check(self):
        return check(self.base, self.grade, self.plan)["issues"]

    def test_interpolated_track(self):
        self.assertEqual(self.run_check(), [])

    def test_static_window_and_exit_spill(self):
        self.grade[:] = self.grade[0].copy()
        issues = self.run_check()
        self.assertIn([1, "spill"], issues)
        self.assertIn([2, "weak lift"], issues)
        self.assertIn([3, "outside shot"], issues)

    def test_global_shift(self):
        self.grade += 3
        self.assertIn([0, "spill"], self.run_check())

    def test_truncated_proof(self):
        with self.assertRaises(ValueError):
            check(self.base[:3], self.grade[:3], self.plan)

    def test_unverified_patch(self):
        self.plan["subject"] = [[0, 0, 0, 2]]
        with self.assertRaises(ValueError):
            self.run_check()

    def test_skin_review_preserves_exposure(self):
        self.plan["skin_reference"] = [0, 3, 5, 1]
        self.base[:] = [141, 94, 86]
        self.base[0, 4:6, 2:4] = [139, 96, 84]
        self.grade[:] = self.base
        for i in range(3):
            self.grade[i, 4:6, 4+4*i:6+4*i] = [139, 96, 84]
        result = check(self.base, self.grade, self.plan)
        self.assertEqual(result["issues"], [])
        self.assertAlmostEqual(result["skin"][0]["after"]["angle"], 116.4, delta=0.5)
        self.grade[2, 4:6, 12:14] = [180, 97, 104]
        self.assertIn([2, "hue farther from reference"], self.run_check())
        self.assertIn([2, "luma drift"], self.run_check())
        self.assertIn([2, "chroma drift"], self.run_check())

    def test_gray_is_not_a_skin_reference(self):
        self.plan["skin_reference"] = [0, 5, 5, 1]
        with self.assertRaises(ValueError):
            self.run_check()
