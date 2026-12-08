import unittest
import numpy as np
from tools.paired_quality_gate import outside_error, compare_scores, binary_mask, nearby_outside_error

def row(**kw):
    return dict(baselineIdentity=.75,candidateIdentity=.77,
                baselineOutsideMean=0,candidateOutsideMean=0,
                baselineOutsideChanged=0,candidateOutsideChanged=0,**{}) | kw

class PairedQualityGateTest(unittest.TestCase):
    def test_binary_mask_rejects_ambiguous_pixels(self):
        np.testing.assert_array_equal(binary_mask(np.array([[0,255]],dtype=np.uint8)), [[False,True]])
        for value in (1,127,128,254):
            with self.assertRaises(ValueError):
                binary_mask(np.array([[0,value,255]],dtype=np.uint8))
        with self.assertRaises(ValueError):
            binary_mask(np.zeros((2,2,3),dtype=np.uint8))
    def test_mask_protects_outside_pixels(self):
        a=np.zeros((10,10,3),dtype=np.uint8); b=a.copy()
        m=np.zeros((10,10),dtype=bool);m[1:9,1:9]=True
        b[m]=255
        self.assertEqual(outside_error(a,b,m),(0,0))
        b[0,0]=255
        mean,frac=outside_error(a,b,m)
        self.assertGreater(mean,0)
        self.assertGreater(frac,0)
        with self.assertRaises(ValueError):outside_error(a,b,np.ones((10,10),dtype=bool))
    def test_small_mask_and_local_leak(self):
        a=np.zeros((1000,1500,3),dtype=np.uint8); b=a.copy()
        mask=np.zeros(a.shape[:2],dtype=bool); mask[300:390,700:780]=True
        self.assertLess(mask.mean(),.01)
        b[mask]=200
        self.assertEqual(outside_error(a,b,mask),(0,0))
        b[299,700:780]=200
        global_mean,_=outside_error(a,b,mask)
        ring_mean,_=nearby_outside_error(a,b,mask)
        self.assertGreater(ring_mean,global_mean*10)
        with self.assertRaises(ValueError):
            outside_error(a,b,np.zeros_like(mask))
        tiny=mask.copy(); tiny[:]=False; tiny[0,0]=True
        with self.assertRaises(ValueError): outside_error(a,b,tiny)

    def test_improvement_is_not_automatic_activation(self):
        report=compare_scores([row() for _ in range(8)])
        self.assertTrue(report["numericalGatePassed"])
        self.assertFalse(report["automaticActivation"])
        self.assertTrue(report["visualReviewRequired"])
    def test_reject_regression_and_missing_score(self):
        good=[row() for _ in range(7)]
        for bad in [row(candidateIdentity=.60),row(candidateOutsideChanged=.02),row(candidateOutsideMean=1)]:
            self.assertFalse(compare_scores(good+[bad])["numericalGatePassed"])
        for bad in [row(candidateIdentity=float("nan")),row(candidateIdentity=None)]:
            with self.assertRaises(ValueError):compare_scores(good+[bad])
        with self.assertRaises(ValueError):compare_scores(good)
    def test_no_change_is_not_a_quality_gain(self):
        self.assertFalse(compare_scores([row(candidateIdentity=.75) for _ in range(8)])["numericalGatePassed"])
if __name__=="__main__":
    unittest.main()
