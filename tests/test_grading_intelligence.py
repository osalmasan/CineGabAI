import unittest
from copy import deepcopy

import grading_intelligence as gi


def reading():
    return dict(
        frame=4,
        source="render",
        waveform=[4, 40, 90],
        black=0,
        clipped=0,
        neutral="wall",
        rgb=[42, 42, 42],
        skin=[359, 0.12],
    )


class ScopeReview(unittest.TestCase):
    def test_wrap_and_intent(self):
        prior = reading()
        now = dict(prior, skin=[1, 0.12], rgb=[60, 45, 40], lighting_intent="sunset")
        review = gi.interpret(now, prior)
        self.assertEqual(review["delta"]["skin_deg"], 2)
        self.assertIn("check_neutral_under_intended_light", review["checks"])
        self.assertEqual(review["lighting_intent"], "sunset")
        self.assertEqual(review["neutral_spread_pct"], 20)

    def test_incompatible_and_weak(self):
        for change in (dict(frame=3), dict(source="native")):
            report = gi.interpret(dict(reading(), **change), reading())
            self.assertNotIn("delta", report)
            self.assertIn("align_control", report["checks"])
        result = gi.interpret(dict(reading(), rgb=None, skin=[99, 0]), reading())
        self.assertNotIn("skin_deg", result["delta"])
        self.assertIn("hold_global_wb", result["checks"])
        self.assertIn("verify_skin_sample", result["checks"])

    def test_no_skin_and_changed_endpoints(self):
        prior = reading()
        del prior["skin"]
        result = gi.interpret(dict(prior, clipped=0.02, black=0.02), prior)
        self.assertIn("inspect_highlights", result["checks"])
        self.assertIn("inspect_shadows", result["checks"])
        self.assertNotIn("skin_deg", result["delta"])


class ReferenceStudy(unittest.TestCase):
    def test_pair_hypotheses_require_supported_bins(self):
        profile = {
            "mode": "paired",
            "curves": {
                "lum_vs_sat": [None, 0.001, 0, None, -0.04],
                "sat_vs_sat": [None, None, 0.06, None, None],
                "hue_vs_hue_deg": [None, None, 5, None, None, None],
            },
        }
        ideas = gi.hypotheses(profile)
        self.assertEqual({i["goal"] for i in ideas}, {"color_by_tone", "rotate_hue"})
        self.assertEqual(gi.hypotheses(dict(profile, mode="appearance")), [])


class Trials(unittest.TestCase):
    def setUp(self):
        box = dict(
            samples=100,
            angle_deg=359,
            mean_vector_radius=0.12,
            ceiling_rgb=[0] * 3,
            floor_rgb=[0] * 3,
        )
        self.a = dict(
            decision="preserve",
            regions={
                k: dict(median_pct=40, pixels=100) for k in ("frame", "sky", "person")
            },
            scopes=dict(regions={k: deepcopy(box) for k in ("frame", "sky", "person")}),
        )
        self.b = deepcopy(self.a)
        self.request = dict(
            goal="rotate_hue", direction="increase", target="sky", protect=["person"]
        )

    def test_all_recipes_and_clean(self):
        self.assertEqual(len({v["curve"] for v in gi.RECIPES.values()}), 7)
        self.assertIsNone(gi.plan("preserve"))
        for goal, recipe in gi.RECIPES.items():
            self.assertEqual(gi.plan(goal)["curve"], recipe["curve"])
        with self.assertRaises(ValueError):
            gi.plan("style")

    def test_target_and_spill(self):
        self.b["scopes"]["regions"]["sky"]["angle_deg"] = 1
        result = gi.compare(self.request, self.a, self.b)
        self.assertEqual(result["target_delta"], 2)
        self.assertEqual(result["checks"], [])
        self.b["regions"]["person"]["median_pct"] = 49
        self.b["scopes"]["regions"]["frame"]["ceiling_rgb"][0] = 1
        self.b["decision"] = "hold"
        result = gi.compare(self.request, self.a, self.b)
        self.assertIn("person:luma", result["checks"])
        self.assertIn("frame:ceiling_rgb", result["checks"])
        self.assertEqual(result["status"], "hold")

    def test_no_effect_and_neutral(self):
        self.assertIn(
            "target_direction", gi.compare(self.request, self.a, self.b)["checks"]
        )
        self.b["scopes"]["regions"]["sky"]["angle_deg"] = None
        self.assertIn(
            "target_unverified", gi.compare(self.request, self.a, self.b)["checks"]
        )
