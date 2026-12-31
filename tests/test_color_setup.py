import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/resolve-colorist/scripts'))
import pipeline
import resolve_cst


class Setup(unittest.TestCase):
    def test_once_per_original_in_edit_order(self):
        with patch.object(pipeline, 'detect', side_effect=lambda p: p) as detect:
            self.assertEqual(pipeline.scan_paths(['b','a','b']), ['b','a','b'])
            self.assertEqual(detect.call_count,2)

    def test_copy_only_from_new_template_nodes(self):
        items = [Mock() for _ in range(4)]
        for item in items:
            item.GetNodeGraph.return_value.GetNodeEnabled.return_value = False
        resolve_cst.load_templates(items, ['a','b','b','a'])
        for i,j in ((0,3),(1,2)):
            items[i].CopyGrades.assert_called_once_with([items[j]])
            items[j].GetNodeGraph.return_value.ApplyGradeFromDRX.assert_not_called()
        items[0].CopyGrades.return_value=False
        with self.assertRaises(RuntimeError):
            resolve_cst.load_templates(items,['a']*4)

    def test_existing_group_stops_import(self):
        project=Mock()
        existing = Mock()
        existing.GetName.return_value = 'CineGabAI preset iphone-sdr'
        project.GetColorGroupsList.return_value = [existing]
        with self.assertRaises(ValueError):
            resolve_cst.import_inputs(project,'inputs.drt')
        project.GetMediaPool.assert_not_called()

    def test_independent_group_names_are_safe(self):
        project = Mock()
        other = Mock()
        other.GetName.return_value = 'sony-slog3-cine old-timeline'
        project.GetColorGroupsList.return_value = [other]
        self.assertTrue(resolve_cst.can_import_inputs(project))
        project.GetColorGroupsList.return_value = None
        self.assertFalse(resolve_cst.can_import_inputs(project))

    def test_manual_and_automatic_routing(self):
        inv = dict(clips=[dict(path='a'), dict(path='b')], preset_safe=True)
        def route(path):
            return dict(path=path, profile='iphone-sdr', range=1)
        with patch.object(pipeline, 'detect', side_effect=route), \
             patch.object(Path, 'is_file', return_value=True), \
             patch.object(pipeline, 'verified_file', side_effect=lambda p,d: str(p)) as verify:
            source = pipeline.script(inv, 'private')
            self.assertEqual(verify.call_count, 2)
            compile(source, 'grouped', 'exec')
            self.assertIn('camera-groups.drt',source.split('result=stage_groups')[-1])
            self.assertNotIn('camera-groups.drt',pipeline.script(inv,'manual',manual=True))
            inv['preset_safe'] = False
            self.assertNotIn('camera-groups.drt',pipeline.script(inv,'collision'))
