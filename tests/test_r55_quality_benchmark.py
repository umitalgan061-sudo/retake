import json
import tempfile
import unittest
from pathlib import Path

from tools import quality_benchmark as qb

# Shape of a real "Tanı raporunu kopyala" text; values from the 16 Dec Max job.
REPORT = """Retake tanı raporu (görsel, dosya adı veya klasör yolu içermez)
Zaman: 2026-12-16T10:00:00.000Z
Seçilen derinlik: max
Sonucu üreten kalite sürümü: portrait-quality-20261216-r54
Şu an bağlı motorun kalite sürümü: portrait-quality-20261216-r55

Sonuç ölçümleri:
x-retake-similarity: 0.6235
x-retake-similarity-before: 0.0162
x-retake-identity-photo-level: 0.725
x-retake-naturalness: 78.6
x-retake-naturalness-checks: edge=81,tone=82,grain=69,detail=97,light=65
x-retake-ultra-elapsed: 3540.2
x-retake-ultra-rounds: 24
x-retake-quality-revision: portrait-quality-20261216-r54
x-retake-skin-tone: redder
browser-redraw-scales: 2.31,na,na

Motor durumu:
cuda: true
"""


class RecordTest(unittest.TestCase):
    def test_numbers_come_from_the_report_and_missing_ones_stay_unmeasured(self):
        record = qb.build_record(REPORT, "selfie-16dec", "close-selfie", recorded_at=0)
        metrics = record["metrics"]
        self.assertEqual(record["revision"], "portrait-quality-20261216-r54")
        self.assertEqual(record["engine_revision"], "portrait-quality-20261216-r55")
        self.assertEqual(record["depth"], "max")
        self.assertEqual(metrics["identity_cosine"], 0.6235)
        self.assertEqual(metrics["identity_relative"], 86.0)
        self.assertEqual(metrics["check_light"], 65.0)
        self.assertEqual(metrics["elapsed_seconds"], 3540.2)
        self.assertEqual(metrics["browser_redraw_scales"], [2.31, None, None])
        # Not in the report -> None, never 0.
        for name in ("redraw_seconds", "redraw_output_aspect", "peak_vram_mb", "peak_ram_mb"):
            self.assertIsNone(metrics[name])
            self.assertIn(name, record["unmeasured"])

    def test_only_whitelisted_numbers_are_kept(self):
        text = REPORT.replace("cuda: true", "cuda: true\nx-retake-token: abc") + "\nC:\\Users\\someone\\photo.jpg"
        record = qb.build_record(text, "selfie-16dec", "close-selfie", recorded_at=0)
        dumped = json.dumps(record)
        for leak in ("redder", "abc", "Users", "photo.jpg", "cuda"):
            self.assertNotIn(leak, dumped)

    def test_case_ids_cannot_carry_paths_or_names(self):
        for case in ("C:\\AI\\x.jpg", "../secret", "Ümit selfie", ""):
            with self.assertRaises(ValueError):
                qb.build_record(REPORT, case, "close-selfie")
        with self.assertRaises(ValueError):
            qb.build_record(REPORT, "ok", "unknown-category")

    def test_a_report_without_the_result_revision_is_rejected(self):
        text = REPORT.replace("x-retake-quality-revision: portrait-quality-20261216-r54\n", "")
        with self.assertRaises(ValueError):
            qb.build_record(text, "selfie-16dec", "close-selfie")

    def test_out_of_range_values_are_unmeasured(self):
        text = REPORT.replace("0.6235", "1.7").replace("78.6", "-3")
        metrics = qb.build_record(text, "c", "frontal", recorded_at=0)["metrics"]
        self.assertIsNone(metrics["identity_cosine"])
        self.assertIsNone(metrics["identity_relative"])
        self.assertIsNone(metrics["naturalness"])


class CompareTest(unittest.TestCase):
    def runs(self, revision, values, elapsed=3500.0):
        out = []
        for value in values:
            text = REPORT.replace("0.6235", f"{value:.4f}").replace("3540.2", str(elapsed)).replace(
                "portrait-quality-20261216-r54", revision)
            out.append(qb.build_record(text, "selfie-16dec", "close-selfie", recorded_at=0))
        return out

    def test_single_runs_are_not_evidence(self):
        text = qb.compare(self.runs("portrait-quality-20261216-r54", [0.62])
                          + self.runs("portrait-quality-20261216-r55", [0.64]),
                          "portrait-quality-20261216-r54", "portrait-quality-20261216-r55")
        self.assertIn("(yetersiz örnek)", text)
        self.assertIn("| peak_vram_mb | ölçülmedi, 0 | ölçülmedi, 0 | ölçülmedi |", text)

    def test_three_runs_each_label_direction(self):
        runs = (self.runs("portrait-quality-20261216-r54", [0.60, 0.61, 0.62], elapsed=3500)
                + self.runs("portrait-quality-20261216-r55", [0.63, 0.64, 0.65], elapsed=2000))
        text = qb.compare(runs, "portrait-quality-20261216-r54", "portrait-quality-20261216-r55")
        identity = next(line for line in text.splitlines() if line.startswith("| identity_cosine"))
        elapsed = next(line for line in text.splitlines() if line.startswith("| elapsed_seconds"))
        self.assertTrue(identity.endswith("(iyi) |"))
        self.assertTrue(elapsed.endswith("(iyi) |"))

    def test_cli_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            report = Path(folder, "rapor.txt")
            runs = Path(folder, "kayit", "runs.jsonl")
            report.write_text(REPORT, encoding="utf-8")
            self.assertEqual(qb.main(["add", "--report", str(report), "--case", "selfie-16dec",
                                      "--category", "close-selfie", "--runs", str(runs),
                                      "--peak-vram-mb", "14100"]), 0)
            stored = qb.read_runs(runs)
            self.assertEqual(len(stored), 1)
            self.assertEqual(stored[0]["metrics"]["peak_vram_mb"], 14100.0)


if __name__ == "__main__":
    unittest.main()
