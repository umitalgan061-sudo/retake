import json
from email import policy
from email.parser import BytesParser
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from tools import benchmark_catalog as bc
from tools import retake_benchmark as rb

ROOT = Path(__file__).resolve().parents[1]
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


def multipart(metadata, parts=(("target", "image/png", PNG), ("reference", "image/jpeg", b"\xff\xd8jpeg"))):
    boundary = "abc123"
    out = []
    for name, mime, raw in parts:
        out += [f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="C:/Users/x/{name}.png"\r\n'
                f"Content-Type: {mime}\r\n\r\n".encode(), raw, b"\r\n"]
    out += [f'--{boundary}\r\nContent-Disposition: form-data; name="metadata"\r\n\r\n'.encode(),
            json.dumps(metadata).encode(), b"\r\n", f"--{boundary}--\r\n".encode()]
    return b"".join(out), f"multipart/form-data; boundary={boundary}"


def parts_of(body, content_type):
    message = BytesParser(policy=policy.default).parsebytes(
        f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode() + body)
    return {p.get_param("name", header="content-disposition"): (p.get_filename(), p.get_payload(decode=True))
            for p in message.iter_parts()}


class CatalogTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_save_list_load_and_replace(self):
        body, ctype = multipart({"benchmarkCase": "kar", "qualityDepth": "max"})
        self.assertEqual(bc.save_case("kar", body, ctype, revision="portrait-quality-20261216-r105",
                                      depth="max", root=self.root, clock=lambda: 0), "saved")
        rows = bc.list_cases(self.root)
        self.assertEqual([r["slug"] for r in rows], ["kar"])
        self.assertEqual(rows[0]["engine_revision"], "portrait-quality-20261216-r105")
        loaded, loaded_type, info = bc.load_case("kar", self.root)
        self.assertEqual((loaded, loaded_type), (body, ctype))
        self.assertNotIn("Users", json.dumps(info))
        self.assertEqual(bc.save_case("kar", body + b"x", ctype, revision=None, depth="weird", root=self.root), "saved")
        self.assertEqual(bc.load_case("kar", self.root)[2]["depth"], None)
        self.assertEqual(list((self.root / "cases" / "kar").glob("*.tmp")), [])

    def test_refusals_never_touch_other_scenarios(self):
        body, ctype = multipart({})
        self.assertEqual(bc.save_case("../evil", body, ctype, revision=None, depth=None, root=self.root), "refused:scenario")
        self.assertEqual(bc.save_case("kar", b"", ctype, revision=None, depth=None, root=self.root), "refused:size")
        self.assertEqual(bc.save_case("kar", body, "text/plain", revision=None, depth=None, root=self.root), "refused:content-type")
        bc.save_case("gece", body, ctype, revision=None, depth=None, root=self.root)
        with mock.patch.object(bc, "MAX_CATALOG_BYTES", len(body) + 10):
            self.assertEqual(bc.save_case("kar", body, ctype, revision=None, depth=None, root=self.root), "refused:catalog-full")
        self.assertEqual([r["slug"] for r in bc.list_cases(self.root)], ["gece"])

    def test_damaged_capture_is_refused(self):
        body, ctype = multipart({})
        bc.save_case("kafe", body, ctype, revision=None, depth=None, root=self.root)
        (self.root / "cases" / "kafe" / "request.bin").write_bytes(body + b"!")
        with self.assertRaises(ValueError):
            bc.load_case("kafe", self.root)

    def test_replay_body_keeps_bytes_drops_marker_and_names(self):
        body, ctype = multipart({"benchmarkCase": "kar", "qualityDepth": "max", "faceBounds": {"x": 1}})
        new_body, new_type = bc.replay_body(body, ctype, "standard")
        parts = parts_of(new_body, new_type)
        metadata = json.loads(parts["metadata"][1])
        self.assertNotIn("benchmarkCase", metadata)
        self.assertEqual(metadata["qualityDepth"], "standard")
        self.assertEqual(metadata["faceBounds"], {"x": 1})
        self.assertEqual(parts["target"][1], PNG)
        self.assertEqual(parts["reference"][1], b"\xff\xd8jpeg")
        self.assertNotIn(b"Users", new_body)
        kept = json.loads(parts_of(*bc.replay_body(body, ctype))["metadata"][1])
        self.assertEqual(kept["qualityDepth"], "max")
        with self.assertRaises(ValueError):
            bc.replay_body(body, ctype, "turbo")

    def test_summary_and_report_parsing(self):
        text = ("Kimlik: 0,7\\nx-retake-quality-revision: portrait-quality-20261216-r97\\n"
                "x-retake-similarity: 0.7180\\nx-retake-naturalness: 71.2\\n"
                "x-retake-resources: v1;gpu=A4000;vram_total=16376;vram_peak=14200;vram_mean=9000;util_mean=15;"
                "ram_total=32458;ram_peak=32305;ram_mean=30000;ram_high=40;retake_peak=18000\\n"
                "x-retake-stage-timing: v1;search=1800.0x24;queue=0.0;total=2995.0\\n"
                "x-retake-adaptive-rounds: v1;mode=shadow;status=would-stop;at=8;saved_s=1152\\n")
        sections = bc.parse_report_headers(text)
        self.assertEqual(list(sections), ["rapor"])
        s = bc.summarize(sections["rapor"])
        self.assertEqual((s["identity"], s["naturalness"], s["engine_seconds"]), (.718, 71.2, 2995.0))
        self.assertEqual((s["vram_peak"], s["ram_peak"], s["retake_peak"], s["gpu_util_mean"]), (14200, 32305, 18000, 15))
        self.assertEqual((s["adaptive"], s["adaptive_saved_s"]), ("would-stop", 1152))
        self.assertTrue(s["features"]["R102 adaptif tur"])
        self.assertFalse(s["features"]["R98 ağız"])
        self.assertIsNone(bc.summarize({"x-retake-similarity": "1.7"})["identity"])

    def test_engine_headers_are_bounded(self):
        rows = bc.engine_headers({"X-Retake-Similarity": "0.7\r\nInjected: 1", "Content-Type": "image/png",
                                  "X-Retake-Long": "a" * 5000})
        self.assertEqual(set(rows), {"x-retake-similarity", "x-retake-long"})
        self.assertNotIn("\n", rows["x-retake-similarity"])
        self.assertEqual(len(rows["x-retake-long"]), 2000)


