import unittest
import cv2
import numpy as np
from tools.portrait_evidence import reference_evidence, format_evidence
from tools.lower_face_transfer import zoned_transfer_amount, MOUSTACHE
from tools.ultra_mode import identity_aspiration, needs_extra_finalist, prefer_ultra_candidate
from tools import facefusion_local_server as srv


def mesh():
    pts=np.zeros((478,2),np.float32)
    pts[234]=[20,65];pts[454]=[120,65];pts[10]=[70,20];pts[152]=[70,130]
    return pts


class PortraitEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.b=dict(x=20,y=20,width=100,height=110)
        self.base=np.full((160,160,3),140,np.uint8)
        self.edited=self.base.copy()
        rng=np.random.default_rng(7)
        self.edited[100:120,42:100]=rng.integers(75,145,(20,58,1),dtype=np.uint8)

    def test_smooth_source_still_has_absolute_lower_face_evidence(self):
        result,fit=reference_evidence(self.base,self.edited,self.b)
        self.assertIsNone(fit)
        self.assertLess(result["lower_face"][0],1e-3)
        self.assertGreater(result["lower_face"][1],0)
        self.assertIn("lower_face:0.00>",format_evidence(result))

    def test_reference_fit_uses_actual_pixels_and_two_valid_refs(self):
        refs=[(self.edited,mesh()),(self.edited.copy(),mesh())]
        _,good=reference_evidence(self.base,self.edited,self.b,mesh(),refs)
        _,bad=reference_evidence(self.base,self.base,self.b,mesh(),refs)
        self.assertIsNotNone(good)
        self.assertGreater(good,bad)
        self.assertAlmostEqual(good,1.)
        self.assertIsNone(reference_evidence(self.base,self.edited,self.b,mesh(),refs[:1])[1])
        self.assertIsNone(reference_evidence(self.base,self.edited,self.b,None,refs)[1])

    def test_independent_moustache_and_jaw_strengths_never_escape_mask(self):
        pts=np.zeros((478,2),np.float32)
        for idx,xy in zip(MOUSTACHE,[(30,30),(40,30),(50,30),(50,40),(45,45),(40,45),(30,40),(30,35)]):
            pts[idx]=xy
        mask=np.zeros((100,100),np.float32);mask[20:80,20:80]=1
        amount=zoned_transfer_amount(mask,pts,100,.5,1.25,.8)
        self.assertGreater(amount[37,40],amount[70,40])
        self.assertEqual(float(amount[0,0]),0)
        self.assertLessEqual(float(amount.max()),1)

    def test_photo_level_is_the_search_target_when_available(self):
        h={"X-Retake-Similarity":".832","X-Retake-Identity-Median-Similarity":".766","X-Retake-Identity-Photo-Level":".89"}
        self.assertAlmostEqual(identity_aspiration(h),.87)
        self.assertTrue(needs_extra_finalist(h))
        self.assertFalse(needs_extra_finalist({**h,"X-Retake-Similarity":".88"}))

    def test_reference_appearance_breaks_only_measured_near_ties(self):
        h={"X-Retake-Similarity":".832","X-Retake-Reference-Appearance":".6"}
        better={**h,"X-Retake-Reference-Appearance":".9"}
        self.assertTrue(prefer_ultra_candidate(better,h))
        self.assertFalse(prefer_ultra_candidate({**better,"X-Retake-Similarity":".80"},h))
        self.assertFalse(prefer_ultra_candidate({**h,"X-Retake-Reference-Appearance":"nan"},h))

    def test_jury_does_not_regress_a_sufficient_winner(self):
        h={"X-Retake-Similarity":".871","X-Retake-Identity-Photo-Level":".89","X-Retake-Detail-Gate":"passed"}
        below={**h,"X-Retake-Similarity":".869"}
        self.assertEqual(len(srv.judge_pool(b"a",h,1,[(b"b",below,2)],.871)),1)


    def test_distinct_finalist_roles_preserve_measured_peaks(self):
        def row(name,score,appearance,fine):
            return (name.encode(),{"X-Retake-Similarity":str(score),
                 "X-Retake-Reference-Appearance":str(appearance),
                 "X-Retake-Fine-Quality":str(fine),"X-Retake-Detail-Gate":"passed"},1)
        rows=[row("local",.83,.5,.5),row("regional",.829,.95,.5),
              row("fine",.829,.5,.95),row("repeat",.83,.6,.6)]
        pool=srv.judge_pool(*rows[0],rows,.83)
        self.assertEqual(pool[0][0],b"local")
        self.assertEqual({r[0] for r in pool},{b"local",b"regional",b"fine",b"repeat"})


    def test_expensive_realism_keeps_distinct_verified_regional_candidate(self):
        from tools.ultra_mode import finalist_specs
        base={"X-Retake-Similarity":".832","X-Retake-Reference-Appearance":".5","X-Retake-Fine-Quality":".5"}
        records=[((0,None),base),((1,None),{**base,"X-Retake-Similarity":".831","X-Retake-Reference-Appearance":".9"}),
                 ((2,None),{**base,"X-Retake-Similarity":".831","X-Retake-Fine-Quality":".9"}),
                 ((3,None),{**base,"X-Retake-Similarity":".80","X-Retake-Reference-Appearance":"1"})]
        self.assertEqual(finalist_specs(records,(0,None),.832,3),[(0,None),(1,None),(2,None)])

    def test_texture_orientation_is_not_invented_on_flat_input(self):
        from tools.portrait_evidence import describe_regions
        flat=np.full((96,96),120,np.float32)
        self.assertIsNone(describe_regions(flat)["chin"]["coherence"])
        stripes=np.tile(np.sin(np.arange(96)*.7)*30+120,(96,1)).astype(np.float32)
        self.assertGreater(describe_regions(stripes)["chin"]["coherence"],.9)

    def test_hidden_pixels_do_not_count_as_delivered_evidence(self):
        from tools.portrait_evidence import reference_evidence_file
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            a,b=Path(tmp)/"a.png",Path(tmp)/"b.png"
            cv2.imwrite(str(a),self.base)
            hidden=np.dstack((self.edited,np.zeros(self.base.shape[:2],np.uint8)))
            cv2.imwrite(str(b),hidden)
            evidence,fit=reference_evidence_file(a,b,self.b,None,None)
            self.assertIsNone(fit)
            for v in evidence.values():
                self.assertAlmostEqual(v[0],v[1])
                self.assertAlmostEqual(v[2],v[3])


    def test_within_round_reference_preference_never_downgrades_identity_or_detail(self):
        from tools.portrait_evidence import regional_tie_indices, choose_regional_evidence
        ids=[.832,.831,.80,.832]
        details=[.90,.90,.99,.80]
        self.assertEqual(regional_tie_indices(ids,details,0),[0,1])
        self.assertEqual(choose_regional_evidence(ids,details,0,{0:.5,1:.9,2:1.,3:1.}),1)
        self.assertEqual(choose_regional_evidence(ids,details,0,{1:.9}),0)
        self.assertEqual(choose_regional_evidence(ids,details,0,{0:.5,1:.53}),0)


