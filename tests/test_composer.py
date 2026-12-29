import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/cinematic-composer/scripts'))
from score import compile_score


class Composer(unittest.TestCase):
    def test_timing(self):
        total,events=compile_score(1030,'30',[[0,.5,20,69,82],[0,20,30,69,76]])
        self.assertEqual(total,1648000)
        self.assertEqual(events,[(800,0,69,82),(32000,0,69,0),(32000,0,69,76),(48000,0,69,0)])
        self.assertEqual(compile_score(5,'30000/1001',[[42,1,4,64,87]])[0],8008)

    def test_invalid(self):
        for notes in [[],[[0,1,2,60,0]],[[128,0,2,64,70]],[[0,-1,5,60,88]],
                      [[0,3,3,60,90]],[[0,2,12,60,70]],[[0,0,5,60,90],[0,4,6,60,70]]]:
            with self.assertRaises(ValueError):
                compile_score(10,'30',notes)
