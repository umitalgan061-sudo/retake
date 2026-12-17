"""R58 (shadow): shrink an oversized redrawn head back to the photo's scale.

16 Dec reports: of 18 local redraw candidates only 4 had a head within
0.85-1.15x of the photo's own face, and the larger the head, the higher its
identity score (2.06x scored 0.787). The engine gate (R55) already refuses
those heads. R58 measures — without changing any choice — what such a head
would score once shrunk back: head scale (anatomy), identity on the same head
crop and photo naturalness, before and after.
"""
import io
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

from tools import generative_portrait as gp
from tools import facefusion_local_server as server
from tests.test_r55_head_gate import png, jpeg, face_box


def disk_image(size, centre, radius, background=(90, 90, 90), colour=(250, 250, 250)):
    image = Image.new("RGB", size, background)
    draw = ImageDraw.Draw(image)
    draw.ellipse((centre[0] - radius, centre[1] - radius, centre[0] + radius, centre[1] + radius), fill=colour)
    return image


def bright(image, threshold=170):
    array = np.asarray(image.convert("L")) > threshold
    ys, xs = np.nonzero(array)
    return array.sum(), (xs.mean() if len(xs) else None), (ys.mean() if len(ys) else None)


class RescaleHeadTest(unittest.TestCase):
    def test_a_head_twice_too_large_comes_back_at_photo_scale_on_the_photo_face(self):
        scene = Image.new("RGB", (400, 400), (90, 90, 90))
        candidate = disk_image((400, 400), (200, 200), 60)
        fixed = gp.rescale_head(scene, candidate, (100, 100, 300, 300), (180, 210), (200, 200), 2.0)
        area, cx, cy = bright(fixed)
        radius = (area / np.pi) ** 0.5
        self.assertAlmostEqual(radius, 30, delta=4)
        self.assertAlmostEqual(cx, 180, delta=2)
        self.assertAlmostEqual(cy, 210, delta=2)
        # Outside the shrunk patch the photo is untouched: none of the large head is left.
        array, original = np.asarray(fixed), np.asarray(scene)
        self.assertTrue((array[:120] == original[:120]).all())
        self.assertTrue((array[:, 300:] == original[:, 300:]).all())

    def test_a_patch_entirely_off_the_photo_returns_the_photo(self):
        scene = Image.new("RGB", (100, 100), (90, 90, 90))
        candidate = disk_image((100, 100), (50, 50), 20)
        fixed = gp.rescale_head(scene, candidate, (30, 30, 70, 70), (-500, -500), (50, 50), 2.0)
        self.assertTrue((np.asarray(fixed) == np.asarray(scene)).all())


class ShadowHeaderTest(unittest.TestCase):
    def test_better_needs_scale_identity_and_naturalness_together(self):
        header = gp.rescale_shadow_header(
            [2.06, 1.02, 1.31], [0.787, 0.710, 0.690], [1.03, None, 1.30], [0.751, None, 0.700], keep=[1],
            natural_before=[80.0, None, 85.0], natural_after=[88.5, None, 86.0])
        self.assertEqual(header, "v1;1:2.06>1.03@0.787>0.751~80.0>88.5;2:skip;3:1.31>1.30@0.690>0.700~85.0>86.0;"
                                 "better=1;natural=2")

    def test_a_shrunk_head_that_loses_naturalness_is_not_better(self):
        header = gp.rescale_shadow_header([2.06, 1.02], [0.787, 0.710], [1.0, None], [0.751, None], keep=[1],
                                          natural_before=[90.0, None], natural_after=[70.0, None])
        self.assertTrue(header.endswith("better=0;natural=0"), header)

    def test_unmeasured_naturalness_is_never_counted_as_kept(self):
        header = gp.rescale_shadow_header([2.06, 1.02], [0.787, 0.710], [1.0, None], [0.751, None], keep=[1])
        self.assertIn("~na>na", header)
        self.assertTrue(header.endswith("better=0;natural=0"), header)

    def test_naturalness_needs_the_same_photo_size(self):
        scene = Image.new("RGB", (200, 200), (90, 90, 90))
        bounds = {"x": 60, "y": 60, "width": 80, "height": 80}
        self.assertIsNone(gp.crop_naturalness(scene, Image.new("RGB", (100, 100)), (0, 0, 200, 200), bounds))
        self.assertEqual(gp.crop_naturalness(scene, scene.copy(), (0, 0, 200, 200), bounds), 100.0)


