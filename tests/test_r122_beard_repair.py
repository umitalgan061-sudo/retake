"""R122: opt-in beard repair. A beard clearly lighter than the person's own
(R109) gets only its hair-like pixels darkened; bare skin and colour stay. A
smoothed beard or a flattening proposal is refused: no dark flat patch."""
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
    from tools.retake_appearance import (BEARD_MIN_GAIN, _lab, beard_gap, beard_repair_candidate, face_regions)
    from tests.test_fine_features import synthetic_photo
    from tests.test_r109_beard_tone import PERSON, face_mesh, swap

ROOT = pathlib.Path(__file__).resolve().parents[1]
SERVER = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")


@unittest.skipIf(cv2 is None, "OpenCV/NumPy yüklü değil")
class BeardCandidateTest(unittest.TestCase):
    def setUp(self):
        self.points = face_mesh()
        self.photo = synthetic_photo()
        self.lower, self.cheeks = face_regions(self.points, self.photo.shape[:2], 220)

    def with_lower(self, factor, noise=0.0, blur=0.0):
        rng = np.random.default_rng(2)
        image = self.photo.astype(np.float32)
        changed = image * factor + rng.normal(0, noise, image.shape) if noise else image * factor
        if blur:
            changed = cv2.GaussianBlur(changed, (0, 0), blur)
        return np.where(self.lower[:, :, None], changed, image).clip(0, 255).astype(np.uint8)

    def test_a_lighter_textured_beard_moves_toward_the_person(self):
        delivered = swap(self.with_lower(.85, noise=18))
        pixels, status = beard_repair_candidate(self.photo, delivered, self.points, 220, PERSON)
        self.assertEqual(status, "proposed")
        before = beard_gap(self.photo, delivered, self.points, 220, PERSON)
        after = beard_gap(self.photo, pixels, self.points, 220, PERSON)
        self.assertGreater(before - after, BEARD_MIN_GAIN)

    def test_only_hair_like_lower_face_pixels_darken_and_colour_stays(self):
        delivered = swap(self.with_lower(.85, noise=18))
        pixels, _ = beard_repair_candidate(self.photo, delivered, self.points, 220, PERSON)
        moved = np.any(pixels[:, :, :3] != delivered[:, :, :3], axis=2)
        self.assertFalse((moved & ~self.lower).any())
        before, after = _lab(delivered[:, :, :3]), _lab(pixels[:, :, :3])
        self.assertTrue(np.all(after[:, :, 0][moved] <= before[:, :, 0][moved] + 1))
        cheek_l = before[:, :, 0][self.cheeks].mean()
        bare = self.lower & (before[:, :, 0] >= cheek_l)
        self.assertLessEqual(np.abs(after[:, :, 0][bare] - before[:, :, 0][bare]).max(), 1.0)
        self.assertLess(np.abs(after[:, :, 1:][moved] - before[:, :, 1:][moved]).mean(), 3.0)

    def test_a_smoothed_beard_is_not_painted_dark(self):
        delivered = swap(self.with_lower(.85, blur=3.0))
        self.assertEqual(beard_repair_candidate(self.photo, delivered, self.points, 220, PERSON), (None, "texture-lost"))

    def test_a_matching_beard_or_no_profile_proposes_nothing(self):
        dark = swap(self.with_lower(.55, noise=18))
        self.assertEqual(beard_repair_candidate(self.photo, dark, self.points, 220, PERSON), (None, "matched"))
        light = swap(self.with_lower(.85, noise=18))
        self.assertEqual(beard_repair_candidate(self.photo, light, self.points, 220, None), (None, "no-profile"))
        self.assertEqual(beard_repair_candidate(self.photo, self.photo, self.points, 220, PERSON)[1], "unmeasured")


class BeardWiringTest(unittest.TestCase):
    def block(self):
        start = SERVER.index("# R122 (opt-in, RETAKE_BEARD_REPAIR=1)")
        return SERVER[start:SERVER.index("# R119 (opt-in, RETAKE_SELF_CORRECTION=1)", start)]

    def test_default_off_and_gated(self):
        text = self.block()
        self.assertIn('beard_repair = "off"', text)
        self.assertIn('os.environ.get("RETAKE_BEARD_REPAIR") == "1"', text)
        self.assertIn('measured_finish(baseline, pixels, "beard", beard_gain, BEARD_MIN_GAIN)', text)
        self.assertLess(text.index("if winner:"), text.index("shutil.copyfile(path, final_output)"))
        self.assertIn('beard_repair = "error"', text)

    def test_header_health_cors_revision(self):
        self.assertIn('"X-Retake-Beard-Repair": beard_repair[:40]', SERVER)
        self.assertIn("X-Retake-Lip-Repair, X-Retake-Beard-Repair, ", SERVER)
        self.assertIn('"beard_repair": os.environ.get("RETAKE_BEARD_REPAIR") == "1"', SERVER)
        self.assertRegex(SERVER, r'"portrait-quality-20261216-r1(2[3-9]|[3-9]\d)"')

    def test_shadow_plan(self):
        light = {"X-Retake-Beard-Tone": "v1;delivered=-30.0,+0.0,+0.0;photo=-5.0,+0.0,+0.0;person=-50.0,+1.0,+3.0;gap=+20.0;texture=1.40;flags=beard-lighter"}
        self.assertEqual(plan({**light, "X-Retake-Beard-Repair": "off"})["would_retry"], ["beard"])
        for status in ("texture-lost", "flat-risk", "gain-insufficient"):
            self.assertEqual(plan({**light, "X-Retake-Beard-Repair": status})["would_retry"], [], status)


if __name__ == "__main__":
    unittest.main()
