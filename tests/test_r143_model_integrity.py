"""R143: one background CRC pass over the FaceFusion models after start-up,
only while no job runs. It reports names and counts; it never deletes,
moves or downloads a model, and a failure never blocks the engine."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools import facefusion_local_server as srv
from tools import model_integrity as mi
from tools import retake_full_validation as validation


class ModelIntegrityTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.models = Path(self.temp.name) / ".assets" / "models"
        self.models.mkdir(parents=True)
        for name, data in (("good", b"abc"), ("bad", b"xyz"), ("nohash", b"q")):
            (self.models / f"{name}.onnx").write_bytes(data)
        (self.models / "good.hash").write_text(mi.crc32_file(self.models / "good.onnx"))
        (self.models / "bad.hash").write_text("00000000")

    def tearDown(self):
        self.temp.cleanup()

    def test_validation_tool_uses_the_shared_check(self):
        self.assertEqual(validation.model_integrity.__code__.co_filename, mi.model_integrity.__code__.co_filename)
        report = mi.model_integrity(self.models)
        self.assertEqual(report["status"], "fail")
        self.assertEqual(report["mismatched"], ["bad"])
        self.assertEqual(report["unhashed"], ["nohash"])

    def test_public_summary_has_names_and_counts_only(self):
        summary = mi.public_summary(mi.model_integrity(self.models), 1_700_000_000.4)
        self.assertEqual(summary, {"status": "fail", "total": 3, "verified": 1, "unhashed": 1,
                                   "mismatched": ["bad"], "unreadable": [], "checked_at": 1_700_000_000})
        self.assertNotIn(self.temp.name, repr(summary))
        self.assertEqual(mi.public_summary(None), {"status": "pending"})

    def test_background_check_reports_and_never_touches_files(self):
        before = sorted(p.name for p in self.models.iterdir())
        check = mi.BackgroundModelCheck(self.models, clock=lambda: 5.0)
        self.assertEqual(check.summary(), {"status": "pending"})
        self.assertEqual(check.run()["status"], "fail")
        self.assertEqual(check.summary()["mismatched"], ["bad"])
        self.assertEqual(sorted(p.name for p in self.models.iterdir()), before)

        def explode(path):
            raise RuntimeError("boom")
        broken = mi.BackgroundModelCheck(self.models, hasher=explode)
        self.assertEqual(broken.run()["status"], "unmeasured")

    def test_engine_waits_for_start_up_and_idle_then_checks_once(self):
        server = SimpleNamespace(facefusion_dir=self.temp.name)
        slept = []
        self.assertTrue(srv.INFERENCE_LOCK.acquire(blocking=False))

        def fake_sleep(seconds):
            slept.append(seconds)
            if len(slept) == 2:
                srv.INFERENCE_LOCK.release()  # the job ends while the check waits
        with patch.dict("os.environ", {"RETAKE_MODEL_INTEGRITY": ""}):
            thread = srv.start_model_integrity_check(server, sleep=fake_sleep)
        thread.join(5)
        self.assertEqual(slept[0], srv.MODEL_CHECK_DELAY_SECONDS)
        self.assertIn(srv.MODEL_CHECK_RETRY_SECONDS, slept[1:])
        self.assertEqual(srv.model_integrity_summary(server)["mismatched"], ["bad"])

    def test_engine_check_can_be_turned_off_and_health_carries_it(self):
        server = SimpleNamespace(facefusion_dir=self.temp.name)
        with patch.dict("os.environ", {"RETAKE_MODEL_INTEGRITY": "0"}):
            self.assertIsNone(srv.start_model_integrity_check(server, sleep=lambda s: None))
        self.assertEqual(srv.model_integrity_summary(server), {"status": "off"})
        self.assertEqual(srv.model_integrity_summary(SimpleNamespace()), {"status": "off"})
        source = Path(srv.__file__).read_text(encoding="utf-8")
        self.assertIn('"model_integrity": model_integrity_summary(self.server),', source)
        self.assertIn("start_model_integrity_check(server)", source)
        module = Path(mi.__file__).read_text(encoding="utf-8")
        for forbidden in ("unlink", "remove(", "rmtree", "urlopen", "requests", "rename("):
            self.assertNotIn(forbidden, module)


if __name__ == "__main__":
    unittest.main()
