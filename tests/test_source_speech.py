import unittest
from unittest.mock import patch
import numpy as np
import creative_review as cr
import skin_review as sr
import sound_design as sd


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.a = np.full((100, 100, 3), [170, 130, 110], float) + np.random.default_rng(
            4
        ).normal(0, 14, (100, 100, 1))
        self.b = self.a * 0.45 + (self.a @ sr.Y)[:, :, None] * 0.55

    def test_structure_and_skin(self):
        self.assertTrue(sr.source_match(self.a, self.b))
        self.assertFalse(sr.source_match(self.a, np.roll(self.b, 6, axis=0)))
        self.b[50:65, 20:40] = 120
        self.assertFalse(sr.source_match(self.a, self.b))
        self.assertFalse(sr.source_match(self.a[:35], self.a[:35]))
        self.assertFalse(sr.source_match(self.a[:, :, ::-1], self.a[:, :, ::-1]))

    def test_confirm_or_abstain(self):
        rows = [
            dict(box=[0, 0, 90, 90], cheeks_visible=False, kind="local_chroma_loss")
            for i in range(3)
        ]
        with patch(
            "qwen_review.infer", return_value=(["PERSON", "COVERED", "unclear"], {})
        ) as worker:
            sr.check_sources(rows, [b"x"] * 3, "/local/test")
        self.assertEqual(str(worker.call_args.kwargs["folder"]), "/local/test")
        self.assertEqual(
            [r.get("source_assisted", False) for r in rows], [True, False, False]
        )
        self.assertFalse(rows[0]["cheeks_visible"])


class SpeechTests(unittest.TestCase):
    def setUp(self):
        self.t = np.arange(48000) / 48000
        self.signal = np.repeat(
            (0.04 * np.sin(2 * np.pi * 700 * self.t))[:, None], 2, axis=1
        )

    def test_competition(self):
        for gain, flag in [(0, False), (0.1, False), (1, True), (4, True)]:
            r = sd.speech_review(
                dict(Dialogue=self.signal, Music=gain * self.signal), 30
            )
            self.assertEqual(bool(r["incidents"]), flag)

    def test_no_speech_and_no_overlap(self):
        a = self.signal
        for stems in [
            dict(Music=a),
            dict(Dialogue=a * 0, Music=a),
            dict(
                Dialogue=a,
                Music=np.repeat(np.sin(2 * np.pi * 60 * self.t)[:, None], 2, axis=1),
            ),
            dict(Location=a, Music=a),
        ]:
            self.assertFalse(sd.speech_review(stems, 30)["incidents"])

    def test_marked_voice_and_prompt(self):
        r = sd.speech_review(
            dict(Location=self.signal, Music=self.signal), 30, voices=[[12, 30]]
        )
        self.assertEqual(r["incidents"][0]["start"], 12)
        d = cr.prompts(dict(frames=30, design=dict(speech=r)), {})
        self.assertTrue(any(q["topic"] == "speech" for q in d["questions"]))

    def test_auto_and_unavailable(self):
        s = dict(Location=self.signal, Music=self.signal)
        with patch("sound_design.location_speech", return_value=[[0, 30]]):
            self.assertTrue(sd.speech_review(s, 30, location="local.wav")["incidents"])
        with patch("sound_design.location_speech", return_value=None):
            r = sd.speech_review(s, 30, location="local.wav")
            self.assertFalse(r["incidents"])
            self.assertEqual(r["location_status"], "unavailable")

    def test_gap(self):
        b = self.signal.copy()
        b[19200:28800] = 0
        r = sd.speech_review(dict(Dialogue=self.signal, Music=b), 30)
        self.assertEqual(
            [(a["start"], a["end"]) for a in r["incidents"]], [(0, 12), (18, 30)]
        )

    def test_channel_cancellation_is_not_speech_competition(self):
        voice = self.signal.copy()
        voice[:, 1] *= -1
        result = sd.speech_review(dict(Dialogue=voice, Music=self.signal), 30)
        self.assertEqual(result["incidents"], [])

    def test_markers_skip_classifier(self):
        with patch("sound_design.location_speech") as classifier:
            r = sd.speech_review(
                dict(Location=self.signal, Music=self.signal),
                30,
                voices=[[0, 30]],
                location="local.wav",
            )
        classifier.assert_not_called()
        self.assertEqual(r["location_status"], "marked")
        self.assertTrue(r["incidents"])

    def test_missing_swift(self):
        with (
            patch("sound_design.sys.platform", "darwin"),
            patch("sound_design.subprocess.run", side_effect=FileNotFoundError),
        ):
            self.assertIsNone(sd.location_speech("missing.wav", 30))


class SourceRouting(unittest.TestCase):
    def test_recovery_does_not_bypass_alignment(self):
        import critic_evidence as ce

        source = np.tile(np.arange(40, 200), (96, 1))
        source = np.stack([source + 14, source, source - 6], axis=2)
        checks = [
            dict(
                frame=i,
                box=[10, 10, 90, 90],
                kind="local_chroma_loss",
                source_assisted=True,
                cheeks_visible=False,
            )
            for i in range(2)
        ]
        report = ce.source_report(
            [(source, source), (source, source[:, ::-1])], 30, face_checks=checks
        )
        self.assertEqual(
            [v["kind"] for v in report["cheeks"]], ["local_chroma_loss", "unavailable"]
        )
        self.assertFalse(report["cheeks"][0]["cheeks_visible"])
        self.assertEqual(report["unverified_regions"], [])
