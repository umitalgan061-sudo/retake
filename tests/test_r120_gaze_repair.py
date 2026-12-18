"""R120: opt-in gaze repair. Where R107 sees an iris/pupil that moved, the
photo's own eye interior is proposed back (gaze direction from the photo, no
iris drawn), verified by the same finishing tournament. Default off."""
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
    from tools.fine_features import (GAZE_MIN_GAIN, gaze_restore_candidate, gaze_shift_amount)
    from tests.test_fine_features import synthetic_mesh, synthetic_photo
    from tests.test_r44_eye_opening import open_eyes
    from tests.test_r107_gaze_shift import look, swap

ROOT = pathlib.Path(__file__).resolve().parents[1]
SERVER = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")


@unittest.skipIf(cv2 is None, "OpenCV/NumPy yüklü değil")
class GazeCandidateTest(unittest.TestCase):
    def setUp(self):
        self.points = synthetic_mesh()
        photo = open_eyes(synthetic_photo())
        # Fine skin texture, as in a real photo, so the lids and skin around
        # each eye can confirm (or refute) the alignment.
        grain = np.random.default_rng(3).normal(0, 14, photo.shape[:2]).astype(np.float32)
        grain = cv2.GaussianBlur(grain, (0, 0), 1.5)
        self.photo = np.clip(photo + grain[:, :, None], 0, 255).astype(np.uint8)

    def test_unchanged_gaze_proposes_nothing(self):
        pixels, status, eyes = gaze_restore_candidate(self.photo, swap(self.photo), self.points, 220)
        self.assertIsNone(pixels)
        self.assertEqual((status, eyes), ("matched", ()))

    def test_moved_iris_gets_the_photo_gaze_back(self):
        moved = swap(look(self.photo, (9, 9)))
        pixels, status, eyes = gaze_restore_candidate(self.photo, moved, self.points, 220)
        self.assertEqual(status, "proposed")
        self.assertEqual(set(eyes), {"eye_r", "eye_l"})
        before = gaze_shift_amount(self.photo, moved, self.points, eyes)
        after = gaze_shift_amount(self.photo, pixels, self.points, eyes)
        self.assertGreater(before - after, GAZE_MIN_GAIN)
        self.assertLess(after, 0.05)

    def test_only_the_eye_interior_changes(self):
        moved = swap(look(self.photo, (9, 9)))
        pixels, _, _ = gaze_restore_candidate(self.photo, moved, self.points, 220)
        changed = np.any(pixels[:, :, :3] != moved[:, :, :3], axis=2)
        ys, xs = np.nonzero(changed)
        self.assertTrue(changed.any())
        # Changes stay inside the two eye boxes; the rest of the face is untouched.
        self.assertTrue(np.all((ys > 140) & (ys < 200)))
        self.assertTrue(np.array_equal(pixels[:, :, 3], moved[:, :, 3]))

    def test_one_moved_eye_restores_only_that_eye(self):
        moved = swap(look(self.photo, (9, 0)))
        _, status, eyes = gaze_restore_candidate(self.photo, moved, self.points, 220)
        self.assertEqual((status, eyes), ("proposed", ("eye_r",)))

    def test_a_moved_whole_eye_is_not_repaired(self):
        shifted = swap(np.roll(self.photo, 8, axis=1))
        pixels, status, _ = gaze_restore_candidate(self.photo, shifted, self.points, 220)
        self.assertIsNone(pixels)
        self.assertEqual(status, "alignment-uncertain")

    def test_invalid_input_is_unmeasured(self):
        self.assertEqual(gaze_restore_candidate(self.photo, self.photo, self.points, 220)[1], "unmeasured")
        self.assertEqual(gaze_restore_candidate(self.photo, swap(self.photo), self.points, 20)[1], "unmeasured")
        self.assertEqual(gaze_restore_candidate(self.photo, swap(self.photo), None, 220)[1], "no-mesh")


class GazeWiringTest(unittest.TestCase):
    def block(self):
        start = SERVER.index("# R120 (opt-in, RETAKE_GAZE_REPAIR=1)")
        return SERVER[start:SERVER.index("# R119 (opt-in, RETAKE_SELF_CORRECTION=1)", start)]

    def test_default_off_and_gated_by_the_tournament(self):
        text = self.block()
        self.assertIn('gaze_repair = "off"', text)
        self.assertIn('os.environ.get("RETAKE_GAZE_REPAIR") == "1"', text)
        self.assertIn('measured_finish(baseline, pixels, "gaze", gaze_gain, GAZE_MIN_GAIN)', text)
        self.assertLess(text.index("if winner:"), text.index("shutil.copyfile(path, final_output)"))
        self.assertIn('gaze_repair = "error"', text)

    def test_header_health_and_cors(self):
        self.assertIn('"X-Retake-Gaze-Repair": gaze_repair[:40]', SERVER)
        self.assertIn("X-Retake-Realism-Persistent, X-Retake-Gaze-Repair, ", SERVER)
        self.assertIn('"gaze_repair": os.environ.get("RETAKE_GAZE_REPAIR") == "1"', SERVER)
        self.assertRegex(SERVER, r'portrait-quality-20261216-r1(2[1-9]|[3-9]\d)')

    def test_shadow_plan_names_the_gaze_step(self):
        shifted = {"X-Retake-Gaze-Shift": "v1;eye_r=+0.20,+0.00;eye_l=+0.10,+0.00;max=0.20;shifted=eye_r"}
        self.assertEqual(plan({**shifted, "X-Retake-Gaze-Repair": "off"})["would_retry"], ["gaze"])
        self.assertEqual(plan({**shifted, "X-Retake-Gaze-Repair": "gain-insufficient"})["would_retry"], [])


if __name__ == "__main__":
    unittest.main()
