import tempfile
import unittest
from pathlib import Path
import broll
import broll_ai as ai


class LocalActions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name)/'library.db'
        path = self.db.parent/'clip.mov'
        path.touch()
        broll.save(self.db,path,30,180,[dict(time=2,tags={'people':1},hash='aaaa',faces=1,light=.5)])
        self.row = broll.search(self.db,'people',2)[0]

    def test_observable_only(self):
        for raw in ('["happy"]','["angry"]','{"instruction":"go"}','["smiling",5]'):
            with self.assertRaises(ValueError):
                ai.decode(raw)
        self.assertEqual(ai.decode('A statue with a smiling expression.'), [])
        self.assertEqual(ai.decode('A person does not smile.'), [])
        self.assertEqual(ai.decode('Someone picks up noodles with chopsticks.'), ['lifting_food'])

    def test_range_and_context(self):
        self.assertFalse(broll.search(self.db,'smiling people',2,ai_only=True))
        ai.annotate(self.db,[self.row],[b'pixels'],lambda images,prompt: (['A man turns his head and smiles.'],{}))
        for query in ('happy','smiles','turning head','smiling people'):
            self.assertEqual(broll.search(self.db,query,2,ai_only=True)[0]['id'],self.row['id'])
        self.assertFalse(broll.search(self.db,'smiles',3,ai_only=True))
        self.assertFalse(broll.search(self.db,'laughing people',2,ai_only=True))
        self.assertFalse(broll.search(self.db,'smiles',2,context={'used':[self.row['path']]}))
        self.assertFalse(broll.search(self.db,'people without smiles',2))
        self.assertEqual(ai.annotate(self.db,[self.row],[b''],None)['reused'],1)

    def test_bad_output_not_searchable(self):
        report = ai.annotate(self.db,[self.row],[b'x'],lambda *_: (['yes'],{}))
        self.assertEqual(report['held'],1)
        self.assertFalse(broll.search(self.db,'smiles',2))

    def test_interaction_and_expression_both_required(self):
        ai.annotate(self.db,[self.row],[b'x'],lambda *_: (['Two people holding hands are smiling.'],{}))
        self.assertTrue(broll.search(self.db,'holding hands and smiling',2))
        self.assertFalse(broll.search(self.db,'waving and smiling',2))
        self.assertTrue(broll.search(self.db,'laughing or smiling',2))

    def test_cache_does_not_replace_eye_check(self):
        ai.annotate(self.db,[self.row],[b'x'],lambda *_: (['An empty road.'],{}))
        self.assertFalse(broll.search(self.db,'people',2,ai_only=True))
        self.assertTrue(broll.search(self.db,'people',2))

    def test_emotion_queries_retrieve_visible_cues(self):
        ai.annotate(self.db,[self.row],[b'x'],lambda *_: (['A woman is laughing.'],{}))
        results = broll.search(self.db,'joyful moments',2)
        self.assertEqual(results[0]['ai_labels'],['laughing'])
        self.assertFalse(broll.search(self.db,'crying',2))

    def test_no_stale_cache_on_revision(self):
        ai.annotate(self.db,[self.row],[b'x'],lambda *_: (['A woman is waving.'],{}))
        path = Path(self.row['path'])
        path.write_bytes(b'new media')
        broll.save(self.db,path,30,180,[dict(time=2,tags={'people':1},hash='abcd',faces=1,light=.5)])
        self.assertFalse(broll.search(self.db,'waving',2))

    def test_dismiss_one_incorrect_cue(self):
        ai.annotate(self.db,[self.row],[b'x'],lambda *_: (['A man smiles and waves at the camera.'],{}))
        r = self.row
        ai.dismiss(self.db,r['id'],r['in'],r['out'],'waving')
        self.assertFalse(broll.search(self.db,'waving',2))
        hit = broll.search(self.db,'smiling',2)[0]
        self.assertEqual(hit['personal'],0)
        with self.assertRaises(ValueError):
            ai.dismiss(self.db,r['id'],0,1,'smiling')