class ReferenceAppearanceProtectionTest(unittest.TestCase):
    def test_measured_lower_face_fit_is_protected(self):
        from tools.portrait_evidence import reference_appearance_keeps
        self.assertTrue(reference_appearance_keeps(.78,.78))
        self.assertTrue(reference_appearance_keeps(.78,.755))
        self.assertTrue(reference_appearance_keeps(.78,.85))
        self.assertFalse(reference_appearance_keeps(.78,.74))
        self.assertFalse(reference_appearance_keeps(.78,None))
        self.assertFalse(reference_appearance_keeps(.78,float("nan")))
        self.assertTrue(reference_appearance_keeps(None,None))


class RobustReferenceFitTest(unittest.TestCase):
    def row(self, energy=5., coherence=.4):
        return {name: {"energy": energy, "edge": .3, "dark": .2,
                       "contrast": 10., "coherence": coherence}
                for name in ("moustache", "chin", "jaw_l", "jaw_r")}

    def test_extreme_reference_cannot_make_all_texture_levels_acceptable(self):
        from tools.portrait_evidence import robust_reference_fit
        refs = [self.row() for _ in range(7)] + [self.row(energy=40.)]
        self.assertAlmostEqual(robust_reference_fit(self.row(), refs), 1.)
        self.assertLess(robust_reference_fit(self.row(energy=40.), refs), .6)

    def test_missing_optional_orientation_is_not_a_failure(self):
        from tools.portrait_evidence import robust_reference_fit
        refs = [self.row(coherence=None), self.row(), self.row(), self.row(), self.row()]
        self.assertAlmostEqual(robust_reference_fit(self.row(), refs), 1.)
        self.assertIsNone(robust_reference_fit(self.row(), refs[:1]))

    def test_sparse_region_evidence_does_not_claim_good_fit(self):
        from tools.portrait_evidence import robust_reference_fit
        sparse = {"chin": self.row()["chin"]}
        self.assertIsNone(robust_reference_fit(sparse, [sparse] * 6))

    def test_reference_fit_cannot_drift_over_multiple_finishing_steps(self):
        from tools.portrait_evidence import reference_appearance_keeps
        self.assertTrue(reference_appearance_keeps(.80, .78))
        self.assertTrue(reference_appearance_keeps(.78, .76))
        self.assertFalse(reference_appearance_keeps(.80, .76))


