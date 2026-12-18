"""R115: local FLUX redraw requests go into the benchmark catalog and replay unchanged."""
import http.client
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest import mock

from tools import benchmark_catalog as bc
from tools import facefusion_local_server as srv
from tools import generative_portrait as gp
from tools import retake_benchmark as rb
from tests.test_r41_generative import ORIGIN, generate_form
from tests.test_r105_benchmark_lab import PNG, Args, multipart, parts_of

ROOT = Path(__file__).resolve().parents[1]
LOCAL = {"provider": "local", "candidates": 2, "attempt": 3}


class RedrawCatalogTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_redraw_sits_beside_the_face_swap_capture(self):
        swap, swap_type = multipart({"benchmarkCase": "kar", "qualityDepth": "max"})
        redraw, redraw_type = generate_form(metadata={**LOCAL, "benchmarkCase": "kar"})
        self.assertEqual(bc.save_case("kar", swap, swap_type, revision=None, depth="max", root=self.root), "saved")
        self.assertEqual(bc.save_case("kar", redraw, redraw_type, revision="portrait-quality-20261216-r117",
                                      depth="max", root=self.root, kind="redraw"), "saved")
        self.assertEqual([r["slug"] for r in bc.list_cases(self.root)], ["kar"])
        rows = bc.list_cases(self.root, "redraw")
        self.assertEqual([(r["slug"], r["kind"], r["depth"]) for r in rows], [("kar", "redraw", "max")])
        self.assertEqual(bc.load_case("kar", self.root)[0], swap)
        loaded, loaded_type, info = bc.load_case("kar", self.root, "redraw")
        self.assertEqual((loaded, loaded_type, info["kind"]), (redraw, redraw_type, "redraw"))
        self.assertEqual(sorted(p.name for p in (self.root / "cases" / "kar").iterdir()),
                         ["case.json", "redraw.bin", "redraw.json", "request.bin"])
        # A new redraw replaces only the redraw.
        self.assertEqual(bc.save_case("kar", redraw + b"x", redraw_type, revision=None, depth=None, root=self.root,
                                      kind="redraw"), "saved")
        self.assertEqual(bc.load_case("kar", self.root)[0], swap)
        self.assertEqual(bc.save_case("kar", redraw, redraw_type, revision=None, depth=None, root=self.root,
                                      kind="other"), "refused:kind")

    def test_old_catalog_without_kind_is_still_the_face_swap(self):
        body, ctype = multipart({"benchmarkCase": "gece"})
        bc.save_case("gece", body, ctype, revision=None, depth=None, root=self.root)
        info_path = self.root / "cases" / "gece" / "case.json"
        info = json.loads(info_path.read_text(encoding="utf-8"))
        info.pop("kind")
        info_path.write_text(json.dumps(info), encoding="utf-8")
        self.assertEqual([r["slug"] for r in bc.list_cases(self.root)], ["gece"])
        self.assertEqual(bc.list_cases(self.root, "redraw"), [])
        with self.assertRaises(ValueError):
            bc.load_case("gece", self.root, "redraw")

    def test_catalog_limit_counts_both_kinds(self):
        swap, swap_type = multipart({})
        redraw, redraw_type = generate_form(metadata=LOCAL)
        bc.save_case("kar", swap, swap_type, revision=None, depth=None, root=self.root)
        with mock.patch.object(bc, "MAX_CATALOG_BYTES", len(swap) + len(redraw) - 1):
            self.assertEqual(bc.save_case("gece", redraw, redraw_type, revision=None, depth=None, root=self.root,
                                          kind="redraw"), "refused:catalog-full")
        with mock.patch.object(bc, "MAX_CATALOG_BYTES", len(swap) + len(redraw)):
            self.assertEqual(bc.save_case("gece", redraw, redraw_type, revision=None, depth=None, root=self.root,
                                          kind="redraw"), "saved")

    def test_replay_body_keeps_every_part_and_the_engine_accepts_it(self):
        body, ctype = generate_form(metadata={**LOCAL, "benchmarkCase": "kafe"})
        replayed, replayed_type = bc.replay_body(body, ctype, "standard", "redraw")
        meta = json.loads(parts_of(replayed, replayed_type)["metadata"][1])
        self.assertNotIn("benchmarkCase", meta)
        self.assertNotIn("qualityDepth", meta)  # depth does not apply to a redraw
        self.assertEqual((meta["provider"], meta["attempt"], meta["candidates"]), ("local", 3, 2))
        self.assertNotIn(b"scene.jpg", replayed)
        request = srv.parse_generative_multipart(replayed_type, replayed)
        original = srv.parse_generative_multipart(ctype, body)
        self.assertIsNone(request["benchmarkCase"])
        self.assertEqual(original["benchmarkCase"], "kafe")
        for key in ("target", "references", "generative_references", "faceBounds", "attempt"):
            self.assertEqual(request[key], original[key], key)

    def test_a_cloud_or_calibration_capture_is_never_replayed(self):
        for metadata in ({"provider": "gemini"}, {**LOCAL, "consent": False}, {**LOCAL, "calibrationVariant": "x"}):
            body, ctype = generate_form(metadata=metadata)
            with self.subTest(metadata=metadata), self.assertRaises(ValueError):
                bc.replay_body(body, ctype, None, "redraw")

    def test_only_a_local_redraw_carries_the_scenario(self):
        body, ctype = generate_form(metadata={"benchmarkCase": "kar"})
        self.assertIsNone(srv.parse_generative_multipart(ctype, body)["benchmarkCase"])
        body, ctype = generate_form(metadata={**LOCAL, "benchmarkCase": "../kar"})
        self.assertIsNone(srv.parse_generative_multipart(ctype, body)["benchmarkCase"])


