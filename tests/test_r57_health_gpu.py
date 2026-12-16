import unittest
from types import SimpleNamespace

from tools import facefusion_local_server as srv
from tools import job_telemetry as telemetry


class GpuSnapshotTest(unittest.TestCase):
    def setUp(self):
        telemetry._SNAPSHOT.update(at=-1e9, value=None)

    def test_polling_health_reuses_one_reading_for_15_seconds(self):
        calls, now = [], [1000.0]

        def query():
            calls.append(now[0])
            return {"name": "RTX 4070", "total": 12282.0, "used": 4000.0, "util": 20.0}
        first = telemetry.gpu_snapshot(query, clock=lambda: now[0])
        now[0] += 10
        telemetry.gpu_snapshot(query, clock=lambda: now[0])
        self.assertEqual(len(calls), 1)
        now[0] += 6
        telemetry.gpu_snapshot(query, clock=lambda: now[0])
        self.assertEqual(len(calls), 2)
        self.assertEqual(first, {"measured": True, "name": "RTX 4070", "vram_total_mb": 12282, "vram_used_mb": 4000,
                                 "vram_free_mb": 8282, "utilization": 20, "scope": "device"})

    def test_no_reading_or_error_is_unmeasured(self):
        self.assertEqual(telemetry.gpu_snapshot(lambda: None, clock=lambda: 0.0), {"measured": False})
        telemetry._SNAPSHOT.update(at=-1e9, value=None)

        def broken():
            raise OSError("nvidia-smi")
        self.assertEqual(telemetry.gpu_snapshot(broken, clock=lambda: 0.0), {"measured": False})


class LastJobTelemetryTest(unittest.TestCase):
    def test_finished_job_keeps_short_values_for_health(self):
        server = SimpleNamespace()
        clock = telemetry.StageClock()
        sampler = telemetry.ResourceSampler(gpu=lambda: None, memory=lambda: (8000.0, 2000.0))
        sampler.sample()
        headers = srv.job_telemetry_headers(clock, sampler, server)
        self.assertEqual(server.last_job_telemetry["resources"], headers["X-Retake-Resources"])
        self.assertIsInstance(server.last_job_telemetry["total_seconds"], float)
        self.assertRegex(server.last_job_telemetry["finished_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")


if __name__ == "__main__":
    unittest.main()
