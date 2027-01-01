"""Exercise the installed entry points without customer media or model downloads."""

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CriticReleaseTest(unittest.TestCase):
    def test_launcher_and_director_agree_on_review_options(self):
        version = subprocess.check_output([ROOT / "cinegabai", "--version"], text=True)
        self.assertIn(f"**v{version.split()[-1]}**", (ROOT / "README.md").read_text())
        for cmd, option in (("critic", "--color-source"), ("verdict", "file")):
            help_text = subprocess.check_output(
                [sys.executable, "cinegabai.py", "sample", cmd, "--help"],
                cwd=ROOT, text=True,
            )
            self.assertIn(option, help_text)
        self.assertIn("--color-source", (ROOT / "agent.md").read_text())

    def test_reviewer_contract(self):
        guide = (ROOT / "docs/av-review.md").read_text()
        skill = (ROOT / "skills/cinematic-critic/SKILL.md").read_text()
        for field in ("intent_confidence", "skin_review", "source_color"):
            self.assertIn(field, guide)
            self.assertIn(field, skill)
        self.assertIn("independent-audiovisual-critic", skill)
        self.assertIn("--color-source", (ROOT / "docs/setup.md").read_text())
