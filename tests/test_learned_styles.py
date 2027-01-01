"""Offline library contracts. No client or running editor required."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT/'skills/cinematic-look-director'
sys.path.insert(0, str(SKILL/'scripts'))

from travel_agent import Run


class Library(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)

    def cli(self, *args, ok=True):
        p = subprocess.run([sys.executable, SKILL/'scripts/looks.py', *args],
                           cwd=self.tmp, capture_output=True, text=True)
        self.assertEqual(p.returncode == 0, ok, p.stderr)
        return json.loads(p.stdout) if ok else p.stderr

    def test_discovery_and_routes(self):
        catalog = self.cli('list')
        self.assertEqual(catalog['tropical-paradise'], 'Tropical Paradise')
        self.assertEqual('Tropical', catalog['tropical'])
        info = self.cli('show', 'tropical')
        self.assertEqual(info['study']['references'], 4)
        self.assertFalse(info['default'])
        self.assertEqual(info["finish"], "depth")
        self.assertEqual(info["isolation"], "auto")
        self.assertNotIn('/Users/', json.dumps(info))
        for brief, expected in [('Try the Palm Bay look', True), ('Use Tropical V3', True),
                                ('Try Tropical', True), ('Tropical', True), ('Tropical.', True),
                                ('CineGabAI, try the Tropical color grade on my travel footage.', True),
                                ('Plan a tropical vacation', False)]:
            run = Run(self.tmp, 'film'+str(len(brief)))
            run.start(brief, 'plan')
            self.assertEqual('cinematic-look-director' in run.next()['skills'], expected)

    def test_suggest_only_relevant_flavors(self):
        self.assertNotIn('tropical', self.cli('suggest', 'neutral interview')['options'])
        for phrase in ('Palm Bay', 'Tropical V3', 'tropical'):
            self.assertEqual(self.cli('suggest', phrase)['options'][0], 'tropical')
        options = self.cli('suggest', 'moody emerald waterfall portrait')['options']
        self.assertIn('tropical', options)
        self.assertIn('natural', options)
        self.assertEqual(len(options), 3)
        self.cli('show', '../tropical', ok=False)

    def test_public_names(self):
        for brief in ('built-in looks only for a waterfall', 'skip Tropical for this waterfall'):
            self.assertNotIn('tropical', self.cli('suggest',brief)['options'])
        for phrase in ('Tropical Paradise', 'tropical-paradise'):
            self.assertEqual(self.cli('suggest', phrase)['options'][0], 'tropical-paradise')
        self.assertEqual(self.cli('show','tropical-paradise')['name'], 'Tropical Paradise')
        self.assertEqual(self.cli('show','tropical-v3')['key'], 'tropical')
        for data in (self.cli('list'), self.cli('show','tropical'), self.cli('suggest','Palm Bay'),
                     self.cli('suggest','Tropical V3')):
            self.assertNotRegex(json.dumps(data).lower(), 'palm bay|v3')
        for path in (ROOT/'docs/learned-styles.md', SKILL/'SKILL.md', SKILL/'learned/tropical/style.md'):
            self.assertNotRegex(path.read_text().lower(), 'palm bay|v3')
        built = self.cli('build','all',self.tmp/'all')['built']
        self.assertEqual(len(built),10)
        self.assertIn('tropical-paradise',built)
        self.assertNotIn('tropical',built)

    def test_discovery_is_lazy_and_rejects_shadowing(self):
        from learned_library import discover
        folder = self.tmp/'new-flavor'
        folder.mkdir()
        manifest = json.loads((SKILL/'learned/tropical/manifest.json').read_text())
        manifest['name'] = 'New look'
        (folder/'manifest.json').write_text(json.dumps(manifest))
        self.assertIn('new-flavor', discover(self.tmp, {'tropical'}))
        with self.assertRaises(ValueError):
            discover(self.tmp, {'new-flavor'})

    def test_launcher(self):
        result = subprocess.check_output([ROOT/'cinegabai', 'looks', 'show', 'tropical'],
                                         cwd=self.tmp, text=True)
        self.assertIn('recipe', json.loads(result))
