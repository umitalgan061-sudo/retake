"""R40: inputs that already show the person.

Production Max report (r38 engine): the original face measured ArcFace 0.8809
against a photo level of 0.8925, so it already looked like the references as
much as their own photos do. 8 of 24 search rounds were rejected as
NoOpSwapError by the meaningful-change gate, and 38 minutes bought +0.0056.
"""
from __future__ import annotations

import http.client
import json
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from tools import facefusion_local_server as srv
from tools.facefusion_quality import edit_acceptable, measure_final_face_edit
from tools.ultra_mode import (
    INPUT_MATCHED_GAIN, INPUT_MATCHED_MIN_ROUNDS, input_identity_status, input_matched_identity_met,
    input_matched_mode, input_matched_realism_converged, input_matched_search_stop
)
from tools.ultra_step_budget import InJobPatience

try:
    import cv2
    import numpy as np
except ImportError:  # OpenCV/NumPy live in the FaceFusion environment.
    cv2 = None

CHECKS = "border=89,tone=100,grain=96,detail=97,light=100"


def headers(similarity, before=0.8809, level=0.8925, natural=92.0, checks=CHECKS, realism=False):
    return {
        "X-Retake-Similarity": f"{similarity:.4f}",
        "X-Retake-Similarity-Before": "" if before is None else f"{before:.4f}",
        "X-Retake-Identity-Photo-Level": "" if level is None else str(level),
        "X-Retake-Naturalness": f"{natural:.1f}",
        "X-Retake-Naturalness-Checks": checks,
        "X-Retake-Realism": "on" if realism else "off",
        "X-Retake-Texture-Source": "average",
        "X-Retake-Compositing": "preblended",
        "X-Retake-Detail-Gate": "soft-original",
    }


def request(depth="max", **extra):
    metadata = {
        "variation": 0, "referenceWeights": [1] * 25,
        "faceBounds": {"x": 10, "y": 15, "width": 200, "height": 200},
        "qualityDepth": depth, **extra,
    }
    return (b"original photo", [b"reference"] * 25, ".png", [".png"] * 25,
            b"original appearance", ".png", metadata)


class InputIdentityStatusTest(unittest.TestCase):
    def test_the_production_input_already_matches(self):
        # sufficiency = photo level - 0.02 = 0.8725 <= 0.8809
        self.assertEqual(input_identity_status(0.8809, 0.8925), "already-matching")
        self.assertEqual(input_identity_status(0.8725, 0.8925), "already-matching")
        self.assertEqual(input_identity_status(0.8724, 0.8925), "below-level")
        self.assertEqual(input_identity_status(0.0618, 0.8925), "below-level")

    def test_missing_or_invalid_measurements_never_match(self):
        for before, level in ((None, 0.89), (0.9, None), ("nan", 0.89), (float("inf"), 0.89),
                              (1.5, 0.89), (True, 0.89), (0.9, 0.2), (0.9, "x")):
            with self.subTest(before=before, level=level):
                self.assertEqual(input_identity_status(before, level), "unmeasured")

    def test_self_test_and_bank_photos_are_excluded(self):
        state = {"status": "already-matching"}
        self.assertTrue(input_matched_mode(state, {}))
        self.assertFalse(input_matched_mode(state, {"selfTest": True, "exactReferenceIndex": 3}))
        self.assertFalse(input_matched_mode(state, {"exactReferenceIndex": 0}))
        self.assertTrue(input_matched_mode(state, {"exactReferenceIndex": None}))
        self.assertFalse(input_matched_mode({"status": "below-level"}, {}))
        self.assertFalse(input_matched_mode(None, {}))


