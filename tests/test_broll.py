import tempfile
import unittest
from pathlib import Path
import broll


class Finder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name)/'index.sqlite'
        for n, label in enumerate(['beach', 'beach', 'airplane']):
            p = self.db.parent/f'{n}.mov'
            p.touch()
            broll.save(self.db, p, 30, 150, [
                dict(time=2, tags={label: .8, ['palm','boat','sky'][n]: .7},
                     light=.5, hash=['0000','ffff','aaaa'][n], faces=0)])
    def find(self, q='find a seaside shot', **kwargs):
        return broll.search(self.db, q, seconds=2, **kwargs)

    def test_query(self):
        rows = self.find()
        self.assertEqual(len(rows), 2)
        self.assertEqual((rows[0]['in'],rows[0]['out']), (30,90))
        self.assertFalse(self.find('elephant'))
        self.assertFalse(self.find('beach without boats')[1:])
        self.assertFalse(broll.search(self.db,'beach',seconds=6))

    def test_votes(self):
        a,b = self.find()
        broll.vote(self.db,b['id'],'keep')
        self.assertEqual(self.find()[0]['id'],b['id'])
        broll.vote(self.db,b['id'],'reject')
        self.assertEqual(len(self.find()),1)
        broll.vote(self.db,b['id'],'forget')
        self.assertEqual(self.find(),[a,b])

    def test_context_and_change(self):
        a,b = self.find()
        self.assertEqual(self.find(context={'used':[a['path']], 'neighbors':[]}),[b])
        Path(b['path']).write_bytes(b'updated')
        self.assertEqual(self.find(),[a])

    def test_audition_guard(self):
        from broll_resolve import audition_script
        rows = self.find()
        with self.assertRaises(ValueError):
            audition_script(rows, 'Test')
        for r in rows:
            r['checked'] = True
        self.assertIn("endFrame=end)",audition_script(rows,"Test","p","t"))
        compile(audition_script(rows,'Test','p','t'), 'audition', 'exec')
        with self.assertRaises(ValueError):
            audition_script(rows+[rows[0]],'Test','p','t')
        rows[1]['fps'] = 60
        with self.assertRaises(ValueError):
            audition_script(rows,'Test','p','t')

    def test_context_preference_and_duplicates(self):
        a,b = self.find()
        self.assertGreater(self.find(context={'neighbors':[b]})[0]['context'],0)
        broll.save(self.db,Path(b['path']),30,150,[dict(time=2,tags={'beach':1},
                   light=.6,hash=a['hash'],faces=0)])
        self.assertEqual(len(self.find()),1)

    def test_motion_evidence_needs_multiple_samples(self):
        self.assertEqual(self.find('still'),[])
        path = self.db.parent/'0.mov'
        samples = [dict(time=i, tags={'beach':.7}, faces=0,light=.4,hash='aabbcc') for i in (1,2)]
        broll.save(self.db,path,30,150,samples)
        self.assertEqual(self.find('steady')[0]['path'],str(path.resolve()))

    def test_same_personal_signal_applies_to_unseen_match(self):
        a,b = self.find()
        broll.vote(self.db,a['id'],'keep')
        self.assertGreater(self.find()[1]['personal'],0)

    def test_query_skips_missing_media(self):
        a,b = self.find()
        Path(a['path']).unlink()
        self.assertEqual(self.find(),[b])
