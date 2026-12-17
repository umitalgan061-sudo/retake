"""R68 (report only): face width/height and eye span of redraw candidates against the photo.

The head-scale gate (R55) compares face height only. A face stretched or
squeezed sideways (proportions, lens distortion) passes it. R68 reports each
delivered candidate's face aspect relative to the photo and its eye-span
difference from the five landmarks. It changes no choice.
"""
import unittest
from unittest.mock import patch

from tools import generative_portrait as gp
from tools import facefusion_local_server as server

FRONT = [[40, 50], [80, 50], [60, 70], [45, 90], [75, 90]]


class FaceProportionsTest(unittest.TestCase):
    def test_aspect_and_eye_span(self):
        found = gp.face_proportions([20, 20, 100, 120], FRONT)
        self.assertAlmostEqual(found["aspect"], 0.8)
        self.assertAlmostEqual(found["eyes"], 0.5)
        self.assertIsNone(gp.face_proportions([20, 20, 100, 120])["eyes"], "no landmarks: aspect only")
        for box in [None, [0, 0, 4, 4], ["a", 0, 1, 1]]:
            self.assertIsNone(gp.face_proportions(box, FRONT))

    def test_header_lists_relative_aspect_in_delivered_order(self):
        photo = gp.face_proportions([0, 0, 80, 100], FRONT)
        wide = gp.face_proportions([0, 0, 92, 100], FRONT)
        self.assertEqual(gp.proportion_header(photo, [photo, None, wide, gp.face_proportions([0, 0, 80, 100])]),
                         "v1;photo=0.80,0.50;1:1.00,+0.00;2:na;3:1.15,-0.07;4:1.00,na")
        self.assertEqual(gp.proportion_header(None, [photo]), "v1;status=unmeasured:photo-face")

    def test_server_exposes_and_remembers_the_header(self):
        source = open(server.__file__, encoding="utf-8").read()
        self.assertIn("X-Retake-Redraw-Proportions", source.split("Access-Control-Expose-Headers")[1][:6000])
        self.assertEqual(server.REDRAW_EVIDENCE_HEADERS["X-Retake-Redraw-Proportions"], "proportions")
        self.assertRegex(server.QUALITY_PIPELINE_REVISION, r"^portrait-quality-20261216-r(6[8-9]|[7-9]\d|[1-9]\d{2,})$")


class GenerateAndVerifyProportionsTest(unittest.TestCase):
    def test_every_local_redraw_reports_proportions_and_keeps_the_image(self):
        from tests.test_r60_redraw_tone import GenerateAndVerifyToneTest
        job = GenerateAndVerifyToneTest()
        plain = job.run_job()
        self.assertRegex(plain.headers["X-Retake-Redraw-Proportions"], r"^v1;photo=\d\.\d\d,na;1:1\.00,na$")
        original = gp.generate_and_verify

        def wider(request, **kwargs):
            measure = kwargs["measure_faces"]

            def measured(centroid, paths):
                sims, boxes = measure(centroid, paths)
                return sims, [boxes[0]] + [[b[0] - 6, b[1], b[2] + 6, b[3]] for b in boxes[1:]]
            kwargs["measure_faces"] = measured
            return original(request, **kwargs)

        with patch.object(gp, "generate_and_verify", wider):
            result = job.run_job()
        aspect = float(result.headers["X-Retake-Redraw-Proportions"].split(";")[2].split(":")[1].split(",")[0])
        self.assertGreater(aspect, 1.05)
        self.assertEqual(result.image, plain.image)


if __name__ == "__main__":
    unittest.main()
