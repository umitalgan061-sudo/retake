"""R55: the engine measures every local redraw candidate's head size itself.

16 Dec close-up selfie: the browser's redraw scales were 2.31,na,na,na,na,na
and an unmeasured candidate was polished into a giant head. R54 fixed the
browser; an older site version would still polish such a head. The engine
now measures each candidate with the same YOLO detector that scores identity
and passes on only heads within 0.85-1.15x of the photo's own face.
"""
import base64
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from tools import generative_portrait as gp
from tools import facefusion_local_server as server
from tools import identity_scorer as scorer_module
from tools import facefusion_identity_worker as worker

PHOTO = (1320, 1868)
SELFIE = {"x": 440, "y": 760, "width": 360, "height": 403}


def png(width, height, colour):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), colour).save(buffer, "PNG")
    return buffer.getvalue()


def jpeg(width, height):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (90, 110, 130)).save(buffer, "JPEG")
    return buffer.getvalue()


def face_box(crop, bounds, scale, shift=(0.0, 0.0)):
    """A detector box in crop pixels for a face `scale` x the photo's face."""
    cx = bounds["x"] + bounds["width"] / 2 - crop[0] + shift[0]
    cy = bounds["y"] + bounds["height"] / 2 - crop[1] + shift[1]
    w, h = bounds["width"] * 0.9 * scale, bounds["height"] * 0.95 * scale
    return [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2]


class HeadScaleTest(unittest.TestCase):
    def setUp(self):
        self.crop = gp.head_search_box(*PHOTO, SELFIE)

    def test_search_box_is_inside_the_photo(self):
        left, top, right, bottom = self.crop
        self.assertTrue(0 <= left < right <= PHOTO[0] and 0 <= top < bottom <= PHOTO[1])
        self.assertIsNone(gp.head_search_box(*PHOTO, {"x": 1, "y": 1, "width": 0, "height": 5}))
        self.assertIsNone(gp.head_search_box(*PHOTO, {"x": 1}))

    def test_selfie_scales_are_measured_against_the_photo_face(self):
        source = face_box(self.crop, SELFIE, 1.0)
        found = [face_box(self.crop, SELFIE, 2.31), face_box(self.crop, SELFIE, 1.04), None,
                 face_box(self.crop, SELFIE, 1.0, shift=(500, 0))]          # someone else's face
        status, scales = gp.head_scales(source, found, SELFIE, self.crop)
        self.assertEqual(status, "measured")
        self.assertEqual(scales, [2.31, 1.04, None, None])
        keep, counts = gp.head_gate(status, scales)
        self.assertEqual(keep, [1])
        self.assertEqual(counts, {"passed": 1, "rejected": 1, "unmeasured": 2})
        self.assertEqual(gp.format_head_scales(scales), "2.31,1.04,na,na")

    def test_an_unmeasured_photo_face_judges_nothing(self):
        for source in (None, face_box(self.crop, SELFIE, 1.0, shift=(400, 400))):
            status, scales = gp.head_scales(source, [face_box(self.crop, SELFIE, 2.3)], SELFIE, self.crop)
            self.assertEqual((status, scales), ("unmeasured:photo-face", [None]))
            self.assertEqual(gp.head_gate(status, scales), ([0], {"unmeasured": 1}))

    def test_limits_match_the_browser(self):
        text = (Path(__file__).resolve().parent.parent / "src" / "generative.js").read_text(encoding="utf-8")
        self.assertIn(f"REDRAW_HEAD_SCALE = Object.freeze({{ min: {gp.REDRAW_HEAD_SCALE[0]}, max: {gp.REDRAW_HEAD_SCALE[1]} }})", text)
        self.assertIn(str(gp.HEAD_SEARCH_FACTOR), text)


