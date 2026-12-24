"""R130: the engine's map of editing paths. Report only: it never routes a
job, never makes a paid or external path automatic, and claims no GPU
calibration that does not exist."""
from __future__ import annotations

import pathlib
import unittest

from tools import retake_full_validation as validation
from tools.model_orchestrator import PATHS, paths, summary, workflows

ROOT = pathlib.Path(__file__).resolve().parents[1]
SERVER = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
FULL = {"generative": {"providers": {"local": {"free": True}, "gemini": {"free": False}, "openai": {"free": False}}},
        "realism": True, "personal_model": True, "personal_model_mode": "trial", "nvidia_judge": "configured",
        "nim_editors_configured": ["retake-local/flux2-klein-4b"]}


def row(rows, key):
    return next(item for item in rows if item["id"] == key)


class MapTest(unittest.TestCase):
    def test_every_path_is_listed_once(self):
        ids = [item["id"] for item in paths({})]
        self.assertEqual(ids, [key for key, _ in PATHS])
        self.assertEqual(len(ids), len(set(ids)))

    def test_paid_and_external_are_never_default(self):
        for item in paths(FULL):
            if item["paid"] or item["external"]:
                self.assertFalse(item["default"], item["id"])
        block = summary(FULL)
        self.assertFalse(block["paid_automatic"])
        self.assertFalse(block["external_default"])

    def test_no_calibration_is_claimed(self):
        self.assertTrue(all(item["calibrated"] is False for item in paths(FULL)))
        self.assertEqual(summary(FULL)["calibration"], "none")

    def test_availability_follows_health(self):
        rows = paths(FULL)
        self.assertTrue(row(rows, "redraw")["available"])
        self.assertTrue(row(rows, "paid_redraw")["available"])
        self.assertTrue(row(rows, "external_judge")["available"])
        self.assertFalse(row(rows, "nim_editor")["available"])  # the managed FLUX is not a NIM editor
        self.assertEqual(row(rows, "personal_lora")["note"], "deneme modu")
        empty = paths({"error": "FaceFusion yok"})
        self.assertFalse(row(empty, "swap")["available"])
        self.assertFalse(row(empty, "redraw")["available"])
        self.assertFalse(row(empty, "paid_redraw")["available"])

    def test_workflow_catalog_uses_only_real_local_paths_and_marks_missing_media_engines(self):
        rows = workflows(FULL)
        by_id = {item["id"]: item for item in rows}
        self.assertTrue(by_id["identity_swap"]["available"])
        self.assertTrue(by_id["local_head_redraw"]["available"])
        self.assertFalse(by_id["local_nim_refinement"]["available"])  # managed FLUX is not a separate NIM editor
        self.assertTrue(by_id["external_visual_review"]["available"])
        self.assertTrue(by_id["external_visual_review"]["consent_required"])
        self.assertFalse(by_id["external_visual_review"]["default"] if "default" in by_id["external_visual_review"] else False)
        self.assertFalse(by_id["video_generation"]["available"])
        self.assertEqual(by_id["video_generation"]["reason_code"], "no_video_generation_runtime")
        self.assertFalse(by_id["lip_sync"]["available"])
        self.assertTrue(all(item["calibrated"] is False for item in rows))
        self.assertEqual(summary(FULL)["available_workflows"], ["identity_swap", "local_head_redraw", "external_visual_review"])
        self.assertFalse(summary(FULL)["workflow_external_automatic"])

    def test_workflows_disappear_when_engine_capabilities_are_missing(self):
        rows = {item["id"]: item for item in workflows({"error": "FaceFusion yok"})}
        self.assertFalse(rows["identity_swap"]["available"])
        self.assertFalse(rows["local_head_redraw"]["available"])
        self.assertFalse(rows["external_visual_review"]["available"])

    def test_health_carries_the_block_and_survives_errors(self):
        self.assertIn('payload["orchestration"] = orchestration_summary(payload)', SERVER)
        self.assertIn('payload["orchestration"] = {"error": type(error).__name__}', SERVER)

    def test_validation_report_lists_paths_without_notes(self):
        rows = validation.orchestration_paths({"orchestration": summary(FULL)})
        self.assertEqual(len(rows), len(PATHS))
        self.assertNotIn("note", rows[0])
        self.assertEqual(validation.orchestration_paths(None), [])
        self.assertEqual(validation.orchestration_paths({"orchestration": {"error": "X"}}), [])


if __name__ == "__main__":
    unittest.main()
