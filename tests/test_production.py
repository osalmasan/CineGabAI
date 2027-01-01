import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import test_independent_critic as ic
from test_color_controller import complete
from test_independent_critic import fixture

import playback
import production as p
from resolve_workflow import Workflow
from task_queue import Queue
from travel_agent import Run, save


class Production(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.r = Run(self.root, "film")
        self.movie = self.root / "proof.mov"
        fixture(self.movie)
        self.target = dict(
            role="master",
            width=192,
            height=108,
            fps="30",
            frames=60,
            aspect="16/9",
            codec="mpeg4",
            layout="stereo",
            sample_rate=48000,
            color_range=0,
            color_primaries=2,
            color_trc=2,
            colorspace=2,
        )

    def edit(self, **opts):
        self.r.start("travel", "edit", **opts)
        for phase in ("brief", "discover", "shape", "spot"):
            self.r.step(phase, "fixture")

    def test_pending(self):
        self.edit()
        a = Workflow(self.r.dir, "project", "copy")
        b = Workflow(self.r.dir, "project", "copy")
        job = dict(
            id="cut",
            revision="a",
            frames=100,
            changes=[dict(kind="title", start=10, end=30)],
        )
        apply = Mock(side_effect=RuntimeError("interrupt"))
        with patch("qwen_model.HOME", self.root):
            for w in (a, b):
                with self.assertRaises(RuntimeError):
                    w.run(job, apply, Mock(), lambda: "pre", lambda: None)
        self.assertEqual(apply.call_count, 1)
        with self.assertRaisesRegex(ValueError, "batch"):
            self.r.step("edit", "go")
        with self.assertRaises(ValueError):
            Workflow(self.r.dir, "project", "other")
        a.reconcile("cut", lambda: "pre", lambda: None, "restored")
        self.r.step("edit", "go")
        self.assertIn("adaptive", self.r.next())

    def test_intake(self):
        spec = p.propose(
            "Edit a music-led film with sound design and transitions. Deliver UHD master"
        )
        self.assertEqual(spec["music"], "music-led")
        self.assertTrue(
            spec["editorial"] and spec["sound_design"] and spec["transitions"]
        )
        self.assertFalse(spec["live"])
        self.assertEqual(spec["targets"][0]["width"], 3840)
        with self.assertRaises(ValueError):
            self.r.start("x", "edit", contract=spec)
        self.assertFalse(self.r.state.exists())

    def test_spec(self):
        v = playback.verify(self.movie, 30, 60, self.movie, target=self.target)
        self.assertEqual(v["actual"]["width"], 192)
        for k, bad in dict(
            width=3840,
            height=720,
            aspect="4/3",
            fps=24,
            frames=42,
            codec="h264",
            layout="mono",
            sample_rate=44100,
            colorspace=1,
            color_range=1,
            color_primaries=1,
            color_trc=1,
        ).items():
            with self.subTest(k=k), self.assertRaises(ValueError):
                playback.verify(
                    self.movie, 30, 60, self.movie, target=dict(self.target, **{k: bad})
                )

    def reviewed(self, targets=None):
        contract = dict(
            sources=[str(self.movie)],
            rights="private",
            targets=targets or [self.target],
            transitions=False,
        )
        self.edit(contract=contract)
        self.r.step("edit", "ok")
        self.grade_fixture(self.movie, list("ABCDE"))
        self.r.step("finish", "simulated")
        self.r.scan([self.movie])
        c = ic.CriticTest("test_verdict")
        self.addCleanup(c.doCleanups)
        c.r = self.r
        c.seed_reading()
        c.start_mocks()
        ic.critic.verdict(self.r, c.passing_review(ic.critic.prepare(self.r)))
        self.r.step("review", "fixture", "pass")

    def test_outputs(self):
        self.reviewed([self.target, dict(self.target, role="preview")])
        copy = self.root / "copy.mov"
        shutil.copyfile(self.movie, copy)
        with self.assertRaises(ValueError):
            self.r.step("deliver", "fixture", outputs=[copy], monitored=True)
        self.r.step("deliver", "fixture", outputs=[self.movie, copy], monitored=True)
        self.assertEqual(
            [o["role"] for o in p.status(self.r)["outputs"]], ["master", "preview"]
        )
        copy.write_bytes(b"changed")
        self.assertEqual(p.status(self.r)["delivery"], "stale")

    def test_recover(self):
        self.reviewed()
        p.recover(self.r, "review", "changed export", 7)
        self.assertEqual(self.r.next()["phase"], "review")
        with self.assertRaises(ValueError):
            self.r.verify_review(0)
        self.assertTrue((self.r.dir / "history/7/av-0.json").exists())
        p.recover(self.r, "finish", "grade", 8)
        self.assertFalse((self.r.dir / "color-0.json").exists())
        p.recover(self.r, "edit", "picture", 9)
        self.assertEqual(self.r.next()["revision"], 1)

    def test_cache(self):
        self.edit()
        q = Queue(self.root / "queue")
        q.pause(True)
        spec = dict(proof=str(self.movie), targets=[self.target])
        view = p.status(self.r, q)
        self.assertTrue(view["paused"])
        self.assertFalse(q.dashboard()["tasks"])
        a = p.coordinate(self.r, spec, q)
        b = p.coordinate(self.r, spec, q)
        self.assertGreater(b["hits"], 0)
        self.assertEqual(b["computed"], 0)
        self.assertEqual(a["phase"], "edit")
        spec["targets"] = [dict(self.target, width=3840)]
        with self.assertRaises(ValueError):
            p.coordinate(self.r, spec, q)
        self.assertTrue(q.dashboard()["paused"])
        self.assertEqual(q.dashboard()["tasks"][-1]["state"], "failed")

    def test_cli(self):
        import os
        import subprocess
        import sys

        def cmd(*args):
            return json.loads(
                subprocess.check_output(
                    [sys.executable, "cinegabai.py", "tryout", *args],
                    env=dict(os.environ, HOME=str(self.root)),
                )
            )

        spec = cmd("intake", "Edit a music-led film in Studio with sound design")
        spec.update(targets=[self.target], sources=[str(self.movie)], rights="private")
        path = self.root / "intake.json"
        save(path, spec)
        result = cmd("start", "edit", "--contract", str(path), "--edition", "portable")
        self.assertEqual(result["edition"], "portable")
        self.assertEqual(result["music"], "music-led")
        self.assertTrue(result["sound_design"])
        self.assertEqual(cmd("production")["phase"], "brief")

    def test_legacy_size(self):
        self.reviewed()
        state = p.read(self.r.state)
        state.pop("contract")
        state["brief"] = "Deliver 3840x2160"
        save(self.r.state, state)
        with self.assertRaisesRegex(ValueError, "dimensions"):
            self.r.step("deliver", "fixture", outputs=[self.movie], monitored=True)

    def test_resume_archive(self):
        self.reviewed()
        rename = Path.rename

        def lose_power(path, to):
            rename(path, to)
            raise OSError("interrupted")

        with patch.object(Path, "rename", lose_power), self.assertRaises(OSError):
            p.recover(self.r, "review", "retry", 7)
        with self.assertRaises(ValueError):
            self.r.step("deliver", "go")
        p.recover(self.r, "review", "retry", 7)
        self.assertEqual(self.r.next()["checkpoint"], 8)
        self.assertTrue((self.r.dir / "history/7/av-0.json").exists())

    def test_hold_expired_and_deps(self):
        self.edit()
        q = Queue(self.root / "db")
        q.pause(True)
        before = q.add("film", "Review pacing", auto=True)
        after = q.add("film", "Review color", after=[before], auto=True)
        self.assertEqual(p.status(self.r, q)["runnable"], [before])
        q.claim("worker", task=before, project="film", auto=True)
        with q.transaction() as db:
            db.execute("update tasks set heartbeat=0 where id=?", (before,))
        v = p.status(self.r, q)
        self.assertFalse(v["runnable"])
        self.assertIn("recovery", [t["state"] for t in v["tasks"]])
        self.assertIn(after, [t["id"] for t in v["tasks"] if t["blocked_by"]])

    def test_frames(self):
        import numpy as np

        from production_checks import Diagnostics

        a = np.zeros((24, 32, 3), dtype="uint8")
        d = Diagnostics(self.root, False)
        d.metrics("a", 0, a, a)
        d.metrics("b", 0, a, a + 2)
        d.dirty.clear()
        d.metrics("a", 0, a, a)
        d.metrics("b", 0, a, a + 3)
        self.assertEqual(d.dirty, {"b": 1})

    def test_strict_rehearsal(self):
        """Artificial picture, scope and viewer records exercise state only."""
        import av
        import test_story_cut as sc

        sc.StoryCut.setUp(self)
        for row in self.rows:
            row.update(protect=[1, 10], out=12)
        story = sc.plan(self.rows, dict(self.spec, frames=60))
        ids = [x["id"] for x in story["shots"]]
        movie = self.root / "tagged.mov"
        with av.open(str(self.movie)) as src, av.open(str(movie), "w") as out:
            v = out.add_stream("libx264", rate=30)
            v.cctx.width, v.cctx.height = 192, 108
            v.cctx.color_range = v.cctx.colorspace = v.cctx.color_trc = (
                v.cctx.color_primaries
            ) = 1
            a = out.add_stream_from_template(src.streams.audio[0])
            for packet in src.demux():
                if packet.stream.type == "video":
                    for frame in packet.decode():
                        out.mux(v.encode(frame))
                elif packet.dts is not None:
                    packet.stream = a
                    out.mux(packet)
            out.mux(v.encode())
        target = dict(
            self.target,
            codec="h264",
            colorspace=1,
            color_trc=1,
            color_primaries=1,
            color_range=1,
        )
        r = self.r
        r.start(
            "test",
            "edit",
            editorial=True,
            contract=dict(sources=[str(self.home)], targets=[target], rights="private"),
        )
        for phase in ["brief", "discover", "shape", "spot", "edit"]:
            r.step(
                phase,
                "fixture",
                story=story if phase == "shape" else None,
                picture_rows=sc.picture(story) if phase == "edit" else None,
            )
        self.grade_fixture(movie, ids)
        r.step("finish", "fixture")
        r.scan([movie])
        c = ic.CriticTest("test_verdict")
        self.addCleanup(c.doCleanups)
        c.r = r
        c.seed_reading()
        c.start_mocks()
        vote = c.passing_review(ic.critic.prepare(r))
        vote["proofs"][0]["technical_notes"]["color"] = (
            "Synthetic neutral gray changes once at frame 30."
        )
        ic.critic.verdict(r, vote)
        r.step("review", "simulated", "pass")
        r.step("deliver", "simulated", outputs=[movie], monitored=True)
        self.assertEqual(p.status(r)["delivery"], "verified")

    def test_proof_must_match_color(self):
        self.edit(
            contract=dict(
                sources=[str(self.movie)], rights="private", targets=[self.target]
            )
        )
        self.r.step("edit", "ok")
        complete(self.r)
        self.r.step("finish", "fixture")
        with self.assertRaisesRegex(ValueError, "graded proof"):
            self.r.scan([self.movie])

    def test_requirements_after_resume(self):
        self.reviewed()
        v = p.status(self.r)
        self.assertEqual(v["requirements"]["P6"], "verified")
        p.recover(self.r, "finish", "new mix", 7)
        v = p.status(self.r)
        self.assertEqual(v["requirements"]["P6"], "pending")
        self.assertEqual(v["stages"]["review"], "pending")
        self.assertEqual(v["requirements"]["P2"], "waived")

    def grade_fixture(self, movie, ids):
        import test_color_controller as tc

        import color_pipeline as cp

        r = self.r
        data = tc.inventory(ids)
        for clip in data["clips"]:
            clip["skin"] = False
        tc.send(r, "init", data)
        for stage in cp.STAGES:
            for i in ids:
                entry = tc.event(r.dir, i, stage, ids)
                if stage == "post":
                    path = Path(entry["report"])
                    save(
                        path,
                        dict(
                            p.read(path),
                            render_sha256=p.digest(movie),
                            reference_sha256=p.digest(movie),
                        ),
                    )
                tc.send(r, "record", entry)
        tc.send(
            r,
            "sequence",
            dict(
                proof=str(movie),
                reference=str(movie),
                look="fixture",
                order=ids,
                frames=60,
                cuts=[12, 24, 36, 48],
                playback=True,
                returns=True,
                reload=True,
                verdict="pass",
                actor="critic",
                note="fixture only",
            ),
        )

    def test_launcher_media(self):
        import onboarding

        with (
            patch("sys.argv", ["cinegabai", "film", "production", "--check", "file"]),
            patch("shutil.which", return_value="uv"),
            patch("os.execvp", side_effect=SystemExit) as launch,
            patch("os.execv", side_effect=SystemExit),
            self.assertRaises(SystemExit),
        ):
            onboarding.main()
        self.assertTrue(launch.called)
        self.assertIn("--offline", launch.call_args.args[1])

    def test_failed_check_replaces_dashboard_not_previous_evidence(self):
        self.edit()
        q = Queue(self.root / "q")
        spec = dict(proof=str(self.movie), targets=[self.target])
        first = p.coordinate(self.r, spec, q)
        with self.assertRaises(ValueError):
            p.coordinate(
                self.r, dict(spec, targets=[dict(self.target, codec="other")]), q
            )
        view = p.status(self.r, q)
        self.assertEqual(view["study"]["status"], "blocked")
        self.assertIn("codec", view["next"])
        self.assertTrue(
            (self.r.dir / "diagnostics" / first["jobs"][0]["artifact"]).exists()
        )

    def test_sound_scan_returns_scan_file(self):
        self.edit()
        state = p.read(self.r.state)
        state.update(
            sound_manifest=str(self.movie), sound_hash=p.digest(self.movie), story={}
        )
        save(self.r.state, state)
        save(
            self.r.dir / "av-0.json",
            [
                dict(
                    file=str(self.movie),
                    sha256=state["sound_hash"],
                    design=dict(passed=True, manifest=state["sound_hash"]),
                )
            ],
        )
        with patch("sound_design.validate"):
            self.assertEqual(self.r.verify_scan(0), "av-0.json")

    def test_missing_blind_readings_are_visible(self):
        self.reviewed()
        p.recover(self.r, "review", "retry", 7)
        self.r.scan([self.movie])
        ic.critic.screen(self.r, ["one", "two"])
        self.assertTrue(any("2 blind" in msg for msg in p.status(self.r)["blocked"]))
