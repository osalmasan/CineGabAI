import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/resolve-colorist/scripts'))
import false_color as fc


class StudioMatch(unittest.TestCase):
    def test_signal_and_invalid_input(self):
        np.testing.assert_allclose(fc.luma(np.eye(3)), [.2126, .7152, .0722])
        for x in [-.001, 1.01, np.nan, np.inf]:
            with self.assertRaises(ValueError):
                fc.luma(np.array([[0., 0., x]]))

    def test_custom_native_plateaus(self):
        # 16-bit full-range TIFF readings from the Studio ramp, no legend.
        plateaus = [[39959,22952,58357], [24127,28784,63367], [16030,21535,28552],
                    [16997,40859,45561], [27161,50223,39959], [60757,47563,40409],
                    [51770,51770,50002], [63150,62715,58576], [65535,55071,16030],
                    [64668,23892,23657]]
        values = np.array([.02,.07,.20,.35,.45,.55,.70,.80,.91,.99])
        np.testing.assert_allclose(fc.map_luma(values,'custom')*65535, plateaus, atol=1)
        # The crossing is closer to 4.88 than 5.0. Test both sides and center.
        rgb = fc.map_luma(np.array([3136,3200,3264])/65535, 'custom')*65535
        self.assertGreater(rgb[0,0], 39940)
        self.assertLess(rgb[2,0], 24140)
        self.assertTrue(30000 < rgb[1,0] < 35000)

    def test_guide_and_clipping(self):
        rgb = fc.map_luma(np.array([0.,.25,.4,.55,.95]),'guide')
        np.testing.assert_allclose(rgb, [[.949,.253,.958],[.345]*3,[.481,1,.346],
                                   [.932,.762,.787],[.924,.262,.196]], atol=.001)
        self.assertFalse(np.array_equal(rgb[1], fc.map_luma(np.array([.26]),'guide')[0]))
        self.assertRaises(ValueError, fc.map_luma, np.array([.5]), 'unknown')

    def test_mismatch_is_not_averaged_away(self):
        a = np.zeros((8, 8, 3), np.uint16)
        b = a.copy()
        b[1, 2, 0] = 258
        r = fc.compare(a, b)
        self.assertEqual(r['outside'], 1)
        self.assertFalse(r['pass'])
        self.assertRaises(ValueError, fc.compare, a, b[:1])

    def test_native_band_edges(self):
        y = np.arange(65536)/65535
        rgb = np.rint(fc.map_luma(y, 'custom')*65535)
        changed = np.flatnonzero(np.any(np.diff(rgb, axis=0), axis=1))
        runs = np.split(changed, np.flatnonzero(np.diff(changed)>1)+1)
        self.assertEqual([(g[0], g[-1]) for g in runs],
                         [(3136,3263),(6464,6591),(19519,19647),(26047,26175),
                          (32703,32831),(39231,39359),(49087,49214),
                          (58815,58942),(62143,62270)])

    def test_full_range_input(self):
        from tempfile import TemporaryDirectory
        from PIL import Image
        with TemporaryDirectory() as folder:
            path = Path(folder)/'patch.png'
            Image.new('RGB',(24,24),(64,128,255)).save(path)
            rgb = fc.read(path)
            np.testing.assert_array_equal(rgb[0,0], [64*257,128*257,65535])
            output, report = fc.analyze(rgb,'guide')
            self.assertEqual(output.shape,rgb.shape)
            self.assertEqual(report['below_10_pct'],0)
            self.assertEqual(report['at_least_95_pct'],0)


class ExposureDecisions(unittest.TestCase):
    def test_guide_edges_and_one_code_miss(self):
        ramp = np.arange(65536, dtype=np.uint16).reshape(256, 256)
        mapped, _ = fc.analyze(np.repeat(ramp[..., None], 3, axis=2), "guide")
        for name, edge in [("warm", 54421), ("red", 59968), ("solid", 60990)]:
            self.assertEqual(np.flatnonzero(fc.warnings(mapped)[name])[0], edge)
        native = np.array([[[62000, 161 * 257, 10000]]], np.uint16)
        pred = native.copy()
        pred[0, 0, 1] += 1
        result = fc.compare(pred, native, guide=True)
        self.assertFalse(result["pass"])
        self.assertEqual(result["warnings"]["red"]["missed"], 1)

    def test_motivated_shadow_and_protected_detail(self):
        rgb = np.full((32, 32, 3), 23000, np.uint16)
        rgb[:, 16:] = 62000
        spec = dict(
            regions={"subject": [0, 0, 16, 32], "background": [16, 0, 16, 32]},
            anchor_pct=45,
            offset_pct=-10,
        )
        report = fc.assess(rgb, spec)
        self.assertEqual(report["decision"], "review")
        self.assertNotIn("subject_below_anchor", report["reasons"])
        self.assertEqual(report["regions"]["background"]["red"], 512)
        spec["offset_pct"] = 0
        self.assertIn("subject_below_anchor", fc.assess(rgb, spec)["reasons"])
        self.assertEqual(fc.assess(rgb[:, :16], {})["decision"], "review")
        self.assertEqual(
            fc.assess(
                rgb[:, :16], dict(regions={"subject": [0, 0, 16, 32]}, anchor_pct=35)
            )["decision"],
            "preserve",
        )
        with self.assertRaises(ValueError):
            fc.assess(rgb, dict(regions={"subject": [-1, 0, 32, 32]}))

    def test_precision_and_horizontal_damage(self):
        for a in [
            np.arange(256, dtype=np.uint16) * 257,
            np.arange(1024, dtype=np.uint16) * 64,
        ]:
            with self.assertRaises(ValueError):
                fc.validate_precision(np.repeat(a[:, None, None], 3, axis=2))
        a = np.random.default_rng(5).integers(0, 65535, (200, 400, 3), dtype=np.uint16)
        fc.validate_precision(a)
        a[45:100] = 2827
        with self.assertRaises(ValueError):
            fc.validate_precision(a)

    def test_strict_tiff_and_display_confirmation(self):
        from tempfile import TemporaryDirectory
        from PIL import Image

        with TemporaryDirectory() as folder:
            tiff = Path(folder) / "test.tif"
            Image.new("RGB", (64, 64), (70, 150, 200)).save(tiff)
            with self.assertRaisesRegex(ValueError, "Confirm"):
                fc.check(dict(tiff=tiff))
            with self.assertRaisesRegex(ValueError, "RGB16"):
                fc.check(dict(tiff=tiff, rec709_g24=True))
            Image.new("RGB", (64, 64)).save(tiff, "PNG")
            with self.assertRaisesRegex(ValueError, "TIFF content"):
                fc.precision_read(tiff)

    def test_ceiling_and_warning_are_distinct(self):
        a = np.full((4, 4, 3), 32000, np.uint16)
        a[0, 0] = [65535, 0, 0]
        r = fc.assess(a, dict(regions={"subject": [0, 0, 4, 4]}, anchor_pct=49))
        self.assertEqual(r["regions"]["frame"]["red"], 0)
        self.assertIn("frame_channel_ceiling", r["reasons"])
        self.assertEqual(r["decision"], "review")


