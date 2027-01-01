if __package__:
    from .test_color_controller import complete
else:
    from test_color_controller import complete
import json
from pathlib import Path
import tempfile
import unittest
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from travel_agent import Run, validate

class AgentTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.r = Run(self.home, 'film')

    def test_resume(self):
        self.r.start('first', 'edit')
        self.r.step('brief', 'protect laugh')
        self.assertEqual(Run(self.home,'film').next()['phase'], 'discover')
        with self.assertRaises(ValueError):
            self.r.step('brief','stale')
        with self.assertRaises(FileExistsError):
            self.r.start('overwrite','edit')

    def test_analysis(self):
        self.r.start('short', 'plan')
        while self.r.next()['phase'] != 'done':
            phase = self.r.next()['phase']
            self.assertNotIn(phase,['edit','deliver'])
            self.r.step(phase,'read only')

    def test_optional_scout(self):
        self.r.start('ordinary film','plan')
        self.assertNotIn('cinematic-reference-scout',self.r.next()['skills'])

    def test_native(self):
        self.r.start('Native Fusion transitions','plan')
        self.assertIn('cinematic-fusion-director', self.r.next()['skills'])

    def test_native_recipe(self):
        self.r.start('Use a speed ramp to join two walks','plan')
        self.assertIn('cinematic-fusion-director',self.r.next()['skills'])
        self.assertNotIn('cinematic-hyperframes',self.r.next()['skills'])

    def test_hyperframes(self):
        self.r.start('HyperFrames title overlay','plan')
        self.assertIn('cinematic-hyperframes', self.r.next()['skills'])
        self.assertIn('cinematic-typography-director', self.r.next()['skills'])

    def test_memory_collage(self):
        self.r.start('Create a memory collage and animated route','plan')
        self.assertIn('cinematic-hyperframes', self.r.next()['skills'])

    def test_local_learning(self):
        self.r.start("Learn from this reference clip", "plan")
        self.assertIn("cinematic-reference-scout",self.r.next()["skills"])

    def test_grid_transition(self):
        self.r.start('staggered grid transition','plan')
        self.assertIn('cinematic-fusion-director', self.r.next()['skills'])
        self.assertNotIn('cinematic-hyperframes', self.r.next()['skills'])
        self.assertNotIn('cinematic-typography-director', self.r.next()['skills'])

    def test_finish_matches_before_styling(self):
        self.r.start('mixed cameras', 'edit')
        for phase in ('brief', 'discover', 'shape', 'spot', 'edit'):
            self.r.step(phase, 'evidence')
        packet = Run(self.home, 'film').next()
        self.assertEqual(packet['phase'], 'finish')
        self.assertEqual(packet['skills'][:2], ['resolve-colorist', 'cinematic-look-director'])
        self.assertIn('anchor', packet['goal'])
        self.assertIn('playback', packet['goal'])

    def test_review(self):
        self.r.start('Fusion and HyperFrames cinematic typography https://youtu.be/abc12345678?t=26','edit')
        self.assertIn('cinematic-reference-scout',self.r.next()['skills'])
        self.assertIn('cinematic-typography-director', self.r.next()['skills'])
        roles = set()
        for _ in range(30):
            q = self.r.next()
            roles.update(q['skills'])
            if q['phase']=='review':
                break
            if q['phase']=='finish':
                complete(self.r)
            self.r.step(q['phase'],'evidence')
        with self.assertRaises(ValueError):
            self.r.step('review','untested')
        self.r.step('review','bad cut','revise')
        self.assertEqual(self.r.next()['phase'],'edit')
        while self.r.next()['phase']!='review':
            if self.r.next()['phase']=='finish':
                complete(self.r)
            self.r.step(self.r.next()['phase'],'fixed')
        from unittest.mock import patch
        with patch.object(self.r,'verify_review',return_value='av-1.json'):
            self.r.step('review','checked','pass')
        roles.update(self.r.next()['skills'])
        self.assertEqual(roles,{p.name for p in (Path(__file__).resolve().parents[1]/'skills').iterdir() if (p/'SKILL.md').exists()})
        with patch.object(self.r,'verify_delivery',return_value='playback-1.json'):
            self.r.step('deliver','verified')
        self.assertEqual(self.r.next()['phase'],'done')

    def test_limit_and_taste(self):
        self.r.start('film','edit')
        self.r.prefer('airy')
        second=Run(self.home,'second')
        second.start('new','plan')
        self.assertEqual(second.next()['taste'],['airy'])
        self.assertNotIn('film',json.dumps(second.next()))
        for _ in range(40):
            phase=self.r.next()['phase']
            if phase=='blocked':
                break
            if phase=='finish':
                complete(self.r)
            self.r.step(phase,'unresolved','revise' if phase=='review' else '')
        self.assertEqual(self.r.next()['phase'],'blocked')

    def test_range(self):
        validate(100,[(0,20,30,1.1)])
        for rows in [[(0,90,11,1)],[(1,0,100,1)],[(0,0,10,1),(9,10,10,1)],[(0,0,0,1)]]:
            with self.assertRaises(ValueError):
                validate(100,rows)

    def test_compact_handoff(self):
        self.r.start('film','edit')
        self.r.step('brief','evidence '*600)
        packet=self.r.next()
        self.assertLess(len(json.dumps(packet)),1800)
        self.assertIn('journal',packet['last'][0]['evidence'])
        self.assertIn('evidence '*600,self.r.state.read_text())
        with self.assertRaises(ValueError):
            self.r.step('discover','wrong checkpoint',checkpoint=0)

    def test_launcher(self):
        from unittest.mock import patch
        from travel_agent import main, ROOT
        self.r.start('protect the last look','plan')
        with patch('travel_agent.Path.home', return_value=self.home), \
                patch('travel_agent.Run', return_value=self.r), \
                patch('sys.argv',['travel_agent.py','film','run']), \
                patch('travel_agent.os.umask'), \
                patch('travel_agent.subprocess.call',return_value=0) as launch:
            self.assertEqual(main(),0)
            command=launch.call_args.args[0]
            self.assertEqual(command[0],'codex')
            self.assertIn('CineGabAI',command[1])
            self.assertIn('protect the last look',command[1])
            self.assertIn('"scope": "plan"',command[1])
            self.assertEqual(launch.call_args.kwargs['cwd'], ROOT)


class EditRouting(unittest.TestCase):
    def test_resume_uses_native_transitions_without_keywords(self):
        with tempfile.TemporaryDirectory() as folder:
            r=Run(folder,'film')
            r.start('travel diary','edit')
            for phase in ('brief','discover','shape','spot'):
                r.step(phase,'evidence')
            packet=Run(folder,'film').next()
            self.assertIn('cinematic-fusion-director',packet['skills'])
            self.assertIn('editable',packet['goal'])
            self.assertIn('explicit approval',packet['goal'])
