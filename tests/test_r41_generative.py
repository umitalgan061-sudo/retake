"""R41: regenerate the person with a multi-reference image model, verified by ArcFace."""
from __future__ import annotations

import base64
import http.client
import io
import json
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from tools import facefusion_local_server as srv
from tools import generative_portrait as gp

ORIGIN = "https://retake06-ua.web.app"
FAKE_KEY = "test-key-0123456789"


def image_bytes(width=320, height=480, colour=(120, 90, 70), fmt="JPEG"):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), colour).save(buffer, fmt)
    return buffer.getvalue()


def gemini_response(raw: bytes, thought_first=True):
    parts = [{"text": "ok"}]
    if thought_first:
        parts.append({"thought": True, "inlineData": {"mimeType": "image/png", "data": base64.b64encode(image_bytes(fmt="PNG")).decode()}})
    parts.append({"inlineData": {"mimeType": "image/png", "data": base64.b64encode(raw).decode()}})
    return {"candidates": [{"content": {"parts": parts}, "finishReason": "STOP"}]}


class FakeConnection:
    """Records one HTTPS exchange; answers from a script of (status, payload)."""

    def __init__(self, script, log):
        self.script, self.log = script, log

    def request(self, method, path, body, headers):
        self.log.append({"method": method, "path": path, "body": body, "headers": headers})

    def getresponse(self):
        status, payload = self.script.pop(0)
        raw = json.dumps(payload).encode() if not isinstance(payload, bytes) else payload

        class Response:
            def __init__(self):
                self.status = status

            def read(self, _limit):
                return raw
        return Response()

    def close(self):
        pass


class KeysAndConfigTest(unittest.TestCase):
    def test_key_from_environment_or_git_ignored_env_file(self):
        self.assertEqual(gp.provider_config("gemini", env={"GEMINI_API_KEY": FAKE_KEY}).key, FAKE_KEY)
        self.assertEqual(gp.provider_config("gemini", env={"RETAKE_GEMINI_API_KEY": FAKE_KEY}).model,
                         gp.GEMINI_DEFAULT_MODEL)
        with tempfile.TemporaryDirectory() as directory:
            utf16 = Path(directory) / ".env"
            utf16.write_text(f'# yorum\nNVIDIA_API_KEY=x\nGEMINI_API_KEY="{FAKE_KEY}"\nRETAKE_GEMINI_MODEL=gemini-nano-banana-3\n',
                             encoding="utf-16")
            config = gp.provider_config("gemini", env={}, env_files=[utf16])
            self.assertEqual((config.key, config.model), (FAKE_KEY, "gemini-nano-banana-3"))
            utf16.write_text("GEMINI_API_KEY=abc def\n", encoding="utf-8")
            self.assertIsNone(gp.provider_config("gemini", env={}, env_files=[utf16]), "whitespace is not a key")
        bad_model = gp.provider_config("gemini", env={"GEMINI_API_KEY": FAKE_KEY, "RETAKE_GEMINI_MODEL": "../x"})
        self.assertEqual(bad_model.model, gp.GEMINI_DEFAULT_MODEL)
        self.assertIsNone(gp.provider_config("gemini", env={}))
        self.assertIsNone(gp.provider_config("midjourney", env={"GEMINI_API_KEY": FAKE_KEY}))

    def test_summary_lists_usable_providers_and_prices_without_secrets(self):
        env = {"GEMINI_API_KEY": FAKE_KEY, "RETAKE_OPENAI_API_KEY": FAKE_KEY + "x"}
        summary = gp.summary(env=env)
        self.assertEqual(sorted(summary["providers"]), ["gemini", "openai"])
        self.assertEqual(summary["providers"]["gemini"]["price_usd"], {"1K": 0.067, "2K": 0.101})
        self.assertIsNone(summary["providers"]["openai"]["price_usd"]["2K"], "no guessed price")
        self.assertNotIn(FAKE_KEY, json.dumps(summary))
        self.assertEqual(gp.summary(env={})["providers"], {})


