import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/resolve-colorist/scripts'))
from window_grade import outside, inspect_matte


class WindowGrade(unittest.TestCase):
    def test_dense_color_and_neutrals(self):
        a = np.array([[.25,.48,.69],[.18,.58,.26],[.73,.21,.17]])
        b = outside(a, 1)
        self.assertTrue((np.ptp(b,axis=1)>np.ptp(a,axis=1)).all())
        self.assertTrue(((b-a) @ [.2126,.7152,.0722] < 0).all())
        gray = np.array([[.15]*3,[.5]*3,[.92]*3])
        np.testing.assert_allclose(outside(gray,1),gray)
        np.testing.assert_allclose(outside(a,0),a)
        with self.assertRaises(ValueError):
            outside(a,1.5)

    def test_detect_drift_static_and_wrong_inversion(self):
        matte=np.zeros((2,16,24))
        matte[0,4:12,2:10]=1
        matte[1,4:12,12:20]=1
        points=[[0,6,8,2],[1,16,8,2]]
        def run(m):
            return inspect_matte(iter(m),[dict(id='A',frames=2,skin=points,crop=[0,0,1,1])])[0]
        self.assertFalse(run(matte)['flags'])
        self.assertIn('unprotected skin',run(1-matte)['flags'])
        self.assertIn('static matte',run(matte[[0,0]])['flags'])
        with self.assertRaises(ValueError):
            run(matte[:1])

    def test_blanking_is_limited_to_verified_geometry(self):
        from window_grade import blanking
        code = blanking(960,540,328,632)
        self.assertIn("p_X < 328 || p_X >= 632",code)
        self.assertIn("p_Width == 960 && p_Height == 540",code)
        with self.assertRaises(ValueError):
            blanking(960,540,632,328)
