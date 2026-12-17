"""R112: the engine names what limits one result's identity score (pose
coverage of the references, face size, flat source pools, a higher-scoring
original, the person's own photo level). Report only, every limit an estimate."""
from __future__ import annotations

import pathlib
import unittest

from tools.identity_limits import identity_limit_header, identity_limits

ROOT = pathlib.Path(__file__).resolve().parents[1]
FAR = [0.3] * 25


class IdentityLimitTest(unittest.TestCase):
    def test_snow_like_case_names_original_pose_and_flat_pools(self):
        header = identity_limit_header(0.718, 0.873, 0.74, {"all-25": .712, "consensus": .718, "pose-match": .715},
                                       FAR, [3], 164)
        self.assertEqual(header, "v1;achieved=0.7180;before=0.8730;ref_level=0.7400;pools=3;pool_best=consensus;"
                                 "pool_spread=0.006;pose_best=0.300;pose_close=0;face_px=164;"
                                 "limits=original-higher,pose-gap,pool-flat;est=1")

    def test_no_limit_when_measures_are_fine(self):
        distances = [0.1] * 4 + [0.3] * 21
        row = identity_limits(0.70, 0.60, 0.80, {"all-25": .66, "consensus": .70, "pose-match": .64}, distances, (), 260)
        self.assertEqual(row["limits"], [])
        self.assertEqual(row["pose_close"], 4)

    def test_small_face_and_reference_level(self):
        self.assertEqual(identity_limits(0.79, None, 0.795, None, None, (), 90)["limits"],
                         ["small-face", "at-reference-level"])

    def test_outliers_are_left_out_of_pose_coverage(self):
        distances = [0.05] + [0.3] * 24
        self.assertIn("pose-gap", identity_limits(0.7, pose_distances=distances, outliers=[0])["limits"])
        self.assertNotIn("pose-gap", identity_limits(0.7, pose_distances=distances, outliers=[])["limits"])

    def test_unmeasured_inputs_are_never_a_pass_or_a_limit(self):
        self.assertEqual(identity_limit_header(None), "v1;status=unmeasured")
        self.assertEqual(identity_limit_header(float("nan")), "v1;status=unmeasured")
        header = identity_limit_header(0.7, True, "x", {"a<b": .5, "ok": float("inf")}, [None] * 25, (), -3)
        self.assertEqual(header, "v1;achieved=0.7000;pools=0;pose=unmeasured;limits=none;est=1")
        # Too few pose values to judge coverage.
        self.assertEqual(identity_limits(0.7, pose_distances=[0.3] * 5)["limits"], [])

    def test_header_is_sent_exposed_and_compiled_in_ci(self):
        source = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertIn('"X-Retake-Identity-Limit": identity_limit_header(', source)
        self.assertIn("X-Retake-Identity-Limit", source.split("Access-Control-Expose-Headers")[1][:8000])
        self.assertIn("tools/identity_limits.py", (ROOT / ".github" / "workflows" / "web-quality.yml").read_text(encoding="utf-8"))

    def test_lab_summary_reads_the_limits(self):
        from tools.benchmark_catalog import summarize
        row = summarize({"X-Retake-Identity-Limit": "v1;achieved=0.7180;pools=0;pose=unmeasured;limits=pose-gap,bogus;est=1"})
        self.assertEqual(row["identity_limits"], ["pose-gap"])
        self.assertTrue(row["features"]["R112 kimlik sınırları"])


if __name__ == "__main__":
    unittest.main()
