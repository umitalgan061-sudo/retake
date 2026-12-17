import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import numpy as np
from tools import generative_portrait as g, calibration_lab as lab
from tools import photo_naturalness as n

class GrainRepairTest(unittest.TestCase):
    def setUp(self):
        self.scene=Image.new("RGB",(128,128),(90,90,90))
        self.candidate=Image.new("RGB",(128,128),(100,100,100))
        self.bounds={"x":32,"y":32,"width":64,"height":64}
        self.box=(16,16,112,112)
        self.crop=(0,0,128,128)
        self.face=[32,32,96,96]
        self.points=[[45,45],[80,45],[64,64],[48,80],[79,80]]
    def test_proposal_restricts_pixels_to_ellipse_and_other_faces(self):
        def propose(original,composite,bounds,**kwargs):
            out=composite.copy();out[:,:,:3]=101;return out
        old={"checks":dict.fromkeys(n.WEIGHTS,70),"errors":{"grain":1}}
        new={"checks":{**old["checks"],"grain":71},"errors":{"grain":.9}}
        other={"x":58,"y":58,"width":12,"height":12}
        with patch.object(n,"face_change_mask",return_value=np.ones((128,128),np.uint8)),patch.object(n,"grain_match_candidate",side_effect=propose),patch.object(n,"naturalness",side_effect=[old,new]):
            result,status,gain=g.grain_repair_proposal(self.scene,self.candidate,self.bounds,self.box,self.crop,[other])
        self.assertEqual(status,"proposal")
        self.assertEqual(gain,(70,71))
        self.assertEqual(result.getpixel((16,16)),(100,100,100))
        self.assertEqual(result.getpixel((63,63)),(100,100,100))
        self.assertEqual(result.getpixel((48,48)),(101,101,101))
    def test_transaction_rejects_identity_and_geometry_regression(self):
        fixed=self.candidate.copy();fixed.putpixel((64,64),(101,101,101))
        with tempfile.TemporaryDirectory() as d,patch.object(g,"grain_repair_proposal",return_value=(fixed,"proposal",(70,71))):
            kw=dict(centroid=[1],old_score=.7,old_crop_score=.7,source_box=self.face,
                crop=self.crop,old_box=self.face,old_points=self.points,temp_dir=Path(d))
            for scores,points,expected in [([.69],self.points,"identity"),([.7],[[x+3,y] for x,y in self.points],"geometry"),([.7],self.points,"accepted")]:
                result,status=g.checked_grain_repair(self.scene,self.candidate,self.bounds,self.box,[],
                    score=lambda *args:scores,measure_faces=lambda *args:([.7],[self.face],[points]),**kw)
                self.assertEqual(status,expected)
                self.assertEqual(result is not None,expected=="accepted")
    def test_calibration(self):
        self.assertTrue(lab.valid_variant("grain"))
        self.assertEqual(lab.PROFILES["grain"],("grain",3))
        self.assertEqual(lab.grain_gain("v1;before=70.0;after=71.5"),1.5)
        self.assertIsNone(lab.grain_gain("v1;before=80.0;after=70.0"))
