"""Reference beard/moustache/chin transfer checks using 478-point test faces."""
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from tools.lower_face_transfer import (
    choose_and_transfer_lower_face, lower_face_mask, MOUSTACHE
)
from tools.retake_appearance import LOWER_FACE, LIPS
from tools.retake_detail import FACE_OVAL, INNER_MOUTH, MESH_POINTS


SIZE = 240


def face_mesh():
    rng = np.random.default_rng(10)
    points = np.zeros((MESH_POINTS, 2), np.float32)
    angle = rng.uniform(0, 2 * np.pi, MESH_POINTS)
    radius = np.sqrt(rng.uniform(0.0, 0.7, MESH_POINTS))
    points[:, 0] = 120 + 70 * radius * np.cos(angle)
    points[:, 1] = 125 + 95 * radius * np.sin(angle)
    for i, index in enumerate(FACE_OVAL):
        theta = -np.pi / 2 + 2 * np.pi * i / len(FACE_OVAL)
        points[index] = (120 + 70 * np.cos(theta), 125 + 95 * np.sin(theta))
    for i, index in enumerate(LOWER_FACE):
        theta = np.pi + np.pi * i / (len(LOWER_FACE) - 1)
        points[index] = (120 + 65 * np.cos(theta), 130 - 75 * np.sin(theta))
    # The moustache area runs across the upper lip but does not reach nose.
    for i, index in enumerate(MOUSTACHE):
        theta = np.pi + np.pi * i / (len(MOUSTACHE) - 1)
        points[index] = (120 + 25 * np.cos(theta), 166 + 13 * np.sin(theta))
    for i, index in enumerate(LIPS):
        theta = 2 * np.pi * i / len(LIPS)
        points[index] = (120 + 21 * np.cos(theta), 174 + 6 * np.sin(theta))
    for i, index in enumerate(INNER_MOUTH):
        theta = 2 * np.pi * i / len(INNER_MOUTH)
        points[index] = (120 + 13 * np.cos(theta), 174 + 3 * np.sin(theta))
    points[33], points[263] = (90, 100), (150, 100)
    points[70], points[300] = (93, 83), (148, 83)
    return points


class LowerFaceTransferTest(unittest.TestCase):
    def setUp(self):
        self.mesh = face_mesh()
        rng = np.random.default_rng(9)
        self.target = np.clip(120 + rng.normal(0, 12, (SIZE, SIZE, 3)), 0, 255).astype(np.uint8)
        self.swap = np.clip(self.target.astype(np.int16) + 30, 0, 255).astype(np.uint8)
        self.reference = np.clip(self.target.astype(np.int16) - 22, 0, 255).astype(np.uint8)

    def test_mask_is_empty_outside_face_and_on_lips(self):
        mask = lower_face_mask(self.mesh, self.mesh, (SIZE, SIZE), face_width=140)
        self.assertEqual(mask.shape, (SIZE, SIZE))
        self.assertEqual(float(mask[30, 30]), 0)
        self.assertGreater(float(mask.max()), 0.5)
        self.assertEqual(float(mask[174, 120]), 0, "mouth/teeth must never be pasted from other photo")
        self.assertEqual(float(mask[90, 120]), 0, "eyes and brows are protected")

    def test_lower_face_candidates_preserve_eyes_mouth_background(self):
        with patch("tools.lower_face_transfer.candidate_fit", return_value={"structure": 0.9, "light": 0.5, "score": 1.0}):
            result, index, fits = choose_and_transfer_lower_face(
                self.swap, self.target, [(self.reference, self.mesh)],
                self.mesh, face_width=140, strength=0.94
            )
        self.assertEqual(index, 0)
        self.assertEqual(len(fits), 1)
        self.assertEqual(result.dtype, np.uint8)
        self.assertTrue(np.array_equal(result[25:40], self.swap[25:40]))
        self.assertTrue(np.array_equal(result[174, 120], self.swap[174, 120]))
        self.assertGreater(int(np.count_nonzero(cv2.absdiff(result, self.swap))), 50)

    def test_replaces_old_beard_even_when_facefusion_left_it_unchanged(self):
        # v18 multiplied the real reference by the FaceFusion edit mask,
        # which excludes beard pixels not recognized by the skin parser.
        swapped = self.target.copy()
        swapped[70:100, 100:140] = 185
        region = lower_face_mask(self.mesh, self.mesh, (SIZE, SIZE), 140) > 0.65
        self.assertTrue(np.array_equal(swapped[region], self.target[region]))
        # Include distinct actual hair/stubble microtexture. A uniform
        # -22 brightness difference would be (correctly) neutralized by
        # local lighting normalization and is not a facial-hair test.
        beard_reference = self.reference.copy()
        for x in range(80, 164, 3):
            cv2.line(beard_reference, (x, 165), (x + 6, 213), (12, 22, 29), 1, cv2.LINE_AA)
        with patch("tools.lower_face_transfer.candidate_fit", return_value={
            "structure": 0.8, "light": 0.4, "score": 1.0
        }):
            result, _, _ = choose_and_transfer_lower_face(
                swapped, self.target, [(beard_reference, self.mesh)],
                self.mesh, face_width=140, strength=0.94
            )
        self.assertGreater(float(np.mean(np.abs(
            result[region].astype(np.float32) - swapped[region].astype(np.float32)
        ))), 2.0)
        self.assertTrue(np.array_equal(result[25:40], swapped[25:40]))
        self.assertTrue(np.array_equal(result[174, 120], swapped[174, 120]))

    def test_invalid_mesh_or_strength_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "478"):
            lower_face_mask(self.mesh[:20], self.mesh, (SIZE, SIZE), 140)
        with self.assertRaisesRegex(ValueError, "gücü"):
            choose_and_transfer_lower_face(
                self.swap, self.target, [(self.reference, self.mesh)],
                self.mesh, face_width=140, strength=2
            )

    def test_unchanged_input_is_not_mutated(self):
        snapshot = self.swap.copy()
        with patch("tools.lower_face_transfer.candidate_fit", return_value={"structure": .9, "light": .6, "score": 1.0}):
            choose_and_transfer_lower_face(
                self.swap, self.target, [(self.reference, self.mesh)],
                self.mesh, face_width=140, strength=.6
            )
        self.assertTrue(np.array_equal(self.swap, snapshot))


