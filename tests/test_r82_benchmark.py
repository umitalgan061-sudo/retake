import unittest
from tools import quality_benchmark as qb
from tests.test_r80_benchmark import build, EXTRA

class ResultProvenanceTest(unittest.TestCase):
    def test_polish_cannot_reuse_native_proof(self):
        r=build(EXTRA+"browser-chain: redraw-polish\n")
        self.assertIsNone(r["metrics"]["native_changed_pixels"])
    def test_shell_is_validated_and_never_guessed(self):
        self.assertIsNone(build()["web_shell"])
        self.assertIsNone(build(EXTRA+"browser-result-shell: C:/private/file\n")["web_shell"])
        self.assertEqual(build(EXTRA+"browser-result-shell: retake-shell-v85\n")["web_shell"],"retake-shell-v85")
    def test_same_engine_web_comparison_excludes_unknown_shell_and_other_engine(self):
        first=build(EXTRA+"browser-result-shell: retake-shell-v84\n")
        second=build(EXTRA+"browser-result-shell: retake-shell-v85\n")
        wrong=build(EXTRA+"browser-result-shell: retake-shell-v85\n",revision="r55")
        result=qb.compare_web([first,second,wrong,build()],first["revision"],"retake-shell-v84","retake-shell-v85")
        self.assertIn("Kayıt: 1 eski · 1 yeni",result)
        self.assertIn("Motor sabit:",result)
        with self.assertRaises(ValueError):
            qb.compare_web([first],first["revision"],"retake-shell-v84","retake-shell-v84")
