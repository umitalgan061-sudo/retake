"""R53: photo profile measurements move the right way; the plan respects
availability and never fails a job. Synthetic images only: these test the
meters, they are not quality measurements of real photos."""
from __future__ import annotations

import unittest

import cv2
import numpy as np

from tools import image_intelligence as ii

BOUNDS = {"x": 64.0, "y": 64.0, "width": 256.0, "height": 256.0}


def textured(seed=1, size=384):
    rng = np.random.default_rng(seed)
    base = rng.integers(60, 200, (size // 8, size // 8, 3), dtype=np.uint8)
    image = cv2.resize(base, (size, size), interpolation=cv2.INTER_CUBIC)
    detail = rng.normal(0, 18, (size, size, 1))
    return np.clip(image.astype(np.float64) + detail, 0, 255).astype(np.uint8)


def mesh(yaw_offset=0.0, eyes_open=True, mouth_open=False, scale=1.0):
    points = np.zeros((478, 2), dtype=np.float64) + 200
    def put(index, x, y):
        points[index] = (200 + x * scale, 200 + y * scale)
    put(ii.LEFT_EYE_OUTER, -60, 0); put(ii.LEFT_EYE_INNER, -20, 0)
    put(ii.RIGHT_EYE_INNER, 20, 0); put(ii.RIGHT_EYE_OUTER, 60, 0)
    gap = 7 if eyes_open else 0.5
    put(ii.LEFT_EYE_TOP, -40, -gap); put(ii.LEFT_EYE_BOTTOM, -40, gap)
    put(ii.RIGHT_EYE_TOP, 40, -gap); put(ii.RIGHT_EYE_BOTTOM, 40, gap)
    put(ii.NOSE_TIP, yaw_offset, 50)
    put(ii.CHIN, 0, 120)
    put(ii.MOUTH_LEFT, -30, 85); put(ii.MOUTH_RIGHT, 30, 85)
    lip = 24 if mouth_open else 1
    put(ii.LIP_TOP, 0, 85 - lip / 2); put(ii.LIP_BOTTOM, 0, 85 + lip / 2)
    return points.tolist()


class MeterDirectionTest(unittest.TestCase):
    def test_blur_lowers_sharpness(self):
        image = textured()
        sharp = ii.sharpness(ii._gray(image))
        soft = ii.sharpness(ii._gray(cv2.GaussianBlur(image, (0, 0), 3)))
        self.assertGreater(sharp, 3 * soft)

    def test_noise_estimate_tracks_added_noise(self):
        flat = np.full((256, 256), 128, np.float32)
        rng = np.random.default_rng(3)
        for sigma in (4.0, 10.0):
            estimate = ii.noise_sigma(flat + rng.normal(0, sigma, flat.shape).astype(np.float32))
            self.assertAlmostEqual(estimate, sigma, delta=sigma * 0.35)

    def test_heavy_jpeg_shows_blocks(self):
        image = cv2.GaussianBlur(textured(), (0, 0), 1.5)
        def encoded(quality):
            ok, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
            return ii._gray(cv2.imdecode(data, cv2.IMREAD_COLOR))
        self.assertGreater(ii.jpeg_blockiness(encoded(8)), ii.jpeg_blockiness(encoded(95)) + 0.2)

    def test_directional_blur_is_coherent(self):
        gray = ii._gray(textured())
        kernel = np.zeros((1, 25), np.float32); kernel[0, :] = 1 / 25
        moved = cv2.filter2D(gray, -1, kernel)
        self.assertGreater(ii.motion_blur(moved)["coherence"], 0.6)
        self.assertLess(ii.motion_blur(gray)["coherence"], 0.3)

    def test_colour_cast(self):
        image = textured()
        warm = np.clip(image * np.array([0.65, 0.9, 1.15]), 0, 255).astype(np.uint8)  # BGR: less blue
        cool = np.clip(image * np.array([1.2, 1.0, 0.7]), 0, 255).astype(np.uint8)
        self.assertEqual(ii.color_temperature(warm)["cast"], "warm")
        self.assertEqual(ii.color_temperature(cool)["cast"], "cool")
        self.assertLess(ii.color_temperature(warm)["kelvin"], ii.color_temperature(cool)["kelvin"])

    def test_light_direction(self):
        ramp = np.tile(np.linspace(60, 200, 256, dtype=np.float32), (256, 1))
        self.assertEqual(ii.light_direction(ramp)["key"], "right")
        self.assertEqual(ii.light_direction(ramp[:, ::-1])["key"], "left")
        self.assertEqual(ii.light_direction(np.full((256, 256), 120, np.float32))["key"], "frontal")

    def test_shallow_depth_of_field(self):
        image = cv2.GaussianBlur(textured(size=768), (0, 0), 6)
        image[256:512, 256:512] = textured(2)[64:320, 64:320]
        self.assertEqual(ii.depth_of_field(ii._gray(image), (256, 256, 512, 512))["focus"], "shallow")
        self.assertEqual(ii.depth_of_field(ii._gray(textured(size=768)), (256, 256, 512, 512))["focus"], "deep")
        # No background left around the face: not measured, never "deep".
        self.assertEqual(ii.depth_of_field(ii._gray(textured()), (64, 64, 320, 320))["focus"], "unknown")


class MeshGeometryTest(unittest.TestCase):
    def test_frontal_open_eyes_closed_mouth(self):
        geometry = ii.mesh_geometry(mesh())
        pose = geometry["pose"]["value"]
        self.assertEqual(pose["view"], "frontal")
        self.assertLess(abs(pose["yaw"]), 5)
        self.assertLess(abs(pose["roll"]), 1)
        self.assertEqual(geometry["eyes"]["value"]["state"], "open")
        self.assertEqual(geometry["mouth"]["value"]["state"], "closed")

    def test_turned_head_closed_eyes_open_mouth(self):
        geometry = ii.mesh_geometry(mesh(yaw_offset=45, eyes_open=False, mouth_open=True))
        self.assertGreater(geometry["pose"]["value"]["yaw"], 40)
        self.assertIn(geometry["pose"]["value"]["view"], ("strong-profile", "profile"))
        self.assertEqual(geometry["eyes"]["value"]["state"], "closed")
        self.assertEqual(geometry["mouth"]["value"]["state"], "open")

    def test_missing_mesh_is_unmeasured_not_good(self):
        geometry = ii.mesh_geometry(None)
        self.assertEqual({field["status"] for field in geometry.values()}, {"unmeasured"})


class ProfileAndPlanTest(unittest.TestCase):
    def test_profile_reports_unmeasured_detectors_honestly(self):
        profile = ii.photo_profile(textured(), BOUNDS, mesh())
        self.assertEqual(profile["status"], "ok")
        for name in ("gaze", "expression", "glasses", "occlusion", "hair_beard", "other_people"):
            self.assertEqual(profile[name]["status"], "unmeasured")
        self.assertEqual(profile["face_size"]["value"]["min_edge_px"], 256)

    def test_bad_inputs_never_raise(self):
        self.assertEqual(ii.photo_profile(None, BOUNDS)["status"], "unreadable")
        self.assertEqual(ii.photo_profile(textured(), {"x": 0})["status"], "no-face-box")
        self.assertEqual(ii.photo_profile(textured(), BOUNDS, [[float("nan"), 1]] * 478)["pose"]["status"], "unmeasured")
        headers = ii.analyze_target(b"not an image", BOUNDS)
        self.assertTrue(headers["X-Retake-Photo-Profile"].startswith("v1;status="))
        self.assertIn("mode=shadow", headers["X-Retake-Plan"])

    def test_plan_routes(self):
        clean = ii.photo_profile(cv2.resize(textured(), (1024, 1024)), {"x": 128, "y": 128, "width": 640, "height": 640}, mesh(scale=4))
        self.assertEqual(ii.processing_plan(clean)["route"], "high-quality-swap")
        tiny = ii.photo_profile(textured(), {"x": 10, "y": 10, "width": 40, "height": 40})
        self.assertEqual(ii.processing_plan(tiny)["route"], "minimal-fix")
        self.assertEqual(ii.processing_plan(tiny)["candidate_budget"], 1)
        turned = ii.photo_profile(textured(), BOUNDS, mesh(yaw_offset=45))
        plan = ii.processing_plan(turned, {"angle_bank": 0})
        self.assertEqual(plan["route"], "pose-aware-hybrid")
        self.assertTrue(any("angle bank" in reason for reason in plan["reasons"]))
        self.assertEqual(ii.processing_plan({"status": "unreadable"})["route"], "no-change")

    def test_missing_mesh_large_face_is_not_frontal_or_early_stop(self):
        image = cv2.resize(textured(), (768, 768))
        profile = ii.photo_profile(image, {"x": 100, "y": 100, "width": 508, "height": 508})
        self.assertEqual(profile["pose"]["status"], "unmeasured")
        plan = ii.processing_plan(profile, {"flux": True}, "max")
        self.assertEqual(plan["route"], "pose-aware-hybrid")
        self.assertGreaterEqual(plan["difficulty"]["score"], 0.5)
        self.assertFalse(plan["early_stop"])
        self.assertEqual(plan["mode"], "shadow")

    def test_harder_photos_get_more_candidates_and_unavailable_stages_are_off(self):
        easy = ii.photo_profile(textured(), BOUNDS, mesh())
        hard = ii.photo_profile(cv2.GaussianBlur(textured(), (0, 0), 4) // 4, BOUNDS, mesh(yaw_offset=30))
        self.assertGreater(ii.difficulty(hard)["score"], ii.difficulty(easy)["score"])
        self.assertGreater(ii.processing_plan(hard)["candidate_budget"], ii.processing_plan(easy)["candidate_budget"])
        plan = ii.processing_plan(easy, {"realism": False, "flux": False})
        self.assertFalse(plan["stages"]["realism"])
        self.assertFalse(plan["stages"]["flux_redraw"])
        self.assertTrue(ii.processing_plan(easy, {"realism": True, "flux": True})["stages"]["flux_redraw"])

    def test_headers_carry_only_numbers_and_fixed_words(self):
        ok, data = cv2.imencode(".png", textured())
        headers = ii.analyze_target(data.tobytes(), BOUNDS, mesh(), {"realism": True})
        profile, plan = headers["X-Retake-Photo-Profile"], headers["X-Retake-Plan"]
        self.assertTrue(profile.startswith("v1;status=ok;face=256;"))
        self.assertIn("pose=frontal:", profile)
        self.assertRegex(profile, r"^[a-z0-9;=:./,_-]+$")
        self.assertRegex(plan, r"^[a-z0-9;=:./,_-]+$")
        self.assertLessEqual(max(len(profile), len(plan)), 400)


if __name__ == "__main__":
    unittest.main()
