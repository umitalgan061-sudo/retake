"""R106: several quality objectives side by side (shadow, never changes the choice)."""
from __future__ import annotations

import unittest
from pathlib import Path

from tools import benchmark_catalog as bc
from tools import quality_objectives as qo

ROOT = Path(__file__).resolve().parents[1]


def cand(identity, natural=None, regions=None, eyes=None, keep=None, tone=None):
    headers = {"X-Retake-Similarity": f"{identity:.4f}"}
    if natural is not None:
        headers["X-Retake-Naturalness"] = f"{natural:.1f}"
    if regions is not None:
        headers["X-Retake-Naturalness-Checks"] = ",".join(f"{k}={v}" for k, v in regions.items())
    if eyes is not None:
        headers["X-Retake-Eye-Height"] = f"v1;eye_r={eyes:.2f};eye_l={eyes:.2f}" + (";lowered=eye_r,eye_l" if eyes <= .7 else "")
    if keep is not None:
        headers["X-Retake-Mouth-Alignment"] = f"v1;full=1.0;anchor=0.5;keep={keep:.2f}"
    if tone is not None:
        headers["X-Retake-Tone-Drift"] = f"v1;before=+3.0,+2.0;after={tone[0]:+.1f},{tone[1]:+.1f};cap=ok;mode=full"
    return headers


class ObjectivesTest(unittest.TestCase):
    def test_measured_values_and_vetoes(self):
        values, vetoes = qo.objectives(cand(.71, 82, {"border": 80, "grain": 40}, eyes=.6, keep=.5, tone=(6.0, 1.0)))
        self.assertEqual(values["identity"], .71)
        self.assertAlmostEqual(values["naturalness"], .82)
        self.assertAlmostEqual(values["regions"], .40)
        self.assertAlmostEqual(values["eyes"], .6)
        self.assertAlmostEqual(values["mouth"], .5)
        self.assertLess(values["tone"], .5)
        self.assertEqual(vetoes, ["region-grain", "eyes-lowered", "mouth-opening", "tone-drift"])

    def test_unmeasured_is_left_out_not_good(self):
        values, vetoes = qo.objectives({"X-Retake-Similarity": "0.70", "X-Retake-Eye-Height": "v1;status=unmeasured:no-mesh",
                                        "X-Retake-Mouth-Alignment": "v1;status=closed-in-photo",
                                        "X-Retake-Naturalness": "nan", "X-Retake-Tone-Drift": "v1;status=unmeasured"})
        self.assertEqual(values, {"identity": .70})
        self.assertEqual(vetoes, [])


class EvaluateTest(unittest.TestCase):
    def test_higher_identity_with_lowered_eyes_does_not_win_the_balanced_pick(self):
        result = qo.evaluate([("v1", cand(.712, 70, {"border": 70, "grain": 70}, eyes=.62)),
                              ("v2", cand(.706, 82, {"border": 80, "grain": 78}, eyes=.97))], "v1")
        self.assertEqual(result["status"], "differs")
        self.assertEqual(result["winner_vetoes"], ["eyes-lowered"])
        self.assertEqual(result["balanced"], "v2")
        header = qo.header(result)
        self.assertIn("vetoes=eyes-lowered", header)
        self.assertIn("balanced=v2;identity_cost=-0.0060", header)
        self.assertIn("gains=naturalness:+0.12,regions:+0.08,eyes:+0.35", header)

    def test_identity_band_is_bounded(self):
        result = qo.evaluate([("v1", cand(.730, 70, {"border": 70, "grain": 70})),
                              ("v2", cand(.700, 95, {"border": 95, "grain": 95}))], "v1")
        self.assertEqual(result["status"], "agree")  # 0.03 cosine is too much to give up

    def test_small_quality_gain_keeps_the_selector_choice(self):
        result = qo.evaluate([("v1", cand(.710, 80, {"border": 80, "grain": 80})),
                              ("v2", cand(.709, 81, {"border": 81, "grain": 81}))], "v1")
        self.assertEqual((result["status"], result["balanced"]), ("agree", "v1"))

    def test_dominated_winner_is_reported(self):
        result = qo.evaluate([("v1", cand(.700, 70, {"border": 70, "grain": 70})),
                              ("v3", cand(.705, 80, {"border": 75, "grain": 75}))], "v1")
        self.assertEqual(result["dominated_by"], "v3")

    def test_unmeasured_winner_and_no_eligible(self):
        self.assertEqual(qo.evaluate([("v1", {})], "v1")["status"], "unmeasured:winner")
        result = qo.evaluate([("v1", cand(.7, 80, {"border": 30, "grain": 80}))], "v1")
        self.assertEqual(result["status"], "no-eligible")
        self.assertEqual(qo.header(result), "v1;status=no-eligible;candidates=1;winner=v1;measured=identity,naturalness,regions;vetoes=region-border")

    def test_labels_have_no_paths(self):
        self.assertEqual(qo.candidate_label((4, None)), "v4")
        self.assertRegex(qo.candidate_label((4, {"weight": .8, "path": "C:/x"})), r"^v4r\d{1,3}$")
        self.assertEqual(qo.candidate_label("bad"), "x")


class WiringTest(unittest.TestCase):
    def test_server_shadow_only(self):
        src = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertIn('"X-Retake-Multi-Objective": multi_objective_shadow(records, best_spec, best_headers),', src)
        self.assertIn("X-Retake-Adaptive-Rounds, X-Retake-Multi-Objective, ", src)
        body = src.split("def multi_objective_shadow(")[1].split("\ndef ")[0]
        self.assertNotIn("best_headers =", body)
        self.assertNotIn("best_spec =", body)

    def test_server_helper_runs(self):
        from tools import facefusion_local_server as server
        header = server.multi_objective_shadow([((1, None), cand(.70, 80, {"border": 80, "grain": 80}))],
                                               (2, None), cand(.71, 81, {"border": 81, "grain": 81}))
        self.assertTrue(header.startswith("v1;status=agree;candidates=2;winner=v2"), header)
        self.assertTrue(server.multi_objective_shadow(None, (1, None), {}).startswith("v1;status=error:"))

    def test_lab_reads_it(self):
        s = bc.summarize({"X-Retake-Multi-Objective": "v1;status=differs;candidates=9;winner=v4;vetoes=eyes-lowered;balanced=v7"})
        self.assertEqual((s["objective_status"], s["objective_vetoes"]), ("differs", ["eyes-lowered"]))
        self.assertTrue(s["features"]["R106 çok ölçütlü kalite"])


if __name__ == "__main__":
    unittest.main()
