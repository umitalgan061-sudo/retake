"""R113: defects still measured after the finishing chain, the repair step
that exists for each, what it did, and a shadow plan of at most one more
bounded pass. Nothing is repaired; unknown values never read as a pass."""
from __future__ import annotations

import pathlib
import unittest

from tools.self_correction import MAX_EXTRA_PASSES, correction_header, outcome, plan

ROOT = pathlib.Path(__file__).resolve().parents[1]
LOWERED = {"X-Retake-Eye-Height": "v1;eye_r=0.55;eye_l=0.90;lowered=1"}
SHIFTED = {"X-Retake-Gaze-Shift": "v1;eye_r=+0.20,+0.00;eye_l=+0.10,+0.00;max=0.20;shifted=eye_r"}


class SelfCorrectionTest(unittest.TestCase):
    def test_missed_trigger_is_planned_once_and_no_method_is_named(self):
        headers = {**LOWERED, **SHIFTED, "X-Retake-Eye-Opening": "matched"}
        self.assertEqual(correction_header(headers),
                         "v1;mode=shadow;defects=2;eyes-lowered=eyes:trigger-missed;"
                         "gaze-shifted=gaze:not-tried;would_retry=eyes;max_passes=1")

    def test_rejected_or_applied_repairs_are_not_retried(self):
        for status, result in (("gain-insufficient", "tried-rejected"), ("applied", "repaired-still-flagged"),
                               ("too-small", "cannot-measure"), ("weird", "unknown")):
            row = plan({**LOWERED, "X-Retake-Eye-Opening": status})
            self.assertEqual(row["defects"], [("eyes-lowered", "eyes", result)])
            self.assertEqual(row["would_retry"], [])

    def test_plan_is_bounded_to_one_extra_pass(self):
        headers = {**LOWERED, "X-Retake-Eye-Opening": "not-attempted",
                   "X-Retake-Mouth-Alignment": "v1;full=0.5;anchor=0.9;keep=0.40",
                   "X-Retake-Mouth-Preservation": "not-attempted"}
        row = plan(headers)
        self.assertEqual(len(row["would_retry"]), MAX_EXTRA_PASSES)
        self.assertEqual(row["would_retry"], ["eyes"])
        self.assertIn("mouth-opening=mouth:not-tried", correction_header(headers))

    def test_no_defects_and_unknown_status(self):
        self.assertEqual(correction_header({}), "v1;mode=shadow;defects=0")
        self.assertEqual(outcome(None), "not-tried")
        self.assertEqual(outcome("<b>"), "unknown")

    def test_header_is_sent_exposed_and_compiled_in_ci(self):
        source = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertIn('headers["X-Retake-Self-Correction"] = correction_header(headers)[:300]', source)
        self.assertIn("X-Retake-Self-Correction", source.split("Access-Control-Expose-Headers")[1][:8000])
        self.assertIn("tools/self_correction.py", (ROOT / ".github" / "workflows" / "web-quality.yml").read_text(encoding="utf-8"))

    def test_lab_summary(self):
        from tools.benchmark_catalog import summarize
        row = summarize({"X-Retake-Self-Correction": "v1;mode=shadow;defects=2;eyes-lowered=eyes:trigger-missed;would_retry=eyes,bad;max_passes=1"})
        self.assertEqual((row["correction_defects"], row["correction_retry"]), (2, ["eyes"]))
        self.assertTrue(row["features"]["R113 öz düzeltme"])


if __name__ == "__main__":
    unittest.main()
