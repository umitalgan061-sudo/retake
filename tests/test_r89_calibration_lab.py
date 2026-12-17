import unittest
import tempfile
from pathlib import Path
import zlib
import json
from tools import calibration_lab as lab

class CalibrationLabTest(unittest.TestCase):
    def test_pairs_same_seed_and_alternating(self):
        self.assertEqual(lab.matched_schedule("tone",2),[(0,"baseline"),(0,"tone"),(1,"tone"),(1,"baseline")])
        for v,n in (("baseline",1),("cloud",1),("tone",4)):
            with self.assertRaises(ValueError):lab.matched_schedule(v,n)
    def test_integrity_and_private_boundary(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            folder=root/".assets"/"models";folder.mkdir(parents=True)
            for name in lab.REQUIRED_MODELS:
                asset=folder/(name+".onnx");asset.write_bytes(b"fixture")
                asset.with_suffix(".hash").write_text(format(zlib.crc32(b"fixture"),"08x"))
            self.assertTrue(all(v=="verified" for v in lab.model_integrity(root).values()))
            asset.write_bytes(b"changed")
            self.assertEqual(lab.model_integrity(root)[name],"invalid")
            with self.assertRaises((ValueError,OSError)):lab.private_file(root,"../missing")
        with self.assertRaises(ValueError):lab.private_root(lab.ROOT)
    def test_matched_engine_job_and_provenance(self):
        calls=[]
        def request(path,token,body=None,ctype=None):
            calls.append((path,body))
            if path=="/api/generate":
                self.assertIn(b'"provider": "local"',body)
                self.assertIn(b'"calibrationVariant": "tone"',body)
                return 202,{},b'{"job_id":"test-job-1","generative":true}'
            if path.endswith("/result"):
                return 200,{"X-Retake-Quality-Revision":"r89","X-Retake-Calibration-Variant":"tone","X-Retake-Similarity":"0.5"},b"\x89PNG\r\n\x1a\n"
            return 200,{},b'{"status":"done"}'
        result=lab.run_job("secret",[("target","image/png",b"fixture")],{"provider":"local"},"tone",0,"r89",request=request)
        self.assertEqual(result["cosine"],.5)
        self.assertNotIn("secret",str(result))
        with self.assertRaises(ValueError):lab.run_job("secret",[],{"provider":"local"},"tone",0,"wrong",request=request)
    def test_no_remote_endpoint_or_unknown_status(self):
        with self.assertRaises(ValueError):lab.local_request("https://example.com","")
        self.assertIsNone(lab.safe_status("private/path"))
