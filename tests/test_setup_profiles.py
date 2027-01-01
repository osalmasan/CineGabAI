import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import setup_profiles as setup


class Profiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        env = patch.dict(
            os.environ, HOME=tmp.name, CINEGABAI_MCP=str(self.home / "missing")
        )
        env.start()
        self.addCleanup(env.stop)

    def cli(self, *args, answers=""):
        r = subprocess.run(
            [sys.executable, str(ROOT / "onboarding.py"), *args],
            capture_output=True,
            text=True,
            input=answers,
            timeout=30,
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def test_essential_no_changes(self):
        out = self.cli(
            "install", "--profile", "essential", "--client", "local", answers="n\n"
        )
        self.assertIn("Smoke passed", out)
        self.assertIn("21/21", out)
        self.assertIn("Queue", out)
        self.assertFalse((self.home / "Movies").exists())
        self.assertFalse((self.home / ".local").exists())

    def test_standalone_smoke(self):
        self.assertIn("Smoke passed", self.cli("smoke"))
        self.assertFalse((self.home / ".local").exists())

    def test_hardware(self):
        self.assertTrue(setup.Machine("arm64", 16, 8).recommended)
        for arch, ram, disk in [("arm64", 8, 10), ("arm64", 32, 3), ("x86_64", 64, 80)]:
            self.assertFalse(setup.Machine(arch, ram, disk).recommended)

    def test_full_declined(self):
        with patch.object(subprocess, "run") as run:
            setup.provision(
                "full",
                setup.Machine("arm64", 32, 100),
                lambda question: False,
                lambda: self.fail(),
            )
            run.assert_not_called()

    def test_custom_skip(self):
        out = self.cli(
            "install", "--profile", "custom", "--client", "local", answers="n\n" * 20
        )
        self.assertIn("Smoke passed", out)
        self.assertFalse((self.home / ".local").exists())

    def test_clients(self):
        for client in [
            "codex",
            "claude",
            "claude-code",
            "cursor",
            "vscode",
            "manual",
            "local",
        ]:
            self.assertIn(
                "Next step",
                self.cli(
                    "install",
                    "--profile",
                    "essential",
                    "--client",
                    client,
                    answers="n\n" * 6,
                ),
            )

    def test_full_commands_and_existing_env(self):
        calls = []

        def fake(cmd):
            calls.append(cmd)
            if cmd[:2] == ["uv", "venv"]:
                env = Path(cmd[-1])
                (env / "bin").mkdir(parents=True)
                (env / "pyvenv.cfg").touch()
                (env / "bin/python").touch(mode=0o700)

        with (
            patch.object(
                setup.shutil,
                "which",
                side_effect=lambda t: t if t in ("uv", "brew", "npm") else None,
            ),
            patch.object(setup, "run", side_effect=fake),
            patch.object(setup.shutil, "disk_usage") as usage,
        ):
            usage.return_value.free = 20 * 2**30
            setup.provision(
                "full",
                setup.Machine("arm64", 24, 20),
                lambda q: True,
                lambda: calls.append(["analysis"]),
            )
        self.assertIn(["brew", "install", "ffmpeg"], calls)
        self.assertIn(["analysis"], calls)
        self.assertTrue(
            any(
                "hyperframes@0.10.82" in cmd and "--ignore-scripts" in cmd
                for cmd in calls
            )
        )
        self.assertTrue(any("yt-dlp[default]" in cmd for cmd in calls))
        self.assertTrue(
            any("--install" in cmd and "qwen_model.py" in cmd[1] for cmd in calls)
        )

    def test_no_extra_deps_or_unsafe_env(self):
        with patch.object(setup, "run") as run:
            setup.provision(
                "essential",
                setup.Machine("arm64", 32, 100),
                lambda q: self.fail(),
                lambda: self.fail(),
            )
            with self.assertRaises(ValueError):
                setup.packages(self.home, ["dummy"])
            run.assert_not_called()

    def test_actual_queue_is_checked_without_mutating_it(self):
        q = setup.Queue()
        q.pause(True)
        q.add("film", "private text")
        reply = self.cli("doctor")
        self.assertIn("shared queue healthy", reply)
        self.assertNotIn("private text", reply)
        self.assertEqual(len(q.dashboard()["tasks"]), 1)
        self.assertTrue(q.dashboard()["paused"])

    def test_install_skips_broken_optional_dependency(self):
        def fail():
            raise subprocess.CalledProcessError(1, ["uv"])

        with (
            patch.object(
                setup.shutil,
                "which",
                side_effect=lambda tool: None if tool == "hyperframes" else "present",
            ),
            patch.object(setup, "run") as run,
        ):
            setup.provision(
                "full", setup.Machine("x86_64", 32, 100), lambda q: True, fail
            )
            self.assertTrue(
                any("hyperframes@0.10.82" in c.args[0] for c in run.call_args_list)
            )
