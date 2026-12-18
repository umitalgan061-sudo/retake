"""Learned Ultra variant order (numbers only; no GPU, no photos)."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tools import ultra_calibration as uc


def fid(ssim, delta_e):
    return {"X-Retake-Self-Fidelity": f"ssim:{ssim:.4f},deltaE:{delta_e:.3f}", "X-Retake-Detail-Score": "0.9"}


def proxy(detail, reinforced="off"):
    return {"X-Retake-Detail-Score": f"{detail:.4f}", "X-Retake-Identity-Reinforced": reinforced}


class QualityTest(unittest.TestCase):
    def test_gold_fidelity_wins_over_proxy_and_is_bounded(self):
        kind, value = uc.round_quality(fid(0.97, 1.3))
        self.assertEqual(kind, "fidelity")
        self.assertAlmostEqual(value, 0.944)
        self.assertAlmostEqual(uc.round_quality(fid(0.6929, 7.152))[1], 0.6929 - 0.14304, places=4)
        self.assertEqual(uc.round_quality(fid(0.1, 50))[1], 0.0)
        self.assertEqual(uc.round_quality(proxy(0.9)), ("proxy", 0.9))
        self.assertAlmostEqual(uc.round_quality(proxy(0.9, "on"))[1], 0.85)
        for bad in ({}, {"X-Retake-Detail-Score": "nan"}, {"X-Retake-Detail-Score": "2"},
                    {"X-Retake-Self-Fidelity": "ssim:9,deltaE:1"}):
            self.assertNotEqual(uc.round_quality(bad), ("fidelity", 0.0)) if "Self" in str(bad) else None
        self.assertIsNone(uc.round_quality({}))
        self.assertIsNone(uc.round_quality({"X-Retake-Detail-Score": "nan"}))
        self.assertIsNone(uc.parse_self_fidelity("ssim:9,deltaE:1"))
        self.assertIsNone(uc.parse_self_fidelity("<x>"))

    def test_keys_are_stable_and_change_with_bank_or_meaning(self):
        a = uc.bank_key([b"a", b"b"], [1, 2])
        self.assertEqual(a, uc.bank_key([b"a", b"b"], [1, 2]))
        self.assertNotEqual(a, uc.bank_key([b"a", b"c"], [1, 2]))
        self.assertNotEqual(a, uc.bank_key([b"a", b"b"], [2, 1]))
        self.assertNotEqual(uc.schedule_signature("v22", range(24)), uc.schedule_signature("v23", range(24)))


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "cal.json"
        self.store = uc.CalibrationStore(self.path, signature="sig")

    def tearDown(self):
        self.folder.cleanup()

    def test_default_order_until_enough_evidence(self):
        self.assertEqual(self.store.schedule("bank", range(6)), (list(range(6)), "default", 0))
        self.store.record("bank", [(0, proxy(.8)), (1, proxy(.9))])
        self.assertEqual(self.store.schedule("bank", range(6))[1], "default")

    def test_self_tests_put_the_most_faithful_variant_first_but_keep_exploring(self):
        # Three self-tests: variant 4 reproduces the person's real photo best.
        for _ in range(3):
            self.store.record("bank", [(0, fid(.70, 7.0)), (4, fid(.92, 2.0)), (1, fid(.80, 4.0))], self_test=True)
        order, mode, samples = self.store.schedule("bank", range(8))
        self.assertEqual(mode, "learned-fidelity")
        self.assertEqual(samples, 9)
        self.assertEqual(order[0], 4)
        self.assertLess(order.index(1), order.index(0))
        # Untested variants are explored before a proven-bad one.
        self.assertLess(order.index(5), order.index(0))
        self.assertEqual(sorted(order), list(range(8)))

    def test_proxy_learning_when_no_self_tests(self):
        for _ in range(3):
            self.store.record("bank", [(0, proxy(.70, "on")), (2, proxy(.95))])
        order, mode, _ = self.store.schedule("bank", range(3))
        self.assertEqual(mode, "learned-proxy")
        self.assertEqual(order[0], 2)

    def test_banks_are_isolated_persisted_and_reset(self):
        for _ in range(3):
            self.store.record("alice", [(0, fid(.6, 8)), (1, fid(.6, 8)), (2, fid(.6, 8)), (3, fid(.95, 1.0))], self_test=True)
        self.assertEqual(self.store.schedule("bob", range(4))[1], "default")
        again = uc.CalibrationStore(self.path, signature="sig")
        self.assertEqual(again.schedule("alice", range(4))[0][0], 3)
        summary = again.summary()
        self.assertEqual(summary["banks"]["alice"]["self_tests"], 3)
        self.assertEqual(summary["banks"]["alice"]["variants"]["3"]["fidelity"], {"n": 3, "mean": 0.93})
        self.assertNotIn("photo", json.dumps(summary).lower())
        again.reset()
        self.assertFalse(self.path.exists())
        self.assertEqual(again.schedule("alice", range(4))[1], "default")

    def test_foreign_corrupt_or_disabled_stores_fall_back_safely(self):
        self.path.write_text("{not json", encoding="utf-8")
        self.assertEqual(self.store.schedule("bank", range(3))[1], "default")
        self.store.record("bank", [(0, proxy(.5))])
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8"))["signature"], "sig")
        other = uc.CalibrationStore(self.path, signature="different-meaning")
        self.assertEqual(other.summary()["banks"], {})
        disabled = uc.CalibrationStore(self.path, signature="sig", enabled=False)
        self.assertEqual(disabled.record("bank", [(0, proxy(.5))]), 0)
        self.assertEqual(disabled.schedule("bank", range(3))[1], "default")
        self.assertEqual(self.store.record("bank", [("x", proxy(.5)), (1, {})]), 0)

    def test_old_banks_are_pruned(self):
        for index in range(uc.MAX_BANKS + 3):
            self.store.record(f"bank{index}", [(0, proxy(.5))])
        self.assertLessEqual(len(self.store.summary()["banks"]), uc.MAX_BANKS)


if __name__ == "__main__":
    unittest.main()


class UltraLoopLearningTest(unittest.TestCase):
    """The search runs learned variants first and records what it measured."""

    def run_search(self, calibration, rounds=3, exact=None, fail_schedule=False):
        from unittest.mock import patch
        from tools import facefusion_local_server as srv
        seen = []

        def fake_swap(*args):
            variation = args[3][6]["variation"]
            seen.append(variation)
            if len(seen) > rounds:
                raise RuntimeError("out of GPU time in this test")
            headers = {"X-Retake-Similarity": "0.8000", "X-Retake-Detail-Gate": "passed",
                       "X-Retake-Detail-Score": "0.9000"}
            if exact is not None:
                headers["X-Retake-Self-Fidelity"] = "ssim:0.9000,deltaE:2.000" if variation == 7 else "ssim:0.7000,deltaE:6.000"
            return f"photo-{variation}".encode(), headers

        metadata = {"variation": 0, "referenceWeights": [1] * 25,
                    "faceBounds": {"x": 10, "y": 10, "width": 100, "height": 100}}
        if exact is not None:
            metadata["exactReferenceIndex"] = exact
        request = (b"t", [bytes([i]) for i in range(25)], ".png", [".png"] * 25, b"a", ".png", metadata)
        caches = {"calibration": calibration}
        if fail_schedule:
            class Broken:
                def schedule(self, *_a):
                    raise RuntimeError("disk error")
                def record(self, *_a, **_k):
                    raise RuntimeError("disk error")
            caches = {"calibration": Broken()}
        with patch.object(srv, "process_swap", fake_swap):
            # Each fake round takes 200 s of a 420 s window: only a few fit.
            clock = iter(range(0, 100000, 200))
            photo, headers = srv.run_ultra_search(Path("."), "1024x1024", False, request, lambda *_a, **_k: None,
                                                  caches, clock=lambda: next(clock), sleeper=lambda _s: None,
                                                  min_duration_seconds=0)
        return seen, photo, headers

    def test_default_then_learned_order_from_self_tests(self):
        with tempfile.TemporaryDirectory() as folder:
            store = uc.CalibrationStore(Path(folder) / "c.json", signature="s")
            seen, _photo, headers = self.run_search(store, exact=3)
            self.assertEqual(seen[0], 0)
            self.assertEqual(headers["X-Retake-Ultra-Schedule"], "default")
            # Teach it directly that variant 7 reproduces the person best.
            from tools import facefusion_local_server as srv
            bank = uc.bank_key([bytes([i]) for i in range(25)], [1] * 25)
            for _ in range(3):
                store.record(bank, [(v, {"X-Retake-Self-Fidelity": "ssim:0.6000,deltaE:8.000"}) for v in range(24) if v != 7]
                             + [(7, {"X-Retake-Self-Fidelity": "ssim:0.9500,deltaE:1.000"})], self_test=True)
            seen, _photo, headers = self.run_search(store, exact=3)
            self.assertEqual(seen[0], 7)
            self.assertEqual(headers["X-Retake-Ultra-Schedule"], "learned-fidelity")
            self.assertEqual(headers["X-Retake-Ultra-Order"].split(",")[0], "7")
            # The winner header still names the variant, not the chronology.
            self.assertEqual(headers["X-Retake-Ultra-Winner"], "8")
            summary = store.summary(bank)["banks"][bank]
            # R133: the fifth job was held out as an independent test.
            self.assertGreaterEqual(summary["self_tests"], 4)
            self.assertEqual(summary["holdout"]["jobs"], 1)

    def test_learning_failures_never_break_a_job(self):
        seen, photo, headers = self.run_search(None, fail_schedule=True)
        self.assertEqual(seen[0], 0)
        self.assertEqual(headers["X-Retake-Ultra-Schedule"], "default")
        self.assertTrue(photo.startswith(b"photo-"))


class SelfTestModeTest(unittest.TestCase):
    def test_leave_one_out_pools_never_contain_the_target(self):
        from tools.identity_selection import strict_self_test_pools
        pools = [("all-25", (0, 1, 1, 2, 3)), ("independent-24", (0, 1, 1, 3)), ("consensus", (2,)), ("pose", (1, 3, 0))]
        strict = strict_self_test_pools(pools, 2)
        self.assertTrue(all(2 not in pool for _, pool in strict))
        self.assertEqual([label for label, _ in strict], ["all-25", "pose"])

    def test_self_test_flag_requires_an_exact_reference(self):
        from tools import facefusion_local_server as srv
        base = {"referenceWeights": [1] * 25, "faceBounds": {"x": 10, "y": 10, "width": 100, "height": 100},
                "targetSize": {"width": 784, "height": 1024}}
        self.assertFalse(srv._validate_metadata(base, 25)["selfTest"])
        self.assertTrue(srv._validate_metadata({**base, "exactReferenceIndex": 4, "selfTest": True}, 25)["selfTest"])
        for bad in ({"selfTest": True}, {"selfTest": "yes", "exactReferenceIndex": 4}):
            with self.assertRaises(ValueError):
                srv._validate_metadata({**base, **bad}, 25)


class GridObservationIntegrityTest(unittest.TestCase):
    def test_repeated_trials_and_invalid_metrics_do_not_inflate_learning(self):
        with tempfile.TemporaryDirectory() as folder:
            store=uc.CalibrationStore(Path(folder)/"c.json",signature="test")
            good={**proxy(.8),"X-Retake-Similarity":".82","X-Retake-Detail-Gate":"passed"}
            invalid={**good,"X-Retake-Similarity":"nan"}
            bad_gate={**good,"X-Retake-Detail-Gate":"failed"}
            self.assertEqual(store.record("bank",[(0,good),(0,proxy(.99)),(1,invalid),
                (2,bad_gate),(24,good),(3,good)]),2)
            stats=store.summary("bank")["banks"]["bank"]["variants"]
            self.assertEqual(set(stats),{"0","3"})
            self.assertEqual(stats["0"]["proxy"]["n"],1)
            self.assertAlmostEqual(stats["0"]["proxy"]["mean"],.8)


class BalancedLearningTest(unittest.TestCase):
    def test_identity_deficit_cannot_be_hidden_by_sharp_texture(self):
        def measured(identity, natural, detail):
            return {**proxy(detail), "X-Retake-Similarity":str(identity),
                    "X-Retake-Naturalness":str(natural), "X-Retake-Identity-Photo-Level":".89"}
        weak=measured(.66,95,.98)
        strong=measured(.88,84,.85)
        self.assertEqual(uc.round_quality(strong)[0],"balanced")
        self.assertGreater(uc.round_quality(strong)[1],uc.round_quality(weak)[1])
        self.assertEqual(uc.round_quality({**strong,"X-Retake-Naturalness":"nan"})[0],"proxy")
        with tempfile.TemporaryDirectory() as folder:
            store=uc.CalibrationStore(Path(folder)/"c.json",signature="balanced")
            for _ in range(3):
                store.record("bank",[(0,weak),(1,strong)])
            order,mode,total=store.schedule("bank",range(2))
            self.assertEqual((order,mode,total),([1,0],"learned-balanced",6))
            self.assertIn("balanced",store.summary("bank")["banks"]["bank"]["variants"]["1"])
            for _ in range(3):
                store.record("bank",[(0,fid(.97,1)),(1,fid(.6,8))],self_test=True)
            self.assertEqual(store.schedule("bank",range(2))[1],"learned-fidelity")
            self.assertEqual(store.schedule("bank",range(2))[0][0],0)


class LearningRobustnessTest(unittest.TestCase):
    def test_short_jobs_keep_best_first_and_explore_under_sampled_variants(self):
        with tempfile.TemporaryDirectory() as folder:
            store=uc.CalibrationStore(Path(folder)/"c.json",signature="explore")
            for _ in range(6):
                store.record("bank",[(0,proxy(.98)),(1,proxy(.15))])
            explored=set()
            for _ in range(12):
                order,mode,total=store.schedule("bank",range(8))
                self.assertEqual(mode,"learned-proxy")
                self.assertEqual(order[0],0)
                self.assertEqual(sorted(order),list(range(8)))
                self.assertNotEqual(order[1],1)
                explored.add(order[1])
                store.record("bank",[(0,proxy(.98)),(order[1],proxy(.30))])
            self.assertEqual(explored,set(range(2,8)))

    def test_corrupt_nested_slots_do_not_block_learning_or_bias_order(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"c.json"
            path.write_text(json.dumps({"version":1,"signature":"clean","banks":{
                "bank":{"jobs":"broken","self_tests":None,"updated":"invalid","variants":{
                    "0":{"proxy":{"n":6,"sum":5.4,"sq":4.86}},
                    "1":{"proxy":{"n":6,"sum":60,"sq":600}},
                    "2":{"balanced":{"n":8,"sum":4,"sq":0}},
                    "3":"broken","24":{"proxy":{"n":6,"sum":5.4,"sq":4.86}}}},
                "bad":"not a bank"}}),encoding="utf-8")
            store=uc.CalibrationStore(path,signature="clean")
            summary=store.summary()
            self.assertEqual(set(summary["banks"]),{"bank"})
            self.assertEqual(set(summary["banks"]["bank"]["variants"]),{"0"})
            self.assertEqual(store.schedule("bank",range(4))[0][0],0)
            self.assertEqual(store.record("bank",[(3,proxy(.8))]),1)
            self.assertEqual(store.summary("bank")["banks"]["bank"]["jobs"],1)
            self.assertIn("3",store.summary("bank")["banks"]["bank"]["variants"])

    def test_stats_reject_inconsistent_moments(self):
        for bad in ({"n":2,"sum":1,"sq":.1},{"n":2,"sum":1,"sq":1.2},
                    {"n":0,"sum":.00001,"sq":0},{"n":4,"sum":True,"sq":1},
                    {"n":2,"sum":float("inf"),"sq":1}):
            self.assertFalse(uc._valid_stats(bad))
        self.assertTrue(uc._valid_stats({"n":2,"sum":1.6,"sq":1.28}))


class PoseContextLearningTest(unittest.TestCase):
    def test_coverage_uses_third_nearest_excluding_exact_and_invalid(self):
        self.assertIsNone(uc.pose_learning_context({}))
        self.assertIsNone(uc.pose_learning_context({"poseDistances":[0,.01]+[None]*23}))
        self.assertEqual(uc.pose_learning_context({"poseDistances":[.01,.04,.07]+[.4]*22}),"near")
        self.assertEqual(uc.pose_learning_context({"poseDistances":[.01,.04,.12]+[.4]*22}),"workable")
        self.assertEqual(uc.pose_learning_context({"poseDistances":[.01,.04,.12]+[.4]*22,"exactReferenceIndex":0}),"sparse")
        self.assertIsNone(uc.pose_learning_context({"poseDistances":[True,.01,float("nan"),.02]+[None]*21}))

    def test_context_can_learn_different_winners_without_erasing_general_history(self):
        def measured(value):
            return {**proxy(value),"X-Retake-Similarity":str(value),
                    "X-Retake-Naturalness":str(value*100),"X-Retake-Detail-Gate":"passed"}
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"c.json"
            store=uc.CalibrationStore(path,signature="context")
            for _ in range(3):
                store.record("bank",[(0,measured(.91)),(1,measured(.65))],context="near")
            self.assertEqual(store.schedule("bank",range(2),context="near"),([0,1],"learned-context-balanced",6))
            self.assertEqual(store.schedule("bank",range(2),context="sparse")[1],"learned-balanced")
            for _ in range(4):  # R133: one of these (the fifth job) is held out
                store.record("bank",[(0,measured(.62)),(1,measured(.94))],context="sparse")
            self.assertEqual(store.schedule("bank",range(2),context="sparse"),([1,0],"learned-context-balanced",6))
            again=uc.CalibrationStore(path,signature="context")
            self.assertEqual(again.schedule("bank",range(2),context="near")[0],[0,1])
            summary=again.summary("bank")["banks"]["bank"]
            self.assertEqual(summary["jobs"],6)
            self.assertEqual(summary["contexts"]["near"]["jobs"],3)
            self.assertEqual(summary["contexts"]["sparse"]["measured_variants"],2)
            self.assertEqual(summary["variants"]["0"]["balanced"]["n"],6)
            store.record("bank",[(0,measured(.8))],context="unknown")
            self.assertNotIn("unknown",store.summary("bank")["banks"]["bank"]["contexts"])
            self.assertNotIn("poseDistances",path.read_text())

    def test_context_requires_multiple_jobs_and_validated_measurements(self):
        with tempfile.TemporaryDirectory() as folder:
            store=uc.CalibrationStore(Path(folder)/"c.json",signature="context")
            for _ in range(3):
                store.record("bank",[(0,proxy(.95)),(1,proxy(.5))],context="near")
            self.assertEqual(store.schedule("bank",range(2),context="near")[1],"learned-proxy")
            store.record("bank",[(0,fid(.9,1)),(1,fid(.8,1))],self_test=True,context="sparse")
            self.assertNotIn("context",store.schedule("bank",range(2),context="sparse")[1])
