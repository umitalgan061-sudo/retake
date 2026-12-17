import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools import facefusion_local_server as srv
from tools import job_telemetry as telemetry


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


class StageClockTest(unittest.TestCase):
    def test_segments_are_summed_per_stage_and_repeats_are_not_new_entries(self):
        tick = FakeClock()
        clock = telemetry.StageClock(clock=tick, queued=0.25)
        clock.phase("analysis")
        tick.now += 0.4
        clock.stage(1)          # identity
        tick.now += 60
        clock.stage(1)          # the same stage reported again: no new entry
        tick.now += 20
        clock.stage(5)          # realism
        tick.now += 30
        clock.stage(8)          # round 2 identity (8 % 7 == 1)
        tick.now += 50
        clock.phase("realism")  # the realism finalist
        tick.now += 95
        header = clock.header()
        self.assertEqual(header, "v1;identity=130.0x2;realism-final=95.0x1;realism=30.0x1;analysis=0.4x1;"
                                 "queue=0.2;total=255.4")

    def test_unknown_phase_is_not_attributed_to_the_previous_stage(self):
        tick = FakeClock()
        clock = telemetry.StageClock(clock=tick)
        clock.stage(0)
        tick.now += 5
        clock.phase("input-matched")  # a note, not a stage: time goes nowhere
        tick.now += 100
        self.assertEqual(clock.header(), "v1;references=5.0x1;queue=0.0;total=105.0")


class GpuQueryTest(unittest.TestCase):
    def run_with(self, stdout, returncode=0):
        runner = lambda *args, **kwargs: SimpleNamespace(returncode=returncode, stdout=stdout)
        with patch.object(telemetry.shutil, "which", return_value="nvidia-smi"):
            return telemetry.query_gpu(runner)

    def test_parses_the_first_gpu(self):
        reading = self.run_with("NVIDIA GeForce RTX 4070, 12282, 9150, 87\nOther, 1, 1, 1\n")
        self.assertEqual(reading, {"name": "NVIDIA GeForce RTX 4070", "total": 12282.0, "used": 9150.0, "util": 87.0})

    def test_bad_output_is_no_reading(self):
        for stdout in ("", "RTX, 12282, N/A, 87", "RTX, 100, 200, 5", "RTX, 12282, 9150", "RTX, 0, 0, 0"):
            with self.subTest(stdout=stdout):
                self.assertIsNone(self.run_with(stdout))
        self.assertIsNone(self.run_with("RTX, 12282, 9150, 87", returncode=9))

    def test_name_is_reduced_to_safe_characters(self):
        reading = self.run_with("RTX;<b>4070</b>, 12282, 1, 1")
        self.assertEqual(reading["name"], "RTXb4070b")

    def test_missing_binary(self):
        with patch.object(telemetry.shutil, "which", return_value=None):
            self.assertIsNone(telemetry.query_gpu())


class ResourceSamplerTest(unittest.TestCase):
    def test_peak_and_mean_are_reported(self):
        readings = iter([1000, 5000, 3000])
        sampler = telemetry.ResourceSampler(
            gpu=lambda: {"name": "RTX 4070", "total": 12282.0, "used": float(next(readings)), "util": 50.0},
            memory=lambda: (32000.0, 16000.0), cpu=lambda: None, process=lambda: None, commit=lambda: None)
        for _ in range(3):
            sampler.sample()
        self.assertEqual(sampler.header(), "v1;gpu=RTX 4070;vram_total=12282;vram_peak=5000;vram_mean=3000;"
                                           "util_mean=50;ram_total=32000;ram_peak=16000;ram_mean=16000;ram_high=0;"
                                           "retake=unmeasured;cpu=unmeasured;samples=3;interval=2")

    def test_nothing_measured_says_unmeasured(self):
        sampler = telemetry.ResourceSampler(gpu=lambda: None, memory=lambda: None, process=lambda: None,
                                            commit=lambda: None)
        sampler.sample()
        self.assertEqual(sampler.header(),
                         "v1;vram=unmeasured:no-reading;ram=unmeasured;retake=unmeasured;cpu=unmeasured;samples=0;interval=2")

    def test_a_hanging_nvidia_smi_stops_gpu_queries_but_keeps_ram(self):
        calls = []

        def gpu():
            calls.append(1)
            raise telemetry.subprocess.TimeoutExpired("nvidia-smi", 5)
        sampler = telemetry.ResourceSampler(gpu=gpu, memory=lambda: (8000.0, 4000.0))
        sampler.sample()
        sampler.sample()
        self.assertEqual(len(calls), 1)
        self.assertIn("vram=unmeasured:error:TimeoutExpired", sampler.header())
        self.assertIn("ram_peak=4000", sampler.header())

    def test_thread_samples_and_stops(self):
        sampler = telemetry.ResourceSampler(interval=0.05, gpu=lambda: None, memory=lambda: (8000.0, 2000.0))
        sampler.start()
        sampler.stop()
        self.assertGreaterEqual(len(sampler.ram), 1)
        self.assertFalse(sampler._thread.is_alive())

    def test_can_be_switched_off(self):
        with patch.dict(os.environ, {"RETAKE_RESOURCE_SAMPLING": "0"}):
            sampler = telemetry.ResourceSampler().start()
        sampler.stop()
        self.assertIn("vram=unmeasured:disabled", sampler.header())

    @unittest.skipUnless(sys.platform.startswith("linux"), "reads /proc/meminfo")
    def test_system_memory_on_this_machine(self):
        total, used = telemetry.system_memory()
        self.assertGreater(total, 0)
        self.assertLessEqual(used, total)


