"""R108: report-only lip and teeth tone against the skin around the mouth, so
an overall exposure or white-balance change does not read as a lip change."""
from __future__ import annotations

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
    from tools.fine_features import FEATURES, lip_tone_header
    from tests.test_fine_features import ellipse, synthetic_mesh, synthetic_photo

ROOT = pathlib.Path(__file__).resolve().parents[1]


def swap(image):
    return np.dstack((image, np.full(image.shape[:2], 255, np.uint8)))


def recolour_lips(image, colour):
    out = image.copy()
    cv2.ellipse(out, (200, 290), (44, 15), 0, 0, 360, colour, -1)
    return out


@unittest.skipIf(cv2 is None, "OpenCV/NumPy yüklü değil")
class LipToneTest(unittest.TestCase):
    def setUp(self):
        self.points = synthetic_mesh()
        self.photo = synthetic_photo()

    def test_exposure_white_balance_and_noise_are_not_lip_changes(self):
        rng = np.random.default_rng(1)
        darker = (self.photo * 0.7).astype(np.uint8)
        warmer = np.clip(self.photo.astype(np.float32) * (0.9, 1.0, 1.1), 0, 255).astype(np.uint8)
        noisy = np.clip(self.photo + rng.normal(0, 8, self.photo.shape), 0, 255).astype(np.uint8)
        for image in (self.photo, darker, warmer, noisy):
            header = lip_tone_header(self.photo, swap(image), self.points, 220)
            self.assertNotIn("flags=", header, header)
        self.assertEqual(lip_tone_header(self.photo, swap(self.photo), self.points, 220),
                         "v1;lips=+0.0,+0.0,+0.0;teeth=closed")

    def test_pale_and_flushed_lips_are_flagged(self):
        pale = lip_tone_header(self.photo, swap(recolour_lips(self.photo, (130, 140, 170))), self.points, 220)
        self.assertIn("flags=lips-pale,lips-lighter", pale)
        flushed = lip_tone_header(self.photo, swap(recolour_lips(self.photo, (70, 50, 200))), self.points, 220)
        self.assertIn("lips-flushed", flushed)

    def test_teeth_brightness_only_where_teeth_show(self):
        points = self.points.copy()
        ellipse(FEATURES["mouth_inner"], (200, 290), 36, 9, points)
        photo = self.photo.copy()
        cv2.ellipse(photo, (200, 290), (35, 8), 0, 0, 360, (40, 30, 60), -1)
        cv2.rectangle(photo, (175, 283), (225, 289), (220, 228, 235), -1)
        self.assertIn("teeth=+0.0", lip_tone_header(photo, swap(photo), points, 220))
        dull = photo.copy()
        cv2.rectangle(dull, (175, 283), (225, 289), (120, 130, 140), -1)
        self.assertIn("flags=teeth-duller", lip_tone_header(photo, swap(dull), points, 220))
        dark = photo.copy()
        cv2.ellipse(dark, (200, 290), (35, 8), 0, 0, 360, (40, 30, 60), -1)
        self.assertIn("teeth=hidden", lip_tone_header(dark, swap(dark), points, 220))

    def test_header_states_what_it_could_not_measure(self):
        self.assertEqual(lip_tone_header(self.photo, swap(self.photo), self.points, 30), "v1;status=unmeasured:small-face")
        self.assertEqual(lip_tone_header(self.photo, swap(self.photo), None, 220), "v1;status=unmeasured:no-mesh")

    def test_outside_the_matte_the_photo_is_measured(self):
        changed = swap(recolour_lips(self.photo, (130, 140, 170)))
        changed[:, :, 3] = 0
        self.assertEqual(lip_tone_header(self.photo, changed, self.points, 220), "v1;lips=+0.0,+0.0,+0.0;teeth=closed")


class LipObjectiveTest(unittest.TestCase):
    def test_lip_tone_objective_and_vetoes(self):
        values, vetoes = qo.objectives({"X-Retake-Similarity": "0.70",
                                        "X-Retake-Lip-Tone": "v1;lips=+27.2,-9.9,+6.8;teeth=closed;flags=lips-pale,lips-lighter,<x>"})
        self.assertEqual(values["lips"], 0.0)
        self.assertEqual(vetoes, ["lips-pale", "lips-lighter"])
        values, vetoes = qo.objectives({"X-Retake-Similarity": "0.70", "X-Retake-Lip-Tone": "v1;lips=+2.0,-0.9,+0.1;teeth=+3.0"})
        self.assertAlmostEqual(values["lips"], 0.9)
        self.assertEqual(vetoes, [])
        values, _ = qo.objectives({"X-Retake-Similarity": "0.70", "X-Retake-Lip-Tone": "v1;status=unmeasured:no-mesh"})
        self.assertNotIn("lips", values)

    def test_lab_reads_the_header(self):
        headers = {"x-retake-lip-tone": "v1;lips=+0.0,+0.0,+0.0;teeth=-42.3;flags=teeth-duller"}
        s = bc.summarize(headers)
        self.assertTrue(s["features"]["R108 dudak ve diş tonu"])
        self.assertEqual(s["lip_flags"], ["teeth-duller"])
        line = " ".join(describe_row(1, {"case": "kar", "status": "done", "seconds": 60, "headers": headers}, None))
        self.assertIn("dudak/diş uyarısı teeth-duller (tahmin)", line)


class WiringTest(unittest.TestCase):
    def test_server_reports_and_exposes_without_deciding(self):
        server = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertIn('"X-Retake-Lip-Tone": lip_tone[:120]', server)
        self.assertIn("X-Retake-Gaze-Shift, X-Retake-Lip-Tone,", server)
        self.assertEqual(server.count("lip_tone_header("), 1)
        self.assertLess(server.index("lip_tone = lip_tone_header"),
                        server.index("result = encode_preblended_result(target_path, final_output)"))
        self.assertNotIn("if lip_tone", server)


if __name__ == "__main__":
    unittest.main()
