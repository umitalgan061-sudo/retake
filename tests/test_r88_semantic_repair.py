import unittest
import numpy as np
from PIL import Image
from tools import semantic_head_parser as p

def masks(glasses=True, affine=None):
    regions={name:np.zeros((512,512),bool) for name in p.REGIONS}
    regions["skin"][:]=True
    if glasses:
        regions["skin"][240:244,140:180]=False
        regions["glasses"][240:244,140:180]=True
    return {"regions":regions,"valid":np.ones((512,512),bool),
            "affine":np.array([[1.,0,0],[0,1.,0]]) if affine is None else affine}

class SemanticRepairTest(unittest.TestCase):
    def test_inverse_affine(self):
        m=masks(affine=np.array([[1.,0,10],[0,1.,20]]))
        out=p.project_region(m,["glasses"],(512,512))
        self.assertEqual(out.sum(),160)
        self.assertTrue(out[220,130])
        self.assertFalse(out[240,140])
        self.assertIsNone(p.project_region(m,["hair"],(512,512)))
        self.assertIsNone(p.project_region(m,["glasses"],(99999,512)))
    def test_donor_pixels_only_in_measured_mask(self):
        target=Image.new("RGB",(512,512),(20,20,20))
        donor=Image.new("RGB",(512,512),(180,130,90))
        fixed,allowed=p.donor_glasses_patch(target,donor,masks(),masks(False))
        changed=np.any(np.asarray(fixed)!=np.asarray(target),axis=2)
        self.assertGreater(changed.sum(),0)
        self.assertFalse((changed&~allowed).any())
        self.assertIsNone(p.donor_glasses_patch(target,donor,masks(),masks()))
        self.assertIsNone(p.donor_glasses_patch(target,donor,masks(False),masks(False)))
    def test_protected_eye_and_unknown_donor(self):
        target=Image.new("RGB",(512,512),(20,20,20))
        donor=Image.new("RGB",(512,512),(180,130,90))
        m=masks();m["regions"]["left-eye"][240:244,140:180]=True
        self.assertIsNone(p.donor_glasses_patch(target,donor,m,masks(False)))
        unknown=masks(False);unknown["regions"]["skin"][240:244,140:180]=False
        self.assertIsNone(p.donor_glasses_patch(target,donor,masks(),unknown))
