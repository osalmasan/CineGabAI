from pathlib import Path
import sys
import unittest
import numpy as np

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/resolve-colorist/scripts")
)
from tonal import measure_luma, summarize
from camera_match import compare
from pipeline import add_review


def ramp(a, b):
    return np.tile(np.linspace(a, b, 256, dtype=np.float32), (32, 1))


class Tonal(unittest.TestCase):
    def assess(self, y, intent=None):
        return summarize([measure_luma(y)] * 3, intent)

    def test_raised_floor_and_flat_contrast(self):
        report = self.assess(ramp(18, 44))
        self.assertIn("raised floor", report["holds"])
        self.assertIn("weak separation", report["holds"])
        self.assertEqual(report["median"]["dark_pct"], 0)
        self.assertFalse(self.assess(ramp(3, 95))["holds"])

    def test_clipped_shadows_and_bright_plateau(self):
        data = ramp(-10, 112).clip(0, 100)
        flags = self.assess(data)["holds"]
        self.assertIn("shadow pileup", flags)
        self.assertIn("highlight plateau", flags)

    def test_brightness_without_clipping(self):
        y = ramp(3, 75)
        y[:10] = ramp(90, 97)[:10]
        result = self.assess(y)
        self.assertIn("dominant highlights", result["holds"])
        self.assertNotIn("highlight plateau", result["holds"])

    def test_intent_only_excuses_selected_aesthetics(self):
        intent = {"preserve": ["raised floor", "weak separation"], "reason": "Sea mist"}
        self.assertFalse(self.assess(ramp(20, 42), intent)["holds"])
        self.assertIn(
            "highlight plateau",
            self.assess(ramp(30, 140).clip(0, 100), intent)["holds"],
        )
        for invalid in [
            {"preserve": ["raised floor"]},
            {"preserve": ["highlight plateau"], "reason": "style"},
        ]:
            with self.assertRaises(ValueError):
                self.assess(ramp(3, 80), invalid)

    def test_transient_not_averaged_away(self):
        a = measure_luma(ramp(2, 92))
        b = measure_luma(ramp(2, 150).clip(0, 100))
        result = summarize([a, b, a, a, a])
        self.assertIn("highlight plateau", result["holds"])
        self.assertEqual(result["events"]["highlight plateau"]["first"], 1)

    def test_look_blocks_weak_anchor_even_after_review(self):
        a = np.repeat((ramp(3, 93) * 2.55).astype("uint8")[:, :, None], 3, axis=2)
        before = np.stack([a] * 4)
        after = before.copy()
        after[:2] = np.maximum(after[:2], 42)
        plan = [
            dict(
                id=i,
                frames=2,
                faces="none",
                scene="pier",
                look_anchor=i == 0,
                check=[[j, 128, 10, 2] for j in (i, i + 1)],
                crop=[0, 0, 1, 1],
            )
            for i in (0, 2)
        ]
        report = compare(before, after, plan, stage="look", batch=True)
        add_review(report, plan)
        item = report["shots"][0]["tonal"]
        self.assertIn("raised floor", item["introduced"])
        self.assertTrue(report["tonal_holds"])
        self.assertIsNone(report["scenes"][0]["anchor"])
        self.assertEqual(report["shots"][1]["rejected_anchor"], 0)

    def test_rolloff_loss_before_clipping(self):
        from tonal import review

        before = measure_luma(ramp(2, 99))
        after = measure_luma(np.minimum(ramp(2, 99), 91))
        report = {"shots": [{"id": "a"}]}
        review(report, [{"frames": 2}], [([before] * 2, [after] * 2)])
        self.assertIn([0, "shoulder compression"], report["tonal_holds"])

    def test_detail_wiped_by_styling(self):
        from tonal import review

        a = ramp(1, 90)
        a[:8, ::2] = 88
        a[:8, 1::2] = 96
        b = a.copy()
        b[:8, :] = 92
        report = {"shots": [{"id": "a"}]}
        review(report, [{"frames": 1}], [([measure_luma(a)], [measure_luma(b)])])
        self.assertIn([0, "highlight texture loss"], report["tonal_holds"])

    def test_persistent_dark_floor_does_not_require_pure_black(self):
        self.assertNotIn("raised floor", self.assess(ramp(7, 95))["holds"])

    def test_subtle_bright_detail_flattened_even_below_one_ire(self):
        from tonal import review

        y = ramp(1, 90)
        y[:8, ::2] = 91
        y[:8, 1::2] = 91.5
        z = y.copy()
        z[:8, :] = 91.25
        report = {"shots": [{"id": "a"}]}
        review(report, [{"frames": 1}], [([measure_luma(y)], [measure_luma(z)])])
        self.assertIn([0, "highlight texture loss"], report["tonal_holds"])
