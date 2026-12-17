"""R64 (report only): colour step and grain at the edge of the redrawn head, per zone.

The user's focus list names the transitions at hair, ears, chin and neck. The
redraw blends the new head through a soft ellipse; a colour or grain mismatch
there shows as a seam. R64 measures it against the photo, per zone, and changes
nothing.
"""
import unittest

import numpy as np
from PIL import Image

from tools import generative_portrait as gp
from tools import facefusion_local_server as server

W, H = 400, 460
BOUNDS = {"x": 140, "y": 150, "width": 120, "height": 150}


def textured(seed=1, base=(120, 110, 100)):
    rng = np.random.default_rng(seed)
    noise = rng.normal(0, 9, (H, W, 1))
    return Image.fromarray(np.clip(np.array(base, np.float32) + noise, 0, 255).astype(np.uint8))


def with_head(scene, colour, smooth=False, zone=None):
    """Paste a head inside the redraw mask; optionally only inside one zone's half."""
    box = gp.redraw_boxes(W, H, BOUNDS)[0]
    array = np.asarray(scene).astype(np.float32).copy()
    left, top, right, bottom = box
    mask = gp.head_mask((right - left, bottom - top))
    region = array[top:bottom, left:right]
    patch = np.full_like(region, colour) if smooth else region + (np.array(colour, np.float32) - region.mean(axis=(0, 1)))
    if zone == "bottom":
        mask = mask.copy()
        mask[: mask.shape[0] // 2] = 0
    array[top:bottom, left:right] = region * (1 - mask[..., None]) + patch * mask[..., None]
    return Image.fromarray(np.clip(np.rint(array), 0, 255).astype(np.uint8)), box


class TransitionZonesTest(unittest.TestCase):
    def test_unchanged_head_has_no_seam_and_same_grain(self):
        scene = textured()
        found = gp.transition_zones(scene, scene.copy(), gp.redraw_boxes(W, H, BOUNDS)[0])
        self.assertEqual(set(found["seams"].values()), {0.0})
        self.assertEqual(found["texture"], 1.0)

    def test_a_colour_step_at_the_chin_is_found_there(self):
        scene = textured()
        candidate, box = with_head(scene, (170, 110, 100), zone="bottom")
        header = gp.transition_header(gp.transition_zones(scene, candidate, box))
        self.assertRegex(header, r"^v1;top=\d+\.\d;left=\d+\.\d;right=\d+\.\d;bottom=\d+\.\d;worst=bottom;texture=\d\.\d\d$")
        values = dict(part.split("=") for part in header.split(";")[1:5])
        self.assertGreater(float(values["bottom"]), 5 * max(0.5, float(values["top"])))

    def test_smooth_plastic_skin_lowers_the_texture_ratio(self):
        scene = textured()
        candidate, box = with_head(scene, (120, 110, 100), smooth=True)
        found = gp.transition_zones(scene, candidate, box)
        self.assertLess(found["texture"], 0.5)

    def test_unmeasured_instead_of_a_guess(self):
        scene = textured()
        self.assertIsNone(gp.transition_zones(scene, Image.new("RGB", (10, 10)), (0, 0, 100, 100)))
        self.assertEqual(gp.transition_header(None), "v1;status=unmeasured")
        partial = {"seams": {"top": None, "left": 1.0, "right": None, "bottom": 2.5}, "texture": None}
        self.assertEqual(gp.transition_header(partial), "v1;top=na;left=1.0;right=na;bottom=2.5;worst=bottom;texture=na")

    def test_server_exposes_and_remembers_the_header(self):
        source = open(server.__file__, encoding="utf-8").read()
        self.assertIn("X-Retake-Redraw-Transitions", source.split("Access-Control-Expose-Headers")[1][:6000])
        self.assertEqual(server.REDRAW_EVIDENCE_HEADERS["X-Retake-Redraw-Transitions"], "transitions")
        self.assertRegex(server.QUALITY_PIPELINE_REVISION, r"^portrait-quality-20261216-r(6[4-9]|[7-9]\d|[1-9]\d{2,})$")



class GenerateAndVerifyTransitionTest(unittest.TestCase):
    def test_every_local_redraw_reports_its_transitions(self):
        from tests.test_r60_redraw_tone import GenerateAndVerifyToneTest
        result = GenerateAndVerifyToneTest().run_job()
        self.assertRegex(result.headers["X-Retake-Redraw-Transitions"],
                         r"^v1;top=(na|\d+\.\d);left=(na|\d+\.\d);right=(na|\d+\.\d);bottom=(na|\d+\.\d);"
                         r"worst=(top|left|right|bottom);texture=(na|\d\.\d\d)$")


if __name__ == "__main__":
    unittest.main()
