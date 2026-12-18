"""R131: where the engine's time goes on the user's GPU. The validation run
already replays catalog scenarios; R131 keeps each stage's measured seconds
and reports the longest stages and changes against the previous run. No
estimates, no speed claims: unmeasured stays unmeasured."""
from __future__ import annotations

import unittest

from tools import retake_full_validation as validation
from tools.benchmark_catalog import stage_seconds, summarize

TIMING = "v1;references=12.3;identity=900.4x5;realism=480.0x2;measure=60.1;queue=2.0;total=1620.0"


class StageParseTest(unittest.TestCase):
    def test_stages_without_total_and_queue(self):
        self.assertEqual(stage_seconds(TIMING), {"references": 12.3, "identity": 900.4, "realism": 480.0, "measure": 60.1})

    def test_malformed_is_dropped(self):
        self.assertEqual(stage_seconds("v1;Bad=3;identity=abc;ok=-1"), {})
        self.assertEqual(stage_seconds("v1;status=error:OSError"), {})
        self.assertEqual(stage_seconds(None), {})

    def test_summarize_keeps_stages(self):
        row = summarize({"X-Retake-Stage-Timing": TIMING})
        self.assertEqual(row["engine_seconds"], 1620.0)
        self.assertEqual(row["stages"]["identity"], 900.4)


class ProfileTest(unittest.TestCase):
    def test_top_three_with_shares(self):
        rows = validation.performance_profile({"plaj": summarize({"X-Retake-Stage-Timing": TIMING})})
        self.assertEqual(rows[0]["status"], "measured")
        self.assertEqual([t["stage"] for t in rows[0]["top"]], ["identity", "realism", "measure"])
        self.assertEqual(rows[0]["top"][0]["share"], 56)
        self.assertEqual(rows[0]["unattributed"], 167.2)

    def test_unmeasured_is_not_zero(self):
        rows = validation.performance_profile({"paris": {"engine_seconds": None, "stages": {}}})
        self.assertEqual(rows, [{"case": "paris", "status": "unmeasured"}])

    def test_deltas_skip_noise(self):
        before = {"plaj": {"stages": {"identity": 900.0, "realism": 480.0, "measure": 60.0}}}
        after = {"plaj": {"stages": {"identity": 700.0, "realism": 470.0, "measure": 63.0}}}
        self.assertEqual(validation.stage_deltas(before, after),
                         [{"case": "plaj", "stage": "identity", "before": 900.0, "after": 700.0}])
        self.assertEqual(validation.stage_deltas(None, after), [])

    def test_report_text(self):
        report = {"performance": validation.performance_profile({"plaj": summarize({"X-Retake-Stage-Timing": TIMING}),
                                                                "paris": {}}),
                  "stage_changes": [{"case": "plaj", "stage": "identity", "before": 900.0, "after": 700.0}]}
        text = "\n".join(validation.performance_lines(report))
        self.assertIn("plaj: toplam 1620 sn; en uzun: kimlik geçişi 900 sn (%56)", text)
        self.assertIn("aşamaya atanmayan 167 sn", text)
        self.assertIn("paris: aşama süresi ölçülmedi", text)
        self.assertIn("plaj · kimlik geçişi: 900 sn → 700 sn", text)
        self.assertEqual(validation.performance_lines({}), [])


if __name__ == "__main__":
    unittest.main()