if __name__ == "__main__":
    unittest.main()


class LowerFaceReferenceResilienceTest(unittest.TestCase):
    setUp = LowerFaceTransferTest.setUp

    def test_bad_reference_does_not_discard_valid_beard_candidate(self):
        invalid=self.mesh.copy();invalid[10,0]=float("nan")
        refs=[(self.reference,invalid),(self.reference,self.mesh)]
        with patch("tools.lower_face_transfer.candidate_fit",return_value={"structure":.8,"light":.5,"score":.9}):
            result,chosen,fits=choose_and_transfer_lower_face(
                self.swap,self.target,refs,self.mesh,140,throat=False)
        self.assertEqual(chosen,1)
        self.assertEqual(len(fits),1)
        self.assertTrue(np.array_equal(result[174,120],self.swap[174,120]))
        self.assertGreater(np.count_nonzero(cv2.absdiff(result,self.swap)),50)


class ReferenceMicrotextureTest(unittest.TestCase):
    def setUp(self):
        yy, xx = np.mgrid[:120, :120]
        luminance = 110 + 24 * np.sin(xx * 1.5)
        self.reference = np.repeat(luminance[:, :, None], 3, axis=2).astype(np.uint8)
        self.soft = cv2.GaussianBlur(self.reference, (0, 0), 2.0)
        self.region = np.zeros((120, 120), np.float32)
        self.region[25:100, 20:100] = 1
        self.region[48:56, 40:80] = 0
        self.alpha = np.full((120, 120), 255, np.uint8)
        self.alpha[80:, :] = 0

    def test_restores_only_real_supported_detail(self):
        from tools.lower_face_transfer import restore_reference_microtexture
        result = restore_reference_microtexture(self.soft, self.reference, self.region, self.alpha, 140)
        protected = (self.region == 0) | (self.alpha == 0)
        self.assertTrue(np.array_equal(result[protected], self.soft[protected]))
        self.assertGreater(np.std(result[30:45, 25:95]), np.std(self.soft[30:45, 25:95]))
        self.assertLessEqual(np.max(np.abs(result.astype(np.int16) - self.soft.astype(np.int16))), 8)

    def test_no_change_when_detail_already_present_or_reference_flat(self):
        from tools.lower_face_transfer import restore_reference_microtexture
        for original, reference in [(self.reference, self.reference),
                                    (self.soft, np.full_like(self.reference, 110))]:
            result = restore_reference_microtexture(original, reference, self.region, self.alpha, 140)
            self.assertTrue(np.array_equal(result, original))

    def test_rejects_opposing_hair_structure(self):
        from tools.lower_face_transfer import restore_reference_microtexture
        opposed = np.clip(110 - .4 * (self.reference.astype(np.float32) - 110), 0, 255).astype(np.uint8)
        result = restore_reference_microtexture(opposed, self.reference, self.region, self.alpha, 140)
        self.assertTrue(np.array_equal(result, opposed))

    def test_rejects_invalid_mask(self):
        from tools.lower_face_transfer import restore_reference_microtexture
        with self.assertRaises(ValueError):
            restore_reference_microtexture(self.soft, self.reference, self.region[:20], self.alpha, 140)
