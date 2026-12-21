"""R154: an explicit re-run of the same inputs gives the realism finalists new seeds."""
import unittest
from pathlib import Path

from tools.ultra_mode import (MAX_RERUN_ATTEMPT, REALISM_SEED_BASE, REALISM_SEED_STRIDE, RERUN_SEED_STRIDE,
                              realism_finalist_seed)

ROOT = Path(__file__).resolve().parents[1]


class SeedTest(unittest.TestCase):
    def test_first_run_keeps_exactly_the_old_seeds(self):
        self.assertIsNone(realism_finalist_seed(0, 0))
        for position in range(1, 6):
            self.assertEqual(realism_finalist_seed(position, 0), REALISM_SEED_BASE + REALISM_SEED_STRIDE * position)
        for bad in (True, -1, MAX_RERUN_ATTEMPT + 1, "2", 1.0, None):
            self.assertEqual(realism_finalist_seed(2, bad), REALISM_SEED_BASE + 2 * REALISM_SEED_STRIDE, bad)

    def test_every_rerun_uses_seeds_no_earlier_run_used(self):
        seen = {realism_finalist_seed(position, 0) for position in range(1, 10)} | {REALISM_SEED_BASE}
        for attempt in range(1, 30):
            seeds = {realism_finalist_seed(position, attempt) for position in range(10)}
            self.assertEqual(len(seeds), 10)
            self.assertFalse(seeds & seen, attempt)
            seen |= seeds
        self.assertLess(realism_finalist_seed(9, MAX_RERUN_ATTEMPT), 2 ** 31)
        self.assertEqual(realism_finalist_seed(0, 1), REALISM_SEED_BASE + RERUN_SEED_STRIDE)


class ValidationTest(unittest.TestCase):
    def setUp(self):
        from tools import facefusion_local_server as server
        self.server = server

    def test_rerun_header_only_on_a_rerun(self):
        header = self.server.rerun_header
        self.assertEqual(header((b"", [], "", [], b"", "", {"rerunAttempt": 2})),
                         {"X-Retake-Rerun": f"v1;attempt=2;realism_seed_base={REALISM_SEED_BASE + 2 * RERUN_SEED_STRIDE}"})
        self.assertEqual(header((b"", [], "", [], b"", "", {"rerunAttempt": 0})), {})
        self.assertEqual(header((b"", [], "", [], b"", "", {})), {})
        self.assertEqual(header(None), {})

    def test_metadata_accepts_only_a_bounded_count(self):
        base = {"referenceWeights": [1] * 25, "faceBounds": {"x": 12, "y": 10, "width": 140, "height": 160}}
        validate = self.server._validate_metadata
        self.assertEqual(validate(base, 25)["rerunAttempt"], 0)
        self.assertEqual(validate({**base, "rerunAttempt": 3}, 25)["rerunAttempt"], 3)
        for bad in (-1, 1000, True, 1.5, "2"):
            with self.assertRaises(ValueError):
                validate({**base, "rerunAttempt": bad}, 25)
        # A self-test always runs as a first run.
        self.assertEqual(validate({**base, "rerunAttempt": 3, "selfTest": True, "exactReferenceIndex": 0}, 25)["rerunAttempt"], 0)

    def test_wiring(self):
        source = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertIn('seed = realism_finalist_seed(position, metadata.get("rerunAttempt", 0))', source)
        self.assertIn('rerun_attempt = metadata.get("rerunAttempt", 0)', source)
        self.assertIn("if self_test or direct or redraw_polish:\n        rerun_attempt = 0", source)
        self.assertIn('"rerun_seeds": True,', source)
        self.assertIn("X-Retake-Composite-Timing, X-Retake-Rerun\"", source)
        catalog = (ROOT / "tools" / "benchmark_catalog.py").read_text(encoding="utf-8")
        self.assertIn('metadata.pop("rerunAttempt", None)', catalog)


if __name__ == "__main__":
    unittest.main()