class RequestPiecesTest(unittest.TestCase):
    def test_aspect_ratio_follows_the_scene(self):
        self.assertEqual(gp.nearest_aspect(848, 1247), "2:3")
        self.assertEqual(gp.nearest_aspect(1920, 1080), "16:9")
        self.assertEqual(gp.nearest_aspect(1000, 1000), "1:1")
        self.assertEqual(gp.nearest_aspect(3000, 4000), "3:4")
        self.assertEqual(gp.openai_size(848, 1247), "1024x1536")
        with self.assertRaises(ValueError):
            gp.nearest_aspect(0, 10)

    def test_instruction_is_plain_single_line_and_bounded(self):
        self.assertEqual(gp.clean_instruction("  gülümsesin\n\tkameraya\x00 baksın  "), "gülümsesin kameraya baksın")
        self.assertEqual(len(gp.clean_instruction("a" * 900)), gp.MAX_INSTRUCTION)
        self.assertEqual(gp.clean_instruction(None), "")
        self.assertIn("Additional request from the person", gp.build_prompt("gülümsesin"))
        self.assertNotIn("Additional request", gp.build_prompt("   "))

    def test_gemini_body_labels_every_image(self):
        body = gp.gemini_body(b"scene", [b"r1", b"r2"], "PROMPT", "2:3", "2K")
        parts = body["contents"][0]["parts"]
        self.assertEqual(parts[0], {"text": "PROMPT"})
        self.assertEqual(parts[1], {"text": "Image 1 (scene):"})
        self.assertEqual(parts[2]["inline_data"], {"mime_type": "image/jpeg", "data": base64.b64encode(b"scene").decode()})
        self.assertEqual(parts[5], {"text": "Image 3 (reference photograph of the person):"})
        self.assertEqual(body["generationConfig"], {"responseModalities": ["TEXT", "IMAGE"],
                                                    "imageConfig": {"aspectRatio": "2:3", "imageSize": "2K"}})
        with self.assertRaises(ValueError):
            gp.gemini_body(b"scene", [b"r1"], "P", "2:3", "2K")
        with self.assertRaises(ValueError):
            gp.gemini_body(b"scene", [b"r1", b"r2"], "P", "7:5", "2K")

    def test_gemini_response_parsing(self):
        raw = image_bytes(fmt="PNG")
        self.assertEqual(gp.gemini_image(gemini_response(raw)), raw, "thought images are skipped")
        snake = {"candidates": [{"content": {"parts": [{"inline_data": {"data": base64.b64encode(raw).decode()}}]}}]}
        self.assertEqual(gp.gemini_image(snake), raw)
        cases = {
            "safety": [{"promptFeedback": {"blockReason": "SAFETY"}},
                       {"candidates": [{"content": {"parts": []}, "finishReason": "IMAGE_SAFETY"}]}],
            "no-image": [{"candidates": []}, {"candidates": [{"content": {"parts": [{"text": "no"}]}, "finishReason": "STOP"}]}],
            "invalid-image": [{"candidates": [{"content": {"parts": [{"inlineData": {"data": "@@@"}}]}}]}],
            "error": ["text"],
        }
        for kind, payloads in cases.items():
            for payload in payloads:
                with self.subTest(kind=kind, payload=payload), self.assertRaises(gp.GenerativeError) as raised:
                    gp.gemini_image(payload)
                self.assertEqual(raised.exception.kind, kind)

    def test_one_post_with_the_key_header_and_v1beta_only_after_a_rejection(self):
        config = gp.ProviderConfig("gemini", "gemini-3.1-flash-image", FAKE_KEY)
        raw = image_bytes(fmt="PNG")
        log = []
        script = [(200, gemini_response(raw))]
        result = gp.generate_gemini(config, b"s", [b"a", b"b"], "P", "2:3", "1K", connection=lambda: FakeConnection(script, log))
        self.assertEqual(result, raw)
        self.assertEqual(len(log), 1)
        self.assertEqual(log[0]["path"], "/v1/models/gemini-3.1-flash-image:generateContent")
        self.assertEqual(log[0]["headers"]["x-goog-api-key"], FAKE_KEY)
        self.assertEqual(json.loads(log[0]["body"])["generationConfig"]["imageConfig"]["imageSize"], "1K")
        log.clear()
        script = [(400, {"error": "unknown field"}), (200, gemini_response(raw))]
        gp.generate_gemini(config, b"s", [b"a", b"b"], "P", "2:3", "1K", connection=lambda: FakeConnection(script, log))
        self.assertEqual([entry["path"].split("/")[1] for entry in log], ["v1", "v1beta"])
        for status, kind in ((401, "auth"), (429, "quota"), (503, "server")):
            log.clear()
            script = [(status, {"error": "x"})]
            with self.subTest(status=status), self.assertRaises(gp.GenerativeError) as raised:
                gp.generate_gemini(config, b"s", [b"a", b"b"], "P", "2:3", "1K", connection=lambda: FakeConnection(script, log))
            self.assertEqual((raised.exception.kind, len(log)), (kind, 1), "never retried: it could be billed twice")
            self.assertNotIn(FAKE_KEY, str(raised.exception))

    def test_openai_multipart_sends_scene_then_references(self):
        body, boundary = gp.openai_body("gpt-image-2", b"SCENE", [b"R1", b"R2"], "P", "1024x1536")
        text = body.decode("latin-1")
        self.assertEqual(text.count('name="image[]"'), 3)
        self.assertLess(text.index("SCENE"), text.index("R1"))
        self.assertIn('name="size"\r\n\r\n1024x1536', text)
        self.assertTrue(text.endswith(f"--{boundary}--\r\n"))
        raw = image_bytes(fmt="PNG")
        self.assertEqual(gp.openai_image({"data": [{"b64_json": base64.b64encode(raw).decode()}]}), raw)
        with self.assertRaises(gp.GenerativeError):
            gp.openai_image({"data": []})

    def test_generated_images_are_validated(self):
        png, size = gp.decode_generated(image_bytes(800, 1200))
        self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertEqual(size, (800, 1200))
        for raw in (b"not an image", image_bytes(100, 100), image_bytes(fmt="BMP")):
            with self.subTest(raw=raw[:8]), self.assertRaises(gp.GenerativeError) as raised:
                gp.decode_generated(raw)
            self.assertEqual(raised.exception.kind, "invalid-image")

    def test_ranking_and_formatting(self):
        self.assertEqual(gp.rank_candidates([0.80, None, 0.88, 0.85]), [2, 3, 0, 1])
        self.assertEqual(gp.format_scores([0.88123, None]), "0.8812,")
        self.assertEqual(gp.format_errors(["quota", "quota", "weird", "safety"]), "error:1,quota:2,safety:1")