class InputMatchedStopRulesTest(unittest.TestCase):
    def test_search_stops_only_with_enough_stale_verified_rounds_and_no_identity_change(self):
        best = headers(0.8840)
        self.assertTrue(input_matched_search_stop(best, "max", INPUT_MATCHED_MIN_ROUNDS, 3))
        self.assertTrue(input_matched_search_stop(best, "deep", 9, 5))
        self.assertFalse(input_matched_search_stop(best, "standard", 9, 5), "standard keeps its contract")
        self.assertFalse(input_matched_search_stop(best, "max", INPUT_MATCHED_MIN_ROUNDS - 1, 5))
        self.assertFalse(input_matched_search_stop(best, "max", 9, 2))

    def test_a_real_gain_or_loss_keeps_searching(self):
        gain = headers(0.8809 + INPUT_MATCHED_GAIN + 0.001)
        loss = headers(0.8809 - INPUT_MATCHED_GAIN - 0.001)
        self.assertFalse(input_matched_search_stop(gain, "max", 9, 5))
        self.assertFalse(input_matched_search_stop(loss, "max", 9, 5))

    def test_an_unnatural_or_unmeasured_best_keeps_searching(self):
        self.assertFalse(input_matched_search_stop(headers(0.884, natural=80.0), "max", 9, 5))
        self.assertFalse(input_matched_search_stop(headers(0.884, checks="border=60,tone=99"), "max", 9, 5))
        self.assertFalse(input_matched_search_stop(headers(0.884, checks=""), "max", 9, 5))
        self.assertFalse(input_matched_search_stop(headers(0.884, before=None), "max", 9, 5))
        self.assertFalse(input_matched_search_stop({**headers(0.884), "X-Retake-Detail-Gate": "failed:eyes"}, "max", 9, 5))

    def test_realism_convergence_needs_three_attempts_two_stale_and_high_checks(self):
        best = headers(0.8865, natural=96.0, realism=True)
        self.assertTrue(input_matched_realism_converged(best, 0.8901, 3, 2))
        self.assertFalse(input_matched_realism_converged(best, 0.8901, 2, 2))
        self.assertFalse(input_matched_realism_converged(best, 0.8901, 3, 1))
        self.assertFalse(input_matched_realism_converged(best, 0.9100, 3, 2), "max peak guard")
        self.assertFalse(input_matched_realism_converged(headers(0.8865, natural=96.0), 0.8901, 3, 2), "realism off")
        low = headers(0.8865, natural=96.0, realism=True, checks="border=80,tone=100,grain=96,detail=97,light=100")
        self.assertFalse(input_matched_realism_converged(low, 0.8901, 3, 2))
        # Within noise of the original: converged; a real loss is still chased.
        near = headers(0.8790, natural=96.0, realism=True)
        self.assertTrue(input_matched_realism_converged(near, 0.8800, 3, 2))
        lost = headers(0.8790, before=0.8900, natural=96.0, realism=True)
        self.assertFalse(input_matched_realism_converged(lost, 0.8800, 3, 2), "0.011 below the original")

    def test_identity_met_within_noise_of_the_original(self):
        self.assertTrue(input_matched_identity_met(headers(0.8710)))
        self.assertFalse(input_matched_identity_met(headers(0.8700)))
        self.assertFalse(input_matched_identity_met(headers(0.8800, before=None)))
        self.assertFalse(input_matched_identity_met(None))


@unittest.skipIf(cv2 is None, "OpenCV/NumPy yüklü değil")
class SmallEditGateTest(unittest.TestCase):
    def measure(self, radius, delta):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            target = np.full((300, 240, 3), 128, np.uint8)
            output = target.astype(np.int16)
            yy, xx = np.mgrid[:300, :240]
            output[(xx - 120) ** 2 + (yy - 150) ** 2 <= radius ** 2] += delta
            cv2.imwrite(str(folder / "t.png"), target)
            cv2.imwrite(str(folder / "o.png"), np.clip(output, 0, 255).astype(np.uint8))
            return measure_final_face_edit(folder / "t.png", folder / "o.png",
                                           {"x": 20, "y": 25, "width": 200, "height": 250})

    def test_meaningful_small_and_unchanged_edits(self):
        large, small, none = self.measure(60, 20), self.measure(12, 20), self.measure(0, 0)
        self.assertTrue(large["meaningful"] and large["changed"])
        self.assertFalse(small["meaningful"])
        self.assertTrue(small["changed"])
        self.assertFalse(none["meaningful"] or none["changed"])
        self.assertTrue(edit_acceptable(large))
        self.assertFalse(edit_acceptable(small))
        self.assertTrue(edit_acceptable(small, input_matched=True))
        self.assertFalse(edit_acceptable(none, input_matched=True), "a true no-op is never delivered")
        self.assertFalse(edit_acceptable(None, True))


class NoOpReasonTest(unittest.TestCase):
    def test_reason_is_a_fixed_word(self):
        self.assertEqual(srv.NoOpSwapError("x").reason, "unchanged")
        self.assertEqual(srv.NoOpSwapError("x", reason="small-change").reason, "small-change")
        self.assertEqual(srv.NoOpSwapError("x", reason="C:/secret path").reason, "unchanged")
        self.assertEqual(str(srv.NoOpSwapError("mesaj", reason="small-change")), "mesaj")
        self.assertEqual(srv._swap_error(srv.NoOpSwapError("mesaj", reason="small-change")), (422, "mesaj"))


