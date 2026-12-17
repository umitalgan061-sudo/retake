"""R54: the local redraw's boxes stay inside the photo (16 Dec close-up selfie:
the R47 context reached about 40 % past the photo and the head came back 2.3x)."""
import base64
import io
import unittest

import numpy as np
from PIL import Image

from tools import generative_portrait as gp
from tools import facefusion_local_server as server

PHOTO = (1320, 1868)
SELFIE = {"x": 440, "y": 760, "width": 360, "height": 403}   # close-up face, about 0.27 of the width
PADEL = {"x": 590, "y": 900, "width": 95, "height": 123}


def png(width, height, colour):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), colour).save(buffer, "PNG")
    return buffer.getvalue()


def jpeg(width, height):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (90, 110, 130)).save(buffer, "JPEG")
    return buffer.getvalue()


class RedrawBoxesTest(unittest.TestCase):
    def test_selfie_context_used_to_reach_far_past_the_photo(self):
        left, top, right, bottom = gp.context_region(*PHOTO, SELFIE)
        outside = (right - left) * (bottom - top) - (min(right, PHOTO[0]) - max(left, 0)) * (min(bottom, PHOTO[1]) - max(top, 0))
        self.assertGreater(outside / ((right - left) * (bottom - top)), 0.3)

    def test_boxes_stay_inside_the_photo_and_nest(self):
        for bounds in (SELFIE, PADEL, {"x": 0, "y": 0, "width": 500, "height": 560},
                       {"x": 1200, "y": 1700, "width": 110, "height": 150}):
            head, context = gp.redraw_boxes(*PHOTO, bounds)
            self.assertTrue(0 <= context[0] < context[2] <= PHOTO[0] and 0 <= context[1] < context[3] <= PHOTO[1], bounds)
            self.assertTrue(context[0] <= head[0] < head[2] <= context[2] and context[1] <= head[1] < head[3] <= context[3], bounds)

    def test_a_box_inside_the_photo_is_unchanged(self):
        head, context = gp.redraw_boxes(*PHOTO, PADEL)
        self.assertEqual(context, gp.context_region(*PHOTO, PADEL))
        self.assertEqual(head, gp.head_region(*PHOTO, PADEL))

    def test_fit_inside_shifts_before_it_cuts(self):
        self.assertEqual(gp.fit_inside((-50, 10, 150, 110), 400, 300), (0, 10, 200, 110))
        self.assertEqual(gp.fit_inside((300, -20, 500, 80), 400, 300), (200, 0, 400, 100))
        self.assertEqual(gp.fit_inside((-100, -100, 900, 900), 400, 300), (0, 0, 400, 300))

    def test_model_sees_only_photo_pixels_for_the_selfie(self):
        seen = {}

        def request(payload, timeout):
            region = Image.open(io.BytesIO(base64.b64decode(payload["image"][0].split(",", 1)[1])))
            seen["size"] = region.size
            return {"data": [{"b64_json": base64.b64encode(png(region.width, region.height, (20, 40, 60))).decode()}]}

        outputs = gp.generate_local(jpeg(*PHOTO), [png(64, 64, (1, 1, 1))] * 2, SELFIE, 1, "P", request=request, limit=2)
        _, context = gp.redraw_boxes(*PHOTO, SELFIE)
        width, height = context[2] - context[0], context[3] - context[1]
        scale = min(1.0, gp.LOCAL_REGION_EDGE / max(width, height))
        self.assertAlmostEqual(seen["size"][0] / seen["size"][1], width / height, places=2)
        self.assertLessEqual(max(seen["size"]), max(gp.LOCAL_REGION_EDGE, 16))
        self.assertGreater(scale, 0)
        with Image.open(io.BytesIO(outputs[0])) as image:
            self.assertEqual(image.size, PHOTO)

    def test_revision(self):
        self.assertRegex(server.QUALITY_PIPELINE_REVISION, r"^portrait-quality-\d{8}-r(5[4-9]|[6-9]\d|[1-9]\d{2,})$")


if __name__ == "__main__":
    unittest.main()
