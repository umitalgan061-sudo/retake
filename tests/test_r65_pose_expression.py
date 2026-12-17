"""R65 (report only): head turn, tilt and expression of each redraw candidate against the photo.

The user's focus list asks for identity at profile and half-profile angles.
A candidate whose head turned, tilted or changed expression can still score
high on identity. The face detector already returns five landmarks; R65 passes
them from the identity worker through the scorer and reports each delivered
candidate's difference from the photo. It changes no choice.
"""
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import generative_portrait as gp
from tools import facefusion_local_server as server
from tools.identity_scorer import valid_points

FRONT = [[40, 50], [80, 50], [60, 70], [45, 90], [75, 90]]
BOX = [20, 20, 100, 120]


class PoseFeaturesTest(unittest.TestCase):
    def test_a_frontal_face_has_no_turn_or_tilt(self):
        found = gp.pose_features(FRONT, BOX)
        self.assertAlmostEqual(found["yaw"], 0.0)
        self.assertAlmostEqual(found["roll"], 0.0)
        self.assertAlmostEqual(found["mouth"], 30 / 80)
        self.assertAlmostEqual(found["height"], 40 / 100)

    def test_turn_tilt_and_open_smile_are_measured(self):
        turned = [[40, 50], [80, 50], [70, 70], [45, 90], [75, 90]]
        self.assertAlmostEqual(gp.pose_features(turned, BOX)["yaw"], 10 / 80)
        tilted = [[40, 50], [80, 60], [60, 70], [45, 90], [75, 90]]
        self.assertAlmostEqual(gp.pose_features(tilted, BOX)["roll"], 14.04, places=1)
        smile = [[40, 50], [80, 50], [60, 70], [35, 90], [85, 90]]
        self.assertGreater(gp.pose_features(smile, BOX)["mouth"], gp.pose_features(FRONT, BOX)["mouth"])

    def test_missing_or_broken_landmarks_are_unmeasured(self):
        for points, box in [(None, BOX), (FRONT[:4], BOX), (FRONT, None), (FRONT, [0, 0, 4, 4]),
                            ([[float("nan"), 1]] + FRONT[1:], BOX)]:
            self.assertIsNone(gp.pose_features(points, box))

    def test_header_lists_differences_in_delivered_order(self):
        photo = gp.pose_features(FRONT, BOX)
        turned = gp.pose_features([[40, 50], [80, 50], [70, 70], [45, 90], [75, 90]], BOX)
        header = gp.pose_header(photo, [photo, None, turned])
        self.assertEqual(header, "v1;photo=+0.00,+0.0,0.38,0.40;1:+0.00,+0.0,+0.00,+0.00;2:na;3:+0.12,+0.0,+0.00,+0.00")
        self.assertEqual(gp.pose_header(None, [photo]), "v1;status=unmeasured:photo-face")


class PointsTransportTest(unittest.TestCase):
    def test_worker_returns_five_rounded_points(self):
        tools = str(Path(__file__).resolve().parents[1] / "tools")
        if tools not in sys.path:
            sys.path.insert(0, tools)
        import facefusion_identity_worker as worker
        self.assertEqual(worker._points([[1.234, 2.0], [3, 4], [5, 6], [7, 8], [9, 10.06]]),
                         [[1.2, 2.0], [3.0, 4.0], [5.0, 6.0], [7.0, 8.0], [9.0, 10.1]])
        self.assertIsNone(worker._points(None))
        self.assertIsNone(worker._points([[1, 2]]))

        def embed(models, path, box_out=None, points_out=None):
            if box_out is not None:
                box_out.append([1, 2, 3, 4])
            if points_out is not None:
                points_out.append(FRONT)
            return [1.0] + [0.0] * 511

        stdin = io.StringIO(json.dumps({"id": 1, "centroid": [1.0] + [0.0] * 511, "probes": ["a.png"], "faces": True})
                            + "\n" + json.dumps({"op": "quit"}) + "\n")
        stdout = io.StringIO()
        with patch.object(worker, "embed_largest_face", embed):
            worker.serve(Path("."), models="M", stdin=stdin, stdout=stdout)
        report = json.loads(stdout.getvalue().splitlines()[1].split("=", 1)[1])
        self.assertEqual(report["points"], [FRONT])

    def test_scorer_validates_points(self):
        self.assertEqual(valid_points(FRONT), [[40.0, 50.0], [80.0, 50.0], [60.0, 70.0], [45.0, 90.0], [75.0, 90.0]])
        for bad in [None, FRONT[:4], [[1, "x"]] * 5, [[float("inf"), 1]] * 5, "points"]:
            self.assertIsNone(valid_points(bad))

    def test_server_exposes_and_remembers_the_header(self):
        source = open(server.__file__, encoding="utf-8").read()
        self.assertIn("X-Retake-Redraw-Pose", source.split("Access-Control-Expose-Headers")[1][:6000])
        self.assertEqual(server.REDRAW_EVIDENCE_HEADERS["X-Retake-Redraw-Pose"], "pose")
        self.assertRegex(server.QUALITY_PIPELINE_REVISION, r"^portrait-quality-20261216-r(6[5-9]|[7-9]\d|[1-9]\d{2,})$")


class GenerateAndVerifyPoseTest(unittest.TestCase):
    def test_old_measure_without_points_reports_unmeasured(self):
        from tests.test_r60_redraw_tone import GenerateAndVerifyToneTest
        result = GenerateAndVerifyToneTest().run_job()
        self.assertEqual(result.headers["X-Retake-Redraw-Pose"], "v1;status=unmeasured:no-landmarks")

    def test_points_from_the_measure_are_reported_and_change_nothing(self):
        from tests import test_r60_redraw_tone as tone
        job = tone.GenerateAndVerifyToneTest()
        plain = job.run_job()
        original = gp.generate_and_verify

        def with_points(request, **kwargs):
            measure = kwargs["measure_faces"]

            def measured(centroid, paths):
                sims, boxes = measure(centroid, paths)
                points = []
                for box in boxes:
                    x0, y0, x1, y1 = box
                    w, h = x1 - x0, y1 - y0
                    points.append([[x0 + .3 * w, y0 + .4 * h], [x0 + .7 * w, y0 + .4 * h], [x0 + .5 * w, y0 + .6 * h],
                                   [x0 + .35 * w, y0 + .8 * h], [x0 + .65 * w, y0 + .8 * h]])
                return sims, boxes, points
            kwargs["measure_faces"] = measured
            return original(request, **kwargs)

        with patch.object(gp, "generate_and_verify", with_points):
            result = job.run_job()
        self.assertRegex(result.headers["X-Retake-Redraw-Pose"],
                         r"^v1;photo=\+0\.00,\+0\.0,0\.30,0\.40;1:\+0\.00,\+0\.0,\+0\.00,\+0\.00$")
        self.assertEqual(result.image, plain.image)
        self.assertEqual(result.headers["X-Retake-Similarity"], plain.headers["X-Retake-Similarity"])


if __name__ == "__main__":
    unittest.main()
