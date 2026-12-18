"""R125: per-target reference quality and dynamic reference weights."""
import re
import unittest
from pathlib import Path

import numpy as np

from tools import reference_quality as rq

ROOT = Path(__file__).resolve().parents[1]


def sharp_face(luma=128, seed=0, size=200):
    rng = np.random.default_rng(seed)
    image = np.clip(rng.normal(luma, 40, (size, size)), 0, 255).astype(np.uint8)
    return np.dstack([image] * 3)


def blurred(image):
    import cv2
    return cv2.GaussianBlur(image, (0, 0), 6)


class MeasureTest(unittest.TestCase):
    def test_blur_lowers_sharpness_and_luma_is_measured(self):
        crisp = rq.measure_image(sharp_face())
        soft = rq.measure_image(blurred(sharp_face()))
        self.assertGreater(crisp["sharpness"], soft["sharpness"] * 5)
        self.assertAlmostEqual(crisp["luma"], 128, delta=8)

    def test_tiny_or_missing_images_are_unmeasured(self):
        self.assertIsNone(rq.measure_image(None))
        self.assertIsNone(rq.measure_image(np.zeros((10, 10, 3), np.uint8)))
        self.assertEqual(rq.measure_paths(["/nonexistent/ref.jpg"]), [None])

    def test_face_luma_reads_only_the_face_box(self):
        image = np.zeros((300, 300, 3), np.uint8)
        image[100:200, 100:200] = 180
        self.assertAlmostEqual(rq.measure_face_luma(image, {"x": 100, "y": 100, "width": 100, "height": 100}), 180, delta=1)
        self.assertIsNone(rq.measure_face_luma(image, {"x": 100}))


class WeightsTest(unittest.TestCase):
    def quality(self, n=10):
        return [rq.measure_image(sharp_face(seed=i)) for i in range(n)]

    def test_blurry_photo_drops_to_one_and_outlier_is_never_raised(self):
        quality = self.quality()
        quality[2] = rq.measure_image(blurred(sharp_face(seed=2)))
        weights = [2] * 10
        proposed, labels = rq.dynamic_weights(weights, quality, outliers=[5], pose_distances=[.1] * 10,
                                              medians=[.7] * 10, target_luma=128)
        self.assertEqual(proposed[2], 1)
        self.assertIn("blurry", labels[2])
        self.assertEqual(proposed[5], 1)
        self.assertTrue(all(1 <= w <= 3 for w in proposed))

    def test_close_pose_sharp_agreeing_photo_gains_one_step(self):
        quality = self.quality()
        poses = [.4] * 10
        poses[3] = .1
        medians = [.6] * 10
        medians[3] = .8
        proposed, labels = rq.dynamic_weights([2] * 10, quality, pose_distances=poses, medians=medians, target_luma=128)
        self.assertEqual(proposed[3], 3)
        self.assertIn("close-sharp", labels[3])
        self.assertEqual(proposed[0], 2)

    def test_differently_lit_photo_loses_one_step(self):
        quality = self.quality()
        quality[4] = rq.measure_image(sharp_face(luma=230, seed=4))
        proposed, labels = rq.dynamic_weights([3] * 10, quality, target_luma=110)
        self.assertEqual(proposed[4], 2)
        self.assertTrue({"light-far"} <= labels[4])

    def test_too_few_measurements_change_nothing(self):
        quality = [None] * 8 + self.quality(2)
        proposed, labels = rq.dynamic_weights([2] * 10, quality, target_luma=128)
        self.assertEqual(proposed, [2] * 10)
        self.assertEqual(rq.reference_quality_header(quality, labels, [2] * 10, proposed, enabled=False, target_luma=128),
                         "v1;status=unmeasured;measured=2")

    def test_header_and_flag(self):
        quality = self.quality()
        quality[1] = rq.measure_image(blurred(sharp_face(seed=1)))
        proposed, labels = rq.dynamic_weights([2] * 10, quality, target_luma=None)
        header = rq.reference_quality_header(quality, labels, [2] * 10, proposed, enabled=False, target_luma=None)
        self.assertRegex(header, r"^v1;mode=shadow;n=10;measured=10;blurry=1;.*light_far=na;.*changed=1;weight=20>19$")
        self.assertFalse(rq.reference_weights_enabled({}))
        self.assertTrue(rq.reference_weights_enabled({"RETAKE_REFERENCE_WEIGHTS": "1"}))


class IntegrationTest(unittest.TestCase):
    def test_server_wiring(self):
        src = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertIn("reference_quality = reference_quality_header(", src)
        self.assertIn("if weights_enabled and len(proposed) == len(weights):", src)
        self.assertIn('"X-Retake-Reference-Quality": reference_quality[:160],', src)
        self.assertIn("X-Retake-Identity-Method, X-Retake-Reference-Quality, ", src)
        self.assertIn('"reference_weights": os.environ.get("RETAKE_REFERENCE_WEIGHTS") == "1",', src)
        self.assertIn("except Exception as error:  # a measurement failure never blocks the job\n            print(f\"Referans kalite", src)
        # The measurement runs before the pools are planned.
        self.assertLess(src.index("reference_quality = reference_quality_header("), src.index("source_plans = plan_identity_source_sets("))
        self.assertRegex(src, r'QUALITY_PIPELINE_REVISION = "portrait-quality-2026\d{4}-r1(2[6-9]|[3-9]\d)"')
        workflow = (ROOT / ".github" / "workflows" / "web-quality.yml").read_text(encoding="utf-8")
        self.assertIn("tools/reference_quality.py", workflow)


if __name__ == "__main__":
    unittest.main()
