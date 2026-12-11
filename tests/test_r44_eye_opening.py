"""R44: lids lowered by the swap get the photo's eye opening back; the NVIDIA
jury retries a transient gateway error once."""
from __future__ import annotations

import unittest

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None

from tools import nvidia_judge

if cv2 is not None:
    from tools.fine_features import eye_open_ratio, open_eye_candidate, EYE_MIN_GAIN
    from tests.test_fine_features import synthetic_mesh, synthetic_photo


def open_eyes(photo):
    for centre in ((140, 170), (260, 170)):
        cv2.ellipse(photo, centre, (26, 10), 0, 0, 360, (235, 238, 240), -1)
        cv2.circle(photo, centre, 8, (40, 45, 60), -1)
    return photo


@unittest.skipIf(cv2 is None, "OpenCV/NumPy yüklü değil")
class EyeOpeningTest(unittest.TestCase):
    def setUp(self):
        self.points = synthetic_mesh()
        self.photo = open_eyes(synthetic_photo())

    @staticmethod
    def lids_lowered(image):
        out = image.copy()
        for centre in ((140, 170), (260, 170)):  # lid skin over the opening
            cv2.ellipse(out, centre, (30, 14), 0, 0, 360, (150, 170, 205), -1)
            cv2.line(out, (centre[0] - 26, centre[1] + 4), (centre[0] + 26, centre[1] + 4), (60, 70, 90), 1)
        return out

    def swap_with(self, image):
        swap = np.dstack((image, np.full(image.shape[:2], 255, np.uint8)))
        swap[:, :100, 3] = 0
        return swap

    def test_lowered_lids_are_restored_inside_the_matte_only(self):
        closed = self.swap_with(self.lids_lowered(self.photo))
        candidate, status, eyes = open_eye_candidate(self.photo, closed, self.points, 220)
        self.assertEqual(status, "proposed")
        self.assertEqual(set(eyes), {"eye_r", "eye_l"})
        np.testing.assert_array_equal(candidate[:, :, 3], closed[:, :, 3])
        np.testing.assert_array_equal(candidate[:, :100], closed[:, :100])
        np.testing.assert_array_equal(candidate[:150], closed[:150])  # above the openings: untouched
        before = eye_open_ratio(self.photo, closed, self.points, eyes)
        after = eye_open_ratio(self.photo, candidate, self.points, eyes)
        self.assertLess(before, 0.5)
        self.assertGreater(after - before, EYE_MIN_GAIN)

    def test_open_result_and_closed_photo_are_left_alone(self):
        same = self.swap_with(self.photo.copy())
        self.assertEqual(open_eye_candidate(self.photo, same, self.points, 220)[:2], (None, "matched"))
        shut = synthetic_mesh(eye_ry=2.0)
        self.assertEqual(open_eye_candidate(self.photo, same, shut, 220)[:2], (None, "closed-in-photo"))
        self.assertEqual(open_eye_candidate(self.photo, same, self.points, 30)[:2], (None, "unmeasured"))
        hidden = self.swap_with(self.lids_lowered(self.photo))
        hidden[:, :, 3] = 0
        self.assertIn(open_eye_candidate(self.photo, hidden, self.points, 220)[1], ("matched", "matte-uncertain"))


class JuryTransientRetryTest(unittest.TestCase):
    def test_one_retry_after_a_gateway_502(self):
        calls, sleeps = [], []
        def call():
            calls.append(1)
            if len(calls) == 1:
                raise nvidia_judge.JudgeError("bad gateway", code="http-502", upstream_code="PROJECT_AI_UPSTREAM_FAILED")
            return {"winner": 1}
        verdict = nvidia_judge.with_transient_retry(call, sleep=sleeps.append)
        self.assertEqual(verdict["transientRetry"], "recovered")
        self.assertEqual(len(calls), 2)
        self.assertEqual(sleeps, [nvidia_judge.TRANSIENT_RETRY_DELAY])
        self.assertEqual(nvidia_judge.judge_headers("abstain", 3, verdict)["X-Retake-NVIDIA-Judge-Transient-Retry"], "recovered")

    def test_second_failure_is_reported_and_bad_input_is_not_retried(self):
        def broken():
            raise nvidia_judge.JudgeError("bad gateway", code="http-502")
        with self.assertRaises(nvidia_judge.JudgeError) as caught:
            nvidia_judge.with_transient_retry(broken, sleep=lambda _s: None)
        headers = nvidia_judge.judge_headers("error", 4, error=caught.exception)
        self.assertEqual(headers["X-Retake-NVIDIA-Judge-Transient-Retry"], "failed")
        self.assertEqual(headers["X-Retake-NVIDIA-Judge-Error"], "http-502")
        calls = []
        def invalid():
            calls.append(1)
            raise nvidia_judge.JudgeError("bad input", code="http-400", upstream_code="PROJECT_AI_INVALID_INPUT")
        with self.assertRaises(nvidia_judge.JudgeError):
            nvidia_judge.with_transient_retry(invalid, sleep=lambda _s: None)
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
