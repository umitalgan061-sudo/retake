import unittest
import tempfile
import sys
import types
from pathlib import Path
from unittest.mock import Mock, patch
import numpy as np
from tools import facefusion_identity_worker as worker

class TrainingNMSTest(unittest.TestCase):
    def test_overlapping_boxes_are_resolved_but_two_faces_rejected(self):
        detector=Mock()
        detector.detect_faces.return_value=([np.array([0,0,50,50]),np.array([1,1,51,51])],
                                            [.9,.8], [np.zeros((5,2)),np.ones((5,2))])
        recognizer=Mock()
        recognizer.calculate_face_embedding.return_value=(np.ones(512),np.ones(512))
        vision=Mock()
        vision.read_static_image.return_value=np.zeros((80,80,3),np.uint8)
        package=types.ModuleType("facefusion")
        helper=types.ModuleType("facefusion.face_helper")
        helper.apply_nms=Mock(return_value=[0])
        helper.get_nms_threshold=Mock(return_value=.4)
        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules,{"facefusion":package,"facefusion.face_helper":helper}):
            path=Path(tmp)/"photo.png"
            path.touch()
            self.assertEqual(len(worker.embed_largest_face((detector,recognizer,vision),path,require_single=True)),512)
            helper.apply_nms.return_value=[0,1]
            with self.assertRaises(RuntimeError):
                worker.embed_largest_face((detector,recognizer,vision),path,require_single=True)
