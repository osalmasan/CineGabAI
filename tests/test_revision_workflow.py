import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from resolve_workflow import Workflow, plan, classify, dashboard


class TestAdaptive(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.enterContext(unittest.mock.patch("qwen_model.HOME",self.root/"qwen"))
        self.source = self.root/'media'
        self.source.write_bytes(b'foo')
        self.flow = Workflow(self.root, 'project', 'copy')
        self.job = dict(id='one', revision='v1', frames=200, changes=[
            dict(kind='title', start=20, end=40, depends=['clip'])])

    def test_six_routes(self):
        for kind in ('title','transition','face','replacement','tracking','sfx'):
            self.assertTrue(classify(kind))
        with self.assertRaises(ValueError):
            classify('guess')
        self.assertEqual(plan(self.job)['span'], [16,44])
        self.assertEqual(plan(dict(self.job, mode='delivery'))['span'], [0,200])
        self.assertEqual(plan(dict(self.job, uncertain=True))['span'], [0,200])
        self.job['changes'].append(dict(kind='transition',start=60,end=80))
        self.assertEqual(plan(self.job)['span'], [16,92])

    def test_reuse_and_invalidation(self):
        compute = Mock(return_value={'people':1})
        for _ in range(2):
            self.flow.analysis(self.source,'v1',compute)
        self.assertEqual(compute.call_count,1)
        self.source.write_bytes(b'longer')
        self.flow.analysis(self.source,'v1',compute)
        self.flow.analysis(self.source,'v2',compute)
        self.assertEqual(compute.call_count,3)
        self.flow.remember('solve', ['clip'])
        self.flow.remember('preview', ['solve'])
        self.flow.remember('audio', ['music'])
        self.assertEqual(self.flow.invalidate(['clip']), ['preview','solve'])
        self.assertIn('audio',self.flow.state['artifacts'])

    def test_tracking_records_only_this_decision(self):
        from resolve_workflow import ShotProbe
        probe = Mock(spec=ShotProbe, hits=3, renders=2)
        def choose(**kwargs):
            probe.hits += 1
            return dict(selected='window', window=dict(first={}))
        self.job['changes'][0]['kind'] = 'tracking'
        with unittest.mock.patch('roto.adaptive_isolation', choose):
            result = self.flow.run(self.job, Mock(), lambda s: dict(frames=36),
                                   lambda: 'state', lambda: None, isolation=dict(probe=probe))
        self.assertEqual(result['tracking']['diagnostics'], dict(hits=1, renders=0))

    def test_recover_without_replaying(self):
        apply = Mock(return_value='after')
        inspect = Mock(side_effect=[ValueError('retry'), {'frames':28}])
        state = Mock(side_effect=['before','after','after','after','after','after'])
        with self.assertRaises(ValueError):
            self.flow.run(self.job, apply, inspect, state, lambda: None)
        again = Workflow(self.root,'project','copy')
        result = again.run(self.job, apply, inspect, state, lambda: None)
        self.assertEqual(result['phase'],'verified')
        apply.assert_called_once()
        self.assertEqual(dashboard(self.root)['verified'],1)
        with self.assertRaises(RuntimeError):
            again.run(self.job, apply, inspect, state, lambda: None)

    def test_uncertain_mutation_never_replays(self):
        apply = Mock(side_effect=RuntimeError('partial'))
        for _ in range(2):
            with self.assertRaises(RuntimeError):
                self.flow.run(self.job,apply,Mock(),lambda:'before',lambda:None)
        apply.assert_called_once()

    def test_drift_during_check(self):
        state = Mock(side_effect=['before','after','outside'])
        with self.assertRaises(RuntimeError):
            self.flow.run(self.job,lambda *_:None,lambda *_:{'frames':28},state,lambda:None)

    def test_monitor_blocks_render_job(self):
        from resolve_workflow import render_range
        host = Mock()
        host.GetCurrentRenderMode.return_value = 1
        host.GetCurrentRenderFormatAndCodec.return_value = {'format':'mov'}
        host.IsRenderingInProgress.return_value = False
        graph = host.GetCurrentTimeline().GetNodeGraph()
        graph.GetNumNodes.return_value = 1
        graph.GetNodeLabel.return_value = 'False Color | Monitor'
        graph.GetToolsInNode.return_value = ['False Color']
        graph.GetNodeEnabled.return_value = True
        with self.assertRaisesRegex(RuntimeError, 'False Color'):
            render_range(host, self.root/'review.mov', plan(self.job), 1000, 200, Mock())
        host.AddRenderJob.assert_not_called()

    def test_range_render_only_own_job(self):
        from resolve_workflow import render_range
        host = Mock()
        host.GetCurrentRenderMode.return_value = 1
        host.GetCurrentRenderFormatAndCodec.return_value = {'format':'mov'}
        host.IsRenderingInProgress.return_value = False
        host.GetCurrentTimeline().GetNodeGraph().GetNumNodes.return_value = 0
        host.AddRenderJob.return_value = 'job'
        host.GetRenderJobStatus.return_value = {'JobStatus':'Complete'}
        path = self.root/'review.mov'
        host.StartRendering.side_effect = lambda job: path.write_bytes(b'approved')
        schedule = plan(self.job)
        host.IsRenderingInProgress.side_effect = [False, True, True, False]
        guard = Mock()
        # Leave the resource monitor and subprocess clocks untouched.
        with unittest.mock.patch('resolve_workflow.time') as clock:
            clock.monotonic.side_effect = [0, .05, .21]
            sleep = clock.sleep
            render_range(host, path, schedule, 1000, 200, guard)
        self.assertEqual(sleep.call_args_list, [unittest.mock.call(.05)] * 2)
        self.assertEqual(guard.call_count, 5)  # setup, settings, job, heartbeat, completion
        settings = host.SetRenderSettings.call_args.args[0]
        self.assertEqual((settings['MarkIn'],settings['MarkOut']),(1016,1043))
        host.StartRendering.assert_called_once_with('job')
        with self.assertRaises(ValueError):
            render_range(host, path, plan(self.job), 1000, 200, lambda:None)

    def test_director_offers_workflow_only_on_edit(self):
        from travel_agent import Run
        run=Run(self.root, 'demo')
        run.start('Bench','edit')
        self.assertNotIn('adaptive', run.next())
        state=json.loads(run.state.read_text())
        state['phase']='edit'
        run.state.write_text(json.dumps(state))
        self.assertEqual(run.next()['adaptive']['verified'],0)
        self.assertIsInstance(run.workflow('project','copy'), Workflow)

    def test_reconcile_requires_original_state_and_evidence(self):
        with self.assertRaises(RuntimeError):
            self.flow.run(self.job,Mock(side_effect=RuntimeError()),Mock(),lambda:'a',lambda:None)
        with self.assertRaises(RuntimeError):
            self.flow.reconcile('one',lambda:'b',lambda:None,'verified')
        self.flow.reconcile('one',lambda:'a',lambda:None,'confirmed untouched')
        self.assertFalse(self.flow.state['batches'])

    def test_dependency_footprints_and_shared_effects(self):
        job=dict(self.job,shots=[
            dict(start=0,end=60,dependencies=['clip'],motion='fast',occlusion=True),
            dict(start=60,end=110,dependencies=['other']),
            dict(start=150,end=200,dependencies=['clip'])])
        result=plan(job)
        self.assertEqual(result['span'],[0,200])
        self.assertEqual(result['shots'][0]['complexity'],'complex')
        self.assertEqual(len(result['shots']),2)
        job['changes'][0].pop('depends')
        self.assertEqual(plan(job)['span'],[0,200])

    def test_bad_tracking_preflight_does_not_leave_uncertain_write(self):
        self.job['changes'][0]['kind']='tracking'
        with self.assertRaises(ValueError):
            self.flow.run(self.job,Mock(),Mock(),lambda:'a',lambda:None)
        self.assertFalse(self.flow.state['batches'])

    def test_qwen_contention_defers_before_write(self):
        from resolve_workflow import render_budget
        with render_budget(),self.assertRaisesRegex(RuntimeError,'Qwen'):
            self.flow.run(self.job,Mock(),Mock(),lambda:'a',lambda:None)
        self.assertFalse(self.flow.state['batches'])

    def test_draft_budget(self):
        job=dict(self.job,mode='draft',size=[3840,2160])
        self.assertEqual(plan(job)['size'],[960,540])
        self.assertEqual(plan(job)['workers'],1)

    def test_native_proof_rejects_empty_tracking_and_stale_copy(self):
        from resolve_workflow import native_check
        host=Mock()
        host.GetCurrentTimeline.return_value.GetUniqueId.return_value='other'
        with self.assertRaises(RuntimeError):
            native_check(host,'copy',self.root/'a.mov',plan(self.job),{},lambda:None)
        host.SetRenderSettings.assert_not_called()
        host.GetCurrentTimeline.return_value.GetUniqueId.return_value='copy'
        with self.assertRaises(ValueError):
            native_check(host,'copy',self.root/'a.mov',plan(self.job),dict(tracked=True),lambda:None)
        host.SetRenderSettings.assert_not_called()

    def test_delivery_cannot_be_a_preview(self):
        from resolve_workflow import render_range
        host=Mock()
        with self.assertRaises(ValueError):
            render_range(host,self.root/'wrong.mov',dict(mode='delivery',span=[10,40],size=[320,180]),0,200,lambda:None)
        host.SetRenderSettings.assert_not_called()

    def test_failed_check_can_be_reconciled_after_restore(self):
        with self.assertRaises(ValueError):
            self.flow.run(self.job,Mock(),Mock(side_effect=ValueError()),lambda:'a',lambda:None)
        self.flow.reconcile('one',lambda:'a',lambda:None,'restored pre-edit state')
        self.assertEqual(self.flow.state['batches'],{})

    def test_no_dependency_disclosure_clears_cache(self):
        self.flow.remember('shot',['other'])
        job=dict(self.job,shots=[dict(start=0,end=50,dependencies=['unmatched'])])
        self.flow.run(job,Mock(),lambda _:dict(frames=200),lambda:'a',lambda:None)
        self.assertFalse(self.flow.state['artifacts'])
