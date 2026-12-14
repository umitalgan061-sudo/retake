"""R45: stop searching once identity is at the person's photo level; the upper
seam finds its region from the matte when the edit is subtle."""
from __future__ import annotations

import unittest

import cv2
import numpy as np

from tools import ultra_mode as um
from tools.retake_rim_cleanup import upper_seam_candidate


def headers(score="0.8956", level="0.8925", natural="85.0", checks="border=72,tone=95,grain=96,detail=98,light=99"):
    return {
        "X-Retake-Similarity": score, "X-Retake-Identity-Photo-Level": level,
        "X-Retake-Identity-Sufficient": "yes", "X-Retake-Naturalness": natural,
        "X-Retake-Naturalness-Checks": checks, "X-Retake-Realism": "on",
        "X-Retake-Identity-Aspiration": "0.8725",
    }


class LevelReachedTest(unittest.TestCase):
    def test_14_dec_max_job_stops_after_four_stale_rounds(self):
        best = headers()
        self.assertTrue(um.identity_level_reached(best))
        self.assertFalse(um.level_reached_search_stop(best, "max", 11, 3))
        self.assertTrue(um.level_reached_search_stop(best, "max", 12, 4))
        self.assertTrue(um.level_reached_search_stop(best, "deep", 12, 4))
        self.assertFalse(um.level_reached_search_stop(best, "standard", 12, 4))
        self.assertFalse(um.level_reached_search_stop(best, "max", 7, 7))

    def test_below_the_level_or_unnatural_keeps_searching(self):
        self.assertFalse(um.level_reached_search_stop(headers(score="0.8800"), "max", 16, 8))
        self.assertFalse(um.level_reached_search_stop(headers(natural="80"), "max", 16, 8))
        self.assertFalse(um.level_reached_search_stop(headers(checks="border=65,tone=95,grain=96,detail=98,light=99"), "max", 16, 8))
        self.assertFalse(um.level_reached_search_stop(headers(checks="border=90,tone=95"), "max", 16, 8))
        self.assertFalse(um.level_reached_search_stop(headers(level=""), "max", 16, 8))

    def test_realism_stops_when_finalists_stop_helping(self):
        natural = headers(natural="93.2", checks="border=77,tone=100,grain=100,detail=98,light=99")
        self.assertTrue(um.level_reached_realism_converged(natural, 0.8956, 3, 2))
        self.assertFalse(um.level_reached_realism_converged(natural, 0.8956, 2, 2))
        self.assertFalse(um.level_reached_realism_converged(natural, 0.8956, 3, 1))
        self.assertFalse(um.level_reached_realism_converged(headers(natural="90"), 0.8956, 4, 3))
        self.assertFalse(um.level_reached_realism_converged({**natural, "X-Retake-Realism": "off"}, 0.8956, 4, 3))


class SubtleEditSeamTest(unittest.TestCase):
    def test_fragmented_change_uses_the_matte(self):
        rng = np.random.default_rng(7)
        original = np.full((240, 240, 3), (105, 145, 190), dtype=np.uint8)
        edited = np.concatenate((original.copy(), np.zeros((240, 240, 1), np.uint8)), axis=2)
        matte = np.zeros((240, 240), np.uint8)
        cv2.ellipse(matte, (120, 120), (60, 75), 0, 0, 360, 255, -1)
        edited[:, :, 3] = matte
        # A face that already resembles the person: sparse 5+ level changes.
        speckle = (rng.random((240, 240)) < .06) & (matte > 0)
        edited[speckle, :3] = (118, 158, 204)
        edited[(matte > 0) & ~speckle, :3] = (108, 148, 193)
        bounds = {"x": 60, "y": 45, "width": 120, "height": 150}
        candidate, report = upper_seam_candidate(original, edited, bounds)
        self.assertEqual(report["stage"], "candidate")
        self.assertEqual(report["region"], "matte")
        np.testing.assert_array_equal(candidate[:, :, 3], edited[:, :, 3])
        np.testing.assert_array_equal(candidate[matte == 0], edited[matte == 0])
        np.testing.assert_array_equal(candidate[135:], edited[135:])

    def test_a_clear_edit_still_uses_the_changed_region(self):
        original = np.full((240, 240, 3), (105, 145, 190), dtype=np.uint8)
        edited = np.concatenate((original.copy(), np.full((240, 240, 1), 255, np.uint8)), axis=2)
        mask = np.zeros((240, 240), np.uint8)
        cv2.ellipse(mask, (120, 120), (60, 75), 0, 0, 360, 1, -1)
        edited[mask > 0, :3] = (130, 165, 210)
        _, report = upper_seam_candidate(original, edited, {"x": 60, "y": 45, "width": 120, "height": 150})
        self.assertEqual(report.get("region"), "changed")


if __name__ == "__main__":
    unittest.main()
