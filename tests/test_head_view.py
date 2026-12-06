import base64
import io
import unittest
from unittest.mock import patch
from PIL import Image
from tools import head_view as h

def data(size=(512,512)):
    b=io.BytesIO()
    Image.new("RGB",size,(90,100,110)).save(b,format="PNG")
    return "data:image/png;base64,"+base64.b64encode(b.getvalue()).decode()

class HeadViewTests(unittest.TestCase):
    def test_strict_two_crops_and_no_external_payload(self):
        image=data()
        self.assertEqual(h.validate_head_request({"images":[image,image]}),[image,image])
        for bad in [{"images":[image]},{"images":[image,data((128,128))]},{"images":[image,"https://example.com/image.png"]},{"images":[image,image],"prompt":"anything"}]:
            with self.assertRaises(ValueError):h.validate_head_request(bad)
    def test_only_local_flux_worker_and_fixed_prompt(self):
        image=data()
        with patch.object(h,"managed_request",side_effect=[True,{"data":[{"b64_json":image.split(",",1)[1]}]}]) as req:
            result=h.generate_head_view({"images":[image,image]},{h.MODEL:0})
            self.assertTrue(result.startswith(b"\x89PNG"))
            self.assertEqual(req.call_count,2)
            payload=req.call_args.args[2]
            self.assertEqual(payload["model"],h.MODEL)
            self.assertIn("do not add a face",payload["prompt"])
        with self.assertRaises(RuntimeError):h.generate_head_view({"images":[image,image]},{"other":1234})
