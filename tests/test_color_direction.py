import unittest

import color_pipeline as cp
from test_color_controller import inventory, event


class DirectionTests(unittest.TestCase):
    def setUp(self):
        self.clips = cp.inventory(inventory())
        self.state = dict(clips=self.clips, operator="editor")
        for stage in cp.STAGES[:3]:
            for key in self.clips:
                cp.record(self.state, event(None, key, stage))

    def send(self, key, stage, **changes):
        row = dict(event(None, key, stage), **changes)
        cp.record(self.state, row)
        return row["direction"]

    def test_anchor_first_and_reset(self):
        with self.assertRaisesRegex(ValueError, "anchor"):
            self.send("B", "rough")
        self.send("A", "rough")
        with self.assertRaises(ValueError):
            self.send("B", "rough", subject="cloud")
        self.send("B", "rough")
        cp.reset(self.clips["A"], "rough", self.clips, False)
        self.assertEqual(cp.current(self.clips["B"]), "rough")

    def test_hdr_requires_verified_space_and_stop_delta(self):
        args = dict(correction="adjusted", control="hdr_global", stops=0.25)
        with self.assertRaises(ValueError):
            self.send("A", "rough", **args)
        with self.assertRaises(ValueError):
            self.send("A", "rough", **args, hdr_space="DWG/Intermediate",
                      node_space="Rec709", space_verified=True)
        result = self.send("A", "rough", **args, hdr_space="DWG/Intermediate",
                           node_space="DWG/Intermediate", space_verified=True)
        self.assertEqual(result["control"], "hdr_global")

    def test_neutrals(self):
        self.send("A", "rough")
        args = dict(correction="adjusted", control="primaries_offset",
                    linear_unavailable="No verified linear node", offset_before=[25]*3, offset_after=[24,25,26])
        patches = [dict(surface=s, light="shade", rgb=[58,54,50])
                   for s in ("card", "wall")]
        for bad in ([], patches[:1], patches[:1]*2,
                    [patches[0], dict(patches[1], light="sun")],
                    [patches[0], dict(patches[1], rgb=[48,54,60])]):
            with self.assertRaises(ValueError):
                self.send("A", "balance", **args, patches=bad)
        with self.assertRaisesRegex(ValueError, "channel"):
            self.send("A", "balance", **args, patches=patches)
        args.update(base="clean",channel_scans={"primaries_offset":dict(
            clip="A",base="clean",method="primaries_offset",frames=12,low=[0]*4,high=[0]*4)})
        result = self.send("A", "balance", **args, patches=patches)
        self.assertEqual(result["first_choice"], "primaries_offset")
        self.assertEqual(result["channel_direction"], ["lower", "hold", "raise"])

    def test_subject_and_motion(self):
        self.send("A", "rough")
        with self.assertRaises(ValueError):
            self.send("B", "rough", levels=[6,29,99])
        result = self.send("B", "rough", levels=[6,29,99],
                           protection_review="Backlit silhouette with bright sky")
        self.assertIn("local", result["recommendation"])
        self.assertEqual(result["subject_delta"], -21)

    def test_wheel_direction_and_residual(self):
        self.send("A", "rough")
        args = dict(correction="adjusted", control="primaries_offset",
                    linear_unavailable="No verified linear node", offset_before=[25]*3, offset_after=[26,25,24],
                    patches=[dict(surface=s, light="shade", rgb=[58,54,50])
                             for s in ("card", "wall")])
        with self.assertRaisesRegex(ValueError, "direction"):
            self.send("A", "balance", **args)
        args["offset_after"] = [24,25,26]
        with self.assertRaisesRegex(ValueError, "residual"):
            self.send("A", "balance", **args, rgb=[80,65,55])

    def test_motion(self):
        self.send("A", "rough")
        row = dict(stage="match", regions=dict(subject=[[30,.1]]*2,
                   background=[[70,.1]]*2,background_id="sea"), waveform=[5,50,93], levels=[6,50,90], motion_checked=True,
                   comparison="wipe", frame=2, subject="cheek", light="shade")
        from color_direction import review
        for bad in ([], [[0,50],[2,50]], [[0,50],[2,50],[11,20]]):
            with self.assertRaises(ValueError):
                review(dict(row, samples=bad), self.clips["A"], self.clips)
        result = review(dict(row, samples=[[0,50],[2,50],[11,51]]),
                        self.clips["A"], self.clips)
        self.assertEqual(result["subject_range"], 1)

class PreviewTests(unittest.TestCase):
    def test_preflight(self):
        from color_direction import preview
        args = dict(light="sun", linear_subject=0.125, linear_target=0.25,
                    node_space="DWG/Intermediate", hdr_space="DWG/Intermediate",
                    space_verified=True, linear_verified=True)
        result = preview(args)
        self.assertEqual(result["trial_stops"], 1)
        self.assertEqual(result["balance"], "hold")
        with self.assertRaises(ValueError):
            preview(dict(args, linear_verified=False))
        with self.assertRaises(ValueError):
            preview(dict(args, hdr_space="another"))
        with self.assertRaises(ValueError):
            preview(dict(args, linear_target=0))

    def test_conflicting_cast(self):
        from color_direction import preview
        patches = [dict(light="sun", surface="wall", rgb=[52,50,48]),
                   dict(light="sun", surface="paper", rgb=[48,50,52])]
        with self.assertRaises(ValueError):
            preview(dict(light="sun", patches=patches))
