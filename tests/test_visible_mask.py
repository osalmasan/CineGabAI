import unittest
from importlib.util import find_spec
from unittest.mock import patch

import adaptive_mask as am
import matte_quality as mq


@unittest.skipUnless(find_spec("cv2"), "OpenCV required")
class VisibleMask(unittest.TestCase):
    def setUp(self):
        import numpy as np

        self.a = np.zeros((40, 60), np.uint8)
        self.a[10:30, 5:20] = 255
        self.a[10:30, 30:50] = 255
        self.l = np.full_like(self.a, 128)
        self.l[12:16, 10:14] = self.l[12:16, 35:39] = 255
        self.l[12:16, 23:27] = 0
        self.cuts = [
            ("x", 14, 0, 24, 5, None),
            ("x", 18, 25, 60, None, 50),
            ("y", 35, 0, 40, 10, None),
        ]

    def report(self, key="source"):
        return am.verify(
            lambda i: (self.a, self.l),
            [1, 2, 3],
            {},
            source=key,
            method="guard",
            tolerance=4,
            cuts=[self.cuts] * 3,
        )

    def test_occluder_and_confirmed_island(self):
        r = self.report()
        self.assertEqual(r["frames"][0]["detached_pixels"], 0)
        self.assertEqual(r["frames"][0]["supported_pixels"], 300)
        self.assertEqual(r["frames"][0]["drift"], 0)
        self.a[12:16, 23:27] = 255
        self.assertEqual(self.report()["first"]["spill"], 0)
        self.assertEqual(self.report()["frames"][0]["detached_pixels"], 16)

    def test_missing_or_sparse(self):
        self.a[:, :20] = 0
        self.assertIn("drift", self.report()["first"])
        self.cuts = self.cuts[:1]
        with self.assertRaises(ValueError):
            self.report()

    def test_source_snap(self):
        self.assertEqual(am.source_edge(self.a, "x", 17, 47, 6, -20), 50)
        with self.assertRaises(ValueError):
            am.source_edge(self.a, "x", 3, 47, 6, -20)

    def test_part_follows_separately(self):
        with patch.object(am, "track", return_value=[[17, 17]]) as t:
            path = am.track_part([self.a] * 3, "strap", {0: (10, 10, 8, 8), 2: None})
            self.assertEqual(
                path, {0: {"strap": (10, 10, 8, 8)}, 1: {"strap": (13, 13, 8, 8)}}
            )
            self.assertEqual(t.call_count, 1)

    def test_recheck(self):
        from resolve_edition import Edition

        with Edition(host="studio").active():
            r = self.report()
            self.assertEqual(mq.verify_guard(r, lambda: r)["route"], "hold")
            self.assertEqual(mq.verify_guard(r, lambda: self.report())["route"], "hold")
            self.l[18:22, 8:12] = 255
            self.assertEqual(
                mq.verify_guard(r, lambda: self.report())["route"], "guard"
            )
            self.a[25, 8] = 0
            self.assertEqual(mq.verify_guard(r, lambda: self.report())["route"], "hold")
            self.a[25, 8] = 255
            self.a[12:16, 23:27] = 255
            self.assertEqual(mq.verify_guard(r, lambda: self.report())["route"], "hold")

    def test_guard_requires_new_labels_every_frame_and_same_canvas(self):
        from resolve_edition import Edition

        with Edition(host="studio").active():
            base = self.report()
            alt = self.l.copy()
            alt[18:22, 8:12] = 255
            one = am.verify(
                lambda i: (self.a, alt if i else self.l),
                [1, 2, 3],
                {},
                source="source",
                method="guard",
                tolerance=4,
                cuts=[self.cuts] * 3,
            )
            self.assertEqual(mq.verify_guard(base, lambda: one)["route"], "hold")
            self.assertEqual(mq.verify_guard(base, lambda: None)["route"], "hold")
            self.assertEqual(
                mq.verify_guard(base, lambda: {"source": "source"})["route"], "hold"
            )
