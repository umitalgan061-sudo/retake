"""R99: a realism worker that ends without a report is classified from its
exit code and stderr (nothing of them is kept), with system RAM use at that
moment. RETAKE_REALISM_CRASH_RETRY=1 (default off) lets the next finalist use
the worker after one crash; a second crash stops it."""
from __future__ import annotations

import pathlib
import subprocess
import tempfile
import unittest
from unittest import mock

from tools.realism_crash import CLASSES, classify_worker_exit, crash_header, exit_code_text, record_crash

ROOT = pathlib.Path(__file__).resolve().parents[1]


class RealismCrashTest(unittest.TestCase):
    def test_classes_from_stderr_and_exit_codes(self):
        cases = [
            (1, "Traceback (most recent call last):\ntorch.OutOfMemoryError: CUDA out of memory.", "cuda-oom"),
            (1, "numpy.core._exceptions._ArrayMemoryError: Unable to allocate 2.1 GiB", "ram-oom"),
            (3221225477, "", "access-violation"),
            (-1073741819, "", "access-violation"),
            (-1073741571, "", "stack-overflow"),
            (3221226505, "", "fast-fail"),
            (-1073741801, "", "ram-oom"),
            (-9, "", "killed"),
            (1, "ModuleNotFoundError: No module named 'diffusers'", "import-error"),
            (1, "RuntimeError: CUDA error: an illegal memory access was encountered", "cuda-error"),
            (1, "Traceback (most recent call last):\nValueError: bad", "exception"),
            (0, "", "no-report"),
            (2, "", "unknown"),
            (None, None, "unknown"),
        ]
        for code, stderr, expected in cases:
            self.assertEqual(classify_worker_exit(code, stderr), expected, (code, stderr))
            self.assertIn(expected, CLASSES)
        self.assertEqual(exit_code_text(-1073741819), "0xC0000005")
        self.assertEqual(exit_code_text(3221225477), "0xC0000005")
        self.assertEqual(exit_code_text(1), "1")
        self.assertEqual(exit_code_text(None), "none")

    def test_header_keeps_no_stderr_text(self):
        state = {"retry": False}
        self.assertEqual(crash_header(state), "v1;crashes=0")
        secret = r"C:\Users\someone\photo.jpg MemoryError"
        record_crash(state, 1, secret, (32458.0, 31100.0))
        header = crash_header(state)
        self.assertEqual(header, "v1;crashes=1;class=ram-oom;rc=1;ram=96;retry=off")
        self.assertNotIn("Users", header)
        record_crash(state, 3221225477, "", None)
        self.assertEqual(crash_header(state), "v1;crashes=2;class=access-violation;rc=0xC0000005;ram=96;retry=off")

    def test_run_realism_disables_on_first_crash_unless_the_flag_allows_one(self):
        from tools import facefusion_local_server as server
        crashed = subprocess.CompletedProcess([], 3221225477, stdout="", stderr="")
        for retry, disabled_after in ((False, ("crash", "crash")), (True, ("", "crash"))):
            state = {"timeouts": 0, "recovered": 0, "disabled": "", "seeds": {}, "duplicate_skips": 0, "retry": retry}
            with tempfile.TemporaryDirectory() as folder, \
                    mock.patch.object(server.subprocess, "run", return_value=crashed), \
                    mock.patch.object(server, "release_identity_scorer"), \
                    mock.patch.object(server, "system_memory", return_value=(32000.0, 30720.0)):
                temp = pathlib.Path(folder)
                realism = {"python": "python", "models": temp}
                seen = []
                for _ in range(2):
                    server.run_realism(realism, temp / "out.png", temp / "in.png", {"x": 0, "y": 0, "width": 100,
                                                                                    "height": 100},
                                       [0.0] * 4, temp, job_state=state)
                    seen.append(state["disabled"])
            self.assertEqual(tuple(seen), disabled_after, retry)
            self.assertEqual(crash_header(state), f"v1;crashes=2;class=access-violation;rc=0xC0000005;ram=96;retry={'on' if retry else 'off'}")

    def test_header_is_sent_exposed_and_the_retry_flag_defaults_off(self):
        source = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertIn('"X-Retake-Realism-Crash": crash_header(realism_job)[:120]', source)
        self.assertIn("X-Retake-Realism-Crash", source.split("Access-Control-Expose-Headers")[1][:8000])
        self.assertIn('"retry": os.environ.get("RETAKE_REALISM_CRASH_RETRY") == "1"', source)


if __name__ == "__main__":
    unittest.main()