class GenerateAndVerifyTest(unittest.TestCase):
    def run_job(self, scores, failures=(), count=4):
        calls = []
        produced = iter(range(100))

        def call(scene, refs, prompt, aspect, size):
            index = next(produced)
            calls.append((len(scene) > 0, len(refs), aspect, size, prompt))
            if index in failures:
                raise gp.GenerativeError("quota", "x")
            return image_bytes(600, 900, (index * 20 % 255, 80, 60))

        measured = []

        def score(centroid, paths):
            measured.append([path.name for path in paths])
            if paths and paths[0].name == "scene-face.png":
                return [0.8809]
            return [scores.get(index + 1) for index, _ in enumerate(paths)]

        request = {"target": image_bytes(848, 1247), "references": [image_bytes(64, 64, fmt="PNG")] * 25,
                   "generative_references": [image_bytes(400, 400)] * 3, "candidates": count, "imageSize": "2K",
                   "instruction": "gülümsesin", "faceBounds": {"x": 300, "y": 300, "width": 110, "height": 140},
                   "targetSize": {"width": 848, "height": 1247}}
        config = gp.ProviderConfig("gemini", "gemini-3.1-flash-image", FAKE_KEY)
        with tempfile.TemporaryDirectory() as directory:
            result = gp.generate_and_verify(
                request, config=config, temp_dir=Path(directory),
                verify_references=lambda paths: {"centroid": [1.0], "photo_level_similarity": 0.8925,
                                                  "median_similarity": 0.7656},
                score=score, call=call)
        return result, calls, measured

    def test_the_closest_of_the_candidates_is_delivered_with_every_score(self):
        result, calls, measured = self.run_job({1: 0.85, 2: 0.89, 3: None, 4: 0.87})
        self.assertEqual(len(calls), 4)
        self.assertEqual({call[1:4] for call in calls}, {(3, "2:3", "2K")})
        self.assertIn("gülümsesin", calls[0][4])
        self.assertEqual(measured[0], ["scene-face.png"], "the original is measured on the selected face")
        headers = result.headers
        self.assertEqual(headers["X-Retake-Similarity"], "0.8900")
        self.assertEqual(headers["X-Retake-Similarity-Before"], "0.8809")
        self.assertEqual(headers["X-Retake-Generative-Scores"], "0.8900,0.8700,0.8500,")
        self.assertEqual(headers["X-Retake-Generative-Cost"], "0.404")
        self.assertEqual(headers["X-Retake-Edit-Mode"], "generative")
        self.assertEqual([value for _, value in result.candidates], [0.89, 0.87, 0.85, None])
        self.assertTrue(result.image.startswith(b"\x89PNG"))

    def test_failed_candidates_are_counted_and_the_rest_still_compete(self):
        result, _, _ = self.run_job({1: 0.84, 2: 0.86}, failures={1, 3})
        self.assertEqual(result.headers["X-Retake-Generative-Delivered"], "2")
        self.assertEqual(result.headers["X-Retake-Generative-Errors"], "quota:2")
        self.assertEqual(result.headers["X-Retake-Generative-Cost"], "0.202", "only delivered images are estimated")

    def test_nothing_generated_or_nothing_measured_is_an_error_not_a_result(self):
        with self.assertRaises(gp.GenerativeError) as raised:
            self.run_job({}, failures={0, 1}, count=2)
        self.assertEqual(raised.exception.kind, "quota")
        with self.assertRaises(RuntimeError):
            self.run_job({1: None, 2: None}, count=2)


