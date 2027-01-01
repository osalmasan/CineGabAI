import unittest
from unittest.mock import patch

import numpy as np

import av_critic as avc
import creative_review as cr
import grade_evidence as ge
import skin_review as sr
import sound_design as sd


class Incidents(unittest.TestCase):
    def test_separated_and_simultaneous(self):
        a = np.ones((9600 * 9, 2)) * 0.03
        bed = a * 10
        for i in [0, 1, 5, 6]:
            a[i * 9600 : (i + 1) * 9600, 1] *= -1
        a[19200:48000] = 0
        bed[67200:] = 0
        rows = sd.audibility({"Location": a, "Music": bed}, 30)
        events = rows[0]["incidents"]
        for kind in ("mask", "mono"):
            self.assertEqual(
                [(e["start"], e["end"]) for e in events if e["kind"] == kind],
                [(0, 12), (30, 42)],
            )
        report = dict(frames=54, design=dict(audibility=rows))
        ids = [q["id"] for q in cr.prompts(report, {})["questions"]]
        self.assertEqual(len([i for i in ids if i.startswith("listening-")]), 2)

    def test_initial_short_overlap_and_tail(self):
        a = np.ones((9600 * 4 + 3200, 2)) * 0.02
        b = a * 10
        b[9600:28800] = 0
        events = sd.audibility({"Location": a, "Music": b}, 30)[0]["incidents"]
        self.assertEqual([(e["start"], e["end"]) for e in events], [(18, 26)])

    def test_resume_vs_cut(self):
        a = np.tile(np.arange(0, 240, 4), (50, 1))
        b = a.copy()
        b[:, :15] += 80

        def run(z):
            return avc.picture_stats([a] * 21 + [z] * 5, 30)

        r = run(b)
        self.assertEqual(r["cuts"], [])
        self.assertEqual(r["resumes"], [21])
        self.assertIn("resume-21", {q["id"] for q in cr.prompts(r, {})["questions"]})
        self.assertEqual(run(240 - a)["cuts"], [21])
        self.assertEqual(avc.picture_stats([a] * 8 + [b] * 6, 30)["cuts"], [8])

    def test_covered(self):
        r = dict(skin={"chroma": 10}, frame=3, box=[0, 0, 100, 100])
        with patch("qwen_review.infer", return_value=(["COVERED"], {})):
            sr.screen([r], [b"crop"], "qwen")
        self.assertEqual(r["screen"], "person")
        self.assertIsNone(r["skin"])
        self.assertFalse(r["cheeks_visible"])

    def test_inner_bilateral(self):
        a = np.full((200, 200, 3), 130, np.uint8)
        a[50:150, 50:150] = [173, 126, 106]
        b = a.copy()
        b[101:114, 80:90] = [166, 128, 112]
        self.assertEqual(ge.cheeks(a, b, [50, 50, 150, 150])["kind"], "measured")
        b[101:114, 110:120] = [166, 128, 112]
        self.assertEqual(
            ge.cheeks(a, b, [50, 50, 150, 150])["kind"], "local_chroma_loss"
        )

    def test_source_priority_by_box(self):
        a = dict(frame=4, box=[1, 2, 3, 4])
        b = dict(frame=4, box=[2, 2, 4, 4])
        m = dict(
            comparisons=dict(lower_chroma=[a, b]),
            source_color=dict(
                cheeks=[dict(a, kind="measured"), dict(b, kind="unavailable")]
            ),
        )
        sr.prioritize(m)
        self.assertEqual(m["comparisons"]["lower_chroma"], [b])
        self.assertEqual(m["comparisons"]["source_checked"], [a])

    def test_source_prompt(self):
        m = dict(source_color=dict(cheeks=[dict(frame=8, kind="local_chroma_loss")]))
        self.assertIn(
            "skin-8", {q["id"] for q in cr.prompts(dict(frames=12), m)["questions"]}
        )

    def test_small_face_person_is_not_skin_evidence(self):
        r = dict(skin={"chroma": 10}, frame=3, box=[0, 0, 43, 43])
        with patch("qwen_review.infer", return_value=(["PERSON"], {})):
            sr.screen([r], [b"crop"], "qwen")
        self.assertEqual(r["screen"], "person")
        self.assertFalse(r["cheeks_visible"])
        self.assertIsNone(r["skin"])

    def test_end_hold_no_cut_or_resume(self):
        a = np.zeros((20, 20))
        report = avc.picture_stats([a] * 20, 30)
        self.assertEqual(report["resumes"], [])
        self.assertEqual(report["cuts"], [])

    def test_global_color_shift_not_selective(self):
        a = np.full((160, 160, 3), [164, 124, 110], np.uint8)
        b = a.copy()
        b[:] = [155, 126, 118]
        self.assertEqual(ge.cheeks(a, b, [30, 30, 130, 130])["kind"], "measured")

    def test_shared_peak_keeps_each_role_and_range(self):
        rows = [
            dict(role=name, incidents=[dict(kind="mask", start=3, frame=9, end=15)])
            for name in ["Location", "Ambience"]
        ]
        d = cr.prompts(dict(frames=30, design=dict(audibility=rows)), {})
        q = next(q for q in d["questions"] if q["id"] == "listening-9")
        self.assertEqual([i["role"] for i in q["intervals"]], ["Location", "Ambience"])
        self.assertEqual(q["intervals"][0]["end"], 15)

    def test_unverified_region_is_not_a_skin_verdict(self):
        m = dict(
            source_color=dict(
                unverified_regions=[dict(frame=9, kind="region_chroma_loss")]
            )
        )
        keys = {q["id"] for q in cr.prompts(dict(frames=12), m)["questions"]}
        self.assertIn("region-9", keys)
        self.assertNotIn("skin-9", keys)
