"""R66 (report only): light on the redrawn face against the photo.

The user's focus list names light match, shadow and depth. FLUX can redraw a
side-lit face with flat front light, or brighten it. R66 measures brightness,
side light, top-bottom balance and shadow depth on the face core of the
delivered candidate against the photo, and changes nothing.
"""
import unittest

import numpy as np
from PIL import Image

from tools import generative_portrait as gp
from tools import facefusion_local_server as server

W, H = 400, 460
BOUNDS = {"x": 140, "y": 150, "width": 120, "height": 150}


def lit_face(side=0.0, brightness=150.0, seed=3):
    """A skin-coloured face whose light falls off from one side (side > 0: lit from the right)."""
    rng = np.random.default_rng(seed)
    x = np.linspace(-1, 1, W)[None, :, None]
    base = np.array([brightness, brightness * 0.78, brightness * 0.68], np.float32)
    array = base + side * x * np.array([1.0, 0.8, 0.7], np.float32) + rng.normal(0, 3, (H, W, 1))
    return Image.fromarray(np.clip(np.broadcast_to(array, (H, W, 3)), 0, 255).astype(np.uint8))


class FaceLightTest(unittest.TestCase):
    def test_same_light_has_no_difference(self):
        scene = lit_face(side=-60)
        header = gp.light_header(gp.light_drift(scene, scene.copy(), BOUNDS))
        self.assertRegex(header, r"^v1;side=-\d+\.\d;dL=[+-]0\.0;dside=[+-]0\.0;dvert=[+-]0\.0;dcontrast=[+-]0\.0$")
        self.assertLess(float(header.split(";")[1].split("=")[1]), -6)

    def test_flat_light_on_a_side_lit_photo_is_measured(self):
        scene, candidate = lit_face(side=-60), lit_face(side=0)
        photo, found = gp.light_drift(scene, candidate, BOUNDS)
        self.assertLess(photo["side"], -6)
        self.assertGreater(found["side"] - photo["side"], 6)
        self.assertLess(found["contrast"], photo["contrast"])

    def test_a_brighter_face_raises_brightness(self):
        photo, found = gp.light_drift(lit_face(), lit_face(brightness=190), BOUNDS)
        self.assertGreater(found["brightness"] - photo["brightness"], 6)

    def test_unmeasured_instead_of_a_guess(self):
        scene = lit_face()
        self.assertIsNone(gp.light_drift(scene, Image.new("RGB", (10, 10)), BOUNDS))
        self.assertIsNone(gp.light_drift(scene, scene, {"x": 0}))
        self.assertIsNone(gp.light_drift(scene, Image.new("RGB", (W, H)), BOUNDS), "black face: no skin pixels")
        self.assertEqual(gp.light_header(None), "v1;status=unmeasured")

    def test_server_exposes_and_remembers_the_header(self):
        source = open(server.__file__, encoding="utf-8").read()
        self.assertIn("X-Retake-Redraw-Light", source.split("Access-Control-Expose-Headers")[1][:6000])
        self.assertEqual(server.REDRAW_EVIDENCE_HEADERS["X-Retake-Redraw-Light"], "light")
        self.assertRegex(server.QUALITY_PIPELINE_REVISION, r"^portrait-quality-20261216-r(6[6-9]|[7-9]\d|[1-9]\d{2,})$")


class GenerateAndVerifyLightTest(unittest.TestCase):
    def test_every_local_redraw_reports_face_light_and_keeps_the_image(self):
        from tests.test_r60_redraw_tone import GenerateAndVerifyToneTest
        result = GenerateAndVerifyToneTest().run_job()
        self.assertRegex(result.headers["X-Retake-Redraw-Light"],
                         r"^v1;side=[+-]\d+\.\d;dL=[+-]\d+\.\d;dside=[+-]\d+\.\d;dvert=[+-]\d+\.\d;dcontrast=[+-]\d+\.\d$")


if __name__ == "__main__":
    unittest.main()
