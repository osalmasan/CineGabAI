import unittest

import numpy as np

import grade_acceptance as ga
import grade_trial as gt


class LightingTests(unittest.TestCase):
    def test_localized_light_vs_global(self):
        a = np.full((96, 160, 3), 85, np.uint8)
        a[:, :42, 1] += 16
        a[:, -42:, 1] += 16
        self.assertIsNone(ga.bias(a, source=a))
        self.assertEqual(ga.bias(a + [0, 11, 0], source=a), "green")

    def test_motivated_and_new(self):
        a = np.full((96, 160, 3), [85, 71, 86], np.uint8)
        self.assertEqual(ga.bias(a, source=a), "magenta")
        self.assertIsNone(ga.bias(a, source=a, intent="magenta"))
        self.assertEqual(
            ga.bias(a + [13, 0, 13], source=a, intent="magenta"), "magenta"
        )

    def test_step_respects_baseline_and_cut(self):
        samples = np.repeat(
            np.array([-5] * 5 + [2] * 5 + [20, 20, 24, 20, 20] + [-9] * 4)[:, None],
            3,
            axis=1,
        )
        shifts = gt.smooth(samples, [(10, 15, "exposure_step")], [5, 15])
        np.testing.assert_allclose(shifts[10:15], -18)
        self.assertFalse(shifts[:10].any() or shifts[15:].any())

    def test_ramp_robustness(self):
        x = np.arange(17, dtype=float)
        d = x[:, None] * np.array([1, 0, -1])
        d[8] *= 2
        shifts = gt.smooth(d, [(0, 17, "balance_drift")], [])
        self.assertLess(abs(shifts[8, 0] + 8), 1.1)
        self.assertLess(abs(shifts[16, 0] + 16), 1)
        np.testing.assert_allclose(shifts.sum(1), 0, atol=1e-5)

    def test_series(self):
        pairs = []
        for i in range(3):
            for s in ["wall", "path", "stone"]:
                a = {
                    "camera": "A",
                    "light": "sun",
                    "subject": s,
                    "frame": i,
                    "rgb": [120, 110, 98],
                }
                pairs.append((a, dict(a, camera="B", rgb=[136, 126, 114])))
        self.assertEqual(ga.series(pairs)["status"], "review")
        self.assertEqual(ga.series(pairs[:3])["status"], "hold")
        self.assertEqual(ga.series(pairs[:3] * 3)["status"], "hold")
        for a, b in pairs:
            b["rgb"] = a["rgb"]
        self.assertEqual(ga.series(pairs)["status"], "stable")
        pairs[-1][1]["light"] = "shade"
        self.assertEqual(ga.series(pairs)["status"], "hold")

    def test_multiple_steps(self):
        d = np.repeat(np.array([0] * 10 + [18] * 10 + [-5] * 10)[:, None], 3, axis=1)
        shifts = gt.smooth(
            d, [(10, 30, "exposure_step"), (20, 30, "exposure_step")], []
        )
        np.testing.assert_allclose(shifts + d, 0, atol=1e-5)
        with self.assertRaises(ValueError):
            gt.smooth(d, [(10, 30, "exposure_step")], [15])

    def test_lighting_intent_requires_reason(self):
        from color_consistency import compare

        im = np.full((32, 32, 3), 90, np.uint8)
        rows = [{"id": "wall", "frames": 1, "anchor": "wall", "skin": False}]
        intent = {"wall": {"lighting_bias": "green"}}
        with self.assertRaises(ValueError):
            compare([(im, im)], rows, intent=intent)
        intent["wall"]["reason"] = "stage lighting"
        self.assertEqual(
            compare([(im, im)], rows, intent=intent)["lighting_bias"], {"0": "green"}
        )

    def test_marked_pair_files(self):
        import tempfile
        from pathlib import Path

        import av

        with tempfile.TemporaryDirectory() as folder:
            files = []
            for camera, value in (("A", 92), ("B", 110)):
                path = Path(folder) / (camera + ".mov")
                with av.open(str(path), "w") as container:
                    stream = container.add_stream("libx264", rate=30)
                    v = stream.cctx
                    v.width, v.height, v.pix_fmt = 48, 24, "yuv420p"
                    v.color_range = v.colorspace = v.color_trc = v.color_primaries = 1
                    for _ in range(3):
                        data = np.full((24, 48, 3), value, np.uint8)
                        container.mux(
                            stream.encode(
                                av.VideoFrame.from_ndarray(data, format="rgb24")
                            )
                        )
                    container.mux(stream.encode())
                files.append(path)
            marks = [
                [
                    {
                        "camera": c,
                        "frame": i,
                        "subject": s,
                        "light": "cloud",
                        "box": [u, 0, u + 10, 12],
                    }
                    for c in ("A", "B")
                ]
                for i in range(3)
                for s, u in zip(("road", "roof", "wall"), (0, 12, 24), strict=True)
            ]
            report = ga.compare_marks(files, marks)
            self.assertEqual(report["status"], "review")
            self.assertTrue(report["coherent"])
            marks[0][0]["frame"] = 9
            with self.assertRaisesRegex(ValueError, "Missing"):
                ga.compare_marks(files, marks)

    def test_intent_resets_at_cut(self):
        from critic_evidence import source_report

        a = np.tile(np.arange(36, 100, dtype=np.uint8)[None, :, None], (96, 1, 3)) + [
            0,
            13,
            0,
        ]
        r = source_report([(a, a)] * 32, 30, [16], lighting={"0": "green"})
        self.assertEqual(
            r["shadow_review"], [{"start": 16, "end": 32, "bias": "green"}]
        )
