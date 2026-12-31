import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/resolve-colorist/scripts'))
from rich_color import finish, chroma_sample, STAGES


class RichColor(unittest.TestCase):
    def test_restore_skin_and_preserve_gray(self):
        base = np.array([[.71,.48,.36],[.35,.35,.35]])
        v = base.max(axis=1, keepdims=True)
        native = v + 1.02*(base-v)
        for stage in STAGES[1:]:
            np.testing.assert_allclose(finish(native, stage), base, atol=1e-7)

    def test_selective_richness_and_tone(self):
        a = np.array([[.21,.54,.3],[.24,.42,.7],[.68,.18,.25]])
        rich = finish(a,'density')
        self.assertTrue((np.ptp(rich, axis=1) > np.ptp(a, axis=1)).all())
        self.assertTrue((finish(a,'tone').mean(axis=1) < rich.mean(axis=1)).all())
        self.assertGreater(chroma_sample(a, rich)['after'],chroma_sample(a, rich)['before'])
        self.assertEqual(chroma_sample(a[:0],rich[:0])['pixels'],0)

    def test_bounds_and_invalid_inputs(self):
        a = np.linspace(0,1,1000)[:,None]*np.ones((1,3))
        for stage in STAGES:
            b = finish(a,stage)
            self.assertTrue((np.diff(b[:,0])>0).all())
            self.assertTrue(b.min()>0 and b.max()<1)
        for bad in (-1,2,float('nan')):
            with self.assertRaises(ValueError):
                finish(a,'tone',bad)
        with self.assertRaises(ValueError):
            finish(a,'unknown')

    def test_background_is_separate_from_neutral(self):
        from rich_color import background_readings
        a = np.full((10,10,3), [.2,.4,.6])
        b = np.full_like(a, [.15,.4,.65])
        mark = dict(background=[[3,5,5,2]], check=[[3,5,5,2]])
        with self.assertRaises(ValueError):
            background_readings(a,b,3,mark,(0,0,10,10))
        mark['check'] = [[3,1,1,1]]
        r = background_readings(a,b,3,mark,(0,0,10,10))[0]
        self.assertAlmostEqual(r["chroma_pct"], 25)
        self.assertLess(r["luma_delta"],0)
        self.assertEqual(background_readings(a,b,2,mark,(0,0,10,10)),[])
        mark['background'] = [[3,5,5,6]]
        with self.assertRaises(ValueError):
            background_readings(a,b,3,mark,(0,0,10,10))
