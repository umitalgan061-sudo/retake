"""R52: measurable evidence of whether the personal LoRA took part in a result.

Ported from the open PR #153 (R33 branch, 9 Dec) onto the R50 engine. Before
R52 the report only said a personal model was *configured*; it could not say
whether any delivered pixel came from a LoRA render. The worker already marks
every output ``personal``; the engine now keeps that flag per validated path
and reports counts and the source of the merged render.
"""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tools import facefusion_local_server as srv


class ValidatedProvenanceTest(unittest.TestCase):
    def test_only_validated_paths_get_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            personal, generic = root / "p.png", root / "g.png"
            personal.touch()
            generic.touch()
            report = {"outputs": [
                {"path": str(personal), "personal": True},
                {"path": str(generic), "personal": False},
                {"path": str(personal), "personal": False},           # duplicate path: ignored
                {"path": str(root / "missing.png"), "personal": True},  # not a file
                {"path": str(root.parent / "outside.png"), "personal": True},
            ]}
            provenance: dict = {}
            self.assertEqual(srv.validated_realism_outputs(report, root, provenance), [personal.resolve(), generic.resolve()])
            self.assertEqual(provenance, {personal.resolve(): "personal", generic.resolve(): "generic"})

    def test_non_boolean_flag_stays_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.png").touch()
            provenance: dict = {}
            srv.validated_realism_outputs({"outputs": [{"path": str(root / "a.png"), "personal": "yes"}]}, root, provenance)
            self.assertEqual(provenance, {})

    def test_checkpoint_after_a_timeout_keeps_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.png").touch()
            (root / "checkpoint.json").write_text(json.dumps(
                {"ok": True, "outputs": [{"path": str(root / "a.png"), "personal": True}]}), encoding="utf-8")
            provenance: dict = {}
            self.assertEqual(len(srv.realism_checkpoint(root, provenance)), 1)
            self.assertEqual(list(provenance.values()), ["personal"])

    def test_old_call_signature_still_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.png").touch()
            self.assertEqual(len(srv.validated_realism_outputs({"outputs": [{"path": str(root / "a.png")}]}, root)), 1)


class ProvenanceHeadersTest(unittest.TestCase):
    def test_counts_follow_each_gate(self):
        p1, p2, g1 = Path("p1.png"), Path("p2.png"), Path("g1.png")
        provenance = {p1: "personal", p2: "personal", g1: "generic"}
        headers = srv.realism_provenance_headers(
            renders=[p1, p2, g1], acceptable=[p1, g1], acceptable_scores=[0.81234, float("nan")],
            ranked=[(p1, 0.81234)], provenance=provenance, source="personal")
        self.assertEqual(headers["X-Retake-Realism-Source"], "personal")
        self.assertEqual(headers["X-Retake-LoRA-Generated"], "2")
        self.assertEqual(headers["X-Retake-Generic-Generated"], "1")
        self.assertEqual(headers["X-Retake-LoRA-Visual-Passed"], "1")
        self.assertEqual(headers["X-Retake-LoRA-Ranked"], "1")
        self.assertEqual(headers["X-Retake-LoRA-Best-Cosine"], "0.8123")
        self.assertEqual(headers["X-Retake-Generic-Best-Cosine"], "")  # NaN is not a measurement

    def test_no_realism_reports_zero_and_none(self):
        headers = srv.realism_provenance_headers([], [], [], [], {}, "none")
        self.assertEqual(headers["X-Retake-Realism-Source"], "none")
        self.assertEqual(headers["X-Retake-LoRA-Generated"], "0")
        self.assertEqual(srv.realism_provenance_headers([], [], [], [], None, "bogus")["X-Retake-Realism-Source"], "unknown")

    def test_headers_are_exposed_to_the_browser(self):
        source = Path(srv.__file__).read_text(encoding="utf-8")
        for name in ("X-Retake-Realism-Source", "X-Retake-LoRA-Generated", "X-Retake-Generic-Generated",
                     "X-Retake-LoRA-Visual-Passed", "X-Retake-LoRA-Ranked", "X-Retake-LoRA-Best-Cosine",
                     "X-Retake-Generic-Best-Cosine"):
            self.assertIn(name + ",", source.split("Access-Control-Expose-Headers", 1)[1])


class UltraSummaryTest(unittest.TestCase):
    def test_winner_source_is_not_inferred_from_candidate_counts(self):
        reports = [{"X-Retake-LoRA-Generated": "12", "X-Retake-Generic-Generated": "6",
                    "X-Retake-LoRA-Visual-Passed": "8", "X-Retake-LoRA-Ranked": "2",
                    "X-Retake-LoRA-Best-Cosine": ".8431", "X-Retake-Generic-Best-Cosine": ".8452"},
                   {"X-Retake-LoRA-Generated": "4", "X-Retake-LoRA-Best-Cosine": ".8470"}]
        winner = {"X-Retake-Realism": "on", "X-Retake-Realism-Source": "generic"}
        result = srv.summarize_realism_attempts(winner, True, reports)
        self.assertEqual(result["X-Retake-Realism-Source"], "generic")
        self.assertEqual(result["X-Retake-LoRA-Generated"], "16")
        self.assertEqual(result["X-Retake-LoRA-Best-Cosine"], "0.8470")
        self.assertEqual(result["X-Retake-Generic-Best-Cosine"], "0.8452")
        self.assertEqual(srv.summarize_realism_attempts({}, True, reports)["X-Retake-Realism-Source"], "none")
        self.assertEqual(srv.summarize_realism_attempts(winner, False, reports), {})

    def test_revision_is_r52(self):
        self.assertRegex(srv.QUALITY_PIPELINE_REVISION, r"^portrait-quality-\d{8}-r\d+$")


if __name__ == "__main__":
    unittest.main()
