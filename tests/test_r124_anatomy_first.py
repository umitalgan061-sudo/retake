"""R124: anatomy before identity score (opt-in RETAKE_ANATOMY_FIRST=1) and a
report-only view of which identity swap model made the candidates."""
from __future__ import annotations

import pathlib
import unittest

from tools.identity_method import (AnatomyFirst, anatomy_first_enabled, anatomy_first_header,
                                   anatomy_preference, identity_method_header, with_anatomy_first)

ROOT = pathlib.Path(__file__).resolve().parents[1]
SERVER = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")


def cand(identity, eyes=1.0, gaze=0.0, keep=None, model="hyperswap_1b_256"):
    headers = {"X-Retake-Similarity": f"{identity:.3f}", "X-Retake-Identity-Model": model}
    if eyes is not None:
        headers["X-Retake-Eye-Height"] = f"v1;eye_r={eyes:.2f};eye_l={eyes:.2f}"
    if gaze is not None:
        headers["X-Retake-Gaze-Shift"] = f"v1;max={gaze:.2f}"
    if keep is not None:
        headers["X-Retake-Mouth-Alignment"] = f"v1;keep={keep:.2f}"
    return headers


def identity_first(candidate, best):
    return best is None or float(candidate["X-Retake-Similarity"]) > float(best["X-Retake-Similarity"])


class AnatomyPreferenceTest(unittest.TestCase):
    def test_flag_is_off_by_default(self):
        self.assertFalse(anatomy_first_enabled({}))
        self.assertTrue(anatomy_first_enabled({"RETAKE_ANATOMY_FIRST": "1"}))
        self.assertIs(with_anatomy_first(identity_first, enabled=False), identity_first)
        self.assertEqual(anatomy_first_header(identity_first), "off")

    def test_added_anatomy_defect_never_wins_on_identity(self):
        clean, lowered = cand(.80), cand(.86, eyes=.5)
        self.assertIs(anatomy_preference(lowered, clean), False)
        self.assertIs(anatomy_preference(cand(.90, gaze=.3), clean), False)

    def test_fewer_defects_win_inside_the_identity_band(self):
        self.assertIs(anatomy_preference(cand(.805), cand(.812, eyes=.5)), True)
        # Outside the band the old rule decides.
        self.assertIsNone(anatomy_preference(cand(.78), cand(.812, eyes=.5)))

    def test_missing_measurement_is_never_clean(self):
        unmeasured = cand(.80, eyes=None, gaze=None)
        self.assertIsNone(anatomy_preference(unmeasured, cand(.81, eyes=.5, gaze=None)))
        # Only anatomy measured on both counts: gaze is missing on the incumbent.
        self.assertIsNone(anatomy_preference(cand(.81, gaze=.3), cand(.80, gaze=None)))
        self.assertIsNone(anatomy_preference({"X-Retake-Similarity": "x"}, cand(.8)))

    def test_appearance_vetoes_are_left_to_finishing(self):
        toned = cand(.85)
        toned["X-Retake-Lip-Tone"] = "v1;lips=+20.0,+9.0,+0.0;flags=lips-pale"
        self.assertIsNone(anatomy_preference(toned, cand(.80)))

    def test_wrapper_counts_and_falls_back(self):
        select = with_anatomy_first(identity_first, enabled=True)
        self.assertIsInstance(select, AnatomyFirst)
        self.assertTrue(select(cand(.80), None))
        self.assertFalse(select(cand(.86, eyes=.5), cand(.80)))          # kept clean
        self.assertTrue(select(cand(.805), cand(.81, eyes=.5)))          # switched
        self.assertTrue(select(cand(.82), cand(.80)))                    # old rule
        self.assertEqual(anatomy_first_header(select), "v1;on;switched=1;kept_clean=1")


class IdentityMethodHeaderTest(unittest.TestCase):
    def test_per_model_summary(self):
        records = [((0, None), cand(.820, eyes=.5)), ((2, None), cand(.815)),
                   ((1, None), cand(.812, model="alphaface_256")), ((3, None), cand(.809, model="alphaface_256"))]
        self.assertEqual(identity_method_header(records, cand(.820)),
                         "v1;winner=hyperswap_1b_256;alphaface_256=2/0.812/2;hyperswap_1b_256=2/0.820/1;"
                         "anatomy_first_would=hyperswap_1b_256")
        records[1] = ((2, None), cand(.815, gaze=.3))
        self.assertTrue(identity_method_header(records, cand(.820)).endswith("anatomy_first_would=alphaface_256"))

    def test_unmeasured_and_unsafe_names(self):
        self.assertEqual(identity_method_header([], None), "v1;status=unmeasured")
        bad = cand(.8, model="../x")
        self.assertEqual(identity_method_header([((0, None), bad)], bad), "v1;status=unmeasured")
        self.assertIn("anatomy_first_would=none",
                      identity_method_header([((0, None), cand(.8, eyes=None, gaze=None))], None))


class WiringTest(unittest.TestCase):
    def test_selector_is_wrapped_only_in_the_search(self):
        self.assertIn("prefer_candidate = with_anatomy_first(prefer_ultra_candidate)", SERVER)
        start = SERVER.index("def run_ultra_search(")
        body = SERVER[start:SERVER.index("\ndef ", start + 10)]
        self.assertEqual(body.count("prefer_ultra_candidate("), 0)
        self.assertEqual(body.count("prefer_candidate("), 5)

    def test_header_health_cors_revision(self):
        self.assertIn('"X-Retake-Anatomy-First": anatomy_first_header(prefer_candidate)', SERVER)
        self.assertIn('"X-Retake-Identity-Method": identity_method_shadow(records, best_headers)', SERVER)
        self.assertIn("X-Retake-Scene-Tone, X-Retake-Anatomy-First, X-Retake-Identity-Method, ", SERVER)
        self.assertIn('"anatomy_first": os.environ.get("RETAKE_ANATOMY_FIRST") == "1"', SERVER)
        self.assertRegex(SERVER, r'"portrait-quality-20261216-r1(2[5-9]|[3-9]\d)"')
        workflow = (ROOT / ".github" / "workflows" / "web-quality.yml").read_text(encoding="utf-8")
        self.assertIn("tools/identity_method.py", workflow)


if __name__ == "__main__":
    unittest.main()
