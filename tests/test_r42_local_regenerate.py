"""R42: free regeneration on this computer (local FLUX.2 klein redraws the head region)."""
from __future__ import annotations

import base64
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from tools import facefusion_local_server as srv
from tools import generative_portrait as gp
from tools import local_flux2_editor as editor


def jpeg(width, height, colour=(90, 110, 140)):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), colour).save(buffer, "JPEG", quality=95)
    return buffer.getvalue()


def png(width, height, colour):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), colour).save(buffer, "PNG")
    return buffer.getvalue()


class SeedBatchTest(unittest.TestCase):
    def test_worker_accepts_a_bounded_seed_list(self):
        self.assertEqual(editor.parse_seeds({}), [42])
        self.assertEqual(editor.parse_seeds({"seeds": [1, 2, 3]}), [1, 2, 3])
        for bad in ([], [1] * 7, [-1], [1.5], [True], "1", [2 ** 32]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                editor.parse_seeds({"seeds": bad})
        image = "data:image/png;base64," + base64.b64encode(png(64, 64, (1, 2, 3))).decode()
        prompt, images = editor.parse_edit({"model": editor.MODEL_ALIAS, "prompt": "p", "n": 1,
                                            "response_format": "b64_json", "image": [image], "seeds": [5]})
        self.assertEqual((prompt, len(images)), ("p", 1))


class HeadRegionTest(unittest.TestCase):
    def test_region_covers_hair_ears_and_neck(self):
        left, top, right, bottom = gp.head_region(848, 1247, {"x": 305, "y": 312, "width": 110, "height": 137})
        self.assertLess(top, 312 - 0.4 * 137, "room for the hair above the face box")
        self.assertGreater(bottom, 312 + 137 + 0.5 * 137, "the neck below the chin")
        self.assertLess(left, 305 - 0.5 * 110)
        self.assertGreater(right, 305 + 110 + 0.5 * 110)

    def test_padded_crop_and_soft_mask(self):
        image = Image.new("RGB", (100, 80), (10, 20, 30))
        crop = gp.crop_padded(image, (-10, -10, 50, 40))
        self.assertEqual(crop.shape, (50, 60, 3))
        mask = gp.head_mask((60, 80))
        self.assertAlmostEqual(float(mask[40, 30]), 1.0)
        self.assertEqual(float(mask[0, 0]), 0.0)
        self.assertEqual(float(mask[79, 59]), 0.0)

    def test_composite_changes_only_the_head_box_and_corrects_colour_cast(self):
        scene = Image.new("RGB", (400, 600), (100, 120, 140))
        box = (100, 150, 300, 450)
        redrawn = Image.new("RGB", (200, 300), (110, 130, 150))   # a +10 cast everywhere
        arr = np.asarray(redrawn).copy()
        arr[120:180, 80:120] = (30, 30, 30)                        # the new face detail
        result = np.asarray(gp.composite_region(scene, Image.fromarray(arr), box)).astype(int)
        original = np.asarray(scene).astype(int)
        outside = np.ones(result.shape[:2], bool)
        outside[150:450, 100:300] = False
        self.assertTrue(np.array_equal(result[outside], original[outside]), "pixels outside the box untouched")
        self.assertLessEqual(int(np.abs(result[160, 110] - original[160, 110]).max()), 1, "cast removed on the frame")
        self.assertLess(int(result[150 + 150, 100 + 100].max()), 60, "the redrawn centre is used")


class LocalGenerationTest(unittest.TestCase):
    def test_one_load_for_all_seeds_and_full_photo_outputs(self):
        sent = {}

        def request(payload, timeout):
            sent.update(payload=payload, timeout=timeout)
            region = Image.open(io.BytesIO(base64.b64decode(payload["image"][0].split(",", 1)[1])))
            rows = [{"b64_json": base64.b64encode(png(region.width, region.height, (20 * i, 40, 60))).decode()}
                    for i in range(len(payload["seeds"]))]
            return {"data": rows}

        refs = [png(512, 682, (200, 150, 120))] * 6
        outputs = gp.generate_local(jpeg(848, 1247), refs, {"x": 305, "y": 312, "width": 110, "height": 137}, 3,
                                    "PROMPT", request=request, limit=4)
        self.assertEqual(len(outputs), 3)
        self.assertEqual(len(sent["payload"]["image"]), 5, "target region + at most 4 references")
        self.assertEqual(len(set(sent["payload"]["seeds"])), 3)
        self.assertEqual(sent["timeout"], 360 + 240)
        for raw in outputs:
            with Image.open(io.BytesIO(raw)) as image:
                self.assertEqual(image.size, (848, 1247), "the redrawn head is placed back in the full photo")

    def test_local_failure_is_classified(self):
        class Failure(RuntimeError):
            category = "gpu-memory"

        def request(payload, timeout):
            raise Failure("x")
        with self.assertRaises(gp.GenerativeError) as raised:
            gp.generate_local(jpeg(400, 600), [png(64, 64, (1, 1, 1))] * 2, {"x": 150, "y": 200, "width": 80, "height": 100},
                              2, "P", request=request, limit=2)
        self.assertEqual(raised.exception.kind, "server")

    def test_generate_and_verify_uses_the_local_path_and_frees_the_scorer_first(self):
        order = []
        config = gp.ProviderConfig("local", gp.LOCAL_MODEL, "")

        def local_call(scene, refs, bounds, count, prompt):
            order.append("local")
            self.assertIn("Redraw the head", prompt)
            self.assertIn("gülümsesin", prompt)
            return [png(848, 1247, (10 * i, 20, 30)) for i in range(count)]

        def score(centroid, paths):
            order.append("score")
            return [0.88] if paths[0].name == "scene-face.png" else [0.70, 0.82][:len(paths)]
        request = {"target": jpeg(848, 1247), "references": [png(64, 64, (1, 2, 3))] * 25,
                   "generative_references": [png(512, 682, (5, 5, 5))] * 4, "candidates": 2, "imageSize": "2K",
                   "instruction": "gülümsesin", "faceBounds": {"x": 305, "y": 312, "width": 110, "height": 137},
                   "targetSize": {"width": 848, "height": 1247}}
        with tempfile.TemporaryDirectory() as directory:
            result = gp.generate_and_verify(request, config=config, temp_dir=Path(directory),
                                            verify_references=lambda paths: {"centroid": [1.0], "photo_level_similarity": 0.8925},
                                            score=score, local_call=local_call,
                                            release_gpu=lambda: order.append("release"))
        self.assertEqual(order, ["score", "release", "local", "score"])
        headers = result.headers
        self.assertEqual((headers["X-Retake-Similarity"], headers["X-Retake-Generative-Region"]), ("0.8200", "head-in-body"))
        self.assertEqual(headers["X-Retake-Generative-Cost"], "", "free: no cost estimate")
        self.assertEqual(headers["X-Retake-Generative-Size"], "head-region")


class LocalAvailabilityTest(unittest.TestCase):
    def test_local_is_offered_only_when_flux_is_installed(self):
        with patch.object(gp, "local_available", lambda: False):
            self.assertIsNone(gp.provider_config("local"))
            self.assertNotIn("local", gp.summary(env={})["providers"])
        with patch.object(gp, "local_available", lambda: True):
            self.assertEqual(gp.provider_config("local").model, gp.LOCAL_MODEL)
            summary = gp.summary(env={})["providers"]["local"]
            self.assertTrue(summary["free"])
            self.assertEqual(gp.price_per_image("local", gp.LOCAL_MODEL, "2K"), 0.0)

    def test_revision_and_headers(self):
        self.assertRegex(srv.QUALITY_PIPELINE_REVISION, r"^portrait-quality-\d{8}-r\d+$")
        source = Path(srv.__file__).read_text(encoding="utf-8")
        self.assertIn("X-Retake-Generative-Region", source)
        self.assertIn("LOCAL_GENERATIVE_ERROR_TEXT", source)
        self.assertEqual(json.loads(json.dumps(gp.PROVIDERS)), ["local", "gemini", "openai"])


if __name__ == "__main__":
    unittest.main()
