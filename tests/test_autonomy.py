import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from task_queue import Queue


class Autonomous(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, HOME=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.q = Queue()

    def launch(self, session, *messages, project="film"):
        return subprocess.Popen(
            [
                sys.executable,
                str(ROOT / "onboarding.py"),
                "queue",
                "auto",
                project,
                *messages,
                "--worker",
                session,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    def collect(self, p):
        out, err = p.communicate(timeout=10)
        self.assertEqual(p.returncode, 0, err)
        return json.loads(out)

    def test_auto_conflict_across_sessions_and_refill(self):
        tasks = [
            "review sound",
            "review typography",
            "assess exposure clipping",
            "review pacing",
            "research a transition",
        ]
        self.collect(self.launch("seed", *tasks, "--slots", "0"))
        procs = [self.launch(str(i), *tasks) for i in range(5)]
        jobs = [j for p in procs for j in self.collect(p)["assignments"]]
        self.assertEqual({j["packet"]["id"] for j in jobs}, {1, 2, 3})
        self.assertEqual(len(jobs), 3)
        self.assertEqual(len(self.q.dashboard()["tasks"]), 5)
        self.assertFalse(
            self.collect(self.launch("new", "review visual rhythm", project="other"))[
                "assignments"
            ]
        )
        self.assertIsNone(self.q.claim("manual"))
        jobs.sort(key=lambda j: j["packet"]["id"])
        self.assertEqual(
            [j["packet"]["skill"] for j in jobs],
            [
                "cinematic-sound-designer",
                "cinematic-typography-director",
                "resolve-colorist",
            ],
        )
        self.assertNotIn("token", jobs[0]["packet"])
        self.q.finish(1, jobs[0]["token"], "reviewed")
        self.assertEqual(
            self.collect(self.launch("refill"))["assignments"][0]["packet"]["id"], 4
        )

    def test_boundaries_and_pause(self):
        self.q.add("film", "manual notes")
        reply = self.collect(
            self.launch(
                "one",
                "manual notes",
                "Publish repo",
                "Delete files",
                "Apply grade in Resolve",
                "Do not touch Da Vinci",
                "Study a transition",
            )
        )
        self.assertTrue(self.q.dashboard()["paused"])
        self.assertEqual(
            [j["packet"]["text"] for j in reply["assignments"]], ["Study a transition"]
        )
        self.assertFalse(self.collect(self.launch("two"))["assignments"])
        self.assertNotIn(
            reply["assignments"][0]["token"], json.dumps(self.q.dashboard())
        )

    def test_after_and_no_recursion(self):
        key = self.q.add("film", "collect evidence")
        self.assertFalse(
            self.collect(self.launch("a", "assess highlights", "--after", str(key)))[
                "assignments"
            ]
        )
        job = self.q.claim("parent")
        self.q.finish(key, job["token"], "notes")
        with patch.dict(os.environ, CINEGABAI_OFFLINE_WORKER="1"):
            p = self.launch("nested")
            p.communicate()
            self.assertNotEqual(p.returncode, 0)
        self.assertEqual(
            self.collect(self.launch("b"))["assignments"][0]["packet"]["inputs"],
            {str(key): "notes"},
        )

    def test_singular_title_and_mixed_action(self):
        data = self.collect(
            self.launch(
                "director", "Review title card", "Review the timeline and edit it"
            )
        )
        self.assertEqual(len(data["assignments"]), 1)
        assignment = data["assignments"][0]
        self.assertEqual(assignment["packet"]["skill"], "cinematic-typography-director")
        self.assertEqual(assignment["spawn"]["fork_turns"], "none")
        self.assertNotIn(assignment["token"], json.dumps(assignment["spawn"]))
        self.assertIn("No Resolve", assignment["spawn"]["message"])

    def test_stale_slots_stay_reserved(self):
        self.collect(
            self.launch("director", "Check a", "Check b", "Check c", "Check d")
        )
        with self.q.transaction() as db:
            db.execute('UPDATE tasks SET heartbeat=0 WHERE state="running"')
        self.assertEqual(self.collect(self.launch("other"))["assignments"], [])
        self.q.recover(1, True)
        self.assertEqual(
            self.collect(self.launch("other"))["assignments"][0]["packet"]["id"], 4
        )

    def test_generic_dispatch_cannot_take_reviews(self):
        from orchestrator import dispatch

        self.collect(self.launch("director", "Review a title card", "--slots", "0"))
        self.assertEqual(
            dispatch(self.q, [sys.executable, "-c", 'print("manual")'], project="film"),
            [],
        )
        self.assertEqual(len(self.collect(self.launch("director"))["assignments"]), 1)