class GenerateAndVerifyGateTest(unittest.TestCase):
    def run_job(self, scales, measure=True, answer_override=None):
        config = gp.ProviderConfig("local", gp.LOCAL_MODEL, "")
        width, height = 848, 1247
        bounds = {"x": 305, "y": 312, "width": 110, "height": 137}
        count = len(scales)

        def local_call(scene, refs, face, n, prompt):
            return [png(width, height, (10 * i, 20, 30)) for i in range(n)]

        def score(centroid, paths):
            if paths[0].name == "scene-face.png":
                return [0.88]
            return [0.80 + 0.01 * index for index in range(len(paths))]   # last candidate ranks first

        seen = {}

        def measure_faces(centroid, paths):
            seen.setdefault("names", [path.name for path in paths])   # the gate's call (R58 adds a shadow call)
            if answer_override is not None:
                return answer_override
            crop = gp.head_search_box(width, height, bounds)
            ranked = list(reversed(scales))
            boxes = [face_box(crop, bounds, 1.0)] + [None if s is None else face_box(crop, bounds, s) for s in ranked]
            return [0.5] * len(paths), boxes

        request = {"target": jpeg(width, height), "references": [png(64, 64, (1, 2, 3))] * 25,
                   "generative_references": [png(512, 682, (5, 5, 5))] * 4, "candidates": count, "imageSize": "2K",
                   "faceBounds": bounds, "targetSize": {"width": width, "height": height}}
        with tempfile.TemporaryDirectory() as directory:
            result = gp.generate_and_verify(
                request, config=config, temp_dir=Path(directory),
                verify_references=lambda paths: {"centroid": [1.0], "photo_level_similarity": 0.8925},
                score=score, local_call=local_call, measure_faces=measure_faces if measure else None)
        return result, seen

    def test_oversized_and_unmeasured_heads_are_not_delivered(self):
        # Generated order 1..4; identity ranks 4,3,2,1. Candidate 4 is the giant head.
        result, seen = self.run_job([1.02, None, 1.10, 2.31])
        self.assertEqual(seen["names"][0], "head-photo.png")
        self.assertEqual(len(seen["names"]), 5)
        headers = result.headers
        self.assertEqual(headers["X-Retake-Redraw-Engine-Scales"], "2.31,1.10,na,1.02")
        self.assertEqual(headers["X-Retake-Redraw-Engine-Gate"], "measured;passed:2,rejected:1,unmeasured:1")
        self.assertEqual(headers["X-Retake-Generative-Delivered"], "2")
        self.assertEqual(headers["X-Retake-Similarity"], "0.8200", "the best identity among the heads at photo scale")
        self.assertEqual(headers["X-Retake-Generative-Scores"], "0.8200,0.8000")
        self.assertEqual(len(result.candidates), 2)

    def test_every_head_wrong_is_an_error_so_the_screen_keeps_its_result(self):
        with self.assertRaises(gp.GenerativeError) as raised:
            self.run_job([2.31, None])
        self.assertEqual(raised.exception.kind, "head-size")
        self.assertIn("head-size", server.LOCAL_GENERATIVE_ERROR_TEXT)

    def test_without_a_measure_nothing_is_judged(self):
        result, _ = self.run_job([2.31, 1.0], measure=False)
        self.assertEqual(result.headers["X-Retake-Redraw-Engine-Gate"], "unmeasured:no-measure;unmeasured:2")
        self.assertEqual(result.headers["X-Retake-Generative-Delivered"], "2")
        # A malformed answer (boxes missing) is unmeasured, not a verdict.
        result, _ = self.run_job([2.31, 1.0], answer_override=([0.5, 0.5, 0.5], [None]))
        self.assertEqual(result.headers["X-Retake-Redraw-Engine-Gate"], "unmeasured:no-measure;unmeasured:2")
        self.assertEqual(result.headers["X-Retake-Generative-Delivered"], "2")

    def test_a_broken_measure_does_not_fail_the_redraw(self):
        def explode(*_):
            raise RuntimeError("worker gone")
        config = gp.ProviderConfig("local", gp.LOCAL_MODEL, "")
        bounds = {"x": 305, "y": 312, "width": 110, "height": 137}
        request = {"target": jpeg(848, 1247), "references": [png(64, 64, (1, 2, 3))] * 25,
                   "generative_references": [png(512, 682, (5, 5, 5))] * 4, "candidates": 1, "imageSize": "2K",
                   "faceBounds": bounds, "targetSize": {"width": 848, "height": 1247}}
        with tempfile.TemporaryDirectory() as directory:
            result = gp.generate_and_verify(
                request, config=config, temp_dir=Path(directory),
                verify_references=lambda paths: {"centroid": [1.0], "photo_level_similarity": 0.8925},
                score=lambda c, paths: [0.88] if paths[0].name == "scene-face.png" else [0.8],
                local_call=lambda *a, **k: [png(848, 1247, (1, 2, 3))], measure_faces=explode)
        self.assertTrue(result.headers["X-Retake-Redraw-Engine-Gate"].startswith("unmeasured:no-measure"))

    def test_remote_providers_are_not_gated(self):
        called = []
        config = gp.ProviderConfig("gemini", "gemini-3.1-flash-image", "test-key-not-real")
        request = {"target": jpeg(848, 1247), "references": [png(64, 64, (1, 2, 3))] * 25,
                   "generative_references": [png(512, 682, (5, 5, 5))] * 3, "candidates": 1, "imageSize": "2K",
                   "faceBounds": {"x": 305, "y": 312, "width": 110, "height": 137},
                   "targetSize": {"width": 848, "height": 1247}}
        with tempfile.TemporaryDirectory() as directory:
            result = gp.generate_and_verify(
                request, config=config, temp_dir=Path(directory),
                verify_references=lambda paths: {"centroid": [1.0], "photo_level_similarity": 0.8925},
                score=lambda c, paths: [0.8] * len(paths), call=lambda *a: png(848, 1247, (1, 2, 3)),
                measure_faces=lambda *a: called.append(a))
        self.assertEqual(called, [])
        self.assertNotIn("X-Retake-Redraw-Engine-Gate", result.headers)


