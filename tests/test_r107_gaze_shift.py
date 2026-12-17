"""R107: report-only gaze check. The dark iris/pupil centroid inside the photo's
own eye outline is compared between the photo and the delivered pixels, in eye
widths. It never changes the choice; quality_objectives reads it in shadow."""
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
    from tools.fine_features import GAZE_SHIFTED, gaze_offsets, gaze_shift_header
    from tests.test_fine_features import synthetic_mesh, synthetic_photo
    from tests.test_r44_eye_opening import open_eyes

ROOT = pathlib.Path(__file__).resolve().parents[1]
CENTRES = ((140, 170), (260, 170))


def look(photo, moves):
    """The same eyes with each iris moved sideways by `moves` pixels."""
    out = photo.copy()
    for (x, y), dx in zip(CENTRES, moves):
        cv2.ellipse(out, (x, y), (26, 10), 0, 0, 360, (235, 238, 240), -1)
        cv2.circle(out, (x + dx, y), 8, (40, 45, 60), -1)
    return out


def swap(image):
    return np.dstack((image, np.full(image.shape[:2], 255, np.uint8)))


@unittest.skipIf(cv2 is None, "OpenCV/NumPy yüklü değil")
class GazeShiftTest(unittest.TestCase):
    def setUp(self):
        self.points = synthetic_mesh()
        self.photo = open_eyes(synthetic_photo())

    def test_unchanged_blurred_darker_or_noisy_eyes_keep_their_gaze(self):
        rng = np.random.default_rng(1)
        noisy = np.clip(self.photo + rng.normal(0, 8, self.photo.shape), 0, 255).astype(np.uint8)
        for image in (self.photo, cv2.GaussianBlur(self.photo, (0, 0), 0.8), noisy,
                      (self.photo * 0.7).astype(np.uint8)):
            offsets = gaze_offsets(self.photo, image, self.points)
            for dx, dy in offsets.values():
                self.assertLess(abs(dx) + abs(dy), 0.02, offsets)
        self.assertEqual(gaze_shift_header(self.photo, swap(self.photo), self.points, 220),
                         "v1;eye_r=+0.000,+0.000;eye_l=+0.000,+0.000;max=0.000")

    def test_moved_iris_is_reported_in_eye_widths(self):
        header = gaze_shift_header(self.photo, swap(look(self.photo, (9, 9))), self.points, 220)
        self.assertRegex(header, r"^v1;eye_r=\+0\.1[45]\d,\+0\.000;eye_l=\+0\.1[45]\d,\+0\.000;max=0\.1[45]\d")
        self.assertIn(";shifted=eye_r,eye_l", header)
        self.assertNotIn("diverged", header)
        small = gaze_shift_header(self.photo, swap(look(self.photo, (2, 2))), self.points, 220)
        self.assertNotIn("shifted", small)
        self.assertLess(float(small.split("max=")[1]), GAZE_SHIFTED)

    def test_eyes_moving_apart_are_flagged_as_diverged(self):
        header = gaze_shift_header(self.photo, swap(look(self.photo, (-6, 6))), self.points, 220)
        self.assertIn(";diverged=1", header)
        self.assertNotIn("shifted", header)

    def test_header_states_what_it_could_not_measure(self):
        self.assertEqual(gaze_shift_header(self.photo, swap(self.photo), self.points, 30),
                         "v1;status=unmeasured:small-face")
        self.assertEqual(gaze_shift_header(self.photo, swap(self.photo), None, 220),
                         "v1;status=unmeasured:no-mesh")
        self.assertEqual(gaze_shift_header(self.photo, swap(self.photo), synthetic_mesh(eye_ry=2.0), 220),
                         "v1;eye_r=closed;eye_l=closed;status=unmeasured:no-open-eye")

    def test_pixels_outside_the_matte_come_from_the_photo(self):
        moved = swap(look(self.photo, (9, 9)))
        moved[:, :, 3] = 0  # nothing of the swap is delivered
        self.assertIn("max=0.000", gaze_shift_header(self.photo, moved, self.points, 220))


class GazeObjectiveTest(unittest.TestCase):
    def headers(self, identity, gaze):
        return {"X-Retake-Similarity": f"{identity:.3f}", "X-Retake-Naturalness": "80",
                "X-Retake-Gaze-Shift": gaze}

    def test_gaze_is_an_objective_and_a_veto(self):
        values, vetoes = qo.objectives(self.headers(.70, "v1;eye_r=+0.150,+0.000;eye_l=-0.140,+0.000;max=0.150;shifted=eye_r,eye_l;diverged=1"))
        self.assertAlmostEqual(values["gaze"], 1 - .15 / .24)
        self.assertEqual(vetoes, ["gaze-shifted", "gaze-diverged"])
        values, vetoes = qo.objectives(self.headers(.70, "v1;eye_r=closed;eye_l=closed;status=unmeasured:no-open-eye"))
        self.assertNotIn("gaze", values)
        self.assertEqual(vetoes, [])

    def test_higher_identity_with_moved_gaze_loses_the_balanced_pick_only(self):
        result = qo.evaluate([("v1", self.headers(.712, "v1;eye_r=+0.160,+0.000;eye_l=+0.150,+0.000;max=0.160;shifted=eye_r,eye_l")),
                              ("v2", self.headers(.708, "v1;eye_r=+0.010,+0.000;eye_l=+0.010,+0.000;max=0.010"))], "v1")
        self.assertEqual(result["status"], "differs")
        self.assertEqual(result["balanced"], "v2")
        self.assertIn("gaze-shifted", result["winner_vetoes"])

    def test_lab_reads_the_gaze_header(self):
        headers = {"x-retake-quality-revision": "portrait-quality-20261216-r109",
                   "x-retake-gaze-shift": "v1;eye_r=+0.150,+0.000;eye_l=-0.140,+0.000;max=0.150;shifted=eye_r,eye_l;diverged=1"}
        s = bc.summarize(headers)
        self.assertTrue(s["features"]["R107 bakış yönü"])
        self.assertAlmostEqual(s["gaze_max"], .15)
        self.assertEqual(s["gaze_flags"], ["shifted", "diverged"])
        self.assertFalse(bc.summarize({})["features"]["R107 bakış yönü"])
        self.assertIsNone(bc.summarize({})["gaze_max"])
        line = " ".join(describe_row(1, {"case": "kar", "status": "done", "seconds": 60, "headers": headers}, None))
        self.assertIn("bakış kayması göz genişliğinin %15'i (tahmin) · ters yönlere kaymış", line)


class WiringTest(unittest.TestCase):
    def test_server_reports_and_exposes_the_header_without_deciding(self):
        server = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertIn('"X-Retake-Gaze-Shift": gaze_shift[:120]', server)
        self.assertIn("X-Retake-Eye-Height, X-Retake-Gaze-Shift,", server)
        self.assertEqual(server.count("gaze_shift_header("), 1)
        # Measured on the delivered file after every finishing step, never used to pick.
        self.assertLess(server.index("gaze_shift = gaze_shift_header"),
                        server.index("result = encode_preblended_result(target_path, final_output)"))
        self.assertNotIn("if gaze_shift", server)


if __name__ == "__main__":
    unittest.main()
