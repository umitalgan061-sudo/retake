"""R119: the self-correction executor. Opt-in (RETAKE_SELF_CORRECTION=1,
default off), at most one extra pass, only for the eye and mouth steps whose
own trigger missed a defect a newer measurement still sees, and only through
the same measured tournament (identity floor, detail and visual gates)."""
from __future__ import annotations

import pathlib
import re
import unittest

from tools.self_correction import (EXECUTABLE, MAX_EXTRA_PASSES, executable_retry,
                                   executor_enabled, run_header)

ROOT = pathlib.Path(__file__).resolve().parents[1]
SERVER = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
LOWERED = {"X-Retake-Eye-Height": "v1;eye_r=0.55;eye_l=0.90;lowered=1"}
MOUTH = {"X-Retake-Mouth-Alignment": "v1;full=0.5;anchor=0.9;keep=0.40"}


def block() -> str:
    start = SERVER.index("# R119 (opt-in, RETAKE_SELF_CORRECTION=1)")
    return SERVER[start:SERVER.index("self_correction_run = f\"v1;status=error", start)]


class ExecutorPlanTest(unittest.TestCase):
    def test_default_is_off(self):
        self.assertFalse(executor_enabled({}))
        self.assertFalse(executor_enabled({"RETAKE_SELF_CORRECTION": "true"}))
        self.assertTrue(executor_enabled({"RETAKE_SELF_CORRECTION": "1"}))

    def test_missed_eye_trigger_is_run(self):
        self.assertEqual(executable_retry({**LOWERED, "X-Retake-Eye-Opening": "matched"}), ["eyes"])

    def test_missed_mouth_trigger_is_run_when_eyes_are_fine(self):
        self.assertEqual(executable_retry({**MOUTH, "X-Retake-Mouth-Preservation": "closed"}), ["mouth"])

    def test_rejected_or_applied_repairs_are_never_retried(self):
        for status in ("gain-insufficient", "identity-rejected", "applied", "too-small", "weird"):
            self.assertEqual(executable_retry({**LOWERED, "X-Retake-Eye-Opening": status}), [], status)

    def test_at_most_one_pass_even_with_two_defects(self):
        headers = {**LOWERED, **MOUTH, "X-Retake-Eye-Opening": "matched",
                   "X-Retake-Mouth-Preservation": "closed"}
        self.assertEqual(len(executable_retry(headers)), MAX_EXTRA_PASSES)
        self.assertEqual(MAX_EXTRA_PASSES, 1)

    def test_non_executable_steps_are_left_to_the_shadow_plan(self):
        self.assertEqual(EXECUTABLE, ("eyes", "mouth"))
        tone = {"X-Retake-Tone-Drift": "v1;before=9.0;after=9.0;factor=0.5;cap=4", "X-Retake-Skin-Tone": "off"}
        self.assertNotIn("tone", executable_retry(tone))

    def test_no_defect_runs_nothing(self):
        self.assertEqual(executable_retry({}), [])

    def test_run_header(self):
        self.assertEqual(run_header(None, "no-candidate"), "v1;step=none")
        self.assertEqual(run_header("eyes", "applied"), "v1;step=eyes;result=applied")


class ExecutorWiringTest(unittest.TestCase):
    def test_runs_only_when_enabled_and_starts_off(self):
        text = block()
        self.assertIn('self_correction_run = "off"', text)
        self.assertIn("self_correction_enabled()", text)

    def test_every_proposal_goes_through_the_measured_tournament(self):
        text = block()
        self.assertIn('measured_finish(baseline, pixels, "sc-eyes", retry_gain, EYE_MIN_GAIN)', text)
        self.assertIn('"sc-mouth"', text)
        self.assertIn("height_trigger=True", text)
        self.assertIn("anchor_align=True", text)
        # The image changes only for a winner, exactly like the first pass.
        self.assertLess(text.index("if winner:"), text.index("shutil.copyfile(path, final_output)"))
        self.assertIn("advance_finishing_floor", text)

    def test_runs_after_the_eye_step_and_before_the_report(self):
        self.assertLess(SERVER.index('measured_finish(baseline, pixels, "eyes"'),
                        SERVER.index("# R119 (opt-in, RETAKE_SELF_CORRECTION=1)"))
        self.assertLess(SERVER.index("# R119 (opt-in, RETAKE_SELF_CORRECTION=1)"),
                        SERVER.index('headers["X-Retake-Self-Correction-Run"]'))

    def test_errors_never_break_the_job(self):
        self.assertIn('self_correction_run = f"v1;status=error:{type(error).__name__}"[:60]', SERVER)

    def test_header_is_exposed_and_health_reports_the_flag(self):
        self.assertIn('headers["X-Retake-Self-Correction-Run"] = self_correction_run[:80]', SERVER)
        cors = re.search(r"Access-Control-Expose-Headers\", \"([^\"]+)\"", SERVER)
        exposed = cors.group(1) if cors else SERVER
        self.assertIn("X-Retake-Self-Correction, X-Retake-Self-Correction-Run", exposed)
        self.assertIn('"self_correction_executor": self_correction_enabled()', SERVER)

    def test_revision_bumped_together(self):
        # r120 or later, always the same on both sides.
        server = re.search(r'QUALITY_PIPELINE_REVISION = "portrait-quality-20261216-r(\d+)"', SERVER)
        diagnostics = (ROOT / "src" / "diagnostics.js").read_text(encoding="utf-8")
        web = re.search(r'EXPECTED_QUALITY_REVISION = "portrait-quality-20261216-r(\d+)"', diagnostics)
        self.assertGreaterEqual(int(server.group(1)), 120)
        self.assertEqual(server.group(1), web.group(1))


if __name__ == "__main__":
    unittest.main()
