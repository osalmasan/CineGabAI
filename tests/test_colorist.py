import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/resolve-colorist/scripts'))
from colorist import measure, propose, verdict
from resolve_grade import check_target, neutral

class Colorist(unittest.TestCase):
    def sample(self, value):
        return measure(np.full((10,10,3), value), [0,0,1,1])

    def test_matte(self):
        a=np.zeros((10,20,3))
        a[:,5:15]=.4
        self.assertAlmostEqual(measure(a,[.25,0,.75,1])['mid'],.4)
        with self.assertRaises(ValueError):
            measure(a,[0,0,0,1])

    def test_revision(self):
        base=self.sample(.25)
        gain=propose(base,.4,1.)
        self.assertTrue(1 < gain <= 1.12)
        self.assertLess(propose(self.sample(.5),.4,gain),gain)
        self.assertEqual(verdict(base,self.sample(.398),.4),'review')
        self.assertEqual(verdict(base,self.sample(.29),.4),'revise')
        self.assertEqual(verdict(base,self.sample(.19),.4),'reject')
        bad=dict(self.sample(.4),high_clip=.04)
        self.assertEqual(verdict(base,bad,.4),'reject')

    def test_feedback(self):
        self.assertAlmostEqual(propose(self.sample(.51),.48,.974,self.sample(.524)),.9183,places=4)
        self.assertEqual(propose(self.sample(.25),.4,1.03,self.sample(.25)),1.03)

    def test_preflight(self):
        node=dict(label='EXP', enabled=True, tools=[], lut='', cdl=neutral(2))
        check_target(node,'EXP',2,1.05)
        for change in [dict(enabled=False),dict(tools=['Custom Curves']),dict(lut='x'),
                       dict(label='Balance'),dict(cdl=neutral(1))]:
            with self.assertRaises(ValueError):
                check_target(dict(node,**change),'EXP',2,1.05)
        for x in [float('nan'),1.8,0]:
            with self.assertRaises(ValueError):
                check_target(node,'EXP',2,x)

class Balance(unittest.TestCase):
    def test_balance(self):
        from balance import solve
        patches=np.array([[.21,.2,.19],[.42,.4,.38],[.63,.6,.57]])
        solution=solve(patches,'display')
        result=patches*solution['slope']
        self.assertLess(np.max(np.ptp(result,axis=1)),.00001)
        np.testing.assert_allclose(result@[.2126,.7152,.0722],patches@[.2126,.7152,.0722],atol=1e-6)
        self.assertEqual(solve(patches,'dwg')['slope'],[1,1,1])
        for bad in (patches[:1],[[0,0,0]]*3,[[.4,.4,.4],[.4,.3,.2]],[[.99,.7,.5]]*3):
            with self.assertRaises(ValueError):
                solve(bad,'display')

    def test_overshoot_and_highlights(self):
        from balance import feedback
        warm=np.array([[.6,.4,.3],[.5,.3,.2]])
        cool=np.array([[.3,.4,.5],[.2,.3,.4]])
        self.assertTrue(.4 < feedback(warm,cool,False) < .7)
        self.assertLess(feedback(warm,np.ones((2,3))*.4,True),1)
        self.assertEqual(feedback(warm,warm,False),0)

    def test_shadow_guard(self):
        from balance import protect_blacks
        trim={'slope':[1,1,1],'offset':[-.027,.005,.046]}
        fixed=protect_blacks(trim,.34)
        self.assertEqual(fixed['offset'],[0,0,0])
        self.assertTrue(fixed['slope'][0]<1<fixed['slope'][2])
        with self.assertRaises(ValueError):
            protect_blacks(trim,.01)

    def test_channel_limits(self):
        from resolve_grade import correction
        for trim in [dict(slope=[1,1,1.4],offset=[0,0,0]),
                     dict(slope=[1,1,1],offset=[0,.1,.1]),
                     dict(slope=[.95,1,1],offset=[0,.03,0])]:
            with self.assertRaises(ValueError):
                correction(1,trim)

    def test_proof_geometry(self):
        from balance import compare_scopes
        from unittest.mock import patch
        row=dict(high_clip=.0002,black=.001)
        with patch('colorist.scan',side_effect=[((1280,720,'24'),[row]),((720,1280,'24'),[row])]):
            with self.assertRaises(ValueError):
                compare_scopes([{'id':'one'}],'a','b')
        with patch('colorist.scan',side_effect=[(1,[row]),(1,[dict(row,high_clip=.004)])]):
            self.assertTrue(compare_scopes([{'id':'one'}],'a','b')['one']['clipped'])

    def test_pass_script(self):
        from prepare_pass import prepare
        plan={'clips':[{'item':'abc','nodes':[{'label':'BALANCE'}]}]}
        target={'item':'abc','node':1,'label':'BALANCE','gain':1.02}
        code=prepare(plan,[target])
        protected=prepare(plan,[dict(item='abc',protect=True)])
        self.assertIn('[None]',protected)
        compile(code,'mcp','exec')
        self.assertIn('result=apply_pass(project,',code)
        for bad in (dict(target,item='stale'),dict(target,gain=2),dict(target,label='EXP')):
            with self.assertRaises(ValueError):
                prepare(plan,[bad])

class ExposureTest(unittest.TestCase):
    def test_visible_subject_and_frame_guards(self):
        from colorist import exposure_check
        base=dict(mid=.16,subject=[.25,.24],low=.02,high=.73,high_clip=0.,black=0.)
        lifted=dict(base,subject=[.33,.32],low=.018,high=.79)
        self.assertEqual(exposure_check(base,lifted,.33),'review')
        for change in [dict(high=.995),dict(low=.001),dict(subject=[.4,.25]),
                       dict(high_clip=.01),dict(subject=[.22,.22])]:
            self.assertEqual(exposure_check(base,dict(lifted,**change),.33),'reject')
        base['subject_color']=[[1.,1.,1.],[1.,1.,1.]]
        lifted['subject_color']=[[1.,1.,1.],[1.1,1.,.9]]
        self.assertEqual(exposure_check(base,lifted,.33),'reject')