class LightingIntent(unittest.TestCase):
    def setUp(self):
        self.rgb = np.full((100, 100, 3), 26000, np.uint16)
        self.spec = dict(regions=dict(subject=[0, 0, 10, 10]), anchor_pct=40)

    def test_small_specular_and_large_highlight(self):
        self.rgb[98:, 98:] = 65535
        r = fc.assess(self.rgb, self.spec)
        self.assertEqual(r["decision"], "preserve")
        self.assertEqual(r["regions"]["frame"]["red"], 4)
        self.assertIn("frame_red_warning", r["observations"])
        self.rgb[30:, :] = 62000
        self.assertEqual(fc.assess(self.rgb, self.spec)["decision"], "review")

    def test_window_does_not_excuse_protected_detail_or_a_clipped_subject(self):
        self.rgb[40:70, 50:70] = 63000
        self.spec["regions"]["light_source"] = [50, 40, 20, 30]
        self.assertEqual(fc.assess(self.rgb, self.spec)["decision"], "preserve")
        self.spec["regions"]["protected"] = [50, 40, 10, 10]
        self.assertEqual(fc.assess(self.rgb, self.spec)["decision"], "review")
        del self.spec["regions"]["protected"]
        self.rgb[:3, :3] = 65535
        self.assertIn(
            "subject_channel_ceiling", fc.assess(self.rgb, self.spec)["reasons"]
        )

    def test_dark_reference_and_actual_shadow_loss(self):
        self.rgb[:10, :10] = 5200
        self.spec["anchor_pct"] = 8
        self.assertEqual(fc.assess(self.rgb, self.spec)["decision"], "preserve")
        self.rgb[0, :10] = 0
        self.assertIn(
            "subject_shadow_detail", fc.assess(self.rgb, self.spec)["reasons"]
        )
        self.spec["anchor_pct"] = 35
        self.assertIn("subject_below_anchor", fc.assess(self.rgb, self.spec)["reasons"])

    def test_small_protected_sky_warning_vs_near_white_loss(self):
        self.spec["regions"]["protected"] = [50, 40, 10, 10]
        self.rgb[40:50, 50:60] = 60150
        r = fc.assess(self.rgb, self.spec)
        self.assertEqual(r["decision"], "preserve")
        self.assertEqual(r["regions"]["protected"]["warm"], 100)
        self.rgb[40:50, 50:60] = 65400
        self.assertEqual(fc.assess(self.rgb, self.spec)["decision"], "review")

    def test_silhouette_needs_contrast_and_never_masks_shadow_loss(self):
        self.spec.update(anchor_pct=8, silhouette=True)
        self.rgb[:10, :10] = 8000
        self.assertEqual(fc.assess(self.rgb, self.spec)["decision"], "preserve")
        self.rgb[10:] = 8500
        self.assertIn(
            "check_silhouette_separation", fc.assess(self.rgb, self.spec)["reasons"]
        )
        self.rgb[10:] = 28000
        self.rgb[0, :10] = 0
        self.assertIn(
            "subject_shadow_detail", fc.assess(self.rgb, self.spec)["reasons"]
        )
        self.spec["silhouette"] = "yes"
        with self.assertRaises(ValueError):
            fc.assess(self.rgb, self.spec)

    def test_marked_light_cannot_hide_unrelated_warnings(self):
        self.spec["regions"]["light_source"] = [50, 40, 20, 30]
        self.rgb[40:70, 50:70] = 63000
        self.rgb[80:, :] = 63000
        self.assertEqual(fc.assess(self.rgb, self.spec)["decision"], "review")
        self.spec["regions"]["light_source"] = [0, 0, 100, 100]
        with self.assertRaises(ValueError):
            fc.assess(self.rgb, self.spec)
