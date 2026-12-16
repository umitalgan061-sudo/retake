"""R53: every swap job carries the shadow-mode photo profile and plan; a
failing analysis never fails or changes the job."""
from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import cv2
import numpy as np

from tools import facefusion_local_server as srv
from tests.test_r53_image_intelligence import textured, mesh


def parsed_request():
    ok, data = cv2.imencode(".png", textured())
    metadata = {"faceBounds": {"x": 64.0, "y": 64.0, "width": 256.0, "height": 256.0},
                "targetLandmarks": mesh(), "qualityDepth": "deep"}
    return (data.tobytes(), [], ".png", [], b"", ".png", metadata)


class EngineProfileTest(unittest.TestCase):
    def run_one(self, parsed, **patches):
        server = SimpleNamespace(facefusion_dir=Path("."), face_swapper_pixel_boost="1024x1024",
                                 face_enhancer_enabled=False, realism={"python": "p"}, nim_editors={})
        job = srv.create_job()
        self.assertTrue(srv.INFERENCE_LOCK.acquire(blocking=False))
        seen = {}
        def search(*args, **kwargs):
            seen["parsed"] = args[3]
            return b"result", {"X-Retake-Similarity": "0.8100"}
        with patch.object(srv, "run_ultra_search", side_effect=search):
            for name, value in patches.items():
                patcher = patch.object(srv, name, value); patcher.start(); self.addCleanup(patcher.stop)
            srv.run_job(job, server, parsed)
        with srv.JOBS_LOCK:
            srv.JOBS.clear()
        return job, seen

    def test_job_headers_carry_profile_and_advisory_plan(self):
        job, seen = self.run_one(parsed_request())
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["headers"]["X-Retake-Similarity"], "0.8100")
        self.assertTrue(job["headers"]["X-Retake-Photo-Profile"].startswith("v1;status=ok;face=256;"))
        plan = job["headers"]["X-Retake-Plan"]
        self.assertIn("mode=shadow", plan)
        self.assertIn("realism", plan, "configured realism is offered to the plan")
        self.assertNotIn("flux_redraw", plan, "FLUX is not configured on this server")

    def test_the_search_receives_the_request_unchanged(self):
        request = parsed_request()
        _, seen = self.run_one(request)
        self.assertIs(seen["parsed"], request)

    def test_analysis_failure_never_fails_the_job(self):
        def broken(*args, **kwargs):
            raise MemoryError("analysis")
        job, _ = self.run_one(parsed_request(), analyze_target=broken)
        self.assertEqual(job["status"], "done")
        self.assertEqual(job["headers"]["X-Retake-Photo-Profile"], "v1;status=error:MemoryError")

    def test_headers_are_exposed_to_the_browser(self):
        source = Path(srv.__file__).read_text(encoding="utf-8").split("Access-Control-Expose-Headers", 1)[1]
        self.assertIn("X-Retake-Photo-Profile, X-Retake-Plan,", source)


if __name__ == "__main__":
    unittest.main()
