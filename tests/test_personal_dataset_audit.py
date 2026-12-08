import hashlib
import json
import tempfile
import unittest
from pathlib import Path
import numpy as np
from PIL import Image
from tools.personal_dataset_audit import audit, dense_candidates

class PersonalDatasetAuditTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name)
        self.primary=root/"original"
        self.dense=root/"dense"
        self.validation=root/"holdout"
        for p in (self.primary,self.dense,self.validation): p.mkdir()
        names=[f"{i}.jpeg" for i in range(25)]
        for i,n in enumerate(names):
            Image.fromarray(np.random.default_rng(i).integers(0,256,(64,64,3),dtype=np.uint8)).save(self.primary/n)
        (self.primary/"manifest.json").write_text(json.dumps({"images":names}))
        self.rows=[]
        for i,(slot,t,q) in enumerate([("front-1",0,100),("front-1",.1,90),("front-1",1,80),("front-1",2,70),("rear-1",3,1000),("left-30",4,40)]):
            name=f"frame-{i:04}.jpeg"
            Image.fromarray(np.random.default_rng(100+i).integers(0,256,(64,64,3),dtype=np.uint8)).save(self.dense/name)
            data=(self.dense/name).read_bytes()
            self.rows.append(dict(file=name,slot=slot,sha256=hashlib.sha256(data).hexdigest(),size=len(data),timeApproxSeconds=t,sharpness=q))
        self.write_manifest()
    def write_manifest(self):
        (self.dense/"manifest.json").write_text(json.dumps(dict(version=1,entries=self.rows)))
    def test_diverse_candidates_without_rear(self):
        self.assertEqual([p.name for p in dense_candidates(self.dense)],["frame-0000.jpeg","frame-0002.jpeg","frame-0005.jpeg"])
        report=audit(self.primary,self.dense)
        self.assertEqual(report["primary"],25)
        self.assertEqual(report["supplementalCandidates"],3)
        self.assertFalse(report["validationReady"])
        self.assertFalse(report["trainingStarted"])
    def test_corrupt_even_unused_rear_rejected(self):
        (self.dense/"frame-0004.jpeg").write_bytes(b"bad")
        with self.assertRaises(ValueError): audit(self.primary,self.dense)
    def test_validation_not_automatically_independent(self):
        with self.assertRaises(ValueError): audit(self.primary,self.dense,self.primary)
        (self.validation/"duplicate.jpg").write_bytes((self.primary/"0.jpeg").read_bytes())
        with self.assertRaises(ValueError): audit(self.primary,self.dense,self.validation)
        Image.fromarray(np.random.default_rng(1000).integers(0,256,(64,64,3),dtype=np.uint8)).save(self.validation/"duplicate.jpg")
        self.assertFalse(audit(self.primary,self.dense,self.validation)["validationReady"])
    def test_holdout_rejects_even_unused_video_frame(self):
        (self.validation/"unused.jpeg").write_bytes((self.dense/"frame-0004.jpeg").read_bytes())
        with self.assertRaises(ValueError): audit(self.primary,self.dense,self.validation)
    def test_holdout_rejects_recompressed_and_resized_reference(self):
        # A different byte digest is not a different capture.
        source=self.primary/"0.jpeg"
        duplicate=self.validation/"recompressed.jpg"
        with Image.open(source) as image:
            image.resize((128,128)).save(duplicate,quality=82)
        self.assertNotEqual(source.read_bytes(),duplicate.read_bytes())
        with self.assertRaisesRegex(ValueError,"visual near-duplicate"):
            audit(self.primary,self.dense,self.validation)

    def test_actual_published_catalog(self):
        root=Path(__file__).resolve().parents[1]
        report=audit(root/"reference-faces",root/"head-references"/"dense")
        self.assertEqual(report["primary"],25)
        self.assertGreater(report["supplementalCandidates"],0)
        self.assertLessEqual(report["supplementalCandidates"],12)

if __name__=="__main__":
    unittest.main()
