"""R62: other people's faces keep the photo's own pixels in every redraw candidate.

Product rule: changes stay on the chosen face; other people's faces never change.
The redraw's soft head mask is an ellipse around the chosen head, so a person
standing close (16 Dec mirror selfie) could fall inside it. The browser sends the
other detected faces; the engine restores them before anything is measured.
"""
import io
import os
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from tools import generative_portrait as gp
from tools import facefusion_local_server as server
from tests.test_r55_head_gate import png, face_box

W, H = 848, 1247
CHOSEN = {"x": 305, "y": 312, "width": 110, "height": 137}
OTHER = {"x": 440, "y": 330, "width": 100, "height": 125}   # a second person beside the chosen face


def scene_image():
    image = Image.new("RGB", (W, H), (90, 110, 130))
    draw = ImageDraw.Draw(image)
    draw.ellipse((305, 312, 415, 449), fill=(205, 160, 140))
    draw.ellipse((440, 330, 540, 455), fill=(180, 140, 120))
    return image


def redrawn(change_other=True):
    image = scene_image()
    draw = ImageDraw.Draw(image)
    draw.ellipse((300, 305, 420, 455), fill=(200, 158, 138))   # the new head
    if change_other:
        draw.ellipse((440, 330, 540, 455), fill=(120, 200, 90))   # the redraw spilled onto the neighbour
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def box_pixels(png_bytes, box):
    with Image.open(io.BytesIO(png_bytes)) as opened:
        array = np.asarray(opened.convert("RGB"))
    return array[box["y"]:box["y"] + box["height"], box["x"]:box["x"] + box["width"]]


class ProtectionTest(unittest.TestCase):
    def test_other_face_is_restored_exactly_and_the_chosen_face_is_kept(self):
        scene = scene_image()
        images, header = gp.protect_other_faces(scene, [redrawn()], CHOSEN, [OTHER])
        original = np.asarray(scene)
        got = box_pixels(images[0], OTHER)
        want = original[OTHER["y"]:OTHER["y"] + OTHER["height"], OTHER["x"]:OTHER["x"] + OTHER["width"]]
        self.assertTrue((got == want).all(), "the neighbour's face is the photo's own pixels")
        self.assertTrue((box_pixels(images[0], CHOSEN) == box_pixels(redrawn(), CHOSEN)).all(),
                        "the chosen face keeps the redraw")
        self.assertRegex(header, r"^v1;faces=1;changed=\d+\.\d;restored=1$")
        self.assertGreater(float(header.split("changed=")[1].split(";")[0]), 20)

    def test_untouched_neighbour_is_reported_as_untouched(self):
        images, header = gp.protect_other_faces(scene_image(), [redrawn(change_other=False)], CHOSEN, [OTHER])
        self.assertEqual(header, "v1;faces=1;changed=0.0;restored=0")
        self.assertEqual(images[0], images[0])

    def test_duplicate_detection_of_the_chosen_face_is_not_protected(self):
        duplicate = {"x": 310, "y": 318, "width": 100, "height": 126}
        images, header = gp.protect_other_faces(scene_image(), [redrawn()], CHOSEN, [duplicate])
        self.assertEqual(header, "v1;faces=0;listed=1")
        self.assertEqual(images[0], redrawn())

    def test_a_different_size_candidate_is_left_as_is(self):
        small = io.BytesIO()
        Image.new("RGB", (400, 400)).save(small, "PNG")
        images, header = gp.protect_other_faces(scene_image(), [small.getvalue()], CHOSEN, [OTHER])
        self.assertEqual(images[0], small.getvalue())
        self.assertTrue(header.endswith(";restored=0"))

    def test_box_cleaning_drops_bad_entries_without_raising(self):
        boxes = gp.clean_face_boxes([OTHER, {"x": "a"}, {"x": 1, "y": 1, "width": 3, "height": 3},
                                     {"x": 800, "y": 10, "width": 200, "height": 50}, None, OTHER], W, H)
        self.assertEqual(len(boxes), 2)
        self.assertEqual(gp.clean_face_boxes("nope", W, H), [])
        self.assertEqual(len(gp.clean_face_boxes([OTHER] * 20, W, H)), gp.PROTECT_MAX_FACES)
        self.assertEqual(gp.clean_face_boxes([OTHER], W, H, 0.5)[0]["width"], 50)


