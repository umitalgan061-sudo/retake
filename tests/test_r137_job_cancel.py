"""R137: a running job can be cancelled. The flag is checked only at safe
points (stage callbacks), the job ends with no result, every cleanup still
runs and the GPU lock is released. Never asked: identical to before."""
from __future__ import annotations

import io
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools import facefusion_local_server as srv
from tools.retake_cache import PassCache


class FakeHandler(srv.RetakeFaceFusionHandler):
    def __init__(self, path, body=b"{}"):
        self.path = path
        self.headers = {"Content-Length": str(len(body))}
        self.rfile = io.BytesIO(body)
        self.sent = []

    def _send_json(self, status, payload):
        self.sent.append((status, payload))


def server():
    return SimpleNamespace(facefusion_dir=Path("."), face_swapper_pixel_boost="1024x1024",
                           face_enhancer_enabled=False, pass_cache=PassCache())


class CancelRunTest(unittest.TestCase):
    def tearDown(self):
        with srv.JOBS_LOCK:
            srv.JOBS.clear()
        if srv.INFERENCE_LOCK.locked():
            srv.INFERENCE_LOCK.release()

    def run_with(self, fake_search):
        job = srv.create_job()
        self.assertTrue(srv.INFERENCE_LOCK.acquire(blocking=False))
        engine = server()
        with patch.object(srv, "run_ultra_search", side_effect=fake_search):
            srv.run_job(job, engine, ())
        return job, engine

    def test_cancel_at_the_next_stage_delivers_nothing_and_cleans_up(self):
        seen = []

        def fake_search(*args, **kwargs):
            progress = args[4]
            progress(0)
            seen.append(0)
            args_job = job_ref[0]
            args_job["cancel_requested"] = True
            progress(1)  # the next safe point
            seen.append(1)
            return b"never", {}
        job_ref = []
        original = srv.create_job

        def create():
            made = original()
            job_ref.append(made)
            return made
        with patch.object(srv, "create_job", create):
            job, engine = self.run_with(fake_search)
        self.assertEqual(seen, [0])
        self.assertEqual(job["status"], "error")
        self.assertIs(job["cancelled"], True)
        self.assertEqual(job["error"], srv.JOB_CANCELLED_TEXT)
        self.assertNotIn("result", job)
        self.assertFalse(srv.INFERENCE_LOCK.locked())
        self.assertTrue(engine.last_job_cleanup["ok"])

    def test_cancel_is_not_swallowed_by_candidate_error_handlers(self):
        def fake_search(*args, **kwargs):
            try:
                srv.raise_if_cancelled({"cancel_requested": True})
            except Exception:  # what a per-candidate handler does
                return b"swallowed", {}
            return b"unreachable", {}
        with self.assertRaises(srv.JobCancelled):
            fake_search()

    def test_hold_judge_and_phase_callbacks_are_safe_points(self):
        for hook in ("on_hold", "on_judge", "on_phase", "on_finalist"):
            with self.subTest(hook=hook):
                holder = []

                def fake_search(*args, **kwargs):
                    holder[0]["cancel_requested"] = True
                    callback = kwargs[hook]
                    if hook == "on_hold":
                        callback(10.0)
                    elif hook == "on_phase":
                        callback("refine", 1, 2)
                    else:
                        callback()
                    return b"never", {}
                original = srv.create_job
                with patch.object(srv, "create_job", lambda: holder.append(original()) or holder[0]):
                    job, _ = self.run_with(fake_search)
                self.assertIs(job.get("cancelled"), True)
                self.assertFalse(srv.INFERENCE_LOCK.locked())

    def test_not_asked_is_unchanged(self):
        job, _ = self.run_with(lambda *a, **k: (a[4](0), (b"result", {}))[1])
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["result"], b"result")
        self.assertNotIn("cancelled", job)


class CancelEndpointTest(unittest.TestCase):
    def setUp(self):
        self.saved = dict(srv.JOBS)
        srv.JOBS.clear()

    def tearDown(self):
        srv.JOBS.clear()
        srv.JOBS.update(self.saved)

    def cancel(self, job):
        srv.JOBS[job["id"]] = job
        handler = FakeHandler(f"/api/jobs/{job['id']}/cancel")
        handler._cancel_job(job["id"])
        return handler.sent[-1]

    def test_running_swap_and_redraw_jobs_accept(self):
        for job in ({"id": "abcdefgh21", "status": "running"},
                    {"id": "abcdefgh22", "status": "queued", "generative": {"x": 1}}):
            with self.subTest(job=job["id"]):
                status, payload = self.cancel(job)
                self.assertEqual(status, 202)
                self.assertEqual(payload["cancel"], "requested")
                self.assertIs(job["cancel_requested"], True)

    def test_finished_and_unknown_jobs_refuse(self):
        job = {"id": "abcdefgh23", "status": "done", "result": b"kept"}
        status, _ = self.cancel(job)
        self.assertEqual(status, 409)
        self.assertNotIn("cancel_requested", job)
        self.assertEqual(job["result"], b"kept")
        handler = FakeHandler("/api/jobs/zzzzzzzz99/cancel")
        handler._cancel_job("zzzzzzzz99")
        self.assertEqual(handler.sent[-1][0], 404)

    def test_route_is_behind_the_pairing_checks_and_advertised(self):
        source = Path(srv.__file__).read_text(encoding="utf-8")
        post = source[source.index("    def do_POST(self) -> None:"):]
        self.assertLess(post.index("if not self._paired():"), post.index("self._cancel_job("))
        self.assertIn('"job_cancel": True', source)
        self.assertIn('except JobCancelled:\n        remember_redraw_evidence(server, "cancelled", {})', source)
        self.assertIn('def progress(step: int, text: str) -> None:\n        raise_if_cancelled(job)', source)
        self.assertIn('"cancel_requested": job.get("cancel_requested") is True', source)


if __name__ == "__main__":
    unittest.main()
