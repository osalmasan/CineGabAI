import json
import tempfile
import unittest
from pathlib import Path

import broll
import nomination as nom
from travel_agent import Run


class Nomination(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.db = self.home/'local.db'
        for i,tag in enumerate(['outdoor','food','people','street']):
            path = self.home/f'{i}.mov'
            path.touch()
            broll.save(self.db,path,30,180,[dict(time=2,faces=int(i==2),light=.5,
                close=i==2,horizontal=True,hash=['ffff','aaaa','5555','0000'][i],
                tags={tag:1})])

    def test_gap_and_repeat_filter(self):
        info = nom.nominate(self.db,'food',{'used':[str(self.home/'0.mov')]})
        self.assertEqual(info['indexed'],4)
        self.assertIn('establishing',info['gaps'])
        self.assertIn('reaction',info['gaps'])
        self.assertNotIn('detail',info['gaps'])
        self.assertTrue(all(r['path']!=str(self.home/'0.mov') for r in info['rows']))
        self.assertEqual(len(set(r['id'] for r in info['rows'])),len(info['rows']))

    def test_retained_is_explicit_and_reversible(self):
        a = nom.nominate(self.db,'food')['rows']
        target = next(r for r in a if r['role']=='detail')
        self.assertEqual(target['personal'],0)
        broll.vote(self.db,target['id'],'retained')
        def selected():
            return {r['id']:r for r in nom.nominate(self.db,'food')['rows']}
        self.assertGreater(selected()[target['id']]['personal'],0)
        broll.vote(self.db,target['id'],'reject')
        self.assertNotIn(target['id'],selected())
        broll.vote(self.db,target['id'],'forget')
        self.assertEqual(selected()[target['id']]['personal'],0)

    def test_default_project_and_blind_review(self):
        run = Run(self.home,'film')
        run.start('Memories','plan')
        nom.bind(run.dir,self.db,'food',None)
        self.assertEqual(run.next()['nominations']['indexed'],4)
        state = json.loads(run.state.read_text())
        state['phase']='spot'
        run.state.write_text(json.dumps(state))
        self.assertEqual(run.next()['nominations']['indexed'],4)
        state['phase']='review'
        run.state.write_text(json.dumps(state))
        self.assertNotIn('nominations',run.next())

    def test_selects_require_checked_ranges(self):
        rows = nom.nominate(self.db,'food')['rows']
        self.assertEqual(nom.selects(rows),[])
        checked = [dict(r,checked=True) for r in rows]
        self.assertTrue(nom.selects(checked))
        self.assertEqual(len(nom.selects(checked*2)),len(nom.selects(checked)))

    def test_generic_art_does_not_prove_detail(self):
        path = self.home/'art.mov'
        path.touch()
        broll.save(self.db,path,30,180,[dict(time=2,faces=1,light=.5,horizontal=True,
                    hash='00ff',tags={'art':1,'people':1})])
        info = nom.nominate(self.db,'people',{'used':[str(self.home/'1.mov')]})
        self.assertIn('detail',info['gaps'])

    def test_guarded_role_markers(self):
        from broll_resolve import audition_script
        rows = [dict(r,checked=True) for r in nom.nominate(self.db,'food')['rows']]
        script = audition_script(nom.selects(rows),'Test','p','t')
        compile(script,'draft','exec')
        self.assertIn('draft.AddMarker',script)
        self.assertIn('detail',script)
