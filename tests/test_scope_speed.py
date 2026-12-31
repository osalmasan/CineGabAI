import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/resolve-colorist/scripts'))
import camera_match as cm


class ScopeSpeed(unittest.TestCase):
    def setUp(self):
        self.a = np.full((4,16,16,3), 120, np.uint8)
        self.a[:,6:10,6:10] = [160,106,85]
        self.plan = [dict(id=i, frames=2, crop=[.125,0,1,1],
                     check=[[j,4,4,1] for j in (i,i+1)],
                     skin=[[j,8,8,1] for j in (i,i+1)]) for i in (0,2)]

    def test_full_pixel_equality_only_and_all_frames(self):
        b = self.a.copy()
        b[1,5,9,1] += 1
        c = b.copy()
        c[2,0,0,0] += 1  # Outside active crop, still part of the reload check.
        with patch.object(cm,'scopes',wraps=cm.scopes) as fn:
            reports = cm.compare_chain([iter(self.a),iter(b),iter(c)], self.plan,
                                       ['cst','reload'],batch=True)
        self.assertEqual(fn.call_count, 5)
        self.assertEqual(reports[1]['issues'], [[2,'reload changed']])
        self.assertEqual(reports[0]['issues'], [[i,'unchanged input'] for i in (0,2,3)])
        self.assertEqual(len(reports[0]['cuts']),1)

    def test_bad_stream_never_silently_truncated(self):
        for last in (self.a[:3], np.repeat(self.a,2,axis=0), self.a[:,:,:14]):
            with self.assertRaises(ValueError):
                cm.compare_chain([self.a,self.a,last], self.plan,['cst','balance'])

    def test_chain_equal_to_independent_checks(self):
        b = self.a.copy()
        b[0,7,7] = 255
        b[2,6:10,6:10] = [181,127,102]
        c = self.a.copy()
        c[3] = 0
        stages = ['balance','look']
        reports = cm.compare_chain([self.a,b,c],self.plan,stages,batch=True)
        for report, stage, x,y in zip(reports, stages, [self.a,b],[b,c]):
            self.assertEqual(report,cm.compare(x,y,self.plan,stage=stage,batch=True))

    def test_exact_reuse_and_neighbour_invalidation(self):
        import json
        import tempfile
        import pipeline
        stages = ['cst','balance','exposure','match']
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            paths = [root/str(i) for i in range(5)]
            for path in paths:
                path.write_bytes(b'proof')
            marks = root/'marks.json'
            marks.write_text(json.dumps(self.plan))
            def check(keys, paths, plan, batch):
                return cm.compare_chain([self.a]*(len(keys)+1),plan,keys,batch=batch)
            with patch.object(pipeline, 'proofs', side_effect=check) as run:
                def review(out):
                    return pipeline.review_sequence(stages,paths,marks,root/out,root/'first')
                pipeline.review_sequence(stages,paths,marks,root/'first')
                run.reset_mock()
                self.assertTrue(review('copy')[0]['issues'])
                run.assert_not_called()
                paths[2].write_bytes(b'other')
                review('edit')
                self.assertEqual(run.call_args.args[0], ['balance','exposure'])
                paths[2].write_bytes(b'proof')
                (root/'first'/'match.json').write_text('{}')
                review('damage')
                self.assertEqual(run.call_args.args[0], ['match'])
                self.plan[1]['scene'] = 'cabin'
                marks.write_text(json.dumps(self.plan))
                review('new-marks')
                self.assertEqual(run.call_args.args[0], stages)

    def test_matches_original_math_on_strided_input(self):
        rng = np.random.default_rng(450)
        frame = rng.integers(0,256,(121,193,3),dtype=np.uint8)[:,7:-11]
        frame[0,0] = 0
        rgb = frame.astype(np.float32)/255
        y = rgb @ np.array([.2126,.7152,.0722],dtype=np.float32)
        radius = np.hypot((rgb[:,:,2]-y)/1.8556,(rgb[:,:,0]-y)/1.5748)
        low,mid,high = np.percentile(y,[1,50,99])
        expected = dict(low=float(low), mid=float(mid), high=float(high),
                        chroma90=float(np.percentile(radius,90)),
                        clipped=float((frame.max(2)==255).mean()),
                        black=float((frame.max(2)==0).mean()))
        self.assertEqual(expected,cm.scopes(frame))
