from resolve_edition import Edition
import unittest
from unittest.mock import Mock
import numpy as np
from tracking_qc import isolation_report
from roto import adaptive_isolation


def frames(offset=0, spill=False):
    for i in range(6):
        src = np.full((24, 100, 3), [100, 50, 40], dtype=np.uint8)
        labels = np.zeros(src.shape[:2], np.uint8)
        x = 20+i
        labels[:, x:x+40] = 255
        dest = src.copy()
        delta = offset if i >= 2 else 0
        dest[:, x+delta:x+40+delta] = 80
        if spill:
            dest[:, :10] = dest[:, -10:] = 80
        yield src, dest, labels


def report(**kw):
    return isolation_report(frames(**kw), count=6, tolerance_px=6)


class Isolation(unittest.TestCase):
    def test_spill_and_motion_are_distinct(self):
        self.assertEqual(report()['reasons'], [])
        self.assertIn('spill', report(spill=True)['reasons'])
        self.assertIn('drift', report(offset=10)['reasons'])

    def test_transient_and_missing(self):
        seq = list(frames())
        seq[3][1][:, :6] = 80
        self.assertFalse(isolation_report(seq, count=6, tolerance_px=6)['reasons'])
        with self.assertRaises(ValueError):
            isolation_report(seq[:3], count=6, tolerance_px=6)
        seq[2][0][:] = 40
        with self.assertRaises(ValueError):
            isolation_report(seq, count=6, tolerance_px=6)

    def test_one_frame_subject_dropout(self):
        seq = list(frames())
        seq[2][1][:, 22:34] = seq[2][0][:, 22:34]
        seq[4][1][:] = seq[4][0]
        result = isolation_report(seq, count=6, tolerance_px=6)
        self.assertEqual(result['dropouts'], [2, 4])
        self.assertIn('dropout', result['reasons'])

    def setUp(self):
        self.enterContext(Edition("studio","studio").active())

        self.clip = Mock()
        self.active = 'window'
        def load(name, kind):
            self.active = name
            return True
        self.clip.LoadVersionByName.side_effect = load
        self.clip.GetCurrentVersion.side_effect = lambda: dict(versionName=self.active, versionType=0)
        self.clip.GetVersionNameList.return_value = ['window', 'mask']
        self.clip.GetNodeGraph.return_value.GetToolsInNode.side_effect = lambda i: (
            ['Power Windows', 'Tracking'] if self.active == 'window' else ['AI Magic Mask'])

    def run_route(self, probe):
        return adaptive_isolation(self.clip, probe, mask_version='mask', guard=lambda: None)

    def test_good_window_never_switches(self):
        self.run_route(report)
        self.clip.LoadVersionByName.assert_not_called()

    def test_switch_and_rollback(self):
        bad = report(spill=True)
        with self.assertRaises(RuntimeError):
            self.run_route(lambda: bad)
        self.assertEqual(self.active, 'window')
        out = self.run_route(Mock(side_effect=[bad, report()]))
        self.assertEqual(self.active, 'mask')
        self.assertEqual(out['selected'], 'Magic Mask')

    def test_probe_failure_and_missing_seed(self):
        with self.assertRaises(ValueError):
            self.run_route(Mock(side_effect=[report(spill=True), ValueError('render')]))
        self.assertEqual(self.active, 'window')
        self.clip.GetVersionNameList.return_value = ['window']
        with self.assertRaises(RuntimeError):
            self.run_route(lambda: report(spill=True))
        self.assertEqual(self.active, 'window')

    def test_probe_must_use_same_evidence(self):
        changed = report()
        changed['reference'] = 'different'
        with self.assertRaises(RuntimeError):
            self.run_route(Mock(side_effect=[report(spill=True), changed]))
        self.assertEqual(self.active, 'window')

    def test_missing_tracking_never_writes(self):
        self.clip.GetNodeGraph.return_value.GetToolsInNode.side_effect = lambda i: ['Power Windows']
        with self.assertRaises(RuntimeError):
            self.run_route(lambda: report(spill=True))
        self.clip.LoadVersionByName.assert_not_called()

    def test_region_cannot_hide_face_failure(self):
        from tracking_qc import isolation_regions
        out = isolation_regions(body=report(), face=report(spill=True))
        self.assertIn('face.spill', out['reasons'])
        self.assertEqual(out['first']['face.spill'], 0)
        with self.assertRaises(ValueError):
            isolation_regions(body=report(), face=dict(report(), frames=[]))

    def test_flash_in_background(self):
        seq = list(frames())
        seq[2] = list(frames(spill=True))[2]
        result = isolation_report(seq, count=6, tolerance_px=6)
        self.assertEqual(result['first'], {'flash': 2})

    def test_full_frame_band_between_matching_neighbors(self):
        from tracking_qc import isolation_flicker
        seq = [(a,b) for a,b,_ in frames()]
        seq[2][1][4:10] = seq[2][0][4:10]
        seq[4][1][:, :12] = 80
        result = isolation_flicker(seq, count=6, fraction=.05)
        self.assertEqual(result['loss'], [2])
        self.assertEqual(result['gain'], [4])
        self.assertFalse(isolation_flicker([(a,b) for a,b,_ in frames()], count=6)['reasons'])

    def test_dedicated_repair_track_rolled_back(self):
        toggle = Mock()
        with self.assertRaises(RuntimeError):
            adaptive_isolation(self.clip, lambda: report(spill=True), mask_version='mask',
                               guard=lambda: None, repairs=toggle)
        self.assertEqual([c.args for c in toggle.call_args_list], [(True,), (False,)])
        self.assertEqual(self.active, 'window')
