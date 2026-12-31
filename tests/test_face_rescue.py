import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/resolve-colorist/scripts'))
from face_rescue import matte, lift, balance_hold


class FaceRescue(unittest.TestCase):
    def test_hold_even_if_one_bad_sample(self):
        marks = dict(check=[[1,2,3,4],[2,2,3,4]])
        self.assertTrue(balance_hold(marks, [[1,'unreliable neutral']]))
        self.assertTrue(balance_hold(marks, []))
        self.assertFalse(balance_hold(dict(marks, neutral_verified=True), []))
        self.assertTrue(balance_hold(dict(neutral_verified=True, check=marks['check']*0), []))

    def test_local_lift(self):
        rgb = np.array([[0.,0.,0.],[.08,.09,.15],[.96,.94,.92],[1.,.12,.2]])
        out = lift(rgb,.08)
        np.testing.assert_allclose(out[[0,2,3]],rgb[[0,2,3]])
        self.assertGreater(out[1,1],.14)
        np.testing.assert_allclose(np.diff(out),np.diff(rgb))
        with self.assertRaises(ValueError):
            lift(rgb,.5)

    def test_interpolate_and_exit(self):
        track = [[1,2,4,3,3,1],[3,6,4,3,3,1]]
        self.assertFalse(matte([track],0,10,10).any())
        self.assertFalse(matte([track],4,10,10).any())
        m = matte([track, track],2,10,10)
        self.assertEqual(m[4,4],1)
        self.assertTrue(0 < m[4,6] < 1)
        self.assertEqual(m[4,7],0)
        with self.assertRaises(ValueError):
            matte([track[::-1]],2,10,10)
