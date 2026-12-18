"""R118: opt-in persistent realism worker. Off by default; when on, one worker
serves the job's finalists, any problem falls back to the one-shot process,
memory growth restarts it, and it is always closed at job end."""
from __future__ import annotations

import io
import json
import queue
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import facefusion_local_server as srv
from tools import realism_service as rs


class FakeProcess:
    """A worker whose stdout answers each request line with a scripted report."""

    def __init__(self, answers, ready=True):
        self.answers = list(answers)
        self.requests = []
        self.out: "queue.Queue[str | None]" = queue.Queue()
        self.returncode = None
        self.killed = False
        if ready:
            self.out.put(rs.READY_PREFIX + json.dumps({"ok": True}))
        outer = self

        class Stdin:
            def write(self, text):
                request = json.loads(text)
                outer.requests.append(request)
                if request.get("op") == "close":
                    outer.returncode = 0
                    return
                answer = outer.answers.pop(0) if outer.answers else "die"
                if answer == "die":
                    outer.returncode = 1
                    outer.out.put(None)
                elif answer == "hang":
                    pass
                else:
                    outer.out.put(rs.REPORT_PREFIX + json.dumps({**answer, "id": request["id"]}))

            def flush(self):
                pass

            def close(self):
                pass
        self.stdin = Stdin()
        self.stdout = iter(lambda: self.out.get(), None)
        self.stderr = io.StringIO("")

    def poll(self):
        return self.returncode

    def kill(self):
        self.killed = True
        self.returncode = -9
        self.out.put(None)

    def wait(self, timeout=None):
        return self.returncode


def ok_report(**extra):
    return {"ok": True, "outputs": [], "loads": 1, "reused": 0, **extra}


class ServiceTest(unittest.TestCase):
    def service(self, processes, **kwargs):
        made = []

        def popen(command, **_options):
            self.assertIn("--serve", command)
            process = processes.pop(0)
            made.append(process)
            return process
        with tempfile.NamedTemporaryFile(suffix=".py", delete=False) as handle:
            worker = Path(handle.name)
        self.addCleanup(worker.unlink)
        service = rs.PersistentRealismWorker("python", worker, Path("models"), call_timeout=kwargs.pop("call_timeout", 5),
                                             popen=popen, ready_timeout=5, **kwargs)
        return service, made

    def test_off_by_default(self):
        self.assertFalse(rs.persistent_realism_enabled({}))
        self.assertFalse(rs.persistent_realism_enabled({"RETAKE_PERSISTENT_REALISM": "true"}))
        self.assertTrue(rs.persistent_realism_enabled({"RETAKE_PERSISTENT_REALISM": "1"}))

    def test_one_worker_serves_several_finalists(self):
        process = FakeProcess([ok_report(memory={"allocated_mb": 5000, "free_mb": 9000}),
                               ok_report(loads=0, reused=1, memory={"allocated_mb": 5100, "free_mb": 8900})])
        service, made = self.service([process])
        self.assertEqual(service.render({"swapped": "a"})[0], "ok")
        self.assertEqual(service.render({"swapped": "b"})[0], "ok")
        self.assertEqual(len(made), 1)
        self.assertIn("calls=2;starts=1;loads=1;reused=1", service.header())
        service.close()
        self.assertEqual(process.requests[-1], {"op": "close"})

    def test_crash_falls_back_and_two_disable(self):
        service, made = self.service([FakeProcess(["die"]), FakeProcess(["die"])])
        self.assertEqual(service.render({}), ("fallback", None))
        self.assertFalse(service.disabled)
        self.assertEqual(service.render({}), ("fallback", None))
        self.assertTrue(service.disabled)
        self.assertEqual(service.render({}), ("fallback", None))
        self.assertEqual(len(made), 2)
        self.assertTrue(service.header().endswith(";disabled"))

    def test_timeout_is_reported_as_timeout(self):
        process = FakeProcess(["hang"])
        service, _ = self.service([process], call_timeout=0.2)
        self.assertEqual(service.render({}), ("timeout", None))
        self.assertTrue(process.killed)

    def test_memory_growth_restarts_the_worker(self):
        first = FakeProcess([ok_report(memory={"allocated_mb": 5000, "free_mb": 9000}),
                             ok_report(memory={"allocated_mb": 6500, "free_mb": 7000})])
        second = FakeProcess([ok_report(memory={"allocated_mb": 5000, "free_mb": 9000})])
        service, made = self.service([first, second], leak_mb=1024)
        service.render({})
        service.render({})
        self.assertTrue(first.killed)
        self.assertEqual(service.stats["leak_restarts"], 1)
        service.render({})
        self.assertEqual(len(made), 2)

    def test_low_free_memory_closes_the_worker(self):
        process = FakeProcess([ok_report(memory={"allocated_mb": 5000, "free_mb": 300})])
        service, _ = self.service([process], min_free_mb=1024)
        service.render({})
        self.assertTrue(process.killed)
        self.assertEqual(service.stats["budget_restarts"], 1)


