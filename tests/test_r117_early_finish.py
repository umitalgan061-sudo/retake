"""R117: a running Ultra search can be finished early. The search stops at the
next safe point, the best verified candidate is kept and still goes through the
normal delivery checks. Never asked: identical to before."""
from __future__ import annotations

import io
import json
import os
import threading
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

from tools import facefusion_local_server as srv
from tools import retake_benchmark as rb
from tests.test_r102_adaptive_rounds import score
from tests.test_r114_adaptive_profile import request


class EngineTest(unittest.TestCase):
    def run_search(self, finish_after=None, should_finish="default", depth="deep", min_duration=0, sleeper=None):
        calls = []

        def fake_swap(*args):
            index = args[3][6]["variation"]
            calls.append(index)
            return f"photo-{index}".encode(), score(.70 + (.05 if index == 1 else 0))
        if should_finish == "default":
            def should_finish():
                return finish_after is not None and len(calls) >= finish_after
        with patch.object(srv, "process_swap", fake_swap), patch.dict(os.environ, {"RETAKE_ADAPTIVE_ROUNDS": "0"}):
            photo, headers = srv.run_ultra_search(Path("."), "1024x1024", False, request(depth),
                                                  lambda *_a, **_k: None, min_duration_seconds=min_duration,
                                                  should_finish=should_finish, sleeper=sleeper)
        return calls, photo, headers

    def test_not_asked_runs_the_full_search(self):
        calls, _, headers = self.run_search()
        self.assertEqual(headers["X-Retake-Early-Finish"], "off")
        self.assertNotEqual(headers["X-Retake-Ultra-Search-Stop"], "user-finish")
        self.assertGreater(len(calls), 6)

    def test_finish_stops_the_grid_and_keeps_the_best_verified_candidate(self):
        calls, photo, headers = self.run_search(finish_after=3)
        self.assertEqual(headers["X-Retake-Ultra-Search-Stop"], "user-finish")
        self.assertEqual(headers["X-Retake-Early-Finish"], "v1;at=search")
        self.assertEqual(len(calls), 3)
        self.assertEqual(photo, b"photo-1")
        self.assertEqual(headers["X-Retake-Similarity"], "0.75")

    def test_finish_waits_for_at_least_one_verified_candidate(self):
        calls, photo, headers = self.run_search(should_finish=lambda: True)
        self.assertGreaterEqual(len(calls), 1)
        self.assertTrue(photo.startswith(b"photo-"))
        self.assertEqual(headers["X-Retake-Ultra-Search-Stop"], "user-finish")

    def test_a_broken_finish_check_never_breaks_the_job(self):
        def broken():
            raise RuntimeError("boom")
        calls, _, headers = self.run_search(should_finish=broken)
        self.assertEqual(headers["X-Retake-Early-Finish"], "off")
        self.assertGreater(len(calls), 6)

    def test_finish_also_ends_the_minimum_wait(self):
        sleeps = []
        _, _, headers = self.run_search(finish_after=2, min_duration=420, sleeper=sleeps.append)
        self.assertEqual(sleeps, [])
        self.assertEqual(headers["X-Retake-Early-Finish"], "v1;at=search")

    def test_header_exposed_and_health_advertises(self):
        source = Path(srv.__file__).read_text(encoding="utf-8")
        self.assertIn("X-Retake-Adaptive-Profile, X-Retake-Early-Finish", source)
        self.assertIn('"early_finish": True', source)
        self.assertIn("should_finish=lambda: job.get(\"finish_requested\") is True", source)


class FakeHandler(srv.RetakeFaceFusionHandler):
    def __init__(self, path, body=b"{}"):
        self.path = path
        self.headers = {"Content-Length": str(len(body))}
        self.rfile = io.BytesIO(body)
        self.sent = []

    def _send_json(self, status, payload):
        self.sent.append((status, payload))


class EndpointTest(unittest.TestCase):
    def setUp(self):
        self.saved = dict(srv.JOBS)
        srv.JOBS.clear()

    def tearDown(self):
        srv.JOBS.clear()
        srv.JOBS.update(self.saved)

    def finish(self, job):
        srv.JOBS[job["id"]] = job
        handler = FakeHandler(f"/api/jobs/{job['id']}/finish")
        handler._finish_job(job["id"])
        return handler.sent[-1]

    def test_running_ultra_job_accepts(self):
        job = {"id": "abcdefgh12", "status": "running", "direct_portrait": False}
        status, payload = self.finish(job)
        self.assertEqual(status, 202)
        self.assertTrue(payload["ok"])
        self.assertIs(job["finish_requested"], True)

    def test_generative_direct_and_finished_jobs_refuse(self):
        for job in ({"id": "abcdefgh13", "status": "running", "generative": {"x": 1}},
                    {"id": "abcdefgh14", "status": "running", "direct_portrait": True},
                    {"id": "abcdefgh15", "status": "done", "direct_portrait": False}):
            with self.subTest(job=job["id"]):
                status, _ = self.finish(job)
                self.assertEqual(status, 409)
                self.assertNotIn("finish_requested", job)

    def test_unknown_job(self):
        handler = FakeHandler("/api/jobs/zzzzzzzz99/finish")
        handler._finish_job("zzzzzzzz99")
        self.assertEqual(handler.sent[-1][0], 404)

    def test_route_is_behind_the_pairing_checks(self):
        source = Path(srv.__file__).read_text(encoding="utf-8")
        post = source[source.index("    def do_POST(self) -> None:"):]
        self.assertLess(post.index("if not self._paired():"), post.index("self._finish_job("))


class RunnerTest(unittest.TestCase):
    def test_endpoint_allowed(self):
        with self.assertRaises(ValueError):
            rb.engine_request("/api/jobs/abc/cancel", "")
        with patch.object(rb.urllib.request, "build_opener", side_effect=OSError("offline")):
            with self.assertRaises(OSError):
                rb.engine_request("/api/jobs/abcdefgh12/finish", "", b"{}", "application/json")

    def test_finish_request_only_for_swap_jobs(self):
        seen = []

        def request(path, token, body=None, ctype=None, extra=None, timeout=60):
            seen.append(path)
            return 202, {}, b"{}"
        self.assertTrue(rb.finish_engine_job(request, "t", "abcdefgh12", "swap"))
        self.assertFalse(rb.finish_engine_job(request, "t", "abcdefgh12", "redraw"))
        self.assertFalse(rb.finish_engine_job(request, "t", None, "swap"))
        self.assertEqual(seen, ["/api/jobs/abcdefgh12/finish"])

    def test_finish_request_never_raises(self):
        def request(*_a, **_k):
            raise OSError("down")
        self.assertFalse(rb.finish_engine_job(request, "t", "abcdefgh12", "swap"))

    def test_replay_reports_the_job_id(self):
        seen = []

        def request(path, token, body=None, ctype=None, extra=None, timeout=60):
            if path == "/api/face-swap":
                return 202, {}, json.dumps({"job_id": "abcdefgh12"}).encode()
            raise KeyboardInterrupt
        with patch.object(rb, "load_case", return_value=(b"x", "multipart/form-data; boundary=a", {})), \
                patch.object(rb, "replay_body", return_value=(b"x", "multipart/form-data; boundary=a")):
            with self.assertRaises(KeyboardInterrupt):
                rb.replay("kar", "hizli", request, "t", sleep=lambda _s: None, on_job=seen.append)
        self.assertEqual(seen, ["abcdefgh12"])


if __name__ == "__main__":
    unittest.main()
