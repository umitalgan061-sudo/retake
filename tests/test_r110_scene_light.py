"""R110: photo-only scene light profile and the tone mode an adaptive step
would pick (shadow). The R100 tone step keeps its current setting."""
from __future__ import annotations

import pathlib
import unittest

from tools import benchmark_catalog as bc
from tools.retake_benchmark import describe_row

try:
    import numpy as np
except ImportError:
    np = None

if np is not None:
    from tools.photo_naturalness import adaptive_tone_choice, scene_light, scene_light_header

ROOT = pathlib.Path(__file__).resolve().parents[1]
BOUNDS = {"x": 150, "y": 100, "width": 100, "height": 120}


def plain(bgr):
    return np.full((400, 400, 3), bgr, np.uint8)


@unittest.skipIf(np is None, "NumPy yüklü değil")
class SceneLightTest(unittest.TestCase):
    def test_profiles_of_the_lab_scenarios(self):
        self.assertEqual(scene_light(plain((20, 22, 25)), BOUNDS)["profiles"], ["low-light"])        # Gece
        self.assertEqual(scene_light(plain((250, 250, 250)), BOUNDS)["profiles"], ["high-key"])      # Kar
        self.assertEqual(scene_light(plain((150, 128, 118)), BOUNDS)["profiles"], ["colour-cast"])   # blue light
        pink = plain((120, 140, 170))
        pink[60:280, 100:300] = (200, 80, 230)
        pink[100:220, 150:250] = (120, 140, 170)
        self.assertIn("colour-near-face", scene_light(pink, BOUNDS)["profiles"])                       # Pembe saçlı ayna
        self.assertEqual(scene_light(plain((128, 128, 128)), BOUNDS)["profiles"], [])

    def test_warm_surroundings_are_not_a_cast(self):
        # A skin-coloured wall has no near-neutral surface, so no cast is claimed.
        measured = scene_light(plain((120, 140, 170)), BOUNDS)
        self.assertIsNone(measured["cast"])
        self.assertNotIn("colour-cast", measured["profiles"])

    def test_face_box_is_left_out_of_the_scene(self):
        image = plain((128, 128, 128))
        image[100:220, 150:250] = (20, 22, 25)
        self.assertEqual(scene_light(image, BOUNDS)["profiles"], [])

    def test_adaptive_choice_and_header(self):
        self.assertEqual(adaptive_tone_choice(["colour-cast", "colour-near-face"]), ("skip", "colour-near-face"))
        self.assertEqual(adaptive_tone_choice(["low-light", "colour-cast"]), ("partial", "low-light"))
        self.assertEqual(adaptive_tone_choice(["colour-cast"]), ("full", "colour-cast"))
        self.assertEqual(adaptive_tone_choice([]), ("partial", "normal"))
        self.assertEqual(scene_light_header(plain((128, 128, 128)), BOUNDS),
                         "v1;luma=54;clipped=0.00;cast=+0.0,+0.0;ring_chroma=0;profile=normal;"
                         "tone_now=partial;tone_would=partial;reason=normal")
        self.assertIn("tone_now=full;tone_would=full;reason=colour-cast",
                      scene_light_header(plain((150, 128, 118)), BOUNDS, "full"))

    def test_unmeasured(self):
        self.assertEqual(scene_light_header(None, BOUNDS), "v1;status=unmeasured")
        self.assertEqual(scene_light_header(plain((1, 1, 1)), {"x": 0}), "v1;status=unmeasured")
        self.assertEqual(scene_light_header(plain((1, 1, 1)), dict(BOUNDS, width=20)), "v1;status=unmeasured")


class LabAndWiringTest(unittest.TestCase):
    def test_lab_reads_the_header(self):
        headers = {"x-retake-scene-light": "v1;luma=60;clipped=0.00;cast=unmeasured;ring_chroma=77;"
                                           "profile=colour-near-face;tone_now=partial;tone_would=skip;reason=colour-near-face"}
        s = bc.summarize(headers)
        self.assertTrue(s["features"]["R110 sahne ışığı"])
        self.assertEqual((s["scene_profile"], s["tone_now"], s["tone_would"]), (["colour-near-face"], "partial", "skip"))
        line = " ".join(describe_row(1, {"case": "kar", "status": "done", "seconds": 60, "headers": headers}, None))
        self.assertIn("sahne colour-near-face, ton partial→skip (gölge)", line)

    def test_server_reports_without_changing_the_tone_step(self):
        server = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertIn('"X-Retake-Scene-Light": scene_light[:160]', server)
        self.assertIn("X-Retake-Tone-Drift, X-Retake-Scene-Light,", server)
        self.assertEqual(server.count("scene_light = scene_light_header("), 1)
        self.assertNotIn("tone_would", server)
        self.assertIn('tone_full = os.environ.get("RETAKE_TONE_FULL_MATCH") == "1"', server)


if __name__ == "__main__":
    unittest.main()
