"""R34 verified auto-update: every guard, without git, network or PowerShell."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools import retake_auto_update as auto

OLD = "a" * 40
NEW = "b" * 40
REVISION_OLD = 'QUALITY_PIPELINE_REVISION = "portrait-quality-20261209-r33"\n'
REVISION_NEW = 'QUALITY_PIPELINE_REVISION = "portrait-quality-20261209-r34"\n'


class FakeRepo:
    """Answers the git commands check_once issues; update() moves HEAD."""

    def __init__(self, root, branch="main", dirty="", head=OLD, remote=NEW,
                 ancestor=True, fetch_ok=True, origin="https://github.com/owner/retake"):
        self.root, self.branch, self.dirty = root, branch, dirty
        self.head, self.remote, self.ancestor = head, remote, ancestor
        self.fetch_ok, self.origin = fetch_ok, origin
        self.calls = []
        self.write_revision(REVISION_OLD)

    def write_revision(self, line):
        tools = Path(self.root) / "tools"
        tools.mkdir(exist_ok=True)
        (tools / "facefusion_local_server.py").write_text(line, encoding="utf-8")

    def run(self, command, **kwargs):
        args = command[1:]
        self.calls.append(args)
        answers = {
            ("rev-parse", "--abbrev-ref", "HEAD"): self.branch,
            ("status", "--porcelain", "--untracked-files=no"): self.dirty,
            ("remote", "get-url", "origin"): self.origin,
            ("rev-parse", "HEAD"): self.head,
            ("rev-parse", "FETCH_HEAD"): self.remote,
        }
        if args[:1] == ["fetch"]:
            return SimpleNamespace(returncode=0 if self.fetch_ok else 1, stdout="")
        if args[:2] == ["merge-base", "--is-ancestor"]:
            return SimpleNamespace(returncode=0 if self.ancestor else 1, stdout="")
        return SimpleNamespace(returncode=0, stdout=answers.get(tuple(args), ""))


def github(conclusion="success", status="completed", sha=NEW, engine=None):
    engine = {"ok": True, "busy": False, "background_mode": True,
              "quality_revision": "portrait-quality-20261209-r33"} if engine is None else engine
    calls = []

    def fetch(url, headers=None, timeout=15):
        calls.append(url)
        if url.startswith("https://api.github.com/"):
            return {"workflow_runs": [{"head_sha": sha, "status": status, "conclusion": conclusion,
                                       "created_at": "2026-12-09T10:00:00Z"}]}
        if url == auto.HEALTH_URL:
            if isinstance(engine, Exception):
                raise engine
            return dict(engine)
        raise AssertionError(url)
    fetch.calls = calls
    fetch.engine = engine
    return fetch


class AutoUpdateTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.state = self.root / "state.json"

    def check(self, repo, fetch, update=None, publish_web=False):
        updates = []

        def default_update(*args):
            updates.append(args)
            return 0
        result = auto.check_once(self.root, publish_web=publish_web, git=auto.Git(self.root, repo.run),
                                 fetch=fetch, update=update or default_update,
                                 sleep=lambda _s: None, clock=lambda: 1000.0, state_file=self.state)
        return result, updates

    def test_guards_never_call_the_update_script(self):
        cases = [
            (dict(branch="feature"), github(), "not-main"),
            (dict(dirty=" M tools/x.py"), github(), "dirty-worktree"),
            (dict(fetch_ok=False), github(), "fetch-failed"),
            (dict(remote=OLD), github(), "up-to-date"),
            (dict(ancestor=False), github(), "not-fast-forward"),
            (dict(), github(status="in_progress", conclusion=None), "ci-pending"),
            (dict(), github(conclusion="failure"), "ci-failed"),
            (dict(), github(sha="c" * 40), "ci-pending"),
            (dict(), github(engine={"ok": True, "busy": True, "background_mode": True}), "busy"),
            (dict(), github(engine={"ok": True, "busy": False, "background_mode": False}), "manual-engine"),
            (dict(), github(engine=OSError("offline")), "engine-offline"),
            (dict(origin="https://example.com/owner/retake"), github(), "error"),
        ]
        for options, fetch, expected in cases:
            with self.subTest(expected=expected, options=options):
                self.state.unlink(missing_ok=True)
                result, updates = self.check(FakeRepo(self.root, **options), fetch)
                self.assertEqual(result["result"], expected)
                self.assertEqual(updates, [])

    def test_network_failure_is_unknown_not_success(self):
        def fetch(url, headers=None, timeout=15):
            raise OSError("proxy")
        result, updates = self.check(FakeRepo(self.root), fetch)
        self.assertEqual(result["result"], "ci-unknown")
        self.assertEqual(updates, [])

    def test_verified_commit_is_installed_with_the_exact_sha(self):
        repo = FakeRepo(self.root)
        fetch = github()

        def update(*args):
            self.assertEqual(args, ("-TargetCommit", NEW, "-SkipDeploy"))
            repo.head = NEW
            repo.write_revision(REVISION_NEW)
            fetch.engine["quality_revision"] = "portrait-quality-20261209-r34"
            return 0
        result, _ = self.check(repo, fetch, update)
        self.assertEqual(result["result"], "updated")
        state = json.loads(self.state.read_text())
        self.assertEqual(state["installed"], NEW)
        self.assertEqual(state["previous"], OLD)
        summary = auto.public_summary(state)
        self.assertEqual(summary, {"enabled": True, "last_result": "updated", "checked_at": 1000,
                                   "installed": NEW[:12], "rolled_back": 0})

    def test_refusal_before_any_change_is_deferred_not_blamed(self):
        repo = FakeRepo(self.root)
        result, _ = self.check(repo, github(), update=lambda *args: 1)
        self.assertEqual(result["result"], "deferred")
        self.assertNotIn("bad", json.loads(self.state.read_text()))

    def test_unverified_engine_is_rolled_back_and_the_sha_is_never_retried(self):
        repo = FakeRepo(self.root)
        fetch = github()
        calls = []

        def update(*args):
            calls.append(args)
            if args[0] == "-TargetCommit":
                repo.head = NEW
                repo.write_revision(REVISION_NEW)   # engine keeps reporting r33
                return 1
            self.assertEqual(args, ("-RollbackTo", OLD, "-SkipDeploy"))
            repo.head = OLD
            repo.write_revision(REVISION_OLD)
            return 0
        result, _ = self.check(repo, fetch, update)
        self.assertEqual(result["result"], "rolled-back")
        self.assertEqual(len(calls), 2)
        state = json.loads(self.state.read_text())
        self.assertEqual(state["bad"], [NEW])
        self.assertEqual(state["installed"], OLD)
        again, updates = self.check(FakeRepo(self.root), github())
        self.assertEqual(again["result"], "known-bad")
        self.assertEqual(updates, [])

    def test_failed_rollback_is_reported(self):
        repo = FakeRepo(self.root)

        def update(*args):
            if args[0] == "-TargetCommit":
                repo.head = NEW
                return 1
            return 1   # rollback refused: HEAD stays on NEW
        result, _ = self.check(repo, github(engine={"ok": False, "busy": False, "background_mode": True}), update)
        self.assertEqual(result["result"], "rollback-failed")

    def test_web_publish_failure_keeps_the_verified_engine(self):
        repo = FakeRepo(self.root)
        fetch = github()

        def update(*args):
            self.assertEqual(args, ("-TargetCommit", NEW))
            repo.head = NEW
            repo.write_revision(REVISION_NEW)
            fetch.engine["quality_revision"] = "portrait-quality-20261209-r34"
            return 1   # engine verified, Firebase publish failed afterwards
        result, _ = self.check(repo, fetch, update, publish_web=True)
        self.assertEqual(result["result"], "updated-web-failed")
        self.assertNotIn("bad", json.loads(self.state.read_text()))

    def test_state_and_history_hold_no_paths_or_tokens(self):
        repo = FakeRepo(self.root)
        for _ in range(30):
            self.check(repo, github(engine={"ok": True, "busy": True, "background_mode": True}))
        state = json.loads(self.state.read_text())
        self.assertEqual(len(state["history"]), 1, "repeated busy checks collapse")
        text = self.state.read_text()
        self.assertNotIn(str(self.root), text)
        self.assertNotIn("Token", text)

    def test_lock_is_exclusive_and_stale_lock_is_replaced(self):
        path = self.root / "auto-update.lock"
        with auto.Lock(path, clock=lambda: 100.0) as first:
            self.assertTrue(first.held)
            with auto.Lock(path, clock=lambda: 200.0) as second:
                self.assertFalse(second.held)
        self.assertFalse(path.exists())
        path.write_text("0")
        with auto.Lock(path, clock=lambda: auto.LOCK_STALE_SECONDS + 10.0) as late:
            self.assertTrue(late.held)

    def test_remote_parser_accepts_only_github(self):
        self.assertEqual(auto.REMOTE.match("https://github.com/o/retake.git").groups(), ("o", "retake"))
        self.assertEqual(auto.REMOTE.match("git@github.com:o/retake").groups(), ("o", "retake"))
        self.assertIsNone(auto.REMOTE.match("https://github.com.evil/o/retake"))


if __name__ == "__main__":
    unittest.main()