class OutputAspectTest(unittest.TestCase):
    def test_the_returned_aspect_is_reported(self):
        def request(payload, timeout):
            region = Image.open(io.BytesIO(base64.b64decode(payload["image"][0].split(",", 1)[1])))
            square = png(region.width, region.width, (20, 40, 60))      # a square answer to a tall request
            return {"data": [{"b64_json": base64.b64encode(square).decode()}]}
        report = {}
        gp.generate_local(jpeg(*PHOTO), [png(64, 64, (1, 1, 1))] * 2, SELFIE, 1, "P", request=request, limit=2,
                          report=report)
        self.assertGreater(report["output_aspect"], 0.2)
        self.assertEqual(gp.aspect_difference((800, 1000), (800, 1000)), 0.0)
        self.assertAlmostEqual(gp.aspect_difference((800, 1000), (816, 1008)), 0.0119, places=3)


class WorkerFacesTest(unittest.TestCase):
    def test_serve_returns_face_boxes_only_when_asked(self):
        def embed(models, path, box_out=None, points_out=None):
            if path.name == "noface.png":
                raise RuntimeError("yüz yok")
            if box_out is not None:
                box_out.append([10.0, 20.0, 110.0, 140.0])
            return [1.0] + [0.0] * 511
        stdin = io.StringIO("\n".join([
            json.dumps({"id": 1, "centroid": [1.0] + [0.0] * 511, "probes": ["a.png", "noface.png"], "faces": True}),
            json.dumps({"id": 2, "centroid": [1.0] + [0.0] * 511, "probes": ["a.png"]}),
        ]) + "\n")
        stdout = io.StringIO()
        with patch.object(worker, "embed_largest_face", embed):
            worker.serve(Path("."), models="MODELS", stdin=stdin, stdout=stdout)
        lines = [json.loads(line.split("=", 1)[1]) for line in stdout.getvalue().splitlines()[1:]]
        self.assertEqual(lines[0]["faces"], [[10.0, 20.0, 110.0, 140.0], None])
        self.assertEqual(lines[0]["similarities"], [1.0, None])
        self.assertNotIn("faces", lines[1])

    def test_box_validation(self):
        self.assertEqual(worker._box([1, 2, 3, 4]), [1.0, 2.0, 3.0, 4.0])
        self.assertIsNone(worker._box([3, 2, 1, 4]))
        self.assertIsNone(worker._box([1, 2, float("nan"), 4]))
        self.assertIsNone(worker._box(None))
        self.assertEqual(scorer_module.valid_box([1, 2, 3, 4]), [1.0, 2.0, 3.0, 4.0])
        for bad in ([1, 2, 3], [1, 2, "3", 4], [5, 2, 3, 4], "x", None, [1, 2, float("inf"), 4]):
            self.assertIsNone(scorer_module.valid_box(bad))


class ScorerFacesTest(unittest.TestCase):
    def test_score_with_faces_asks_for_boxes_and_old_workers_give_unmeasured(self):
        scorer = scorer_module.PersistentIdentityScorer(Path("."))
        sent = []

        def fake(centroid, paths, *, faces):
            sent.append(faces)
            return [0.5] * len(paths), [None] * len(paths)
        with patch.object(scorer, "_call", fake):
            self.assertEqual(scorer.score([1.0], [Path("a")]), [0.5])
            self.assertEqual(scorer.score_with_faces([1.0], [Path("a")]), ([0.5], [None]))
        self.assertEqual(sent, [False, True])

    def test_engine_measure_needs_the_persistent_scorer(self):
        with patch.object(server, "IDENTITY_SCORER", None):
            self.assertIsNone(server.measure_redraw_faces([1.0], [Path("a")]))

    def test_revision(self):
        self.assertRegex(server.QUALITY_PIPELINE_REVISION, r"^portrait-quality-20261216-r(5[5-9]|[6-9]\d|[1-9]\d{2,})$")


if __name__ == "__main__":
    unittest.main()
