from resolve_edition import Edition
import unittest
from unittest.mock import Mock

import roto

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None


class Native(unittest.TestCase):
    def setUp(self):
        self.enterContext(Edition("studio","studio").active())

    def test_simple_masks_never_start_magic(self):
        clip, comp = Mock(), Mock()
        with self.assertRaisesRegex(ValueError, "Power Window"):
            roto.magic(clip, seeded=True)
        with self.assertRaisesRegex(ValueError, "Polygon"):
            roto.branch(comp, "person")
        clip.CreateMagicMask.assert_not_called()
        comp.AddTool.assert_not_called()
        roto.branch(comp, "person", complex_edge=True)
        comp.AddTool.assert_called_once_with("MagicMask", -1, -1)

    def test_local_correction_route(self):
        self.assertEqual(roto.mask_route(), "Power Window")
        self.assertEqual(roto.mask_route(complex_edge=True), "Magic Mask")
        self.assertEqual(roto.mask_route(composite=True), "Fusion Polygon")

    def test_seed(self):
        clip = Mock()
        with self.assertRaises(ValueError):
            roto.magic(clip, seeded=False, complex_edge=True)
        clip.CreateMagicMask.assert_not_called()
        clip.CreateMagicMask.return_value = False
        with self.assertRaises(RuntimeError):
            roto.magic(clip, seeded=True, complex_edge=True)
        clip.CreateMagicMask.assert_called_once_with("BI")
        roto.magic(clip, seeded=True, regenerate=True, complex_edge=True)
        clip.RegenerateMagicMask.assert_called_once()

    def test_native(self):
        comp = Mock()
        for mode, kind in [("point", "Tracker"), ("plane", "Dimension.PlanarTracker")]:
            node = roto.branch(comp, mode)
            comp.AddTool.assert_called_with(kind, -1, -1)
            node.ConnectInput.assert_called_with(
                "Input" if mode == "point" else "Background", comp.MediaIn1.Output
            )


@unittest.skipUnless(cv2, "requires opencv-python")
class Motion(unittest.TestCase):
    def test_motion(self):
        a = np.random.default_rng(4).integers(0, 256, (160, 200), dtype=np.uint8)
        b = np.roll(a, (2, 4), (0, 1))
        for mode in ("point", "plane"):
            got = roto.track(a, b, [(50, 50), (90, 70)], (25, 25, 120, 110), mode)
            np.testing.assert_allclose(got, [(54, 52), (94, 72)], atol=0.35)
            with self.assertRaises(ValueError):
                roto.track(a, a * 0, [(50, 50)], (25, 25, 120, 110), mode)

    def test_matte(self):
        mask = np.zeros((80, 100), np.uint8)
        mask[5:60, 5:60] = 255
        hole = [(20, 20), (35, 20), (35, 35), (20, 35)]
        plus = [(55, 42), (72, 42), (72, 52), (55, 52)]
        m = roto.refine(mask, add=[plus], remove=[hole], feather=1)
        self.assertEqual(m[45, 65], 255)
        self.assertEqual(m[27, 27], 0)
        self.assertTrue(0 < m[45, 72] < 255)
        self.assertEqual(len(roto.contours(m)), 2)
        with self.assertRaises(ValueError):
            roto.contours(mask * 0)

    def test_render(self):
        a = np.full((40, 40, 3), 210, np.uint8)
        b = a * 0
        m = b[:, :, 0].copy()
        m[10:30, 10:30] = 255
        out = b.copy()
        out[m > 0] = 210
        self.assertTrue(roto.audit(a, b, m, out)["ok"])
        out[17:24, 17:24] = 0
        self.assertFalse(roto.audit(a, b, m, out)["ok"])
        out[2:7, 2:7] = 210
        self.assertGreater(roto.audit(a, b, m, out)["spill"], 0)
        with self.assertRaises(ValueError):
            roto.audit(a, a, m, a)


