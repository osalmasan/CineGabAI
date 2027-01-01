import unittest
from unittest.mock import Mock, call
from exposure_monitor import LABEL, monitor, require_clean
from resolve_edition import Edition


class ExposureMonitor(unittest.TestCase):
    def setUp(self):
        self.enterContext(Edition('auto', 'studio', source='live').active())
        self.p = Mock()
        self.p.GetSetting.side_effect = {'colorScienceMode': 'davinciYRGB',
                                         'colorSpaceOutput': 'Rec.709 Gamma 2.4'}.get
        self.p.IsRenderingInProgress.return_value = False
        self.t = self.p.GetCurrentTimeline()
        self.t.GetUniqueId.return_value = 'lab'
        self.g = self.t.GetNodeGraph()
        self.g.GetNumNodes.return_value = 2
        self.g.GetNodeLabel.side_effect = {1:'Output CST', 2:LABEL}.get
        self.g.GetToolsInNode.side_effect = {1:['Color Space Transform'], 2:['False Color']}.get
        self.enabled = {1:True, 2:False}
        self.g.GetNodeEnabled.side_effect = self.enabled.get
        def toggle(index, enabled):
            self.enabled[index] = enabled
            return True
        self.g.SetNodeEnabled.side_effect = toggle

    def test_restore_after_failed_check(self):
        require_clean(self.t)
        with self.assertRaisesRegex(ValueError, 'sampling'):
            with monitor(self.p, 'lab', verified_output_tail=True):
                with self.assertRaisesRegex(RuntimeError, 'False Color'):
                    require_clean(self.t)
                raise ValueError('sampling')
        self.assertEqual(self.g.SetNodeEnabled.call_args_list, [call(2,True), call(2,False)])
        require_clean(self.t)

    def test_unverified_and_managed_output(self):
        for verified in [False, True]:
            if verified:
                self.p.GetSetting.side_effect = lambda k: 'davinciYRGBColorManaged'
            with self.assertRaises(ValueError), monitor(self.p, 'lab', verified_output_tail=verified):
                self.fail()
        self.g.SetNodeEnabled.assert_not_called()

    def test_ambiguous_and_active_diagnostics(self):
        self.g.GetNodeLabel.side_effect = lambda i: LABEL
        with self.assertRaises(ValueError), monitor(self.p, 'lab', verified_output_tail=True):
            self.fail()
        self.g.SetNodeEnabled.assert_not_called()
        self.g.GetNodeLabel.side_effect = lambda i: ''
        self.enabled[2] = True
        with self.assertRaises(RuntimeError):
            require_clean(self.t)
        self.enabled[2] = None
        with self.assertRaises(RuntimeError):
            require_clean(self.t)

    def test_no_diagnostic_on_timeline(self):
        self.g.GetNumNodes.return_value = 0
        require_clean(self.t)
        self.g.GetNumNodes.return_value = 1
        require_clean(self.t)
