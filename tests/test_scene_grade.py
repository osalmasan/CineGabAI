import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/resolve-colorist/scripts'))
from scene_grade import dctl, encode, decode


class SceneGrade(unittest.TestCase):
    def test_intermediate(self):
        self.assertAlmostEqual(encode(.18), .336043, places=5)
        for v in (-.01, 0, .00262409, .18, 1, 8, 100):
            self.assertAlmostEqual(decode(encode(v)), v, places=6)

    def test_isolated_trials(self):
        self.assertIn('0.000000f', dctl(.22, 0))
        self.assertIn('0.120000f', dctl(.22, .12))
        for a, b in ((float('nan'), 0), (-1, 0), (.1, .8)):
            with self.assertRaises(ValueError):
                dctl(a, b)

    def test_cumulative_look(self):
        terms = ["subtract_di", "contrast_di", "shadow_di", "shoulder_di", "palette_di"]
        for i in range(1, 6):
            shader = dctl(.36, .25, stage=i)
            self.assertEqual([t for t in terms if t in shader], terms[:i])
            self.assertIn("log_di(", shader)
        for i in (-1, 6):
            with self.assertRaises(ValueError):
                dctl(.3, .2, stage=i)

    def test_cool_palette_is_a_final_alternative(self):
        with self.assertRaises(ValueError):
            dctl(.5, .25, stage=4, cool=True)
        base = dctl(.5, .25, stage=5)
        cool = dctl(.5, .25, stage=5, cool=True)
        self.assertEqual(base.split('float palette_di')[0], cool.split('float palette_di')[0])
        self.assertIn("float blue=", cool)
