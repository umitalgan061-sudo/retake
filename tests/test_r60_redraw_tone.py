"""R60 (Package H): skin tone drift of the redrawn face.

16 Dec mirror selfie: the report named the tone shift "redder". The redraw
composite only matched the scenery around the head (frame shift), not the
skin. R60 measures the redrawn face's skin chroma against the photo's own face
skin under the same light; correction is an experimental flag, off by default.
"""
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

from tools import generative_portrait as gp
from tests.test_r55_head_gate import png, jpeg, face_box

BOUNDS = {"x": 100, "y": 100, "width": 200, "height": 240}


def face_photo(skin, size=(400, 460)):
    image = Image.new("RGB", size, (60, 70, 80))
    draw = ImageDraw.Draw(image)
    draw.ellipse((100, 90, 300, 350), fill=skin)
    draw.ellipse((150, 170, 175, 185), fill=(30, 30, 30))   # an eye: not skin
    return image


class ToneDriftTest(unittest.TestCase):
    def test_a_redder_face_is_measured_and_named(self):
        scene, red = face_photo((205, 160, 140)), face_photo((225, 145, 135))
        drift = gp.tone_drift(scene, red, BOUNDS)
        self.assertGreater(drift[0], 3)
        self.assertEqual(gp.tone_header(drift, False).split(";")[3], "shift=redder")
        self.assertAlmostEqual(gp.tone_drift(scene, scene.copy(), BOUNDS)[0], 0.0, places=3)
        self.assertEqual(gp.tone_header((0.4, -0.3), False), "v1;da=+0.4;db=-0.3;shift=none;applied=0")
        self.assertEqual(gp.tone_header(None, False), "v1;status=unmeasured")

    def test_unmeasured_instead_of_a_guess(self):
        scene = face_photo((205, 160, 140))
        self.assertIsNone(gp.tone_drift(scene, Image.new("RGB", (10, 10)), BOUNDS))
        self.assertIsNone(gp.tone_drift(scene, scene, {"x": 0}))
        black = Image.new("RGB", (400, 460))
        self.assertIsNone(gp.tone_drift(black, black, BOUNDS), "no skin-like pixels")

    def test_matching_removes_most_of_the_drift_and_leaves_the_photo_outside_the_head(self):
        scene, red = face_photo((205, 160, 140)), face_photo((212, 155, 138))
        drift = gp.tone_drift(scene, red, BOUNDS)
        self.assertLessEqual(drift[0], gp.TONE_MATCH_LIMIT)
        head_box = gp.redraw_boxes(400, 460, BOUNDS)[0]
        fixed = gp.tone_match(scene, red, head_box, drift, BOUNDS)
        after = gp.tone_drift(scene, fixed, BOUNDS)
        self.assertLess(abs(after[0]), abs(drift[0]) * 0.5)
        array, source = np.asarray(fixed), np.asarray(red)
        left, top, right, bottom = head_box
        outside = np.ones(array.shape[:2], bool)
        outside[max(0, top):bottom, max(0, left):right] = False
        self.assertTrue((array[outside] == source[outside]).all())
        # Brightness (Lab L) of the skin barely moves: only chroma is matched.
        luma = lambda image: np.asarray(image.convert("L"), np.float32)[200:260, 180:260].mean()
        self.assertAlmostEqual(luma(fixed), luma(red), delta=4)


class GenerateAndVerifyToneTest(unittest.TestCase):
    def run_job(self, environ=None, repaired_score=0.8, repaired_crop_score=0.5, repaired_scale=1.0):
        config = gp.ProviderConfig("local", gp.LOCAL_MODEL, "")
        width, height = 848, 1247
        bounds = {"x": 305, "y": 312, "width": 110, "height": 137}

        def measure_faces(centroid, paths):
            crop = gp.head_search_box(width, height, bounds)
            if paths[0].name == "tone-repair-face.png":
                return [repaired_crop_score], [face_box(crop, bounds, repaired_scale)]
            return [0.5] * len(paths), [face_box(crop, bounds, 1.0)] * len(paths)

        def local_call(*_):
            image = Image.new("RGB", (width, height), (90, 110, 130))
            ImageDraw.Draw(image).ellipse((305, 312, 415, 449), fill=(214, 154, 138))
            buffer = io.BytesIO()
            image.save(buffer, "PNG")
            return [buffer.getvalue()]

        target = Image.new("RGB", (width, height), (90, 110, 130))
        ImageDraw.Draw(target).ellipse((305, 312, 415, 449), fill=(205, 160, 140))
        buffer = io.BytesIO()
        target.save(buffer, "JPEG", quality=95)
        request = {"target": buffer.getvalue(), "references": [png(64, 64, (1, 2, 3))] * 25,
                   "generative_references": [png(512, 682, (5, 5, 5))] * 4, "candidates": 1, "imageSize": "2K",
                   "faceBounds": bounds, "targetSize": {"width": width, "height": height}}
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, environ or {}):
            return gp.generate_and_verify(
                request, config=config, temp_dir=Path(directory),
                verify_references=lambda paths: {"centroid": [1.0], "photo_level_similarity": 0.8925},
                score=lambda c, paths: [0.88] if paths[0].name == "scene-face.png" else [repaired_score] if paths[0].name == "tone-repair-proposal.png" else [0.8] * len(paths),
                local_call=local_call, measure_faces=measure_faces)

    def test_measured_by_default_corrected_only_with_the_flag(self):
        plain = self.run_job()
        header = plain.headers["X-Retake-Redraw-Tone"]
        self.assertRegex(header, r"^v1;da=\+\d+\.\d;db=[+-]\d+\.\d;shift=redder;applied=0$")
        flagged = self.run_job({"RETAKE_REDRAW_TONE_MATCH": "1"})
        self.assertRegex(flagged.headers["X-Retake-Redraw-Tone"], r";applied=1;after=[+-]\d+\.\d/[+-]\d+\.\d$")
        self.assertNotEqual(plain.image, flagged.image)
        self.assertEqual(flagged.headers["X-Retake-Similarity"], plain.headers["X-Retake-Similarity"])
        self.assertEqual(flagged.headers["X-Retake-Redraw-Tone-Repair"], "v1;status=accepted")

    def test_new_pixels_receive_new_score_and_rollback_on_regression(self):
        plain = self.run_job()
        env = {"RETAKE_REDRAW_TONE_MATCH": "1"}
        better = self.run_job(env, repaired_score=.83)
        self.assertEqual(better.headers["X-Retake-Similarity"], "0.8300")
        self.assertNotEqual(better.image, plain.image)
        for kwargs, reason in (({"repaired_score":.79},"identity"), ({"repaired_crop_score":.49},"identity"),
                               ({"repaired_scale":1.5},"geometry"), ({"repaired_score":None},"unmeasured")):
            with self.subTest(reason=reason, kwargs=kwargs):
                rejected = self.run_job(env, **kwargs)
                self.assertEqual(rejected.image, plain.image)
                self.assertEqual(rejected.headers["X-Retake-Similarity"], plain.headers["X-Retake-Similarity"])
                self.assertEqual(rejected.headers["X-Retake-Redraw-Tone-Repair"], "v1;status="+reason)


if __name__ == "__main__":
    unittest.main()
