"""R102: adaptive round budget (shadow by default, flag opt-in)."""
from __future__ import annotations

import os
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import facefusion_local_server as srv
from tools.adaptive_rounds import Round, decision_header, meaningful_gain, parse_trace, should_stop, stop_index, trace_header
from tools.adaptive_rounds_sim import simulate


def rounds(identities, naturalness=None, seconds=72.0):
    trace, best, best_nat, peak = [], None, None, None
    for index, value in enumerate(identities):
        nat = (naturalness or [80.0] * len(identities))[index]
        if value is not None:
            peak = value if peak is None else max(peak, value)
            if best is None or value > best:
                best, best_nat = value, nat
        trace.append(Round(index, seconds, value, best, best_nat, peak))
    return trace


class RuleTest(unittest.TestCase):
    def test_snow_photo_shape_stops_after_the_plateau_and_measures_the_loss(self):
        # Gains up to round 4, then 20 flat rounds (the 17 Dec snow photo shape).
        values = [.60, .65, .69, .7094] + [.70, .705, .7090, .7080] * 5
        trace = rounds(values)
        index = stop_index(trace, "max")
        self.assertEqual(index, 9, "8 verified minimum, then 6 rounds without gain")
        header = decision_header(trace, "max")
        self.assertIn("status=would-stop;at=10;verified=24;saved_rounds=14;saved_s=1008", header)
        self.assertIn("loss=0.0000;peak_loss=0.0000", header)

    def test_a_late_gain_is_reported_as_a_loss_not_hidden(self):
        values = [.70] * 14 + [.75] + [.70] * 9
        header = decision_header(rounds(values), "max")
        self.assertIn("status=would-stop", header)
        self.assertIn("loss=0.0500", header)

    def test_naturalness_gain_at_equal_identity_counts_as_progress(self):
        previous = Round(0, 70, .70, .70, 70.0, .70)
        better_looking = Round(1, 70, .699, .699, 75.0, .70)
        self.assertTrue(meaningful_gain(previous, better_looking))
        worse_identity = Round(1, 70, .69, .69, 90.0, .70)
        self.assertFalse(meaningful_gain(previous, worse_identity), "identity drop beyond tolerance")

    def test_never_stops_without_a_verified_best_or_too_early(self):
        self.assertIsNone(stop_index(rounds([None] * 20), "max"))
        self.assertIsNone(stop_index(rounds([.7] * 7), "max"))
        self.assertIsNone(stop_index(rounds([.7] * 30), "standard"), "standard keeps its contract")
        self.assertEqual(decision_header(rounds([None] * 3), "max"), "v1;mode=shadow;status=unmeasured")
        self.assertTrue(decision_header(rounds([.7] * 3), "standard").endswith("not-applicable:standard"))

    def test_unverified_rounds_do_not_count_but_their_time_does(self):
        values = [.70] * 8 + [None, None] + [.70] * 6
        trace = rounds(values)
        self.assertEqual(stop_index(trace, "max"), 7)
        self.assertIn("saved_rounds=6;saved_s=576", decision_header(trace, "max"))

    def test_steady_gains_never_stop(self):
        values = [.60 + .006 * i for i in range(24)]
        self.assertIsNone(stop_index(rounds(values), "max"))
        self.assertTrue(decision_header(rounds(values), "max").startswith("v1;mode=shadow;status=no-stop;verified=24"))

    def test_trace_round_trips_and_rejects_garbage(self):
        trace = rounds([.7, None, .72])
        header = trace_header(trace)
        self.assertEqual(header, "v1;0:72:0.7000:0.7000:80|1:72:x:0.7000:80|2:72:0.7200:0.7200:80")
        parsed = parse_trace(header)
        self.assertEqual([r.identity for r in parsed], [.7, None, .72])
        self.assertEqual(parsed[-1].peak, .72)
        # An out-of-range identity reads as unmeasured; a malformed round is dropped.
        self.assertEqual(parse_trace("v1;1:2:9.0:x:x|a:b|3:4:0.5:0.5:200"),
                         [Round(1, 2.0, None, None, None, None), Round(3, 4.0, .5, .5, None, .5)])
        self.assertEqual(parse_trace("<script>"), [])
        self.assertEqual(trace_header([]), "v1;status=empty")


class SimulatorTest(unittest.TestCase):
    def test_measured_trace_from_a_report(self):
        text = "x-retake-ultra-depth: max\nx-retake-ultra-round-trace: " + trace_header(rounds([.7] * 16)) + "\n"
        result = simulate(text)
        self.assertEqual(result["kind"], "measured")
        self.assertIn("would-stop;at=8", result["header"])

    def test_old_report_is_an_estimate_with_unmeasured_loss(self):
        text = ("x-retake-ultra-depth: max\nx-retake-ultra-plateau-shadow: v1;status=plateau;verified=24;peak=0.7094;"
                "target=0.8725;first=8\nx-retake-ultra-timing: search=24x72;refine=2x49\n")
        result = simulate(text)
        self.assertEqual((result["kind"], result["saved_rounds"], result["saved_s"]), ("estimated", 16, 1152))


def request(depth):
    return (b"original photo", [b"reference"] * 25, ".png", [".png"] * 25, b"original appearance", ".png",
            {"variation": 0, "referenceWeights": [1] * 25, "qualityDepth": depth,
             "faceBounds": {"x": 10, "y": 15, "width": 200, "height": 200}})


def score(value):
    return {"X-Retake-Similarity": str(value), "X-Retake-Realism": "off", "X-Retake-Texture-Source": "average",
            "X-Retake-Detail-Gate": "passed"}


class EngineTest(unittest.TestCase):
    def run_search(self, env):
        calls = []

        def fake_swap(*args):
            calls.append(args[3][6]["variation"])
            return b"grid", score(.70)
        with patch.object(srv, "process_swap", fake_swap), patch.dict(os.environ, env):
            _, headers = srv.run_ultra_search(Path("."), "1024x1024", False, request("deep"), lambda *_a, **_k: None,
                                              min_duration_seconds=0)
        return calls, headers

    def test_shadow_by_default_runs_the_full_grid_and_reports(self):
        calls, headers = self.run_search({"RETAKE_ADAPTIVE_ROUNDS": "0"})
        self.assertNotEqual(headers["X-Retake-Ultra-Search-Stop"], "adaptive-plateau")
        self.assertIn("mode=shadow;status=would-stop;at=6", headers["X-Retake-Adaptive-Rounds"])
        self.assertTrue(headers["X-Retake-Ultra-Round-Trace"].startswith("v1;"))
        self.assertGreater(len(calls), 6)

    def test_flag_stops_with_the_best_kept(self):
        calls, headers = self.run_search({"RETAKE_ADAPTIVE_ROUNDS": "1"})
        self.assertEqual(headers["X-Retake-Ultra-Search-Stop"], "adaptive-plateau")
        self.assertEqual(headers["X-Retake-Ultra-Rounds"], "6")
        self.assertIn("mode=active;status=stopped;at=6", headers["X-Retake-Adaptive-Rounds"])
        self.assertEqual(headers["X-Retake-Similarity"], "0.7")

    def test_headers_are_exposed_to_the_browser(self):
        source = Path(srv.__file__).read_text(encoding="utf-8")
        self.assertIn("X-Retake-Ultra-Round-Trace, X-Retake-Adaptive-Rounds", source)


if __name__ == "__main__":
    unittest.main()