class Polygon(unittest.TestCase):
    def test_coordinates(self):
        data = roto.spline_keys([[(0, 0), (80, 20), (40, 40)]], 80, 40)
        self.assertEqual(data[0]["Value"]["Points"][1]["Y"], 0.5)
        with self.assertRaises(ValueError):
            roto.spline_keys([[]], 80, 40)


class NativeSolve(unittest.TestCase):
    def setUp(self):
        self.comp, self.tool = Mock(), Mock()
        self.comp.GetAttrs.return_value = {"COMPN_RenderStart": 0, "COMPN_RenderEnd": 2}
        self.comp.IsRendering.return_value = False
        self.tool.GetInput.side_effect = lambda key, t: {1: 0.2 + 0.01 * t, 2: 0.4}
        self.keys = (
            self.tool.TrackedCenter1.GetConnectedOutput()
            .GetTool()
            .Displacement.GetConnectedOutput()
            .GetTool()
        )
        self.keys.GetKeyFrames.return_value = {0: {}, 1: {}, 2: {}}

    def test_explicit_time(self):
        roto.start_point(self.comp, self.tool, (0.2, 0.4))
        self.tool.SetInput.assert_called_with("TrackForward", 1, 0)
        with self.assertRaises(ValueError):
            roto.start_point(self.comp, self.tool, (2, 0.1))

    def test_partial_or_busy(self):
        self.comp.IsRendering.return_value = True
        with self.assertRaises(RuntimeError):
            roto.point_path(self.comp, self.tool)
        self.comp.IsRendering.return_value = False
        self.keys.GetKeyFrames.return_value = {0: {}, 2: {}}
        with self.assertRaises(ValueError):
            roto.point_path(self.comp, self.tool)

    def test_drift(self):
        path = roto.point_path(self.comp, self.tool)
        roto.check_anchors(path, {0: (20, 40), 2: (22, 40)}, 100, 100, 1)
        with self.assertRaises(ValueError):
            roto.check_anchors(path, {0: (20, 40), 2: (60, 40)}, 100, 100, 1)
        with self.assertRaises(ValueError):
            roto.check_anchors(path, {}, 100, 100, 1)

    def test_local_offsets(self):
        keys = roto.attached_keys(
            [[(10, 20), (20, 40), (40, 30)]], [(0.2, 0.7)], 100, 100
        )
        pt = keys[0]["Value"]["Points"][1]
        self.assertAlmostEqual(pt["X"], -0.1)
        self.assertAlmostEqual(pt["Y"], 0.1)
        with self.assertRaises(ValueError):
            roto.attached_keys([], [(0.2, 0.7)], 100, 100)

    def test_append_resumes_full_range(self):
        self.keys.GetKeyFrames.return_value = {0: {}, 1: {}}
        roto.start_point(self.comp, self.tool, (0.5, 0.4), append_at=1)
        self.tool.SetInput.assert_any_call("PathCenter", 1)
        self.tool.SetInput.assert_called_with("TrackForward", 1, 1)

    def test_planar(self):
        with self.assertRaises(ValueError):
            roto.start_plane(self.comp, self.tool, [(0, 0), (1, 0), (2, 0)], 80, 40)
        roto.start_plane(
            self.comp, self.tool, [(5, 2), (64, 2), (64, 25), (5, 25)], 80, 40
        )
        self.tool.SetInput.assert_called_with("TrackToEnd", 1, 0)
        self.tool.Track.GetConnectedOutput().GetTool().GetKeyFrames.return_value = {
            "Value": 1,
            0: 0,
            1: 1,
        }
        with self.assertRaises(ValueError):
            roto.create_transform(self.comp, self.tool)
        self.tool.Track.GetConnectedOutput().GetTool().GetKeyFrames.return_value = {
            0: 0,
            1: 1,
            2: 2,
        }
        roto.create_transform(self.comp, self.tool)
        self.tool.SetInput.assert_called_with("CreatePlanarTransform", 1, 0)
