import unittest
from tests.test_r80_benchmark import build, EXTRA

class ReferenceCoverageTest(unittest.TestCase):
    def test_aggregate_only(self):
        r=build(EXTRA+"browser-redraw-reference-coverage: v1;available=25;selected=4;pose=25;selected_pose=4;quality=25;shadow_overlap=3\n")
        self.assertEqual(r["metrics"]["reference_selected"],4)
        self.assertEqual(r["metrics"]["reference_shadow_overlap"],3)
    def test_inconsistent_evidence(self):
        r=build(EXTRA+"browser-redraw-reference-coverage: v1;available=4;selected=5;pose=4;selected_pose=5;quality=4;shadow_overlap=3\n")
        self.assertIsNone(r["metrics"]["reference_selected"])
        self.assertIsNone(r["metrics"]["reference_shadow_overlap"])
    def test_missing_pose_is_not_zero_overlap(self):
        r=build(EXTRA+"browser-redraw-reference-coverage: v1;available=4;selected=2;pose=0;selected_pose=0;quality=4;shadow_overlap=na\n")
        self.assertEqual(r["metrics"]["reference_pose_known"],0)
        self.assertIsNone(r["metrics"]["reference_shadow_overlap"])
