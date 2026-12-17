import tempfile
import unittest
import zlib
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from PIL import Image
from tools import semantic_head_parser as p

class FakeSession:
    def get_inputs(self): return [SimpleNamespace(name="input")]
    def run(self,_,inputs):
        self.input=inputs["input"]
        data=np.zeros((1,19,64,64),np.float32)
        data[:,1]=1
        data[:,6,28:34,20:44]=2
        return [data]

class SemanticParserTest(unittest.TestCase):
    def test_verified_asset_only(self):
        with tempfile.TemporaryDirectory() as folder:
            model=Path(folder)/".assets/models/bisenet_resnet_34.onnx"
            model.parent.mkdir(parents=True)
            model.write_bytes(b"test asset")
            self.assertIsNone(p.checked_model(folder))
            model.with_suffix(".hash").write_text(format(zlib.crc32(b"test asset"),"08x"))
            self.assertEqual(p.checked_model(folder),model)
            model.write_bytes(b"changed")
            self.assertIsNone(p.checked_model(folder))
    def test_alignment_and_mask(self):
        image=Image.new("RGB",(512,512),(180,150,130))
        points=np.array(p.FFHQ)*512
        session=FakeSession()
        result=p.semantic_masks(image,points,session)
        self.assertIsNotNone(result)
        self.assertEqual(session.input.shape,(1,3,512,512))
        n,g,k,e=p.coverage(result)
        self.assertGreater(g,0)
        self.assertEqual(n,g+k)
        self.assertEqual(e,0)
        self.assertNotIn("hair",result["regions"])
        self.assertIsNone(p.semantic_masks(image,None,session))
        self.assertIsNone(p.semantic_masks(image,points/100,session))
        self.assertIn(";1:na",p.semantic_header((n,g,k,e),[None]))
    def test_unknown_contract_abstains(self):
        session=FakeSession()
        session.run=lambda *_:[np.zeros((1,2,64,64),np.float32)]
        self.assertIsNone(p.semantic_masks(Image.new("RGB",(512,512)),np.array(p.FFHQ)*512,session))
