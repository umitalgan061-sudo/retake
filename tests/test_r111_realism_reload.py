"""R111: each realism finalist starts a fresh worker that loads the diffusion
models again. The engine counts launches and keeps the worker's own reported
load/render seconds; the saving of a worker that stays loaded is labelled as an
estimate. Report only: the worker launch itself is unchanged."""
from __future__ import annotations

import json
import pathlib
import subprocess
import tempfile
import unittest
from unittest import mock

from tools.realism_crash import record_launch, reload_header

ROOT = pathlib.Path(__file__).resolve().parents[1]


class RealismReloadTest(unittest.TestCase):
    def test_header_sums_reported_loads_and_labels_the_estimate(self):
        state = {}
        self.assertEqual(reload_header(state), "v1;launches=0")
        record_launch(state, {"ok": True, "load_seconds": 42.04, "render_seconds": 61.5})
        self.assertEqual(reload_header(state), "v1;launches=1;reports=1;load_s=42.0;first_load_s=42.0;render_s=61.5")
        record_launch(state, {"ok": True, "load_seconds": 38.0, "render_seconds": 55.0})
        record_launch(state, None)  # a crash or timeout counts, adds no seconds
        self.assertEqual(reload_header(state),
                         "v1;launches=3;reports=2;load_s=80.0;first_load_s=42.0;render_s=116.5;would_save_s=38.0;est=1")

    def test_bad_seconds_are_not_counted(self):
        state = {}
        for bad in (True, "12", -1, float("nan"), 10 ** 9, None):
            record_launch(state, {"load_seconds": bad, "render_seconds": bad})
        self.assertEqual(reload_header(state), "v1;launches=6;reports=0")
        record_launch(None, {"load_seconds": 1})  # no job state: nothing happens

    def test_run_realism_records_a_reported_launch(self):
        from tools import facefusion_local_server as server
        report = {"ok": True, "outputs": [], "load_seconds": 30.0, "render_seconds": 20.0, "device": "cuda"}
        done = subprocess.CompletedProcess([], 0, stdout="RETAKE_REALISM_REPORT=" + json.dumps(report) + "\n", stderr="")
        state = {"timeouts": 0, "recovered": 0, "disabled": "", "seeds": {}, "duplicate_skips": 0, "retry": False}
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(server.subprocess, "run", return_value=done), \
                mock.patch.object(server, "release_identity_scorer"):
            temp = pathlib.Path(folder)
            for _ in range(2):
                server.run_realism({"python": "python", "models": temp}, temp / "out.png", temp / "in.png",
                                   {"x": 0, "y": 0, "width": 100, "height": 100}, [0.0] * 4, temp, job_state=state)
        self.assertEqual(state["disabled"], "")
        self.assertEqual(reload_header(state),
                         "v1;launches=2;reports=2;load_s=60.0;first_load_s=30.0;render_s=40.0;would_save_s=30.0;est=1")

    def test_header_is_sent_and_exposed(self):
        source = (ROOT / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8")
        self.assertIn('"X-Retake-Realism-Reload": reload_header(realism_job)[:120]', source)
        self.assertIn("X-Retake-Realism-Reload", source.split("Access-Control-Expose-Headers")[1][:8000])

    def test_lab_summary_reads_the_header(self):
        from tools.benchmark_catalog import summarize
        row = summarize({"X-Retake-Realism-Reload": "v1;launches=3;reports=2;load_s=80.0;first_load_s=42.0;render_s=116.5;would_save_s=38.0;est=1"})
        self.assertEqual((row["realism_launches"], row["realism_load_s"], row["realism_would_save_s"]), (3, 80.0, 38.0))
        self.assertTrue(row["features"]["R111 model yeniden yükleme"])
        self.assertIsNone(summarize({})["realism_launches"])


if __name__ == "__main__":
    unittest.main()
