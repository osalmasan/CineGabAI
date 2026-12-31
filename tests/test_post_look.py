from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/resolve-colorist/scripts'))
from camera_match import compare


class PostLook(unittest.TestCase):
    def setUp(self):
        self.base = np.full((6, 10, 10, 3), 110, dtype=np.uint8)
        self.base[:, :1] = 35
        self.look = self.base.copy()
        self.plan = [dict(id=str(i), scene=scene, frames=2, crop=[0,0,1,1],
                          check=[[j,5,5,1] for j in (2*i,2*i+1)], faces='none')
                     for i, scene in enumerate(['room','street','room'])]

    def report(self):
        return compare(self.base, self.look, self.plan, stage='look', batch=True)

    def test_shift_even_when_rgb_spread_is_unchanged(self):
        self.base[:,4:6,4:6] = [116,110,104]
        self.look[:,4:6,4:6] = [104,110,116]
        self.look[1,:1] = [15,35,55]
        issues = self.report()['issues']
        self.assertIn([0,'neutral cast shift'], issues)
        self.assertIn([1,'shadow cast shift'], issues)

    def test_nonadjacent_anchor_and_intentional_change(self):
        self.base[2:4] = self.look[2:4] = 200
        self.assertFalse(self.report()['issues'])
        self.look[4:] += 20
        result = self.report()
        self.assertIn([4,'look exposure'], result['issues'])
        self.assertIn([4,'scene match mid'], result['issues'])
        self.assertEqual(result['shots'][2]['anchor'], '0')
        self.assertEqual(len(result['cuts']), 2)
        self.assertFalse(result['cuts'][0]['same_scene'])

    def test_consistent_global_change_and_adjacent_jump(self):
        self.plan[1]['scene'] = 'room'
        self.look += 4
        self.assertFalse(self.report()['issues'])
        self.look[2] += 11
        self.assertIn([2,'cut match mid'], self.report()['issues'])

    def test_missing_scene_evidence_is_not_a_pass(self):
        del self.plan[2]['scene']
        self.assertIn([4,'unverified lighting group'], self.report()['issues'])

    def test_explicit_anchor_can_follow_the_first_shot(self):
        self.plan[2]['look_anchor'] = True
        self.assertEqual(self.report()['shots'][0]['anchor'], '2')
        self.plan[0]['look_anchor'] = True
        with self.assertRaises(ValueError):
            self.report()

    def test_look_retains_skin_checks(self):
        self.plan[0].update(skin=[[0,2,2,1],[1,2,2,1]], faces='visible')
        self.base[:2,1:3,1:3] = [185,130,100]
        self.look[:2,1:3,1:3] = [200,120,140]
        self.assertIn([0,'skin hue'], self.report()['issues'])

    def test_opposite_subtle_tints_can_break_a_match(self):
        self.plan[1]['scene'] = 'room'
        self.look[:2,:,:,0] += 2
        self.look[2:4,:,:,2] += 2
        issues = self.report()['issues']
        self.assertIn([2,'scene match balance'], issues)
        self.assertIn([2,'cut match balance'], issues)
        self.assertNotIn([2,'neutral cast shift'], issues)
