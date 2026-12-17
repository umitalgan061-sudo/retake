"""R104: memory budget before heavy steps (shadow by default, bounded guard behind a flag)."""
from __future__ import annotations

import unittest
from pathlib import Path

from tools import benchmark_catalog as bc
from tools import memory_budget as mb
from tools import retake_benchmark as rb

ROOT = Path(__file__).resolve().parents[1]


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def budget(free_ram, free_commit=None, enabled=False, environ=None, clock=None):
    """free_ram: list consumed one reading per call (last value repeats)."""
    state = {"i": 0}
    clock = clock or Clock()

    def memory():
        value = free_ram[min(state["i"], len(free_ram) - 1)]
        state["i"] += 1
        return None if value is None else (32000.0, 32000.0 - value)

    commit = (lambda: None) if free_commit is None else (lambda: (40000.0, 40000.0 - free_commit))
    return mb.MemoryBudget(enabled=enabled, memory=memory, commit=commit, sleep=clock.sleep, clock=clock,
                           environ=environ or {}), clock


class ShadowTest(unittest.TestCase):
    def test_shadow_never_waits_and_reports_what_it_would_do(self):
        b, clock = budget([9000, 1800, 9000])
        self.assertEqual(b.checkpoint("facefusion"), "ok")
        self.assertEqual(b.checkpoint("realism"), "would-wait")
        self.assertEqual(b.checkpoint("facefusion"), "ok")
        self.assertEqual(clock.now, 0.0)
        self.assertEqual(b.header(), "v1;mode=shadow;checks=3;low=1;would_wait=1;min_free_ram=1800;"
                                     "threshold_ram=3072;threshold_commit=4096;steps=facefusion:2,realism:1;"
                                     "low_steps=realism:1")

    def test_commit_alone_can_be_low(self):
        b, _ = budget([9000], free_commit=2000)
        self.assertEqual(b.checkpoint("realism"), "would-wait")
        self.assertIn("min_free_commit=2000", b.header())

    def test_unmeasured_is_not_ok(self):
        b, _ = budget([None])
        self.assertEqual(b.checkpoint("realism"), "unmeasured")
        self.assertEqual(b.header(), "v1;mode=shadow;checks=1;status=unmeasured")
        self.assertEqual(mb.MemoryBudget(enabled=False, environ={}).header(), "v1;mode=shadow;checks=0;status=no-heavy-step")

    def test_failures_never_raise(self):
        def boom():
            raise OSError("x")
        b = mb.MemoryBudget(enabled=True, memory=boom, commit=boom, environ={})
        self.assertEqual(b.checkpoint("realism"), "unmeasured")
        self.assertEqual(b.checkpoint("Bad;Label"), "unmeasured")
        self.assertEqual(b.header(), "v1;mode=guard;checks=2;status=unmeasured")
        self.assertEqual(b.labels, {"realism": 1, "step": 1})


class GuardTest(unittest.TestCase):
    def test_flag_is_off_by_default(self):
        self.assertFalse(mb.guard_enabled({}))
        self.assertFalse(mb.guard_enabled({"RETAKE_MEMORY_GUARD": "yes"}))
        self.assertTrue(mb.guard_enabled({"RETAKE_MEMORY_GUARD": "1"}))
        self.assertFalse(mb.MemoryBudget(environ={}).enabled)

    def test_guard_waits_until_memory_recovers(self):
        b, clock = budget([1500, 1500, 2000, 5000], enabled=True)
        self.assertEqual(b.checkpoint("realism"), "recovered")
        self.assertAlmostEqual(clock.now, 9.0)
        self.assertIn("mode=guard;checks=1;low=1;recovered=1;continued_low=0;waited_s=9", b.header())

    def test_guard_wait_is_bounded_then_continues(self):
        b, clock = budget([1000], enabled=True, environ={"RETAKE_MEMORY_GUARD_WAIT_S": "30"})
        self.assertEqual(b.checkpoint("facefusion"), "continued-low")
        self.assertAlmostEqual(clock.now, 30.0)
        self.assertIn("continued_low=1;waited_s=30", b.header())

    def test_settings_are_bounded(self):
        b, _ = budget([1], enabled=True, environ={"RETAKE_MEMORY_GUARD_WAIT_S": "99999", "RETAKE_MEMORY_GUARD_FREE_MB": "-5"})
        self.assertEqual(b.wait_max, 600.0)
        self.assertEqual(b.free_ram_mb, mb.FREE_RAM_MB)

    def test_module_hook_is_a_no_op_outside_a_job(self):
        mb.activate(None)
        self.assertEqual(mb.checkpoint("realism"), "inactive")
        b, _ = budget([9000])
        mb.activate(b)
        try:
            self.assertEqual(mb.checkpoint("realism"), "ok")
        finally:
            mb.activate(None)


class LabAndWiringTest(unittest.TestCase):
    def test_lab_reads_the_header(self):
        headers = {"X-Retake-Memory-Budget": "v1;mode=shadow;checks=9;low=2;would_wait=2;min_free_ram=1810;"
                                             "threshold_ram=3072;threshold_commit=4096;steps=facefusion:7,realism:2;low_steps=realism:2",
                   "X-Retake-Quality-Revision": "portrait-quality-20261216-r107"}
        s = bc.summarize(headers)
        self.assertEqual((s["memory_checks"], s["memory_low"], s["memory_mode"]), (9, 2, "shadow"))
        self.assertTrue(s["features"]["R104 bellek bütçesi"])
        lines = rb.describe_row(1, {"case": "kar", "status": "done", "seconds": 60, "headers": headers}, None)
        self.assertIn("bellek eşiği altında 2/9 ağır adım (gölge)", lines[0])

    def test_server_wiring(self):
        src = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertEqual(src.count("    budget = MemoryBudget()  # R104: shadow by default"), 2)
        self.assertEqual(src.count("activate_memory_budget(None)"), 2)
        for label in ("facefusion", "enhancer", "realism"):
            self.assertIn(f'memory_checkpoint("{label}")', src)
        self.assertEqual(src.count("job_telemetry_headers(clock, sampler, server, budget)"), 2)
        self.assertIn("X-Retake-Stage-Resources, X-Retake-Memory-Budget, ", src)
        guard = (ROOT / "tools" / "memory_budget.py").read_text(encoding="utf-8")
        for forbidden in (".terminate(", ".kill(", "os.kill", "taskkill", "SetPriority", "PagingFiles", "winreg",
                          "subprocess"):
            self.assertNotIn(forbidden, guard)


if __name__ == "__main__":
    unittest.main()