class GenerateAndVerifyShadowTest(unittest.TestCase):
    width, height = 848, 1247
    bounds = {"x": 305, "y": 312, "width": 110, "height": 137}

    def run_job(self, scales, shrunk_identity=0.9, environ=None):
        config = gp.ProviderConfig("local", gp.LOCAL_MODEL, "")
        width, height, bounds = self.width, self.height, self.bounds
        calls = []

        def local_call(scene, refs, face, n, prompt):
            return [png(width, height, (10 * i, 20, 30)) for i in range(n)]

        def score(centroid, paths):
            if paths[0].name == "scene-face.png":
                return [0.88]
            return [0.80 + 0.01 * index for index in range(len(paths))]

        def measure_faces(centroid, paths):
            calls.append([path.name for path in paths])
            crop = gp.head_search_box(width, height, bounds)
            if len(calls) == 1:
                ranked = list(reversed(scales))
                boxes = [face_box(crop, bounds, 1.0)] + [None if s is None else face_box(crop, bounds, s) for s in ranked]
                return [0.5] + [0.6 + 0.01 * i for i in range(len(paths) - 1)], boxes
            return [0.5] + [shrunk_identity] * (len(paths) - 1), [face_box(crop, bounds, 1.0)] * len(paths)

        request = {"target": jpeg(width, height), "references": [png(64, 64, (1, 2, 3))] * 25,
                   "generative_references": [png(512, 682, (5, 5, 5))] * 4, "candidates": len(scales), "imageSize": "2K",
                   "faceBounds": bounds, "targetSize": {"width": width, "height": height}}
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, environ or {}):
            result = gp.generate_and_verify(
                request, config=config, temp_dir=Path(directory),
                verify_references=lambda paths: {"centroid": [1.0], "photo_level_similarity": 0.8925},
                score=score, local_call=local_call, measure_faces=measure_faces)
        return result, calls

    def test_the_shadow_measures_oversized_heads_and_changes_no_choice(self):
        result, calls = self.run_job([1.02, 1.10, 2.31])
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1], ["head-photo.png", "rescaled-1.png"])   # only the 2.31x head is shrunk
        shadow = result.headers["X-Retake-Redraw-Rescale-Shadow"]
        self.assertTrue(shadow.startswith("v1;1:2.31>1.00@0.600>0.900~"), shadow)
        self.assertIn(";2:skip;3:skip;", shadow)
        self.assertRegex(shadow, r";better=[01];natural=[01]$")
        # Same choice as the R55 gate alone.
        self.assertEqual(result.headers["X-Retake-Redraw-Engine-Gate"], "measured;passed:2,rejected:1,unmeasured:0")
        self.assertEqual(result.headers["X-Retake-Generative-Delivered"], "2")
        self.assertEqual(result.headers["X-Retake-Similarity"], "0.8100")

    def test_switch_off_and_no_oversized_head(self):
        result, calls = self.run_job([1.02, 2.31], environ={"RETAKE_REDRAW_RESCALE_SHADOW": "0"})
        self.assertEqual(len(calls), 1)
        self.assertEqual(result.headers["X-Retake-Redraw-Rescale-Shadow"], "")
        result, calls = self.run_job([1.02, 0.95])
        self.assertEqual(len(calls), 1)
        self.assertEqual(result.headers["X-Retake-Redraw-Rescale-Shadow"], "v1;1:skip;2:skip;better=0;natural=0")

    def test_a_broken_shadow_measure_is_reported_not_raised(self):
        with patch.object(gp, "rescale_shadow", side_effect=MemoryError()):
            result, _ = self.run_job([1.02, 2.31])
        self.assertEqual(result.headers["X-Retake-Redraw-Rescale-Shadow"], "v1;status=error:MemoryError")
        self.assertEqual(result.headers["X-Retake-Generative-Delivered"], "1")

    def test_when_every_head_is_too_large_the_evidence_travels_with_the_error(self):
        with self.assertRaises(gp.GenerativeError) as raised:
            self.run_job([2.06, 1.31])
        error = raised.exception
        self.assertEqual(error.kind, "head-size")
        self.assertEqual(error.headers["X-Retake-Redraw-Engine-Scales"], "1.31,2.06")
        self.assertTrue(error.headers["X-Retake-Redraw-Rescale-Shadow"].startswith("v1;1:1.31>1.00@"))


class HealthEvidenceTest(unittest.TestCase):
    def test_last_redraw_evidence_is_short_and_kept_for_health(self):
        holder = SimpleNamespace()
        server.remember_redraw_evidence(holder, "head-size", {
            "X-Retake-Redraw-Engine-Scales": "2.06,1.31", "X-Retake-Redraw-Engine-Gate": "measured;rejected:2",
            "X-Retake-Redraw-Rescale-Shadow": "v1;" + "x" * 400, "X-Retake-Similarity": "0.9"})
        evidence = holder.last_redraw_evidence
        self.assertEqual(evidence["outcome"], "head-size")
        self.assertEqual(evidence["scales"], "2.06,1.31")
        self.assertEqual(len(evidence["rescale_shadow"]), 240)
        self.assertNotIn("similarity", evidence)
        # Nothing measured: nothing stored over the previous evidence.
        server.remember_redraw_evidence(holder, "auth", {})
        self.assertEqual(holder.last_redraw_evidence["outcome"], "head-size")

    def test_health_and_cors_carry_the_evidence(self):
        source = Path(server.__file__).read_text(encoding="utf-8")
        self.assertIn('"last_redraw_evidence": getattr(self.server, "last_redraw_evidence", None)', source)
        self.assertIn("X-Retake-Redraw-Rescale-Shadow\"", source)
        self.assertRegex(server.QUALITY_PIPELINE_REVISION, r"^portrait-quality-20261216-r(5[89]|[6-9]\d|[1-9]\d{2,})$")


if __name__ == "__main__":
    unittest.main()
