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
from orchestrator import dispatch
from resolve_guard import live_access


class Scheduling(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        env = patch.dict(os.environ, HOME=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.q = Queue()

    def add(self, text, **kw):
        return self.q.add("film", text, **kw)

    def test_priority_fifo_and_dedup(self):
        a = self.add("Study a transition")
        b = self.add("The highlights are overpowering")
        c = self.add("Check skin tone")
        self.assertEqual(b, self.add(" the  highlights ARE overpowering "))
        self.assertEqual(len(self.q.dashboard()["tasks"]), 3)
        self.assertEqual(self.q.claim("one")["id"], b)
        self.q.update(a, "priority", 0)
        self.assertEqual(self.q.claim("two")["id"], a)
        self.assertEqual(self.q.claim("three")["id"], c)
        self.assertIsNone(self.q.claim("four"))

    def test_dependency_and_handoff(self):
        a = self.add("research pacing")
        b = self.add("edit story", after=[a], priority=0)
        job = self.q.claim("scout")
        self.assertEqual(job["id"], a)
        self.assertIsNone(self.q.claim("author"))
        with self.assertRaises(ValueError):
            self.q.finish(a, "wrong", "bogus")
        self.q.finish(a, job["token"], "notes.md")
        assigned = Queue().claim("author")
        self.assertEqual(assigned["id"], b)
        self.assertEqual(assigned["inputs"], {a: "notes.md"})
        with self.assertRaises(ValueError):
            self.add("orphan", after=[999])

    def test_pause_and_explicit_authorization(self):
        a = self.add("Apply the grade in DaVinci Resolve")
        self.add("Don't touch Da Vinci for now")
        self.assertTrue(Queue().dashboard()["paused"])
        self.assertIsNone(self.q.claim("live", task=a, authorize=True))
        b = self.add("Research transitions")
        self.assertEqual(self.q.claim("offline")["id"], b)
        self.q.pause(False)
        self.assertIsNone(self.q.claim("live"))
        j = self.q.claim("live", task=a, authorize=True)
        with self.assertRaises(ValueError):
            self.q.finish(a, j["token"], "ok")
        self.q.finish(a, j["token"], "restored", restored=True)

    def test_cross_session_and_stale(self):
        one = self.add("Render in Resolve")
        two = self.q.add("other", "Switch Resolve projects")

        def args(i):
            return [
                str(ROOT / "cinegabai"),
                "queue",
                "claim",
                "--worker",
                "session",
                "--id",
                str(i),
                "--authorize-resolve",
            ]

        procs = [
            subprocess.Popen(args(i), stdout=subprocess.PIPE, text=True)
            for i in [one, two]
        ]
        results = [json.loads(p.communicate(timeout=12)[0]) for p in procs]
        self.assertEqual(sum(bool(x) for x in results), 1)
        job = next(x for x in results if x)
        other = two if job["id"] == one else one
        with patch("task_queue.time.time", return_value=job["heartbeat"] + 500):
            self.assertIsNone(self.q.claim("later", task=other, authorize=True))
            self.assertIn("recovery", str(self.q.dashboard()))
            with self.assertRaises(ValueError):
                self.q.recover(job["id"], False)
            self.q.recover(job["id"], True)
        self.assertEqual(self.q.claim("later", task=other, authorize=True)["id"], other)
        with self.assertRaises(ValueError):
            self.q.heartbeat(job["id"], job["token"])

    def test_guard_across_processes(self):
        with live_access("simulated", write=True):
            with self.assertRaises(ValueError):
                with live_access("conflict"):
                    self.fail()
            p = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "from resolve_guard import live_access; live_access('another').__enter__()",
                ],
                capture_output=True,
            )
            self.assertNotEqual(p.returncode, 0)
            self.assertIn(b"busy", p.stderr)
        self.q.pause(True)
        with self.assertRaises(ValueError):
            with live_access("paused"):
                self.fail()

    def test_resource_limits(self):
        for i in range(3):
            self.add(f"media {i}", resources=["media"])
        self.q.claim("a")
        self.q.claim("b")
        self.assertIsNone(self.q.claim("c"))
        self.add("qwen 1")
        self.add("qwen 2")
        self.q.claim("d")
        self.assertIsNone(self.q.claim("e"))

    def test_crash_keeps_resolve_blocked(self):
        with self.assertRaises(RuntimeError):
            with live_access("write", write=True):
                raise RuntimeError("restore failed")
        with self.assertRaises(ValueError):
            with live_access("read"):
                self.fail()

    def test_dispatch_no_shell_and_failed_dependency(self):
        self.add("research ; touch NEVER")
        a = self.add("failing")
        self.add("blocked", after=[a])
        self.add("switch Resolve project")
        worker = [
            sys.executable,
            "-c",
            'import json,sys; j=json.load(sys.stdin);print(j["role"]);sys.exit(int(j["text"]=="failing"))',
        ]
        dispatch(self.q, worker, jobs=2)
        self.assertEqual(
            sorted(t["state"] for t in self.q.dashboard()["tasks"]),
            ["done", "failed", "queued", "queued"],
        )
        self.assertFalse((self.home / "NEVER").exists())

    def test_pause_prevents_even_connecting(self):
        import resolve_pass, onboarding

        self.q.pause(True)
        with (
            patch.object(onboarding, "_live") as read,
            patch.object(resolve_pass, "preflight") as pre,
        ):
            with self.assertRaises(ValueError):
                onboarding.live("fake")
            with self.assertRaises(ValueError):
                resolve_pass.execute(None, "id", "copy", None, {}, None, approved_insert=True)
            read.assert_not_called()
            pre.assert_not_called()

    def test_no_recovery_while_os_lock_is_held(self):
        with live_access("simulated edit", write=True):
            job = self.q.dashboard()["tasks"][0]
            with patch("task_queue.time.time", return_value=job["heartbeat"] + 300):
                with self.assertRaisesRegex(ValueError, "busy"):
                    self.q.recover(job["id"], True)

    def test_paused_midjob(self):
        with self.assertRaises(ValueError):
            with live_access("temporary", write=True) as checkpoint:
                self.q.pause(True)
                checkpoint()
        self.assertEqual(self.q.dashboard()["tasks"][0]["state"], "recovery")

    def test_offline_worker_cannot_enter_live_bridge(self):
        with patch.dict(os.environ, CINEGABAI_OFFLINE_WORKER="1"):
            with self.assertRaises(ValueError):
                with live_access("should not open"):
                    self.fail()

    def test_pause_while_add_and_explicit_priority(self):
        self.add("please do not touch Resolve")
        self.assertTrue(Queue().dashboard()["paused"])
        first = self.add("missing media")
        self.assertEqual(self.q.claim("tech", role="technical")["id"], first)
        self.add("research new title")
        task = self.add("Fix an intro", priority=0)
        self.assertEqual(self.q.claim("creative", role="creative")["id"], task)

    def test_git_writer_per_checkout(self):
        self.add("commit docs")
        self.q.add("other", "push repo")
        job = self.q.claim("writer")
        self.assertIsNone(self.q.claim("second"))
        self.q.finish(job["id"], job["token"], "ok")
        self.assertIsNotNone(self.q.claim("second"))

    def test_discovery_stops_before_import(self):
        self.q.pause(True)
        script = ROOT / "skills/cinematic-travel-director/scripts/discovery.py"
        # Sentinel module makes a guard regression fail without loading any bridge.
        (self.home / "DaVinciResolveScript.py").write_text(
            "raise AssertionError('bridge loaded')"
        )
        result = subprocess.run(
            [sys.executable, str(script), "fake", "lookup"],
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONPATH": str(self.home)},
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("busy or paused", result.stderr)

    def test_mixed_intake_preserves_work_and_applies_pause_first(self):
        from orchestrator import main
        from contextlib import redirect_stdout
        import io

        with redirect_stdout(io.StringIO()):
            main(
                [
                    "add",
                    "film",
                    "Review exposure. Don’t touch Da Vinci for now.",
                    "Research typography",
                ]
            )
        view = self.q.dashboard()
        self.assertTrue(view["paused"])
        self.assertEqual([t["priority"] for t in view["tasks"]], [1, 3])

    def test_failed_dispatch_returns_error(self):
        self.add("research typography")
        result = subprocess.run(
            [
                str(ROOT / "cinegabai"),
                "queue",
                "dispatch",
                "--project",
                "film",
                "--",
                sys.executable,
                "-c",
                "exit(1)",
            ],
            capture_output=True,
        )
        self.assertEqual(result.returncode, 1)
        self.assertTrue(json.loads(result.stdout)[0]["failed"])

    def test_finding_is_not_a_stop_order(self):
        task = self.add("Resolve waveform shows no real blacks")
        self.assertIsNotNone(task)
        self.assertFalse(self.q.dashboard()["paused"])
        self.add("No Da Vinci for now")
        self.assertTrue(self.q.dashboard()["paused"])

    def test_dispatch_requires_scope(self):
        result = subprocess.run(
            [str(ROOT / "cinegabai"), "queue", "dispatch", "--", sys.executable, "-V"],
            capture_output=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"--project", result.stderr)
