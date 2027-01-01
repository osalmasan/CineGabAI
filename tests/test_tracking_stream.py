import tempfile
import unittest
from pathlib import Path

import numpy as np

from tracking_qc import (isolation_report, isolation_regions, isolation_flicker,
                         isolation_stream, diagnostic_frames)


def sequence():
    for i in range(9):
        clean = np.full((36, 120, 3), [255, 20, 0], np.uint8)
        result = clean.copy()
        x = 15+i
        if i != 4:
            result[:, x:x+40] = 90
        if i >= 6:
            result[:, 80:100] = 120
        yield clean, result


def region(i, clean):
    labels = np.zeros(clean.shape[:2], np.uint8)
    labels[:, 15+i:55+i] = 255
    return labels


class Stream(unittest.TestCase):
    def test_equivalent_flags_references_and_metrics(self):
        expected = isolation_regions(
            temporal=isolation_flicker(sequence(), count=9),
            body=isolation_report(((a,b,region(i,a)) for i,(a,b) in enumerate(sequence())),
                                  count=9,tolerance_px=6))
        seen = []
        def pairs():
            for i, pair in enumerate(sequence()):
                seen.append(i)
                yield pair
        regions = {'body': (np.s_[:,:], region, dict(tolerance_px=6))}
        self.assertEqual(isolation_stream(pairs(), regions, count=9), expected)
        self.assertEqual(seen, list(range(9)))
        self.assertEqual(isolation_stream(sequence(), regions, count=9, parallel=True), expected)

    def test_parallel_propagates_last_temporal_failure(self):
        def mismatched():
            for i, (a, b) in enumerate(sequence()):
                yield a, b if i < 8 else b[:-1]
        regions = {'body': (np.s_[:20,:], region, dict(tolerance_px=6))}
        with self.assertRaisesRegex(ValueError, "Invalid RGB8 probe"):
            isolation_stream(mismatched(), regions, count=9, parallel=True)

    def test_incomplete_or_no_regions_rejected(self):
        with self.assertRaises(ValueError):
            isolation_stream(sequence(), {}, count=9)
        with self.assertRaises(ValueError):
            isolation_stream(sequence(), {'roi': (np.s_[:,:],region,dict(tolerance_px=2))},count=10)

    def test_shot_clock_and_extra_frames(self):
        if __package__:
            from .test_playback import movie
        else:
            from test_playback import movie
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'probe.mov'
            movie(path,picture_only=True)
            self.assertEqual(len(list(diagnostic_frames(path,path,87,30))),87)
            with self.assertRaises(ValueError):
                list(diagnostic_frames(path, path, 87, 30, size=(1, 1)))
            for count,rate in [(86,30),(88,30),(87,24)]:
                with self.assertRaises(ValueError):
                    list(diagnostic_frames(path,path,count,rate))


class Reuse(unittest.TestCase):
    def test_cache_scope_and_invalidation(self):
        from resolve_workflow import ShotProbe
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder)/'clean'
            src.write_bytes(b'a')
            revision = ['v1']
            inspect = Mock(return_value={'reasons':['spill']})
            render = Mock()
            probe = ShotProbe(start=7, count=6, size=(100,24), fps=30, clean=src,
                              regions={'face': (np.s_[:,:], region, dict(tolerance_px=4))},
                              revision=lambda:revision[0], render=render, guard=lambda:None)
            with unittest.mock.patch('tracking_qc.isolation_stream', inspect):
                probe()['reasons'].clear()
                self.assertEqual(probe()['reasons'], ['spill'])
                self.assertEqual(render.call_count,1)
                self.assertEqual(render.call_args.args[0]['span'],[7,13])
                revision[0]='v2'
                probe()
                src.write_bytes(b'changed')
                probe()
                self.assertEqual(render.call_count,3)
                self.assertEqual(probe.hits,1)

    def test_unstable_and_failed_diagnostics_not_cached(self):
        from resolve_workflow import ShotProbe
        from unittest.mock import Mock, patch
        with tempfile.TemporaryDirectory() as folder:
            src=Path(folder)/'clean'
            src.touch()
            render=Mock()
            probe=ShotProbe(start=0,count=6,size=(100,24),fps=30,clean=src,
                            regions={'body': (np.s_[:,:], region, dict(tolerance_px=6))},
                            revision=Mock(side_effect=['v1','v2','v1','v1','v1']),
                            render=render,guard=lambda:None)
            with patch('tracking_qc.isolation_stream',side_effect=[{},ValueError(),{}]):
                with self.assertRaises(RuntimeError):
                    probe()
                with self.assertRaises(ValueError):
                    probe()
                probe()
                self.assertEqual(render.call_count,3)
