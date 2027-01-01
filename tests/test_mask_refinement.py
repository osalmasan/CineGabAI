import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path

from adaptive_mask import CropPlan
from mask_refinement import choose, exr_frames, plan_shot, refine
from resolve_edition import Edition


class Refinement(unittest.TestCase):
    def test_prediction_padding_resolution(self):
        p = CropPlan(
            (1920, 1080),
            (500, 500),
            tuple((x, 200, 400, 400) for x in (200, 220, 240, 260)),
        )
        a = plan_shot(p, {2: [(170, 400), (700, 400)]}, budget=3000000)
        self.assertGreater(a.size[0], p.size[0])
        self.assertGreater(a.boxes[1][0] - a.boxes[0][0], 20)
        self.assertLess(a.boxes[2][0], 170)
        self.assertGreater(a.boxes[2][0] + a.boxes[2][2], 700)
        self.assertLessEqual(a.size[0] * a.size[1], 3000000)
        with self.assertRaises(ValueError):
            plan_shot(p, {0: [(-1, 400)]})

    def test_retry_and_fallback(self):
        def score(q, fail=False):
            return {
                "reference": "same",
                "frames": [{"miss": q, "spill": 0, "drift": 0}] * 4,
                "limits": {"miss": 0.15, "spill": 0.05, "drift": 10},
                "reasons": ["miss"] if fail else [],
            }

        with Edition("studio", "studio").active():
            self.assertEqual(
                choose(score(0), score(0.12), lambda: score(0.1))["winner"], "standard"
            )
            self.assertEqual(
                choose(score(0.1), score(0.2, True), lambda: score(0.01))["winner"],
                "escalated",
            )
            with self.assertRaises(ValueError):
                choose(score(0), dict(score(0), reference="other"), None)
            self.assertIsNone(
                choose(score(0.2, True), score(0.3, True), None)["winner"]
            )
        with Edition("portable", "studio").active(), self.assertRaises(ValueError):
            choose(score(0), score(0), None)

    @unittest.skipUnless(find_spec("numpy"), "analysis")
    def test_temporal_and_detail(self):
        import numpy as np

        a = np.zeros((5, 32, 32), np.uint8)
        a[:, 8:24, 8:24] = 255
        a[2, 9, 8] = 0
        a[2, 0, 0] = 255
        b = refine(a, [(0, 0)] * 5, {2: [(24, 12, 3, 4)]})
        self.assertGreater(b[2, 9, 8], 128)
        self.assertEqual(b[2, 0, 0], 255)
        self.assertEqual(b[2, 13, 25], 255)
        self.assertEqual(a[2, 13, 25], 0)
        self.assertTrue(np.array_equal(b[0], a[0]))

    @unittest.skipUnless(find_spec("av") and find_spec("numpy"), "media")
    def test_selective_exr(self):
        import numpy as np

        seen = []

        def read(i):
            seen.append(i)
            return np.full((32, 32), i * 30, np.uint8)

        with tempfile.TemporaryDirectory() as tmp:

            def run(keys):
                return list(exr_frames(Path(tmp), "shot", keys, read))

            cold = run("abcde")
            seen.clear()
            np.testing.assert_equal(cold, run("abcde"))
            self.assertEqual(seen, [])
            run("abzde")
            self.assertEqual(seen, [1, 2, 3])
            seen.clear()
            next(Path(tmp).glob("*.exr")).write_bytes(b"bad")
            run("abzde")
            self.assertEqual(len(seen), 1)

    def test_retry_keeps_mapping(self):
        from mask_refinement import escalate

        plan = CropPlan((4000, 2000), (1000, 500), ((0, 0, 900, 450),))
        higher = escalate(plan, 2000000)
        self.assertEqual(higher.size, (2000, 1000))
        self.assertEqual(plan.boxes, higher.boxes)
        with self.assertRaises(ValueError):
            escalate(plan, 100000)

    @unittest.skipUnless(find_spec("cv2") and find_spec("numpy"), "offline tracking")
    def test_follow_accessory_and_reject_lost_patch(self):
        import numpy as np

        from mask_refinement import protect

        texture = np.random.default_rng(19).integers(0, 255, (50, 50), dtype=np.uint8)
        a = np.zeros((5, 90, 100), np.uint8)
        for i in range(5):
            a[i, 20:70, 20 + 3 * i : 70 + 3 * i] = texture
        boxes = protect(a, [(36, 35, 20, 20)], radius=3)
        self.assertEqual(boxes[4][0], (55, 42, 6, 6))
        a[3:] = 0
        with self.assertRaises(ValueError):
            protect(a, [(36, 35, 20, 20)])

    @unittest.skipUnless(find_spec("av") and find_spec("numpy"), "offline media")
    def test_pipeline_retries_and_reuses_exr(self):
        import numpy as np

        from mask_refinement import assess

        calls = []
        p = CropPlan((100, 100), (100, 100), ((0, 0, 80, 80),) * 5)

        def report(v):
            return {
                "reference": "one",
                "limits": {"miss": 0.15, "drift": 6, "spill": 0.05},
                "frames": [{"miss": v, "spill": 0, "drift": 0}] * 5,
                "reasons": [],
            }

        def read(plan, i):
            calls.append((plan.size, i))
            return np.full((32, 32), 255 if plan.size[0] > 100 else 0, np.uint8)

        with tempfile.TemporaryDirectory() as tmp, Edition("auto", "studio").active():

            def run():
                return assess(
                    p,
                    report(0.01),
                    lambda plan: lambda i: read(plan, i),
                    lambda masks: report(0 if masks[1].any() else 0.14),
                    {},
                    [(0, 0)] * 5,
                    Path(tmp),
                    "rev",
                    list("abcde"),
                )

            self.assertEqual(run()["winner"], "escalated")
            self.assertEqual(len(calls), 10)
            calls.clear()
            self.assertEqual(run()["winner"], "escalated")
            self.assertEqual(calls, [])

    def test_only_apply_verified_native_winner(self):
        from mask_refinement import activate

        log = []

        def use(winner):
            log.append(winner)

        def restore():
            log.append("restore")

        with Edition("auto", "studio").active():
            activate(
                {"winner": "standard", "confidence": {"standard": 0.95}},
                use,
                lambda: True,
                restore,
            )
            self.assertEqual(log, ["standard"])
            with self.assertRaises(RuntimeError):
                activate(
                    {"winner": "adaptive", "confidence": {"adaptive": 0.91}},
                    use,
                    lambda: False,
                    restore,
                )
            self.assertEqual(log[-1], "restore")
            with self.assertRaises(RuntimeError):
                activate({"winner": None}, use, lambda: True, restore)

    @unittest.skipUnless(find_spec("numpy"), "analysis")
    def test_motion_estimate_cannot_erase_stable_edge(self):
        import numpy as np

        a = np.zeros((3, 32, 32), np.uint8)
        a[:, 8:24, 8:24] = 255
        b = refine(a, [(0, 0), (2, 0), (0, 0)], {})
        np.testing.assert_equal(a, b)
