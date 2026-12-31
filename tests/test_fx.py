import tempfile
import unittest
from pathlib import Path

import numpy as np

import fx


class Effects(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual((len(fx.CUTS), len(fx.LAYERS)), (12, 8))
        pages = set()
        for key in fx.CUTS + fx.LAYERS:
            page = fx.page(key, 21, 30, 1280, 720)
            self.assertIn('data-duration="0.7"', page)
            self.assertNotIn("http", page)
            pages.add(page.split("<style>")[1])
        self.assertEqual(len(pages), 20)
        self.assertEqual(fx.page("grid", 21, 30, 1280, 720).count("<i "), 9)

    def test_sync(self):
        self.assertEqual(fx.window(21, 55, 180), (45, 66))
        with self.assertRaises(ValueError):
            fx.window(21, 4, 180)
        with self.assertRaises(ValueError):
            fx.page("grid", 1, 30, 1280, 720)

    def test_boundaries(self):
        a = np.full((36, 64, 3), 30, np.uint8)
        b = 255 - a
        for key in fx.CUTS:
            for value, expected in [(0, a), (255, b)]:
                mask = np.full(a.shape[:2], value, np.uint8)
                np.testing.assert_array_equal(fx.blend(key, a, b, mask), expected)

    def test_tie(self):
        a = np.zeros((12, 18, 32, 3), np.uint8)
        self.assertEqual(fx.critique(a, a, 6, 11)["decision"], "clean")

    def test_transparency_and_scope(self):
        plate = np.full((6, 6, 3), 40, np.uint8)
        rgba = np.full((6, 6, 4), 240, np.uint8)
        rgba[:, :, 3] = 0
        np.testing.assert_array_equal(fx.overlay(plate, rgba, 1), plate)
        rgba[:, :, 3] = 128
        out = fx.overlay(plate, rgba, 1)
        np.testing.assert_array_equal(out[[0, -1]], plate[[0, -1]])
        self.assertEqual(out[2, 2, 0], 140)

    def test_staging_preserves_previous(self):
        with tempfile.TemporaryDirectory() as root:
            target = Path(root) / "proof.mov"
            with self.assertRaises(ValueError), fx.staging(target) as temp:
                temp.write_bytes(b"incomplete")
                raise ValueError("interrupted")
            self.assertFalse(target.exists())
            target.write_bytes(b"old")
            with self.assertRaises(FileExistsError), fx.staging(target):
                self.fail()
            self.assertEqual(target.read_bytes(), b"old")

    def test_resolve_insert_guard(self):
        import runpy
        from unittest.mock import Mock

        place = runpy.run_path(
            str(Path(fx.__file__).parent / "skills/cinematic-hyperframes/place.py")
        )["place"]
        project = Mock()
        with self.assertRaisesRegex(ValueError, "approval"):
            place(project, "qa", "cut", "/test.mov", 45, 21)
        project.GetCurrentTimeline.assert_not_called()
        project.GetUniqueId.return_value = "qa"
        project.IsRenderingInProgress.return_value = False
        timeline = project.GetCurrentTimeline.return_value
        timeline.GetUniqueId.return_value = "cut"
        timeline.GetStartFrame.return_value = 100
        timeline.GetEndFrame.return_value = 280
        timeline.GetTrackCount.return_value = 2
        timeline.GetSetting.return_value = "30"
        pool = project.GetMediaPool.return_value
        media = Mock()
        media.GetClipProperty.side_effect = lambda k: {"Frames": "21", "FPS": "30"}[k]
        pool.ImportMedia.return_value = [media]
        item = Mock()
        item.GetStart.return_value = 145
        item.GetEnd.return_value = 166
        pool.AppendToTimeline.return_value = [item]
        timeline.GetItemListInTrack.return_value = [item]
        with self.assertRaises(ValueError):
            place(project, "other", "cut", "/test.mov", 45, 21, approved_insert=True)
        with self.assertRaises(ValueError):
            place(project, "qa", "cut", "/test.mov", 45, 21, approved_insert=True)
        pool.ImportMedia.assert_not_called()
        timeline.GetItemListInTrack.return_value = []
        self.assertEqual(place(project, "qa", "cut", "/test.mov", 45, 21, approved_insert=True), (45, 66))
        self.assertEqual(pool.AppendToTimeline.call_args.args[0][0]["endFrame"], 21)
        item.GetEnd.return_value = 165
        with self.assertRaises(RuntimeError):
            place(project, "qa", "cut", "/test.mov", 45, 21, approved_insert=True)

    def test_local_renderer(self):
        from unittest.mock import patch

        with (
            tempfile.TemporaryDirectory() as root,
            patch.dict("os.environ", {"HF_HOME": root, "PATH": "/usr/bin"}),
        ):
            local = Path(root) / "node_modules/.bin"
            local.mkdir(parents=True)
            env = fx.render_env()
            self.assertIn(str(local), env["PATH"].split(":"))
            self.assertEqual(env["HYPERFRAMES_NO_TELEMETRY"], "1")
