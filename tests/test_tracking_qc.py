import unittest
import numpy as np

from tracking_qc import mask_errors, placement


class TrackingQC(unittest.TestCase):
    def setUp(self):
        self.source = np.zeros((60, 100, 3), np.uint8)
        self.image = self.source.copy()
        self.image[20:40, 30:70] = 220
        self.box = [50, 30, 40, 20]

    def test_camera_and_surface(self):
        for kind in ('camera', 'surface'):
            self.assertEqual(placement(self.source, self.image, self.box, kind)['drift'], 0)
            with self.assertRaisesRegex(ValueError, 'drift'):
                placement(self.source, np.roll(self.image, 8, axis=1), self.box, kind)
            with self.assertRaisesRegex(ValueError, 'contrast'):
                placement(self.source, self.source, self.box, kind)

    def test_scale_and_deformation(self):
        for box in ([50, 30, 60, 30], [50, 30, 40, 12]):
            with self.assertRaisesRegex(ValueError, 'scale|deformation'):
                placement(self.source, self.image, box, 'surface')
        with self.assertRaises(ValueError):
            placement(self.source, self.image, [np.nan, 30, 40, 20], 'camera')

    def test_occlusion_motion_and_spill(self):
        labels = np.full((60, 100), 255, np.uint8)
        labels[20:40, 30:70] = 0
        prev = mask_errors(self.source, self.image, labels)
        moved = np.roll(labels, 12, axis=1)
        mask_errors(self.source, np.roll(self.image, 12, axis=1), moved, prev)
        with self.assertRaisesRegex(ValueError, 'frozen'):
            mask_errors(self.source, self.image, moved, prev)
        for wrong in (np.roll(self.image, 2, axis=1), self.source):
            with self.assertRaisesRegex(ValueError, 'occlusion|edge'):
                mask_errors(self.source, wrong, labels)
        with self.assertRaises(ValueError):
            mask_errors(self.source, self.image, np.full_like(labels, 128))

    def test_delivery_requires_complete_declared_evidence(self):
        import json
        import tempfile
        from pathlib import Path
        from playback import verify
        if __package__:
            from .test_playback import movie
        else:
            from test_playback import movie
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "output.mov"
            clean = Path(tmp) / "clean.mov"
            movie(p, picture_only=True)
            movie(clean, picture_only=True)
            with self.assertRaisesRegex(ValueError, "tracking.json"):
                verify(p, 30, 87, clean, picture_only=True, tracked=True)
            shot = dict(kind='surface', start=0, end=2, samples=[self.box])
            sidecar = Path(str(p) + '.tracking.json')
            sidecar.write_text(json.dumps(dict(clean=clean.name, shots=[shot])))
            with self.assertRaisesRegex(ValueError, "coverage"):
                verify(p, 30, 87, clean, picture_only=True)
            shot['samples'].append(self.box)
            sidecar.write_text(json.dumps(dict(clean=clean.name, shots=[shot])))
            with self.assertRaisesRegex(ValueError, "surface frame 0"):
                verify(p, 30, 87, clean, picture_only=True)

    def test_edges_across_uncertain_pixels(self):
        # A thin leak on a long edge can be invisible in the full-frame average.
        labels = np.zeros((60, 400), np.uint8)
        labels[:, :200] = 255
        labels[:, 199:201] = 128
        image = np.zeros((60, 400, 3), np.uint8)
        image[:, 198:] = 220
        with self.assertRaisesRegex(ValueError, 'edge'):
            mask_errors(np.zeros_like(image), image, labels)

    def test_journal_keeps_tracking_declaration(self):
        import tempfile
        from pathlib import Path
        from travel_agent import Run
        with tempfile.TemporaryDirectory() as tmp:
            run = Run(Path(tmp), "film")
            run.start("Tracking test", "edit")
            with self.assertRaises(ValueError):
                run.step("brief", "invalid phase", tracked=True)
            for phase in ("brief", "discover", "shape", "spot", "edit"):
                run.step(phase, "reviewed", tracked=phase == "edit")
            self.assertTrue(Run(Path(tmp), "film").next()["tracked"])
