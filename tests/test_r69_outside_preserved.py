"""R69: the pixels outside the redrawn head stay the photo's own.

The engine pastes the redrawn head into the photo it received; R69 reports
that head box (``X-Retake-Redraw-Box``) so the browser can paste only that
region into the photo at its own resolution, and proves that no delivered
candidate changed a pixel outside it (``X-Retake-Redraw-Outside``).
"""
import unittest

import numpy as np
from PIL import Image

from tools import generative_portrait as gp
from tools import facefusion_local_server as server


def picture(seed, size=(120, 90)):
    rng = np.random.default_rng(seed)
    return Image.fromarray(rng.integers(0, 255, (size[1], size[0], 3), dtype=np.uint8))


class OutsideChangeTest(unittest.TestCase):
    def test_changes_inside_the_box_are_ignored_outside_counted(self):
        scene = picture(1)
        candidate = np.asarray(scene).copy()
        candidate[20:60, 30:80] = 0  # inside the box
        self.assertEqual(gp.outside_change(scene, Image.fromarray(candidate), (30, 20, 80, 60)), (0, 0))
        candidate[5, 5] = (np.asarray(scene)[5, 5].astype(int) + 9) % 256
        changed, largest = gp.outside_change(scene, Image.fromarray(candidate), (30, 20, 80, 60))
        self.assertEqual(changed, 1)
        self.assertGreater(largest, 0)
        self.assertIsNone(gp.outside_change(scene, picture(2, (60, 45)), (30, 20, 80, 60)), "other size: unmeasured")

    def test_headers(self):
        self.assertEqual(gp.redraw_box_header(2048, 1536, (700, 200, 1100, 760)),
                         "v1;scene=2048x1536;box=700,200,1100,760;mask=ellipse")
        self.assertEqual(gp.outside_header([(0, 0), (0, 0)]), "v1;candidates=2;changed=0;max=0")
        self.assertEqual(gp.outside_header([(0, 0), (3, 40)]), "v1;candidates=2;changed=3;max=40")
        self.assertEqual(gp.outside_header([(0, 0), None]), "v1;status=unmeasured:size")
        self.assertEqual(gp.outside_header([]), "v1;status=unmeasured:size")

    def test_composite_region_keeps_every_pixel_outside_the_box(self):
        scene = picture(3, (160, 120))
        box = (40, 20, 120, 100)
        result = gp.composite_region(scene, picture(4, (80, 80)), box)
        self.assertEqual(gp.outside_change(scene, result, box), (0, 0))

    def test_server_exposes_and_remembers_the_headers(self):
        source = open(server.__file__, encoding="utf-8").read()
        exposed = source.split("Access-Control-Expose-Headers")[1][:6000]
        self.assertIn("X-Retake-Redraw-Box", exposed)
        self.assertIn("X-Retake-Redraw-Outside", exposed)
        self.assertEqual(server.REDRAW_EVIDENCE_HEADERS["X-Retake-Redraw-Outside"], "outside")
        self.assertRegex(server.QUALITY_PIPELINE_REVISION, r"^portrait-quality-20261216-r(69|[7-9]\d|[1-9]\d{2,})$")


class GenerateAndVerifyOutsideTest(unittest.TestCase):
    def run_job(self, touch_outside=False):
        import io
        from unittest.mock import patch
        from tests.test_r60_redraw_tone import GenerateAndVerifyToneTest

        def local_call(scene_jpeg, _refs, bounds, count, _prompt, **_):
            with Image.open(io.BytesIO(scene_jpeg)) as opened:
                scene = opened.convert("RGB")
            box = gp.redraw_boxes(scene.width, scene.height, bounds)[0]
            result = gp.composite_region(scene, Image.new("RGB", (box[2] - box[0], box[3] - box[1]), (214, 154, 138)), box)
            if touch_outside:
                result.putpixel((2, 2), (255, 0, 255))
            buffer = io.BytesIO()
            result.save(buffer, "PNG")
            return [buffer.getvalue()] * count

        original = gp.generate_and_verify

        def with_composite(request, **kwargs):
            kwargs["local_call"] = local_call
            return original(request, **kwargs)

        with patch.object(gp, "generate_and_verify", with_composite):
            return GenerateAndVerifyToneTest().run_job()

    def test_local_redraw_reports_box_and_unchanged_outside(self):
        result = self.run_job()
        self.assertRegex(result.headers["X-Retake-Redraw-Box"], r"^v1;scene=848x1247;box=\d+,\d+,\d+,\d+;mask=ellipse$")
        self.assertEqual(result.headers["X-Retake-Redraw-Outside"], "v1;candidates=1;changed=0;max=0")

    def test_a_changed_pixel_outside_the_box_is_reported_not_hidden(self):
        result = self.run_job(touch_outside=True)
        self.assertRegex(result.headers["X-Retake-Redraw-Outside"], r"^v1;candidates=1;changed=1;max=\d+$")
        self.assertNotEqual(result.headers["X-Retake-Redraw-Outside"], "v1;candidates=1;changed=1;max=0")


if __name__ == "__main__":
    unittest.main()
