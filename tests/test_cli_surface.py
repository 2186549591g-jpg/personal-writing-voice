from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path


CLI = Path(__file__).resolve().parents[1] / "scripts" / "pwv.py"
COMMANDS = [
    "init-author", "new-style", "list-styles", "intake", "prepare-task",
    "research-plan", "add-task-influence", "migrate-influence", "draft-preflight",
    "draft-brief", "add-material", "check-materials", "check-draft", "evaluate-draft",
    "pack-context", "add-feedback", "distill-feedback", "learn-feedback",
    "promote-rule", "retire-rule", "migrate-rules", "rule-import", "prepare-gate",
    "verify-gate", "compare-revision", "audit-rules", "compact-rules", "gate-report",
    "profile-diff", "reader-sim-template", "add-research-note", "audit-privacy",
    "export-public", "release-check", "validate-library", "migrate-profile",
]


class CliSurfaceTests(unittest.TestCase):
    def test_every_command_has_working_help(self) -> None:
        for command in COMMANDS:
            with self.subTest(command=command):
                result = subprocess.run(
                    [sys.executable, str(CLI), command, "--help"],
                    text=True,
                    encoding="utf-8",
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(0, result.returncode, result.stderr)
                self.assertIn("usage:", result.stdout)

    def test_unknown_command_fails(self) -> None:
        result = subprocess.run(
            [sys.executable, str(CLI), "not-a-command"],
            text=True,
            encoding="utf-8",
            capture_output=True,
            check=False,
        )
        self.assertNotEqual(0, result.returncode)


if __name__ == "__main__":
    unittest.main()