class FakeEngine:
    def __init__(self, revision="portrait-quality-20261216-r105", produced=None, busy=False, interrupt=False):
        self.revision, self.produced, self.busy, self.interrupt = revision, produced or revision, busy, interrupt
        self.posts = []

    def __call__(self, path, token, body=None, content_type=None, extra=None, timeout=60):
        if path == "/health":
            return 200, {}, json.dumps({"ok": True, "busy": self.busy, "quality_revision": self.revision}).encode()
        if path == "/api/face-swap":
            if self.interrupt:
                raise KeyboardInterrupt
            self.posts.append((body, content_type, extra))
            return 202, {}, json.dumps({"ok": True, "job_id": "job12345678"}).encode()
        if path == "/api/jobs/job12345678":
            return 200, {}, json.dumps({"status": "done"}).encode()
        if path == "/api/jobs/job12345678/result":
            return 200, {"X-Retake-Quality-Revision": self.produced, "X-Retake-Similarity": "0.7200",
                         "X-Retake-Naturalness": "70.0",
                         "X-Retake-Stage-Timing": "v1;search=100.0x2;queue=0.0;total=120.0"}, PNG
        raise AssertionError(path)


class Args:
    def __init__(self, **kw):
        self.mod, self.senaryo, self.devam, self.cevrimdisi, self.goruntu_kaydetme = "hizli", "hepsi", None, False, False
        self.__dict__.update(kw)


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        body, ctype = multipart({"benchmarkCase": "kar", "qualityDepth": "max"})
        bc.save_case("kar", body, ctype, revision=None, depth="max", root=self.root)
        bc.save_case("gece", body, ctype, revision=None, depth="max", root=self.root)
        self.out = []
        self.clock = iter(range(0, 10 ** 6, 7))

    def tearDown(self):
        self.tmp.cleanup()

    def go(self, engine, **kw):
        with mock.patch.object(rb, "read_token", return_value=""):
            return rb.run(Args(**kw), request=engine, clock=lambda: next(self.clock), sleep=lambda s: None,
                          root=self.root, say=self.out.append, shell_fetch=lambda url: 'const SHELL_CACHE = "retake-shell-v100";',
                          memory=lambda: 20000.0)

    def run_dir(self):
        return next((self.root / "runs").iterdir())

    def test_runs_sequentially_and_writes_private_report(self):
        engine = FakeEngine()
        self.assertEqual(self.go(engine), 0)
        self.assertEqual(len(engine.posts), 2)
        body, ctype, extra = engine.posts[0]
        self.assertEqual(extra, {bc.REPLAY_HEADER: "1"})
        self.assertEqual(json.loads(parts_of(body, ctype)["metadata"][1])["qualityDepth"], "standard")
        report = (self.run_dir() / "rapor.txt").read_text(encoding="utf-8")
        self.assertIn("Canlı web sitesi: retake-shell-v100", report)
        self.assertIn("Kar fotoğrafı: tamamlandı · üreten motor r105", report)
        self.assertIn("Ölçülmedi (başlık yok): R58", report)
        self.assertIn("[gece]", report)
        self.assertNotIn(self.tmp.name, report)
        self.assertNotIn("testi sayılmaz", report)
        self.assertTrue((self.run_dir() / "kar.png").is_file())
        lab = [json.loads(line) for line in (self.root / "runs.jsonl").read_text().splitlines()]
        self.assertEqual([(r["case"], r["category"], r["depth"]) for r in lab],
                         [("kar", "local-lab", "standard"), ("gece", "local-lab", "standard")])
        self.assertEqual(lab[0]["metrics"]["identity_cosine"], .72)

    def test_old_engine_result_is_not_counted_as_new_version(self):
        self.go(FakeEngine(produced="portrait-quality-20261216-r102"))
        report = (self.run_dir() / "rapor.txt").read_text(encoding="utf-8")
        self.assertIn("bu sonuç r102 motoruyla üretildi; r105 testi sayılmaz", report)

    def test_waits_for_memory_without_closing_anything_then_skips(self):
        state = {"t": 0}
        def clock():
            state["t"] += 120
            return state["t"]
        lines = []
        gate, _ = rb.wait_for_resources(FakeEngine(), "", clock=clock, sleep=lambda s: None,
                                        memory=lambda: 1000.0, say=lines.append)
        self.assertEqual(gate, "resources-unavailable")
        self.assertTrue(any("Hiçbir uygulama kapatılmaz" in line for line in lines))
        self.assertEqual(rb.wait_for_resources(FakeEngine(), "", memory=lambda: 9000.0, say=lines.append)[0], "ready")

    def test_cancel_then_resume_skips_finished(self):
        self.assertEqual(self.go(FakeEngine(), senaryo="kar"), 0)
        run_id = self.run_dir().name
        # Cancel a second, separate run, then resume it.
        self.assertEqual(self.go(FakeEngine(interrupt=True), senaryo="gece"), 130)
        runs = sorted((self.root / "runs").iterdir())
        second = runs[-1].name if runs[-1].name != run_id else runs[0].name
        self.assertTrue(any("-Devam" in line for line in self.out))
        engine = FakeEngine()
        self.assertEqual(self.go(engine, devam=second), 0)
        self.assertEqual(len(engine.posts), 1)
        self.assertEqual(self.go(FakeEngine(), devam="../x"), 2)

    def test_unknown_or_missing_scenarios(self):
        self.assertEqual(self.go(FakeEngine(), senaryo="kar,uzay"), 2)
        self.assertEqual(self.go(FakeEngine(), senaryo="kafe"), 2)


