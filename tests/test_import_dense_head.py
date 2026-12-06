import hashlib
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from import_dense_head import import_bank, PREFIX

class ImportDenseHeadTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.archive=self.root/"bank.zip"
        self.dest=self.root/"head-references"/"dense"
        buffer=io.BytesIO()
        Image.new("RGB",(160,128),(100,130,180)).save(buffer,format="JPEG")
        self.data=buffer.getvalue()
        self.entry=dict(file="frame-0001.jpeg",slot="front-1",size=len(self.data),sha256=hashlib.sha256(self.data).hexdigest(),width=160,height=128,sharpness=5,timeApproxSeconds=0.5)
    def write(self,entry=None,data=None,extra=None):
        with zipfile.ZipFile(self.archive,"w") as z:
            z.writestr(PREFIX+"manifest.json",json.dumps(dict(version=1,entries=[entry or self.entry])))
            z.writestr(PREFIX+self.entry["file"],self.data if data is None else data)
            if extra: z.writestr(extra,b"bad")
    def test_valid_and_check_only(self):
        self.write()
        report=import_bank(self.archive,self.dest,check_only=True)
        self.assertEqual(report["frames"],1)
        self.assertEqual(report["slotsCovered"],1)
        self.assertIn("above-15",report["missingSlots"])
        self.assertFalse(report["independentValidationReady"])
        self.assertFalse(self.dest.exists())
        self.assertEqual(import_bank(self.archive,self.dest)["bytes"],len(self.data))
        self.assertEqual((self.dest/self.entry["file"]).read_bytes(),self.data)
        with self.assertRaises(FileExistsError): import_bank(self.archive,self.dest)
    def test_corruption_leaves_no_partial_bank(self):
        self.write(data=bytes([255,216,255,225,255,217]))
        with self.assertRaises(ValueError): import_bank(self.archive,self.dest)
        self.assertFalse(self.dest.exists())
    def test_valid_hash_does_not_prove_decodable_jpeg(self):
        data=bytes([255,216,255,224,255,217])
        self.write(entry={**self.entry,"size":len(data),"sha256":hashlib.sha256(data).hexdigest()},data=data)
        with self.assertRaises(OSError): import_bank(self.archive,self.dest)
        self.assertFalse(self.dest.exists())
    def test_decoded_dimensions_must_match_manifest(self):
        self.write(entry={**self.entry,"width":161})
        with self.assertRaises(ValueError): import_bank(self.archive,self.dest)
        self.assertFalse(self.dest.exists())
    def test_unlisted_traversal_and_invalid_metadata(self):
        self.write(extra="../../private.mov")
        with self.assertRaises(ValueError): import_bank(self.archive,self.dest)
        self.write(entry={**self.entry,"file":"../other.jpeg"})
        with self.assertRaises(ValueError): import_bank(self.archive,self.dest)
        self.write(entry={**self.entry,"sharpness":float("inf")})
        with self.assertRaises(ValueError): import_bank(self.archive,self.dest)
        self.assertFalse(self.dest.exists())

if __name__=="__main__":
    unittest.main()
