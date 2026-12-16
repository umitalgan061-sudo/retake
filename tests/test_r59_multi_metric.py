"""R59 (shadow): no single metric picks the redraw.

16 Dec reports: identity rose with head size, so identity alone favours the
largest head the R55 gate still lets through (up to 1.15x). R59 reports which
delivered candidate a choice on identity, head-scale distance and photo
naturalness together would take, without changing today's choice.
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import generative_portrait as gp
from tests.test_r55_head_gate import png, jpeg, face_box


class MultiMetricPickTest(unittest.TestCase):
    def test_a_larger_head_with_a_little_more_identity_does_not_win(self):
        # Candidate 1: best identity, but head 1.14x and less natural. Candidate 2 is close on identity.
        pick, used = gp.multi_metric_pick([0.82, 0.81, 0.70], [1.14, 1.01, 0.99], [80.0, 90.0, 91.0])
        self.assertEqual(used, ["identity", "scale", "naturalness"])
        self.assertEqual(pick, 1)

    def test_a_dominated_candidate_never_wins_and_ties_go_to_identity(self):
        pick, _ = gp.multi_metric_pick([0.80, 0.82], [1.00, 1.00], [90.0, 90.0])
        self.assertEqual(pick, 1)
        pick, _ = gp.multi_metric_pick([0.82, 0.80], [1.10, 1.01], [90.0, 90.0])
        self.assertEqual(pick, 0, "equal rank sum: identity decides")

    def test_a_much_lower_identity_never_wins_on_the_other_metrics(self):
        pick, _ = gp.multi_metric_pick([0.82, 0.70], [1.14, 1.00], [80.0, 95.0])
        self.assertEqual(pick, 0)

    def test_unmeasured_metrics_are_dropped_not_assumed_good(self):
        pick, used = gp.multi_metric_pick([0.82, 0.81], [1.14, 1.01], [None, 99.0])
        self.assertEqual(used, ["identity", "scale"])
        self.assertEqual(pick, 0)
        self.assertEqual(gp.multi_metric_pick([None, 0.8], [1.0, 1.0], [90.0, 90.0]), (None, ["scale", "naturalness"]))
        self.assertEqual(gp.multi_metric_pick([], [], []), (None, []))

    def test_header(self):
        self.assertEqual(gp.multi_metric_header([0.82, 0.81], [1.14, 1.01], [80.0, 90.0]),
                         "v1;used=1;pick=2;agree=0;metrics=identity,scale,naturalness;1:0.820,1.14,80.0;2:0.810,1.01,90.0")
        self.assertEqual(gp.multi_metric_header([None], [1.0], [90.0]), "v1;status=unmeasured")


class GenerateAndVerifyMultiMetricTest(unittest.TestCase):
    def run_job(self, scales, environ=None):
        config = gp.ProviderConfig("local", gp.LOCAL_MODEL, "")
        width, height = 848, 1247
        bounds = {"x": 305, "y": 312, "width": 110, "height": 137}

        def score(centroid, paths):
            if paths[0].name == "scene-face.png":
                return [0.88]
            return [0.80 + 0.01 * index for index in range(len(paths))]

        def measure_faces(centroid, paths):
            crop = gp.head_search_box(width, height, bounds)
            if paths[1].name.startswith("rescaled"):
                return [0.5] * len(paths), [face_box(crop, bounds, 1.0)] * len(paths)
            ranked = list(reversed(scales))
            return [0.5] * len(paths), [face_box(crop, bounds, 1.0)] + [face_box(crop, bounds, s) for s in ranked]

        request = {"target": jpeg(width, height), "references": [png(64, 64, (1, 2, 3))] * 25,
                   "generative_references": [png(512, 682, (5, 5, 5))] * 4, "candidates": len(scales), "imageSize": "2K",
                   "faceBounds": bounds, "targetSize": {"width": width, "height": height}}
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, environ or {}):
            return gp.generate_and_verify(
                request, config=config, temp_dir=Path(directory),
                verify_references=lambda paths: {"centroid": [1.0], "photo_level_similarity": 0.8925},
                score=score, local_call=lambda *a: [png(width, height, (10 * i, 20, 30)) for i in range(len(scales))],
                measure_faces=measure_faces)

    def test_reported_in_delivered_order_and_choice_unchanged(self):
        result = self.run_job([1.01, 1.12, 2.3])
        header = result.headers["X-Retake-Redraw-Multi-Metric"]
        self.assertRegex(header, r"^v1;used=1;pick=[12];agree=[01];metrics=identity,scale(,naturalness)?;"
                                 r"1:0\.810,1\.12,[\d.na]+;2:0\.800,1\.01,[\d.na]+$")
        self.assertEqual(result.headers["X-Retake-Similarity"], "0.8100", "today's identity-first choice stays")
        self.assertEqual(result.headers["X-Retake-Generative-Delivered"], "2")

    def test_switch_off(self):
        result = self.run_job([1.01, 1.12], environ={"RETAKE_REDRAW_MULTI_METRIC_SHADOW": "0"})
        self.assertEqual(result.headers["X-Retake-Redraw-Multi-Metric"], "")


if __name__ == "__main__":
    unittest.main()
