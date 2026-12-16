"""R50: a rerun of the same photo draws new candidates; a redraw's polish
keeps a face that is grainier than the drawing and says so.

14 Dec padel reports (r47, r48, r49): three runs of the same photo returned
the identical picture — the local redraw used fixed seeds, and everything
after it is deterministic. r49's six seeds were the old four plus two. The
r49 grain finish measured want=0.82: the swapped face was GRAINIER than the
FLUX drawing it is compared with, so it was (rightly) not smoothed, but the
report called that "difference too small".
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools import facefusion_local_server as srv
from tools import generative_portrait as gp
from tests.test_r41_generative import generate_form
from tests.test_r42_local_regenerate import jpeg, png

ROOT = Path(__file__).resolve().parents[1]


class RedrawSeedsTest(unittest.TestCase):
    def test_first_attempt_keeps_the_old_seeds(self):
        self.assertEqual(gp.redraw_seeds(4), [1009 + 7919 * i for i in range(4)])
        self.assertEqual(gp.redraw_seeds(6, 0)[:4], gp.redraw_seeds(4))

    def test_every_attempt_draws_unused_seeds(self):
        seen = set()
        for attempt in range(5):
            seeds = gp.redraw_seeds(gp.MAX_CANDIDATES, attempt)
            self.assertEqual(len(seeds), gp.MAX_CANDIDATES)
            self.assertFalse(seen & set(seeds), attempt)
            seen |= set(seeds)

    def test_local_payload_uses_the_attempt(self):
        sent = {}

        def request(payload, timeout):
            sent["seeds"] = payload["seeds"]
            return {"data": [{"b64_json": __import__("base64").b64encode(png(256, 320, (9, 9, 9))).decode()}
                             for _ in payload["seeds"]]}
        gp.generate_local(jpeg(400, 600), [png(64, 64, (1, 1, 1))] * 2, {"x": 150, "y": 200, "width": 80, "height": 100},
                          3, "P", request=request, limit=2, attempt=2)
        self.assertEqual(sent["seeds"], gp.redraw_seeds(3, 2))

    def test_generate_and_verify_passes_the_attempt_and_reports_it(self):
        calls = {}

        def local_call(scene, refs, bounds, count, prompt, attempt=0):
            calls["attempt"] = attempt
            return [png(848, 1247, (10 * i, 20, 30)) for i in range(count)]
        config = gp.ProviderConfig("local", gp.LOCAL_MODEL, "")
        request = {"target": jpeg(848, 1247), "references": [png(64, 64, (1, 2, 3))] * 25,
                   "generative_references": [png(512, 682, (5, 5, 5))] * 4, "candidates": 2, "imageSize": "2K",
                   "instruction": "", "faceBounds": {"x": 305, "y": 312, "width": 110, "height": 137},
                   "targetSize": {"width": 848, "height": 1247}, "attempt": 3}
        with tempfile.TemporaryDirectory() as directory:
            result = gp.generate_and_verify(request, config=config, temp_dir=Path(directory),
                                            verify_references=lambda paths: {"centroid": [1.0]},
                                            score=lambda centroid, paths: [0.8] * len(paths), local_call=local_call)
        self.assertEqual(calls["attempt"], 3)
        self.assertEqual(result.headers["X-Retake-Generative-Attempt"], "3")

    def test_an_old_fake_without_attempt_still_works_on_the_first_attempt(self):
        def local_call(scene, refs, bounds, count, prompt):
            return [png(848, 1247, (1, 2, 3)) for _ in range(count)]
        config = gp.ProviderConfig("local", gp.LOCAL_MODEL, "")
        request = {"target": jpeg(848, 1247), "references": [png(64, 64, (1, 2, 3))] * 25,
                   "generative_references": [png(512, 682, (5, 5, 5))] * 4, "candidates": 1, "imageSize": "2K",
                   "instruction": "", "faceBounds": {"x": 305, "y": 312, "width": 110, "height": 137},
                   "targetSize": {"width": 848, "height": 1247}}
        with tempfile.TemporaryDirectory() as directory:
            result = gp.generate_and_verify(request, config=config, temp_dir=Path(directory),
                                            verify_references=lambda paths: {"centroid": [1.0]},
                                            score=lambda centroid, paths: [0.8] * len(paths), local_call=local_call)
        self.assertEqual(result.headers["X-Retake-Generative-Attempt"], "0")


class AttemptParsingTest(unittest.TestCase):
    def test_attempt_is_optional_and_bounded(self):
        body, content_type = generate_form()
        self.assertEqual(srv.parse_generative_multipart(content_type, body)["attempt"], 0)
        body, content_type = generate_form(metadata={"attempt": 7})
        self.assertEqual(srv.parse_generative_multipart(content_type, body)["attempt"], 7)
        for bad in (-1, 1000, 1.5, True, "2"):
            body, content_type = generate_form(metadata={"attempt": bad})
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "Deneme sırası"):
                srv.parse_generative_multipart(content_type, body)


class KeptTextureTest(unittest.TestCase):
    def test_a_grainier_face_is_kept_and_named(self):
        source = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertIn('grain_status = "kept-texture"', source)
        self.assertIn('if pixels is None and keep_texture and isinstance(grain_report.get("want"), float) and grain_report["want"] < 1:',
                      source)
        self.assertIn("X-Retake-Generative-Region, X-Retake-Generative-Attempt", source)

    def test_revision(self):
        self.assertRegex(srv.QUALITY_PIPELINE_REVISION, r"^portrait-quality-\d{8}-r\d+$")


if __name__ == "__main__":
    unittest.main()