class EngineWiringTest(unittest.TestCase):
    def test_disabled_job_uses_the_one_shot_process(self):
        self.assertIsNone(srv.realism_service_for({"persistent": False}, {}, Path("w")))
        self.assertIsNone(srv.realism_service_for(None, {}, Path("w")))
        self.assertEqual(srv.close_realism_service({"service": None}), "off")

    def test_enabled_job_creates_one_service_and_job_end_closes_it(self):
        state = {"persistent": True, "service": None}
        closed = []

        class Fake:
            def __init__(self, *a, **k):
                pass

            def close(self):
                closed.append(1)

            def header(self):
                return "on;calls=0"
        with patch.object(srv, "PersistentRealismWorker", Fake):
            first = srv.realism_service_for(state, {"python": "p", "models": "m"}, Path("w"))
            self.assertIs(srv.realism_service_for(state, {"python": "p", "models": "m"}, Path("w")), first)
        self.assertIn(first, srv.REALISM_SERVICES)
        self.assertEqual(srv.close_all_realism_services(), 1)
        self.assertEqual(closed, [1])
        self.assertNotIn(first, srv.REALISM_SERVICES)

    def test_served_report_flows_through_the_same_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            (temp / "realism").mkdir()
            image = temp / "realism" / "realism-1.png"
            image.write_bytes(b"png")

            class Fake:
                def render(self, request):
                    Fake.request = request
                    return "ok", {"ok": True, "outputs": [{"path": str(image), "personal": False}],
                                  "device": "cuda", "load_seconds": 0.0, "render_seconds": 3.0}
            state = {"persistent": True, "service": Fake(), "timeouts": 0, "recovered": 0, "disabled": ""}
            with patch.object(srv, "subprocess") as fake_subprocess, \
                    patch.object(srv, "validated_realism_outputs", return_value=[image]) as validate:
                fake_subprocess.CompletedProcess = subprocess.CompletedProcess
                fake_subprocess.TimeoutExpired = subprocess.TimeoutExpired
                out = srv.run_realism({"python": "p", "models": "m"}, temp / "f.png", temp / "t.png",
                                      {"x": 0, "y": 0, "width": 10, "height": 10}, [1.0], temp, job_state=state)
            fake_subprocess.run.assert_not_called()
            self.assertEqual(out, [image])
            self.assertEqual(validate.call_args[0][0]["device"], "cuda")
            self.assertEqual(Fake.request["seed_base"], srv.REALISM_SEED_BASE)
            self.assertEqual(state["launches"], 1)

    def test_header_exposed_and_health_advertises(self):
        source = Path(srv.__file__).read_text(encoding="utf-8")
        self.assertIn("X-Retake-Early-Finish, X-Retake-Realism-Persistent", source)
        self.assertIn('"persistent_realism": persistent_realism_enabled()', source)
        self.assertIn("close_all_realism_services()", source[source.index("def cleanup_after_job"):])


class WorkerServeTest(unittest.TestCase):
    def test_serve_answers_each_line_and_survives_bad_requests(self):
        from tools import retake_realism_worker as worker
        calls = []

        def fake_render(args, cache):
            calls.append((args.seed_base, cache is not None))
            cache["renderer"] = "kept"
            return 0, {"ok": True, "outputs": [], "loads": 0 if len(calls) > 1 else 1, "reused": int(len(calls) > 1)}
        good = {"swapped": "s.png", "target": "t.png", "bounds": "{}", "identity_file": "i.json", "out_dir": "o", "seed_base": 9}
        lines = "\n".join([json.dumps({**good, "id": 1}), "not json", json.dumps({"id": 2, "swapped": 3}),
                           json.dumps({**good, "id": 3}), json.dumps({"op": "close"}), json.dumps({**good, "id": 4})]) + "\n"
        out = io.StringIO()
        with patch.object(worker, "render_request", fake_render):
            self.assertEqual(worker.serve(Path("m"), io.StringIO(lines), out), 0)
        rows = out.getvalue().splitlines()
        self.assertTrue(rows[0].startswith(worker.READY_PREFIX))
        reports = [json.loads(row[len(worker.REPORT_PREFIX):]) for row in rows[1:]]
        self.assertEqual([r["id"] for r in reports], [1, None, 2, 3])
        self.assertEqual([r["ok"] for r in reports], [True, False, False, True])
        self.assertEqual(reports[2]["reason"], "ValueError")
        self.assertEqual(calls, [(9, True), (9, True)])

    def test_one_shot_arguments_are_still_required(self):
        from tools import retake_realism_worker as worker
        with self.assertRaises(SystemExit):
            worker.parse_args(["--models-dir", "m"])
        self.assertTrue(worker.parse_args(["--models-dir", "m", "--serve"]).serve)
        self.assertTrue(worker.parse_args(["--models-dir", "m", "--check"]).check)


if __name__ == "__main__":
    unittest.main()
