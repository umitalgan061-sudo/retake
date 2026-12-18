"""R133: the learned Ultra order keeps independent test jobs apart from the
jobs it learns from, reports whether they support it, and can be reset with
a backup instead of a deletion."""
import json
from pathlib import Path
import tempfile
import unittest

from tools import ultra_calibration as uc
from tools import retake_full_validation as validation

ROOT = Path(__file__).resolve().parents[1]


def measured(value):
    return {"X-Retake-Detail-Score": str(value), "X-Retake-Similarity": str(value),
            "X-Retake-Naturalness": str(value * 100), "X-Retake-Detail-Gate": "passed"}


class HoldoutTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "c.json"
        self.store = uc.CalibrationStore(self.path, signature="s")

    def tearDown(self):
        self.tmp.cleanup()

    def test_every_fifth_job_is_held_out_and_never_learned(self):
        for _ in range(4):
            self.store.record("bank", [(0, measured(.9)), (1, measured(.6))])
        before = self.store.summary("bank")["banks"]["bank"]["variants"]
        # The fifth job says the opposite; it must not change what was learned.
        self.store.record("bank", [(0, measured(.5)), (1, measured(.95))])
        after = self.store.summary("bank")["banks"]["bank"]
        self.assertEqual(after["variants"], before)
        self.assertEqual((after["jobs"], after["holdout"]["jobs"], after["holdout"]["pairs"], after["holdout"]["agree"]),
                         (4, 1, 1, 0))
        self.assertEqual(self.store.holdout("bank")["status"], "insufficient")

    def test_status_needs_enough_pairs_and_beats_chance(self):
        self.assertEqual(uc.holdout_status({"jobs": 3, "pairs": 9, "agree": 9})["status"], "insufficient")
        self.assertEqual(uc.holdout_status({"jobs": 4, "pairs": 10, "agree": 6})["status"], "supported")
        self.assertEqual(uc.holdout_status({"jobs": 4, "pairs": 10, "agree": 5})["status"], "unproven")
        self.assertEqual(uc.holdout_status({"pairs": 2, "agree": 7})["agree"], 2)  # corrupt counts are bounded
        self.assertEqual(uc.holdout_header(None), "v1;jobs=0;pairs=0;agreement=none;status=insufficient")
        self.assertEqual(uc.holdout_header({"jobs": 2, "pairs": 12, "agree": 9}),
                         "v1;jobs=2;pairs=12;agreement=0.750;status=supported")

    def test_held_out_job_agreeing_with_learning_counts_ties_ignored(self):
        for _ in range(4):
            self.store.record("bank", [(0, measured(.9)), (1, measured(.6)), (2, measured(.7))])
        self.store.record("bank", [(0, measured(.8)), (1, measured(.5)), (2, measured(.501))])
        h = self.store.holdout("bank")
        self.assertEqual((h["pairs"], h["agree"]), (2, 2))  # 1 vs 2 is a tie and is skipped

    def test_reset_keeps_a_dated_backup(self):
        self.store.record("bank", [(0, measured(.9))])
        stamps = iter([100.0, 200.0, 300.0, 400.0, 500.0])
        self.assertEqual(self.store.reset(clock=lambda: next(stamps)), "backed-up")
        self.assertFalse(self.path.exists())
        self.assertEqual(self.store.summary()["banks"], {})
        backups = list(self.path.parent.glob("c.*.bak"))
        self.assertEqual(len(backups), 1)
        self.assertIn("bank", json.loads(backups[0].read_text())["banks"])
        self.assertEqual(self.store.reset(), "empty")
        for _ in range(4):
            self.store.record("bank", [(0, measured(.9))])
            self.store.reset(clock=lambda: next(stamps))
        self.assertEqual(len(list(self.path.parent.glob("c.*.bak"))), uc.MAX_BACKUPS)


class ValidationReportTest(unittest.TestCase):
    def test_report_section_and_reset_messages(self):
        state = {"status": "measured", "enabled": True, "people": [
            {"jobs": 12, "self_tests": 2, "variants": 5, "holdout_jobs": 3, "holdout_pairs": 14,
             "agreement": .5, "holdout_status": "unproven"}]}
        text = "\n".join(validation.calibration_lines(state))
        self.assertIn("Kişi 1: öğrenme 12 iş (2 öz test), 5 varyasyon ölçüldü; bağımsız test 3 iş, 14 karşılaştırma, uyum 0,50 → kanıtlanmadı.", text)
        self.assertIn("-KalibrasyonuSifirla", text)
        self.assertIn("Ölçülmedi", "\n".join(validation.calibration_lines({"status": "unmeasured"})))

        class Ctx:
            retake_dir = Path("/nonexistent")
            def __init__(self, status, body):
                self.calls = []
                self.status, self.body = status, body
            def opener(self, url, **kw):
                self.calls.append((url, kw))
                return self.status, {}, self.body
        ctx = Ctx(200, b'{"ok": true, "result": "backed-up"}')
        self.assertIn("yedek", validation.reset_calibration(ctx))
        url, kw = ctx.calls[0]
        self.assertEqual((url, kw["method"], kw["headers"]["Origin"]), (validation.ENGINE + "/api/calibration/reset", "POST", validation.ORIGIN))
        self.assertIn("işliyor", validation.reset_calibration(Ctx(409, b'{"ok": false}')))
        state = validation.calibration_state(Ctx(200, json.dumps({"enabled": True, "banks": {"abc": {
            "jobs": 4, "self_tests": 0, "variants": {"0": {}}, "holdout": {"jobs": 1, "pairs": 1, "agreement": 0.0,
                                                                         "status": "insufficient"}}}}).encode()))
        self.assertEqual(state["people"][0]["holdout_jobs"], 1)
        self.assertNotIn("abc", json.dumps(state))


class WiringTest(unittest.TestCase):
    def test_engine_reports_holdout_and_resets_only_when_idle(self):
        src = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertIn('"X-Retake-Calibration-Holdout": holdout_text', src)
        self.assertIn("X-Retake-Calibration-Holdout, ", src)
        reset = src[src.index("def _reset_calibration"):src.index("def do_POST")]
        self.assertIn("INFERENCE_LOCK.acquire(blocking=False)", reset)
        self.assertIn("store.reset()", reset)
        post = src[src.index("def do_POST"):]
        self.assertLess(post.index("self._paired()"), post.index('"/api/calibration/reset"'))


if __name__ == "__main__":
    unittest.main()
