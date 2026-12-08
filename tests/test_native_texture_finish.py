import unittest
import numpy as np
import cv2
from tools.native_texture_finish import native_texture_candidate

class NativeTextureTest(unittest.TestCase):
    def test_changes_only_inside_native_matte_and_preserves_alpha(self):
        rng=np.random.default_rng(26)
        base=np.clip(130+rng.normal(0,5,(160,160,1)),0,255).astype(np.uint8)
        face=np.repeat(base,3,axis=2)
        original=np.repeat(np.clip(130+(base.astype(np.float32)-130)*1.8,0,255).astype(np.uint8),3,axis=2)
        alpha=np.zeros((160,160),np.uint8); alpha[15:145,15:145]=255
        composite=np.dstack((face,alpha))
        out=native_texture_candidate(original,composite,dict(x=10,y=10,width=140,height=140),"skin")
        self.assertIsNotNone(out)
        np.testing.assert_array_equal(out[:,:,3],alpha)
        np.testing.assert_array_equal(out[alpha==0],composite[alpha==0])
        self.assertTrue(np.any(out!=composite))
        self.assertLessEqual(np.abs(out[:,:,:3].astype(int)-face.astype(int)).max(),5)

    def test_small_or_flat_texture_is_not_invented(self):
        face=np.full((100,100,3),130,np.uint8)
        result=np.dstack((face,np.full((100,100),255,np.uint8)))
        self.assertIsNone(native_texture_candidate(face,result,dict(x=0,y=0,width=100,height=100),"skin"))
        self.assertIsNone(native_texture_candidate(face,result,dict(x=0,y=0,width=20,height=20),"lower"))
