import json
from pathlib import Path
import runpy
import sys
import unittest
from types import SimpleNamespace

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/cinematic-travel-director/scripts"
sys.path.insert(0, str(SCRIPTS))
import timeline


def snapshot(count):
    return dict(project_id="p", timeline_id="t", start=0, fps="24",
                tracks={"video1": dict(locked=False, enabled=True, name="V1")},
                items={f"i{i}": dict(track="video1", name="shot", enabled=True,
                                    start=i*24, end=i*24+24, source_id="s",
                                    source_start=0, source_end=23)
                       for i in range(count)})


def capture(ids=("i0",), current="t"):
    def item(uid):
        return SimpleNamespace(
            GetUniqueId=lambda: uid, GetName=lambda: "shot", GetClipEnabled=lambda: True,
            GetStart=lambda precision: 0, GetEnd=lambda precision: 24,
            GetMediaPoolItem=lambda: SimpleNamespace(GetUniqueId=lambda: "s"),
            GetSourceStartFrame=lambda: 0, GetSourceEndFrame=lambda: 23)
    cut = SimpleNamespace(
        GetUniqueId=lambda: "t", GetStartFrame=lambda: 0, GetSetting=lambda key: "24",
        GetTrackCount=lambda kind: int(kind == "video"),
        GetTrackName=lambda *args: "V1", GetIsTrackEnabled=lambda *args: True,
        GetIsTrackLocked=lambda *args: False,
        GetItemListInTrack=lambda *args: [item(uid) for uid in ids])
    project = SimpleNamespace(GetUniqueId=lambda: "p", GetCurrentTimeline=lambda: cut)
    live = SimpleNamespace(GetUniqueId=lambda: "p", GetCurrentTimeline=lambda:
                           SimpleNamespace(GetUniqueId=lambda: current))
    resolve = SimpleNamespace(GetProjectManager=lambda:
                              SimpleNamespace(GetCurrentProject=lambda: live))
    return runpy.run_path(str(SCRIPTS / "resolve_snapshot.py"),
                          dict(resolve=resolve, project=project))["result"]


class TimelineTests(unittest.TestCase):
    def test_capture(self):
        self.assertEqual(capture(), snapshot(1))

    def test_duplicate_or_changed_identity(self):
        with self.assertRaises(ValueError):
            capture(("i0", "i0"))
        with self.assertRaises(ValueError):
            capture(current="other")

    def test_sparse_changes(self):
        before, after = snapshot(100), snapshot(101)
        del after["items"]["i2"]
        after["items"]["i3"]["source_start"] = 2
        after["tracks"]["video1"]["locked"] = True
        result = timeline.diff(before, after)
        self.assertEqual(list(result["added"]), ["i100"])
        self.assertEqual(list(result["removed"]), ["i2"])
        self.assertEqual(result["changed"], {"i3": {"source_start": [0, 2]}})
        self.assertIn("locked", json.dumps(result["metadata"]))
        self.assertLess(len(json.dumps(result)), 1000)

    def test_same_edit_does_not_imply_same_mix(self):
        result = timeline.diff(snapshot(1), snapshot(1))
        self.assertEqual(result["changed"], {})
        self.assertTrue({"grade", "audio mix", "effects"} <= set(result["unverified"]))

    def test_reject_incomplete_or_wrong_snapshot(self):
        for change in (dict(project_id="x"), dict(timeline_id="x"), dict(timeline_id=""),
                       dict(items={"i0": {}}), dict(tracks={}), dict(items=None)):
            with self.assertRaises(ValueError):
                timeline.diff(snapshot(1), dict(snapshot(1), **change))


if __name__ == "__main__":
    unittest.main()
