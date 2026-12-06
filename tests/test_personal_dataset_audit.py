import hashlib
import json
import tempfile
import unittest
from pathlib import Path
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
        for i,n in enumerate(names): (self.primary/n).write_bytes(f"primary-{i}".encode())
        (self.primary/"manifest.json").write_text(json.dumps({"images":names}))
        self.rows=[]
        for i,(slot,t,q) in enumerate([("front-1",0,100),("front-1",.1,90),("front-1",1,80),("front-1",2,70),("rear-1",3,1000),("left-30",4,40)]):
            name=f"frame-{i:04}.jpeg"; data=f"frame-{i}".encode()
            (self.dense/name).write_bytes(data)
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
        (self.validation/"duplicate.jpg").write_bytes(b"other")
        self.assertFalse(audit(self.primary,self.dense,self.validation)["validationReady"])
    def test_holdout_rejects_even_unused_video_frame(self):
        (self.validation/"unused.jpeg").write_bytes((self.dense/"frame-0004.jpeg").read_bytes())
        with self.assertRaises(ValueError): audit(self.primary,self.dense,self.validation)
    def test_actual_published_catalog(self):
        root=Path(__file__).resolve().parents[1]
        report=audit(root/"reference-faces",root/"head-references"/"dense")
        self.assertEqual(report["primary"],25)
        self.assertGreater(report["supplementalCandidates"],0)
        self.assertLessEqual(report["supplementalCandidates"],12)

if __name__=="__main__":
    unittest.main()
