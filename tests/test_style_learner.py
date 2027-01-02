import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import av
import numpy as np
from PIL import Image

from travel_agent import Run

ROOT = Path(__file__).resolve().parents[1]


class StyleTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.run_dir = self.home/'Movies/TravelAgent'
        self.a, self.b = self.home/'a.png', self.home/'b.png'
        gray = np.tile(np.arange(30, 220, dtype=np.uint8), (90, 1))
        self.rgb = np.repeat(gray[..., None], 3, axis=2)
        Image.fromarray(self.rgb).save(self.a)
        Image.fromarray(self.rgb + np.uint8([12, 6, 0])).save(self.b)

    def cli(self, *args, project='film', ok=True):
        p = subprocess.run([sys.executable, ROOT/'cinegabai.py', project, *args],
                           env=dict(os.environ, HOME=str(self.home)), capture_output=True, text=True)
        self.assertEqual(p.returncode == 0, ok, p.stderr)
        return json.loads(p.stdout) if ok else p.stderr

    def test_study_preview_approval(self):
        study = self.cli('style-study', 'dusk', self.b, '--before', self.a, '--rec709')
        self.assertEqual(study['mode'], 'paired')
        self.assertIn('color_by_tone', [i['goal'] for i in study['curve_hypotheses']])
        curves = study['curves']
        self.assertEqual(curves['hue_vs_hue_deg'], [None]*6)
        self.assertAlmostEqual(curves['lum_vs_sat'][2], 12/255, places=5)
        self.assertGreater(curves['custom'][2], 0)
        self.assertIsNone(curves['sat_vs_lum'][-1])
        self.assertNotIn(str(self.home), (self.run_dir/'creative-profile.json').read_text())
        self.assertFalse(self.cli('profile')['references'])
        self.cli('style-preview', 'dusk', self.a, '--rec709', project='second', ok=False)
        preview = self.cli('style-preview', 'dusk', self.a, '--rec709')
        folder = Path(preview['folder'])
        image = np.asarray(Image.open(folder/'comparison.png'))
        left, right = np.split(image, 2, axis=1)
        self.assertGreater(right[..., 0].mean(), left[..., 0].mean()+2)
        for name in ('01-tone', '02-color'):
            grid = np.loadtxt(folder/(name+'.cube'), skiprows=1)
            self.assertEqual(grid.shape, (33**3, 3))
            self.assertTrue(((grid >= 0) & (grid <= 1)).all())
            self.assertGreater(grid[1, 0], grid[1, 2])
        self.cli('approve-look', 'style-dusk')
        self.cli('style-preview', 'dusk', self.a, '--rec709', project='second')
        self.cli('style-study', 'dusk', self.a, self.b, '--rec709')
        self.assertFalse(self.cli('profile')['references'])

    def test_curve_crosses_red_without_full_rotation(self):
        from style_learner import curve_evidence
        a = np.tile([.85, .15, .20], (20, 20, 1))
        b = np.tile([.85, .20, .15], (20, 20, 1))
        angles = curve_evidence(b, a)['hue_vs_hue_deg']
        self.assertTrue(0 < angles[0] < 10)
        self.assertTrue(np.isnan(angles[1:]).all())
        self.assertNotIn('hue_vs_hue_deg', curve_evidence(b))

    def test_reject_unusable(self):
        self.cli('style-study', 'dusk', self.a, ok=False)
        self.assertIn('duplicate', self.cli('style-study', 'dusk', self.a, self.a, '--rec709', ok=False))
        Image.fromarray(self.rgb[:, ::-1]).save(self.b)
        self.assertIn('align', self.cli('style-study', 'dusk', self.a, '--before', self.b, '--rec709', ok=False))
        self.assertFalse(self.run_dir.exists())

    def test_mix_and_profile_collision(self):
        self.cli('style-study', 'day', self.b, '--rec709')
        clean = self.cli('style-preview', 'day', self.a, '--mix', '0', '--rec709')
        left, right = np.split(np.asarray(Image.open(Path(clean['folder'])/'comparison.png')), 2, axis=1)
        np.testing.assert_array_equal(left, right)
        self.cli('style-preview', 'day', self.a, '--mix', 'nan', '--rec709', ok=False)
        other = Run(self.run_dir, 'second')
        with self.assertRaises(ValueError):
            other.creative.reference('style-day', {'shots': 5})
        self.assertEqual(self.cli('profile')['trials']['style-day']['mode'], 'appearance')

    def test_video_and_brief(self):
        run = Run(self.run_dir, 'film')
        run.start('Study the color grading style of my reference clips', 'plan')
        self.assertIn('cinematic-style-learner', run.next()['skills'])
        path = self.home/'short.mp4'
        with av.open(str(path), 'w') as out:
            stream = out.add_stream('mpeg4', rate=24)
            stream.cctx.width, stream.cctx.height = 190, 90
            for i in range(48):
                out.mux(stream.encode(av.VideoFrame.from_ndarray(self.rgb+i//3, format='rgb24')))
            out.mux(stream.encode())
        result = self.cli('style-study', 'day', path, self.b, '--rec709')
        self.assertEqual(result['references'], 2)
        self.assertGreater(result['samples'], 3)
