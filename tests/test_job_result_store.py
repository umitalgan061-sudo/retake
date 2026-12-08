import tempfile
import unittest
from pathlib import Path
from tools.job_result_store import LocalResultStore, TTL_SECONDS, PNG

class ResultStoreTest(unittest.TestCase):
    def test_restart_recovery_expiry_and_header_validation(self):
        with tempfile.TemporaryDirectory() as folder:
            now = [100000.0]
            root = Path(folder)
            job = {"id":"a"*22,"created":now[0]-100,"step":4,"total":4,"result":PNG+b"test","headers":{"X-Retake-Ultra":"on","Set-Cookie":"private","X-Retake-Invalid":"bad\r\nvalue"}}
            store = LocalResultStore(root, lambda: now[0])
            self.assertTrue(store.save(job))
            recovered = LocalResultStore(root, lambda: now[0]).load(job["id"])
            self.assertEqual(recovered["result"],job["result"])
            self.assertEqual(recovered["headers"],{"X-Retake-Ultra":"on"})
            self.assertIsNone(store.load("../escape"))
            now[0] += TTL_SECONDS
            self.assertIsNone(store.load(job["id"]))
            self.assertFalse(list(root.glob("*.result")))

    def test_bounded_results_and_invalid_png(self):
        with tempfile.TemporaryDirectory() as folder:
            now = [100000.0]
            store = LocalResultStore(folder, lambda: now[0])
            job = {"created":now[0]-100,"step":1,"total":1,"result":PNG+b"test"}
            for n in range(4):
                now[0]+=1
                self.assertTrue(store.save(dict(job,id=str(n)*22)))
            self.assertIsNone(store.load("0"*22))
            self.assertEqual(len(list(Path(folder).glob("*.result"))),3)
            self.assertFalse(store.save(dict(job,id="z"*22,result=b"invalid")))
