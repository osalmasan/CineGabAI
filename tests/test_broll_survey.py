import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import broll
import broll_survey as survey


class Survey(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.db = self.root/'shots.db'
        self.path = self.root/'a.mov'
        self.path.touch()
        self.samples = [dict(time=i,tags={'people':1},faces=i,light=.5,hash='abcd')
                        for i in (0,2)]
        broll.save(self.db,self.path,30,120,self.samples)
        self.con = broll.connect(self.db)
        self.addCleanup(self.con.close)
        survey.ensure(self.con)
        self.con.execute('INSERT INTO survey VALUES(?,?,?,?,?,?)',
                         (str(self.path),broll.stamp(self.path),'manual',survey.VERSION,
                          json.dumps(['walking','smiling']),2))
        self.con.commit()

    def test_discovery_keeps_exact_evidence_separate(self):
        self.assertFalse(broll.search(self.db,'walking and smiling',2))
        row, = broll.search(self.db,'walking and smiling',2,survey=True)
        self.assertEqual(row['ai_labels'],[])
        self.assertEqual(row['survey_labels'],['walking','smiling'])
        self.assertEqual(row['time'],2)
        self.assertFalse(broll.search(self.db,'walking',2,ai_only=True,survey=True))
        self.assertFalse(broll.search(self.db,'walking',2,survey=True,context={'used':[str(self.path)]}))

    def test_changed_index_and_model(self):
        broll.save(self.db,self.path,30,120,self.samples,'different')
        self.assertFalse(broll.search(self.db,'walking',2,survey=True))
        self.con.execute("UPDATE survey SET version='different', model='other'")
        self.con.commit()
        self.assertFalse(broll.search(self.db,'walking',2,survey=True))

    def test_no_clip_prediction_overrides_reviewed_range(self):
        row, = broll.search(self.db,'people',2,survey=True)
        broll.ai.annotate(self.db,[row],[b''],lambda *_: (['An empty street.'],{}))
        matches = broll.search(self.db,'smiles',2,survey=True)
        self.assertNotIn(row['id'],[match['id'] for match in matches])

    def test_quiet_and_static(self):
        self.assertEqual(survey.decode('No visible motion or smiles.'),[])
        self.assertIn('walking',survey.decode('A person walks down the street.'))

    def test_resume_does_not_load_model_and_rejects_changed_preview(self):
        inv = self.root/'survey.csv'
        inv.write_text('clip,relative_path,samples,fps,frames\n0,a.mov,0 2,30,120\n')
        previews = [self.root/f'0-{i}.jpg' for i in (0,1)]
        for f in previews:
            f.touch()
        key = broll.index_key(30.,120,[0.,2.],previews)
        broll.save(self.db,self.path,30,120,self.samples,key)
        with patch.object(survey,'predictor') as loader, patch.object(survey,'montage'):
            loader.return_value.return_value = ['Someone is waving.']
            self.assertEqual(survey.run(self.db,self.root,inv,self.root)['analyzed'],1)
            self.assertEqual(survey.run(self.db,self.root,inv,self.root)['reused'],1)
            loader.assert_called_once()
            previews[0].write_bytes(b'new')
            with self.assertRaises(ValueError):
                survey.run(self.db,self.root,inv,self.root)

    def test_invalid_batch_size(self):
        for n in [0,25]:
            with self.assertRaises(ValueError):
                survey.run(self.db,self.root,self.path,self.root,n)
