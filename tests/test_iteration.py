import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from resolve_iteration import plan, workers, signature, batch, resume


class Iteration(unittest.TestCase):
    def setUp(self):
        self.change = dict(index=0, tool="Print", recipe="softness", value=.6)
        self.clips = [(0, 60), (60, 110), (110, 192)]

    def test_affected_region_and_full_delivery(self):
        self.assertEqual(plan(self.clips, [self.change], 192, "review", 4), (0, 64))
        self.assertEqual(plan(self.clips, [self.change], 192, "delivery", 0), (0, 192))
        self.assertEqual(plan(self.clips, [dict(self.change, temporal=True)], 192, "review", 0), (0, 192))
        more = dict(self.change, index=2)
        self.assertEqual(plan(self.clips, [self.change, more], 192, "review", 0), (0, 192))
        with self.assertRaises(ValueError):
            plan(self.clips, [dict(self.change, index=-1)], 192, "review", 0)

    def test_resource_limits(self):
        self.assertEqual(workers(8, 8, False), 2)
        for args in [(2, 8, False), (8, 1, False), (8, 8, True)]:
            self.assertEqual(workers(*args), 1)

    def test_cache_invalidation(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)/'source'
            p.write_bytes(b'a')
            old = signature({'revision':1}, [p])
            self.assertNotEqual(old, signature({'revision':2}, [p]))
            p.write_bytes(b'new')
            self.assertNotEqual(old, signature({'revision':1}, [p]))

    def test_invalid_handles(self):
        with self.assertRaises(ValueError):
            plan(self.clips, [self.change], 192, "review", 1.5)

    def test_uncertain_writes_stop(self):
        with self.assertRaises(RuntimeError):
            resume({'phase':'writing'}, 'key')
        with self.assertRaises(RuntimeError):
            resume({'phase':'rendering','key':'other'}, 'key')

    def test_tracking_excerpt_uses_absolute_clock(self):
        import json
        from tracking_qc import verify_tracking
        if __package__:
            from .test_playback import movie
        else:
            from test_playback import movie
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            movie(d/'clean.mov', picture_only=True)
            movie(d/'range.mov', picture_only=True)
            manifest = d/'ref.json'
            manifest.write_text(json.dumps(dict(clean='clean.mov', shots=[
                dict(kind='camera', start=40, end=42, samples=[[40,20,20,10]]*2)])))
            with self.assertRaisesRegex(ValueError, "coverage"):
                verify_tracking(d/'range.mov', 30, 87, manifest, interval=(10,20))

    def test_draft_budget_and_review(self):
        from resolve_iteration import preview_size
        self.assertEqual(preview_size(3840,2160,'draft',True),(960,540))
        self.assertEqual(preview_size(3840,2160,'draft',False),(1280,720))
        self.assertEqual(preview_size(3840,2160,'review',True),(3840,2160))

    def test_preflight_and_batch_readback(self):
        from resolve_iteration import write
        from unittest.mock import MagicMock
        item = Mock()
        node = MagicMock(ID='Blur')
        node.GetAttrs.return_value = {'TOOLB_Locked':False}
        node.__getitem__.return_value.GetExpression.return_value = None
        node.__getitem__.return_value.GetConnectedOutput.return_value = None
        item.GetFusionCompByIndex.return_value.FindTool.return_value = node
        node.GetInput.return_value = .4
        with self.assertRaisesRegex(ValueError, 'invalid control'):
            batch([item], [self.change, dict(self.change, tool="Second", value=float('nan'))])
        node.SetInput.assert_not_called()
        tasks = batch([item], [self.change])
        with self.assertRaises(RuntimeError):
            write(tasks, lambda: None)
        node.SetInput.assert_called_once_with('XBlurSize',.6,0)
        node.__getitem__.return_value.GetExpression.return_value = 'time'
        with self.assertRaises(ValueError):
            batch([item], [self.change])

    def test_imported_media_offset_is_detected(self):
        from resolve_iteration import alignment
        item = Mock()
        item.GetFusionCompCount.return_value = 1
        node = item.GetFusionCompByIndex.return_value.FindTool.return_value
        node.GetInput.side_effect = lambda k, f: {'GlobalIn':-59, 'ClipTimeStart':-60}[k]
        with self.assertRaisesRegex(ValueError, 'offset'):
            alignment([item], [0])
        self.assertEqual(alignment([item], [1]), [1])
