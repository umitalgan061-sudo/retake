"""R97: the lid opening is also measured as rows of the photo's eye outline
that stay open, because the R44 contrast check reads a half-lowered lid with
dark lashes as "matched". Report-only unless RETAKE_EYE_HEIGHT_TRIGGER=1."""
from __future__ import annotations

import pathlib
import unittest

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None

if cv2 is not None:
    from tools.fine_features import (eye_height_header, eye_open_ratio, eye_opening_heights,
                                     open_eye_candidate, EYE_HEIGHT_LOWERED)
    from tests.test_fine_features import synthetic_mesh, synthetic_photo
    from tests.test_r44_eye_opening import open_eyes

ROOT = pathlib.Path(__file__).resolve().parents[1]
EYES = ("eye_r", "eye_l")


def half_lowered(image, cover):
    """Lid skin over the top `cover` share of each opening, lash line at its edge."""
    out = image.copy()
    for centre in ((140, 170), (260, 170)):
        edge = int(centre[1] - 11 + 22 * cover)
        cv2.rectangle(out, (centre[0] - 30, centre[1] - 13), (centre[0] + 30, edge), (150, 170, 205), -1)
        cv2.line(out, (centre[0] - 26, edge), (centre[0] + 26, edge), (30, 30, 40), 3)
    return out


def swap(image):
    return np.dstack((image, np.full(image.shape[:2], 255, np.uint8)))


@unittest.skipIf(cv2 is None, "OpenCV/NumPy yüklü değil")
class EyeHeightTest(unittest.TestCase):
    def setUp(self):
        self.points = synthetic_mesh()
        self.photo = open_eyes(synthetic_photo())

    def test_unchanged_blurred_or_noisy_eyes_keep_their_height(self):
        rng = np.random.default_rng(1)
        noisy = np.clip(self.photo + rng.normal(0, 8, self.photo.shape), 0, 255).astype(np.uint8)
        for image in (self.photo, cv2.GaussianBlur(self.photo, (0, 0), 0.8), noisy, (self.photo * 0.7).astype(np.uint8)):
            heights = eye_opening_heights(self.photo, image, self.points)
            self.assertTrue(all(value > 0.85 for value in heights.values()), heights)

    def test_half_lowered_lid_that_contrast_calls_matched_reads_lower(self):
        lowered = half_lowered(self.photo, 0.6)
        # The failure R97 exists for: contrast keeps ≥65 % so R44 says matched.
        self.assertGreaterEqual(eye_open_ratio(self.photo, lowered, self.points, EYES), 0.65)
        self.assertEqual(open_eye_candidate(self.photo, swap(lowered), self.points, 220)[1], "matched")
        heights = eye_opening_heights(self.photo, lowered, self.points)
        self.assertTrue(all(value <= EYE_HEIGHT_LOWERED for value in heights.values()), heights)
        self.assertEqual(eye_height_header(self.photo, swap(lowered), self.points, 220),
                         "v1;eye_r=0.52;eye_l=0.52;lowered=eye_r,eye_l")
        light = eye_opening_heights(self.photo, half_lowered(self.photo, 0.3), self.points)
        self.assertTrue(all(value > EYE_HEIGHT_LOWERED for value in light.values()), light)

    def test_trigger_flag_only_widens_the_existing_verified_restore(self):
        lowered = swap(half_lowered(self.photo, 0.6))
        candidate, status, eyes = open_eye_candidate(self.photo, lowered, self.points, 220, height_trigger=True)
        self.assertEqual(status, "proposed")
        self.assertEqual(set(eyes), set(EYES))
        np.testing.assert_array_equal(candidate[:, :, 3], lowered[:, :, 3])
        # An unchanged eye is still left alone with the flag on.
        self.assertEqual(open_eye_candidate(self.photo, swap(self.photo), self.points, 220, height_trigger=True)[:2],
                         (None, "matched"))

    def test_header_states_what_it_could_not_measure(self):
        self.assertEqual(eye_height_header(self.photo, swap(self.photo), self.points, 30), "v1;status=unmeasured:small-face")
        self.assertEqual(eye_height_header(self.photo, swap(self.photo), None, 220), "v1;status=unmeasured:no-mesh")
        shut = synthetic_mesh(eye_ry=2.0)
        self.assertEqual(eye_height_header(self.photo, swap(self.photo), shut, 220),
                         "v1;eye_r=closed-in-photo;eye_l=closed-in-photo")
        hidden = swap(half_lowered(self.photo, 0.6))
        hidden[:, :, 3] = 0  # outside the swap matte the photo itself is delivered
        self.assertEqual(eye_height_header(self.photo, hidden, self.points, 220), "v1;eye_r=1.00;eye_l=1.00")


class ServerWiringTest(unittest.TestCase):
    def test_header_is_sent_exposed_and_the_trigger_defaults_off(self):
        source = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertIn('"X-Retake-Eye-Height": eye_height[:120]', source)
        self.assertIn("X-Retake-Eye-Height", source.split("Access-Control-Expose-Headers")[1][:8000])
        self.assertIn('height_trigger=os.environ.get("RETAKE_EYE_HEIGHT_TRIGGER") == "1"', source)


if __name__ == "__main__":
    unittest.main()
