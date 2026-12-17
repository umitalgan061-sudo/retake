"""R98: the R27 mouth gate correlates the mouth patch with the opening in it,
so a swap that closed the mouth reads as misplaced exactly when the opening
changed most. The upper lip band does not move with the jaw; the engine reports
its shift and the inner-mouth contrast kept. The gate uses the band only when
RETAKE_MOUTH_ANCHOR_ALIGN=1 (off by default)."""
from __future__ import annotations

import math
import pathlib
import unittest

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None

if cv2 is not None:
    from tools.fine_features import (FEATURES, estimate_shift, mouth_alignment_header, open_mouth_candidate,
                                     _luma)
    from tests.test_fine_features import ellipse, synthetic_mesh

ROOT = pathlib.Path(__file__).resolve().parents[1]
GAP = 20  # inner-lip gap / mouth width ≈ 0.23, like the reported photo (0.24)


def mouth_face(gap, seed=3):
    rng = np.random.default_rng(seed)
    image = np.full((420, 400, 3), (150, 170, 205), np.float32) + rng.normal(0, 4, (420, 400, 3))
    cv2.ellipse(image, (200, 240), (15, 10), 0, 0, 360, (120, 130, 170), -1)
    for x in (195, 205):  # philtrum
        cv2.line(image, (x, 252), (x, 272), (135, 150, 190), 2)
    cv2.ellipse(image, (200, 282), (44, 8), 0, 180, 360, (95, 90, 175), -1)
    cv2.rectangle(image, (156, 280), (244, 284), (95, 90, 175), -1)
    top, bottom = 284, 284 + gap
    if gap:
        cv2.ellipse(image, (200, (top + bottom) // 2), (38, gap // 2), 0, 0, 360, (20, 25, 35), -1)
        cv2.rectangle(image, (175, top), (225, top + max(2, gap // 3)), (230, 230, 235), -1)
    cv2.ellipse(image, (200, bottom + 1), (42, 10), 0, 0, 180, (100, 95, 180), -1)
    for k in range(18):
        x = 160 + 5 * k
        cv2.line(image, (x, bottom + 1), (x, bottom + 9), (85, 80, 155), 1)
    for _ in range(30):
        cv2.circle(image, (int(rng.integers(150, 250)), int(rng.integers(bottom + 16, bottom + 40))), 1,
                   (140, 160, 195), -1)
    return np.clip(image, 0, 255).astype(np.uint8)


def open_mesh():
    points = synthetic_mesh()
    ellipse(FEATURES["mouth_inner"], (200, 284 + GAP / 2), 37, GAP / 2, points)
    points[13], points[14] = (200, 284), (200, 284 + GAP)
    points[78], points[308] = (162, 284 + GAP / 2), (238, 284 + GAP / 2)
    points[2] = (200, 250)
    return points


def swap(image, dx=0, dy=0):
    moved = cv2.warpAffine(image, np.float32([[1, 0, dx], [0, 1, dy]]), (image.shape[1], image.shape[0]),
                           borderMode=cv2.BORDER_REPLICATE)
    return np.dstack((moved, np.full(image.shape[:2], 255, np.uint8)))


def field(header, key):
    return dict(part.split("=", 1) for part in header.split(";")[1:])[key]


@unittest.skipIf(cv2 is None, "OpenCV/NumPy yüklü değil")
class MouthAlignmentTest(unittest.TestCase):
    def setUp(self):
        self.photo = mouth_face(GAP)
        self.points = open_mesh()

    def test_closed_mouth_reads_as_misplaced_but_the_upper_lip_band_is_aligned(self):
        result = swap(mouth_face(0, seed=5))
        outline = self.points[list(FEATURES["mouth_inner"])]
        full = estimate_shift(_luma(self.photo.astype(np.float32)), _luma(result[:, :, :3].astype(np.float32)),
                              cv2.boundingRect(outline), .08 * 220)
        self.assertGreater(math.hypot(*full), 2.5)  # the confound the reports showed
        header = mouth_alignment_header(self.photo, result, self.points, 220)
        self.assertGreater(float(field(header, "full")), 2.5)
        self.assertLessEqual(float(field(header, "anchor")), 1.0)
        self.assertLessEqual(float(field(header, "keep")), 0.6)

    def test_flag_lets_an_aligned_closed_mouth_reach_the_verified_restore(self):
        result = swap(mouth_face(0, seed=5))
        self.assertEqual(open_mouth_candidate(self.photo, result, self.points, 220), (None, "alignment-uncertain"))
        candidate, status = open_mouth_candidate(self.photo, result, self.points, 220, anchor_align=True)
        self.assertEqual(status, "proposed")
        np.testing.assert_array_equal(candidate[:, :, 3], result[:, :, 3])
        np.testing.assert_array_equal(candidate[:240], result[:240])
        np.testing.assert_array_equal(candidate[340:], result[340:])
        centre = 284 + GAP // 2 + 3
        self.assertLess(int(candidate[centre, 200].mean()), int(result[centre, 200, :3].mean()) - 40)
        after = mouth_alignment_header(self.photo, candidate, self.points, 220)
        self.assertGreater(float(field(after, "keep")), float(field(
            mouth_alignment_header(self.photo, result, self.points, 220), "keep")))

    def test_a_real_shift_still_blocks_the_restore_with_the_flag(self):
        for dx, dy in ((5, 0), (0, 4), (4, 3)):
            result = swap(mouth_face(0, seed=5), dx, dy)
            header = mouth_alignment_header(self.photo, result, self.points, 220)
            self.assertGreater(float(field(header, "anchor")), 2.5, (dx, dy))
            self.assertEqual(open_mouth_candidate(self.photo, result, self.points, 220, anchor_align=True),
                             (None, "alignment-uncertain"), (dx, dy))

    def test_kept_opening_reads_as_kept(self):
        rng = np.random.default_rng(9)
        noisy = np.clip(self.photo.astype(np.float32) + rng.normal(0, 3, self.photo.shape), 0, 255).astype(np.uint8)
        header = mouth_alignment_header(self.photo, swap(noisy), self.points, 220)
        self.assertGreaterEqual(float(field(header, "keep")), 0.9)
        self.assertLessEqual(float(field(header, "anchor")), 1.0)
        hidden = swap(mouth_face(0, seed=5))
        hidden[:, :, 3] = 0  # matte hides the swap: the photo is delivered
        self.assertEqual(field(mouth_alignment_header(self.photo, hidden, self.points, 220), "keep"), "1.00")

    def test_header_states_what_it_could_not_measure(self):
        result = swap(mouth_face(0, seed=5))
        self.assertEqual(mouth_alignment_header(self.photo, result, self.points, 40),
                         "v1;status=unmeasured:small-face")
        self.assertEqual(mouth_alignment_header(self.photo, result, None, 220), "v1;status=unmeasured:no-mesh")
        self.assertEqual(mouth_alignment_header(self.photo, result, synthetic_mesh(), 220),
                         "v1;status=closed-in-photo")
        self.assertEqual(mouth_alignment_header(self.photo, result[:, :, :3], self.points, 220),
                         "v1;status=unmeasured:size")

    def test_header_is_sent_exposed_and_the_flag_defaults_off(self):
        source = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertIn('"X-Retake-Mouth-Alignment": mouth_alignment[:120]', source)
        self.assertIn("X-Retake-Mouth-Alignment", source.split("Access-Control-Expose-Headers")[1][:8000])
        self.assertIn('anchor_align=os.environ.get("RETAKE_MOUTH_ANCHOR_ALIGN") == "1"', source)


if __name__ == "__main__":
    unittest.main()
