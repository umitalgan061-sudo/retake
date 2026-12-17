"""R103: per-stage resource attribution and the estimated bottleneck (report only)."""
from __future__ import annotations

import unittest
from pathlib import Path

from tools import benchmark_catalog as bc
from tools import job_telemetry as jt
from tools import retake_benchmark as rb

ROOT = Path(__file__).resolve().parents[1]


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def sampler_with(script, stage_source=True):
    """script: list of (stage, gpu util, cpu %, ram used); RAM total 32000, VRAM total 16000."""
    state = {"i": 0, "cpu": (0, 0)}

    def stage():
        return script[min(state["i"], len(script) - 1)][0]

    def gpu():
        return {"name": "RTX A4000", "total": 16000.0, "used": 9000.0 + state["i"], "util": script[state["i"]][1]}

    def cpu():
        total, busy = state["cpu"]
        share = script[state["i"]][2]
        state["cpu"] = (total + 100, busy + share)
        return state["cpu"]

    sampler = jt.ResourceSampler(gpu=gpu, memory=lambda: (32000.0, script[state["i"]][3]), cpu=cpu,
                                 process=lambda: None, commit=lambda: None,
                                 stage=stage if stage_source else None)
    sampler._previous_cpu = (0, 0)
    for index in range(len(script)):
        state["i"] = index
        sampler.sample()
    return sampler


class ClassifyTest(unittest.TestCase):
    def bucket(self, n, util=None, cpu=None, high=0):
        return {"n": n, "gpu_n": n if util is not None else 0, "util_sum": (util or 0) * n,
                "cpu_n": n if cpu is not None else 0, "cpu_sum": (cpu or 0) * n, "ram_n": n, "ram_high": high}

    def test_classes(self):
        self.assertEqual(jt.classify_stage(self.bucket(2, 90, 10)), "few")
        self.assertEqual(jt.classify_stage(self.bucket(10, 90, 10)), "gpu")
        self.assertEqual(jt.classify_stage(self.bucket(10, 10, 80)), "cpu")
        self.assertEqual(jt.classify_stage(self.bucket(10, 10, 10)), "wait")
        self.assertEqual(jt.classify_stage(self.bucket(10, 50, 50)), "mixed")
        self.assertEqual(jt.classify_stage(self.bucket(10, 95, 10, high=6)), "memory")
        self.assertEqual(jt.classify_stage(self.bucket(10)), "few")  # nothing measured is never "good"


class StageHeaderTest(unittest.TestCase):
    def test_samples_are_filed_by_stage(self):
        script = [("identity", 5, 10, 20000)] * 6 + [("realism", 92, 15, 20000)] * 4 + [(None, 0, 5, 20000)] * 3
        header = jt.ResourceSampler.stage_header(sampler_with(script))
        self.assertTrue(header.startswith("v1;identity=n:6,gpu:5,gpu_max:5,idle:100,vram:9005,cpu:10"), header)
        self.assertIn("bound:wait", header.split(";")[1])
        self.assertIn("realism=n:4,gpu:92", header)
        self.assertIn("bound:gpu", header.split(";")[2])
        self.assertIn("between=n:3", header)
        self.assertIn(";gpu_idle=69;samples=13;", header)

    def test_unmeasured_is_reported_not_zero(self):
        self.assertEqual(sampler_with([("identity", 5, 5, 1)], stage_source=False).stage_header(),
                         "v1;status=unmeasured:no-stage-source")
        empty = jt.ResourceSampler(stage=lambda: "identity")
        self.assertEqual(empty.stage_header(), "v1;status=unmeasured:no-sample")

    def test_bucket_count_is_bounded_and_bad_keys_go_outside(self):
        script = [(f"stage-{chr(97 + i)}", 50, 50, 1) for i in range(20)] + [("Bad Key;x", 1, 1, 1)]
        sampler = sampler_with(script)
        self.assertLessEqual(len(sampler.stages), jt.MAX_STAGE_BUCKETS)
        self.assertIn("between", sampler.stages)
        self.assertNotIn(";x", sampler.stage_header().replace(";gpu_idle", ""))

    def test_a_broken_stage_source_never_breaks_sampling(self):
        def boom():
            raise RuntimeError("x")
        sampler = jt.ResourceSampler(gpu=lambda: None, memory=lambda: (100.0, 10.0), cpu=lambda: None,
                                     process=lambda: None, commit=lambda: None, stage=boom)
        sampler.sample()
        self.assertEqual(sampler.ram, [10.0])
        self.assertEqual(sampler.stages["between"]["n"], 1)

    def test_clock_exposes_current_stage(self):
        clock = jt.StageClock(clock=FakeClock())
        self.assertIsNone(clock.current)
        clock.stage(1)
        self.assertEqual(clock.current, "identity")
        clock.header()
        self.assertIsNone(clock.current)


class LabTest(unittest.TestCase):
    HEADER = ("v1;identity=n:40,gpu:12,gpu_max:60,idle:70,vram:9800,cpu:14,cpu_max:30,ram:21000,high:0,bound:wait;"
              "realism=n:20,gpu:88,gpu_max:99,idle:5,vram:12000,cpu:20,cpu_max:40,ram:22000,high:0,bound:gpu;"
              "gpu_idle=48;samples=60;interval=2")

    def test_summary_and_report_line(self):
        s = bc.summarize({"X-Retake-Stage-Resources": self.HEADER})
        self.assertEqual(s["gpu_idle"], 48)
        self.assertEqual(s["bottlenecks"]["identity"]["bound"], "wait")
        self.assertTrue(s["features"]["R103 aşama darboğazı"])
        line = rb.describe_bottlenecks(s)
        self.assertTrue(line.startswith("Darboğaz tahmini: kimlik geçişi GPU %12, %70 boşta → GPU ve CPU düşük"), line)
        self.assertIn("fotogerçekçilik GPU %88, %5 boşta → GPU yoğun", line)
        self.assertIn("%48'inde %20 kullanımın altında", line)

    def test_malformed_header_gives_nothing(self):
        s = bc.summarize({"X-Retake-Stage-Resources": "v1;identity=n:4,bound:fast;gpu_idle=900"})
        self.assertEqual(s["bottlenecks"], {})
        self.assertIsNone(s["gpu_idle"])
        self.assertEqual(rb.describe_bottlenecks(s), "")


class WiringTest(unittest.TestCase):
    def test_server_wiring(self):
        src = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertEqual(src.count("ResourceSampler(stage=lambda: clock.current).start()"), 2)
        self.assertIn('headers["X-Retake-Stage-Resources"] = sampler.stage_header()[:900]', src)
        self.assertIn("X-Retake-Resources, X-Retake-Stage-Resources, ", src)


if __name__ == "__main__":
    unittest.main()
