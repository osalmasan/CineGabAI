import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/resolve-colorist/scripts'))
from color_groups import group_plan, affected, scenes


class Groups(unittest.TestCase):
    def test_split_route_and_level(self):
        paths = [dict(profile=p, range=r, path=str(i)) for i,(p,r) in
                 enumerate([('sony-slog3-cine',2), ('iphone-sdr',1), ('sony-slog3-cine',2)])]
        self.assertEqual(list(group_plan(paths).values()), [[0,2],[1]])
        for bad in [dict(profile='unknown',range=1),dict(profile='iphone-sdr',range=2)]:
            with self.assertRaises(ValueError):
                group_plan(paths+[bad])

    def test_dependencies(self):
        old = dict(groups={'a':[0,2], 'b':[1]}, pre={'a':'A','b':'B'}, post={},timeline=1)
        self.assertEqual(affected(old,dict(old,pre={'a':'C','b':'B'})),[0,2])
        self.assertEqual(affected(old,dict(old,timeline=2)),[0,1,2])
        self.assertEqual(affected(old,old),[])

    def test_scene_break_and_anchor(self):
        def shot(i,level,clip=0):
            return dict(id=i, after=dict(mid=level,low=.02,high=.9,clipped=clip,black=0),
                        parade=[dict(after=[.5,.5,.5])],skin=[dict(after=dict(luma=.5))])
        plan=scenes([shot(0,.42,.1),shot(1,.43),shot(2,.16),shot(3,.17)])
        self.assertEqual([s['members'] for s in plan],[[0,1],[2,3]])
        self.assertEqual(plan[0]['anchor'],1)

    def test_protected_look(self):
        import numpy as np
        from protected_look import pearl
        samples = np.array([[.65,.40,.32],[.3,.42,.7],[0.,0.,0.],[1.,1.,1.]])
        output = pearl(samples)
        np.testing.assert_allclose(samples[[0,2,3]], output[[0,2,3]])
        self.assertFalse(np.allclose(samples[1], output[1]))
        self.assertTrue(((0 <= output) & (output <= 1)).all())

    def test_noncontiguous_and_invalid_faces(self):
        shots = [dict(scene=name, id=i, after=dict(mid=.4,black=0,clipped=0),
                      parade=[dict(after=[.4,.4,.4])],
                      skin=[dict(after=dict(luma=.3,angle=120 if i else None))])
                 for i,name in enumerate(['interior','street','interior'])]
        self.assertEqual(scenes(shots)[0]['anchor'],2)
        self.assertIsNone(scenes(shots[:1])[0]['anchor'])

    def test_pixel_revalidation_catches_hidden_controls(self):
        import numpy as np
        from color_groups import changed_pixels
        base = np.zeros((4, 2, 2, 3), dtype=np.uint16)
        grade = base.copy()
        grade[2,0,0,0] = 1
        self.assertEqual(changed_pixels(base,grade,[2,2]),[1])
        with self.assertRaises(ValueError):
            changed_pixels(base,grade[:-1],[2,2])

    def test_batch_keeps_unreliable_marks_visible(self):
        import numpy as np
        from camera_match import compare
        a = np.zeros((2,8,8,3),np.uint8)
        marks = [[0,3,3,1],[1,3,3,1]]
        shots = [dict(id='low',frames=2,skin=marks,check=marks,crop=[0,0,1,1])]
        report = compare(a,a,shots,stage='look',batch=True)
        self.assertIn([0,'unreliable skin'],report['issues'])
        self.assertIsNone(report['shots'][0]['skin'][0]['after']['angle'])

    def test_missing_group_transform_blocks_activation(self):
        import resolve_cst
        from unittest.mock import patch
        state = dict(timeline=[['',True,[],'']], pre={'nano-dlog-m':[]})
        with patch.object(resolve_cst,'shared_state',return_value=state):
            with self.assertRaisesRegex(ValueError, 'Nano LUT'):
                resolve_cst.activate_groups(None, {})
