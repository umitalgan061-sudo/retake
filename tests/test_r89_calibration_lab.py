import unittest
import tempfile
from pathlib import Path
import zlib
import json
import io
from PIL import Image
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
        buffer=io.BytesIO(); Image.new("RGB",(64,64)).save(buffer,"PNG")
        png=buffer.getvalue()
        def request(path,token,body=None,ctype=None):
            calls.append((path,body))
            if path=="/api/generate":
                self.assertIn(b'"provider": "local"',body)
                self.assertIn(b'"calibrationVariant": "tone"',body)
                return 202,{},b'{"job_id":"test-job-1","generative":true}'
            if path.endswith("/result"):
                return 200,{"X-Retake-Quality-Revision":"r89","X-Retake-Calibration-Variant":"tone","X-Retake-Similarity":"0.5","X-Retake-Generative-Provider":"local","X-Retake-Generative-Attempt":"0","X-Retake-Generative-Model":"flux-test","X-Retake-Redraw-Box":"v1;scene=64x64;box=1,2,40,50;mask=ellipse","X-Retake-Redraw-Outside":"v1;candidates=2;changed=0;max=0"},png
            return 200,{},b'{"status":"done"}'
        result=lab.run_job("secret",[("target","image/png",b"fixture")],{"provider":"local"},"tone",0,"r89",request=request)
        self.assertEqual(result["cosine"],.5)
        self.assertNotIn("secret",str(result))
        with self.assertRaises(ValueError):lab.run_job("secret",[],{"provider":"local"},"tone",0,"wrong",request=request)
    def test_no_remote_endpoint_or_unknown_status(self):
        with self.assertRaises(ValueError):lab.local_request("https://example.com","")
        self.assertIsNone(lab.safe_status("private/path"))

    def test_real_png_manifest_and_semantic_fraction(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for i in range(26):
                Image.new("RGB",(64,64),(i,20,40)).save(root/(str(i)+".png"))
            manifest={"case":"fixture","target":"25.png","references":[str(i)+".png" for i in range(25)],
                "generative_references":["0.png","1.png"],"faceBounds":{"x":10,"y":10,"width":40,"height":40},
                "protectFaces":[]}
            (root/"case.json").write_text(json.dumps(manifest),encoding="utf-8")
            case,files,meta=lab.load_case(root,"case.json")
            self.assertEqual(case,"fixture")
            self.assertEqual(len(files),28)
            self.assertEqual(meta["targetSize"],{"width":64,"height":64})
        self.assertEqual(lab.semantic_glasses_fraction("v1;photo=na;1:100,10,80,5"),.1)
        self.assertIsNone(lab.semantic_glasses_fraction("v1;photo=na;1:100,50,80,5"))

    def test_r91_actual_png_and_receipt(self):
        buffer=io.BytesIO()
        Image.new("RGB",(64,64)).save(buffer,"PNG")
        png=buffer.getvalue()
        headers={"x-retake-generative-provider":"local","x-retake-generative-attempt":"1",
                 "x-retake-generative-model":"flux-test",
                 "x-retake-redraw-box":"v1;scene=64x64;box=1,2,40,50;mask=ellipse"}
        self.assertEqual(lab.validate_result_png(png,headers,1),(64,64,"flux-test"))
        for raw,changes,attempt in (
            (png[:8],{},1),(png[:40],{},1),(png,{},2),
            (png,{"x-retake-generative-provider":"remote"},1),
            (png,{"x-retake-redraw-box":"v1;scene=63x64;box=1,2,40,50;mask=ellipse"},1),
            (png,{"x-retake-redraw-box":"v1;scene=64x64;box=1,2,65,50;mask=ellipse"},1)):
            with self.subTest(changes=changes,attempt=attempt):
                with self.assertRaises(ValueError):
                    lab.validate_result_png(raw,{**headers,**changes},attempt)
        self.assertEqual(lab.outside_evidence("v1;candidates=2;changed=0;max=0"),"unchanged")
        self.assertEqual(lab.outside_evidence("v1;candidates=2;changed=4;max=15"),"changed")
        self.assertEqual(lab.outside_evidence("v1;candidates=2;changed=4;max=0"),"unmeasured")
        self.assertEqual(lab.outside_evidence(None),"unmeasured")

    def test_r91_pairs_do_not_mix_models_or_attempts(self):
        base={"variant":"baseline","case":"fixture","attempt":0,"revision":"r89","seeds":[1,2],
              "model":"flux-test","png_width":64,"png_height":64,"engine_scope":"motor-only",
              "status":"measured","cosine":.5,"seconds":10,"outside_evidence":"unchanged"}
        variant={**base,"variant":"tone","cosine":.6,"seconds":12}
        delta=lab.paired_delta(variant,base)
        self.assertEqual(delta["cosine_delta"],.1)
        self.assertEqual(delta["seconds_delta"],2)
        self.assertIsNone(delta["semantic_glasses_fraction_delta"])
        self.assertEqual(delta["decision"],"none")
        for changed in ({"model":"other"},{"attempt":1},{"png_width":32},{"status":"identity-unmeasured"}):
            with self.assertRaises(ValueError):
                lab.paired_delta(base,{**variant,**changed})
