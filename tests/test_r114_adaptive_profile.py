"""R114: the opt-in adaptive finishing profile. It is a separate choice for
Derin/En yüksek, off by default; the selected depth keeps its meaning and the
best verified candidate is always the one delivered."""
from __future__ import annotations

import os
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import facefusion_local_server as srv
from tools import benchmark_catalog
from tests.test_r102_adaptive_rounds import score


def request(depth, **extra):
    return (b"original photo", [b"reference"] * 25, ".png", [".png"] * 25, b"original appearance", ".png",
            {"variation": 0, "referenceWeights": [1] * 25, "qualityDepth": depth,
             "faceBounds": {"x": 10, "y": 15, "width": 200, "height": 200}, **extra})


class MetadataTest(unittest.TestCase):
    base = {"referenceWeights": [1] * 25, "faceBounds": {"x": 10, "y": 10, "width": 100, "height": 100}}

    def check(self, **extra):
        return srv._validate_metadata(dict(self.base, **extra), 25)["adaptiveProfile"]

    def test_off_by_default_and_only_for_deep_or_max(self):
        self.assertFalse(self.check())
        self.assertFalse(self.check(qualityDepth="max"))
        self.assertTrue(self.check(qualityDepth="max", adaptiveProfile=True))
        self.assertTrue(self.check(qualityDepth="deep", adaptiveProfile=True))
        self.assertFalse(self.check(qualityDepth="standard", adaptiveProfile=True))

    def test_never_with_tests_judges_or_redraws(self):
        for key in ("selfTest", "nvidiaJudge", "redrawPolish", "openaiPortrait"):
            with self.subTest(key=key):
                try:
                    self.assertFalse(self.check(qualityDepth="max", adaptiveProfile=True, **{key: True}))
                except ValueError:
                    pass  # some combinations are rejected outright, which is also not "on"

    def test_rejects_non_bool(self):
        with self.assertRaises(ValueError):
            self.check(qualityDepth="max", adaptiveProfile="true")


class EngineTest(unittest.TestCase):
    def run_search(self, depth, env=None, **extra):
        calls = []

        def fake_swap(*args):
            calls.append(args[3][6]["variation"])
            return b"grid", score(.70)
        with patch.object(srv, "process_swap", fake_swap), patch.dict(os.environ, env or {"RETAKE_ADAPTIVE_ROUNDS": "0"}):
            _, headers = srv.run_ultra_search(Path("."), "1024x1024", False, request(depth, **extra),
                                              lambda *_a, **_k: None, min_duration_seconds=0)
        return calls, headers

    def test_default_runs_the_full_grid(self):
        calls, headers = self.run_search("deep")
        self.assertEqual(headers["X-Retake-Adaptive-Profile"], "off")
        self.assertNotEqual(headers["X-Retake-Ultra-Search-Stop"], "adaptive-plateau")
        self.assertGreater(len(calls), 6)

    def test_opt_in_stops_on_the_plateau_and_keeps_the_best(self):
        calls, headers = self.run_search("deep", adaptiveProfile=True)
        self.assertEqual(headers["X-Retake-Adaptive-Profile"], "on;stopped=yes")
        self.assertEqual(headers["X-Retake-Ultra-Search-Stop"], "adaptive-plateau")
        self.assertEqual(headers["X-Retake-Similarity"], "0.7")
        self.assertEqual(headers["X-Retake-Ultra-Rounds"], "6")

    def test_standard_ignores_the_opt_in(self):
        _, headers = self.run_search("standard", adaptiveProfile=True)
        self.assertEqual(headers["X-Retake-Adaptive-Profile"], "off")

    def test_header_exposed_and_health_advertises(self):
        source = Path(srv.__file__).read_text(encoding="utf-8")
        self.assertIn("X-Retake-Multi-Objective, X-Retake-Adaptive-Profile", source)
        self.assertIn('"adaptive_profile": True', source)


class LabTest(unittest.TestCase):
    def test_summary_reads_the_profile(self):
        for value, expected in (("on;stopped=yes", "stopped"), ("on;stopped=no", "on"), ("off", "off"), ("junk", None)):
            with self.subTest(value=value):
                row = benchmark_catalog.summarize({"x-retake-adaptive-profile": value})
                self.assertEqual(row["adaptive_profile"], expected)
        self.assertTrue(benchmark_catalog.summarize({"x-retake-adaptive-profile": "off"})["features"]["R114 adaptif bitirme"])


if __name__ == "__main__":
    unittest.main()
