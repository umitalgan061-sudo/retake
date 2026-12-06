import json
import tempfile
import unittest
from pathlib import Path
from tools.verify_live_hosting import SHELL, release_assets, verify

class LiveHostingVerificationTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        for path in SHELL:self.write(path,path.encode())
        for directory,field in (("reference-faces","images"),("head-references","entries"),("head-references/dense","entries")):
            self.write(directory+"/ref.jpeg",directory.encode())
            row="ref.jpeg" if field=="images" else {"file":"ref.jpeg"}
            self.write(directory+"/manifest.json",json.dumps({field:[row]}).encode())
    def write(self,name,data):
        path=self.root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
    def test_identical_release(self):
        report=verify(self.root,lambda name:(self.root/name).read_bytes())
        self.assertTrue(report["verified"])
        self.assertEqual(report["expectedFiles"],len(SHELL)+6)
    def test_stale_reference_is_not_success(self):
        def fetch(name):
            return b"old" if name=="head-references/dense/ref.jpeg" else (self.root/name).read_bytes()
        report=verify(self.root,fetch,attempts=1)
        self.assertFalse(report["verified"])
        self.assertEqual(report["mismatchCount"],1)
    def test_missing_network_is_not_success(self):
        def fetch(name):raise OSError("offline")
        self.assertFalse(verify(self.root,fetch,attempts=1)["verified"])
    def test_manifest_cannot_escape_folder(self):
        self.write("head-references/dense/manifest.json",b'{"entries":[{"file":"../ref.jpeg"}]}')
        with self.assertRaises(ValueError):release_assets(self.root)
if __name__=="__main__":unittest.main()
