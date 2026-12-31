from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/resolve-colorist/scripts")
)
from camera_match import compare
from pipeline import add_review


class ExposureMatch(unittest.TestCase):
    def setUp(self):
        self.a = np.full((6, 240, 240, 3), 110, np.uint8)
        self.plan = [
            dict(
                id=str(i),
                scene=scene,
                frames=2,
                crop=[0, 0, 1, 1],
                check=[[j, 10, 10, 1] for j in (2 * i, 2 * i + 1)],
                faces="none",
                exposure_ref=dict(
                    name="pier", patches=[[j, 30, 30, 1] for j in (2 * i, 2 * i + 1)]
                ),
                look_anchor=i != 2,
            )
            for i, scene in enumerate(["dusk", "night", "dusk"])
        ]

    def check_stage(self, stage="match", after=None):
        report = compare(
            self.a,
            self.a if after is None else after,
            self.plan,
            stage=stage,
            batch=True,
        )
        add_review(report, self.plan)
        return report

    def test_returning_subject_mismatch_hidden_by_identical_medians(self):
        self.a[4:, 29:31, 29:31] = 140
        for stage in ("exposure", "match", "look"):
            r = self.check_stage(stage)
            self.assertIn([4, "subject exposure mismatch"], r["issues"])
            self.assertAlmostEqual(
                r["shots"][2]["exposure"]["after_delta_ire"], 3000 / 255
            )
            self.assertEqual(r["shots"][2]["exposure"]["anchor"], "0")
            self.assertEqual(r["evidence"], "Rec.709 render measurements")
        self.assertFalse(self.check_stage(after=np.full_like(self.a, 110))["issues"])

    def test_motivated_offset_keeps_backlight_and_different_scene(self):
        self.a[2:4] = 65
        self.a[4:, 29:31, 29:31] = 59
        ref = self.plan[2]["exposure_ref"]
        ref.update(offset_ire=-20, reason="turns away from sunset")
        self.assertFalse(self.check_stage()["issues"])
        ref.pop("reason")
        with self.assertRaises(ValueError):
            self.check_stage()

    def test_protected_highlight_smaller_than_global_threshold(self):
        after = self.a.copy()
        after[5, 40:42, 40:42, 0] = 255
        self.plan[2]["protect"] = [[5, 41, 41, 1]]
        self.assertIn(
            [5, "protected channel clipping"], self.check_stage(after=after)["issues"]
        )

    def test_hold_missing_and_noncomparable_evidence(self):
        self.plan[2]["exposure_ref"]["name"] = "water"
        self.assertIn(
            [4, "unverified exposure reference"], self.check_stage()["issues"]
        )
        del self.plan[2]["exposure_ref"]
        self.assertIn(
            [4, "unverified exposure reference"], self.check_stage()["issues"]
        )
        self.plan[0].pop("look_anchor")
        self.assertIn([0, "unverified exposure anchor"], self.check_stage()["issues"])

    def test_cut_jump_within_individual_anchor_tolerances(self):
        self.plan[1].update(scene="dusk", look_anchor=False)
        self.a[2:4, 29:31, 29:31] = 104
        self.a[4:, 29:31, 29:31] = 116
        self.assertIn([4, "subject cut mismatch"], self.check_stage()["issues"])

    def test_outside_active_picture(self):
        self.plan[0]["protect"] = [[1, 0, 0, 2]]
        with self.assertRaises(ValueError):
            self.check_stage()

    def test_missing_edges_do_not_prove_cut(self):
        self.plan[0]["frames"] = 4
        self.plan[0]["exposure_ref"]["patches"] = [[1, 30, 30, 1], [2, 30, 30, 1]]
        for m in self.plan[1:]:
            for row in m["check"] + m["exposure_ref"]["patches"]:
                row[0] += 2
        self.a = np.full((8, 240, 240, 3), 110, np.uint8)
        self.assertIn([0, "unverified subject edges"], self.check_stage()["issues"])

    def test_skin_reuses_tracked_patches_but_respects_hold(self):
        for m in self.plan:
            m.update(
                faces="visible",
                skin=m["exposure_ref"]["patches"],
                exposure_ref={"name": "same face", "patches": "skin"},
            )
        self.a[:, 29:31, 29:31] = [185, 130, 100]
        self.assertFalse(self.check_stage()["issues"])
        self.plan[2]["skin_hold"] = True
        self.assertIn(
            [4, "unverified exposure reference"], self.check_stage()["issues"]
        )

    def test_offset_never_suppresses_clipping(self):
        self.plan[2]["exposure_ref"].update(reason="neon", offset_ire=5)
        self.a[4:, 29:31, 29:31, 2] = 255
        self.assertIn([4, "subject channel clipping"], self.check_stage()["issues"])

    def test_moving_both_shots_cannot_hide_a_changed_match_anchor(self):
        changed = self.a.copy()
        changed[:, 29:31, 29:31] += 22
        self.assertIn(
            [0, "exposure anchor moved"], self.check_stage(after=changed)["issues"]
        )
        self.assertNotIn(
            [0, "exposure anchor moved"],
            self.check_stage("exposure", changed)["issues"],
        )

    def test_one_reference_per_subject_frame(self):
        self.plan[0]["exposure_ref"]["patches"].append([0, 50, 50, 1])
        with self.assertRaises(ValueError):
            self.check_stage()