class CompareTest(unittest.TestCase):
    def test_compare_labels_gain_regression_and_unmeasured(self):
        before = {"kar": {"status": "done", "identity": .70, "naturalness": 70.0, "engine_seconds": 3000,
                          "ram_peak": 32000, "vram_peak": 14000, "revision": "portrait-quality-20261216-r102"},
                  "gece": {"status": "done", "identity": .75, "naturalness": None, "engine_seconds": 1000}}
        after = {"kar": {"status": "done", "identity": .712, "naturalness": 65.0, "engine_seconds": 1800,
                         "ram_peak": 30000, "vram_peak": 14100, "revision": "portrait-quality-20261216-r105"},
                 "gece": {"status": "engine-error"}}
        text = "\n".join(rb.compare(before, after))
        self.assertIn("Kar fotoğrafı (r102 → r105): kimlik +0,0120 (iyileşme) · doğallık -5,0 (gerileme)", text)
        self.assertIn("(iyileşme) · RAM tepe 32000 → 30000 MB", text)
        self.assertIn("önceki tamamlandı, yeni motor hatası", text)
        self.assertIn("Başarısız iş: önceki 0/2, yeni 1/2", text)
        self.assertIn("varsayılan yapılmaz", text)
        self.assertEqual(rb.compare({"a": {}}, {}), ["Karşılaştırılabilir ortak senaryo yok."])


class WiringTest(unittest.TestCase):
    def test_engine_captures_only_real_requests(self):
        src = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertIn("if scenario and not self.headers.get(BENCHMARK_REPLAY_HEADER):", src)
        self.assertIn('"benchmark_catalog": True', src)
        self.assertRegex(src, r'QUALITY_PIPELINE_REVISION = "portrait-quality-2026\d{4}-r1\d\d"')
        self.assertIn("except Exception as error:  # a capture failure never blocks the job", src)

    def test_powershell_wrapper(self):
        raw = (ROOT / "tools" / "run_retake_benchmark.ps1").read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        text = raw.decode("utf-8-sig")
        for word in ('"katalog","hizli","tam","rapor","karsilastir"', "--devam", "--goruntu-kaydetme", "retake_benchmark.py"):
            self.assertIn(word, text)
        workflow = (ROOT / ".github" / "workflows" / "web-quality.yml").read_text(encoding="utf-8")
        self.assertIn("tools/benchmark_catalog.py tools/retake_benchmark.py", workflow)


if __name__ == "__main__":
    unittest.main()
