import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import roto
from resolve_edition import Edition, detect, installed
from travel_agent import Run
from resolve_workflow import Workflow, plan


class Editions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.runbook = Run(self.home, 'film')
        self.enterContext(patch('qwen_model.HOME', self.home/'qwen'))
        self.job = dict(id='a', revision='one', frames=120,
                        changes=[dict(kind='surface', start=10, end=40)])

    def test_live_overrides_bundle_and_missing_tool_wins(self):
        host = Mock()
        host.GetProductName.return_value = 'DaVinci Resolve Studio'
        host.GetVersionString.return_value = '21.2.1'
        host.Fusion().FindReg.side_effect = lambda k: k != 'SurfaceTracker'
        caps = detect('studio', host)
        self.assertEqual(caps.choose('surface'), 'planar')
        self.assertEqual(caps.choose('camera3d'), 'camera3d')
        host.GetProductName.return_value = 'DaVinci Resolve'
        self.assertEqual(detect('studio',host).choose('camera3d'),'planar')
        host.Fusion().AddTool.assert_not_called()

    def test_restricted_hosts_and_modes(self):
        for caps in (Edition('portable','studio'), Edition('free','studio'),
                     Edition('studio','free'), Edition('auto','unknown')):
            for feature, fallback in [('magic_mask','polygon'), ('intellitrack','point'),
                                      ('surface','planar'), ('camera3d','planar'),
                                      ('speed_warp','speed_ramp'), ('temporal_nr','manual')]:
                self.assertEqual(caps.choose(feature),fallback)
        self.assertEqual(Edition('auto','studio').choose('surface'),'surface')
        self.assertEqual(Edition('auto','studio',missing=('surface','planar')).choose('surface'),'point')
        with self.assertRaises(ValueError):
            Edition('typo','studio')
        with self.assertRaises(ValueError):
            Edition().choose('unlisted')

    def test_offline_and_ambiguous_bundle(self):
        import plistlib
        self.assertEqual(installed([self.home]).host,'unknown')
        for title in ['DaVinci Resolve Studio','DaVinci Resolve']:
            folder = self.home/(title+'.app')/'Contents'
            folder.mkdir(parents=True)
            (folder/'Info.plist').write_bytes(plistlib.dumps(dict(CFBundleName=title)))
            if title.endswith('Studio'):
                self.assertEqual(installed([self.home]).host,'studio')
        self.assertEqual(installed([self.home]).host,'unknown')

    def test_portable_packet_and_legacy_journal(self):
        self.runbook.start('Family','edit',edition='portable')
        self.assertEqual(self.runbook.next()['resolve']['mode'],'portable')
        other = Run(self.home,'other')
        other.start('Documentary','plan')
        self.assertEqual(other.next()['resolve']['mode'],'auto')
        self.assertEqual(self.runbook.edition().choose('surface'),'planar')

    def test_route_before_writing_and_hold_unsupported(self):
        caps = Edition('portable','studio')
        route = plan(self.job,edition=caps)['actions'][0]
        self.assertEqual(route['selected'],'planar')
        flow = Workflow(self.home,'p','t',edition=caps)
        apply = Mock()
        result = flow.run(self.job,apply,lambda s:dict(frames=s['span'][1]-s['span'][0]),
                          lambda:'state',lambda:None)
        self.assertEqual(apply.call_args.args[0][0]['kind'],'planar')
        self.assertEqual(result['plan']['actions'][0]['requested'],'surface')
        self.assertEqual(self.job['changes'][0]['kind'],'surface')
        self.job['changes'][0]['kind']='temporal_nr'
        with self.assertRaisesRegex(ValueError,'manual'):
            flow.run(dict(self.job,id='b'),apply,Mock(),lambda:'state',lambda:None)
        apply.assert_called_once()

    def test_portable_helpers_hold_before_studio_write(self):
        caps = Edition('portable','studio')
        clip, comp = Mock(), Mock()
        with caps.active():
            self.assertEqual(roto.mask_route(complex_edge=True),'Fusion Polygon')
            with self.assertRaises(ValueError):
                roto.magic(clip,seeded=True,complex_edge=True)
            with self.assertRaises(ValueError):
                roto.branch(comp,'person',complex_edge=True)
            clip.GetCurrentVersion.return_value = dict(versionType=0,versionName='window')
            clip.GetNodeGraph().GetToolsInNode.return_value=['Power Windows','Tracking']
            with self.assertRaisesRegex(RuntimeError,'Polygon'):
                roto.adaptive_isolation(clip,lambda:dict(reasons=['spill']),
                                        mask_version='AI',guard=lambda:None)
        clip.LoadVersionByName.assert_not_called()
        clip.CreateMagicMask.assert_not_called()
        comp.AddTool.assert_not_called()

    def test_corrected_window_rechecks_without_loading_studio_version(self):
        caps = Edition('free','studio')
        clip = Mock()
        state = dict(versionName='original',versionType=0)
        clip.GetCurrentVersion.side_effect=lambda:dict(state)
        clip.GetVersionNameList.return_value=['original','fixed','studio']
        clip.LoadVersionByName.side_effect=lambda name,_: state.update(versionName=name) or True
        clip.GetNodeGraph().GetToolsInNode.return_value=['Power Windows','Tracking']
        good=dict(reasons=[],limits={},reference='control',run=3,frames=[1,2,3])
        bad=dict(good,reasons=['drift'])
        with caps.active():
            result=roto.adaptive_isolation(clip,Mock(side_effect=[bad,good]),guard=lambda:None,
                                          mask_version='studio',window_version='fixed')
        self.assertEqual(result['selected'],'Corrected Power Window')
        clip.LoadVersionByName.assert_called_once_with('fixed',0)

    def test_portable_graph_and_static_overlay_hold_before_mutation(self):
        from resolve_iteration import batch
        caps=Edition('portable','studio')
        graph=self.home/'graph.comp'
        graph.write_text('Tools = { A = SurfaceTracker { }, B = Tracker { IsAI = true }, C = Dimension.CameraTracker {} }')
        self.assertEqual(caps.inspect_comp(graph.read_text()),
                         dict(surface='planar',camera3d='planar',intellitrack='point'))
        apply=Mock()
        with self.assertRaisesRegex(ValueError,'dependencies'):
            Workflow(self.home,'p','t',edition=caps).run(
                dict(self.job,comps=[str(graph)]),apply,Mock(),Mock(),Mock())
        apply.assert_not_called()
        item=Mock()
        with caps.active(), self.assertRaisesRegex(ValueError,'SurfaceTracker'):
            batch([item],[dict(recipe='overlay',value=.5,index=0,tool='mesh')])
        item.GetFusionCompByIndex.assert_not_called()

    def test_unknown_host_and_store_automation(self):
        self.assertEqual(Edition('auto','studio',app_store=True).packet()['automation'],'manual / offline')
        self.assertEqual(Edition().packet()['target'],'free')
        self.assertEqual(Edition('portable','studio',source='live').packet()['automation'],'connected')
        for host in ('unknown','free'):
            caps=Edition('studio',host)
            self.assertEqual(caps.packet()['automation'],'manual / offline')
            self.assertFalse(caps.studio)

    def test_portable_timeline_audits_color_and_fusion(self):
        caps=Edition('portable','studio')
        timeline, item=Mock(),Mock()
        timeline.GetTrackCount.return_value=1
        timeline.GetItemListInTrack.return_value=[item]
        graph=item.GetNodeGraph.return_value
        graph.GetNumNodes.return_value=1
        graph.GetToolsInNode.return_value=['AI Magic Mask']
        item.GetFusionCompCount.return_value=1
        def export(path,index):
            Path(path).write_text('Tools = { A = Dimension.CameraTracker {} }')
            return True
        item.ExportFusionComp.side_effect=export
        self.assertEqual(caps.inspect_timeline(timeline),dict(magic_mask='polygon',camera3d='planar'))
        item.ExportFusionComp.return_value=False
        item.ExportFusionComp.side_effect=None
        with self.assertRaisesRegex(RuntimeError,'inspect'):
            caps.inspect_timeline(timeline)

    def test_live_free_cannot_request_external_writes(self):
        self.runbook.start('Film','edit',edition='studio')
        state=json.loads(self.runbook.state.read_text())
        state['phase']='edit'
        self.runbook.state.write_text(json.dumps(state))
        host=Mock()
        host.GetProductName.return_value='DaVinci Resolve'
        host.GetVersionString.return_value='21'
        with self.assertRaisesRegex(ValueError,'offline'):
            self.runbook.workflow('p','t',resolve=host)

    def test_older_journal_defaults_and_read_does_not_rewrite(self):
        self.runbook.start('Trip','plan')
        state=json.loads(self.runbook.state.read_text())
        del state['edition']
        self.runbook.state.write_text(json.dumps(state))
        with patch.dict('os.environ', CINEGABAI_EDITION='portable'):
            self.assertEqual(self.runbook.next()['resolve']['mode'],'portable')
        self.assertEqual(json.loads(self.runbook.state.read_text()),state)

    def test_app_store_and_unsupported_tracker(self):
        self.assertEqual(Edition('studio','studio',app_store=True).choose('camera3d'),'planar')
        comp,tool=Mock(),Mock()
        tool.GetInput.return_value='IntelliTrack 1'
        with Edition('portable','studio').active(), self.assertRaisesRegex(ValueError,'standard'):
            roto.start_point(comp,tool,(.5,.5))
        tool.SetInput.assert_not_called()

    def test_portable_workflow_cannot_start_on_incompatible_timeline(self):
        self.runbook.start('Vacation','edit',edition='portable')
        state=json.loads(self.runbook.state.read_text())
        state['phase']='edit'
        self.runbook.state.write_text(json.dumps(state))
        host=Mock()
        host.GetProductName.return_value='DaVinci Resolve Studio'
        host.GetVersionString.return_value='21'
        project=host.GetProjectManager().GetCurrentProject()
        project.GetUniqueId.return_value='p'
        project.GetCurrentTimeline().GetUniqueId.return_value='t'
        apply=Mock()
        flow=self.runbook.workflow('p','t',resolve=host)
        with patch.object(Edition,'inspect_timeline',return_value={'surface':'planar'}):
            with self.assertRaisesRegex(ValueError,'dependencies'):
                flow.run(self.job,apply,Mock(),lambda:'state',lambda:None)
        apply.assert_not_called()
        self.assertFalse(flow.path.exists())

    def test_missing_live_registry_is_not_positive_evidence(self):
        host=Mock()
        host.GetProductName.return_value='DaVinci Resolve Studio'
        host.GetVersionString.return_value='21'
        host.Fusion.return_value=None
        caps=detect('auto',host)
        self.assertEqual(caps.choose('surface'),'manual')
