import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CineGabAITest(unittest.TestCase):
    def test_identity(self):
        self.assertIn('CineGabAI', (ROOT/'agent.md').read_text())
        self.assertIn('CineGabAI', (ROOT/'AGENTS.md').read_text())
        self.assertIn('CineGabAI', (ROOT/'skills/cinematic-travel-director/SKILL.md').read_text())

    def test_legacy_and_new_share_journal(self):
        with tempfile.TemporaryDirectory() as home:
            def call(script, *args):
                return subprocess.check_output([sys.executable, ROOT/script, *args],
                    env=dict(os.environ, HOME=home), text=True)
            self.assertIn('CineGabAI', call('cinegabai.py','--help'))
            old = call('travel_agent.py','coast','start','Keep the harbor sound')
            self.assertEqual(json.loads(old), json.loads(call('cinegabai.py','coast','next')))
            call('cinegabai.py','coast','record','0','brief','Opening on waves')
            result = json.loads(call('travel_agent.py','coast','next'))
            self.assertEqual(result['phase'],'discover')
            self.assertEqual(result['last'][0]['evidence'],'Opening on waves')

    def test_static_identity(self):
        import xml.etree.ElementTree as ET
        assets = ROOT / 'brand'
        for name in ('app-icon','mark-dawn','horizontal-dawn','stacked-dawn','wordmark-ivory'):
            root = ET.parse(assets / 'svg' / (name + '.svg')).getroot()
            self.assertIn('CineGabAI', root.attrib['aria-label'])
            self.assertTrue((assets / 'png' / (name + '.png')).read_bytes().startswith(b'\x89PNG'))
        self.assertFalse(any(p.suffix in ('.mp4','.wav','.mov') for p in assets.rglob('*')))

    def test_no_placement_even_when_resuming(self):
        from travel_agent import Run
        with tempfile.TemporaryDirectory() as home:
            run = Run(home, 'harbor')
            run.start('Make a short film', 'edit')
            state = json.loads(run.state.read_text())
            self.assertNotIn('branding', state)
            state['branding'] = 'compare'
            run.state.write_text(json.dumps(state))
            self.assertNotIn('branding', run.next())
            self.assertEqual(json.loads(run.state.read_text()), state)
            for args in (['brand'], ['start','film','--branding','intro']):
                proc = subprocess.run([sys.executable, ROOT/'cinegabai.py','test',*args],
                                      env=dict(os.environ, HOME=home), capture_output=True)
                self.assertEqual(proc.returncode, 2)
                self.assertIn(b'usage:',proc.stderr)
