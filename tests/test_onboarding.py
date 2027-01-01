import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import onboarding as app


class FirstRun(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='new editor ')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        env = patch.dict(os.environ, HOME=tmp.name, CODEX_HOME=str(self.home/'.codex'),
                         CINEGABAI_MCP=str(self.home/'missing'))
        env.start()
        self.addCleanup(env.stop)

    def cli(self, *args, answers='', ok=True):
        result = subprocess.run([ROOT/'cinegabai', *args], cwd=self.home, text=True,
                                input=answers, capture_output=True, timeout=30)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_local_and_demo(self):
        self.assertIn('21/21', self.cli('doctor'))
        self.assertIn('fictional', self.cli('demo').lower())
        self.assertFalse((self.home/'Movies').exists())
        self.assertIn('ResolveMCP', self.cli('doctor','--live',ok=False))
        self.assertIn('first', self.cli('install', answers='7\nn\nn\n'))
        self.assertFalse((self.home/'.agents').exists())

    def test_only_skills_and_repeat(self):
        for _ in range(2):
            self.cli('install', answers='1\ny\nn\nn\nn\n')
        links = list((self.home/'.agents/skills').iterdir())
        self.assertEqual(len(links),21)
        self.assertTrue(all(p.is_symlink() and p.samefile(ROOT/'skills'/p.name) for p in links))
        self.cli('doctor','--client','codex')

    def test_wrong_checkout_stops_before_linking(self):
        link = self.home/'.codex/skills/resolve-colorist'
        link.parent.mkdir(parents=True)
        link.symlink_to(self.home/'absent')
        self.cli('install',answers='1\ny\n',ok=False)
        self.assertTrue(link.is_symlink())
        self.assertFalse((self.home/'.agents/skills').exists())

    def test_first_film(self):
        film = self.home/'Movies/TravelAgent/bay'
        answers = f'bay\n{self.home}\n30\n2\nKeep the laugh\ny\n'
        self.assertIn('bay next',self.cli('first',answers=answers))
        data = json.loads((film/'journal.json').read_text())
        self.assertEqual(data['scope'],'plan')
        self.assertEqual(data['phase'],'brief')
        for value in ('30','Keep the laugh',str(self.home),'Heat'):
            self.assertIn(value,data['brief'])
        self.assertTrue((film/'start-here.md').is_file())
        self.cli('first',answers=answers,ok=False)
        self.assertEqual(data,json.loads((film/'journal.json').read_text()))

    def test_decline_and_bad_path(self):
        self.cli('first',answers='nope\n/missing-cinegabai-example\n',ok=False)
        self.cli('first',answers='coast\n\n\n\n\nn\n')
        self.assertFalse((self.home/'Movies').exists())

    def test_settings_backup_and_idempotence(self):
        path = self.home/'settings.json'
        original = '{"theme":"dark","mcpServers":{"elsewhere":{"command":"existing"}}}'
        path.write_text(original)
        app.merge_server(path, '/test/server')
        app.merge_server(path, '/test/server')
        self.assertEqual(json.loads(path.read_text())['theme'],'dark')
        self.assertIn('elsewhere',json.loads(path.read_text())['mcpServers'])
        copies = list(self.home.glob('*.bak'))
        self.assertEqual([p.read_text() for p in copies],[original])
        self.assertEqual(copies[0].stat().st_mode & 0o777,0o600)
        with self.assertRaises(ValueError):
            app.merge_server(path,'/other')
        path.write_text('invalid')
        with self.assertRaises(ValueError):
            app.merge_server(path,'/test/server')
        self.assertEqual(path.read_text(),'invalid')

    def test_reserved_slug_can_resume(self):
        self.cli('first',answers='demo\n\n\n\n\ny\n')
        self.assertEqual(json.loads(self.cli('demo','next'))['scope'],'plan')

    def test_missing_links_are_reported(self):
        self.assertIn('missing skill links',self.cli('doctor','--client','codex',ok=False))

    def test_client_settings_on_request_only(self):
        fake = self.home/'ResolveMCP'
        fake.write_text('#!/bin/sh\nexit 1\n')
        fake.chmod(0o700)
        with patch.dict(os.environ,CINEGABAI_MCP=str(fake)):
            for index,client in [('2','claude'),('4','cursor')]:
                path = app.config_path(client)
                self.cli('install',answers=index+'\nn\nn\nn\nn\n')
                self.assertFalse(path.exists())
                self.cli('install',answers=index+'\nn\ny\nn\nn\n')
                self.assertEqual(json.loads(path.read_text())['mcpServers'][app.SERVER]['command'],str(fake))
                self.assertIn('matches',self.cli('doctor','--client',client))
            self.cli('doctor','--live',ok=False)

    def test_new_codex_home(self):
        path = app.config_path('codex')
        def add(*args, **kwargs):
            self.assertTrue(path.parent.is_dir())
        response = '{"enabled":true,"transport":{"command":"/test/server","args":[]}}'
        with patch('onboarding.shutil.which',return_value='codex'), \
             patch('onboarding.subprocess.run',side_effect=add), \
             patch('onboarding.subprocess.check_output',return_value=response):
            app.configure('codex','/test/server')

    def test_edition_cli_is_project_scoped_and_preserves_history(self):
        initial = json.loads(self.cli('road', 'start', 'A travel film', '--edition', 'Portable'))
        self.assertEqual(initial['resolve']['mode'], 'portable')
        before = Path(initial['journal']).read_text()
        comp = self.home/'test.comp'
        comp.write_text('Tools = { mesh = SurfaceTracker {} }')
        report = json.loads(self.cli('road', 'edition', '--comp', str(comp)))
        self.assertEqual(report['dependencies'], {'surface':'planar'})
        self.assertEqual(Path(initial['journal']).read_text(), before)
        self.cli('road', 'edition', 'free')
        state = json.loads(self.cli('road','next'))
        self.assertEqual(state['resolve']['mode'],'free')
        self.assertEqual(state['brief'],'A travel film')
        self.cli('road','edition','typo',ok=False)
        self.assertFalse((self.home/'Movies/TravelAgent/unknown').exists())
