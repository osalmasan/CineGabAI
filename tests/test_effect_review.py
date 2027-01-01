import unittest

from resolve_workflow import effect_passes


class EffectReview(unittest.TestCase):
    def setUp(self):
        self.job = dict(id='review', revision='a', frames=500, size=[1280,720],
                        changes=[dict(kind='zoom_push',start=50,end=65),
                                 dict(kind='combo',start=60,end=88),
                                 dict(kind='surface',start=302,end=334)])

    def test_overlap_and_separate(self):
        passes = effect_passes(self.job)
        self.assertEqual([p['span'] for p in passes], [[38,100],[294,342]])
        self.assertEqual(passes[0]['changes'],[0,1])

    def test_fall_back(self):
        for flags in (dict(mode='delivery'),dict(uncertain=True),dict(shots=[])):
            self.assertEqual([p['span'] for p in effect_passes(dict(self.job,**flags))], [[0,500]])

    def test_shared_solve(self):
        self.job['changes']=[dict(kind='planar',start=15,end=35,depends=['mesh'])]
        self.job['shots']=[dict(start=140,end=210,dependencies=['mesh'])]
        self.assertEqual(effect_passes(self.job)[0]['span'],[7,218])

    def test_all_effects_and_boundaries(self):
        for kind in ('hyper_slide','zoom_push','scramble','flicker','mosaic','planar',
                     'surface','camera3d','speed_ramp','combo'):
            self.assertEqual(effect_passes(dict(self.job,changes=[
                dict(kind=kind,start=0,end=500)]))[0]['span'],[0,500])

    def test_journal_keeps_disjoint_checks_and_rejects_incomplete_retry(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import Mock, patch
        from resolve_workflow import Workflow, plan
        with tempfile.TemporaryDirectory() as folder, patch('qwen_model.HOME', Path(folder)):
            flow = Workflow(Path(folder), 'project', 'copy')
            checks = []
            def verify(schedule):
                a,b = schedule['span']
                checks.append((a,b))
                return {'frames': b-a-int(len(checks)==2)}
            apply = Mock()
            with self.assertRaisesRegex(RuntimeError, 'incomplete'):
                flow.run(self.job, apply, verify, lambda:'fixed', lambda:None)
            result = flow.run(self.job, apply, verify, lambda:'fixed', lambda:None)
            apply.assert_called_once()
            self.assertEqual(checks, [(38,100),(294,342)]*2)
            self.assertEqual(result['proof']['frames'],110)
            self.assertEqual([p['span'] for p in plan(self.job)['passes']], [[38,100],[294,342]])

    def test_aligned_transfer_and_held_or_shifted_effect(self):
        from pathlib import Path
        import tempfile
        from playback import effect_reference
        if __package__:
            from .test_playback import movie
        else:
            from test_playback import movie
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp)/'a.mov', Path(tmp)/'b.mov'
            movie(a, cut=29)
            movie(b, cut=24)
            self.assertEqual(effect_reference(a,b,30,20,15,20)['frames'],20)
            for args in [(20,14,20), (80,75,10), (20,15,0)]:
                with self.assertRaises(ValueError):
                    effect_reference(a,b,30,*args)
            with self.assertRaises(ValueError):
                effect_reference(a,a,30,0,0,20)

    def test_local_control_uses_global_timing_and_detects_shared_failure(self):
        import tempfile
        from pathlib import Path
        from resolve_iteration import inspect_output
        if __package__:
            from .test_playback import movie
        else:
            from test_playback import movie
        with tempfile.TemporaryDirectory() as tmp:
            local, master, prior = [Path(tmp)/f'{name}.mov' for name in ('local','master','prior')]
            movie(master,cut=24,picture_only=True)
            movie(prior,cut=25,picture_only=True)
            spec = dict(mode='review',master=master,picture_only=True,
                        effect_controls=[dict(path=prior,start=15,end=40,reference_start=15)])
            # An excerpt of an independently approved reference can cover just the change.
            movie(local,cut=24,picture_only=True)
            with self.assertRaisesRegex(ValueError, 'Effect differs'):
                inspect_output(local,spec,30,87,(0,87),(96,54),False)
            spec['effect_controls'][0].update(reference_start=16, tolerance=1)
            report=inspect_output(local,spec,30,87,(0,87),(96,54),False)
            self.assertEqual(report['effects'][0]['frames'],25)
