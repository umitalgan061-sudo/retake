"""R132: one-command full validation (versions per layer, GPU, model CRC32, catalog)."""
import json
import re
import tempfile
import unittest
import zlib
from collections import namedtuple
from pathlib import Path

from tests.test_retake_doctor import RELEASE, FakeNet, FakeRun, healthy_routes
from tools import benchmark_catalog as catalog
from tools import retake_doctor as doctor
from tools import retake_full_validation as validation

ROOT = Path(__file__).resolve().parents[1]
Usage = namedtuple("Usage", "total used free")
REV = "portrait-quality-20261218-r125"


class FullValidationTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "tools").mkdir()
        (self.root / "tools" / "facefusion_local_server.py").write_text(f'QUALITY_PIPELINE_REVISION = "{REV}"\n', encoding="utf-8")
        (self.root / "sw.js").write_text('const SHELL_CACHE = "retake-shell-v120";\n', encoding="utf-8")
        self.home = Path(tempfile.mkdtemp())
        retake = self.home / ".retake"
        retake.mkdir()
        self.facefusion = self.home / "FaceFusion"
        self.models = self.facefusion / ".assets" / "models"
        self.models.mkdir(parents=True)
        (retake / "background-config.json").write_text(json.dumps({"facefusion_dir": str(self.facefusion)}), encoding="utf-8")
        self.runner = FakeRun({
            "rev-parse HEAD": (0, RELEASE + "\n"),
            "rev-parse origin/main": (0, RELEASE + "\n"),
            "nvidia-smi --query-gpu=name,memory.total,memory.used,memory.free,driver_version": (0, "NVIDIA RTX A4000, 16376, 900, 15476, 572.16\n"),
            "nvidia-smi --query-gpu": (0, "NVIDIA RTX A4000, 16376, 900, 572.16, 41, 3\n"),
        })
        routes = healthy_routes(REV)
        routes[doctor.ENGINE_URL + "/health"][1].update({"scene_tone": False, "anatomy_first": False, "gaze_repair": True})
        routes[doctor.SITE_URL + "/sw.js"] = (200, b'const SHELL_CACHE = "retake-shell-v120";')
        routes[doctor.SITE_URL + "/retake-release.json"] = (200, {"version": 1, "files": 158, "publishSet": "a" * 64})
        self.net = FakeNet(routes)

    def context(self, **extra):
        values = dict(root=self.root, home=self.home, opener=self.net, run=self.runner, now=2000.0,
                      env={"USERNAME": "umit", "USERPROFILE": str(self.home)},
                      disk_usage=lambda folder: Usage(10 ** 12, 10 ** 11, 400 * 1024 ** 3),
                      package_version=lambda name: "1.0")
        values.update(extra)
        return doctor.Context(**values)

    def add_model(self, name, content, hash_value=None):
        (self.models / f"{name}.onnx").write_bytes(content)
        if hash_value is not None:
            (self.models / f"{name}.hash").write_text(hash_value, encoding="utf-8")

    def test_versions_are_read_per_layer_and_compared(self):
        from unittest import mock
        with mock.patch.object(validation, "publish_set", return_value="a" * 64):
            report = validation.build(self.context())
        versions = report["versions"]
        self.assertEqual(versions["repo_commit"], RELEASE)
        self.assertEqual(versions["github_main_commit"], RELEASE)
        self.assertEqual(versions["engine_revision"], REV)
        self.assertEqual(versions["site_publish_set"], "a" * 12)
        self.assertTrue(versions["repo_matches_github"] and versions["engine_matches_repo"]
                        and versions["site_shell_matches_repo"] and versions["site_matches_repo"])

    def test_site_publish_set_differs_and_auto_update_line(self):
        from unittest import mock
        (self.home / ".retake" / "auto-update.json").write_text(json.dumps(
            {"enabled": True, "last_result": "ci-pending", "checked_at": 2000.0 - 600}), encoding="utf-8")
        routes = self.net.routes
        routes[doctor.ENGINE_URL + "/health"][1]["quality_revision"] = "portrait-quality-20261218-r124"
        with mock.patch.object(validation, "publish_set", return_value="b" * 64):
            report = validation.build(self.context())
        self.assertFalse(report["versions"]["site_matches_repo"])
        self.assertEqual(report["auto_update"], {"enabled": True, "result": "ci-pending", "minutes_ago": 10})
        text = validation.render_text(report)
        self.assertIn("yayınlanan dosyalar depoyla aynı mı: HAYIR", text)
        self.assertIn("Otomatik güncelleme: son kontrol 10 dk önce · Yeni sürüm var", text)
        self.assertIn("bir sonraki kontrolde", text)

    def test_real_checkout_has_a_publish_fingerprint(self):
        self.assertRegex(validation.publish_set(ROOT) or "", r"^[0-9a-f]{64}$")

    def test_unreadable_layers_are_unmeasured_not_equal(self):
        self.net.routes.clear()
        report = validation.build(self.context())
        versions = report["versions"]
        self.assertIsNone(versions["engine_revision"])
        self.assertIsNone(versions["engine_matches_repo"])
        self.assertIsNone(versions["site_shell_matches_repo"])
        self.assertFalse(report["engine"]["reachable"])
        self.assertIn("Motor:       ölçülmedi (depoyla aynı mı: ölçülmedi)", validation.render_text(report))

    def test_offline_reads_no_github_or_site(self):
        report = validation.build(self.context(offline=True))
        self.assertIsNone(report["versions"]["github_main_commit"])
        self.assertIsNone(report["versions"]["site_publish_set"])
        self.assertFalse(any(call["url"].startswith(doctor.SITE_URL) for call in self.net.calls))

    def test_model_crc32_against_facefusion_hash_files(self):
        good = b"model-a" * 100
        self.add_model("hyperswap_1b_256", good, format(zlib.crc32(good), "08x"))
        self.add_model("inswapper_128", b"bytes", "deadbeef")
        self.add_model("no_hash_model", b"x")
        result = validation.model_integrity(self.models)
        self.assertEqual(result["verified"], ["hyperswap_1b_256"])
        self.assertEqual(result["mismatched"], ["inswapper_128"])
        self.assertEqual(result["unhashed"], ["no_hash_model"])
        self.assertEqual(result["status"], "fail")
        self.assertEqual(validation.model_integrity(None)["status"], "unmeasured")

    def test_unhashed_models_are_not_called_good(self):
        self.add_model("only", b"x")
        self.assertEqual(validation.model_integrity(self.models)["status"], "info")

    def test_gpu_facts_and_missing_nvidia_smi(self):
        gpu = validation.gpu_facts(self.runner)
        self.assertEqual((gpu["name"], gpu["vram_total_mib"], gpu["vram_free_mib"], gpu["status"]), ("NVIDIA RTX A4000", 16376, 15476, "ok"))
        self.assertEqual(validation.gpu_facts(FakeRun({}))["status"], "unmeasured")

    def test_catalog_lists_missing_r132_scenarios(self):
        report = validation.build(self.context())
        missing = {row["slug"] for row in report["catalog"]["missing"]}
        for slug in ("paris-gozluk", "plaj-sac", "profil", "sakalli", "kucuk-yuz", "karmasik-arka-plan"):
            self.assertIn(slug, missing)
        self.assertNotIn("diger", missing)
        self.assertTrue(any("Eksik senaryoları" in item for item in report["user_pending"]))

    def test_flags_reported_and_run_skipped_without_catalog(self):
        report = validation.build(self.context(), run_mode="hizli")
        flags = {flag["key"]: flag["on"] for flag in report["flags"]}
        self.assertEqual(flags, {"scene_tone": False, "anatomy_first": False, "gaze_repair": True})
        self.assertEqual(report["benchmark"], {"status": "not-run", "reason": "katalog boş"})

    def test_report_holds_no_paths_or_user_names(self):
        self.add_model("hyperswap_1b_256", b"m", format(zlib.crc32(b"m"), "08x"))
        report = validation.build(self.context())
        text = json.dumps(report, ensure_ascii=False) + validation.render_html(report)
        for secret in (str(self.home), str(self.root), "umit", "FaceFusion" + "/.assets"):
            self.assertNotIn(secret, text)
        self.assertIn("<pre>", validation.render_html(report))

    def test_previous_report_is_found_and_first_run_says_baseline(self):
        out = self.home / ".retake" / "validation"
        (out / "20261218-100000").mkdir(parents=True)
        (out / "20261218-100000" / "rapor.json").write_text(json.dumps({"created": "x", "versions": {"engine_revision": REV}}), encoding="utf-8")
        self.assertEqual(validation.previous_report(out)["created"], "x")
        lines = validation.compare_runs(None, {"cases": {"kar": {"status": "done"}}}, self.home)
        self.assertIn("tabanı", lines[0])

    def test_main_writes_json_and_html_under_home(self):
        code = validation.main(["--root", str(self.root), "--home", str(self.home), "--offline", "--skip-model-hash"])
        self.assertIn(code, (0, 1))
        runs = list((self.home / ".retake" / "validation").iterdir())
        self.assertEqual(len(runs), 1)
        self.assertTrue((runs[0] / "rapor.json").is_file() and (runs[0] / "rapor.html").is_file())

    def test_ready_scenarios_run_through_the_test_lab_and_compare(self):
        from unittest import mock
        import retake_benchmark as lab  # the module the validator itself imports
        root = catalog.catalog_root(self.home)
        case = root / "cases" / "kar"
        case.mkdir(parents=True)
        def fake_run(args, root=None):
            self.assertTrue(args.goruntu_kaydetme)
            (root / "runs" / "20261218-120000").mkdir(parents=True)
            return 0
        rows = {"kar": {"status": "done", "identity": 0.71, "naturalness": 80.0, "engine_seconds": 900.0,
                        "vram_peak": 14000.0, "ram_peak": 20000.0}}
        with mock.patch.object(validation.catalog, "list_cases", side_effect=lambda r, kind="swap": [
                {"slug": "kar", "engine_revision": REV, "depth": "hizli"}] if kind == "swap" else []), \
             mock.patch.object(lab, "run", side_effect=fake_run), \
             mock.patch.object(lab, "load_side", return_value=("20261218-120000", rows)):
            report = validation.build(self.context(), run_mode="hizli")
        self.assertEqual(report["benchmark"]["run_id"], "20261218-120000")
        text = validation.render_text(report)
        self.assertIn("Kar fotoğrafı: kimlik 0.7100 · doğallık 80.0 · süre 900 sn", text)
        self.assertIn("tabanı", report["comparison"][0])

    def test_scenarios_are_mirrored_in_the_web_app(self):
        js = (ROOT / "src" / "benchmark-catalog.js").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r'^  "([a-z-]+)":', js, re.M)), set(catalog.SCENARIOS))

    def test_powershell_wrapper(self):
        raw = (ROOT / "tools" / "retake_full_validation.ps1").read_bytes()
        text = raw.decode("utf-8-sig")
        for word in ("retake_full_validation.py", '"hizli", "tam"', "--skip-model-hash", "--offline", "--run", "Tee-Object"):
            self.assertIn(word, text)
        self.assertNotIn("Stop-Process", text)
        workflow = (ROOT / ".github" / "workflows" / "web-quality.yml").read_text(encoding="utf-8")
        self.assertIn("tools/retake_full_validation.py", workflow)


if __name__ == "__main__":
    unittest.main()
