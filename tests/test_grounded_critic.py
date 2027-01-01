import unittest

import numpy as np

import creative_review as cr
import critic_evidence as ce
import grounding as g
import sound_design as sd


class Grounding(unittest.TestCase):
    def test_single_person_not_counted_across_time(self):
        label = '["water","yes","center"]'
        r = g.describe([0, 4, 8], [label] * 3, [15, 5])
        self.assertEqual(r["scene"], "water")
        self.assertEqual(r["person_frames"], [0, 4, 8])
        self.assertNotIn("three", r["visual"])
        self.assertEqual(r["change"], "visible")

    def test_rejected_text_and_unsupported_action(self):
        r = g.describe(
            [1, 2, 3],
            [
                "Passenger exits. BUY NOW",
                '["street","yes","left"]',
                '["train","no","right"]',
            ],
            [0, 0],
        )
        self.assertEqual(r["scene"], "uncertain")
        self.assertNotIn("BUY", str(r))
        self.assertEqual(r["change"], "no measurable change at samples")

    def test_duplicate_frame_is_not_confirmation(self):
        r = g.describe([2, 2, 2], ['["road","no","unknown"]'] * 3, [0, 0])
        self.assertEqual(r["scene"], "uncertain")

    def test_independent_body_conflict(self):
        w = g.describe([0, 4, 8], ['["road","no","unknown"]'] * 3, [0, 0])
        evidence = g.coverage([w], [], {4: 1}, [], [])
        self.assertEqual(evidence[0]["status"], "body without validated skin")
        self.assertTrue(evidence[0]["conflict"])

    def test_invalid_box(self):
        for box in [
            [-0.4, 0.1, 0.7, 0.8],
            [0.1, 0.2, 0.4, float("nan")],
            [1, 2],
            ["x", 0, 1, 1],
        ]:
            self.assertIsNone(ce.face(np.zeros((100, 100, 3), "uint8"), box, 0))

    def test_validated_face_only(self):
        w = g.describe([0, 4, 8], ['["road","yes","left"]'] * 3, [1, 2])
        for screen, skin, status in [
            ("person", None, "person without validated skin"),
            ("object", {}, "person without validated skin"),
            ("person", {"chroma": 10}, "sampled cheeks"),
        ]:
            r = g.coverage([w], [dict(frame=4, screen=screen, skin=skin)], {}, [], [])
            self.assertEqual(r[0]["status"], status)

    def test_unavailable_and_tiny(self):
        w = g.describe([0, 4, 8], ["bad"] * 3, [2, 1])
        self.assertEqual(
            g.coverage([w], [], {}, [4], [])[0]["status"], "detector unavailable"
        )
        self.assertEqual(
            g.coverage([w], [], {}, [], [8])[0]["status"], "small or invalid face"
        )

    def test_prompt_gate(self):
        report = dict(
            frames=60,
            cuts=[],
            design=dict(audibility=[dict(frame=30, role="Ambience", risk=True)]),
        )
        metrics = dict(
            coverage=[
                dict(frame=15, status="body without validated skin", conflict=True)
            ]
        )
        d = cr.prompts(report, metrics)
        ids = {q["id"] for q in d["questions"]}
        self.assertTrue({"skin-15", "listening-30"} <= ids)
        with self.assertRaises(ValueError):
            cr.answers(
                d, {k: "Checked the moment at speed." for k in ids if k != "skin-15"}
            )


class Sound(unittest.TestCase):
    def test_overlap_and_separation(self):
        f = lambda hz: np.repeat(
            np.sin(np.arange(48000)[:, None] * 2 * np.pi * hz / 48000), 2, axis=1
        )
        for bed, gain, risk in [(500, 0.1, True), (500, 1, False), (4000, 0.1, False)]:
            r = sd.audibility(dict(Ambience=gain * f(500), Music=f(bed)), 30)
            self.assertEqual(r[0]["risk"], risk)

    def test_mono_and_silence(self):
        a = np.ones((48000, 2)) * 0.06
        self.assertEqual(sd.audibility(dict(Music=a, Location=a * 0), 30), [])
        a[:, 1] *= -1
        self.assertTrue(sd.audibility(dict(Location=a), 30)[0]["mono_risk"])

    def test_truncated_stems(self):
        with self.assertRaises(ValueError):
            sd.audibility(dict(Ambience=np.ones((10, 2)), Music=np.ones((8, 2))), 30)


class Coverage(unittest.TestCase):
    def test_hand_and_unavailable_body_detector(self):
        w = g.describe([0, 4, 8], ["bad"] * 3, [0, 1])
        row = g.coverage([w], [], {"0": None}, [], [], [4])[0]
        self.assertEqual(row["frame"], 4)
        self.assertEqual(row["unavailable"], [0])
        self.assertEqual(row["status"], "hand without validated skin")

    def test_missing_skin_even_when_both_detectors_miss(self):
        metrics = dict(
            continuity=dict(issues=[dict(kind="unverified skin", start=2, end=9)])
        )
        questions = cr.prompts(dict(frames=15, cuts=[]), metrics)["questions"]
        self.assertIn("skin-5", [q["id"] for q in questions])

    def test_brief_overlap_is_not_sustained(self):
        a = np.ones((48000, 2)) * 0.03
        music = np.zeros_like(a)
        music[:9600] = a[:9600] * 10
        self.assertFalse(sd.audibility(dict(Location=a, Music=music), 30)[0]["risk"])

    def test_cheeks_without_controls_require_inspection(self):
        w = g.describe([0, 4, 8], ['["road","yes","left"]'] * 3, [5, 4])
        faces = [
            dict(
                frame=4,
                screen="person",
                skin={"chroma": 10},
                color_status="insufficient comparable shots",
            )
        ]
        rows = g.coverage([w], faces, {}, [], [])
        questions = cr.prompts(dict(frames=10, cuts=[]), dict(coverage=rows))[
            "questions"
        ]
        self.assertIn("skin-4", [q["id"] for q in questions])
