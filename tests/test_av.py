if __package__:
    from .test_color_controller import complete
else:
    from test_color_controller import complete
import json
import tempfile
from pathlib import Path
import unittest
import numpy as np
from travel_agent import Run
from av_critic import analyze, check_time


class ReviewTest(unittest.TestCase):
    def test_incidents(self):
        y = np.zeros((60, 8, 8), dtype=float)
        y[30:] = 170
        x = np.zeros((2, 96000))
        x[:,48000:49000] = .7
        report = analyze(y, x, 30)
        self.assertEqual(report['cuts'], [30])
        self.assertEqual(report['accented'], [30])
        self.assertTrue(report['still'])
        self.assertTrue(report['quiet'])
        with self.assertRaises(ValueError):
            analyze(y, x[:,:88000], 30)

    def test_pts(self):
        check_time(1.001, 30, 30000/1001)
        with self.assertRaises(ValueError):
            check_time(1.10, 30, 30)
        with self.assertRaises(ValueError):
            check_time(None, 30, 30)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.run = Run(self.home,'a')
        self.run.start('film','edit')

    def test_learning(self):
        r = self.run
        r.vote('opening','slow build','flash forward')
        r.vote('opening','slow build','flash forward')
        other = Run(self.home,'b')
        other.start('new','edit')
        self.assertFalse(other.next()['learned'])
        other.vote('opening','slow build','flash forward')
        self.assertIn('slow build',str(other.next()['learned']))
        other.vote('opening','flash forward','slow build')
        self.assertFalse(other.next()['learned'])
        other.vote('opening','','')
        self.assertFalse(other.next()['learned'])
        self.assertFalse(other.taste())

    def test_gate_and_blind(self):
        r = self.run
        r.prefer('quiet')
        while r.next()['phase'] != 'review':
            if r.next()['phase']=='finish':
                complete(r)
            r.step(r.next()['phase'],'test')
        self.assertEqual(r.next()['taste'],[])
        with self.assertRaises(ValueError):
            r.step('review','ok','pass')
        r.step('review','bad cut','revise')
        self.assertEqual(r.next()['phase'],'edit')

    def test_bound_choices(self):
        for slug in ('a','b'):
            r=Run(self.home,slug)
            if slug=='b':
                r.start('new','edit')
            r.offer('heat','framing','wide','close')
            r.pick('heat','B')
        self.assertEqual(self.run.next()['learned'][0]['favor'],'close')
        self.run.pick('heat','tie')
        self.assertFalse(self.run.next()['learned'])
        with self.assertRaises(FileExistsError):
            self.run.offer('heat','framing','close','wide')

    def test_changed_proof(self):
        import hashlib
        f=self.home/'test.mov'
        f.write_bytes(b'proof')
        scan=self.run.dir/'av-0.json'
        scan.write_text(json.dumps([{'file':str(f),'sha256':hashlib.sha256(b'proof').hexdigest()}]))
        self.run.verify_scan(0)
        f.write_bytes(b'edit')
        with self.assertRaises(ValueError):
            self.run.verify_scan(0)
        with self.assertRaises(ValueError):
            self.run.verify_scan(1)

    def test_notes(self):
        from av_critic import notes
        result = notes(dict(frames=90, fps='30', still=[[5,25]], quiet=[[2,20]],
                            cuts=[40], accented=[40], strongest_change=40, loudest=41))
        self.assertIn('still',str(result))
        self.assertIn('quiet',str(result))
        self.assertIn('accent',str(result))

    def test_picture_only(self):
        import av
        from av_critic import compact, inspect
        path=self.home/'silent.mov'
        with av.open(str(path),'w') as movie:
            track=movie.add_stream('png',rate=24)
            track.cctx.width=64
            track.cctx.height=32
            track.cctx.pix_fmt='rgb24'
            for i in range(12):
                frame=av.VideoFrame.from_ndarray(np.full((32,64,3),255*(i>=6),np.uint8),format='rgb24')
                for packet in track.encode(frame):
                    movie.mux(packet)
            for packet in track.encode():
                movie.mux(packet)
        with self.assertRaises(ValueError):
            inspect(path)
        report=inspect(path,picture_only=True)
        self.assertEqual(report['cuts'],[6])
        self.assertEqual(compact(report)['sound'],'no audio stream')
        self.assertNotIn('loudest',str(compact(report)))
