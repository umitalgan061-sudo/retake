"""R129: self-correction per region. Still opt-in (RETAKE_SELF_CORRECTION=1);
one pass per region only with RETAKE_SELF_CORRECTION_REGIONS=1; a winner that
worsens its neighbour is not applied; no pass starts past the time budget."""
from __future__ import annotations

import pathlib
import unittest

from tools.self_correction import (EXECUTABLE, MAX_EXTRA_PASSES, SIDE_CHECK, budget_seconds,
                                   executable_retries, regions_enabled, regions_run_header,
                                   side_regressed)

ROOT = pathlib.Path(__file__).resolve().parents[1]
SERVER = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
BOTH = {"X-Retake-Eye-Height": "v1;eye_r=0.55;eye_l=0.90;lowered=1", "X-Retake-Eye-Opening": "matched",
        "X-Retake-Mouth-Alignment": "v1;full=0.5;anchor=0.9;keep=0.40", "X-Retake-Mouth-Preservation": "closed"}


def block() -> str:
    start = SERVER.index("# R119 (opt-in, RETAKE_SELF_CORRECTION=1)")
    return SERVER[start:SERVER.index("self_correction_run = f\"v1;status=error", start)]


class PlanTest(unittest.TestCase):
    def test_regions_flag_is_off_by_default(self):
        self.assertFalse(regions_enabled({}))
        self.assertFalse(regions_enabled({"RETAKE_SELF_CORRECTION_REGIONS": "yes"}))
        self.assertTrue(regions_enabled({"RETAKE_SELF_CORRECTION_REGIONS": "1"}))

    def test_one_pass_per_region_never_more(self):
        self.assertEqual(executable_retries(BOTH, per_region=True), ["eyes", "mouth"])
        self.assertLessEqual(len(executable_retries(BOTH, per_region=True)), len(EXECUTABLE))

    def test_without_the_flag_r119_single_pass_stays(self):
        self.assertEqual(len(executable_retries(BOTH, per_region=False)), MAX_EXTRA_PASSES)

    def test_budget_default_and_clamp(self):
        self.assertEqual(budget_seconds({}), 30.0)
        self.assertEqual(budget_seconds({"RETAKE_SELF_CORRECTION_BUDGET_S": "2"}), 5.0)
        self.assertEqual(budget_seconds({"RETAKE_SELF_CORRECTION_BUDGET_S": "999"}), 120.0)
        self.assertEqual(budget_seconds({"RETAKE_SELF_CORRECTION_BUDGET_S": "nan"}), 30.0)
        self.assertEqual(budget_seconds({"RETAKE_SELF_CORRECTION_BUDGET_S": "abc"}), 30.0)
        self.assertEqual(budget_seconds({"RETAKE_SELF_CORRECTION_BUDGET_S": "45"}), 45.0)

    def test_side_regression_rule(self):
        self.assertTrue(side_regressed(.05, .10, .04))
        self.assertFalse(side_regressed(.05, .08, .04))
        self.assertFalse(side_regressed(.10, .02, .04))  # neighbour improved
        self.assertIsNone(side_regressed(None, .10, .04))  # unmeasured never blocks
        self.assertEqual(SIDE_CHECK, {"eyes": "gaze", "mouth": "lips"})

    def test_run_header(self):
        self.assertEqual(regions_run_header([], 0, 30), "v1;step=none")
        self.assertEqual(regions_run_header([("eyes", "applied"), ("mouth", "side-regressed-lips")], 812.4, 30.0),
                         "v1;eyes=applied;mouth=side-regressed-lips;ms=812;budget=30")


class WiringTest(unittest.TestCase):
    def test_guard_runs_before_the_image_changes(self):
        text = block()
        guard = text.index("side_regressed(")
        self.assertLess(guard, text.index("shutil.copyfile(path, final_output)"))
        self.assertIn('"side-regressed-" + SIDE_CHECK[step]', text)
        self.assertIn("gaze_shift_amount(source, proposal, marks, both), GAZE_MIN_GAIN", text)
        self.assertIn("lip_tone_deviation(source, proposal, marks), LIP_MIN_GAIN", text)

    def test_budget_is_checked_before_each_pass(self):
        text = block()
        self.assertIn("for step in retry:", text)
        self.assertLess(text.index("for step in retry:"), text.index('"budget-skipped"'))
        self.assertLess(text.index('"budget-skipped"'), text.index("open_eye_candidate("))

    def test_health_reports_the_settings(self):
        self.assertIn('"self_correction_regions": self_correction_regions_enabled()', SERVER)
        self.assertIn('"self_correction_budget_s": self_correction_budget()', SERVER)


if __name__ == "__main__":
    unittest.main()
