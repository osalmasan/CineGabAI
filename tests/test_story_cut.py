import json
import tempfile
import unittest
from pathlib import Path

from broll import stamp
from story_cut import picture, plan, verify
from travel_agent import Run


class StoryCut(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.rows = []
        for i, stage in enumerate(["setup", "beat", "change", "beat", "payoff"]):
            p = self.home / str(i)
            p.write_text("take")
            self.rows.append(
                dict(
                    id=str(i),
                    path=str(p),
                    stamp=stamp(p),
                    checked=True,
                    frames=240,
                    fps=30,
                    stage=stage,
                    order=i,
                    purpose="action " + str(i),
                    place="station",
                    movement=1,
                    protect=[45, 65],
                    **{"in": 0, "out": 120},
                )
            )
        self.spec = {
            "question": "Who arrives?",
            "change": "Doors open",
            "payoff": "Friends reunite",
            "frames": 360,
            "revision": 0,
        }

    def test_treatments_and_duration(self):
        r = plan(self.rows, self.spec)
        self.assertIn("chronological", r["alternatives"])
        self.assertIn("payoff-first", r["alternatives"])
        self.assertEqual(sum(s["out"] - s["in"] for s in r["shots"]), 360)
        self.assertTrue(all(s["in"] <= 45 and s["out"] >= 65 for s in r["shots"]))
        self.assertEqual(r["shots"][-1]["stage"], "payoff")
        self.assertEqual(
            plan(self.rows, dict(self.spec, treatment="payoff-first"))["shots"][0][
                "stage"
            ],
            "payoff",
        )

    def test_return_and_overlap(self):
        a, b = self.rows[0], self.rows[-1]
        b.update(
            path=a["path"],
            stamp=a["stamp"],
            protect=[160, 180],
            motif="gate",
            **{"in": 120, "out": 240},
        )
        a.update(motif="gate")
        self.assertIn("return", plan(self.rows, self.spec)["alternatives"])
        b.update(protect=[45, 65], **{"in": 0, "out": 120})
        with self.assertRaises(ValueError):
            plan(self.rows, self.spec)

    def test_join_and_replacement(self):
        self.rows[2]["movement"] = -1
        self.rows.append(
            dict(self.rows[1], id="new", order=2, stage="change", movement=1)
        )
        r = plan(self.rows, self.spec)
        self.assertIn("new", [s["id"] for s in r["shots"]])
        self.assertIn("2", r["excluded"])
        self.assertTrue(r["joins"])
        self.assertTrue(r["omissions"])

    def test_missing_or_unsafe(self):
        for change in [
            {"checked": False},
            {"fps": 24},
            {"protect": [0, 130]},
            {"role": "reaction"},
            {"purpose": ""},
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                plan([dict(self.rows[0], **change), *self.rows[1:]], self.spec)
        for change in [
            {"frames": 2000},
            {"frames": 10},
            {"payoff": ""},
            {"revision": -1},
        ]:
            with self.assertRaises(ValueError):
                plan(self.rows, dict(self.spec, **change))

    def test_replay(self):
        r = plan(self.rows, self.spec)
        verify(r, picture(r))
        with self.assertRaises(ValueError):
            verify(r, picture(r)[::-1])
        Path(self.rows[-1]["path"]).write_text("new content")
        with self.assertRaises(ValueError):
            verify(r, picture(r))

    def test_journal(self):
        run = Run(self.home, "test")
        run.start("story", "edit", edition="portable", editorial=True)
        for phase in ("brief", "discover"):
            run.step(phase, "done")
        with self.assertRaises(ValueError):
            run.step("shape", "ok")
        r = plan(self.rows, self.spec)
        run.step("shape", "chosen", story=r)
        self.assertEqual(
            json.loads(run.state.read_text())["story"]["shots"], r["shots"]
        )
        run.step("spot", "silent")
        with self.assertRaises(ValueError):
            run.step("edit", "ok", picture_rows=picture(r)[::-1])
        run.step("edit", "ok", picture_rows=picture(r))

    def test_boundaries_and_alternatives(self):
        self.rows[1].update(exit_x=0.95)
        self.rows[2].update(entry_x=0.1)
        self.rows[3].update(movement=None)
        self.spec["frames"] = 510
        r = plan(self.rows, self.spec)
        self.assertIn("eye jump", [j["kind"] for j in r["joins"]])
        self.assertIn("unknown", [j["kind"] for j in r["joins"]])
        self.assertTrue(all("options" in j for j in r["joins"]))
        self.rows[2].update(entry_x=1.5)
        with self.assertRaises(ValueError):
            plan(self.rows, self.spec)

    def test_return_can_use_a_later_echo(self):
        self.rows[0]["motif"] = self.rows[3]["motif"] = "doors"
        r = plan(self.rows, dict(self.spec, treatment="return"))
        self.assertEqual(r["shots"][-1]["id"], "3")
        self.assertEqual(r["shots"][-2]["stage"], "payoff")

    def test_tamper_and_stale_revision(self):
        r = plan(self.rows, self.spec)
        r["shots"][-1]["record"] += 1
        with self.assertRaises(ValueError):
            verify(r, picture(r))
        run = Run(self.home, "stale")
        run.start("story", "plan", edition="portable", editorial=True)
        for phase in ("brief", "discover"):
            run.step(phase, "done")
        with self.assertRaises(ValueError):
            run.step("shape", "old", story=plan(self.rows, dict(self.spec, revision=1)))

    def test_private_feedback_and_hold(self):
        from story_cut import feedback

        r = plan(self.rows, self.spec)
        at = r["shots"][1]["record"]
        self.assertEqual(
            feedback(r, at, "confusing crossing")["id"], r["shots"][1]["id"]
        )
        with self.assertRaises(ValueError):
            feedback(r, r["frames"], "after end")
        for j, s in zip(r["joins"], r["shots"][1:]):
            self.assertLessEqual(j["options"]["hold_frames"], s["protect"][0] - s["in"])

    def test_absent_change_never_silently_dropped(self):
        self.rows[2]["fps"] = 24
        with self.assertRaises(ValueError):
            plan(self.rows, self.spec)
        del self.rows[2]["protect"]
        with self.assertRaises(ValueError):
            plan(self.rows, self.spec)

    def test_unverified_reaction_and_mixed_rates(self):
        self.rows[1].update(
            role="reaction", reaction_evidence="simultaneous reverse angle"
        )
        self.rows[3].update(fps=24)
        r = plan(self.rows, self.spec)
        self.assertEqual(r["excluded"]["3"], "incompatible rate")

    def test_packet_leaves_long_reports_in_journal(self):
        run = Run(self.home, "compact")
        run.start("story", "edit", edition="portable", editorial=True)
        for phase in ("brief", "discover"):
            run.step(phase, "done")
        r = plan(self.rows, self.spec)
        run.step("shape", "approved", story=r)
        run.step("spot", "silent")
        packet = run.next()
        self.assertNotIn("story", packet)
        self.assertEqual(packet["story_choice"]["treatment"], r["treatment"])
        run.step("edit", "assembled", picture_rows=picture(r))
        self.assertNotIn("story_history", run.next())
