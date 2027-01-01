import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/resolve-colorist/scripts")
)
import pipeline

import grade_acceptance as ga


class Acceptance(unittest.TestCase):
    def test_lock(self):
        report = {"frames": 90, "cuts": [30, 45], "sha256": "a" * 64}
        state = {"proof_hash": "a" * 64, "frames": 90, "cuts": [{"frame": 30}]}
        self.assertEqual(ga.boundaries(report, state), [30])
        self.assertEqual(ga.boundaries(report, None), [30, 45])
        for changes in [
            {"frames": 91},
            {"proof_hash": "b" * 64},
            {"cuts": [{"frame": 0}]},
            {"cuts": [{"frame": 20}] * 2},
        ]:
            with self.assertRaises(ValueError):
                ga.boundaries(report, dict(state, **changes))

    def test_hlg(self):
        self.assertEqual(
            pipeline.classify((9, 18, 9), iphone=True, stream_tags=(9, 18, 9)),
            "iphone-hlg",
        )
        pipeline.verify_encoding("iphone-hlg", "hevc", "yuv420p10le", 1)
        with self.assertRaises(ValueError):
            pipeline.classify((9, 18, 9), iphone=True, stream_tags=(1, 1, 1))
        with self.assertRaises(ValueError):
            pipeline.verify_encoding("iphone-hlg", "hevc", "yuv420p10le", 2)

    def test_cast_prompt_only(self):
        a = np.tile(np.arange(50, 150)[None, :, None], (80, 1, 3))
        self.assertEqual(ga.bias(a + [13, 0, 11]), "magenta")
        self.assertEqual(ga.bias(a + [0, 13, 0]), "green")
        self.assertIsNone(ga.bias(a + [16, 8, 0]))
        self.assertIsNone(ga.bias(a))
        self.assertEqual(ga.sustained(["green"] * 8, [4], 6), [])

    def test_secondary(self):
        a = np.full((100, 100, 3), [174, 116, 99], np.uint8)
        b = a.copy()
        b[50:] = 130
        r = ga.secondary(a, b, [20, 10, 60, 50])
        self.assertEqual(r["status"], "review")
        self.assertEqual(ga.secondary(a, a, [20, 10, 60, 50])["status"], "stable")
        self.assertIsNone(ga.secondary(a, b, [20, 60, 60, 100]))
        self.assertIsNone(ga.secondary(b, b, [20, 10, 60, 50]))

    def test_match(self):
        a = {"camera": "A", "light": "sun", "subject": "stone", "rgb": [110, 102, 95]}
        b = dict(a, camera="B")
        self.assertEqual(ga.match(a, b)["status"], "stable")
        self.assertEqual(ga.match(a, dict(b, rgb=[126, 102, 95]))["status"], "review")
        for other in [
            a,
            dict(b, light="shade"),
            dict(b, subject="grass"),
            dict(b, rgb=[255] * 3),
        ]:
            self.assertEqual(ga.match(a, other)["status"], "hold")

    def test_trial(self):
        a = np.full((45, 45, 3), [151, 105, 80], np.float32)
        for b, kind in [
            (a + 16, "exposure_step"),
            (a + [12, 0, -12], "balance_drift"),
            (a.mean(2, keepdims=True) * 0.8 + a * 0.2, "reduced_chroma"),
        ]:
            r = ga.correct(a, b, kind)
            self.assertLess(abs(r - a).mean(), abs(b - a).mean())
        with self.assertRaises(ValueError):
            ga.correct(a, a, "suspected_cast")

    def test_export(self):
        ga.check_tags([1, 1, 1, 1])
        for tags in [[1, 1, 2, 2], [1, 2, 1, 1], [9, 1, 9, 18]]:
            with self.assertRaises(ValueError):
                ga.check_tags(tags)

    def test_repair_scope(self):
        from grade_trial import schedule

        s = {
            "boundaries": [30],
            "frames": 60,
            "compared": 60,
            "boundary_source": "locked",
            "changes": [{"kind": "exposure_step", "start": 15, "end": 23}],
            "candidates": [],
            "cheeks": [],
            "unverified_regions": [{"frame": 40}],
        }
        self.assertEqual(schedule(s), [(15, 30, "exposure_step")])
        with self.assertRaises(ValueError):
            schedule(dict(s, compared=59))
        with self.assertRaises(ValueError):
            schedule(dict(s, boundary_source="detected"))

    def test_matching_surface(self):
        a = np.full((24, 24, 3), 92, np.uint8)
        marks = {
            "camera": "A",
            "light": "sun",
            "subject": "card",
            "box": [0, 0, 12, 12],
        }
        self.assertEqual(ga.patch(a, marks)["rgb"], [92] * 3)
        with self.assertRaises(ValueError):
            ga.patch(a, dict(marks, box=[0, 0, 70, 70]))

    def test_missing_tags_matching_reference(self):
        from tempfile import TemporaryDirectory

        from test_playback import movie

        from playback import verify

        with TemporaryDirectory() as d:
            p = Path(d) / "unmarked.mov"
            movie(p)
            with self.assertRaisesRegex(ValueError, "BT.709"):
                verify(p, 30, 87, p, sdr=True)

    def test_marked_skin(self):
        face = np.full((48, 48, 3), [167, 124, 97], np.uint8)
        mark = {"box": [2, 4, 18, 24], "region": "arm", "validated": True}
        self.assertEqual(ga.skin_patch(face, face, mark)["status"], "stable")
        self.assertEqual(
            ga.skin_patch(face, face - [30, 0, 0], mark)["status"], "review"
        )
        self.assertEqual(
            ga.skin_patch(face, face, dict(mark, validated=False))["status"], "hold"
        )

    def test_false_cut_hides_step(self):
        from critic_evidence import source_report

        a = np.tile(np.arange(40, 200, dtype=np.uint8)[None, :, None], (96, 1, 3))
        pairs = [(a, a)] * 15 + [(a, a - 16)] * 15
        self.assertFalse(source_report(pairs, 30, [15])["changes"])
        self.assertEqual(source_report(pairs, 30, [])["changes"][0]["start"], 15)

    def test_cross_shot_signal_is_not_sustained(self):
        from critic_evidence import source_report

        a = np.tile(np.arange(40, 200, dtype=np.uint8)[None, :, None], (96, 1, 3))
        pairs = [(a + [20, 0, -20], a)] * 10
        self.assertTrue(source_report(pairs, 30)["candidates"])
        self.assertFalse(source_report(pairs, 30, [5])["candidates"])

    def test_trial_rejects_stale_source(self):
        from unittest.mock import patch

        from grade_trial import trial

        with (
            patch(
                "grade_trial.av_critic.inspect",
                return_value={"frames": 10, "sha256": "a"},
            ),
            patch("grade_trial.color_consistency.encoding"),
            patch("grade_trial.digest", return_value="other"),
            self.assertRaisesRegex(ValueError, "Stale"),
        ):
            trial(
                Path("a"),
                Path("b"),
                Path("unused.mov"),
                {"proof_hash": "a", "frames": 10, "cuts": []},
                {"source_color": {"sha256": "old"}},
            )

    def test_repeated_local_evidence(self):
        from grade_trial import schedule

        mark = {"frame": 12, "kind": "local_chroma_loss"}
        data = {
            "boundaries": [25],
            "frames": 50,
            "compared": 50,
            "boundary_source": "locked",
            "changes": [],
            "candidates": [],
            "cheeks": [mark, dict(mark, frame=30)],
        }
        self.assertFalse(schedule(data))
        data["cheeks"].append(dict(mark, frame=22))
        self.assertEqual(schedule(data), [(12, 23, "local_chroma_loss")])

    def test_hdr_preview_rejects_second_conversion(self):
        from unittest.mock import patch

        with (
            patch.object(pipeline, "detect", return_value={"profile": "iphone-sdr"}),
            self.assertRaisesRegex(ValueError, "HLG"),
        ):
            pipeline.hlg_preview(Path("source.mov"), Path("trial.mov"), "ffmpeg")
