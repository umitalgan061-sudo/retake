"""R126: report-only hair match between the input photo and the references."""
import re
import tempfile
import unittest
from pathlib import Path

import numpy as np

from tools import hair_match as hm

ROOT = Path(__file__).resolve().parents[1]
SKIN = (120, 150, 200)          # BGR, warm skin
BACKGROUND = (210, 200, 190)


def portrait(hair_bgr, size=320, box=(110, 120, 210, 250), bald=False):
    image = np.full((size, size, 3), BACKGROUND, np.uint8)
    x0, y0, x1, y1 = box
    # head: hair cap above and beside the face, then the face skin
    if not bald:
        image[y0 - 60:y0 + 70, x0 - 25:x1 + 25] = hair_bgr
    image[y0 + 8:y1, x0:x1] = SKIN
    if bald:
        image[y0 - 60:y0 + 8, x0 - 10:x1 + 10] = SKIN
    rng = np.random.default_rng(len(str(hair_bgr)))
    noise = rng.integers(-4, 5, image.shape, dtype=np.int16)
    return np.clip(image.astype(np.int16) + noise, 0, 255).astype(np.uint8), [float(v) for v in box]


class MeasureTests(unittest.TestCase):
    def test_dark_hair_is_darker_than_skin(self):
        image, box = portrait((30, 35, 45))
        stats = hm.measure_hair(image, box)
        self.assertIsNotNone(stats)
        self.assertLess(stats["rel_luma"], -20)
        self.assertGreater(stats["coverage"], .5)

    def test_bald_head_has_low_coverage(self):
        image, box = portrait((30, 35, 45), bald=True)
        stats = hm.measure_hair(image, box)
        self.assertIsNotNone(stats)
        self.assertLess(stats["coverage"], .5)

    def test_tiny_or_missing_face_is_unmeasured(self):
        image, _ = portrait((30, 35, 45))
        self.assertIsNone(hm.measure_hair(image, [10, 10, 20, 20]))
        self.assertIsNone(hm.measure_hair(image, None))
        self.assertIsNone(hm.measure_hair(None, [0, 0, 100, 100]))
        self.assertIsNone(hm.box_from_bounds({"x": 1, "y": 2, "width": 0, "height": 5}))
        self.assertEqual(hm.box_from_bounds({"x": 1, "y": 2, "width": 3, "height": 4}), [1, 2, 4, 6])


class CompareTests(unittest.TestCase):
    def refs(self, hair=(30, 35, 45), n=8):
        return [hm.measure_hair(*portrait(hair)) for _ in range(n)]

    def test_light_hair_on_target_differs_from_dark_references(self):
        target = hm.measure_hair(*portrait((150, 205, 230)))   # blonde
        result = hm.compare(target, self.refs())
        self.assertEqual(result["status"], "differs")
        self.assertIn("tone", result["reasons"])

    def test_same_hair_is_similar(self):
        target = hm.measure_hair(*portrait((32, 36, 44)))
        result = hm.compare(target, self.refs())
        self.assertEqual(result["status"], "similar")
        self.assertEqual(result["reasons"], [])

    def test_too_few_references_or_no_target_is_unmeasured(self):
        target = hm.measure_hair(*portrait((150, 205, 230)))
        self.assertEqual(hm.compare(target, self.refs(n=4))["status"], "unmeasured")
        self.assertEqual(hm.compare(None, self.refs())["status"], "unmeasured")
        self.assertEqual(hm.compare(target, [None] * 25)["status"], "unmeasured")

    def test_header_format(self):
        target = hm.measure_hair(*portrait((150, 205, 230)))
        header = hm.hair_match_header(hm.compare(target, self.refs()))
        self.assertRegex(header, r"^v1;status=differs;refs=8;reasons=[a-z+]+")
        self.assertLessEqual(len(header), 160)
        self.assertEqual(hm.hair_match_header({"status": "bogus"}), "v1;status=unmeasured;refs=0")

    def test_engine_entry_reads_files_and_needs_matching_boxes(self):
        with tempfile.TemporaryDirectory() as folder:
            import cv2
            paths, boxes = [], []
            for index in range(6):
                image, box = portrait((30, 35, 45))
                path = Path(folder) / f"r{index}.png"
                cv2.imwrite(str(path), image)
                paths.append(path)
                boxes.append(box)
            target, box = portrait((150, 205, 230))
            bounds = {"x": box[0], "y": box[1], "width": box[2] - box[0], "height": box[3] - box[1]}
            self.assertTrue(hm.measure_hair_match(target, bounds, paths, boxes).startswith("v1;status=differs;refs=6"))
            # cached identity report without boxes → unmeasured, never an error
            self.assertEqual(hm.measure_hair_match(target, bounds, paths, None), "v1;status=unmeasured;refs=0")


class WiringTests(unittest.TestCase):
    def test_engine_reports_header_and_exposes_it(self):
        server = (ROOT / "tools/facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertIn('"X-Retake-Hair-Match": hair_match[:160]', server)
        self.assertIn("X-Retake-Reference-Quality, X-Retake-Hair-Match, ", server)
        self.assertIn("from .hair_match import measure_hair_match", server)
        self.assertIn("from hair_match import measure_hair_match", server)
        # a measurement failure never blocks the job
        self.assertRegex(server, re.compile(r"Saç uyumu ölçümü atlandı"))

    def test_identity_worker_keeps_reference_boxes(self):
        worker = (ROOT / "tools/facefusion_identity_worker.py").read_text(encoding="utf-8")
        self.assertIn('report["reference_boxes"]', worker)
        self.assertIn("box_out=boxes", worker)

    def test_route_is_not_changed(self):
        generative = (ROOT / "src/generative.js").read_text(encoding="utf-8")
        self.assertNotIn("hair", generative.split("export function chooseEditRoute", 1)[1].split("\n}\n", 1)[0])


if __name__ == "__main__":
    unittest.main()