class RedrawEngine:
    def __init__(self, generative=True, mode="generative"):
        self.generative, self.mode, self.posts = generative, mode, []

    def __call__(self, path, token, body=None, content_type=None, extra=None, timeout=60):
        if path == "/health":
            return 200, {}, json.dumps({"ok": True, "busy": False, "quality_revision": "portrait-quality-20261216-r117"}).encode()
        if path in ("/api/generate", "/api/face-swap"):
            self.posts.append((path, body, content_type, extra))
            return 202, {}, json.dumps({"ok": True, "job_id": "job12345678", "generative": self.generative}).encode()
        if path == "/api/jobs/job12345678":
            return 200, {}, json.dumps({"status": "done"}).encode()
        if path == "/api/jobs/job12345678/result":
            return 200, {"X-Retake-Quality-Revision": "portrait-quality-20261216-r117", "X-Retake-Similarity": "0.7100",
                         "X-Retake-Edit-Mode": self.mode}, PNG
        raise AssertionError(path)


class RedrawRunnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        body, ctype = generate_form(metadata={**LOCAL, "benchmarkCase": "kar"})
        bc.save_case("kar", body, ctype, revision=None, depth=None, root=self.root, kind="redraw")
        swap, swap_type = multipart({"benchmarkCase": "gece", "qualityDepth": "max"})
        bc.save_case("gece", swap, swap_type, revision=None, depth="max", root=self.root)
        self.out = []
        self.clock = iter(range(0, 10 ** 6, 7))

    def tearDown(self):
        self.tmp.cleanup()

    def go(self, engine, **kw):
        with mock.patch.object(rb, "read_token", return_value=""):
            return rb.run(Args(**kw), request=engine, clock=lambda: next(self.clock), sleep=lambda s: None,
                          root=self.root, say=self.out.append, shell_fetch=lambda url: "", memory=lambda: 20000.0)

    def test_redraw_run_replays_through_generate_only(self):
        engine = RedrawEngine()
        self.assertEqual(self.go(engine, tur="cizim"), 0)
        self.assertEqual([p[0] for p in engine.posts], ["/api/generate"])
        path, body, ctype, extra = engine.posts[0]
        self.assertEqual(extra, {bc.REPLAY_HEADER: "1"})
        self.assertNotIn("benchmarkCase", json.loads(parts_of(body, ctype)["metadata"][1]))
        run_dir = next((self.root / "runs").iterdir())
        info = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        self.assertEqual((info["kind"], info["cases"]), ("redraw", ["kar"]))
        self.assertTrue((run_dir / "kar-cizim.png").is_file())
        report = (run_dir / "rapor.txt").read_text(encoding="utf-8")
        self.assertIn("tür: yerel FLUX yeniden çizim", report)
        self.assertIn("baş ölçeği seçimi", report)
        lab = [json.loads(line) for line in (self.root / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([row["case"] for row in lab], ["kar-cizim"])

    def test_default_run_still_replays_face_swaps(self):
        engine = RedrawEngine()
        self.assertEqual(self.go(engine), 0)
        self.assertEqual([p[0] for p in engine.posts], ["/api/face-swap"])

    def test_a_non_generative_answer_is_not_counted(self):
        for engine in (RedrawEngine(generative=False), RedrawEngine(mode="swap")):
            row = rb.replay("kar", "tam", engine, "", clock=lambda: next(self.clock), sleep=lambda s: None,
                            root=self.root, keep_image=False, kind="redraw")
            self.assertIn(row["status"], ("rejected", "result-missing"))

    def test_resume_keeps_the_run_kind(self):
        engine = RedrawEngine()
        self.assertEqual(self.go(engine, tur="cizim", senaryo="kar"), 0)
        run_id = next((self.root / "runs").iterdir()).name
        (self.root / "runs" / run_id / "results.jsonl").write_text("", encoding="utf-8")
        engine = RedrawEngine()
        self.assertEqual(self.go(engine, devam=run_id), 0)
        self.assertEqual([p[0] for p in engine.posts], ["/api/generate"])

    def test_engine_request_allows_generate(self):
        with self.assertRaises(ValueError):
            rb.engine_request("/api/generatex", "")
        self.assertIn("/api/generate|", (ROOT / "tools" / "retake_benchmark.py").read_text(encoding="utf-8"))


class GenerateCaptureTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        facefusion_dir = self.root / "ff"
        facefusion_dir.mkdir()
        (facefusion_dir / "facefusion.py").write_text("")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), srv.RetakeFaceFusionHandler)
        self.server.allowed_origins = {ORIGIN}
        self.server.facefusion_dir = facefusion_dir
        self.server.face_swapper_pixel_boost = "1024x1024"
        self.server.face_enhancer_enabled = False
        self.server.pairing_token = ""
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        srv.JOBS.clear()
        self.jobs = []
        save = bc.save_case
        self.patches = [
            mock.patch.object(srv.generative, "provider_config",
                              lambda provider, *a, **k: gp.ProviderConfig(provider, gp.LOCAL_MODEL, "")),
            mock.patch.object(srv, "run_generative_job",
                              lambda job, server, request: (self.jobs.append(request), srv.INFERENCE_LOCK.release())),
            mock.patch.object(srv, "save_benchmark_case", lambda *a, **k: save(*a, root=self.root / "cat", **k)),
        ]
        for patch in self.patches:
            patch.start()

    def tearDown(self):
        for patch in self.patches:
            patch.stop()
        self.server.shutdown()
        self.server.server_close()
        deadline = time.time() + 5
        while srv.INFERENCE_LOCK.locked() and time.time() < deadline:
            time.sleep(0.02)
        self.tmp.cleanup()

    def post(self, body, content_type, extra=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        connection.request("POST", "/api/generate", body=body,
                           headers={"Origin": ORIGIN, "Content-Type": content_type, **(extra or {})})
        response = connection.getresponse()
        payload = json.loads(response.read())
        connection.close()
        deadline = time.time() + 5
        while srv.INFERENCE_LOCK.locked() and time.time() < deadline:
            time.sleep(0.02)
        return response.status, payload

    def test_local_redraw_is_captured_once_and_replays_are_not(self):
        body, ctype = generate_form(metadata={**LOCAL, "benchmarkCase": "scooter"})
        status, payload = self.post(body, ctype)
        self.assertEqual((status, payload["benchmark_capture"], payload["generative"]), (202, "saved", True))
        stored, stored_type, info = bc.load_case("scooter", self.root / "cat", "redraw")
        self.assertEqual((stored, stored_type, info["kind"]), (body, ctype, "redraw"))
        self.assertEqual(bc.list_cases(self.root / "cat"), [])
        replayed, replayed_type = bc.replay_body(stored, stored_type, None, "redraw")
        status, payload = self.post(replayed, replayed_type, {bc.REPLAY_HEADER: "1"})
        self.assertEqual(status, 202)
        self.assertNotIn("benchmark_capture", payload)
        self.assertEqual(len(self.jobs), 2)

    def test_cloud_redraw_is_never_captured(self):
        body, ctype = generate_form(metadata={"benchmarkCase": "scooter"})
        status, payload = self.post(body, ctype)
        self.assertEqual(status, 202)
        self.assertNotIn("benchmark_capture", payload)
        self.assertFalse((self.root / "cat").exists())

    def test_a_capture_failure_never_blocks_the_redraw(self):
        body, ctype = generate_form(metadata={**LOCAL, "benchmarkCase": "kafe"})
        with mock.patch.object(srv, "save_benchmark_case", side_effect=OSError("disk")):
            status, payload = self.post(body, ctype)
        self.assertEqual((status, payload["benchmark_capture"]), (202, "refused:OSError"))
        self.assertEqual(len(self.jobs), 1)

    def test_health_advertises_redraw_capture(self):
        src = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertIn('"benchmark_redraw": True', src)
        self.assertIn('benchmark_cases(kind="redraw")', src)


if __name__ == "__main__":
    unittest.main()
