"""R38: adaptive budgets for Ultra steps that measure no gain."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import facefusion_local_server as srv
from tools import ultra_step_budget as sb
from tests.test_nvidia_judge import ultra_request, synthetic_png
from tests.test_quality_depth import request, score


class StepHistoryTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "ultra-steps.json"
        self.history = sb.StepHistory(self.path)
        self.bank = "b" * 16

    def test_unknown_person_runs_every_step_in_full(self):
        plan = self.history.plan(self.bank)
        self.assertEqual(plan.header(), "refine:full,flux:full,jury:full")
        self.assertEqual((plan.patience("refine"), plan.patience("flux")), (4, 2))

    def test_three_fruitless_jobs_probe_and_every_fourth_job_explores(self):
        for _ in range(3):
            self.history.record(self.bank, {"refine": (8, 0), "flux": (9, 0), "jury": (1, 0)})
        plan = self.history.plan(self.bank)   # job index 3: (3+1) % 4 == 0 -> explore
        self.assertEqual(plan.header(), "refine:full,flux:full,jury:full")
        self.history.record(self.bank, {"refine": (8, 0), "flux": (9, 0), "jury": (1, 0)})
        plan = self.history.plan(self.bank)   # job index 4 -> probe
        self.assertEqual(plan.header(), "refine:probe,flux:probe,jury:probe")
        self.assertEqual((plan.patience("refine"), plan.patience("flux")), (2, 1))

    def test_a_single_gain_or_a_missing_attempt_keeps_the_step_in_full(self):
        for outcome in ({"refine": (8, 0)}, {"refine": (8, 1)}, {"refine": (8, 0)}, {"refine": (8, 0)}):
            self.history.record(self.bank, outcome)
        self.assertEqual(self.history.plan(self.bank).mode("refine"), "full")   # explore job
        self.history.record(self.bank, {"refine": (0, 0), "flux": (3, 1)})
        plan = self.history.plan(self.bank)
        self.assertEqual(plan.mode("refine"), "full", "not attempted is no evidence; the gain is still recent")
        self.assertEqual(plan.mode("flux"), "full")
        self.assertEqual(plan.mode("jury"), "full")

    def test_store_is_bounded_versioned_and_holds_counts_only(self):
        for index in range(sb.MAX_BANKS + 3):
            self.history.record(f"bank{index:012d}", {"refine": (8, 0)}, clock=lambda i=index: float(i))
        data = json.loads(self.path.read_text())
        self.assertEqual(len(data["banks"]), sb.MAX_BANKS)
        self.assertEqual(data["epoch"], sb.STEP_EPOCH)
        self.assertEqual(set(next(iter(data["banks"].values()))), {"jobs", "updated", "steps"})
        self.assertEqual(self.history.summary(), {"enabled": True, "banks": sb.MAX_BANKS, "probing": 0})
        # Foreign epoch, corrupt values and garbage are treated as empty.
        self.path.write_text(json.dumps({**data, "epoch": "old"}))
        self.assertEqual(self.history.plan("bank000000000010").header(), "refine:full,flux:full,jury:full")
        self.path.write_text("{not json")
        self.assertEqual(self.history.summary()["banks"], 0)
        self.path.write_text(json.dumps({"version": 1, "epoch": sb.STEP_EPOCH, "banks": {
            self.bank: {"jobs": 4, "steps": {"refine": [[8, 9], [8, 0], "x", [8, 0], [8, 0]]}}}}))
        self.assertEqual(self.history.plan(self.bank).mode("refine"), "probe", "invalid rows dropped")
        disabled = sb.StepHistory(self.path, enabled=False)
        self.assertEqual(disabled.plan(self.bank).header(), "refine:full,flux:full,jury:full")
        disabled.record(self.bank, {"refine": (8, 0)})

    def test_in_job_patience_resets_on_gain_and_ignores_near_misses(self):
        patience = sb.InJobPatience(2)
        patience.record(False)
        patience.record(True)
        patience.record(False, near_miss=True)
        patience.record(False)
        self.assertFalse(patience.exhausted)
        patience.record(False)
        self.assertTrue(patience.exhausted)
        self.assertEqual((patience.attempts, patience.wins), (5, 1))


class UltraStepBudgetTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.history = sb.StepHistory(Path(self.temp.name) / "ultra-steps.json")

    def run_max(self, refine_identity, history=None):
        refine_calls = []

        def fake_swap(*args):
            metadata = args[3][6]
            params = metadata.get("variationParams")
            if params is None:
                return f"grid-{metadata['variation']}".encode(), score(.84 if metadata["variation"] == 0 else .80)
            refine_calls.append(params)
            return b"refined", score(refine_identity)

        with patch.object(srv, "process_swap", fake_swap):
            _, headers = srv.run_ultra_search(
                Path("."), "1024x1024", False, request("max"), lambda *_a, **_k: None,
                caches={"step_history": history} if history else None, min_duration_seconds=0)
        return headers, refine_calls

    def test_refinement_stops_on_a_plateau_of_clear_losses(self):
        headers, calls = self.run_max(.80)
        self.assertEqual(len(calls), 4)
        self.assertEqual(headers["X-Retake-Ultra-Refinements"], "0/4")
        self.assertEqual(headers["X-Retake-Ultra-Refine-Stop"], "plateau")

    def test_near_misses_count_half_toward_the_plateau(self):
        # R40: two near misses are one fruitless step (patience 4 -> 8 steps).
        headers, calls = self.run_max(.8395)
        self.assertEqual(len(calls), 8)
        self.assertEqual(headers["X-Retake-Ultra-Refinements"], "0/8")
        self.assertEqual(headers["X-Retake-Ultra-Refine-Stop"], "plateau")

    def test_learned_probe_budget_and_job_is_recorded(self):
        bank = srv.bank_key(request("max")[1], [1] * 25)
        for _ in range(4):
            self.history.record(bank, {"refine": (8, 0)})
        headers, calls = self.run_max(.80, self.history)
        self.assertEqual(headers["X-Retake-Step-Budget"], "refine:probe,flux:full,jury:full")
        self.assertEqual(len(calls), 2)
        self.assertEqual(headers["X-Retake-Ultra-Refine-Stop"], "plateau")
        data = json.loads(self.history.path.read_text())
        self.assertEqual(data["banks"][bank]["jobs"], 5)
        self.assertEqual(data["banks"][bank]["steps"]["refine"][-1], [2, 0])
        self.assertEqual(headers["X-Retake-FLUX-Edits"], "0/0")
        self.assertEqual(headers["X-Retake-FLUX-Stop"], "")

    def test_jury_is_skipped_after_three_abstentions_and_deep_split_skips_runoff(self):
        bank = srv.bank_key(ultra_request(True)[1], [1] * 25)
        for _ in range(4):
            self.history.record(bank, {"jury": (1, 0)})
        calls = []

        def judge(crops):
            calls.append(crops)
            return {"decision": "abstain", "winner": None, "votes": 4, "agreement": 0.25,
                    "reason": "SPLIT_VOTE", "models": ["test"]}

        identities = {0: .800, 1: .7995, 2: .7990, 3: .700, 4: .7992, 5: .7991}
        images = {index: synthetic_png(100 + index) for index in identities}

        def fake_swap(*args):
            variation = args[3][6]["variation"]
            if variation not in identities:
                raise RuntimeError("no more rounds in this test")
            return images[variation], {"X-Retake-Similarity": f"{identities[variation]:.4f}",
                                       "X-Retake-Detail-Gate": "passed", "X-Retake-Compositing": "preblended"}

        with patch.object(srv, "process_swap", fake_swap):
            _, headers = srv.run_ultra_search(
                Path("."), "1024x1024", False, ultra_request(True), lambda *_a, **_k: None,
                {"nvidia_judge": judge, "step_history": self.history}, min_duration_seconds=0)
        self.assertEqual(calls, [])
        self.assertEqual(headers["X-Retake-NVIDIA-Judge"], "learned-skip")
        # Without learned history, a deep split gets no two-way runoff.
        metadata = dict(ultra_request(True)[6], qualityDepth="max")
        parsed = ultra_request(True)[:6] + (metadata,)
        with patch.object(srv, "process_swap", fake_swap):
            _, headers = srv.run_ultra_search(
                Path("."), "1024x1024", False, parsed, lambda *_a, **_k: None,
                {"nvidia_judge": judge}, min_duration_seconds=0)
        self.assertEqual(len(calls), 1, "one vote, no runoff")
        self.assertEqual(headers["X-Retake-NVIDIA-Judge"], "abstain")
        self.assertEqual(headers["X-Retake-NVIDIA-Judge-Runoff"], "skipped-deep-split")


class FluxBudgetTest(unittest.TestCase):
    def test_outcomes_drive_the_in_job_flux_patience(self):
        job = {"patience": 2, "fruitless": 0, "edits": 0, "useful": 0, "stop": ""}
        srv.note_flux_outcome(job, "detail-gain-insufficient")
        srv.note_flux_outcome(job, "worker-error")          # not evidence
        srv.note_flux_outcome(job, "candidate-not-selected")
        self.assertEqual((job["edits"], job["useful"], job["fruitless"]), (2, 1, 0))
        srv.note_flux_outcome(job, "quality-rejected")
        srv.note_flux_outcome(job, "identity-loss")
        self.assertEqual(job["fruitless"], 2)
        srv.note_flux_outcome(None, "accepted")

    def test_calibration_is_keyed_to_its_epoch_not_the_revision(self):
        self.assertNotEqual(srv.CALIBRATION_EPOCH, srv.QUALITY_PIPELINE_REVISION)
        self.assertEqual(srv.CALIBRATION_EPOCH, "portrait-quality-20261209-r34",
                         "r35-r38 did not change the scheduling proxy; learned order is kept")


if __name__ == "__main__":
    unittest.main()
