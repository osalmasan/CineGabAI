import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
FX = ROOT/'skills/cinematic-effects-director'


def cue(*args, valid=True):
    p = subprocess.run([sys.executable, FX/'scripts/cue.py', *map(str, args)],
                       capture_output=True, text=True)
    if valid:
        assert p.returncode == 0, p.stderr
        return json.loads(p.stdout)
    assert p.returncode != 0 and 'Traceback' not in p.stderr, p.stdout


class Effects(unittest.TestCase):
    def test_conform(self):
        shot = cue('slow',48,24,0,48,24,120)
        self.assertEqual(shot['record'], [96,144])
        self.assertEqual(shot['speed_percent'], '50')
        self.assertEqual(cue('slow','60000/1001','24000/1001',10,70,17,42)['speed_percent'],'40')
        self.assertEqual(cue('slow',24,24,0,48,24,120)['speed_percent'],'100')

    def test_refuse_invalid_conform(self):
        for args in [(24,30,0,40,10,100),(48,24,0,48,48,100),
                     (48,24,0,48,10,3),(48,0,0,48,20,50),(48,24,-1,48,20,50)]:
            cue('slow',*args,valid=False)

    def test_overlap(self):
        self.assertFalse(cue('join',8,0,0)['fits'])
        self.assertFalse(cue('join',8,3,10)['fits'])
        self.assertTrue(cue('join',8,4,4)['fits'])
        cue('join',7,4,4,valid=False)
        cue('join',8,-1,4,valid=False)

    def test_styles_and_recipes(self):
        presets = json.loads((FX/'styles/cinematic-presets.json').read_text())
        self.assertEqual(len(presets),10)
        doc = (FX/'SKILL.md').read_text()
        for key in presets:
            data=cue('style',key)
            self.assertEqual(data,presets[key])
            self.assertEqual(set(data),{'intent','try','protect','alternative'})
            self.assertIn(key,doc)
        cue('style','unknown',valid=False)
        for name in ['camera-effects','transitions','speed-ramps','film-optics','atmosphere',
                     'fusion-effects','music-reactive','quality-control']:
            ref = 'references/'+name+'.md'
            self.assertIn(ref,doc)
            self.assertTrue((FX/ref).is_file())

    def test_budget(self):
        sys.path.insert(0,str(ROOT/'skills/cinematic-travel-director/scripts'))
        from travel import tokens
        root = tokens((FX/'SKILL.md').read_text())
        longest = max(tokens(f.read_text()) for f in (FX/'references').glob('*.md'))
        style = max(tokens(json.dumps(v)) for v in json.loads((FX/'styles/cinematic-presets.json').read_text()).values())
        self.assertLess(root+longest+style,1150)
        director = tokens((ROOT/'skills/cinematic-travel-director/SKILL.md').read_text())
        self.assertLess(director,555)
