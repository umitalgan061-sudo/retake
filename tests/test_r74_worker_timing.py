import unittest
from tools.managed_flux2 import clean_worker_timings
class WorkerTimingTest(unittest.TestCase):
    def test_valid_and_ordered(self):
        self.assertEqual(clean_worker_timings(dict(encode=.4444, inference=100, load=5, input=.12)),
                         dict(input=.12,load=5.,inference=100.,encode=.444))
    def test_invalid_and_old_worker(self):
        base=dict(input=1,load=2,inference=3,encode=4)
        for value in (None,{},dict(base,path="private"),dict(base,load=True),dict(base,load=float("inf")),
                      dict(base,load=-1),dict(base,load=999999),dict(base,load="5")):
            self.assertIsNone(clean_worker_timings(value))
