import unittest
from tools import hosting_quota_guard as guard

def run(id, conclusion="failure"):
    return dict(id=id,status="completed",conclusion=conclusion)
def job(deploy=None, check=None):
    return [dict(name="publish",steps=[dict(name="Deploy only Retake Hosting",conclusion=deploy),
               dict(name="Check previous Hosting storage quota block",conclusion=check)])]

class HostingQuotaGuardTest(unittest.TestCase):
    def test_specific_quota_only(self):
        self.assertTrue(guard.quota_failure("HTTP Error: 429, You have exceeded the Hosting storage quota"))
        self.assertTrue(guard.quota_failure(guard.MARKER))
        self.assertFalse(guard.quota_failure("HTTP 429 rate limit"))
    def test_block_survives_skipped_runs_and_repeated_blocks(self):
        runs=[run(4),run(3,"skipped"),run(2)]
        self.assertEqual(guard.history_status(runs,4,lambda _:job("failure"),
                         lambda _:"429 exceeded the Hosting storage quota"),("blocked",2))
        self.assertEqual(guard.history_status([run(5),run(2)],6,lambda _:job(check="failure"),
                         lambda _:guard.MARKER),("blocked",5))
    def test_successful_deploy_clears_old_block(self):
        self.assertEqual(guard.history_status([run(3,"success"),run(2)],4,
                         lambda rid:job("success" if rid==3 else "failure"),
                         lambda _:guard.MARKER),("clear",3))
    def test_unrelated_failure_and_skipped_deploy_not_quota(self):
        self.assertEqual(guard.history_status([run(3),run(2,"success")],4,
                         lambda rid:job("failure" if rid==3 else "skipped"),
                         lambda _:"network 429"),("unknown",None))
