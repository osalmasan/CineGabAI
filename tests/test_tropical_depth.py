"""Offline Tropical finish. No editor or user footage needed."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / 'skills/cinematic-look-director/scripts'


class Depth(unittest.TestCase):
    def test_offline_kit(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'kit'
            cmd = [sys.executable, str(SCRIPTS / 'looks.py'), 'depth', 'tropical',
                   str(out), '--scene', 'street']
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            cmd.append('--rec709')
            subprocess.run(cmd, check=True, capture_output=True)
            settings = json.loads((out / 'fusion.json').read_text())
            self.assertEqual(settings['subject_gamma'], 1.053)
            self.assertEqual(settings['environment_gamma'], .904)
            self.assertIsNone(settings['matte'])
            shader = (out / 'tropical-depth-street.dctl').read_text()
            self.assertIn('float street=1.0f', shader)
            self.assertIn('float skin=', shader)
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            self.assertEqual((out / 'tropical-depth-street.dctl').read_text(), shader)

    def test_mask_sequence(self):
        try:
            from PIL import Image
            import numpy as np
        except ImportError:
            self.skipTest('Offline media dependencies unavailable')
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.pop, 0)
        from vision_matte import write_masks
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            masks = (np.full((18, 32), n, dtype='f') for n in [0, 200, 0])
            self.assertEqual(write_masks(masks, folder, (64, 36), 4), 3)
            for path, value in zip(sorted(folder.glob('*.png')), [45, 110, 45], strict=True):
                with Image.open(path) as im:
                    self.assertEqual(im.size, (64, 36))
                    self.assertEqual(im.getpixel((0, 0)), (0, 0, 0, value))
            with self.assertRaises(ValueError):
                write_masks(iter([]), folder, (64, 36), 4)

    def test_automatic_isolation(self):
        import tropical_isolation as roto
        from resolve_edition import Edition
        live = Edition("studio", "studio", source="live")
        with live.active():
            self.assertEqual(roto.tropical_route("empty"), "off")
            self.assertEqual(roto.tropical_route("simple", vision=True), "Apple Vision")
            self.assertEqual(roto.tropical_route("complex", authorized=True), "Magic Mask")
            self.assertEqual(roto.tropical_route("complex"), "review")
        for policy in (Edition("free", "studio", source="live"),
                       Edition("studio", "studio", source="bundle"),
                       Edition("studio", "studio", source="live", missing=("magic_mask",))):
            with policy.active():
                self.assertEqual(roto.tropical_route("complex", authorized=True), "review")

    def test_matte_screening_and_native_execution(self):
        from unittest.mock import Mock
        import numpy as np
        from resolve_edition import Edition
        from tropical_isolation import assess, apply_native

        blank = np.zeros((27, 48), dtype='uint8')
        person = blank.copy()
        person[:, 6:16] = 255
        crowd = person.copy()
        crowd[:, 25:35] = 255
        self.assertEqual(assess([blank]), 'empty')
        self.assertEqual(assess([person, person]), 'simple')
        for frames in ([crowd], [person, blank], [person, np.fliplr(person)]):
            self.assertEqual(assess(frames), 'complex')
        clip = Mock()
        with Edition('auto', 'studio', source='live').active():
            apply_native('complex', clip, authorized=False, seeded=True)
            apply_native('simple', clip, authorized=True, seeded=True, vision=True)
            with self.assertRaises(ValueError):
                apply_native('complex', clip, authorized=True, seeded=False)
            clip.CreateMagicMask.assert_not_called()
            apply_native('complex', clip, authorized=True, seeded=True)
            clip.CreateMagicMask.assert_called_once_with('BI')

    def test_depth_matches_export(self):
        import ctypes as c
        import numpy as np
        sys.path.insert(0, str(SCRIPTS))
        self.addCleanup(sys.path.pop, 0)
        import tropical_depth as depth
        if __package__:
            from .test_looks import compile_shader
        else:
            from test_looks import compile_shader
        rgb = np.random.default_rng(7).random((500, 3), dtype='f')
        with tempfile.TemporaryDirectory() as tmp:
            for family in depth.TRIMS:
                fn = compile_shader(family, tmp, 'float strength;\n' + depth.shader(family))
                actual = rgb.copy()
                fn(actual.ctypes.data_as(c.POINTER(c.c_float)), len(rgb), 1)
                np.testing.assert_allclose(depth.finish(rgb, family), actual, atol=1e-6)
