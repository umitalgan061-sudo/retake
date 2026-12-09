import unittest
import numpy as np
from tools.finishing_search import finishing_variants, select_measured_finish


class FinishingSearchTest(unittest.TestCase):
    def test_strengths_keep_extent_and_original_pixels(self):
        base=np.full((32,32,4),120,np.uint8)
        base[:,:,3]=0
        base[8:24,8:24,3]=1
        proposal=base.copy()
        proposal[8:24,8:24,:3]=140
        variants=finishing_variants(base,proposal)
        self.assertEqual([s for s,_ in variants],[.35,.65,1.])
        for strength,pixels in variants:
            np.testing.assert_array_equal(pixels[:,:,3],base[:,:,3])
            np.testing.assert_array_equal(pixels[base[:,:,3]==0],base[base[:,:,3]==0])
            self.assertEqual(int(pixels[12,12,0]),round(120+20*strength))
        self.assertEqual(int(base[12,12,0]),120)

    def test_bad_extent_and_duplicate_pixels_rejected(self):
        base=np.full((20,20,4),128,np.uint8)
        base[0,:,3]=0
        proposal=base.copy()
        proposal[0,0,0]=99
        self.assertEqual(finishing_variants(base,proposal),[])
        proposal=base.copy()
        proposal[1,1,3]=0
        self.assertEqual(finishing_variants(base,proposal),[])
        self.assertEqual(finishing_variants(base,base),[])

    def test_quality_selection_never_spends_identity_floor(self):
        rows=[("unsafe",1.,10.,.831),("good",.65,4.,.844),
              ("weak",.35,1.,.845),("invalid",1.,float("nan"),.99),
              ("unmeasured",1.,6.,None)]
        self.assertEqual(select_measured_finish(rows,.840,.845,minimum_gain=2.)[0],"good")
        self.assertIsNone(select_measured_finish(rows,.85,.845,minimum_gain=2.))
