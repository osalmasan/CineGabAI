import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/resolve-colorist/scripts"))
from look_scopes import compare


class LookScopes(unittest.TestCase):
    def setUp(self):
        self.base = np.full((3, 10, 10, 3), 110, dtype=np.uint8)
        self.base[:, 4:6, 4:6] = [145, 95, 81]
        self.look = self.base.copy()
        self.look[:2, :2] += 3
        self.plan = dict(frames=3, end=2, subject=[[0,5,5,1], [1,5,5,1]],
                         neutral=[[0,2,2,1], [1,2,2,1]])

    def test_measure(self):
        report = compare(self.base, self.look, self.plan)
        self.assertFalse(report["issues"])
        self.assertEqual(len(report["waveform"]), 2)
        self.assertAlmostEqual(report["parade"][0]["before"][0], 110/255)
        self.assertGreater(report["vectorscope"][0]["before"]["chroma"], .05)

    def test_hold_drift_and_leak(self):
        self.look[0, 4:6, 4:6] = [175, 110, 130]
        self.look[1, :3, :3, 2] = 134
        self.look[1, 0, 0, 2] = 255
        self.look[2] += 1
        issues = compare(self.base, self.look, self.plan)["issues"]
        for item in [[0,"skin hue"], [0,"skin luma"], [1,"neutral drift"],
                     [1,"channel clipping"], [2,"outside shot"]]:
            self.assertIn(item, issues)

    def test_incomplete_evidence(self):
        for key, value in [("neutral", []), ("subject", [[0,5,5,1]]),
                           ("frames", 4), ("end", 4)]:
            with self.assertRaises(ValueError):
                compare(self.base, self.look, dict(self.plan, **{key:value}))
