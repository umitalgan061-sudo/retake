"""R47: the local redraw sees the upper body (keeps the head in proportion)
and only the head box is pasted back."""
import base64
import io
import unittest

import numpy as np
from PIL import Image

from tools import generative_portrait as gp


def png(width, height, colour):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), colour).save(buffer, "PNG")
    return buffer.getvalue()


def jpeg(width, height):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (90, 110, 130)).save(buffer, "JPEG")
    return buffer.getvalue()


class ContextRegionTest(unittest.TestCase):
    BOUNDS = {"x": 590, "y": 900, "width": 95, "height": 123}  # the 14 Dec padel face

    def test_context_holds_the_head_box_and_the_shoulders(self):
        head = gp.head_region(1320, 1871, self.BOUNDS)
        context = gp.context_region(1320, 1871, self.BOUNDS)
        self.assertLessEqual(context[0], head[0]); self.assertLessEqual(context[1], head[1])
        self.assertGreaterEqual(context[2], head[2]); self.assertGreaterEqual(context[3], head[3])
        self.assertGreater(context[3] - head[3], 1.9 * 123, "chest and shoulders below the head box")
        self.assertGreater((context[2] - context[0]) / (head[2] - head[0]), 2.0)

    def test_head_patch_is_cut_at_the_head_box(self):
        context, box = (0, 0, 400, 600), (100, 50, 300, 350)
        out = np.zeros((300, 200, 3), np.uint8)          # model output at half size
        out[25:175, 50:150] = (250, 10, 10)               # head box area, scaled by 0.5
        patch = gp.head_patch(Image.fromarray(out), context, box)
        self.assertEqual(patch.size, (200, 300))
        self.assertGreater(np.asarray(patch)[150, 100, 0], 200)

    def test_model_gets_the_context_and_output_keeps_the_photo_size(self):
        seen = {}

        def request(payload, timeout):
            region = Image.open(io.BytesIO(base64.b64decode(payload["image"][0].split(",", 1)[1])))
            seen["size"] = region.size
            return {"data": [{"b64_json": base64.b64encode(png(region.width, region.height, (20, 40, 60))).decode()}]}

        outputs = gp.generate_local(jpeg(1320, 1871), [png(64, 64, (1, 1, 1))] * 2, self.BOUNDS, 1, "P",
                                    request=request, limit=2)
        context = gp.context_region(1320, 1871, self.BOUNDS)
        self.assertEqual(seen["size"], (context[2] - context[0], context[3] - context[1]))
        with Image.open(io.BytesIO(outputs[0])) as image:
            self.assertEqual(image.size, (1320, 1871))
            result = np.asarray(image).astype(int)
        head = gp.head_region(1320, 1871, self.BOUNDS)
        self.assertTrue(np.array_equal(result[head[3] + 5:, :], np.full_like(result[head[3] + 5:, :], result[-1, -1])),
                        "below the head box the photo is untouched")

    def test_prompt_and_region_header(self):
        self.assertIn("never draw a larger head", gp.LOCAL_PROMPT)


if __name__ == "__main__":
    unittest.main()
