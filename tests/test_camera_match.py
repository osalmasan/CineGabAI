import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/resolve-colorist/scripts"))
from camera_match import compare


class CameraMatch(unittest.TestCase):
    def setUp(self):
        self.base = np.zeros((4, 8, 12, 3), dtype=np.uint8)
        self.base[:2] = [90, 80, 75]
        self.base[2:, :, 3:9] = [175, 165, 195]
        self.new = self.base.copy()
        self.new[2:, :, 3:9] = [147, 145, 150]
        self.plan = [dict(id="one", frames=2, crop=[0,0,1,1], check=[[0,5,4,1]]),
                     dict(id="two", frames=2, crop=[.25,0,.75,1], check=[[3,6,4,1]])]

    def test_active_area_and_cut(self):
        r = compare(self.base, self.new, self.plan)
        self.assertFalse(r["issues"])
        self.assertGreater(r["shots"][1]["before"]["low"], .6)
        self.assertLess(r["cuts"][0]["after"]["mid"], r["cuts"][0]["before"]["mid"])

    def test_protection(self):
        self.new[0] = 70
        self.new[2, :, 4] = 255
        r = compare(self.base, self.new, self.plan)
        self.assertIn([0, "anchor changed"], r["issues"])
        self.assertIn([2, "clipping"], r["issues"])

    def test_invalid_evidence(self):
        with self.assertRaises(ValueError):
            compare(self.base[:-1], self.new[:-1], self.plan)
        self.plan[1]["check"] = [[2, 1, 4, 1]]
        with self.assertRaises(ValueError):
            compare(self.base, self.new, self.plan)

    def test_tracked_skin_across_cameras(self):
        self.plan[1]['skin'] = [[2, 6, 5, 1], [3, 6, 5, 1]]
        self.base[2:, 4:6, 5:7] = [145, 94, 84]
        self.new[2:, 4:6, 5:7] = [155, 100, 107]
        r = compare(self.base, self.new, self.plan)
        self.assertIn([2, "skin hue"], r["issues"])
        self.assertIn([3, "skin luma"], r["issues"])
        self.assertEqual(len(r["shots"][1]["skin"]), 2)
        self.assertFalse(r["shots"][0]["skin"])

    def test_single_skin_frame_is_incomplete(self):
        self.plan[1]['skin'] = [[2, 5, 4, 1]]
        with self.assertRaises(ValueError):
            compare(self.base, self.new, self.plan)

    def test_single_and_double_look(self):
        from camera_match import apply_cube, look_errors
        b, g, r = np.mgrid[0:2, 0:2, 0:2]
        cube = np.stack([r*.8, g*.9, b], axis=-1)
        rgb = np.array([[1., .5, 0.]])
        np.testing.assert_allclose(apply_cube(rgb, cube), [[.8, .45, 0.]])
        frame = self.base[2]
        once = np.round(frame * [.8,.9,1.]).astype(np.uint8)
        twice = np.round(once * [.8,.9,1.]).astype(np.uint8)
        for n, test in enumerate([frame, once, twice]):
            self.assertEqual(np.argmin(look_errors(frame, test, cube)), n)
        self.new[2:] = once
        report = compare(self.base, self.new, self.plan, cube)
        self.assertEqual(len(report["cuts"]), 1)
        self.assertNotIn([2, "look response"], report["issues"])
        self.new[2:] = twice
        self.assertIn([2, "look response"], compare(self.base, self.new, self.plan, cube)["issues"])