class FluxStatusTest(unittest.TestCase):
    def test_a_stopped_flux_is_never_reported_as_not_configured(self):
        self.assertEqual(srv.withheld_flux_status(True, False, False), "not-attempted")
        self.assertEqual(srv.withheld_flux_status(False, True, True), "budget-stopped")
        self.assertEqual(srv.withheld_flux_status(False, True, False), "not-attempted")
        self.assertEqual(srv.withheld_flux_status(False, False, False), "not-configured")

    def test_job_level_status(self):
        job = {"failure": "", "stop": "no-gain", "edits": 2}
        self.assertEqual(srv.final_flux_status("not-configured", job), "budget-stopped")
        self.assertEqual(srv.final_flux_status("quality-rejected", job), "quality-rejected")
        self.assertEqual(srv.final_flux_status("not-attempted", {"failure": "", "stop": "", "edits": 1}),
                         "finalist-not-selected")
        self.assertEqual(srv.final_flux_status("not-configured", {"failure": "", "stop": "", "edits": 0}),
                         "not-configured")
        self.assertEqual(srv.final_flux_status("not-attempted", {"failure": "timeout", "stop": "", "edits": 0}),
                         "worker-error")
        self.assertEqual(srv.final_flux_status("accepted", {"failure": "timeout"}), "accepted")

    def test_budget_stop_is_not_counted_as_an_edit(self):
        job = {"edits": 0, "useful": 0, "fruitless": 0}
        srv.note_flux_outcome(job, "budget-stopped")
        self.assertEqual(job["edits"], 0)


class RefinePatienceTest(unittest.TestCase):
    def test_two_near_misses_count_as_one_fruitless_step(self):
        patience = InJobPatience(4)
        for gained, near in ((False, False), (False, True), (False, True), (False, False), (False, True)):
            patience.record(gained, near_miss=near)
        self.assertEqual(patience.fruitless, 3)
        self.assertFalse(patience.exhausted)
        patience.record(False, near_miss=True)
        self.assertEqual(patience.fruitless, 4)
        self.assertTrue(patience.exhausted)

    def test_a_win_resets_both_counters(self):
        patience = InJobPatience(2)
        patience.record(False, near_miss=True)
        patience.record(False)
        patience.record(True)
        self.assertEqual((patience.stale, patience.near, patience.fruitless), (0, 0, 0))


class UltraInputMatchTest(unittest.TestCase):
    def run_search(self, status="already-matching", similarity=lambda variation: 0.8840, depth="max",
                   metadata=None, fail=lambda variation: None, realism=False):
        seen, phases = [], []

        def fake_swap(*args):
            variation = args[3][6]["variation"]
            caches = args[5]
            caches["input_identity"].setdefault("status", status)
            if caches.get("realism"):
                return b"realism", {**headers(0.8850, natural=96.0, realism=True), "X-Retake-Input-Identity": status}
            seen.append(variation)
            error = fail(variation)
            if error is not None:
                raise error
            return f"grid-{variation}".encode(), {**headers(similarity(variation)), "X-Retake-Input-Identity": status}

        with patch.object(srv, "process_swap", fake_swap):
            _, result = srv.run_ultra_search(
                Path("."), "1024x1024", False, request(depth, **(metadata or {})), lambda *_a, **_k: None,
                caches={"realism": {"python": Path("gpu")}} if realism else None,
                min_duration_seconds=0, on_phase=lambda kind, *_: phases.append(kind))
        return result, seen, phases

    def test_search_ends_after_six_verified_rounds_without_identity_change(self):
        result, seen, phases = self.run_search()
        self.assertEqual(result["X-Retake-Ultra-Attempted"], str(INPUT_MATCHED_MIN_ROUNDS))
        self.assertEqual(seen[:INPUT_MATCHED_MIN_ROUNDS], [0, 1, 2, 3, 4, 5])
        self.assertEqual(result["X-Retake-Ultra-Search-Stop"], "input-already-matching")
        self.assertEqual(result["X-Retake-Input-Identity"], "already-matching")
        self.assertEqual(phases.count("input-matched"), 1, "the waiting person is told once")

    def test_another_person_runs_the_whole_grid(self):
        result, seen, phases = self.run_search(status="below-level")
        self.assertEqual(result["X-Retake-Ultra-Attempted"], "24")
        self.assertEqual(result["X-Retake-Ultra-Search-Stop"], "grid-complete")
        self.assertNotIn("input-matched", phases)

    def test_self_test_keeps_the_full_benchmark(self):
        result, seen, phases = self.run_search(metadata={"selfTest": True, "exactReferenceIndex": 2})
        self.assertEqual(result["X-Retake-Ultra-Attempted"], "24")
        self.assertNotIn("input-matched", phases)

    def test_a_measurable_gain_keeps_searching(self):
        result, seen, _ = self.run_search(similarity=lambda variation: 0.8840 + 0.002 * variation)
        self.assertEqual(result["X-Retake-Ultra-Attempted"], "24", "every round raises the peak, so the search is never stale")
        self.assertNotEqual(result["X-Retake-Ultra-Search-Stop"], "input-already-matching")

    def test_standard_depth_keeps_its_contract(self):
        result, _, _ = self.run_search(depth="standard")
        self.assertNotEqual(result["X-Retake-Ultra-Search-Stop"], "input-already-matching")

    def test_small_change_rejections_are_named_in_the_unverified_header(self):
        def fail(variation):
            if variation in (4, 8):
                return srv.NoOpSwapError("küçük", reason="small-change")
            if variation == 6:
                return srv.NoOpSwapError("yok")
            return None
        result, _, _ = self.run_search(status="below-level", fail=fail)
        self.assertEqual(result["X-Retake-Ultra-Unverified"], "small-change:2,unchanged:1")

    def test_no_identity_extra_finalist_for_a_gap_within_noise(self):
        # Best 0.8790 vs original 0.8809: the generic rule would chase the
        # original with extra finalists; for a matched input it is noise.
        matched, _, _ = self.run_search(similarity=lambda variation: 0.8790)
        self.assertEqual(matched["X-Retake-Extra-Search-Stop"], "not-needed")
        other, _, _ = self.run_search(status="below-level", similarity=lambda variation: 0.8790)
        self.assertIn("identity", other["X-Retake-Extra-Search-Reasons"])

    def test_max_realism_stops_when_finalists_stop_helping(self):
        result, _, _ = self.run_search(realism=True)
        self.assertEqual(result["X-Retake-Ultra-Realism-Stop"], "input-matched-convergence")
        self.assertEqual(result["X-Retake-Ultra-Realism-Finalists"], "3")


