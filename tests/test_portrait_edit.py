import base64
from email import policy
from email.parser import BytesParser
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

from tools import facefusion_local_server as srv
from tools import portrait_edit as portrait
from tools.retake_detail import FACE_OVAL


def sample_response(image):
    return {"data": [{"b64_json": base64.b64encode(portrait.png_bytes(image)).decode()}]}


def geometry(left=40, top=40):
    points = np.full((478, 2), [left+40, top+45], dtype=float)
    for i, index in enumerate(FACE_OVAL):
        angle = 2*np.pi*i/len(FACE_OVAL)
        points[index] = (left+40+39*np.sin(angle), top+45-44*np.cos(angle))
    for index, pt in {33:(12,32), 133:(32,32), 263:(67,32), 362:(47,32),
                      61:(24,62), 291:(56,62), 13:(40,62), 14:(40,62)}.items():
        points[index] = (left+pt[0], top+pt[1])
    return points


class PortraitTests(unittest.TestCase):
    def test_selects_near_pose_and_quality_excludes_target_and_outlier(self):
        report = {"outlier_indices": [0], "reference_median_similarities": [.8]*8}
        ranking = portrait.portrait_indices([3,3,1,3,2,3,3,3], report,
                                            [0,.001,.031,.033,.055,None,.65,.1], 1)
        self.assertEqual(ranking[:4], [3,2,4,7])
        self.assertEqual(ranking[4:], [5,6])

    def test_provider_selection_and_explicit_job_consent(self):
        local = {"retake-local/flux2-klein-4b": 0}
        with patch.dict(os.environ, {"RETAKE_OPENAI_API_KEY": "test-key"}):
            self.assertIsNone(portrait.PortraitEdit.for_job({}, {}))
            self.assertEqual(portrait.PortraitEdit.for_job({}, local).limit, 2)
            self.assertEqual(portrait.PortraitEdit.for_job({"openaiPortrait":True}, local).limit, 4)
            self.assertIsNone(portrait.PortraitEdit.for_job({"openaiPortrait":True, "selfTest":True}, local))
        metadata = {"referenceWeights":[1]*25, "faceBounds":{"x":5,"y":5,"width":120,"height":120}}
        for value in (1, "true", None):
            with self.assertRaises(ValueError):
                srv._validate_metadata({**metadata, "openaiPortrait":value}, 25)
        self.assertFalse(srv._validate_metadata(metadata, 25)["openaiPortrait"])
        with self.assertRaises(ValueError):
            srv._validate_metadata({**metadata, "openaiPortrait":True, "selfTest":True, "exactReferenceIndex":1}, 25)

    def test_openai_protocol_uses_fixed_host_multipart_and_single_ordered_request(self):
        refs = [b'target', b'ref1', b'ref2', b'ref3', b'ref4']
        with patch.dict(os.environ, {"RETAKE_OPENAI_API_KEY":"test-key"}), patch.object(portrait.http.client, "HTTPSConnection") as factory:
            connection = factory.return_value
            response = connection.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"data":[]}'
            self.assertEqual(portrait.openai_edit(refs), {"data":[]})
            factory.assert_called_once_with("api.openai.com", timeout=240)
            method, route, body, headers = connection.request.call_args.args
            self.assertEqual((method, route, headers["Authorization"]), ("POST","/v1/images/edits","Bearer test-key"))
            msg = BytesParser(policy=policy.default).parsebytes(("Content-Type: "+headers["Content-Type"]+"\r\n\r\n").encode()+body)
            fields = [(p.get_param("name", header="content-disposition"),p.get_payload(decode=True)) for p in msg.iter_parts()]
            self.assertEqual([v for k,v in fields if k=="image[]"], refs)
            self.assertIn(("model",b"gpt-image-2"), fields)
            self.assertIn(("n",b"1"), fields)
            response.status = 429
            with self.assertRaisesRegex(RuntimeError, "429"):
                portrait.openai_edit(refs)
            self.assertEqual(connection.request.call_count, 2)
            self.assertEqual(connection.close.call_count, 2)

    def test_only_unique_references_original_target_and_no_retry_on_failure(self):
        edit = Mock(side_effect=TimeoutError())
        target = np.full((145,180,3), 91, np.uint8)
        bounds = dict(x=1,y=4,width=60,height=85)
        with tempfile.TemporaryDirectory() as tmp:
            refs=[]
            for n in [10,10,20,30,40,50]:
                path=Path(tmp)/f"{len(refs)}.png"
                cv2.imwrite(str(path), np.full((32,32,3),n,np.uint8))
                refs.append(path)
            job=portrait.PortraitEdit("OpenAI",4,edit)
            with self.assertRaises(TimeoutError):
                job.prepare(target, refs, bounds)
            job.prepare(target, refs, bounds)
            images=edit.call_args.args[0]
            levels=[cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)[0,0,0] for raw in images]
            self.assertEqual(levels,[91,10,20,30,40])
            self.assertEqual(job.status,"editor-error")
            edit.assert_called_once()

    def test_single_inference_reprojects_edge_face_preserving_matte_and_occlusions(self):
        rng=np.random.default_rng(42)
        scene=rng.integers(40,140,(160,180,3),dtype=np.uint8)
        points=geometry(0,35)
        bounds=dict(x=0,y=35,width=80,height=90)
        base=cv2.cvtColor(scene, cv2.COLOR_BGR2BGRA)
        base[75:85,28:35,3]=0
        square,window=portrait.square_crop(scene,bounds)
        job=portrait.PortraitEdit("test", 2, Mock())
        job.window,job.proposal=window,cv2.add(square,(8,8,8,0))
        output=job.composite(base,points)
        changed=(output[:,:,:3]!=scene).any(axis=2)
        self.assertGreater(changed.sum(),3000)
        self.assertFalse(changed[:,85:].any())
        self.assertFalse(changed[:35].any())
        self.assertFalse(changed[base[:,:,3]==0].any())
        np.testing.assert_array_equal(output[:,:,3],base[:,:,3])
        job.proposal = np.roll(square,7,axis=1)
        np.testing.assert_array_equal(job.composite(base,points),base)

    def test_consistent_eye_translation_is_corrected_but_disagreeing_features_are_rejected(self):
        random = np.random.default_rng(16)
        scene = random.integers(30, 180, (190, 210, 3), dtype=np.uint8)
        points = geometry()
        proposal = np.roll(scene + 5, (8, 3), axis=(0, 1))
        corrected = portrait.align_proposal(scene, proposal, points)
        self.assertIsNotNone(corrected)
        np.testing.assert_array_equal(corrected[48:142, 45:138], (scene+5)[48:142, 45:138])
        wrong = proposal.copy()
        wrong[:, 80:] = np.roll(scene+5, -12, axis=0)[:, 80:]
        self.assertIsNone(portrait.align_proposal(scene, wrong, points))

    def test_local_strengths_preserve_alpha_and_untouched_pixels(self):
        base = np.full((32,32,4), 80, np.uint8)
        base[:,:,3] = 0
        base[5:20,5:20,3] = 255
        full = base.copy()
        full[5:20,5:20,:3] = 180
        candidates = list(portrait.local_portrait_candidates(base, full))
        self.assertEqual([s for s,_ in candidates], [.35,.65,1.0])
        self.assertEqual([int(im[10,10,0]) for _,im in candidates], [115,145,180])
        for _,im in candidates:
            np.testing.assert_array_equal(im[:,:,3],base[:,:,3])
            np.testing.assert_array_equal(im[base[:,:,3]==0],base[base[:,:,3]==0])
        self.assertEqual(len(list(portrait.local_portrait_candidates(base,full,local=False))),1)
        self.assertEqual(list(portrait.local_portrait_candidates(base,base)),[])

    def test_local_choice_prefers_identity_then_naturalness_and_restrained_strength(self):
        rows = [("a",.84,93,.35),("b",.85,70,.65),("c",.849,90,1.0)]
        self.assertEqual(portrait.select_portrait_candidate(rows)[0],"c")
        self.assertEqual(portrait.select_portrait_candidate(rows[:2])[0],"b")
        self.assertEqual(portrait.select_portrait_candidate([("a",.85,90,.35),("b",.85,90,1.0)])[0],"a")
        self.assertIsNone(portrait.select_portrait_candidate([]))

    def test_missing_pose_is_reserve_before_known_bad_pose(self):
        self.assertEqual(portrait.portrait_indices([3,1,2],{},[.9,None,.1]),[2,1,0])

    def test_rejects_reframed_output_and_empty_data(self):
        for response in ({}, {"data":[]}, sample_response(np.zeros((150,120,3),np.uint8))):
            with self.assertRaises(ValueError):
                portrait.decode_proposal(response)