class GenerateAndVerifyProtectionTest(unittest.TestCase):
    def run_job(self, protect):
        config = gp.ProviderConfig("local", gp.LOCAL_MODEL, "")

        def measure_faces(centroid, paths):
            crop = gp.head_search_box(W, H, CHOSEN)
            return [0.5] * len(paths), [face_box(crop, CHOSEN, 1.0)] * len(paths)
        seen = []

        def score(centroid, paths):
            if paths[0].name == "scene-face.png":
                return [0.88]
            seen.extend(box_pixels(path.read_bytes(), OTHER) for path in paths)
            return [0.8] * len(paths)
        buffer = io.BytesIO()
        scene_image().save(buffer, "PNG")
        self.target = buffer.getvalue()
        request = {"target": self.target, "references": [png(64, 64, (1, 2, 3))] * 25,
                   "generative_references": [png(512, 682, (5, 5, 5))] * 4, "candidates": 1, "imageSize": "2K",
                   "faceBounds": CHOSEN, "targetSize": {"width": W, "height": H}}
        if protect is not None:
            request["protectFaces"] = protect
        with tempfile.TemporaryDirectory() as directory:
            result = gp.generate_and_verify(
                request, config=config, temp_dir=Path(directory),
                verify_references=lambda paths: {"centroid": [1.0], "photo_level_similarity": 0.89},
                score=score, local_call=lambda *_a, **_k: [redrawn()], measure_faces=measure_faces)
        return result, seen

    def test_candidates_are_restored_before_they_are_measured_and_delivered(self):
        result, seen = self.run_job([OTHER])
        scene_jpeg, _ = gp.encode_jpeg(self.target, gp.MAX_SCENE_EDGE)   # the engine's own scene
        with Image.open(io.BytesIO(scene_jpeg)) as opened:
            original = np.asarray(opened.convert("RGB"))[OTHER["y"]:OTHER["y"] + OTHER["height"],
                                                          OTHER["x"]:OTHER["x"] + OTHER["width"]]
        self.assertTrue((box_pixels(result.image, OTHER) == original).all())
        self.assertTrue((seen[0] == original).all(), "identity is measured on the delivered pixels")
        self.assertRegex(result.headers["X-Retake-Redraw-Protected-Faces"], r"^v1;faces=1;changed=\d+\.\d;restored=1$")

    def test_without_other_faces_nothing_changes(self):
        result, _ = self.run_job(None)
        self.assertEqual(result.headers["X-Retake-Redraw-Protected-Faces"], "")
        self.assertFalse((box_pixels(result.image, OTHER) == np.asarray(scene_image())[330:455, 440:540]).all())
        empty, _ = self.run_job([])
        self.assertEqual(empty.headers["X-Retake-Redraw-Protected-Faces"], "v1;faces=0;listed=0")


class ServerWiringTest(unittest.TestCase):
    def test_header_is_exposed_remembered_and_the_revision_moved(self):
        source = Path(server.__file__).read_text(encoding="utf-8")
        self.assertIn("X-Retake-Redraw-Protected-Faces", source.split("Access-Control-Expose-Headers")[1][:6000])
        self.assertEqual(server.REDRAW_EVIDENCE_HEADERS["X-Retake-Redraw-Protected-Faces"], "protected_faces")
        self.assertRegex(server.QUALITY_PIPELINE_REVISION, r"^portrait-quality-20261216-r(6[2-9]|[7-9]\d|[1-9]\d{2,})$")


if __name__ == "__main__":
    unittest.main()
