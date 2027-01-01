import unittest
from importlib.util import find_spec

from adaptive_mask import verify
from mask_refinement import group_plan


@unittest.skipUnless(find_spec("numpy"), "offline analysis")
class SubjectMotion(unittest.TestCase):
    def test_turn_and_real_drift(self):
        import numpy as np

        refs = []
        images = []
        for i in range(5):
            a = np.zeros((100, 160), np.uint8)
            a[20:90, 40:100] = 255
            a[50:90, 100 : 100 + i * 12] = 255
            labels = np.full_like(a, 128)
            labels[30:60, 60:70] = 255
            labels[:, 0:5] = 0
            images.append((a, labels))
            refs.append(((30, 40, 100), (70, 40, 100 + i * 12), (70, 20)))

        def run(edges):
            return verify(
                images.__getitem__,
                list("abcde"),
                {},
                source="same",
                method="A",
                tolerance=12,
                outlines=edges,
            )

        r = run(refs)
        self.assertGreater(r["frames"][-1]["centroid"], 12)
        self.assertEqual(r["frames"][-1]["drift"], 0)
        self.assertFalse(r["reasons"])
        missing = [((5, 40, 100), *row[1:]) for row in refs]
        self.assertEqual(run(missing)["first"]["drift"], 0)
        self.assertNotEqual(run(missing)["reference"], r["reference"])
        with self.assertRaises(ValueError):
            run([((30.5, 40, 100), *row[1:]) for row in refs])
        images[2] = (np.roll(images[2][0], 15, axis=0), images[2][1])
        self.assertIn("drift", run(refs)["reasons"])
        with self.assertRaises(ValueError):
            run(refs[:2])

    def test_independent_tracks_reject_outlier_and_keep_extremities(self):
        tracks = [[(60 + dx, 80), (80, 90), (90, 80)] for dx in [0, 20, 40, 60]]
        p = group_plan(
            (250, 200), (40, 40, 80, 90), tracks, scale=2, padding=0.1, margin=4
        )
        self.assertLessEqual(abs(p.boxes[-1][0] - p.boxes[0][0]), 4)
        for i, (x, y, w, h) in enumerate(p.boxes):
            for u, v in tracks[i]:
                self.assertTrue(x <= u * 2 < x + w and y <= (200 - v) * 2 < y + h)
        with self.assertRaises(ValueError):
            group_plan((250, 200), (40, 40, 80, 90), [tracks[0], []])

    @unittest.skipUnless(find_spec("cv2"), "connected components")
    def test_detached_pixels_outside_scored_patches(self):
        import numpy as np

        a = np.zeros((40, 50), np.uint8)
        a[10:30, 10:30] = 255
        a[5:8, 35:38] = 255
        labels = np.full_like(a, 128)
        labels[:, :3] = 0
        labels[12:17, 12:17] = 255
        report = verify(
            lambda i: (a, labels),
            list("abc"),
            {},
            source="shot",
            method="A",
            tolerance=10,
            inspect_islands=True,
        )
        self.assertEqual(report["frames"][0]["spill"], 0)
        self.assertEqual(report["frames"][0]["detached_pixels"], 9)
        self.assertFalse(report["reasons"])
