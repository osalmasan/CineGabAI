if __package__:
    from .test_color_controller import complete
else:
    from test_color_controller import complete
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from travel_agent import Run


class Personalization(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.store = self.home / 'Movies/TravelAgent'

    def cli(self, *args):
        return json.loads(subprocess.check_output(
            [sys.executable, str(ROOT/'cinegabai.py'), *args],
            env=dict(os.environ, HOME=str(self.home)), text=True))

    def test_fresh_session_and_correction(self):
        self.cli('a', 'start', 'first')
        self.cli('a', 'prefer', 'Keep dialogue')
        self.cli('a', 'feedback', 'color', 'density', 'Deep blues', '--kind', 'preference')
        self.cli('a', 'feedback', 'sound', 'bed', 'Quiet room')
        self.cli('a', 'feedback', 'workflow', 'verify', 'Check renders', '--kind', 'lesson')
        packet = self.cli('b', 'start', 'second')
        self.assertEqual(packet['taste'], ['Keep dialogue'])
        c = packet['creative']
        self.assertEqual(list(c['directions']), ['Signature', 'Refined', 'Experimental'])
        self.assertIn('Deep blues', str(c['preferences']))
        self.assertIn('Check renders', str(c['lessons']))
        self.assertNotIn('Quiet room', str(c['preferences']))
        self.assertIn('Quiet room', str(c['provisional']))
        self.cli('b', 'feedback', 'color', 'density', 'Pastels', '--kind', 'preference')
        c = self.cli('a','next')['creative']
        self.assertNotIn('Deep blues', str(c))
        self.assertIn('Pastels', str(c))
        self.cli('b','unlearn','color','density')
        self.assertNotIn('Pastels', str(self.cli('a','profile')))

    def test_project_only_and_blind(self):
        self.cli('a','start','portrait','--edit')
        self.cli('a','feedback','color','note','Copper','--kind','project')
        self.cli('a','feedback','story','tone','Gentle','--kind','preference')
        self.assertIn('Copper', str(self.cli('a','next')))
        self.assertNotIn('Copper', str(self.cli('b','start','other')))
        r = Run(self.store, 'a')
        for phase in ('brief','discover','shape','spot','edit','finish'):
            if phase=='finish':
                complete(r)
            r.step(phase,'ok')
        packet = self.cli('a','next')
        self.assertNotIn('Copper', str(packet))
        self.assertNotIn('Gentle', str(packet))
        self.assertFalse(packet['creative'])

    def test_reference_approval_and_retraction(self):
        from creative_profile import Profile
        p = Profile(self.store, 'a')
        p.reference('sunset', {'shots': 4, 'sha256': '1'*64})
        self.assertFalse(self.cli('a','profile')['references'])
        self.cli('a','approve-look','sunset')
        self.assertIn('sunset', str(self.cli('b','start','test')['creative']['references']))
        p.reference('sunset', {'shots': 4, 'sha256': '2'*64})
        self.assertFalse(self.cli('b','next')['creative']['references'])
        self.cli('a','unlearn','look','sunset')
        self.assertNotIn('sunset', str(self.cli('a','profile')))

    def test_no_promotion_by_repetition(self):
        for slug in ('one','two'):
            self.cli(slug,'feedback','color','contrast','Soft')
        self.assertFalse(self.cli('third','profile')['preferences'])
        self.cli('one','feedback','color','contrast','Bold','--kind','preference')
        self.cli('two','feedback','color','contrast','Soft','--kind','project')
        local = self.cli('two','profile')
        self.assertFalse(local['provisional'])
        self.assertEqual(local['directions']['Signature'], ['Soft'])
        self.assertEqual(self.cli('third','profile')['directions']['Signature'], ['Bold'])

    def test_measure_and_detect_stale_render(self):
        import av
        import hashlib
        import numpy as np
        root = self.home
        movie = root/'trial.mp4'
        with av.open(str(movie), 'w') as out:
            stream = out.add_stream('libx264', rate=24)
            stream.codec_context.width = stream.codec_context.height = 32
            frame = av.VideoFrame.from_ndarray(np.full((32,32,3),[180,100,20],dtype=np.uint8),format='rgb24')
            for packet in stream.encode(frame)+stream.encode():
                out.mux(packet)
        marks = root/'regions.json'
        marks.write_text(json.dumps([dict(id='1',frames=1,crop=[0,0,1,1])]))
        digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        row = dict(id='1', flags=[], skin='within limits')
        shot = dict(id='1',frames=[{}],before=dict(chroma90=.1),after=dict(
            chroma90=.12,low=.02,mid=.4,high=.9),skin=[dict(after=dict(angle=120,chroma=.1))])
        (root/'summary.json').write_text(json.dumps(dict(methods=dict(hsv=[row]),
            sha256=dict(hsv=digest(movie),marks=digest(marks)))))
        (root/'hsv.json').write_text(json.dumps(dict(shots=[shot])))
        profile = self.cli('a','measure-look','day',str(root),str(movie),str(marks))
        self.assertEqual(profile['trials']['day']['c90_change_pct'],20)
        self.assertAlmostEqual(sum(profile['trials']['day']['palette_pct']),100)
        self.assertNotIn(str(root), str(profile))
        movie.write_bytes(b'changed')
        from creative_profile import measure
        with self.assertRaisesRegex(ValueError, 'Changed proof'):
            measure(root,movie,marks)
