import contextlib
import io
import tempfile
import unittest
from unittest.mock import Mock, patch

import memory_watchdog as wd
from task_queue import Queue


class Watchdog(unittest.TestCase):
    normal = wd.Reading(18, 2.7, 3, 44)
    peak = wd.Reading(18, 51.3, 42, 5.5)

    def test_independent_limits(self):
        self.assertFalse(self.normal.reasons())
        self.assertEqual(len(self.peak.reasons()), 3)
        for reading in (wd.Reading(18, 14.4, 0, 30), wd.Reading(18, 2, 8, 30),
                        wd.Reading(18, 2, 1, 14.99)):
            self.assertEqual(len(reading.reasons()), 1)
        self.assertFalse(wd.Reading(36, 20, 7, 15).reasons())

    def test_before_and_after(self):
        work = Mock()
        @wd.monitored
        def benchmark():
            work()
        with patch.object(wd, 'sample', side_effect=[self.peak, self.normal, self.peak]), \
                contextlib.redirect_stderr(io.StringIO()) as log:
            with self.assertRaisesRegex(ValueError, 'Resolve'):
                benchmark()
            work.assert_not_called()
            with self.assertRaisesRegex(ValueError, 'swap'):
                benchmark()
            work.assert_called_once()
            self.assertIn('+48.6', log.getvalue())

    def test_queue_blocks_new_live_work_and_allows_recovery(self):
        with tempfile.TemporaryDirectory() as d, patch.object(wd, 'sample', return_value=self.peak) as sample:
            q = Queue(d)
            task = q.add('film', 'apply grade', role='resolve')
            with self.assertRaisesRegex(ValueError, 'swap'):
                q.claim('editor', task=task, authorize=True)
            sample.return_value = self.normal
            job = q.claim('editor', task=task, authorize=True)
            sample.return_value = self.peak
            with self.assertRaisesRegex(ValueError, 'swap'):
                q.heartbeat(task, job['token'])
            q.finish(task, job['token'], 'inspect', recovery=True)
            self.assertTrue(q.claim('reader', task=q.add('other', 'review edit')))

    def test_no_render_or_tracker_mutation(self):
        import resolve_pass, resolve_workflow, roto
        host = Mock()
        with patch.object(wd, 'sample', return_value=self.peak):
            for run in (lambda: resolve_pass.render(host, host, None),
                        lambda: resolve_workflow.render_range(host, 'test.mov', {}, 0, 1, Mock()),
                        lambda: roto.start_point(host, host, (0.5, 0.5)),
                        lambda: roto.start_plane(host, host, [], 100, 100)):
                with self.assertRaisesRegex(ValueError, 'Resolve'):
                    run()
        self.assertFalse(host.mock_calls)

    def test_reads_used_swap_and_footprint_not_rss(self):
        with patch.object(wd.sys, 'platform', 'darwin'), \
                patch.object(wd.subprocess, 'check_output', return_value=
                             '19327352832\ntotal = 44032.00M used = 3072.00M free = 40960.00M'), \
                patch.object(wd.subprocess, 'run', return_value=Mock(returncode=0, stdout='123')), \
                patch.object(wd.ctypes, 'CDLL') as lib, \
                patch.object(wd.shutil, 'disk_usage', return_value=Mock(free=44 * 2**30)):
            def usage(pid, flavor, data):
                data._obj[8] = 2**30
                data._obj[9] = 51 * 2**30
                return 0
            lib.return_value.proc_pid_rusage.side_effect = usage
            self.assertEqual(wd.sample(), wd.Reading(18, 51, 3, 44))
            lib.return_value.proc_pid_rusage.side_effect = None
            lib.return_value.proc_pid_rusage.return_value = -1
            with self.assertRaisesRegex(ValueError, 'unavailable'):
                wd.check()

    def test_bad_swap_data_fails_closed(self):
        with patch.object(wd.sys, 'platform', 'darwin'), \
                patch.object(wd.subprocess, 'check_output', return_value='19327352832\nunknown'):
            with self.assertRaisesRegex(ValueError, 'unavailable'):
                wd.check()

    def test_watch_stops_on_pressure(self):
        with patch.object(wd, 'sample', side_effect=[self.normal, self.peak]), \
                patch.object(wd.time, 'sleep') as sleep, contextlib.redirect_stdout(io.StringIO()) as log:
            with self.assertRaisesRegex(ValueError, 'swap'):
                wd.status(watch=True)
            sleep.assert_called_once_with(5)
            self.assertIn('swap +39.0', log.getvalue())

    def test_no_host_dependency_elsewhere(self):
        with patch.object(wd.sys, 'platform', 'linux'):
            self.assertIsNone(wd.check())
            self.assertEqual(wd.monitored(lambda: 42)(), 42)

    def test_rapid_growth_warns_below_limits(self):
        with patch.object(wd, 'sample', side_effect=[self.normal, wd.Reading(18, 9, 6, 30)]), \
                contextlib.redirect_stderr(io.StringIO()) as log:
            self.assertEqual(wd.monitored(lambda: 42)(), 42)
            self.assertIn('Rapid growth', log.getvalue())

    def test_pressure_after_setup_does_not_queue_render(self):
        import resolve_workflow
        host = Mock()
        host.GetCurrentRenderMode.return_value = 1
        host.IsRenderingInProgress.return_value = False
        host.GetCurrentRenderFormatAndCodec.return_value = {'format': 'mov'}
        spec = dict(span=[0, 24], mode='review', size=[960, 540])
        with tempfile.TemporaryDirectory() as d, \
                patch.object(wd, 'sample', side_effect=[self.normal, self.peak]), \
                self.assertRaisesRegex(ValueError, 'Resolve'):
            resolve_workflow.render_range(host, d + '/test.mov', spec, 0, 24, Mock())
        host.SetRenderSettings.assert_called_once()
        host.AddRenderJob.assert_not_called()
        host.StartRendering.assert_not_called()
        host.StopRendering.assert_not_called()

    def test_pressure_leaves_diagnostic_reads_available(self):
        from resolve_guard import live_access
        with tempfile.TemporaryDirectory() as d, patch('resolve_guard.Queue', return_value=Queue(d)), \
                patch.object(wd, 'sample', return_value=self.peak):
            with live_access('read status') as checkpoint:
                checkpoint()
            with self.assertRaisesRegex(ValueError, 'swap'), live_access('edit', write=True):
                self.fail('write admitted')
