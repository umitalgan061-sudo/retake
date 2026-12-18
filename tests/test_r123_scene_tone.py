"""R123: opt-in adaptive scene tone (RETAKE_SCENE_TONE=1, default off). The R110
scene profile picks the existing face-only tone step's setting, or skips it;
the rest of the photo is never recoloured and the step stays gated."""
from __future__ import annotations

import pathlib
import unittest

from tools.self_correction import outcome

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None

if cv2 is not None:
    from tools.photo_naturalness import (TONE_CAP, TONE_FACTOR, TONE_FULL_CAP, TONE_FULL_FACTOR,
                                         face_tone_candidate, scene_tone_enabled, scene_tone_header,
                                         scene_tone_settings)

ROOT = pathlib.Path(__file__).resolve().parents[1]
SERVER = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
BOUNDS = {"x": 150, "y": 100, "width": 100, "height": 120}


def plain(bgr):
    return np.full((400, 400, 3), bgr, np.uint8)


@unittest.skipIf(cv2 is None, "OpenCV/NumPy yüklü değil")
class SceneToneSettingsTest(unittest.TestCase):
    def test_flag_is_off_by_default(self):
        self.assertFalse(scene_tone_enabled({}))
        self.assertFalse(scene_tone_enabled({"RETAKE_SCENE_TONE": "0"}))
        self.assertTrue(scene_tone_enabled({"RETAKE_SCENE_TONE": "1"}))

    def test_profile_picks_the_setting(self):
        self.assertEqual(scene_tone_settings(plain((150, 128, 118)), BOUNDS),
                         ("full", "colour-cast", TONE_FULL_FACTOR, TONE_FULL_CAP))
        self.assertEqual(scene_tone_settings(plain((20, 22, 25)), BOUNDS),
                         ("partial", "low-light", TONE_FACTOR, TONE_CAP))
        self.assertEqual(scene_tone_settings(plain((250, 250, 250)), BOUNDS),
                         ("partial", "high-key", TONE_FACTOR, TONE_CAP))
        # The scene decides even when the operator asked for full matching.
        self.assertEqual(scene_tone_settings(plain((128, 128, 128)), BOUNDS, operator_full=True)[:2],
                         ("partial", "normal"))

    def test_colour_next_to_the_face_skips_the_step(self):
        pink = plain((120, 140, 170))
        pink[60:280, 100:300] = (200, 80, 230)
        pink[100:220, 150:250] = (120, 140, 170)
        self.assertEqual(scene_tone_settings(pink, BOUNDS)[:2], ("skip", "colour-near-face"))

    def test_unmeasured_scene_keeps_the_operator_setting(self):
        self.assertEqual(scene_tone_settings(None, BOUNDS)[:2], ("partial", "unmeasured"))
        self.assertEqual(scene_tone_settings(None, BOUNDS, operator_full=True)[:2], ("full", "unmeasured"))

    def test_header(self):
        self.assertEqual(scene_tone_header(False), "v1;status=off")
        self.assertEqual(scene_tone_header(True, status="not-eligible"), "v1;status=not-eligible")
        self.assertEqual(scene_tone_header(True, "full", "colour-cast", "applied"),
                         "v1;mode=full;reason=colour-cast;status=applied")
        self.assertEqual(scene_tone_header(True, "skip", "colour-near-face", "scene-skip"),
                         "v1;mode=skip;reason=colour-near-face;status=scene-skip")

    def test_full_setting_still_changes_only_face_skin(self):
        # A face that drifted green inside its matte, on a blue-lit scene.
        photo = plain((150, 128, 118))
        photo[100:220, 150:250] = (120, 150, 190)
        composite = np.dstack([photo, np.zeros(photo.shape[:2], np.uint8)])
        composite[110:210, 160:240, :3] = (120, 165, 175)
        composite[105:215, 155:245, 3] = 255
        mode, _reason, factor, cap = scene_tone_settings(photo, BOUNDS)
        self.assertEqual(mode, "full")
        result = face_tone_candidate(photo, composite, BOUNDS, factor, cap)
        if result is None:
            self.skipTest("bu sentetik yüzde ton önerisi üretilmedi")
        changed = np.any(result[:, :, :3] != composite[:, :, :3], axis=2)
        self.assertTrue(np.any(changed))
        self.assertFalse(np.any(changed & (composite[:, :, 3] == 0)))
        self.assertTrue(np.array_equal(result[:, :, 3], composite[:, :, 3]))


class WiringTest(unittest.TestCase):
    def test_scene_skip_is_a_decision_not_a_missed_step(self):
        self.assertEqual(outcome("scene-skip"), "tried-rejected")

    def test_server_is_opt_in_and_gated(self):
        self.assertIn("scene_tone_on = scene_tone_enabled()", SERVER)
        self.assertIn('tone_status = "scene-skip"', SERVER)
        self.assertIn('winner,tone_status = measured_finish(base,pixels,"tone",tone_gain,2.)', SERVER)
        self.assertLess(SERVER.index("scene_tone_on = scene_tone_enabled()"),
                        SERVER.index('winner,tone_status = measured_finish(base,pixels,"tone"'))
        # The R100 default and operator flag stay as they were.
        self.assertIn('tone_full = os.environ.get("RETAKE_TONE_FULL_MATCH") == "1"', SERVER)

    def test_header_health_cors_revision(self):
        self.assertIn('"X-Retake-Scene-Tone": scene_tone[:80]', SERVER)
        self.assertIn("X-Retake-Beard-Repair, X-Retake-Scene-Tone, ", SERVER)
        self.assertIn('"scene_tone": os.environ.get("RETAKE_SCENE_TONE") == "1"', SERVER)
        self.assertRegex(SERVER, r'"portrait-quality-20261216-r1(2[4-9]|[3-9]\d)"')
        diag = (ROOT / "src" / "diagnostics.js").read_text(encoding="utf-8")
        server_rev = SERVER.split('QUALITY_PIPELINE_REVISION = "', 1)[1].split('"', 1)[0]
        self.assertIn(f'EXPECTED_QUALITY_REVISION = "{server_rev}"', diag)


if __name__ == "__main__":
    unittest.main()