def multipart(fields):
    boundary = "r41boundary"
    chunks = []
    for name, payload, filename, ctype in fields:
        head = f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"'
        if filename:
            head += f'; filename="{filename}"'
        head += "\r\n" + (f"Content-Type: {ctype}\r\n" if ctype else "") + "\r\n"
        chunks.append(head.encode() + payload + b"\r\n")
    return b"".join(chunks) + f"--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"


def generate_form(**overrides):
    metadata = {"consent": True, "provider": "gemini", "candidates": 2, "imageSize": "1K",
                "faceBounds": {"x": 100, "y": 120, "width": 120, "height": 150},
                "targetSize": {"width": 640, "height": 960}, "instruction": ""}
    metadata.update(overrides.pop("metadata", {}))
    fields = [("target", image_bytes(640, 960), "scene.jpg", "image/jpeg")]
    fields += [("reference", image_bytes(64, 64, fmt="PNG"), f"r{i}.png", "image/png") for i in range(overrides.pop("references", 25))]
    fields += [("generative_reference", image_bytes(300, 400), f"g{i}.jpg", "image/jpeg") for i in range(overrides.pop("sources", 3))]
    fields.append(("metadata", json.dumps(metadata).encode(), None, None))
    return multipart(fields)


class GenerativeParsingTest(unittest.TestCase):
    def test_valid_request(self):
        body, content_type = generate_form(metadata={"instruction": "  kameraya\nbaksın "})
        request = srv.parse_generative_multipart(content_type, body)
        self.assertEqual((request["provider"], request["candidates"], request["imageSize"]), ("gemini", 2, "1K"))
        self.assertEqual(request["instruction"], "kameraya baksın")
        self.assertEqual((len(request["references"]), len(request["generative_references"])), (25, 3))

    def test_invalid_requests_are_refused(self):
        cases = [
            {"metadata": {"consent": False}}, {"metadata": {"provider": "midjourney"}},
            {"metadata": {"candidates": 0}}, {"metadata": {"candidates": 7}}, {"metadata": {"candidates": True}},
            {"metadata": {"imageSize": "4K"}}, {"metadata": {"faceBounds": {"x": 600, "y": 0, "width": 120, "height": 50}}},
            {"metadata": {"targetSize": None}}, {"references": 24}, {"sources": 1}, {"sources": 9},
        ]
        for case in cases:
            body, content_type = generate_form(**dict(case))
            with self.subTest(case=case), self.assertRaises(ValueError):
                srv.parse_generative_multipart(content_type, body)


class GenerativeEndpointTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        facefusion_dir = Path(self.temp.name)
        (facefusion_dir / "facefusion.py").write_text("")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), srv.RetakeFaceFusionHandler)
        self.server.allowed_origins = {ORIGIN}
        self.server.facefusion_dir = facefusion_dir
        self.server.face_swapper_pixel_boost = "1024x1024"
        self.server.face_enhancer_enabled = False
        self.server.pairing_token = ""
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        srv.JOBS.clear()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.temp.cleanup()
        deadline = time.time() + 5
        while srv.INFERENCE_LOCK.locked() and time.time() < deadline:
            time.sleep(0.02)

    def call(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        connection.request(method, path, body=body, headers={"Origin": ORIGIN, **(headers or {})})
        response = connection.getresponse()
        payload = response.read()
        connection.close()
        return response, payload

    def test_job_delivers_the_best_candidate_and_keeps_the_others(self):
        scores = iter([0.8809, 0.86, 0.89])
        generated = iter([image_bytes(600, 900, (10, 20, 30)), image_bytes(600, 900, (200, 20, 30))])
        config = gp.ProviderConfig("gemini", "gemini-3.1-flash-image", FAKE_KEY)
        body, content_type = generate_form()
        with patch.object(srv.generative, "provider_config", lambda provider, *a, **k: config), \
                patch.object(srv.generative, "generate_gemini", lambda *a, **k: next(generated)), \
                patch.object(srv, "verify_reference_identity", lambda *_a: {"centroid": [1.0], "photo_level_similarity": 0.8925}), \
                patch.object(srv, "score_identity", lambda _dir, _centroid, paths: [next(scores) for _ in paths]):
            response, payload = self.call("POST", "/api/generate", body, {"Content-Type": content_type})
            self.assertEqual(response.status, 202, payload)
            accepted = json.loads(payload)
            self.assertTrue(accepted["generative"])
            for _ in range(250):
                _, status = self.call("GET", f"/api/jobs/{accepted['job_id']}")
                job = json.loads(status)
                if job["status"] in ("done", "error"):
                    break
                time.sleep(0.02)
        self.assertEqual(job["status"], "done", job)
        self.assertTrue(job["generative"])
        self.assertEqual(job["minimum_remaining_seconds"], 0)
        response, image = self.call("GET", f"/api/jobs/{accepted['job_id']}/result")
        self.assertEqual(response.status, 200)
        self.assertTrue(image.startswith(b"\x89PNG"))
        self.assertEqual(response.getheader("X-Retake-Similarity"), "0.8900")
        self.assertEqual(response.getheader("X-Retake-Identity-Sufficient"), "yes")
        self.assertEqual(response.getheader("X-Retake-Edit-Mode"), "generative")
        self.assertRegex(response.getheader("X-Retake-Finished-At") or "", r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertIn("X-Retake-Generative-Scores", response.getheader("Access-Control-Expose-Headers"))
        response, second = self.call("GET", f"/api/jobs/{accepted['job_id']}/candidate/2")
        self.assertEqual((response.status, response.getheader("X-Retake-Similarity")), (200, "0.8600"))
        self.assertTrue(second.startswith(b"\x89PNG"))
        self.assertEqual(self.call("GET", f"/api/jobs/{accepted['job_id']}/candidate/3")[0].status, 404)

    def test_missing_key_is_refused_before_any_upload_and_frees_the_engine(self):
        body, content_type = generate_form()
        with patch.object(srv.generative, "provider_config", lambda *a, **k: None):
            response, payload = self.call("POST", "/api/generate", body, {"Content-Type": content_type})
        self.assertEqual(response.status, 503)
        self.assertIn("API anahtarı", json.loads(payload)["error"])
        deadline = time.time() + 2
        while srv.INFERENCE_LOCK.locked() and time.time() < deadline:
            time.sleep(0.01)
        self.assertFalse(srv.INFERENCE_LOCK.locked())

    def test_provider_failure_is_reported_in_turkish_without_details(self):
        config = gp.ProviderConfig("gemini", "gemini-3.1-flash-image", FAKE_KEY)
        body, content_type = generate_form()

        def refuse(*_a, **_k):
            raise gp.GenerativeError("auth", "HTTP 403 " + FAKE_KEY)
        with patch.object(srv.generative, "provider_config", lambda *a, **k: config), \
                patch.object(srv.generative, "generate_gemini", refuse), \
                patch.object(srv, "verify_reference_identity", lambda *_a: {"centroid": [1.0], "photo_level_similarity": 0.8925}), \
                patch.object(srv, "score_identity", lambda _dir, _centroid, paths: [0.88 for _ in paths]):
            _, payload = self.call("POST", "/api/generate", body, {"Content-Type": content_type})
            job_id = json.loads(payload)["job_id"]
            for _ in range(250):
                _, status = self.call("GET", f"/api/jobs/{job_id}")
                job = json.loads(status)
                if job["status"] in ("done", "error"):
                    break
                time.sleep(0.02)
        self.assertEqual((job["status"], job["http_status"]), ("error", 502))
        self.assertIn("API anahtarı geçersiz", job["error"])
        self.assertNotIn(FAKE_KEY, job["error"])

    def test_health_advertises_generative_providers(self):
        with patch.object(srv.generative, "summary", lambda: {"providers": {"gemini": {"model": "m", "price_usd": {}}}}):
            _, payload = self.call("GET", "/health")
        self.assertEqual(json.loads(payload)["generative"]["providers"]["gemini"]["model"], "m")


class DoctorGenerativeTest(unittest.TestCase):
    def check(self, env, files=None, health=None):
        from tools import retake_doctor as doctor
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, text in (files or {}).items():
                (root / name).write_text(text, encoding="utf-8")
            context = doctor.Context(root=root, home=root, opener=None, run=None, env=env)
            return doctor.check_generative(context, health)

    def test_names_the_provider_and_never_the_key(self):
        missing = self.check({})
        self.assertEqual((missing[0].status, missing[0].fix.split()[0]), ("info", ".\\tools\\setup_retake_gemini.ps1"))
        ready = self.check({}, {".env": f"GEMINI_API_KEY={FAKE_KEY}\n"},
                           {"generative": {"providers": {"gemini": {"model": "gemini-3.1-flash-image"}}}})
        self.assertEqual(ready[0].status, "ok")
        self.assertIn("Gemini", ready[0].title)
        self.assertNotIn(FAKE_KEY, ready[0].title + ready[0].detail + ready[0].fix)
        stale = self.check({"GEMINI_API_KEY": FAKE_KEY}, health={"quality_revision": "portrait-quality-20261210-r40"})
        self.assertEqual(stale[0].status, "warn", "an older engine does not offer regeneration yet")


if __name__ == "__main__":
    unittest.main()
