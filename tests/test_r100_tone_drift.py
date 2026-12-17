"""R100: the R31 tone step corrects ×0.75 of the face-to-skin colour drift and
at most 5 Lab units; the 17 Dec night photo stayed "greener" after it. The
engine now reports the drift before and after the step and whether the cap
bit. RETAKE_TONE_FULL_MATCH=1 (default off) proposes the full drift (cap 8),
still through the same visual, gain and identity gates."""
from __future__ import annotations

import pathlib
import unittest

import numpy as np

from tools import photo_naturalness as pn
from tests.test_photo_naturalness import edit, face_mask, photo

ROOT = pathlib.Path(__file__).resolve().parents[1]
BOUNDS = dict(x=85, y=95, width=190, height=250)
REGION = (85, 95, 190, 250)


def cast(original, bgr):
    mask = face_mask()
    edited = edit(original, lambda image: image + np.float32(bgr))
    edited[mask == 0] = original[mask == 0]
    return np.dstack((edited, mask * 255))


class ToneDriftTest(unittest.TestCase):
    def tone(self, image, original):
        return pn.naturalness(image[:, :, :3], original, region=REGION)["checks"]["tone"]

    def test_green_cast_reads_as_positive_a_and_the_partial_step_leaves_most_of_it(self):
        original = photo()
        green = cast(original, [0, 18, 0])
        drift = pn.face_tone_drift(original, green, BOUNDS)
        self.assertGreater(drift[0], 6.7)  # 0.75 × drift exceeds the cap of 5
        partial = pn.face_tone_candidate(original, green, BOUNDS)
        full = pn.face_tone_candidate(original, green, BOUNDS, pn.TONE_FULL_FACTOR, pn.TONE_FULL_CAP)
        after_partial = pn.face_tone_drift(original, partial, BOUNDS)
        after_full = pn.face_tone_drift(original, full, BOUNDS)
        self.assertLess(after_full[0], after_partial[0])
        self.assertGreater(self.tone(full, original), self.tone(partial, original))
        for candidate in (partial, full):
            np.testing.assert_array_equal(candidate[:, :, 3], green[:, :, 3])
            np.testing.assert_array_equal(candidate[face_mask() == 0], green[face_mask() == 0])
        header = pn.tone_drift_header(drift, after_partial)
        self.assertRegex(header, r"^v1;before=\+\d+\.\d,[+-]\d+\.\d;after=\+\d+\.\d,[+-]\d+\.\d;cap=hit;mode=partial$")
        self.assertTrue(pn.tone_drift_header(drift, after_full, pn.TONE_FULL_FACTOR, pn.TONE_FULL_CAP)
                        .endswith("mode=full"))

    def test_an_untouched_face_has_no_drift_and_small_drift_does_not_hit_the_cap(self):
        original = photo()
        same = np.dstack((original, face_mask() * 255))
        drift = pn.face_tone_drift(original, same, BOUNDS)
        # Nothing changed, so no change mask: unmeasured rather than "no drift".
        self.assertTrue(drift is None or float(np.abs(drift).max()) < 0.5)
        self.assertIsNone(pn.face_tone_candidate(original, same, BOUNDS))
        self.assertIn("cap=ok", pn.tone_drift_header(np.array([4.0, -2.0]), np.array([1.0, -0.5])))

    def test_header_states_what_it_could_not_measure(self):
        self.assertEqual(pn.tone_drift_header(None, None, attempted=False), "v1;status=not-attempted")
        self.assertEqual(pn.tone_drift_header(None, None), "v1;status=unmeasured")
        self.assertIn("after=unmeasured", pn.tone_drift_header(np.array([3.0, 1.0]), None))
        self.assertIsNone(pn.face_tone_drift(photo(), None, BOUNDS))
        self.assertIsNone(pn.face_tone_drift(photo(), np.dstack((photo(), face_mask() * 255)), dict(x=0, y=0, width=20, height=20)))
        self.assertIsNone(pn.face_tone_drift(photo(), np.dstack((photo(), face_mask() * 255)), {}))

    def test_header_is_sent_exposed_and_the_full_match_defaults_off(self):
        source = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertIn('"X-Retake-Tone-Drift": tone_drift[:120]', source)
        self.assertIn("X-Retake-Tone-Drift", source.split("Access-Control-Expose-Headers")[1][:8000])
        self.assertIn('tone_full = os.environ.get("RETAKE_TONE_FULL_MATCH") == "1"', source)


if __name__ == "__main__":
    unittest.main()
