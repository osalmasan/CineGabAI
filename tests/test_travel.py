from pathlib import Path
import tempfile
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/cinematic-travel-director/scripts'))
from travel import Project, encode, tokens


def sample(path, dest):
    if path.read_bytes() == b'bad':
        raise ValueError('unsupported')
    (dest / '1.jpg').write_bytes(b'image')
    return dict(samples=[dict(file='1.jpg', frame=1, seconds=.04)], frames=100,
                fps=25, duration=4, audio_tracks=1, warnings=[])


class Workflow(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.media = self.root/'rushes'
        self.media.mkdir()
        self.p = Project(self.root/'cache')
        self.addCleanup(self.p.db.close)
        for n in ('a','b','c'):
            (self.media/f'{n}.mov').write_text(n)
        self.assertEqual(self.p.scan(self.media, sample)['decoded'], 3)

    def test_dedup_changed_removed_and_repair(self):
        (self.media/'copy.mov').write_text('a')
        self.assertEqual(self.p.scan(self.media, sample)['decoded'], 0)
        self.assertEqual(len(self.p.rows()), 4)
        row = self.p.rows()[0]
        self.p.annotate(row['id'], dict(action='laugh', evidence='heard'))
        (self.media/'a.mov').write_text('x')
        (self.media/'b.mov').unlink()
        self.assertEqual(self.p.scan(self.media, sample)['decoded'], 1)
        self.assertEqual(len(self.p.rows()), 3)
        self.assertFalse(self.p.rows('laugh'))
        with self.assertRaises(ValueError):
            self.p.annotate(row['id'], dict(action='stale'))
        for jpg in (self.root/'cache').rglob('1.jpg'):
            jpg.unlink()
        self.assertEqual(self.p.scan(self.media, sample)['decoded'], 3)

    def test_unreadable_and_scope(self):
        (self.media/'a.mov').write_text('bad')
        self.assertEqual(len(self.p.scan(self.media, sample)['errors']), 1)
        self.assertEqual(len(self.p.rows()), 2)
        with self.assertRaises(ValueError):
            self.p.scan(self.root, sample)

    def test_budget_and_memory(self):
        rows = self.p.rows()
        for i, row in enumerate(rows):
            self.p.annotate(row['id'], dict(action='rare laugh' if i==2 else 'sea', evidence='seen'))
        self.assertEqual(len(self.p.rows('RARE laugh')), 1)
        self.p.remember(dict(brief='stay intimate', pins=[rows[2]['id']]))
        self.p.remember(dict(phase='shape'))
        packet = self.p.packet('shape', limit=1)
        self.assertEqual(packet['shots'][0]['id'], rows[2]['id'])
        self.assertEqual(packet['memory']['brief'], 'stay intimate')
        self.assertEqual(packet['omitted'], 2)
        self.assertEqual(packet['revision'], 2)
        self.assertLessEqual(tokens(encode(packet)), 1200)
        with self.assertRaises(ValueError):
            self.p.packet('shape', budget=5)
        self.assertNotIn('intimate', encode(self.p.packet('review')))
        (self.media/'c.mov').unlink()
        self.p.scan(self.media, sample)
        with self.assertRaisesRegex(ValueError, 'pin'):
            self.p.packet('shape')

    def test_profile(self):
        self.assertEqual(self.p.profile('shape', 'test')['tokens'], 1)
        self.assertEqual(self.p.profile('shape', 'test')['phase_total'], 2)

    def test_two_beats_preserved(self):
        uid = self.p.rows()[0]['id']
        for n in [1, 50]:
            self.p.annotate(uid, {'evidence':'seen','beats':[{'in':n,'out':n+10}]})
        self.assertEqual([b['in'] for b in self.p.inspect(uid)['note']['beats']], [1,50])

    def test_missing_cache_offline(self):
        from unittest.mock import patch
        from travel import encoding
        encoding.cache_clear()
        with patch.dict('os.environ', TIKTOKEN_CACHE_DIR=str(self.root/'absent')), patch(
                'requests.get',side_effect=AssertionError('network call')):
            with self.assertRaisesRegex(ValueError,'vocabulary'):
                tokens('hello')

    def test_decoder_failure(self):
        import av
        from unittest.mock import patch
        with patch('adaptive.av.open',side_effect=av.error.DecoderNotFoundError(1,'unsupported')):
            result = self.p.scan(self.media)
        self.assertEqual(len(result['errors']),3)
        self.assertEqual(self.p.rows(),[])

    def test_lossless_compact_catalog(self):
        for row in self.p.rows():
            self.p.annotate(row['id'],dict(evidence='seen',subject='door'))
        packed=self.p.catalog()
        rows=[dict(zip(packed['columns'],r)) for r in packed['rows']]
        self.assertEqual(rows,self.p.rows())
        self.assertEqual(packed['total'],3)
        self.assertEqual(self.p.catalog(offset=1)['rows'],packed['rows'][1:])
        with self.assertRaises(ValueError):
            self.p.catalog(budget=5)

    def test_effects_handoff(self):
        uid=self.p.rows()[1]['id']
        self.p.remember(dict(pins=[uid],effects=[dict(id=uid,peak=120,status='proposed')],proof='blind.mov'))
        packet=self.p.packet('effects',query='unrelated')
        self.assertEqual(packet['memory']['effects'][0]['peak'],120)
        self.assertEqual(packet['shots'][0]['id'],uid)
        self.assertNotIn('effects',encode(self.p.packet('review')))

    def test_blind_pair(self):
        pair=['v7.mov','v9.mov']
        self.p.remember(dict(proof=pair,variant_key={'v7.mov':'treated'},intent='nostalgia'))
        blind=self.p.packet('review')
        self.assertEqual(blind['proof'],pair)
        self.assertNotIn('treated',encode(blind))
        self.assertNotIn('nostalgia',encode(blind))
        with self.assertRaises(ValueError):
            self.p.remember(dict(proof={'clean':'v7.mov','treated':'v9.mov'}))
