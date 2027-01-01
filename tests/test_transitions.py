import json
import unittest
from copy import deepcopy

import numpy as np
import test_story_cut

import resolve_edition as ed
import transitions as tr
from story_cut import picture, plan


class Transitions(unittest.TestCase):
    def setUp(self):
        test_story_cut.StoryCut.setUp(self)
        self.story = plan(self.rows, self.spec)
        self.t = self.story["joins"][0]["frame"]
        self.cue = dict(
            frame=self.t,
            kind="zoom-push",
            before=5,
            after=5,
            reason="closer view",
            motivation="scale",
            stable=True,
            focus_gap=0.1,
            faces_safe=True,
        )

    def make(self, **options):
        return tr.plan(self.story, [self.cue | options])

    def test_catalog(self):
        import fusion_director
        from resolve_workflow import classify

        for name in fusion_director.RECIPES:
            self.assertIn("native", tr.recipe(name))
            self.assertIn("selected", classify(name, ed.Edition("portable")))
        self.assertEqual(tr.recipe("Subject Flicker")["route"], "flicker")
        self.assertEqual(
            tr.recipe("Hyper Slide", ed.Edition("portable", missing=("hyper_slide",)))[
                "route"
            ],
            "zoom_push",
        )

    def test_gate(self):
        self.assertEqual(self.make()["joins"][0]["selected"], "zoom_push")
        for kw in [
            dict(faces_safe=False),
            dict(stable=False),
            dict(focus_gap=0.8),
            dict(motivation="decorative"),
            dict(opposed=True),
            dict(before=55),
        ]:
            self.assertEqual(self.make(**kw)["joins"][0]["selected"], "cut")
        with self.assertRaises(ValueError):
            self.make(frame=self.t + 1)
        self.assertEqual(
            self.make(sound_bridge=True, motivation="decorative")["joins"][0][
                "alternative"
            ],
            "audio bridge",
        )

    def test_handles(self):
        a, b = self.story["shots"][:2]
        bounds = {r["id"]: r for r in self.rows}
        bounds[b["id"]]["in"] = b["in"] - 2
        bounds[a["id"]]["out"] = a["out"] + 7
        self.assertIn("incoming", tr.fit(a, b, bounds, 6, 4, True))
        self.assertIn("outgoing", tr.fit(a, b, bounds, 2, 9, True))
        self.assertFalse(tr.fit(a, b, bounds, 2, 7, True))
        self.assertFalse(tr.fit(a, b, bounds, 6, 4, False))
        self.assertIn(
            "retime", tr.fit(a, b, bounds, 6, 4, False, [[10000] * 6, [0] * 4])
        )

    def test_stale(self):
        p = self.make()
        tr.verify(self.story, p)
        q = deepcopy(p)
        q["joins"][0]["selected"] = "cut"
        with self.assertRaises(ValueError):
            tr.verify(self.story, q)
        self.assertNotEqual(p["id"], self.make(strength=0.19)["id"])
        with self.assertRaises(ValueError):
            tr.verify(self.story, p, sound_hash="changed")

    def test_repeat(self):
        second = dict(self.cue, frame=self.story["joins"][1]["frame"])
        p = tr.plan(self.story, [self.cue, second])
        self.assertEqual(p["joins"][1]["selected"], "cut")

    def test_evidence(self):
        e = self.make()["joins"][0]
        self.assertFalse(tr.native(e, {}))
        data = dict(
            reopened=True,
            active=True,
            sources=e["sources"],
            keys=e["keys"],
            route=e["route"],
            reversible=True,
            linked=True,
            probe=[1.0, 1.1, 1.0],
        )
        self.assertTrue(tr.native(e, data))
        self.assertFalse(tr.native(e, data | dict(keys=[])))
        self.assertFalse(tr.native(e, data | dict(sources=["baked.mov"])))

        self.assertFalse(tr.native(e, data | dict(probe=[1, 1, 1])))

    def test_tail(self):
        p = self.make(tail=23)
        end = self.t + 5 + 23
        self.assertEqual(tr.changes(p)[0]["end"], end)
        with self.assertRaises(ValueError):
            self.make(tail=-1)

    def test_wipe(self):
        a = np.zeros((10, 12, 10))
        b = a + 100
        x = a.copy()
        for i in range(10):
            x[i, :, :i] = 100
        self.assertEqual(tr.coverage(a, b, x), 5)
        self.assertIsNone(tr.coverage(a, b, x[::-1]))
        self.assertIsNone(tr.coverage(a, a, x))

    def test_border_and_hold(self):
        p = self.make()
        a = np.full((p["frames"], 10, 10), 50)
        ref = a.copy()
        ref[self.t - 3 : self.t + 3] = 80
        for kind in ["held frame", "exposed border"]:
            x = ref.copy()
            if kind == "held frame":
                x[self.t - 3] = x[self.t - 4]
            else:
                x[self.t - 3, :, 0] = 0
            self.assertIn([self.t - 3, kind], tr.inspect(p, a, ref, x)["issues"])

    def test_controls(self):
        p = self.make()
        clean = np.stack(
            [np.full((24, 40), 80 + (i % 12), np.uint8) for i in range(p["frames"])]
        )
        expected = clean.copy()
        for i in range(self.t - 4, self.t + 4):
            expected[i, :, 10:30] += 40
        self.assertTrue(tr.inspect(p, clean, expected, expected)["passed"])
        for changed in [clean, np.roll(expected, 1, axis=0)]:
            self.assertFalse(tr.inspect(p, clean, expected, changed)["passed"])
        for position in [0, self.t, self.t + 15]:
            bad = expected.copy()
            bad[position] = 255
            self.assertFalse(tr.inspect(p, clean, expected, bad)["passed"])

    def test_blend(self):
        x = np.zeros((12, 20, 32))
        y = x + 140
        blend = (np.arange(12)[:, None, None] + 0.5) / 12 * y
        self.assertEqual(tr.crossover(x, y, blend), 6)
        self.assertEqual(tr.crossover(x[1:], y[1:], np.roll(blend, 1, axis=0)[1:]), 6)
        self.assertIsNone(tr.crossover(x, x, blend))
        self.assertIsNone(tr.crossover(x, y, blend[::-1]))

    def test_margin(self):
        a, b = self.story["shots"][:2]
        n = a["out"] - a["protect"][1]
        self.assertEqual(self.make(before=n)["joins"][0]["selected"], "cut")
        self.assertEqual(
            self.make(before=n + 2, allow_shorten=True)["joins"][0]["start"],
            self.t - n + 2,
        )

    def test_music_observation(self):
        import music_cut

        r = dict(
            music=dict(
                markers=[],
                events=[dict(shot="b", event="cut", actual=90, target=90, tolerance=1)],
            ),
            frames=150,
        )
        self.assertEqual(music_cut.assess(r, [], [])["unresolved"], [90])
        self.assertEqual(
            music_cut.assess(r, [], [], handoffs={"90": 90})["unresolved"], []
        )
        self.assertEqual(
            music_cut.assess(r, [], [], handoffs={"90": 95})["missed"], [90]
        )

    def test_archive(self):
        p = self.make()
        a = self.home / "ref.npz"
        x = np.zeros((p["frames"], 10, 10))
        np.savez(a, clean=x, control=x)
        m = tr.bind(self.story, p, a)
        tr.validate(self.story, m)
        a.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            tr.validate(self.story, m)

    def test_sfx(self):
        from sound_layer import hyper

        self.assertIsNone(
            hyper(
                dict(effect="zoom_push", cue=10, silent=True, sound={"action": "keep"})
            )
        )
        self.assertEqual(
            hyper(dict(effect="zoom_push", cue=10, silent=True))["query"],
            "soft air rush",
        )

    def test_journal(self):
        from unittest.mock import patch

        from travel_agent import Run

        run = Run(self.home, "pilot")
        run.start("test", "edit", edition="portable", editorial=True)
        run.step("brief", "ok")
        run.step("discover", "ok")
        run.step("shape", "ok", story=self.story)
        run.step("spot", "ok")
        p = self.make()
        run.step("edit", "ok", picture_rows=picture(self.story), transition_plan=p)
        path = self.home / "proof.npz"
        np.savez(path, clean=[1], control=[1])
        with patch("color_pipeline.require_ready"):
            with self.assertRaises(ValueError):
                run.step("finish", "missing")
            with self.assertRaises(ValueError):
                run.step(
                    "finish",
                    "wrong",
                    transitions=tr.bind(self.story, self.make(strength=0.21), path),
                )
            run.step("finish", "approved", transitions=tr.bind(self.story, p, path))
            run.step("review", "again", "revise")
        self.assertNotIn("transition_plan", json.loads(run.state.read_text()))

    def test_xml(self):
        import xml.etree.ElementTree as ET
        from pathlib import Path

        root = ET.Element("fcpxml")
        res = ET.SubElement(root, "resources")
        ET.SubElement(
            res, "format", id="fmt", width="3840", height="2160", frameDuration="1/30s"
        )
        proj = ET.SubElement(root, "project", name="example")
        seq = ET.SubElement(proj, "sequence", format="fmt", duration="12s")
        spine = ET.SubElement(seq, "spine")
        for s in self.story["shots"]:
            a = ET.SubElement(res, "asset", id=s["id"], start="0s")
            ET.SubElement(a, "media-rep", src=Path(s["path"]).as_uri())
            ET.SubElement(
                spine,
                "asset-clip",
                ref=s["id"],
                offset=str(s["record"]) + "/30s",
                start=str(s["in"]) + "/30s",
                duration=str(s["out"] - s["in"]) + "/30s",
                srcEnable="video",
            )
        src = self.home / "source.fcpxml"
        dest = self.home / "new.fcpxml"
        ET.ElementTree(root).write(src)
        tr.export(self.story, self.make(), src, dest)
        self.assertEqual(len(ET.parse(dest).findall(".//adjust-transform")), 2)
        spine[0].set("start", "999s")
        ET.ElementTree(root).write(src)
        with self.assertRaises(ValueError):
            tr.export(self.story, self.make(), src, self.home / "bad.fcpxml")
