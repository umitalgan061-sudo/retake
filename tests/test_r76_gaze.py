"""R76 (report only): where the eyes look, against the photo.

On 2026-12-17 the user's GPU report showed a redraw at r69 whose head turn
matched the photo (R65 said "fotoğrafa yakın") while the person in the photo
looked to the side and the redrawn face looked at the camera. Five landmarks
cannot see the iris, so R76 estimates gaze from where the eye's white shows
around the iris. It is an estimate, reported only; it changes no choice.
"""
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

from tools import generative_portrait as gp
from tools import facefusion_local_server as server

SKIN = (196, 150, 125)


def face(iris_dx: int, size=(200, 120), eyes=((60, 60), (140, 60))) -> Image.Image:
    """Two drawn eyes (white almond, dark iris shifted by iris_dx px)."""
    image = Image.new("RGB", size, SKIN)
    draw = ImageDraw.Draw(image)
    for x, y in eyes:
        draw.ellipse((x - 22, y - 8, x + 22, y + 8), fill=(238, 236, 232))
        draw.ellipse((x + iris_dx - 8, y - 8, x + iris_dx + 8, y + 8), fill=(55, 40, 30))
    return image


POINTS = [[60, 60], [140, 60], [100, 80], [75, 100], [125, 100]]


class GazeFeaturesTest(unittest.TestCase):
    def test_ahead_left_and_right_are_told_apart(self):
        ahead = gp.gaze_features(face(0), POINTS)
        right = gp.gaze_features(face(12), POINTS)
        left = gp.gaze_features(face(-12), POINTS)
        self.assertLess(abs(ahead), gp.GAZE_SIDE)
        self.assertLessEqual(right, -gp.GAZE_SIDE)
        self.assertGreaterEqual(left, gp.GAZE_SIDE)
        self.assertGreaterEqual(abs(right - ahead), gp.GAZE_NOTE)

    def test_landmark_on_the_pupil_still_reads_the_side(self):
        # Many detectors put the eye point on the pupil; the white then lies on one side only.
        shifted = [[72, 60], [152, 60], *POINTS[2:]]
        self.assertLessEqual(gp.gaze_features(face(12), shifted), -gp.GAZE_SIDE)

    def test_unmeasurable_eyes_are_none(self):
        flat = Image.new("RGB", (200, 120), SKIN)
        self.assertIsNone(gp.gaze_features(flat, POINTS))                        # no contrast, no white
        self.assertIsNone(gp.gaze_features(face(0), [[60, 60], [70, 60]]))       # face too small
        self.assertIsNone(gp.gaze_features(face(0), [[2, 2], [198, 2]]))         # windows off the image
        self.assertIsNone(gp.gaze_features(face(0), None))
        self.assertIsNone(gp.gaze_features(face(0), [[float("nan"), 1], [3, 4]]))

    def test_header_keeps_delivered_order(self):
        self.assertEqual(gp.gaze_header(-0.62, [0.05, None]), "v1;photo=-0.62;1:+0.05;2:na")
        self.assertEqual(gp.gaze_header(None, [0.1]), "v1;status=unmeasured:photo-eyes")

    def test_server_exposes_and_remembers_the_header(self):
        source = open(server.__file__, encoding="utf-8").read()
        self.assertIn("X-Retake-Redraw-Gaze", source.split("Access-Control-Expose-Headers")[1][:6000])
        self.assertEqual(server.REDRAW_EVIDENCE_HEADERS["X-Retake-Redraw-Gaze"], "gaze")
        self.assertRegex(server.QUALITY_PIPELINE_REVISION, r"^portrait-quality-20261216-r(7[6-9]|[89]\d|[1-9]\d{2,})$")


class GenerateAndVerifyGazeTest(unittest.TestCase):
    def test_old_measure_without_points_reports_unmeasured(self):
        from tests.test_r60_redraw_tone import GenerateAndVerifyToneTest
        result = GenerateAndVerifyToneTest().run_job()
        self.assertEqual(result.headers["X-Retake-Redraw-Gaze"], "v1;status=unmeasured:no-landmarks")

    def test_gaze_is_reported_and_changes_nothing(self):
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
        self.assertRegex(result.headers["X-Retake-Redraw-Gaze"],
                         r"^v1;(status=unmeasured:photo-eyes|photo=[+-]\d\.\d{2}(;\d:(na|[+-]\d\.\d{2}))*)$")
        self.assertEqual(result.image, plain.image)
        self.assertEqual(result.headers["X-Retake-Similarity"], plain.headers["X-Retake-Similarity"])


if __name__ == "__main__":
    unittest.main()
