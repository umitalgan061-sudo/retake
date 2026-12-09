import tempfile
import unittest
from pathlib import Path
from tools import facefusion_local_server as srv


class RealismProvenanceTest(unittest.TestCase):
    def test_only_validated_paths_get_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            p=root/"p.png"; g=root/"g.png"; p.touch(); g.touch()
            report={"outputs":[{"path":str(p),"personal":True},
                               {"path":str(g),"personal":False},
                               {"path":str(p),"personal":False},
                               {"path":str(root/"missing.png"),"personal":True}]}
            provenance={}
            self.assertEqual(srv.validated_realism_outputs(report,root,provenance),[p,g])
            self.assertEqual(provenance,{p:"personal",g:"generic"})

    def test_winner_source_is_not_inferred_from_candidate_counts(self):
        reports=[{"X-Retake-LoRA-Generated":"12","X-Retake-Generic-Generated":"6",
                  "X-Retake-LoRA-Visual-Passed":"8","X-Retake-LoRA-Ranked":"2",
                  "X-Retake-LoRA-Best-Cosine":".8431","X-Retake-Generic-Best-Cosine":".8452"},
                 {"X-Retake-LoRA-Generated":"4","X-Retake-LoRA-Best-Cosine":".8470"}]
        winner={"X-Retake-Realism":"on","X-Retake-Realism-Source":"generic"}
        result=srv.summarize_realism_attempts(winner,True,reports)
        self.assertEqual(result["X-Retake-Realism-Source"],"generic")
        self.assertEqual(result["X-Retake-LoRA-Generated"],"16")
        self.assertEqual(result["X-Retake-LoRA-Best-Cosine"],"0.8470")
        self.assertEqual(srv.summarize_realism_attempts({},True,reports)["X-Retake-Realism-Source"],"none")
