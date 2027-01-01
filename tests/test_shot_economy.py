import unittest

import story_cut
from payoff import discover, moments


def row(i, stage):
    return dict(
        id=str(i),
        order=i,
        path=str(i),
        stamp="v1",
        checked=True,
        frames=210,
        fps=30,
        stage=stage,
        purpose=f"action {i}",
        movement=0,
        place="station",
        protect=[65, 95],
        **{"in": 0, "out": 210},
    )


class Payoff(unittest.TestCase):
    def setUp(self):
        self.rows = [
            row(i, s)
            for i, s in enumerate(("setup", "beat", "change", "beat", "beat", "payoff"))
        ]
        self.spec = {
            "question": "Where?",
            "change": "Departure",
            "payoff": "Arrival",
            "frames": 450,
            "revision": 0,
            "economy": True,
        }
        self.rows[-1].update(ending="doors open onto square", strength=2, reveal=85)

    def plan(self):
        return story_cut.plan(self.rows, self.spec)

    def test_no_duplicate_information_and_counterfactual(self):
        self.rows[3]["information"] = self.rows[4]["information"] = "street geography"
        r = self.plan()
        self.assertEqual(len({"3", "4"} & {s["id"] for s in r["shots"]}), 1)
        for key, t in r["trials"].items():
            if t["feasible"]:
                self.assertEqual(sum(b - a for _, a, b in t["cuts"]), 450)
                self.assertEqual(
                    key in {i for i, _, _ in t["cuts"]}, t["action"] == "restore"
                )
        self.assertIn("3", r["trials"])
        self.assertIn("4", r["trials"])

    def test_plan_back_from_strongest_valid_ending(self):
        self.rows.append(
            dict(
                row(6, "payoff"),
                order=5,
                ending="group steps out",
                strength=3,
                reveal=90,
            )
        )
        r = self.plan()
        self.assertEqual(r["shots"][-1]["id"], "6")
        self.assertEqual(
            r["arc"]["reveal"], r["shots"][-1]["record"] + 90 - r["shots"][-1]["in"]
        )
        self.assertGreater(r["arc"]["release_frames"], 0)
        self.assertNotIn("payoff-first", r["alternatives"])

    def test_spoiler(self):
        self.rows[3]["reveals"] = "5"
        self.assertNotIn("3", {s["id"] for s in self.plan()["shots"]})
        self.rows[0]["reveals"] = "5"
        with self.assertRaises(ValueError):
            self.plan()

    def test_no_invented_emotion(self):
        self.assertIn("no confirmed human cue", self.plan()["arc"]["warnings"])
        self.rows[1]["moment"] = {"frame": 81, "evidence": "a wave"}
        self.assertNotIn("no confirmed human cue", self.plan()["arc"]["warnings"])
        self.rows[1]["moment"]["frame"] = 132
        with self.assertRaises(ValueError):
            self.plan()

    def test_incomplete_ending(self):
        self.rows[-1]["reveal"] = 100
        with self.assertRaises(ValueError):
            self.plan()

    def test_discovery_is_tentative(self):
        a = moments([(10, 0, 0), (15, 1, 8), (20, 1, 10), (25, 1, 1), (30, 0, 1)])
        self.assertEqual(a[0]["frame"], 20)
        self.assertNotIn("emotion", a[0])
        self.assertFalse(moments([(10, 0, 0), (15, 1, 0), (20, 0, 0)]))

    def test_missing_ending_at_rate(self):
        self.rows[-1]["fps"] = 24
        with self.assertRaises(ValueError):
            self.plan()

    def test_no_early_reveal_or_rushed_release(self):
        self.rows[-1].update(reveal=94, out=95)
        self.assertIn("little time after reveal", self.plan()["arc"]["warnings"])
        self.spec["treatment"] = "payoff-first"
        with self.assertRaises(ValueError):
            self.plan()

    def test_weak_fallback(self):
        self.rows[-1]["strength"] = 1
        self.rows.append(
            dict(row(6, "payoff"), order=5, ending="street", strength=3, reveal=80)
        )
        self.rows[2]["reveals"] = "6"
        self.assertEqual(self.plan()["shots"][-1]["id"], "5")
        self.assertIn("weak ending evidence", self.plan()["arc"]["warnings"])

    def test_unknown_vision(self):
        with self.assertRaises(ValueError):
            discover(dict(self.rows[0], checked=False))

    def test_end_handle_and_reveal_lead(self):
        self.rows[-1].update(finish_by=101, lead_frames=50)
        r = self.plan()
        self.assertLessEqual(r["shots"][-1]["out"], 101)
        self.assertGreaterEqual(r["shots"][-1]["reveal"] - r["shots"][-1]["in"], 50)
        self.rows[-1]["finish_by"] = 92
        with self.assertRaises(ValueError):
            self.plan()

    def test_visual_duplicates(self):
        self.rows[3].update(hash="abc1447766")
        self.rows[4].update(hash="abc1447767")
        self.assertEqual(sum(s["id"] in ("3", "4") for s in self.plan()["shots"]), 1)

    def test_checked_source_discovery(self):
        import tempfile
        from pathlib import Path

        import av
        import numpy as np

        from broll import stamp

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "motion.mp4"
            with av.open(str(path), "w") as out:
                v = out.add_stream("libx264", rate=30)
                v.codec_context.width = v.codec_context.height = 64
                for i in range(30):
                    gray = np.full((64, 64), 180 if i >= 12 else 20, np.uint8)
                    out.mux(v.encode(av.VideoFrame.from_ndarray(gray, format="gray")))
                out.mux(v.encode())
            item = dict(
                self.rows[0], path=str(path), stamp=stamp(path), frames=30, out=30
            )
            self.assertEqual(
                discover(item, lambda images: [None] * len(images))["status"],
                "unavailable",
            )
            cues = discover(
                item, lambda images: [{"hand": [[0, 0, 1, 1]]}] * len(images)
            )
            self.assertEqual(cues["candidates"][0]["frame"], 12)
            self.assertEqual(cues["candidates"][0]["hand_count"], 1)

    def test_unchecked_metadata(self):
        self.rows[2]["information"] = " "
        with self.assertRaises(ValueError):
            self.plan()
        self.rows[2]["information"] = "steps"
        self.spec["economy"] = "false"
        with self.assertRaises(ValueError):
            self.plan()

    def test_reveal_alone_does_not_establish_resolution(self):
        self.assertEqual(self.plan()["arc"]["resolution"], "unconfirmed")
        self.rows[-1]["resolution"] = {
            "frame": 92,
            "evidence": "Passage across the square completes",
        }
        self.assertEqual(
            self.plan()["arc"]["resolution"]["evidence"],
            "Passage across the square completes",
        )
        self.rows[-1]["resolution"]["frame"] = 72
        with self.assertRaises(ValueError):
            self.plan()
