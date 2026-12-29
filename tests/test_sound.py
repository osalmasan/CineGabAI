import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/cinematic-sound-designer/scripts'))
import numpy as np
from soundcheck import measure, samples, match


class CheckSound(unittest.TestCase):
    def setUp(self):
        t=np.arange(96000)/48000
        self.stereo=np.tile(.1*np.sin(2*np.pi*1000*t),(2,1))

    def test_lock(self):
        self.assertEqual(samples(1030,'30'),1648000)
        self.assertEqual(samples(5,'30000/1001'),8008)
        for n in [0,-5]:
            with self.assertRaises(ValueError):
                samples(n,'30')

    def test_invalid(self):
        for x in [self.stereo[:1], self.stereo[:,:-1], self.stereo*0, self.stereo*np.nan]:
            with self.assertRaises(ValueError):
                measure(x,96000)

    def test_meter(self):
        a=measure(self.stereo,96000)
        self.assertAlmostEqual(a['lufs'],-20,delta=.2)
        self.assertAlmostEqual(a['peak'],-20,delta=.2)
        self.assertAlmostEqual(a['mono_loss'],0,delta=.01)
        b=measure(self.stereo*.5,96000)
        self.assertAlmostEqual(match(a,b)[0],-6,delta=.2)
        self.assertEqual(match(a,b)[1],0)
        self.stereo[0]*=-1
        self.assertTrue(measure(self.stereo,96000)['mono_loss']>50)
