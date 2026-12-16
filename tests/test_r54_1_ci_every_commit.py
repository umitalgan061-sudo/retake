"""R54.1: Web quality runs on every PR and every push to main.

16 Dec: main ended on docs-only commits, which had no Web quality run, so the
PC engine's auto-update reported "ci-pending" (it installs only a main commit
whose own push run succeeded) and docs-only PRs were never secret/GPS scanned.
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github/workflows/web-quality.yml").read_text(encoding="utf-8")
HOSTING = (ROOT / ".github/workflows/retake-verified-hosting.yml").read_text(encoding="utf-8")
UPDATE = (ROOT / "tools/retake_auto_update.py").read_text(encoding="utf-8")


class EveryCommitTest(unittest.TestCase):
    def trigger_block(self):
        start = WORKFLOW.index("\non:\n")
        return WORKFLOW[start:WORKFLOW.index("\nconcurrency:", start)]

    def test_no_path_filters(self):
        block = self.trigger_block()
        self.assertIn("pull_request:", block)
        self.assertIn("push:\n    branches: [main]", block)
        self.assertNotIn("paths:", block)
        self.assertNotIn("paths-ignore:", block)

    def test_auto_update_needs_the_exact_commit_run(self):
        # The reason the filter must stay off: the updater asks for this commit's own push run.
        self.assertIn("head_sha={sha}&branch=main&event=push", UPDATE)
        self.assertIn('return "pending"', UPDATE)

    def test_unchanged_publish_set_is_not_redeployed(self):
        self.assertIn("steps.live.outputs.matched == 'false'", HOSTING)
        self.assertIn("Deploy only Retake Hosting", HOSTING)
        self.assertIn("python3 tools/publish_guard.py", WORKFLOW)


if __name__ == "__main__":
    unittest.main()
