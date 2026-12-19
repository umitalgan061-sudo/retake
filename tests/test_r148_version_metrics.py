"""R148: per-version comparison also covers the visual checks the engine
already measures: hair match, the regional detail gate, pixels changed
outside a redraw's head box, and whether FLUX retried. Absent headers stay
None (not measured), never a pass."""
from __future__ import annotations

import unittest

from tools import benchmark_catalog as catalog
from tools import retake_benchmark as bench

BASE = {"x-retake-similarity": "0.8100", "x-retake-naturalness": "82",
        "x-retake-stage-timing": "v1;identity=300;total=500"}


def summary(**headers):
    return {"status": "done", "seconds": 500, **catalog.summarize({**BASE, **headers})}


class VersionMetricsTest(unittest.TestCase):
    def test_visual_checks_are_read_or_left_unmeasured(self):
        s = catalog.summarize({**BASE, "x-retake-hair-match": "v1;status=differs;refs=4;reasons=tone",
                               "x-retake-detail-gate": "failed:mouth-low", "x-retake-redraw-outside": "v1;candidates=3;changed=0;max=0",
                               "x-retake-flux-retry": "oom"})
        self.assertEqual((s["hair"], s["detail_gate"], s["outside_changed"], s["flux_retry"]), ("differs", "failed", 0, True))
        empty = catalog.summarize(BASE)
        self.assertEqual((empty["hair"], empty["detail_gate"], empty["outside_changed"], empty["flux_retry"]), (None, None, None, None))
        self.assertIsNone(catalog.summarize({"x-retake-redraw-outside": "v1;status=error:X"})["outside_changed"])
        self.assertFalse(catalog.summarize({"x-retake-flux-retry": ""})["flux_retry"])

    def test_report_row_lists_measured_visual_checks(self):
        row = {"case": "onden-yuz", "status": "done", "seconds": 500,
               "headers": {**BASE, "x-retake-hair-match": "v1;status=similar;refs=4",
                           "x-retake-detail-gate": "passed"}}
        text = "\n".join(bench.describe_row(1, row, None))
        self.assertIn("saç referanslara benziyor", text)
        self.assertIn("ayrıntı kontrolü geçti", text)
        self.assertNotIn("baş kutusu", text)

    def test_comparison_flags_visual_regressions_and_improvements(self):
        before = {"onden-yuz": summary(**{"x-retake-hair-match": "v1;status=similar;refs=4", "x-retake-detail-gate": "passed",
                                         "x-retake-redraw-outside": "v1;candidates=3;changed=0;max=0"})}
        after = {"onden-yuz": summary(**{"x-retake-hair-match": "v1;status=differs;refs=4;reasons=tone", "x-retake-detail-gate": "failed:eyes-x",
                                        "x-retake-redraw-outside": "v1;candidates=3;changed=40;max=12"})}
        lines = bench.compare(before, after)
        text = "\n".join(lines)
        self.assertIn("saç gerileme", text)
        self.assertIn("ayrıntı kontrolü gerileme", text)
        self.assertIn("baş kutusu dışı gerileme (40 piksel)", text)
        self.assertIn("Gerileme görülen senaryo: 1.", text)  # one scenario, counted once
        back = "\n".join(bench.compare(after, before))
        self.assertIn("saç iyileşme", back)
        self.assertIn("Gerileme görülen senaryo: yok.", back)

    def test_unmeasured_on_one_side_is_not_compared(self):
        lines = "\n".join(bench.compare({"a": summary()}, {"a": summary(**{"x-retake-hair-match": "v1;status=differs;refs=2"})}))
        self.assertNotIn("saç", lines)
        self.assertIn("Gerileme görülen senaryo: yok.", lines)


if __name__ == "__main__":
    unittest.main()
