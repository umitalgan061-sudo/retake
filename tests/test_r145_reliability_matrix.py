"""R145: the one-command validation report lists the twelve failure cases of
the reliability programme with their guard, the test that proves it and what
this computer shows now. Nothing is simulated on the user's PC, and a case
the report cannot observe is "bilgi"/"ölçülmedi", never a pass."""
from __future__ import annotations

import json
from pathlib import Path
from unittest import mock

from tests.test_r132_full_validation import FullValidationTest
from tools import retake_full_validation as validation

ROOT = Path(__file__).resolve().parents[1]


class ReliabilityMatrixTest(FullValidationTest):
    def matrix(self, **health):
        self.net.routes[validation.doctor.ENGINE_URL + "/health"][1].update(health)
        with mock.patch.object(validation, "publish_set", return_value="a" * 64):
            report = validation.build(self.context())
        return report, {row["case"]: row for row in report["reliability"]}

    def test_twelve_cases_each_with_a_guard_and_an_existing_test(self):
        report, rows = self.matrix()
        self.assertEqual(len(report["reliability"]), 12)
        self.assertEqual(len(rows), 12)
        for row in report["reliability"]:
            self.assertTrue(row["guard"] and row["label"] and row["now"])
            self.assertIn(row["status"], {"ok", "warn", "fail", "info", "unmeasured"})
            self.assertTrue((ROOT / row["test"]).is_file(), row["test"])

    def test_live_state_drives_the_status(self):
        _, rows = self.matrix(cuda=True, busy=False, local_result_recovery=True, disk_free_mb=900, disk_min_mb=2048,
                              gpu={"measured": True, "vram_free_mb": 1200})
        self.assertEqual(rows["no-cuda"]["status"], "ok")
        self.assertEqual(rows["half-finished"]["status"], "ok")
        self.assertEqual(rows["low-disk"]["status"], "fail")
        self.assertEqual(rows["gpu-oom"]["status"], "warn")
        self.assertEqual(rows["version-mismatch"]["status"], "ok")
        self.assertEqual(rows["hosting-quota"]["status"], "ok")
        self.assertEqual(rows["concurrent"]["now"], "motor boşta")

    def test_unobservable_cases_never_pass(self):
        self.net.routes.clear()
        with mock.patch.object(validation, "publish_set", return_value="a" * 64):
            report = validation.build(self.context())
        rows = {row["case"]: row for row in report["reliability"]}
        self.assertEqual(rows["no-cuda"]["status"], "unmeasured")
        self.assertEqual(rows["engine-crash"]["status"], "fail")
        self.assertEqual(rows["low-disk"]["status"], "unmeasured")
        for key in ("browser-refresh", "offline"):
            self.assertEqual(rows[key]["status"], "info")
            self.assertIn("denenmez", rows[key]["now"])
        self.assertNotIn("ok", {rows[key]["status"] for key in ("gpu-oom", "engine-crash", "browser-refresh", "offline")})

    def test_failed_update_and_rollback_are_reported(self):
        (self.home / ".retake" / "auto-update.json").write_text(json.dumps(
            {"enabled": True, "last_result": "rollback-failed", "checked_at": 1900.0}), encoding="utf-8")
        report, rows = self.matrix()
        self.assertEqual(rows["failed-update"]["status"], "fail")
        text = validation.render_text(report)
        self.assertIn("[Güvenilirlik (12 durum; koruma ve bu bilgisayardaki durum)]", text)
        self.assertIn("SORUN Güncelleme başarısızsa: son karar: rollback-failed", text)
        self.assertNotIn(str(self.home), text)


# Run only the R145 tests here; the inherited R132 tests run in their own module.
for _name in [name for name in dir(FullValidationTest) if name.startswith("test_")]:
    if not hasattr(ReliabilityMatrixTest, _name) or getattr(ReliabilityMatrixTest, _name) is getattr(FullValidationTest, _name):
        setattr(ReliabilityMatrixTest, _name, None)
del FullValidationTest
