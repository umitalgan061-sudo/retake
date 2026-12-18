"""R48: the redraw-polish identity pass.

14 Dec padel report (r47): Otomatik redrew the small, turned head, R46 kept the
second candidate (head scale 1.114) and the Standard identity pass reached the
photo level (0.8948 / 0.8925). Two things in that pass did not pay:

* the local FLUX ran twice on its own redraw (texture alternatives and the
  guided portrait), 155 s, identity delta 0.00003, both rejected;
* the native skin/beard texture finish never ran (Max-only), so the face kept
  the swap's smoothed grain (naturalness grain 73).
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import facefusion_local_server as srv

try:
    import cv2
    import numpy as np
    from tools import photo_naturalness as pn
except ImportError:  # OpenCV/NumPy live in the FaceFusion environment.
    cv2 = np = pn = None

ROOT = Path(__file__).resolve().parents[1]
FLUX = srv.MANAGED_FLUX


def headers(similarity, realism=False):
    return {
        "X-Retake-Similarity": f"{similarity:.4f}",
        "X-Retake-Similarity-Before": "0.7420",
        "X-Retake-Identity-Photo-Level": "0.8925",
        "X-Retake-Naturalness": "90.0",
        "X-Retake-Naturalness-Checks": "border=81,tone=100,grain=73,detail=98,light=100",
        "X-Retake-Fine-Quality": "0.95",
        "X-Retake-Realism": "on" if realism else "off",
        "X-Retake-Texture-Source": "average",
        "X-Retake-Compositing": "preblended",
        "X-Retake-Detail-Gate": "passed",
        "X-Retake-Input-Identity": "below-level",
    }


def request(**extra):
    metadata = {
        "variation": 0, "referenceWeights": [1] * 25,
        "faceBounds": {"x": 10, "y": 15, "width": 200, "height": 200},
        "qualityDepth": "standard", **extra,
    }
    return (b"redrawn photo", [b"reference"] * 25, ".png", [".png"] * 25,
            b"original appearance", ".png", metadata)


class RedrawPolishMetadataTest(unittest.TestCase):
    BASE = {"referenceWeights": [1] * 25, "faceBounds": {"x": 12, "y": 10, "width": 140, "height": 160}}

    def test_flag_is_optional_and_boolean(self):
        self.assertFalse(srv._validate_metadata(dict(self.BASE), 25)["redrawPolish"])
        self.assertTrue(srv._validate_metadata({**self.BASE, "redrawPolish": True}, 25)["redrawPolish"])
        for bad in ("yes", 1, None):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "Yeniden çizim pekiştirmesi"):
                srv._validate_metadata({**self.BASE, "redrawPolish": bad}, 25)

    def test_not_with_self_test(self):
        with self.assertRaisesRegex(ValueError, "Yeniden çizim pekiştirmesi"):
            srv._validate_metadata({**self.BASE, "redrawPolish": True, "selfTest": True, "exactReferenceIndex": 0}, 25)


class ManagedFluxFilterTest(unittest.TestCase):
    def test_only_the_local_worker_is_removed(self):
        editors = {FLUX: 0, "remote/editor": 8123}
        self.assertEqual(srv.without_managed_flux(editors), {"remote/editor": 8123})
        self.assertTrue(srv.redraw_flux_skipped(editors))
        # The same model served on a port is not the managed worker.
        self.assertFalse(srv.redraw_flux_skipped({FLUX: 8000}))
        self.assertFalse(srv.redraw_flux_skipped({}))
        self.assertFalse(srv.redraw_flux_skipped(None))
        self.assertEqual(srv.without_managed_flux(None), {})

    def test_skipped_flux_is_not_counted_as_an_edit(self):
        job = {"edits": 0, "useful": 0, "fruitless": 0}
        srv.note_flux_outcome(job, "redraw-polish")
        self.assertEqual(job, {"edits": 0, "useful": 0, "fruitless": 0})


class RedrawPolishSearchTest(unittest.TestCase):
    def run_search(self, metadata):
        seen_editors = []

        def fake_swap(*args):
            caches = args[5]
            caches["input_identity"].setdefault("status", "below-level")
            seen_editors.append(caches.get("nim_editors"))
            if caches.get("realism"):
                return b"realism", headers(0.8948, realism=True)
            return b"grid", headers(0.8900)

        caches = {"realism": {"python": Path("gpu")}, "nim_editors": {FLUX: 0}}
        with patch.object(srv, "process_swap", fake_swap):
            _, result = srv.run_ultra_search(
                Path("."), "1024x1024", False, request(**metadata), lambda *_a, **_k: None,
                caches=caches, min_duration_seconds=0)
        return result, seen_editors, caches

    def test_polish_of_a_redraw_never_reaches_the_local_flux(self):
        result, seen, caches = self.run_search({"redrawPolish": True})
        self.assertTrue(all(not editors or FLUX not in editors for editors in seen))
        self.assertEqual(result["X-Retake-FLUX-Status"], "redraw-polish")
        self.assertEqual(result["X-Retake-Redraw-Polish"], "on")
        self.assertEqual(result["X-Retake-FLUX-Time"], "launches:0,seconds:0")
        self.assertEqual(caches["nim_editors"], {FLUX: 0}, "the server's own editor table is not changed")

    def test_an_ordinary_swap_keeps_its_editors(self):
        result, seen, _ = self.run_search({})
        self.assertTrue(any(editors and FLUX in editors for editors in seen))
        self.assertEqual(result["X-Retake-Redraw-Polish"], "off")
        self.assertNotEqual(result["X-Retake-FLUX-Status"], "redraw-polish")


def _photo_face(seed=7, size=360):
    """A flat, lit 'skin' disc with phone-like grain on a textured surround."""
    rng = np.random.default_rng(seed)
    image = np.full((size, size, 3), (120, 140, 170), np.float32)
    image += rng.normal(0, 3.0, (size, size, 1))                 # surround grain
    yy, xx = np.mgrid[:size, :size]
    face = ((xx - 180) / 70.0) ** 2 + ((yy - 180) / 90.0) ** 2 <= 1
    skin = np.array((150, 170, 205), np.float32) + rng.normal(0, 1.6, (size, size, 1))
    image[face] = skin[face]
    return np.clip(image, 0, 255).astype(np.uint8), face


@unittest.skipIf(np is None, "OpenCV/NumPy live in the FaceFusion environment")
class GrainMatchCandidateTest(unittest.TestCase):
    BOUNDS = {"x": 110, "y": 90, "width": 140, "height": 180}

    def composite(self, keep):
        original, face = _photo_face()
        o = original.astype(np.float32)
        base = cv2.GaussianBlur(o, (0, 0), 1.0)
        swapped = np.clip(base + keep * (o - base) + 6, 0, 255).astype(np.uint8)
        visible = original.copy()
        visible[face] = swapped[face]
        return original, np.dstack([visible, face.astype(np.uint8) * 255])

    def grain(self, original, rgba):
        visible = np.where(rgba[:, :, 3:4] > 0, rgba[:, :, :3], original)
        region = (self.BOUNDS["x"], self.BOUNDS["y"], self.BOUNDS["width"], self.BOUNDS["height"])
        return pn.naturalness(visible, original, region=region)["checks"]["grain"]

    def test_a_smoothed_face_gets_its_grain_back(self):
        original, rgba = self.composite(0.55)
        before = self.grain(original, rgba)
        proposal = pn.grain_match_candidate(original, rgba, self.BOUNDS)
        self.assertIsNotNone(proposal)
        self.assertGreaterEqual(self.grain(original, proposal), before + 5)
        # Alpha (the delivered extent) and everything outside it are untouched.
        self.assertTrue(np.array_equal(proposal[:, :, 3], rgba[:, :, 3]))
        outside = rgba[:, :, 3] == 0
        self.assertTrue(np.array_equal(proposal[outside], rgba[outside]))
        # Fine grain only: no pixel moves by more than the clip (+1 for dithering).
        self.assertLessEqual(int(np.abs(proposal[:, :, :3].astype(int) - rgba[:, :, :3].astype(int)).max()), 7)

    def test_matching_grain_is_left_alone_and_reproducible(self):
        original, rgba = self.composite(1.0)
        self.assertIsNone(pn.grain_match_candidate(original, rgba, self.BOUNDS))
        original, rgba = self.composite(0.55)
        first = pn.grain_match_candidate(original, rgba, self.BOUNDS)
        self.assertTrue(np.array_equal(first, pn.grain_match_candidate(original, rgba, self.BOUNDS)))

    def test_bad_inputs_return_none(self):
        original, rgba = self.composite(0.55)
        self.assertIsNone(pn.grain_match_candidate(original, rgba[:, :, :3], self.BOUNDS))
        self.assertIsNone(pn.grain_match_candidate(None, rgba, self.BOUNDS))
        self.assertIsNone(pn.grain_match_candidate(original, rgba, {"x": 0, "y": 0, "width": 20, "height": 20}))
        self.assertIsNone(pn.grain_match_candidate(original, rgba, {"x": "a"}))


class FinishingGateTest(unittest.TestCase):
    """Native texture and tone finishes run on every depth's finalist pass."""

    def setUp(self):
        self.source = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")

    def test_texture_finish_is_not_max_only(self):
        self.assertIn("finalist_pass = bool(realism or nim_editors or portrait is not None or caches.get(\"visual_refinement\"))", self.source)
        self.assertRegex(self.source, r"texture_status = \{\"skin\": \"not-attempted\", \"lower\": \"not-attempted\"\}[\s\S]{0,700}if centroid and finalist_pass:")
        self.assertNotRegex(self.source, r'qualityDepth"\) == "max" and \(realism or nim_editors')

    def test_tone_finish_runs_on_finalists(self):
        # R123 kept the condition and moved it into tone_eligible (scene tone may skip it).
        self.assertIn('tone_eligible = bool(centroid and (metadata.get("qualityDepth") == "max" or finalist_pass)\n'
                      '                             and tone_before is not None and tone_before < 82)', self.source)
        self.assertIn("        if tone_eligible:\n", self.source)

    def test_grain_finish_runs_on_finalists_below_90(self):
        self.assertRegex(self.source, r'if centroid and finalist_pass and grain_before is not None:\s+if grain_before >= 90:\s+grain_status = "not-needed"')
        self.assertIn('measured_finish(base, pixels, "grain", grain_gain, 2.)', self.source)
        self.assertIn('"X-Retake-Grain-Match": grain_status,', self.source)

    def test_header_is_exposed_to_the_browser(self):
        exposed = re.search(r"X-Retake-Native-Lower-Face, X-Retake-Redraw-Polish, X-Retake-Grain-Match, ", self.source)
        self.assertIsNotNone(exposed)

    def test_revision(self):
        self.assertRegex(srv.QUALITY_PIPELINE_REVISION, r"^portrait-quality-\d{8}-r\d+$")


if __name__ == "__main__":
    unittest.main()