class DeliveredPixelQualityTest(unittest.TestCase):
    def test_positive_alpha_does_not_apply_second_feather_to_reference_metrics(self):
        import tempfile
        from pathlib import Path
        from tools.portrait_evidence import reference_evidence_file
        from tools.facefusion_local_server import final_naturalness
        rng = np.random.default_rng(41)
        original = rng.integers(80, 160, (160, 160, 3), dtype=np.uint8)
        changed = original.copy()
        changed[35:125, 35:125] = 130
        mask = np.zeros((160,160), np.uint8)
        mask[35:125,35:125] = 1
        bounds = {"x":20,"y":20,"width":120,"height":120}
        with tempfile.TemporaryDirectory() as tmp:
            a,b,c = [Path(tmp)/name for name in ("original.png","extent.png","visible.png")]
            cv2.imwrite(str(a),original)
            cv2.imwrite(str(b),np.dstack((changed,mask)))
            cv2.imwrite(str(c),changed)
            self.assertEqual(reference_evidence_file(a,b,bounds,None,None),
                             reference_evidence_file(a,c,bounds,None,None))
            self.assertEqual(final_naturalness(a,b,bounds),final_naturalness(a,c,bounds))

    def test_hidden_rgb_has_no_effect_on_naturalness(self):
        import tempfile
        from pathlib import Path
        from tools.facefusion_local_server import final_naturalness
        original = np.full((160,160,3),130,np.uint8)
        hidden = np.zeros((160,160,4),np.uint8)
        bounds = {"x":20,"y":20,"width":120,"height":120}
        with tempfile.TemporaryDirectory() as tmp:
            a,b = Path(tmp)/"original.png",Path(tmp)/"hidden.png"
            cv2.imwrite(str(a),original)
            cv2.imwrite(str(b),hidden)
            self.assertEqual(final_naturalness(a,b,bounds),final_naturalness(a,a,bounds))


class ReferenceDescriptorCacheTest(unittest.TestCase):
    def test_reuse_matches_uncached_metrics_and_recomputes_candidate(self):
        from unittest.mock import patch
        from tools import portrait_evidence as pe
        rng = np.random.default_rng(19)
        source = rng.integers(70, 180, (160,160,3), dtype=np.uint8)
        altered = source.copy()
        altered[70:130,30:110] = 115
        bounds = dict(x=20,y=20,width=100,height=110)
        refs = [(source,mesh()), (source.copy(),mesh())]
        expected = [pe.reference_evidence(source,img,bounds,mesh(),refs) for img in (source,altered)]
        cache = {}
        with patch.object(pe,"reference_region_rows",wraps=pe.reference_region_rows) as measure:
            actual = [pe.reference_evidence(source,img,bounds,mesh(),refs,reference_cache=cache)
                      for img in (source,altered)]
            self.assertEqual(measure.call_count,1)
        self.assertEqual(actual,expected)
        self.assertNotEqual(actual[0],actual[1])

    def test_different_comparison_resolution_has_its_own_entry(self):
        from unittest.mock import patch
        from tools import portrait_evidence as pe
        source=np.full((160,160,3),120,np.uint8)
        refs=[(source,mesh()),(source.copy(),mesh())]
        cache={}
        with patch.object(pe,"reference_region_rows",wraps=pe.reference_region_rows) as measure:
            for edge in (80,90,80):
                pe.reference_evidence(source,source,dict(x=20,y=20,width=edge,height=110),mesh(),refs,reference_cache=cache)
            self.assertEqual(measure.call_count,2)
        self.assertEqual({key[0] for key in cache},{80,90})


class PoseMatchedEvidenceTest(unittest.TestCase):
    def angled(self, chin, nose):
        pts = mesh()
        pts[152, 0] = chin
        pts[1] = [nose, 75]
        return pts

    def test_moderate_yaw_uses_only_matching_signed_reference_pose(self):
        rng = np.random.default_rng(30)
        source = rng.integers(80, 180, (160, 160, 3), dtype=np.uint8)
        bounds = dict(x=20, y=20, width=100, height=110)
        target = self.angled(99, 105)
        opposite = self.angled(42, 35)
        refs = [(source, target), (source.copy(), target.copy())]
        _, fit = reference_evidence(source, source, bounds, target, refs)
        self.assertAlmostEqual(fit, 1.)
        self.assertIsNone(reference_evidence(source, source, bounds, target,
                          [(source, opposite), (source.copy(), opposite.copy())])[1])

    def test_pose_cache_does_not_reuse_opposite_angle_rows(self):
        source = np.full((160, 160, 3), 120, np.uint8)
        bounds = dict(x=20, y=20, width=100, height=110)
        right, left = self.angled(99, 105), self.angled(42, 35)
        refs = [(source, right), (source.copy(), right.copy())]
        cache = {}
        self.assertIsNotNone(reference_evidence(source, source, bounds, right, refs, reference_cache=cache)[1])
        self.assertIsNone(reference_evidence(source, source, bounds, left, refs, reference_cache=cache)[1])
        self.assertEqual(len(cache), 2)


class R31ReferenceResolutionTest(unittest.TestCase):
    def test_two_smaller_pose_matched_references_use_common_native_resolution(self):
        rng=np.random.default_rng(31)
        source=rng.integers(90,180,(160,160,3),dtype=np.uint8)
        small=cv2.resize(source,(112,112),interpolation=cv2.INTER_AREA)
        points=mesh()
        small_points=points*.7
        cache={}
        bounds=dict(x=20,y=20,width=100,height=110)
        _,fit=reference_evidence(source,source,bounds,points,
                                 [(small,small_points),(small.copy(),small_points.copy())],
                                 reference_cache=cache)
        self.assertIsNotNone(fit)
        edge,rows=next(iter(cache.values()))
        self.assertEqual(edge,70)
        self.assertEqual(len(rows),2)
