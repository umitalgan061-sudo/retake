"""R141: a job is refused up front when the disk where it writes is nearly
full, instead of failing half-way. An unreadable disk never blocks a job."""
from __future__ import annotations

import io
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools import facefusion_local_server as srv

MB = 1024 * 1024


def usage(free_mb):
    return lambda folder: SimpleNamespace(total=500_000 * MB, used=0, free=free_mb * MB)


class LowDiskTest(unittest.TestCase):
    def test_minimum_is_bounded_and_overridable(self):
        with patch.dict("os.environ", {"RETAKE_MIN_FREE_DISK_MB": ""}):
            self.assertEqual(srv.min_free_disk_mb(), 2048)
        with patch.dict("os.environ", {"RETAKE_MIN_FREE_DISK_MB": "10"}):
            self.assertEqual(srv.min_free_disk_mb(), 512)
        with patch.dict("os.environ", {"RETAKE_MIN_FREE_DISK_MB": "999999"}):
            self.assertEqual(srv.min_free_disk_mb(), 51200)
        with patch.dict("os.environ", {"RETAKE_MIN_FREE_DISK_MB": "abc"}):
            self.assertEqual(srv.min_free_disk_mb(), 2048)

    def test_refusal_only_below_the_minimum(self):
        with patch.dict("os.environ", {"RETAKE_MIN_FREE_DISK_MB": ""}):
            self.assertIsNone(srv.low_disk_refusal(usage(5000), folders=("a",)))
            message = srv.low_disk_refusal(usage(900), folders=("a",))
            self.assertIn("Diskte yer az", message)
            self.assertIn("2048 MB", message)
            self.assertIn("900 MB", message)
            self.assertIn("silinmedi", message)

    def test_an_unreadable_disk_never_blocks(self):
        def broken(folder):
            raise OSError("no drive")
        self.assertIsNone(srv.free_disk_mb("x", broken))
        self.assertIsNone(srv.low_disk_refusal(broken, folders=("x",)))

    def test_both_job_endpoints_refuse_with_507_before_taking_the_gpu(self):
        class Fake(srv.RetakeFaceFusionHandler):
            def __init__(self, path):
                self.path = path
                self.headers = {"Content-Length": "2", "Content-Type": "multipart/form-data; boundary=x"}
                self.rfile = io.BytesIO(b"{}")
                self.sent = []

            def _host_allowed(self):
                return True

            def _origin_allowed(self, required=False):
                return True

            def _paired(self):
                return True

            def _send_json(self, status, payload):
                self.sent.append((status, payload))

        for path in ("/api/face-swap", "/api/generate"):
            handler = Fake(path)
            with patch.object(srv, "low_disk_refusal", return_value="Diskte yer az: test"):
                handler.do_POST()
            self.assertEqual(handler.sent[0][0], 507, path)
            self.assertTrue(handler.sent[0][1]["low_disk"])
            self.assertFalse(srv.INFERENCE_LOCK.locked(), path)

    def test_health_reports_free_space_and_the_minimum(self):
        source = srv.Path(srv.__file__).read_text(encoding="utf-8")
        self.assertIn('"disk_free_mb": (lambda free: round(free) if free is not None else None)(free_disk_mb()),', source)
        self.assertIn('"disk_min_mb": min_free_disk_mb(),', source)
        # The check comes before the GPU lock in both endpoints.
        swap = source[source.index('if self.path != "/api/face-swap":'):]
        self.assertLess(swap.index("low_disk_refusal()"), swap.index("INFERENCE_LOCK.acquire"))
        generate = source[source.index("def _generate(self)"):]
        self.assertLess(generate.index("low_disk_refusal()"), generate.index("INFERENCE_LOCK.acquire"))


if __name__ == "__main__":
    unittest.main()
