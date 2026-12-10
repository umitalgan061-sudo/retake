"""R39: the persistent weak spots say why they stayed weak."""
import unittest

import cv2
import numpy as np

from tools import facefusion_local_server as srv
from tools.neck_harmonization import harmonize_neck
from tools.photo_naturalness import naturalness


def scene(shift_lab):
    """A skin-toned photo with an elliptical 'edited face' shifted in Lab."""
    original = np.zeros((240, 240, 3), np.uint8)
    original[:] = (120, 150, 200)                     # BGR skin-ish
    lab = cv2.cvtColor(original, cv2.COLOR_BGR2LAB).astype(np.float32)
    mask = np.zeros((240, 240), np.uint8)
    cv2.ellipse(mask, (120, 120), (60, 80), 0, 0, 360, 1, -1)
    edited = lab.copy()
    edited[mask > 0] += np.array(shift_lab, np.float32)
    result = cv2.cvtColor(np.clip(edited, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)
    return result, original, mask


class SeamAndToneDiagnosisTest(unittest.TestCase):
    def test_colour_seam_and_redder_face_are_named(self):
        result, original, mask = scene((0, 12, 0))      # a: towards red
        report = naturalness(result, original, face_width=120.0, mask=mask)
        self.assertEqual(report["details"]["border_channel"], "red-green")
        self.assertEqual(report["details"]["tone_shift"], "redder")

    def test_brightness_seam_and_bluer_face_are_named(self):
        result, original, mask = scene((20, 0, -6))
        report = naturalness(result, original, face_width=120.0, mask=mask)
        self.assertEqual(report["details"]["border_channel"], "brightness")
        self.assertEqual(report["details"]["tone_shift"], "bluer")

    def test_unchanged_photo_has_no_tone_verdict(self):
        result, original, mask = scene((0, 0, 0))
        details = naturalness(result, original, face_width=120.0, mask=mask).get("details", {})
        self.assertNotIn("tone_shift", details)


class EyeAndNeckDiagnosisTest(unittest.TestCase):
    def test_eye_outcomes_are_whitelisted(self):
        self.assertEqual(srv.format_eye_outcomes({"eye_r": "present", "eye_l": "none-in-photo"}),
                         "eye_l:none-in-photo,eye_r:present")
        self.assertEqual(srv.format_eye_outcomes({"eye_l": "C:\\x", "Eye R": "present"}), "")
        self.assertEqual(srv.format_eye_outcomes(None), "")

    def test_skin_uncertain_names_its_cause(self):
        original = np.full((300, 300, 3), 128, np.uint8)       # colourless grey photo
        composite = cv2.cvtColor(original, cv2.COLOR_BGR2BGRA)
        bounds = {"x": 90.0, "y": 60.0, "width": 120.0, "height": 150.0}
        mesh = [[150.0 + 40 * np.cos(i), 140.0 + 50 * np.sin(i)] for i in range(478)]
        mesh[205] = [120.0, 170.0]
        mesh[425] = [180.0, 170.0]
        report = {}
        result, status, count = harmonize_neck(original, composite, bounds, mesh, report)
        self.assertEqual((result, status, count), (None, "skin-uncertain", 0))
        self.assertEqual(report, {"reason": "colourless-anchor"})
        # Skin-toned and unchanged: a different status, so no reason is set.
        skin = original.copy()
        skin[:] = (120, 150, 200)
        report = {}
        _, status, _ = harmonize_neck(skin, cv2.cvtColor(skin, cv2.COLOR_BGR2BGRA), bounds, mesh, report)
        self.assertEqual(status, "already-balanced")
        self.assertEqual(report, {})
        # Callers that pass no report keep working.
        self.assertEqual(harmonize_neck(original, composite, bounds, mesh)[1], "skin-uncertain")

    def test_revision_and_exposed_headers(self):
        # The revision itself is pinned by the newest release's tests.
        self.assertRegex(srv.QUALITY_PIPELINE_REVISION, r"^portrait-quality-\d{8}-r\d+$")
        self.assertEqual(srv.CALIBRATION_EPOCH, "portrait-quality-20261209-r34",
                         "R39 adds diagnostics only; the learned variant order is kept")


if __name__ == "__main__":
    unittest.main()
