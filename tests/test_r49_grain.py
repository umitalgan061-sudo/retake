"""R49: the grain finish reaches the level the check expects.

14 Dec padel report (r48): the grain finish ran on the Standard finalist but
was rejected as "visual-rejected" — which r48 also reported when the gain was
merely too small, so the real gate is unknown. The check reads the whole face
core, beard included, while only skin may change. R49 searches the skin gain
on the simulated check (r48 applied the whole-core ratio, at most 1.8x),
never smooths toward a generated redraw, and names the gate that stopped a
finish, with the wanted ratio, the skin gain and the best measured change.
"""
from __future__ import annotations

import unittest
from pathlib import Path

from tools import facefusion_local_server as srv

try:
    import cv2
    import numpy as np
    from tools import photo_naturalness as pn
except ImportError:  # OpenCV/NumPy live in the FaceFusion environment.
    cv2 = np = pn = None

ROOT = Path(__file__).resolve().parents[1]
BOUNDS = {"x": 110, "y": 90, "width": 140, "height": 180}


def bearded_photo(seed=11, size=360):
    """Smooth lit skin above, a strongly textured beard below, grainy surround."""
    rng = np.random.default_rng(seed)
    image = np.full((size, size, 3), (120, 140, 170), np.float32)
    image += rng.normal(0, 3.0, (size, size, 1))
    yy, xx = np.mgrid[:size, :size]
    face = ((xx - 180) / 70.0) ** 2 + ((yy - 180) / 90.0) ** 2 <= 1
    skin = np.array((150, 170, 205), np.float32) + rng.normal(0, 1.4, (size, size, 1))
    beard = np.array((60, 65, 75), np.float32) + rng.normal(0, 9.0, (size, size, 1))
    lower = face & (yy > 90 + 0.68 * 180)
    image[face] = skin[face]
    image[lower] = beard[lower]
    return np.clip(image, 0, 255).astype(np.uint8), face, lower


def swapped(keep, smooth_beard=False):
    """The 'swap': same face, its fine grain reduced to `keep` (skin only by default)."""
    original, face, lower = bearded_photo()
    o = original.astype(np.float32)
    base = cv2.GaussianBlur(o, (0, 0), 1.0)
    result = np.clip(base + keep * (o - base) + 6, 0, 255).astype(np.uint8)
    edited = face if smooth_beard else face & ~lower
    visible = original.copy()
    visible[edited] = result[edited]
    visible[face & lower & ~edited] = np.clip(o[face & lower & ~edited] + 6, 0, 255).astype(np.uint8)
    return original, np.dstack([visible, face.astype(np.uint8) * 255])


def grain(original, rgba):
    visible = np.where(rgba[:, :, 3:4] > 0, rgba[:, :, :3], original)
    region = (BOUNDS["x"], BOUNDS["y"], BOUNDS["width"], BOUNDS["height"])
    return pn.naturalness(visible, original, region=region)["checks"]["grain"]


@unittest.skipIf(np is None, "OpenCV/NumPy live in the FaceFusion environment")
class CalibratedGrainTest(unittest.TestCase):
    def test_bearded_face_reaches_the_expected_grain(self):
        original, rgba = swapped(0.55)
        before = grain(original, rgba)
        report = {}
        proposal = pn.grain_match_candidate(original, rgba, BOUNDS, allow_smoothing=False, report=report)
        self.assertIsNotNone(proposal)
        after = grain(original, proposal)
        self.assertGreaterEqual(after, before + 10, (before, after, report))
        self.assertGreater(report["skin"], 1.0)
        self.assertLessEqual(report["skin"], pn.GRAIN_MATCH_MAX_GAIN)
        self.assertGreater(report["want"], 1.0)
        # The beard (below the mouth line) is never rescaled.
        rows = np.arange(rgba.shape[0])[:, None]
        below = (rows > BOUNDS["y"] + 0.66 * BOUNDS["height"]) & np.ones(rgba.shape[:2], bool)
        self.assertTrue(np.array_equal(proposal[below], rgba[below]))

    def test_never_smooths_toward_a_generated_target(self):
        original, rgba = swapped(1.6)          # the face is grainier than the target
        report = {}
        self.assertIsNone(pn.grain_match_candidate(original, rgba, BOUNDS, allow_smoothing=False, report=report))
        self.assertLess(report["want"], 1.0)
        smoothed = pn.grain_match_candidate(original, rgba, BOUNDS, allow_smoothing=True)
        self.assertIsNotNone(smoothed, "an ordinary swap may still be brought down to the photo's grain")


class GrainReportTest(unittest.TestCase):
    def test_detail_header_is_fixed_format(self):
        self.assertEqual(srv.format_grain_detail({"want": 1.234, "skin": 1.58}, [1.24, 6.04, -2]),
                         "want=1.23;skin=1.58;best=+6.0")
        self.assertEqual(srv.format_grain_detail({"want": float("nan"), "skin": "x"}, []), "")
        self.assertEqual(srv.format_grain_detail(None, None), "")
        self.assertEqual(srv.format_grain_detail({"want": 1.1}, [-0.4]), "want=1.10;best=-0.4")

    def test_finish_statuses_name_the_gate(self):
        source = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertIn('reasons.add("detail-rejected")', source)
        self.assertIn('reasons.add("visual-rejected")', source)
        self.assertIn('reasons.add("gain-insufficient")', source)
        self.assertIn('keep_texture = metadata.get("redrawPolish") is True', source)
        self.assertIn("allow_smoothing=not keep_texture", source)
        self.assertIn("X-Retake-Grain-Match, X-Retake-Grain-Detail, ", source)

    def test_revision(self):
        self.assertRegex(srv.QUALITY_PIPELINE_REVISION, r"^portrait-quality-\d{8}-r\d+$")


if __name__ == "__main__":
    unittest.main()
