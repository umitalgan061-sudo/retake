import unittest
from tools import quality_benchmark as qb
from tests.test_r55_quality_benchmark import REPORT

EXTRA = """browser-redraw-rank: 2
x-retake-redraw-gaze: v1;photo=-0.62;1:+0.05;2:-0.55
browser-redraw-eyewear-shadow: v1;mode=shadow;photo=20,10,5;1:12,6,2;2:5,0,1
x-retake-redraw-pose: v1;photo=+0.04,-4.8,0.37,0.37;1:+0.01,+4.7,+0.02,-0.02;2:+0.12,+1.0,+0.01,+0.01
x-retake-redraw-proportions: v1;photo=0.70,0.50;1:1.00,+0.00;2:1.12,+0.02
x-retake-redraw-tone: v1;da=+3.0;db=+0.0;shift=redder;applied=0
browser-redraw-worker-timing: v1;input=1.000;load=30.000;inference=150.000;encode=2.000
browser-redraw-native-proof: v1;checked=10000;changed=0;max=0
x-retake-ultra-plateau-shadow: v1;status=plateau;verified=24;peak=0.4628;target=0.8725;first=8
x-retake-resources: v1;cpu_mean=53;cpu_peak=96;util_mean=11
"""
def build(extra=EXTRA, depth="max", category="profile", revision="r54"):
    report=REPORT.replace("Sonuç ölçümleri:\n","Sonuç ölçümleri:\n"+extra).replace("derinlik: max","derinlik: "+depth).replace("20261216-r54","20261216-"+revision)
    return qb.build_record(report,"same-case",category,recorded_at=0)

class ExtendedBenchmarkTest(unittest.TestCase):
    def test_rank_and_optional_measurements(self):
        m=build()["metrics"]
        self.assertAlmostEqual(m["gaze_estimate_abs_delta"],.07)
        self.assertEqual(m["eye_dark_left_percent"],5)
        self.assertEqual(m["yaw_proxy_delta"],.12)
        self.assertEqual(m["face_aspect_ratio"],1.12)
        self.assertIsNone(m["tone_da"])
        self.assertEqual(m["flux_worker_load_seconds"],30)
        self.assertEqual(m["native_changed_pixels"],0)
        self.assertEqual(m["plateau_first_verified_round"],8)
        self.assertEqual(m["cpu_mean"],53)
    def test_missing_rank_and_invalid_pixel_evidence(self):
        m=build(EXTRA.replace("browser-redraw-rank: 2\n","").replace("changed=0;max=0","changed=10001;max=0"))["metrics"]
        self.assertIsNone(m["gaze_estimate_abs_delta"])
        self.assertIsNone(m["native_changed_pixels"])
    def test_different_depth_and_category_do_not_mix(self):
        records=[build(),build(depth="standard",revision="r55"),build(category="gaze",revision="r55")]
        text=qb.compare(records,"portrait-quality-20261216-r54","portrait-quality-20261216-r55")
        self.assertIn("## same-case (profile, max)",text)
        self.assertIn("## same-case (profile, standard)",text)
        self.assertIn("## same-case (gaze, max)",text)
        self.assertNotIn("Kayıt: 1 eski · 1 yeni",text)
