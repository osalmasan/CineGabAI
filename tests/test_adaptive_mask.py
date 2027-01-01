import unittest
from importlib.util import find_spec

from adaptive_mask import follow, native_crop, route, verify
from resolve_edition import Edition


class AdaptiveMask(unittest.TestCase):
    @unittest.skipUnless(
        find_spec("cv2") and find_spec("numpy"), "offline tracking extras"
    )
    def test_follow_and_round_trip(self):
        import numpy as np

        rng = np.random.default_rng(4)
        texture = rng.integers(0, 255, (40, 40), dtype=np.uint8)

        def frames():
            for x in range(10, 91, 4):
                a = np.zeros((100, 140), np.uint8)
                a[25:65, x : x + 40] = texture
                yield a

        p = follow(frames(), (15, 30, 30, 30), (10, 25, 40, 40), budget=20000)
        self.assertEqual(len(p.boxes), 21)
        self.assertLessEqual(p.size[0] * p.size[1], 20000)
        self.assertGreater(p.boxes[-1][0], p.boxes[0][0] + 65)
        for i, (x, y, w, h) in enumerate(p.boxes):
            self.assertTrue(0 <= x <= 10 + 4 * i <= 50 + 4 * i <= x + w <= 140)
            self.assertEqual(
                p.restore(i, p.project(i, (30 + i * 4, 55))), (30 + i * 4, 55)
            )
        with self.assertRaises(ValueError):
            follow(
                [next(frames()), np.zeros((100, 140), np.uint8)],
                (15, 30, 30, 30),
                (10, 25, 40, 40),
            )
        with Edition("portable", "studio").active(), self.assertRaises(ValueError):
            native_crop(None, p)

    def test_escalate_only_on_failure(self):
        with Edition("auto", "studio").active():
            self.assertEqual(route([]), "Power Window")
            self.assertEqual(route(["spill"]), "Magic Mask")
            self.assertEqual(route(["spill"], ["miss"]), "Adaptive Magic Mask")
            self.assertEqual(route(["spill"], []), "Magic Mask")
            self.assertEqual(route(["spill"], ["miss"], ["loss"]), "Fusion Polygon")
        with Edition("portable", "studio").active():
            self.assertEqual(route(["miss"]), "Fusion Polygon")

    @unittest.skipUnless(find_spec("numpy"), "offline media extras")
    def test_selective_and_defects(self):
        import numpy as np

        labels = np.zeros((40, 60), np.uint8)
        labels[10:30, 20:40] = 255
        seen = []

        def read(i):
            seen.append(i)
            mask = labels.copy()
            if i == 2:
                mask[10:20, 20:40] = 0
            if i == 5:
                mask[:, 40:] = 255
            return mask, labels

        keys = list("abcdefg")
        cache = {}

        def check():
            return verify(read, keys, cache, source="a", method="standard", tolerance=1)

        result = check()
        self.assertTrue(
            {"miss", "loss", "spill", "gain", "drift"} <= set(result["reasons"])
        )
        seen.clear()
        self.assertEqual(check(), result)
        self.assertFalse(seen)
        with self.assertRaises(ValueError):
            verify(read, keys, cache, source="a", method="", tolerance=1)
        seen.clear()
        other = verify(read, keys, cache, source="a", method="crop", tolerance=1)
        self.assertEqual(other, result)
        self.assertEqual(len(seen), 7)
        seen.clear()
        keys[3] = "z"
        check()
        self.assertEqual(seen, [2, 3, 4])
        seen.clear()
        verify(read, keys, cache, source="b", method="standard", tolerance=1)
        self.assertEqual(len(seen), 7)
        with self.assertRaises(ValueError):
            verify(
                lambda i: (labels, labels * 0),
                keys,
                {},
                source="a",
                method="standard",
                tolerance=1,
            )

    def test_retry_and_restore(self):
        from adaptive_mask import select

        log = []

        def apply(name):
            log.append(name)

        def score():
            return {
                "reference": "same",
                "limits": {},
                "frames": [1, 2, 3],
                "reasons": [] if log[-1] == "Adaptive Magic Mask" else ["spill"],
            }

        with Edition("studio", "studio").active():
            self.assertEqual(
                select(apply, score, lambda: log.append("restore"))["selected"],
                "Adaptive Magic Mask",
            )
            self.assertEqual(log, ["Power Window", "Magic Mask", "Adaptive Magic Mask"])
            with self.assertRaises(ValueError):
                select(
                    apply,
                    lambda: dict(score(), reference=log[-1]),
                    lambda: log.append("restore"),
                )
            self.assertEqual(log[-1], "restore")
        with Edition("free", "studio").active():
            log.clear()
            with self.assertRaises(RuntimeError):
                select(apply, score, lambda: log.append("restore"))
            self.assertEqual(log, ["Power Window", "Fusion Polygon", "restore"])

    def test_reject_rewired_crop(self):
        from unittest.mock import Mock

        from adaptive_mask import CropPlan, check_crop

        c = Mock()
        c.FollowSubject.Input.GetConnectedOutput.return_value.GetTool.return_value.Name = "SubjectMask"
        with self.assertRaises(RuntimeError):
            check_crop(c, CropPlan((1280, 720), (640, 480), ((0, 0, 320, 240),)))

    @unittest.skipUnless(find_spec("numpy"), "offline media extras")
    def test_missing_arm_cannot_hide_in_torso(self):
        import numpy as np

        labels = np.zeros((100, 100), np.uint8)
        labels[20:80, 20:80] = 255
        mask = labels.copy()
        mask[20:25, 20:25] = 0
        cache = {}

        def inspect(x):
            return verify(
                lambda i: (mask, labels),
                ["aa", "bb", "cc"],
                cache,
                source="test",
                method="standard",
                tolerance=1,
                parts={1: {"arm": (x, 20, 5, 5)}},
            )

        self.assertEqual(inspect(20)["first"], {"miss.arm": 1})
        self.assertEqual(inspect(40)["first"], {})
        with self.assertRaises(ValueError):
            inspect(99)
