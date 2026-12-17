"""R109: report-only beard check. The delivered lower face against the cheeks is
compared with the person's own relation from the 25-photo profile; a fine-detail
ratio shows whether hair texture survived. Never changes a pixel."""
from __future__ import annotations

import math
import pathlib
import unittest

from tools import benchmark_catalog as bc
from tools import quality_objectives as qo
from tools.retake_benchmark import describe_row

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None

if cv2 is not None:
    from tools.retake_appearance import LOWER_FACE, beard_tone_header, face_regions
    from tests.test_fine_features import synthetic_mesh, synthetic_photo

ROOT = pathlib.Path(__file__).resolve().parents[1]
PERSON = (-50.0, 1.0, 3.0)


def face_mesh():
    points = synthetic_mesh()
    for k, index in enumerate(LOWER_FACE):
        t = math.pi * k / (len(LOWER_FACE) - 1)
        points[index] = (200 - 110 * math.cos(t), 240 + 117 * math.sin(t))
    points[2], points[50], points[280] = (200, 245), (120, 230), (280, 230)
    return points


def swap(image):
    return np.dstack((image, np.full(image.shape[:2], 255, np.uint8)))


@unittest.skipIf(cv2 is None, "OpenCV/NumPy yüklü değil")
class BeardToneTest(unittest.TestCase):
    def setUp(self):
        self.points = face_mesh()
        self.photo = synthetic_photo()
        self.lower, _ = face_regions(self.points, self.photo.shape[:2], 220)

    def with_lower(self, factor, noise=0.0, blur=0.0):
        rng = np.random.default_rng(2)
        image = self.photo.astype(np.float32)
        changed = image * factor + rng.normal(0, noise, image.shape) if noise else image * factor
        if blur:
            changed = cv2.GaussianBlur(changed, (0, 0), blur)
        return np.where(self.lower[:, :, None], changed, image).clip(0, 255).astype(np.uint8)

    def test_a_beard_as_dark_as_the_persons_is_not_flagged(self):
        header = beard_tone_header(self.photo, swap(self.with_lower(.55, noise=18)), self.points, 220, PERSON)
        self.assertRegex(header, r"^v1;delivered=-\d+\.\d,[^;]+;photo=[^;]+;person=-50\.0,\+1\.0,\+3\.0;gap=-\d+\.\d;texture=\d\.\d\d$")

    def test_a_lighter_and_smoothed_beard_is_flagged(self):
        header = beard_tone_header(self.photo, swap(self.with_lower(.85, blur=3.0)), self.points, 220, PERSON)
        self.assertIn("flags=beard-lighter,beard-smoothed", header)
        gap = float(header.split("gap=")[1].split(";")[0])
        self.assertGreaterEqual(gap, 15)

    def test_without_the_persons_profile_nothing_is_judged(self):
        header = beard_tone_header(self.photo, swap(self.with_lower(.85, blur=3.0)), self.points, 220, None)
        self.assertIn("person=unmeasured", header)
        self.assertNotIn("gap=", header)
        self.assertNotIn("flags=", header)
        self.assertIn("beard-lighter", beard_tone_header(self.photo, swap(self.with_lower(.85)), self.points, 220, PERSON))
        clean = beard_tone_header(self.photo, swap(self.with_lower(.85)), self.points, 220, (-5.0, 0.0, 0.0))
        self.assertNotIn("flags=", clean)  # no visible beard in the person's own photos

    def test_header_states_what_it_could_not_measure(self):
        self.assertEqual(beard_tone_header(self.photo, swap(self.photo), self.points, 30, PERSON), "v1;status=unmeasured:small-face")
        self.assertEqual(beard_tone_header(self.photo, swap(self.photo), None, 220, PERSON), "v1;status=unmeasured:no-mesh")
        self.assertEqual(beard_tone_header(self.photo, swap(self.photo)[:10], self.points, 220, PERSON), "v1;status=unmeasured:size")

    def test_outside_the_matte_the_photo_is_measured(self):
        changed = swap(self.with_lower(.85, blur=3.0))
        changed[:, :, 3] = 0
        header = beard_tone_header(self.photo, changed, self.points, 220, None)
        delivered = header.split("delivered=")[1].split(";")[0]
        photo = header.split("photo=")[1].split(";")[0]
        self.assertEqual(delivered, photo)


class BeardObjectiveTest(unittest.TestCase):
    def test_objective_and_vetoes(self):
        values, vetoes = qo.objectives({"X-Retake-Similarity": "0.70",
                                        "X-Retake-Beard-Tone": "v1;delivered=-26.0,-1.0,-2.0;photo=-1.0,+0.0,+0.0;person=-50.0,+1.0,+3.0;gap=+24.0;texture=1.05;flags=beard-lighter,beard-smoothed,<x>"})
        self.assertAlmostEqual(values["beard"], .4)
        self.assertEqual(vetoes, ["beard-lighter", "beard-smoothed"])
        values, vetoes = qo.objectives({"X-Retake-Similarity": "0.70",
                                        "X-Retake-Beard-Tone": "v1;delivered=-1.0,+0.0,+0.0;photo=-1.0,+0.0,+0.0;person=unmeasured;texture=1.40"})
        self.assertNotIn("beard", values)
        self.assertEqual(vetoes, [])

    def test_lab_reads_the_header(self):
        headers = {"x-retake-beard-tone": "v1;delivered=-26.0,-1.0,-2.0;photo=-1.0,+0.0,+0.0;person=-50.0,+1.0,+3.0;gap=+24.0;texture=1.05;flags=beard-lighter"}
        s = bc.summarize(headers)
        self.assertTrue(s["features"]["R109 sakal tonu"])
        self.assertEqual((s["beard_gap"], s["beard_flags"]), (24.0, ["beard-lighter"]))
        line = " ".join(describe_row(1, {"case": "kar", "status": "done", "seconds": 60, "headers": headers}, None))
        self.assertIn("sakal kişinin kendisine göre +24 L (tahmin) · beard-lighter", line)


class WiringTest(unittest.TestCase):
    def test_server_reports_and_exposes_without_deciding(self):
        server = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertIn('"X-Retake-Beard-Tone": beard_tone[:160]', server)
        self.assertIn("X-Retake-Lip-Tone, X-Retake-Beard-Tone,", server)
        self.assertEqual(server.count("beard_tone = beard_tone_header("), 1)
        self.assertLess(server.index("beard_tone = beard_tone_header("),
                        server.index("result = encode_preblended_result(target_path, final_output)"))
        self.assertNotIn("if beard_tone", server)


if __name__ == "__main__":
    unittest.main()
