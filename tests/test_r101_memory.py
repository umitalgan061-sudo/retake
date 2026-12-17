"""R101: Retake's own process memory beside the system RAM figure (report only)."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import job_telemetry as telemetry  # noqa: E402


class ProcessTreeTest(unittest.TestCase):
    def test_descendants_follow_the_parent_chain_and_ignore_others(self):
        parents = {10: 1, 11: 10, 12: 11, 13: 10, 20: 1, 21: 20}
        self.assertEqual(telemetry.descendants(parents, 10), {10, 11, 12, 13})

    def test_descendants_survive_a_cycle_and_self_parent(self):
        self.assertEqual(telemetry.descendants({5: 6, 6: 5, 7: 7}, 5), {5, 6})

    @unittest.skipUnless(os.path.isdir("/proc"), "reads /proc")
    def test_own_tree_is_measured_on_this_machine(self):
        measured = telemetry.retake_memory()
        self.assertIsNotNone(measured)
        megabytes, count = measured
        self.assertGreater(megabytes, 1)
        self.assertGreaterEqual(count, 1)

    def test_an_unknown_root_measures_nothing(self):
        self.assertIsNone(telemetry.retake_memory(root=2 ** 30))


class SamplerHeaderTest(unittest.TestCase):
    def test_full_ram_is_split_into_retake_and_other_programs(self):
        ram = iter([20000.0, 31000.0, 31500.0, 25000.0])
        own = iter([(6000.0, 2), (9000.0, 3), (8000.0, 3), (5000.0, 2)])
        sampler = telemetry.ResourceSampler(gpu=lambda: None, memory=lambda: (32000.0, next(ram)), cpu=lambda: None,
                                            process=lambda: next(own), commit=lambda: (48000.0, 40000.0))
        for _ in range(4):
            sampler.sample()
        header = sampler.header()
        # 31000 and 31500 are both at or above 95 % of 32000 (30400): 2 of 4 samples.
        self.assertIn("ram_peak=31500;ram_mean=26875;ram_high=50", header)
        self.assertIn("retake_peak=9000;retake_mean=7000;retake_procs=3;retake_at_ram_peak=8000", header)
        self.assertIn("commit_total=48000;commit_peak=40000", header)

    def test_a_failing_process_reader_never_breaks_sampling(self):
        def broken():
            raise OSError("access denied")
        sampler = telemetry.ResourceSampler(gpu=lambda: None, memory=lambda: (8000.0, 2000.0), cpu=lambda: None,
                                            process=broken, commit=lambda: None)
        sampler.sample()
        header = sampler.header()
        self.assertIn("ram_peak=2000", header)
        self.assertIn("retake=unmeasured", header)
        self.assertNotIn("commit_", header)

    def test_commit_is_windows_only(self):
        if sys.platform != "win32":
            self.assertIsNone(telemetry.system_commit())


if __name__ == "__main__":
    unittest.main()
