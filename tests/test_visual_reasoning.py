import unittest
from unittest.mock import patch

import numpy as np

import motion_critique as mc
import visual_reasoning as vr


class VisualReasoning(unittest.TestCase):
    def test_context(self):
        def row(i, tags):
            return {
                "id": i,
                "index": i,
                "tags": set(tags),
                "groups": set(),
                "cue": None,
                "name": str(i),
            }

        rows = [
            row(0, ["lantern"]),
            row(1, ["lantern", "sign"]),
            row(2, ["lantern", "street"]),
            row(3, ["dessert"]),
        ]
        distances = np.array(
            [
                [0, 0.25, 0.31, 0.94],
                [0.25, 0, 0.28, 0.92],
                [0.31, 0.28, 0, 0.95],
                [0.94, 0.92, 0.95, 0],
            ]
        )
        vr.connect(rows, distances)
        good = vr.evaluate(rows[:3])
        bad = vr.evaluate([rows[0], rows[3], rows[2]])
        self.assertGreater(good[0], bad[0])
        self.assertIn("3", bad[1]["gaps"])
        self.assertEqual(vr.evaluate([])[0], 0)

    def test_fallback(self):
        with patch.object(vr.sys, "platform", "linux"):
            self.assertIsNone(vr.distances([np.zeros((10, 10, 3), dtype="uint8")]))

    def test_motion(self):
        img = np.random.default_rng(58).uniform(0, 255, (54, 96)).astype("f")
        pan = np.stack([np.roll(img, i, axis=1) for i in range(40)])
        clean = mc.inspect(pan, [40])
        self.assertFalse(clean["flags"])
        self.assertEqual(clean["pairs"], 39)
        reverse = mc.inspect(np.concatenate([pan, pan[::-1]]), [40, 40])
        self.assertIn("screen reversal", [f[1] for f in reverse["flags"]])
        self.assertEqual(reverse["pairs"], 78)
        self.assertEqual(reverse["joins"], 1)
        pan[13:24] = pan[13]
        self.assertIn("stalled motion", [f[1] for f in mc.inspect(pan, [40])["flags"]])
        self.assertFalse(mc.inspect(pan[:1].repeat(40, axis=0), [40])["flags"])
        self.assertRaises(ValueError, mc.inspect, pan, [39])

    def test_local_action_at_cut(self):
        img = np.random.default_rng(12).uniform(0, 160, (54, 96)).astype("f")
        frames = img[None].repeat(45, axis=0)
        for i in range(23, 30):
            frames[i, 12:38, 8 + (i - 23) * 6 : 26 + (i - 23) * 6] = 250
        self.assertIn([30, "action interrupted"], mc.inspect(frames, [30, 15])["flags"])

    def test_ambiguous_features(self):
        rows = [{"id": i, "index": i} for i in range(4)]
        vr.connect(rows, np.ones((4, 4)))
        self.assertEqual(vr.evaluate(rows)[1]["status"], "unavailable")

    def test_low_contrast_pan_stall(self):
        img = np.random.default_rng(3).uniform(69, 73, (54, 96)).astype("f")
        frames = np.stack([np.roll(img, i, axis=1) for i in range(36)])
        frames[11:21] = frames[11]
        self.assertIn([11, "stalled motion"], mc.inspect(frames, [36])["flags"])
