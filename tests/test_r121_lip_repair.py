"""R121: opt-in lip/teeth tone repair. Lips flagged by R108 get the photo's own
lip-to-skin relation back (bounded per-channel gain, lip outline only); teeth
are touched only where the photo shows them; the mouth opening never changes."""
from __future__ import annotations

import pathlib
import unittest

from tools.self_correction import plan

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None

if cv2 is not None:
    from tools.fine_features import (FEATURES, LIP_GAIN_LIMIT, LIP_MIN_GAIN, _polygon, lip_tone_candidate,
                                     lip_tone_deviation, lip_tone_header, valid_mesh)
    from tests.test_fine_features import ellipse, synthetic_mesh, synthetic_photo
    from tests.test_r107_gaze_shift import swap
    from tests.test_r108_lip_tone import recolour_lips

ROOT = pathlib.Path(__file__).resolve().parents[1]
SERVER = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")


@unittest.skipIf(cv2 is None, "OpenCV/NumPy yüklü değil")
class LipCandidateTest(unittest.TestCase):
    def setUp(self):
        self.points = synthetic_mesh()
        self.photo = synthetic_photo()

    def test_matching_lips_propose_nothing(self):
        self.assertEqual(lip_tone_candidate(self.photo, swap(self.photo), self.points, 220), (None, "matched"))

    def test_pale_and_flushed_lips_move_back_toward_the_photo(self):
        for colour in ((130, 140, 170), (70, 50, 200)):
            changed = swap(recolour_lips(self.photo, colour))
            pixels, status = lip_tone_candidate(self.photo, changed, self.points, 220)
            self.assertEqual(status, "proposed")
            before = lip_tone_deviation(self.photo, changed, self.points)
            after = lip_tone_deviation(self.photo, pixels, self.points)
            self.assertGreater(before - after, LIP_MIN_GAIN, colour)

    def test_only_the_lips_change_and_the_gain_is_bounded(self):
        changed = swap(recolour_lips(self.photo, (130, 140, 170)))
        pixels, _ = lip_tone_candidate(self.photo, changed, self.points, 220)
        lips = _polygon(valid_mesh(self.points, self.photo.shape[:2]), "lips", self.photo.shape[:2])
        moved = np.any(pixels[:, :, :3] != changed[:, :, :3], axis=2)
        self.assertTrue(moved.any())
        self.assertFalse((moved & ~lips).any())
        ratio = (pixels[:, :, :3][lips].astype(float) + 1) / (changed[:, :, :3][lips].astype(float) + 1)
        self.assertLessEqual(ratio.max(), 1 + LIP_GAIN_LIMIT + 0.02)
        self.assertGreaterEqual(ratio.min(), 1 - LIP_GAIN_LIMIT - 0.02)
        self.assertTrue(np.array_equal(pixels[:, :, 3], changed[:, :, 3]))

    def test_teeth_only_where_the_photo_shows_them(self):
        points = self.points.copy()
        ellipse(FEATURES["mouth_inner"], (200, 290), 36, 9, points)
        photo = self.photo.copy()
        cv2.ellipse(photo, (200, 290), (35, 8), 0, 0, 360, (40, 30, 60), -1)
        cv2.rectangle(photo, (175, 283), (225, 289), (220, 228, 235), -1)
        dull = photo.copy()
        cv2.rectangle(dull, (175, 283), (225, 289), (120, 130, 140), -1)
        pixels, status = lip_tone_candidate(photo, swap(dull), points, 220)
        self.assertEqual(status, "proposed")
        self.assertLess(lip_tone_deviation(photo, pixels, points), lip_tone_deviation(photo, swap(dull), points))
        # A mouth whose teeth the photo hides: new bright teeth are not "repaired" into it,
        # and nothing is generated either.
        hidden = photo.copy()
        cv2.ellipse(hidden, (200, 290), (35, 8), 0, 0, 360, (40, 30, 60), -1)
        self.assertIn("teeth=hidden", lip_tone_header(hidden, swap(photo), points, 220))
        self.assertEqual(lip_tone_candidate(hidden, swap(photo), points, 220), (None, "matched"))

    def test_invalid_input(self):
        self.assertEqual(lip_tone_candidate(self.photo, self.photo, self.points, 220)[1], "unmeasured")
        self.assertEqual(lip_tone_candidate(self.photo, swap(self.photo), None, 220)[1], "no-mesh")


class LipWiringTest(unittest.TestCase):
    def block(self):
        start = SERVER.index("# R121 (opt-in, RETAKE_LIP_REPAIR=1)")
        return SERVER[start:SERVER.index("# R119 (opt-in, RETAKE_SELF_CORRECTION=1)", start)]

    def test_default_off_and_gated(self):
        text = self.block()
        self.assertIn('lip_repair = "off"', text)
        self.assertIn('os.environ.get("RETAKE_LIP_REPAIR") == "1"', text)
        self.assertIn('measured_finish(baseline, pixels, "lips", lip_gain, LIP_MIN_GAIN)', text)
        self.assertLess(text.index("if winner:"), text.index("shutil.copyfile(path, final_output)"))
        self.assertIn('lip_repair = "error"', text)

    def test_header_health_cors_revision(self):
        self.assertIn('"X-Retake-Lip-Repair": lip_repair[:40]', SERVER)
        self.assertIn("X-Retake-Gaze-Repair, X-Retake-Lip-Repair, ", SERVER)
        self.assertIn('"lip_repair": os.environ.get("RETAKE_LIP_REPAIR") == "1"', SERVER)
        self.assertRegex(SERVER, r'portrait-quality-20261216-r1(2[2-9]|[3-9]\d)')

    def test_shadow_plan_names_the_lip_step(self):
        pale = {"X-Retake-Lip-Tone": "v1;lips=+27.2,-9.9,+6.8;teeth=closed;flags=lips-pale"}
        self.assertEqual(plan({**pale, "X-Retake-Lip-Repair": "off"})["would_retry"], ["lips"])
        self.assertEqual(plan({**pale, "X-Retake-Lip-Repair": "identity-rejected"})["would_retry"], [])


if __name__ == "__main__":
    unittest.main()
