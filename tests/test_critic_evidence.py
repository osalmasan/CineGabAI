import unittest

import numpy as np

import critic_evidence as ce


class EvidenceTest(unittest.TestCase):
    def series(self, frames):
        t = ce.Temporal()
        for frame in frames:
            t.add(frame)
        return t.report(30)

    def test_local_instability(self):
        frames = np.full((60, 72, 120), 100, np.uint8)
        frames[10:50:2, :36, 60:] = 124
        report = self.series(frames)
        top = report["instability"][0]
        self.assertEqual(top["cell"], [2, 0, 1])
        self.assertLess(top["start"], 40)
        self.assertEqual(report["pairs"], 59)
        self.assertEqual(self.series(frames[:10])["instability"], [])

    def test_small_tile_wins_over_containing_quadrant(self):
        f = np.full((60, 72, 120), 80, np.uint8)
        f[::2, 18:36, 30:60] = 220
        self.assertEqual(self.series(f)["instability"][0]["cell"], [4, 1, 1])

    def test_short_return_and_clean_cut(self):
        f = np.full((60, 72, 120), 80, np.uint8)
        f[30:] = 140
        self.assertFalse(self.series(f)["brief_changes"])
        f[8:10, 18:36, 30:60] = 230
        hit = self.series(f)["brief_changes"][0]
        self.assertEqual((hit["start"], hit["end"]), (8, 10))
        self.assertEqual(hit["cell"], [4, 1, 1])

    def test_face_metrics(self):
        img = np.full((160, 200, 3), [180, 133, 108], np.uint8)
        noisy = np.clip(
            img.astype(float) + np.random.default_rng(8).normal(0, 15, img.shape),
            0,
            255,
        ).astype(np.uint8)
        base = ce.face(img, [0, 0, 1, 1], 0)
        self.assertGreater(ce.face(noisy, [0, 0, 1, 1], 1)["noise"], base["noise"] + 3)
        self.assertEqual(base["box"], [0, 0, 200, 160])
        self.assertIsNone(ce.face(img, [0, 0, 0.01, 0.01], 0))
        self.assertIsNone(ce.face(img, [0, 0, 0, 0], 0))
        self.assertIsNone(ce.face(np.zeros_like(img), [0, 0, 1, 1], 0)["skin"])
        rows = []
        for i in range(6):
            scene = np.full_like(img, 120)
            scene[40:120, 50:150] = [180, 133, 108] if i < 5 else [154, 139, 134]
            row = ce.face(scene, [0.25, 0.25, 0.75, 0.75], i)
            row["screen"] = "person"
            rows.append(row)
        flagged = ce.compare_faces(rows, list(range(1, 6)))
        self.assertIn(5, [x["frame"] for x in flagged["lower_chroma"]])
        self.assertFalse(ce.compare_faces(rows, [])["lower_chroma"])