class R40ReleaseTest(unittest.TestCase):
    def test_revision_epoch_and_exposed_headers(self):
        self.assertRegex(srv.QUALITY_PIPELINE_REVISION, r"^portrait-quality-\d{8}-r\d+$")
        self.assertEqual(srv.CALIBRATION_EPOCH, "portrait-quality-20261209-r34",
                         "R40 changes which candidates count, not what the learned order measures")
        source = Path(srv.__file__).read_text(encoding="utf-8")
        self.assertIn("X-Retake-Input-Identity, X-Retake-Finished-At", source)
        self.assertIn('"input_identity_awareness": True', source)


class JobNoteAndFinishTimeTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        facefusion_dir = Path(self.temp.name)
        (facefusion_dir / "facefusion.py").write_text("")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), srv.RetakeFaceFusionHandler)
        self.server.allowed_origins = {"https://retake06-ua.web.app"}
        self.server.facefusion_dir = facefusion_dir
        self.server.face_swapper_pixel_boost = "1024x1024"
        self.server.face_enhancer_enabled = False
        self.server.pairing_token = ""
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        srv.JOBS.clear()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.temp.cleanup()
        deadline = time.time() + 5
        while srv.INFERENCE_LOCK.locked() and time.time() < deadline:
            time.sleep(0.02)

    def call(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        connection.request(method, path, body=body, headers={"Origin": "https://retake06-ua.web.app", **(headers or {})})
        response = connection.getresponse()
        payload = response.read()
        connection.close()
        return response, payload

    def test_note_reaches_the_progress_line_and_the_result_carries_its_finish_time(self):
        from tests.test_engine_server import PNG, multipart_body
        stages = []

        def fake_search(facefusion_dir, boost, enhancer, parsed, progress, caches, **callbacks):
            progress(0)
            callbacks["on_phase"]("input-matched", 0, 0)
            progress(1)
            callbacks["on_phase"]("realism", 1, 3)
            stages.extend(job["stage"] for job in srv.JOBS.values())
            return PNG, {"X-Retake-Similarity": "0.8865", "X-Retake-Input-Identity": "already-matching"}

        body, content_type = multipart_body()
        with patch.object(srv, "run_ultra_search", fake_search):
            response, payload = self.call("POST", "/api/face-swap", body, {"Content-Type": content_type})
            self.assertEqual(response.status, 202)
            job_id = json.loads(payload)["job_id"]
            for _ in range(200):
                _, payload = self.call("GET", f"/api/jobs/{job_id}")
                if json.loads(payload)["status"] in ("done", "error"):
                    break
                time.sleep(0.02)
        self.assertTrue(stages and all("giriş yüzü zaten referans kişisine benziyor" in stage for stage in stages), stages)
        response, _ = self.call("GET", f"/api/jobs/{job_id}/result")
        self.assertEqual(response.status, 200)
        finished = response.getheader("X-Retake-Finished-At")
        self.assertRegex(finished or "", r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
        self.assertEqual(response.getheader("X-Retake-Input-Identity"), "already-matching")


if __name__ == "__main__":
    unittest.main()
