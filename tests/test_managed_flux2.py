import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from tools import managed_flux2 as managed
from tools.nim_photo_edit import configured_editors

class ManagedFluxTest(unittest.TestCase):
    def setUp(self):
        managed.reset_failure()
        self.addCleanup(managed.reset_failure)

    def test_failure_categories_and_cooldown(self):
        self.assertEqual(managed.failure_category(b'CUDA out of memory', 1), 'gpu-memory')
        self.assertEqual(managed.failure_category(b'', 3221226505), 'windows-native-crash')
        self.assertEqual(managed.failure_category(b'ImportError: path', 1), 'dependency')
        self.assertEqual(managed.failure_category(b'RETAKE_FLUX_STAGE=inference\r\nTraceback', 1), 'worker-inference')
        with patch.object(managed, 'managed_config', return_value=(Path('python.exe'), Path('model'))), patch.object(managed.subprocess, 'run', return_value=SimpleNamespace(returncode=1)) as worker:
            for _ in range(2):
                with self.assertRaises(RuntimeError):
                    managed.managed_request(0, '/v1/images/edits', {'model': managed.MODEL})
            self.assertEqual(worker.call_count, 1)
        status=managed.managed_diagnostics()
        self.assertEqual(status["last_failure"],"worker-failed")
        self.assertEqual(status["failure_count"],1)
        self.assertGreater(status["cooldown_seconds"],0)

    def test_requires_explicit_probe_record_and_local_files(self):
        with tempfile.TemporaryDirectory() as d, patch.object(Path,"home",return_value=Path(d)):
            root=Path(d)
            self.assertIsNone(managed.managed_config())
            python=root/"retake-flux2-venv"/"Scripts"/"python.exe"
            model=root/"retake-models"/"FLUX.2-klein-4B"/"model_index.json"
            for file in (python,model):
                file.parent.mkdir(parents=True,exist_ok=True); file.touch()
            proof=managed.proof_path()
            proof.parent.mkdir()
            record={"model":managed.MODEL,"ready":True,"synthetic_edit_passed":True,"offload":"sequential","max_edge":512}
            proof.write_text(json.dumps(record))
            self.assertIsNotNone(managed.managed_config())
            self.assertEqual(managed.managed_portrait_limit(),2)
            proof.write_text(json.dumps(dict(record,portrait_references_tested=4)))
            self.assertEqual(managed.managed_portrait_limit(),4)
            with patch.dict("os.environ",{"RETAKE_NIM_EDITORS":""}):
                self.assertEqual(configured_editors(),{managed.MODEL:0})
            self.assertEqual(configured_editors(""),{})
            proof.write_text(json.dumps(dict(record,synthetic_edit_passed=False)))
            self.assertIsNone(managed.managed_config())

    def test_worker_is_disposable_and_does_not_listen_on_port(self):
        with patch.object(managed,"managed_config",return_value=(Path("python.exe"),Path("model"))):
            self.assertTrue(managed.managed_request(0,"/v1/health/ready"))
            with self.assertRaises(ValueError):
                managed.managed_request(8004,"/v1/health/ready")
            output_path=[]
            def execute(args,**kwargs):
                self.assertIn("--one-shot-output",args)
                self.assertNotIn("--port",args)
                self.assertEqual(kwargs["timeout"],360)
                self.assertEqual(kwargs["env"]["HF_HUB_OFFLINE"],"1")
                self.assertEqual(json.loads(kwargs["input"])["model"],managed.MODEL)
                path=Path(args[-1]); output_path.append(path)
                path.write_text(json.dumps({"data":[{"b64_json":"test"}]}))
                return SimpleNamespace(returncode=0)
            with patch.object(managed.subprocess,"run",side_effect=execute):
                result=managed.managed_request(0,"/v1/images/edits",{"model":managed.MODEL})
            self.assertEqual(result["data"][0]["b64_json"],"test")
            self.assertFalse(output_path[0].exists())

    def test_worker_failure_does_not_return_fake_image(self):
        with patch.object(managed,"managed_config",return_value=(Path("python.exe"),Path("model"))), patch.object(managed.subprocess,"run",return_value=SimpleNamespace(returncode=1)):
            with self.assertRaises(RuntimeError):
                managed.managed_request(0,"/v1/images/edits",{"model":managed.MODEL})


    def test_last_flushed_progress_marker_identifies_abrupt_exit(self):
        markers = b"RETAKE_FLUX_STAGE=input\r\nRETAKE_FLUX_STAGE=load\nRETAKE_FLUX_STAGE=inference\n"
        self.assertEqual(managed.failure_category(markers, 1), "worker-inference")
        self.assertEqual(managed.failure_category(markers+b"CUDA out of memory", 1), "gpu-memory")

    def test_success_exit_without_valid_payload_is_classified(self):
        with patch.object(managed,"managed_config",return_value=(Path("python.exe"),Path("model"))), patch.object(managed.subprocess,"run",return_value=SimpleNamespace(returncode=0)):
            with self.assertRaises(managed.ManagedFluxError) as error:
                managed.managed_request(0,"/v1/images/edits",{"model":managed.MODEL})
            self.assertEqual(error.exception.category,"invalid-result")

    def test_success_exit_with_malformed_rows_is_rejected(self):
        def execute(args, **kwargs):
            Path(args[-1]).write_text(json.dumps({"data":[{}]}))
            return SimpleNamespace(returncode=0)
        with patch.object(managed,"managed_config",return_value=(Path("python.exe"),Path("model"))), patch.object(managed.subprocess,"run",side_effect=execute):
            with self.assertRaises(managed.ManagedFluxError) as error:
                managed.managed_request(0,"/v1/images/edits",{"model":managed.MODEL})
            self.assertEqual(error.exception.category,"invalid-result")


    def test_load_failure_can_recover_once_within_original_budget(self):
        calls=[]
        def execute(args, **kwargs):
            calls.append(kwargs["timeout"])
            if len(calls)==1:
                kwargs["stderr"].write(b"RETAKE_FLUX_STAGE=load\n")
                return SimpleNamespace(returncode=1)
            Path(args[-1]).write_text(json.dumps({"data":[{"b64_json":"test"}]}))
            return SimpleNamespace(returncode=0)
        with patch.object(managed,"managed_config",return_value=(Path("python.exe"),Path("model"))), patch.object(managed.subprocess,"run",side_effect=execute):
            response=managed.managed_request(0,"/v1/images/edits",{"model":managed.MODEL})
        self.assertEqual(len(calls),2)
        self.assertLessEqual(calls[1],120)
        self.assertEqual(response["data"][0]["b64_json"],"test")

    def test_specific_load_failures_are_not_retried(self):
        self.assertEqual(managed.failure_category(b"OSError: [WinError 1455]",1),"host-memory")
        self.assertEqual(managed.failure_category(b"SafetensorError",1),"model-files")
        calls=[]
        def execute(args, **kwargs):
            calls.append(1)
            kwargs["stderr"].write(b"RETAKE_FLUX_STAGE=load\nOSError: [WinError 1455]")
            return SimpleNamespace(returncode=1)
        with patch.object(managed,"managed_config",return_value=(Path("python.exe"),Path("model"))), patch.object(managed.subprocess,"run",side_effect=execute):
            with self.assertRaises(managed.ManagedFluxError) as error:
                managed.managed_request(0,"/v1/images/edits",{"model":managed.MODEL})
        self.assertEqual(error.exception.category,"host-memory")
        self.assertEqual(len(calls),1)
