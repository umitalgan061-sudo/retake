"""R128: expression lock for the local redraw (flag) and restoration identity audit."""
import unittest
from pathlib import Path

from tools import generative_portrait as gp
from tools import facefusion_local_server as server

ROOT = Path(__file__).resolve().parents[1]


class ExpressionLockTests(unittest.TestCase):
    def test_flag_is_off_by_default(self):
        self.assertFalse(gp.expression_lock_enabled({}))
        self.assertFalse(gp.expression_lock_enabled({"RETAKE_REDRAW_EXPRESSION_LOCK": "true"}))
        self.assertTrue(gp.expression_lock_enabled({"RETAKE_REDRAW_EXPRESSION_LOCK": "1"}))

    def test_clause_follows_the_measured_mouth(self):
        self.assertIn("lips closed", gp.expression_clause("closed"))
        self.assertIn("do not show teeth", gp.expression_clause("closed"))
        self.assertIn("teeth only where Image 1 shows them", gp.expression_clause("open"))
        for value in ("unknown", None, "smile", 3):
            self.assertIn("do not add teeth", gp.expression_clause(value))
        for value in ("closed", "open", "unknown"):
            self.assertIn("gaze direction", gp.expression_clause(value))

    def test_header(self):
        self.assertEqual(gp.expression_lock_header(False, "closed"), "v1;mode=shadow;mouth=closed")
        self.assertEqual(gp.expression_lock_header(True, "bogus"), "v1;mode=on;mouth=unknown")

    def test_default_prompt_is_unchanged_and_clause_only_with_flag(self):
        source = (ROOT / "tools/generative_portrait.py").read_text(encoding="utf-8")
        self.assertIn('prompt = LOCAL_PROMPT + (" " + clause if locked else "")', source)
        self.assertNotIn("teeth", gp.LOCAL_PROMPT)
        self.assertIn('"X-Retake-Redraw-Expression-Lock": expression_lock', source)

    def test_engine_parses_mouth_state_leniently(self):
        text = (ROOT / "tools/facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertIn('if mouth_state not in ("open", "closed") or provider != "local":', text)
        self.assertIn('"mouthState": mouth_state', text)
        self.assertIn('"expression_lock": os.environ.get("RETAKE_REDRAW_EXPRESSION_LOCK") == "1"', text)
        self.assertIn("X-Retake-Redraw-Eyewear-Shadow, X-Retake-Redraw-Expression-Lock, ", text)


class RestorationAuditTests(unittest.TestCase):
    def test_header(self):
        self.assertEqual(server.restoration_identity_header([]), "v1;applied=0")
        header = server.restoration_identity_header([("mouth", .7012, .7004), ("eyes", .7004, .7006)])
        self.assertEqual(header, "v1;applied=2;total=-0.0006;mouth=-0.0008;eyes=+0.0002")
        # an unmeasured previous score is skipped, never counted as zero loss
        self.assertEqual(server.restoration_identity_header([("lips", None, .7)]), "v1;applied=0")

    def test_every_accepted_restoration_is_audited(self):
        text = (ROOT / "tools/facefusion_local_server.py").read_text(encoding="utf-8")
        for label in ("mouth", "eyes", "gaze", "lips", "beard", "self"):
            self.assertIn(f'restoration_audit.append(("{label}", result_similarity, value))', text)
        self.assertIn('"X-Retake-Restoration-Identity": restoration_identity_header(restoration_audit)[:160]', text)
        self.assertIn("X-Retake-Hair-Match, X-Retake-Restoration-Identity, ", text)

    def test_validator_lists_the_flag(self):
        from tools import retake_full_validation as validator
        self.assertIn("expression_lock", dict(validator.FLAGS))


if __name__ == "__main__":
    unittest.main()
