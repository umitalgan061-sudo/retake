"""R116: a lab run pins the engine revision; auto-update waits; a changed engine stops the run."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from tools import benchmark_catalog as bc
from tools import retake_auto_update as auto
from tools import retake_benchmark as rb
from tools import retake_doctor as doctor
from tests.test_auto_update import FakeRepo, github
from tests.test_r105_benchmark_lab import PNG, Args, multipart

REV_A = "portrait-quality-20261216-r117"
REV_B = "portrait-quality-20261216-r118"


class HoldTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_hold_is_private_fresh_and_owned(self):
        self.assertTrue(bc.write_hold(self.root, "20261218-090000", REV_A, clock=lambda: 1000.0))
        data = json.loads((self.root / bc.HOLD_NAME).read_text(encoding="utf-8"))
        self.assertEqual(set(data), {"run_id", "beat", "revision"})
        self.assertEqual(bc.read_hold(self.root, clock=lambda: 1000.0 + 60)["revision"], REV_A)
        self.assertIsNone(bc.read_hold(self.root, clock=lambda: 1000.0 + bc.HOLD_STALE_SECONDS + 1))
        bc.clear_hold(self.root, "another-run")
        self.assertTrue((self.root / bc.HOLD_NAME).exists())
        bc.clear_hold(self.root, "20261218-090000")
        self.assertFalse((self.root / bc.HOLD_NAME).exists())
        self.assertEqual(list(self.root.glob("*.tmp")), [])
        self.assertTrue(bc.write_hold(self.root, "x", "../not-a-revision"))
        self.assertIsNone(json.loads((self.root / bc.HOLD_NAME).read_text())["revision"])

    def test_auto_update_uses_the_same_file_and_staleness(self):
        self.assertEqual(auto.BENCHMARK_HOLD, ("benchmark", bc.HOLD_NAME))
        self.assertEqual(auto.BENCHMARK_HOLD_STALE_SECONDS, bc.HOLD_STALE_SECONDS)
        bc.write_hold(self.root, "r", REV_A, clock=lambda: 500.0)
        hold = self.root / bc.HOLD_NAME
        self.assertTrue(auto.benchmark_running(hold, lambda: 600.0))
        self.assertFalse(auto.benchmark_running(hold, lambda: 500.0 + bc.HOLD_STALE_SECONDS + 1))
        hold.write_text("[1, 2]", encoding="utf-8")
        self.assertFalse(auto.benchmark_running(hold, lambda: 600.0))
        self.assertFalse(auto.benchmark_running(self.root / "missing.json", lambda: 600.0))
        self.assertIn("benchmark-running", auto.DECISIONS)
        self.assertEqual(doctor.AUTO_UPDATE_TEXT["benchmark-running"][0], "info")


class AutoUpdateHoldTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.state = self.root / "auto-update.json"

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, repo, fetch):
        updates = []
        result = auto.check_once(self.root, git=auto.Git(self.root, repo.run), fetch=fetch,
                                 update=lambda *a: updates.append(a) or 0, sleep=lambda _s: None,
                                 clock=lambda: 1000.0, state_file=self.state)
        return result, updates

    def test_a_fresh_hold_defers_the_install(self):
        bc.write_hold(self.root / "benchmark", "20261218-090000", REV_A, clock=lambda: 990.0)
        result, updates = self.check(FakeRepo(self.root), github())
        self.assertEqual((result["result"], updates), ("benchmark-running", []))

    def test_a_stale_hold_never_blocks(self):
        bc.write_hold(self.root / "benchmark", "20261218-090000", REV_A, clock=lambda: 1000.0 - bc.HOLD_STALE_SECONDS - 5)
        result, updates = self.check(FakeRepo(self.root), github())
        self.assertNotEqual(result["result"], "benchmark-running")
        self.assertTrue(updates)


class Engine:
    def __init__(self, revisions):
        self.revisions, self.posts, self.health_calls = list(revisions), [], 0

    def __call__(self, path, token, body=None, content_type=None, extra=None, timeout=60):
        if path == "/health":
            revision = self.revisions[min(self.health_calls, len(self.revisions) - 1)]
            self.health_calls += 1
            return 200, {}, json.dumps({"ok": True, "busy": False, "quality_revision": revision}).encode()
        if path == "/api/face-swap":
            self.posts.append(body)
            return 202, {}, json.dumps({"ok": True, "job_id": "job12345678"}).encode()
        if path == "/api/jobs/job12345678":
            return 200, {}, json.dumps({"status": "done"}).encode()
        if path == "/api/jobs/job12345678/result":
            return 200, {"X-Retake-Quality-Revision": REV_A, "X-Retake-Similarity": "0.7000"}, PNG
        raise AssertionError(path)


class RunnerPinTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        body, ctype = multipart({"benchmarkCase": "kar", "qualityDepth": "max"})
        for slug in ("kar", "gece", "kafe"):
            bc.save_case(slug, body, ctype, revision=None, depth="max", root=self.root)
        self.out = []
        self.clock = iter(range(0, 10 ** 6, 7))

    def tearDown(self):
        self.tmp.cleanup()

    def go(self, engine, **kw):
        with mock.patch.object(rb, "read_token", return_value=""):
            return rb.run(Args(**kw), request=engine, clock=lambda: next(self.clock), sleep=lambda s: None,
                          root=self.root, say=self.out.append, shell_fetch=lambda url: "", memory=lambda: 20000.0)

    def test_an_engine_update_mid_run_stops_the_run(self):
        # start health, then one health per scenario gate: A, A, B
        engine = Engine([REV_A, REV_A, REV_B])
        self.assertEqual(self.go(engine), 0)
        self.assertEqual(len(engine.posts), 1)
        run_dir = next((self.root / "runs").iterdir())
        rows = [json.loads(line) for line in (run_dir / "results.jsonl").read_text().splitlines()]
        self.assertEqual([(r["case"], r["status"]) for r in rows], [("kar", "done"), ("gece", "version-changed")])
        text = "\n".join(self.out)
        self.assertIn("sabitlendi: r117", text)
        self.assertIn("şimdi r118", text)
        self.assertIn("motor sürümü değişti", (run_dir / "rapor.txt").read_text(encoding="utf-8"))
        self.assertFalse((self.root / bc.HOLD_NAME).exists())

    def test_hold_is_held_during_the_run_and_cleared_after(self):
        seen = []

        def engine(path, token, *a, **k):
            if path == "/api/face-swap":
                seen.append(bc.read_hold(self.root))
            return Engine([REV_A])(path, token, *a, **k)
        self.assertEqual(self.go(engine, senaryo="kar"), 0)
        self.assertEqual(seen[0]["revision"], REV_A)
        self.assertFalse((self.root / bc.HOLD_NAME).exists())

    def test_resume_on_a_new_engine_does_not_mix_results(self):
        self.assertEqual(self.go(Engine([REV_A]), senaryo="kar,gece"), 0)
        run_id = next((self.root / "runs").iterdir()).name
        rows = (self.root / "runs" / run_id / "results.jsonl").read_text().splitlines()
        (self.root / "runs" / run_id / "results.jsonl").write_text(rows[0] + "\n")
        engine = Engine([REV_B])
        self.assertEqual(self.go(engine, devam=run_id), 0)
        self.assertEqual(engine.posts, [])
        self.assertIn("şimdi r118", "\n".join(self.out))

    def test_cancel_clears_the_hold(self):
        class Interrupting(Engine):
            def __call__(self, path, *a, **k):
                if path == "/api/face-swap":
                    raise KeyboardInterrupt
                return super().__call__(path, *a, **k)
        self.assertEqual(self.go(Interrupting([REV_A])), 130)
        self.assertFalse((self.root / bc.HOLD_NAME).exists())

    def test_unknown_engine_revision_is_reported_not_pinned(self):
        self.assertEqual(self.go(Engine([None]), senaryo="kar"), 0)
        self.assertIn("sürüm sabitlenemedi", "\n".join(self.out))


if __name__ == "__main__":
    unittest.main()
