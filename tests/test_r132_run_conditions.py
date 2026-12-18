"""R132: a benchmark run records the conditions it was made under (experimental
flags, models, seeds) and an old/new comparison says when they differ."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from tools import benchmark_catalog as bc
from tools import retake_benchmark as rb
from tools import retake_full_validation as validation
from tests.test_r105_benchmark_lab import Args, FakeEngine, multipart

HEALTH = {"ok": True, "busy": False, "quality_revision": "portrait-quality-20261218-r131",
          "gaze_repair": False, "lip_repair": False, "expression_lock": False,
          "identity_models": ["hyperswap_1b_256", "C:/Users/x/evil model"], "pixel_boost": "1024x1024",
          "face_enhancer_enabled": False, "ultra_default_depth": "standard", "cuda": True,
          "self_correction_budget_s": 30.0,
          "generative": {"providers": {"local": {"model": "retake-local/flux2-klein-4b", "free": True}}}}


class ConditionEngine(FakeEngine):
    def __init__(self, health, **kw):
        super().__init__(revision=health["quality_revision"], **kw)
        self.health = health

    def __call__(self, path, token, body=None, content_type=None, extra=None, timeout=60):
        if path == "/health":
            return 200, {}, json.dumps(self.health).encode()
        return super().__call__(path, token, body, content_type, extra, timeout)


class ConditionsTest(unittest.TestCase):
    def test_conditions_keep_only_safe_names(self):
        c = bc.run_conditions(HEALTH)
        self.assertEqual(c["flags"], {"gaze_repair": False, "lip_repair": False, "expression_lock": False})
        self.assertEqual(c["identity_models"], ["hyperswap_1b_256"])  # a path-like value is dropped
        self.assertEqual((c["redraw_model"], c["pixel_boost"], c["cuda"]), ("retake-local/flux2-klein-4b", "1024x1024", True))
        self.assertNotIn("Users", json.dumps(c))
        self.assertEqual(bc.run_conditions(None)["flags"], {})

    def test_changes_name_flags_and_models(self):
        a = bc.run_conditions(HEALTH)
        b = bc.run_conditions({**HEALTH, "gaze_repair": True, "pixel_boost": "512x512"})
        self.assertEqual(bc.condition_changes(a, a), [])
        self.assertEqual(bc.condition_changes(a, b),
                         ["Deneysel bayrak gaze_repair: kapalı → açık", "piksel büyütme: 1024x1024 → 512x512"])
        self.assertIn("kayıtlı değil", bc.condition_changes(None, b)[0])
        self.assertEqual(bc.flags_line(b), "Deneysel bayraklar: açık: gaze_repair.")
        self.assertEqual(bc.flags_line(a), "Deneysel bayraklar: hepsi kapalı.")


class RunRecordsConditionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        body, ctype = multipart({"benchmarkCase": "kar", "qualityDepth": "max"})
        bc.save_case("kar", body, ctype, revision=None, depth="max", root=self.root)
        self.clock = iter(range(0, 10 ** 6, 7))

    def tearDown(self):
        self.tmp.cleanup()

    def go(self, health, **kw):
        with mock.patch.object(rb, "read_token", return_value=""):
            return rb.run(Args(**kw), request=ConditionEngine(health), clock=lambda: next(self.clock),
                          sleep=lambda s: None, root=self.root, say=lambda *_: None,
                          shell_fetch=lambda url: 'const SHELL_CACHE = "retake-shell-v127";', memory=lambda: 20000.0)

    def test_run_json_report_and_comparison(self):
        with mock.patch("time.strftime", return_value="20261218-100000"):
            self.assertEqual(self.go(HEALTH), 0)
        with mock.patch("time.strftime", return_value="20261218-110000"):
            self.assertEqual(self.go({**HEALTH, "lip_repair": True}), 0)
        info = json.loads((self.root / "runs" / "20261218-100000" / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(info["conditions"]["flags"]["lip_repair"], False)
        self.assertEqual(info["conditions"]["redraw_seeds"], [1009, 8928, 16847, 24766])
        report = (self.root / "runs" / "20261218-110000" / "rapor.txt").read_text(encoding="utf-8")
        self.assertIn("Deneysel bayraklar: açık: lip_repair.", report)
        out = io.StringIO()
        with mock.patch.object(rb, "catalog_root", return_value=self.root), redirect_stdout(out):
            self.assertEqual(rb.main(["karsilastir", "--onceki", "20261218-100000", "--yeni", "20261218-110000"]), 0)
        self.assertIn("- Deneysel bayrak lip_repair: kapalı → açık", out.getvalue())
        out = io.StringIO()
        with mock.patch.object(rb, "catalog_root", return_value=self.root), redirect_stdout(out):
            rb.main(["karsilastir", "--onceki", "20261218-100000", "--yeni", "20261218-100000"])
        self.assertIn("Koşul farkları: yok", out.getvalue())

    def test_validation_comparison_leads_with_condition_changes(self):
        cases = {"kar": {"status": "done", "identity": .7}}
        a, b = bc.run_conditions(HEALTH), bc.run_conditions({**HEALTH, "beard_repair": True})
        lines = validation.compare_runs({"benchmark": {"cases": cases, "conditions": a}},
                                        {"cases": cases, "conditions": b}, self.root)
        self.assertEqual(lines[0], "Koşul farkı: Deneysel bayrak beard_repair: kayıtlı değil → açık")
        same = validation.compare_runs({"benchmark": {"cases": cases, "conditions": a}},
                                       {"cases": cases, "conditions": a}, self.root)
        self.assertTrue(same[0].startswith("Koşullar aynı"))


if __name__ == "__main__":
    unittest.main()
