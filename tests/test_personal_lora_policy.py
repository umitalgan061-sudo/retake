import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from tools.personal_lora_policy import selection, enable_trial, WEIGHTS, TRIAL


class TrialPolicyTest(unittest.TestCase):
    def test_trial_requires_explicit_opt_in_and_is_reversible(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            folder=root/"personal-lora-candidate-test"
            folder.mkdir()
            (folder/WEIGHTS).write_bytes(b"weights")
            (folder/"person.json").write_text(json.dumps({
                "trigger":"rtkperson","candidate":True,"independent_validation":False,
                "weights_sha256":hashlib.sha256(b"weights").hexdigest()}))
            self.assertEqual(selection(root),(None,"off"))
            self.assertEqual(enable_trial(root,folder.name),"trial")
            self.assertEqual(selection(root),(folder,"trial"))
            self.assertFalse((root/"personal-lora").exists())
            (root/TRIAL).unlink()
            self.assertEqual(selection(root),(None,"off"))
            self.assertTrue((folder/WEIGHTS).is_file())
            enable_trial(root,folder.name)
            (folder/WEIGHTS).write_bytes(b"modified")
            self.assertEqual(selection(root),(None,"off"))

    def test_bad_marker_does_not_escape_models(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/TRIAL).write_text('{"candidate":"../outside","sha256":"wrong"}')
            self.assertEqual(selection(root),(None,"off"))
            with self.assertRaises(ValueError):
                enable_trial(root,"../outside")
            (root/TRIAL).write_text('[]')
            self.assertEqual(selection(root),(None,"off"))
