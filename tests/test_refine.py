import unittest, sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/cinematic-sound-designer/scripts'))
from refine import repeats, spikes, apply, RATE


class Refine(unittest.TestCase):
    def setUp(self):
        self.x = np.random.default_rng(1).normal(0,.02,(2,RATE*3))

    def test_repeated_at_lower_gain(self):
        self.x[:,RATE*2:] = self.x[:,:RATE]*.2
        self.assertTrue(any(a < .2 and abs(b-a-2)<.01 for a,b,_ in repeats(self.x)))
        self.assertEqual(repeats(self.x*0),[])

    def test_voice_windows(self):
        y = apply(self.x, voice=[[1,1.5],[1.2,2]], depth=6)
        np.testing.assert_array_equal(y[:,:RATE//2],self.x[:,:RATE//2])
        np.testing.assert_allclose(y[:,RATE:RATE*2],self.x[:,RATE:RATE*2]*10**(-6/20))
        self.assertAlmostEqual(y[0,-1],self.x[0,-1])
        self.assertEqual(y.shape,self.x.shape)

    def test_protected_contact(self):
        self.x[:,[RATE,2*RATE]]=.95
        self.assertTrue(any(abs(t-1)<.006 for t,_ in spikes(self.x)))
        y=apply(self.x, repairs=[[.99,1.02,8],[1.99,2.01,9]], protect=[[1.9,2.2]])
        self.assertLess(abs(y[0,RATE]),.45)
        np.testing.assert_array_equal(y[:,RATE*2:], self.x[:,RATE*2:])

    def test_fail_closed(self):
        for args in [dict(voice=[[1,0]]),dict(repairs=[[1,4,6]]),dict(depth=-1),dict(voice=[[0,float('nan')]])]:
            with self.assertRaises(ValueError):
                apply(self.x,**args)
