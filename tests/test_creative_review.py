import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

import creative_review as cr


def reading():
    return {
        field: dict(
            frame=2, note=field + " shows the glance back connecting both travelers."
        )
        for field in cr.FIELDS
    }


class Creative(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.proofs = [
            dict(sha256=x * 64, frames=60, fps="30", cuts=[20], hits=[10])
            for x in "abc"
        ]
        self.batch = cr.assign(self.proofs, ["one", "two", "three"])
        self.first = cr.response(
            self.batch, "one", [reading() for _ in self.proofs], ["sheets"]
        )

    def test_rotation(self):
        self.assertEqual(len({a["order"][0] for a in self.batch["assignments"]}), 3)
        self.assertNotIn("cuts", json.dumps(self.batch))
        with self.assertRaises(ValueError):
            cr.assign(self.proofs, ["A", "a"])

    def test_lock(self):
        cr.lock(self.path, self.batch, self.first)
        with self.assertRaises(ValueError):
            cr.lock(self.path, self.batch, self.first)
        with self.assertRaises(ValueError):
            cr.readings(self.path, self.batch)
        for name in ("two", "three"):
            cr.lock(
                self.path,
                self.batch,
                cr.response(
                    self.batch, name, [reading() for _ in self.proofs], ["sheets"]
                ),
            )
        records = cr.readings(self.path, self.batch)
        self.assertEqual(len(records), 3)
        self.assertFalse(cr.eligible(records))

    def test_inadequate(self):
        for value in ["ok", "pending", "not verified", "..."]:
            x = reading()
            x["story"]["note"] = value
            with self.assertRaises(ValueError):
                cr.response(self.batch, "one", [x] * 3, ["sheets"])
        bad = deepcopy(self.first)
        bad["order"].reverse()
        with self.assertRaises(ValueError):
            cr.lock(self.path, self.batch, bad)

    def test_controls(self):
        d = cr.prompts(
            self.proofs[0],
            dict(continuity={"cuts": [dict(frame=20, review=True)]}),
            {"joins": [dict(start=15, end=25, frame=20, selected="zoom_push")]},
        )
        self.assertTrue(set(range(15, 25)) <= set(d["frames"]))
        self.assertTrue(
            {"story", "music", "sound", "transition", "color", "control"}
            <= {i["topic"] for i in d["questions"]}
        )
        with self.assertRaises(ValueError):
            cr.answers(d, {})

    def test_ties(self):
        votes = [
            dict(reviewer="a", ranking=[["X"], ["Y"]]),
            dict(reviewer="b", ranking=[["X", "Y"]]),
        ]
        r = cr.consensus(votes, ["X", "Y"])
        self.assertEqual(r["first"], dict(X=1.5, Y=0.5))
        with self.assertRaises(ValueError):
            cr.consensus(votes * 2, ["X", "Y"])
        self.assertNotIn("passed", r)


class Journal(unittest.TestCase):
    def setUp(self):
        from test_independent_critic import CriticTest

        self.case = CriticTest("test_verdict")
        from unittest.mock import patch

        with patch.object(self.case, "seed_reading"):
            self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.run = self.case.r

    def screen(self, names=("reader",), mode="synchronized"):
        import independent_critic as c

        batch = c.screen(self.run, list(names))
        for name in names:
            c.reading(self.run, cr.response(batch, name, [reading()], [mode]))
        return c.prepare(self.run)

    def reply(self, p, name="reader"):
        review = self.case.passing_review(p)
        review["reviewer"] = name
        review["proofs"][0]["checks"] = {
            q["id"]: q["topic"] + " checked against both adjacent frames."
            for q in p["proofs"][0]["diagnostics"]["questions"]
        }
        return review

    def test_partial(self):
        import independent_critic as c

        with self.assertRaises(ValueError):
            c.prepare(self.run)
        p = self.screen(mode="sheets")
        with self.assertRaises(ValueError):
            c.verdict(self.run, self.reply(p))

    def test_panel(self):
        import independent_critic as c

        p = self.screen(["reader", "other"])
        self.assertFalse(c.verdict(self.run, self.reply(p))["passed"])
        with self.assertRaises(ValueError):
            c.require_pass(self.run, 0)
        with self.assertRaises(ValueError):
            c.verdict(self.run, self.reply(p))
        self.assertTrue(c.verdict(self.run, self.reply(p, "other"))["passed"])
        c.require_pass(self.run, 0)

    def test_carry(self):
        import independent_critic as c

        p = self.screen()
        r = self.reply(p)
        f = dict(
            frame=30,
            end=32,
            skill="rhythm-editor",
            severity="major",
            evidence="Flash at the cut",
            confidence="high",
            intent="unknown",
            intent_confidence="unknown",
            correction="Remove the flash",
            recheck="Replay the cut at speed",
        )
        r["proofs"][0].update(creative="revise", findings=[f])
        self.assertFalse(c.verdict(self.run, r)["passed"])
        p = c.prepare(self.run)
        with self.assertRaises(ValueError):
            c.verdict(self.run, self.reply(p))
        self.run.step("review", "try again", "revise")
        self.assertIn("Flash at the cut", json.dumps(self.run.next()["objections"]))

    def test_adjudication(self):
        import independent_critic as c

        p = self.screen()
        r = self.reply(p)
        f = dict(
            frame=30,
            end=32,
            skill="cinematic-effects-director",
            severity="major",
            evidence="Abrupt cut",
            confidence="high",
            intent="unknown",
            intent_confidence="unknown",
            correction="Check the flash",
            recheck="Inspect neighboring frames",
        )
        r["proofs"][0].update(creative="revise", findings=[f])
        key = c.verdict(self.run, r)["open"][0]
        p = self.screen(["second"])
        r = self.reply(p, "second")
        check = dict(
            decision="fixed",
            frame=30,
            sha256=p["proofs"][0]["sha256"],
            result="No flash, a clean hard cut.",
            preserved="The turn remains visible.",
        )
        r["rechecks"] = {key: check}
        with self.assertRaises(ValueError):
            c.verdict(self.run, r)
        check.update(
            decision="adjudicated",
            reason="Consecutive frames establish an intentional hard cut.",
        )
        self.assertTrue(c.verdict(self.run, r)["passed"])
        self.assertEqual(c.ledger(self.run)["closed"][0]["id"], key)

    def test_material_notes(self):
        import independent_critic as c

        p = self.screen()
        r = self.reply(p)
        r["proofs"][0]["technical_notes"]["color"] = "pending"
        with self.assertRaises(ValueError):
            c.verdict(self.run, r)
        r = self.reply(p)
        r["proofs"][0]["creative_notes"] = "ok"
        with self.assertRaises(ValueError):
            c.verdict(self.run, r)
        r = self.reply(p)
        r["proofs"][0]["checks"].clear()
        with self.assertRaises(ValueError):
            c.verdict(self.run, r)

    def test_focus_and_source(self):
        d = cr.prompts(
            dict(frames=60, design=dict(listen=dict(suppressed=[32]))),
            {},
            story={"shots": [dict(record=0, protect=[15, 18], **{"in": 5})]},
        )
        self.assertIn(10, d["frames"])
        self.assertIn("sound-32", [q["id"] for q in d["questions"]])

    def test_remap(self):
        import independent_critic as c

        issue = {"location": {"shot": "A", "source": 14}}
        story = {"shots": [{"id": "A", "in": 10, "out": 16, "record": 80}]}
        self.assertEqual(c.relocate(issue, story), 84)
        story["shots"][0]["in"] = 15
        self.assertIsNone(c.relocate(issue, story))
        self.assertIsNone(c.relocate(issue, {"shots": []}))

    def test_panel_dissent(self):
        import independent_critic as c

        p = self.screen(["reader", "other"])
        r = self.reply(p)
        f = dict(
            frame=30,
            end=32,
            skill="rhythm-editor",
            severity="major",
            evidence="Flash at the cut",
            confidence="high",
            intent="unknown",
            intent_confidence="unknown",
            correction="Remove the flash",
            recheck="Replay the cut at speed",
        )
        r["proofs"][0].update(creative="revise", findings=[f])
        c.verdict(self.run, r)
        self.assertFalse(c.verdict(self.run, self.reply(p, "other"))["passed"])
        self.assertEqual(len(c.ledger(self.run)["votes"][p["id"]]), 2)
        with self.assertRaises(ValueError):
            c.require_pass(self.run, 0)

    def test_repeated_form(self):
        proofs = [dict(sha256="x", frames=60)]
        batch = cr.assign(proofs, ["reader"])
        repeated = {
            k: dict(frame=30, note="Everything is fine here.") for k in cr.FIELDS
        }
        with self.assertRaises(ValueError):
            cr.response(batch, "reader", [repeated], ["sheets"])
        with self.assertRaises(ValueError):
            cr.answers(
                {"questions": [{"id": "a"}, {"id": "b"}]},
                dict(a="Everything is fine here.", b="Everything is fine here."),
            )

    def test_preferences(self):
        import independent_critic as c

        p = self.screen()
        r = self.reply(p)
        r["ranking"] = [["unknown"]]
        with self.assertRaises(ValueError):
            c.verdict(self.run, r)
        r["ranking"] = [[p["proofs"][0]["sha256"]]]
        result = c.verdict(self.run, r)
        self.assertEqual(result["preference"]["first"][r["ranking"][0][0]], 1)
