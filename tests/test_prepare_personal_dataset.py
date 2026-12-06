import unittest
import tempfile
import json
import hashlib
from pathlib import Path
from tools.prepare_personal_dataset import select_verified, prepare

class DatasetPreparationTest(unittest.TestCase):
    def test_only_coherent_supplemental_faces_are_selected(self):
        primary=[Path(str(i)) for i in range(25)]
        extra=[Path("valid"),Path("wrong"),Path("multiple")]
        def embed(p):
            if p.name=="multiple":raise RuntimeError("multiple faces")
            return [0,1,0] if p.name=="wrong" else [1,0,0]
        accepted,report=select_verified(primary,extra,embed)
        self.assertEqual(accepted,extra[:1])
        self.assertEqual(report["supplementalRejected"],2)
        self.assertFalse(report["trainingStarted"])
        self.assertFalse(report["automaticActivation"])
    def test_original_identity_conflict_blocks_preparation(self):
        primary=[Path(str(i)) for i in range(25)]
        with self.assertRaises(ValueError):
            select_verified(primary,[],lambda p:[0,1] if p.name=="0" else [1,0])
    def test_prepared_directory_preserves_originals_and_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); original=root/"original"; dense=root/"dense"
            original.mkdir(); dense.mkdir()
            names=[f"{i}.jpeg" for i in range(25)]
            for i,name in enumerate(names):(original/name).write_bytes(f"original-{i}".encode())
            (original/"manifest.json").write_text(json.dumps({"images":names}))
            data=b"extra"; (dense/"frame-0001.jpeg").write_bytes(data)
            (dense/"manifest.json").write_text(json.dumps({"version":1,"entries":[{"file":"frame-0001.jpeg","slot":"front-1","sha256":hashlib.sha256(data).hexdigest(),"size":len(data),"timeApproxSeconds":1,"sharpness":10}]}))
            output=root/"local-training"
            report=prepare(original,dense,output,lambda p:[1,0])
            self.assertEqual(report["supplementalAccepted"],1)
            self.assertEqual(len(list(output.glob("*.jpeg"))),26)
            with self.assertRaises(ValueError):prepare(original,dense,output,lambda p:[1,0])
            self.assertEqual(len(list(original.glob("*.jpeg"))),25)
if __name__=="__main__":unittest.main()
