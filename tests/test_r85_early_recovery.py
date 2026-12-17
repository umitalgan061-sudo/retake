import unittest
from tools import ultra_mode as ultra
from tools import facefusion_local_server as srv

class EarlyRecoveryTest(unittest.TestCase):
    def setUp(self):
        self.headers={"X-Retake-Similarity":"0.46","X-Retake-Identity-Photo-Level":"0.8925",
                      "X-Retake-Identity-Median-Similarity":"0.8","X-Retake-Detail-Gate":"passed"}
        self.scores=[.45,.46]+[.46]*10

    def stop(self, scores=None, headers=None, depth="max", stale=5, consent=True, local=True):
        return ultra.experimental_low_identity_stop(self.scores if scores is None else scores,
                self.headers if headers is None else headers,depth,stale,consent=consent,local_available=local)

    def test_requires_current_plateau_and_permission(self):
        self.assertTrue(self.stop())
        for kwargs in ({"consent":False},{"local":False},{"depth":"standard"},{"stale":3},
                       {"scores":self.scores[:11]},{"scores":self.scores+[.55]},
                       {"scores":self.scores+[float("nan")]},{"headers":{}},
                       {"headers":dict(self.headers,**{"X-Retake-Similarity":"0.87"})}):
            with self.subTest(kwargs=kwargs): self.assertFalse(self.stop(**kwargs))

    def test_metadata_default_and_conflicts(self):
        data={"referenceWeights":[1]*25,"faceBounds":{"x":10,"y":10,"width":100,"height":100}}
        self.assertFalse(srv._validate_metadata(data,25)["adaptiveRecovery"])
        self.assertTrue(srv._validate_metadata(dict(data,adaptiveRecovery=True),25)["adaptiveRecovery"])
        self.assertFalse(srv._validate_metadata(dict(data,adaptiveRecovery=True,nvidiaJudge=True),25)["adaptiveRecovery"])
        self.assertFalse(srv._validate_metadata(dict(data,adaptiveRecovery=True,redrawPolish=True),25)["adaptiveRecovery"])
        with self.assertRaises(ValueError): srv._validate_metadata(dict(data,adaptiveRecovery="true"),25)
