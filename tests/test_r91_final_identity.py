import unittest
import tempfile
import io
from PIL import Image
from tools import final_identity as f

def png(size,color):
    out=io.BytesIO();Image.new("RGB",size,color).save(out,"PNG");return out.getvalue()

class FinalIdentityTest(unittest.TestCase):
    def setup_job(self):
        original=png((200,200),(90,90,90))
        return {"status":"done","candidates":[(original,.5)],"final_verify":{
            "size":{"width":200,"height":200},"bounds":{"x":70,"y":70,"width":60,"height":60},
            "protect":[],"centroid":[.1]*512}},original
    def test_exact_rank_hash_and_independent_identity(self):
        job,old=self.setup_job();final=png((400,400),(91,90,90))
        def scorer(_,paths):
            self.assertEqual(len(paths),2)
            # 84px crop mapped to 512px; expected selected box ~73..439.
            return [.5,.51],[[73,73,439,439]]*2
        with tempfile.TemporaryDirectory() as d:
            answer=f.verify(job,1,f.digest(old),final,scorer,d)
            self.assertEqual(answer["status"],"passed")
            self.assertEqual(answer["final_sha256"],f.digest(final))
            with self.assertRaises(ValueError):f.verify(job,1,"0"*64,final,scorer,d)
            self.assertEqual(f.verify(job,1,f.digest(old),final,lambda *_:([.5,.49],[[73,73,439,439]]*2),d)["status"],"identity-regressed")
            self.assertEqual(f.verify(job,1,f.digest(old),final,lambda *_:([.5,.9],[[73,73,439,439],[0,0,100,100]]),d)["status"],"unmeasured")
    def test_ambiguous_other_face_aspect_and_expired(self):
        job,old=self.setup_job()
        job["final_verify"]["protect"]=[{"x":65,"y":65,"width":30,"height":30}]
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):f.verify(job,1,f.digest(old),old,None,d)
            job["final_verify"]["protect"]=[]
            with self.assertRaises(ValueError):f.verify(job,1,f.digest(old),png((400,200),(0,0,0)),None,d)
            del job["final_verify"]
            with self.assertRaises(ValueError):f.verify(job,1,f.digest(old),old,None,d)
