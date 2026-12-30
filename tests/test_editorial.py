import unittest

from editorial import plan


def clip(i, role='detail', **options):
    return dict(dict(id=str(i), path=str(i), checked=True, fps=30, frames=180,
                     role=role, roles={k:int(k==role) for k in ('detail','reaction','action','establishing','transition')}, score=60, hash=hex(255 << (8*i)),
                     breakdown={'story':1}, **{'in':10,'out':160}), **options)


class EditorialTests(unittest.TestCase):
    def test_default_coverage(self):
        rows = [clip(i,r) for i,r in enumerate(['detail','reaction','action','establishing','transition'])]
        report = plan(rows+[clip(7,checked=False),clip(8,fps=24)])
        self.assertEqual([s['role'] for s in report['shots']],
                         ['establishing','action','detail','reaction','transition'])
        self.assertGreater(report['shots'][3]['out'],report['shots'][2]['out'])
        self.assertIn('perspective',report['missing'])
        self.assertFalse(report['callbacks'])
        self.assertTrue(all(s['purpose'] and s['sound']=='silence' for s in report['shots']))

    def test_directed(self):
        notes = [{'id':'1','motif':'ribbon','lead':3,'sound':'ambient'},
                 {'id':'2','motif':'ribbon'},
                 {'id':'3','view':'face','protect':[14,158],'sound':'sync','tail':2},
                 {'id':'4','motif':'ribbon','view':'angle'}]
        report = plan([clip(i) for i in range(1,5)],notes)
        self.assertEqual([s['id'] for s in report['shots']],['1','3','4'])
        self.assertEqual(report['decisions'][1]['choice'],'HOLD')
        self.assertEqual(report['callbacks'],[['1','4','ribbon']])
        self.assertEqual(report['shots'][0]['lead'],0)
        mid = report['shots'][1]
        self.assertLessEqual(mid['in'],14)
        self.assertGreaterEqual(mid['out'],158)
        self.assertEqual(mid['tail'],2)

    def test_alternative_and_bounds(self):
        rows = [clip(1),clip(2)]
        report = plan(rows,[{'id':'1','purpose':'','alternatives':[{'id':'2','purpose':'show scale'}]}])
        self.assertEqual(report['decisions'][0]['choice'],'REPLACE')
        self.assertEqual(report['shots'][0]['id'],'2')
        for note in [dict(protect=[9,99]),dict(lead=-1),dict(sound='unknown'),dict(lead=2)]:
            with self.assertRaises(ValueError):
                plan(rows,[dict(id='1',**note)])
        with self.assertRaises(ValueError):
            plan([clip(1),clip(2,fps=24)],[dict(id='1'),dict(id='2')])

    def test_automatic_protects_and_compares(self):
        rows = [clip(i,'reaction',breakdown={'emotion':i/12}) for i in range(1,13)]
        result = plan(rows)
        self.assertEqual(result['shots'][0]['id'],'12')
        self.assertEqual(result['shots'][0]['protect'],[10,160])
        self.assertEqual(len(result['shots']),1)

    def test_sound_and_silence(self):
        import tempfile
        import wave
        from pathlib import Path
        from editorial import mix
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'tone.wav'
            with wave.open(str(path),'wb') as f:
                f.setparams((1,2,48000,0,'NONE','NONE'))
                f.writeframes(b'\x80\x03'*288000)
            report = plan([clip(1,path=str(path)),clip(2,'reaction')],
                          [dict(id='1',sound='sync',tail=3),dict(id='2')])
            out = path.with_name('mix.wav')
            mix(report,out)
            with wave.open(str(out)) as w:
                self.assertEqual(w.getnframes(),report['frames']*1600)
                w.setpos(report['shots'][1]['record']*1600)
                self.assertTrue(any(w.readframes(3200)))
                w.readframes(1600)
                self.assertFalse(any(w.readframes(3200)))
            with self.assertRaises(FileExistsError):
                mix(report,out)