class CpuTelemetryTest(unittest.TestCase):
    def test_linux_ticks_do_not_double_count_guest(self):
        self.assertEqual(telemetry.parse_linux_cpu_times("cpu 100 20 30 400 50 5 6 7 10 2"), (618, 168))
        for line in ("", "cpu0 1 2 3 4", "cpu 1 2 3", "cpu 1 2 bad 4", "cpu 1 2 3 -4"):
            self.assertIsNone(telemetry.parse_linux_cpu_times(line))

    def test_interval_percent_and_counter_resets(self):
        self.assertEqual(telemetry.cpu_percent((100, 40), (200, 100)), 60.0)
        for prior, now in ((None, (200, 100)), ((200, 100), (100, 40)),
                           ((100, 40), (100, 40)), ((100, 40), (200, 150))):
            self.assertIsNone(telemetry.cpu_percent(prior, now))

    def test_cpu_peak_mean_and_bounded_samples_without_ram(self):
        times = iter([(100, 30), (200, 50), (300, 130)])
        sampler = telemetry.ResourceSampler(cpu=lambda: next(times), memory=lambda: None,
            gpu=lambda: {"name": "GPU", "total": 8000., "used": 1000., "util": 5.})
        with patch.object(telemetry, "MAX_SAMPLES", 3):
            for _ in range(10):
                sampler.sample()
        self.assertEqual(sampler._attempts, 3)
        self.assertEqual(len(sampler.vram), 3)
        self.assertIn("cpu_mean=50;cpu_peak=80;cpu_samples=2", sampler.header())
        self.assertIn("ram=unmeasured", sampler.header())

    @unittest.skipUnless(sys.platform.startswith("linux") or sys.platform == "win32", "supported OS")
    def test_real_counters(self):
        total, busy = telemetry.system_cpu_times()
        self.assertGreater(total, 0)
        self.assertTrue(0 <= busy <= total)


class BenchmarkReadsTelemetryTest(unittest.TestCase):
    def test_engine_peaks_and_seconds_are_recorded_and_user_values_win(self):
        from tools import quality_benchmark as qb
        from tests.test_r55_quality_benchmark import REPORT
        report = REPORT.replace("x-retake-skin-tone: redder\n",
                                "x-retake-stage-timing: v1;identity=182.4x6;queue=0.0;total=643.1\n"
                                "x-retake-resources: v1;gpu=RTX;vram_total=12282;vram_peak=11020;ram_total=32000;"
                                "ram_peak=21000;samples=9;interval=2\n")
        metrics = qb.build_record(report, "sofa-16dec", "small-face", recorded_at=0)["metrics"]
        self.assertEqual((metrics["engine_seconds"], metrics["peak_vram_mb"], metrics["peak_ram_mb"]),
                         (643.1, 11020.0, 21000.0))
        mine = qb.build_record(report, "sofa-16dec", "small-face", peak_vram_mb=9000, recorded_at=0)["metrics"]
        self.assertEqual(mine["peak_vram_mb"], 9000.0)
        unmeasured = report.replace("vram_peak=11020;", "")
        self.assertIsNone(qb.build_record(unmeasured, "sofa-16dec", "small-face", recorded_at=0)["metrics"]["peak_vram_mb"])


class EngineWiringTest(unittest.TestCase):
    def test_a_failing_sampler_never_breaks_the_job_headers(self):
        class Broken:
            def stop(self):
                raise RuntimeError("boom")
        headers = srv.job_telemetry_headers(telemetry.StageClock(), Broken())
        self.assertEqual(headers["X-Retake-Resources"], "v1;status=error:RuntimeError")
        self.assertTrue(headers["X-Retake-Stage-Timing"].startswith("v1;"))

    def test_swap_job_reports_stage_timing_and_resources(self):
        def search(facefusion_dir, boost, enhancer, parsed, progress, *args, **kwargs):
            progress(0)
            progress(1)
            kwargs["on_phase"]("refine", 1, 2)
            return b"result", {"X-Retake-Similarity": "0.9"}
        server = SimpleNamespace(facefusion_dir=Path("."), face_swapper_pixel_boost="1024x1024",
                                 face_enhancer_enabled=False)
        job = srv.create_job()
        self.assertTrue(srv.INFERENCE_LOCK.acquire(blocking=False))
        sampler = telemetry.ResourceSampler(gpu=lambda: None, memory=lambda: (8000.0, 3000.0))
        with patch.object(srv, "run_ultra_search", side_effect=search), \
                patch.object(srv, "ResourceSampler", return_value=sampler):
            srv.run_job(job, server, ())
        self.assertEqual(job["status"], "done")
        self.assertRegex(job["headers"]["X-Retake-Stage-Timing"],
                         r"^v1;(?=.*references=\d+\.\dx1)(?=.*identity=\d+\.\dx1)(?=.*refine=\d+\.\dx1).*total=\d+\.\d$")
        self.assertIn("ram_peak=3000", job["headers"]["X-Retake-Resources"])
        self.assertFalse(srv.INFERENCE_LOCK.locked())
        with srv.JOBS_LOCK:
            srv.JOBS.clear()

    def test_headers_are_exposed_to_the_browser(self):
        source = Path(srv.__file__).read_text(encoding="utf-8")
        self.assertIn("X-Retake-Stage-Timing, X-Retake-Resources", source)


if __name__ == "__main__":
    unittest.main()
