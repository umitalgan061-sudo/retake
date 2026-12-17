import unittest
from tests.test_r80_benchmark import build, EXTRA

class NativeEvidenceTest(unittest.TestCase):
    def test_engine_copy_not_native_proof(self):
        metrics=build(EXTRA+"browser-redraw-native-output: engine-copy\n")["metrics"]
        self.assertIsNone(metrics["native_changed_pixels"])
    def test_fractional_pixel_count_rejected(self):
        metrics=build(EXTRA.replace("checked=10000","checked=10000.5"))["metrics"]
        self.assertIsNone(metrics["native_protected_pixels"])
    def test_verified_native_remains_measured(self):
        metrics=build(EXTRA+"browser-redraw-native-output: verified-native\n")["metrics"]
        self.assertEqual(metrics["native_changed_pixels"],0)
