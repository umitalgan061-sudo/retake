"""R61 auto-update reliability: green-ancestor fallback and waiting out a busy engine."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools import retake_auto_update as auto
from tests.test_auto_update import OLD, NEW, REVISION_NEW, FakeRepo

MID = "c" * 40   # an earlier main commit between OLD and NEW
EARLY = "d" * 40


class ListingRepo(FakeRepo):
    """FakeRepo that also answers `git rev-list --first-parent` and per-commit ancestry."""

    def __init__(self, root, listed=(NEW, MID, EARLY), not_ancestor_of=(), **kwargs):
        super().__init__(root, **kwargs)
        self.listed, self.not_ancestor_of = list(listed), set(not_ancestor_of)

    def run(self, command, **kwargs):
        args = command[1:]
        if args[:2] == ["rev-list", "--first-parent"]:
            self.calls.append(args)
            return SimpleNamespace(returncode=0, stdout="\n".join(self.listed))
        if args[:2] == ["merge-base", "--is-ancestor"] and args[3] in self.not_ancestor_of:
            self.calls.append(args)
            return SimpleNamespace(returncode=1, stdout="")
        return super().run(command, **kwargs)


def github_per_commit(ci, engines=None):
    """ci maps sha -> (status, conclusion); engines is a list of /health answers in order."""
    engines = list(engines or [{"ok": True, "busy": False, "background_mode": True,
                                "quality_revision": "portrait-quality-20261209-r33"}])
    asked = []

    def fetch(url, headers=None, timeout=15):
        if url.startswith("https://api.github.com/"):
            sha = url.split("head_sha=")[1].split("&")[0]
            asked.append(sha)
            if sha not in ci:
                return {"workflow_runs": []}
            status, conclusion = ci[sha]
            return {"workflow_runs": [{"head_sha": sha, "status": status, "conclusion": conclusion,
                                       "created_at": "2026-12-16T10:00:00Z"}]}
        if url == auto.HEALTH_URL:
            value = engines.pop(0) if len(engines) > 1 else engines[0]
            if isinstance(value, Exception):
                raise value
            return dict(value)
        raise AssertionError(url)
    fetch.asked = asked
    fetch.engines = engines
    return fetch


IDLE = {"ok": True, "busy": False, "background_mode": True, "quality_revision": "portrait-quality-20261209-r33"}
BUSY = dict(IDLE, busy=True)


class R61Test(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.state = self.root / "state.json"
        self.sleeps = []

    def check(self, repo, fetch, update=None):
        updates = []

        def default_update(*args):
            updates.append(args)
            target = args[1]
            repo.head = target
            repo.write_revision(REVISION_NEW)
            fetch.engines[-1] = dict(fetch.engines[-1], quality_revision="portrait-quality-20261209-r34")
            return 0
        result = auto.check_once(self.root, git=auto.Git(self.root, repo.run), fetch=fetch,
                                 update=update or default_update, sleep=self.sleeps.append,
                                 clock=lambda: 1000.0, state_file=self.state)
        return result, updates

    def test_pending_newest_installs_newest_green_ancestor(self):
        fetch = github_per_commit({NEW: ("in_progress", None), MID: ("completed", "success"),
                                   EARLY: ("completed", "success")})
        result, updates = self.check(ListingRepo(self.root), fetch)
        self.assertEqual(result["result"], "updated")
        self.assertEqual(updates, [("-TargetCommit", MID, "-SkipDeploy")])
        self.assertEqual(fetch.asked, [NEW, MID], "stops at the first green commit, newest first")
        last = json.loads(self.state.read_text())["history"][-1]
        self.assertTrue(last.get("fallback"))
        self.assertEqual(last.get("newest"), NEW[:12])

    def test_failed_newest_also_falls_back_but_skips_known_bad(self):
        self.state.write_text(json.dumps({"bad": [MID]}))
        fetch = github_per_commit({NEW: ("completed", "failure"), MID: ("completed", "success"),
                                   EARLY: ("completed", "success")})
        result, updates = self.check(ListingRepo(self.root), fetch)
        self.assertEqual(result["result"], "updated")
        self.assertEqual(updates, [("-TargetCommit", EARLY, "-SkipDeploy")])
        self.assertNotIn(MID, fetch.asked, "a commit that already failed on this PC is never asked about")

    def test_known_bad_newest_falls_back(self):
        self.state.write_text(json.dumps({"bad": [NEW]}))
        fetch = github_per_commit({MID: ("completed", "success")})
        result, updates = self.check(ListingRepo(self.root), fetch)
        self.assertEqual(result["result"], "updated")
        self.assertEqual(updates, [("-TargetCommit", MID, "-SkipDeploy")])

    def test_no_green_ancestor_keeps_the_old_decision(self):
        fetch = github_per_commit({NEW: ("in_progress", None), MID: ("completed", "failure")})
        result, updates = self.check(ListingRepo(self.root), fetch)
        self.assertEqual(result["result"], "ci-pending")
        self.assertEqual(updates, [])
        self.state.write_text(json.dumps({"bad": [NEW]}))
        result, updates = self.check(ListingRepo(self.root), github_per_commit({}))
        self.assertEqual(result["result"], "known-bad")
        self.assertEqual(updates, [])

    def test_fallback_must_still_be_a_fast_forward(self):
        fetch = github_per_commit({NEW: ("in_progress", None), MID: ("completed", "success")})
        result, updates = self.check(ListingRepo(self.root, not_ancestor_of={MID}), fetch)
        self.assertEqual(result["result"], "not-fast-forward")
        self.assertEqual(updates, [])

    def test_green_newest_never_lists_older_commits(self):
        repo = ListingRepo(self.root)
        fetch = github_per_commit({NEW: ("completed", "success")})
        result, updates = self.check(repo, fetch)
        self.assertEqual(result["result"], "updated")
        self.assertEqual(updates, [("-TargetCommit", NEW, "-SkipDeploy")])
        self.assertFalse(any(call[:1] == ["rev-list"] for call in repo.calls))

    def test_busy_engine_is_waited_for_then_updated(self):
        fetch = github_per_commit({NEW: ("completed", "success")}, engines=[BUSY, BUSY, BUSY, IDLE])
        result, updates = self.check(ListingRepo(self.root), fetch)
        self.assertEqual(result["result"], "updated")
        self.assertEqual(updates, [("-TargetCommit", NEW, "-SkipDeploy")])
        self.assertEqual(self.sleeps[:3], [auto.BUSY_POLL_SECONDS] * 3)
        self.assertEqual(json.loads(self.state.read_text())["history"][-1].get("waited"), 3 * auto.BUSY_POLL_SECONDS)

    def test_busy_past_the_wait_limit_gives_up_without_updating(self):
        fetch = github_per_commit({NEW: ("completed", "success")}, engines=[BUSY])
        result, updates = self.check(ListingRepo(self.root), fetch)
        self.assertEqual(result["result"], "busy")
        self.assertEqual(updates, [])
        self.assertEqual(sum(self.sleeps), auto.BUSY_WAIT_SECONDS)

    def test_engine_that_disappears_while_waiting_is_offline_not_blamed(self):
        fetch = github_per_commit({NEW: ("completed", "success")}, engines=[BUSY, OSError("gone"), IDLE])
        result, updates = self.check(ListingRepo(self.root), fetch)
        self.assertEqual(result["result"], "engine-offline")
        self.assertEqual(updates, [])
        self.assertNotIn("bad", json.loads(self.state.read_text()))

    def test_wait_fits_the_scheduled_task_limit(self):
        # Task Scheduler stops the task at 45 minutes; the update script may take 25.
        self.assertLessEqual(auto.BUSY_WAIT_SECONDS + auto.UPDATE_TIMEOUT_SECONDS, 45 * 60)


if __name__ == "__main__":
    unittest.main()
