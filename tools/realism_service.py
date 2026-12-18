"""R118: persistent diffusion realism worker for one Ultra job (opt-in).

Every realism finalist used to start a fresh worker process that loaded the
inpainting checkpoint, the VAE and IP-Adapter FaceID again (R111 measures that
time as X-Retake-Realism-Reload). With RETAKE_PERSISTENT_REALISM=1 the engine
keeps one worker alive for the job and sends each finalist as a JSON line; the
worker keeps the last loaded model and reuses it when the next plan needs the
same one. Switching between the generic and the personal model still loads,
so the rendered plans, seeds and gates are the same as the one-shot path.

It is purely an accelerator and off by default: no GPU measurement exists yet.
Any start-up error, crash or malformed answer kills the worker and the caller
runs the old one-shot process for that finalist; after repeated failures the
persistent path stays off for the job. A timeout is reported as a timeout so
the caller recovers the checkpointed candidates exactly as before. After each
request the worker reports device memory: when allocation grows past the
first request by more than the leak threshold, or free memory falls under the
budget, the worker is closed and the next finalist starts a fresh one. The
worker is always closed at job end.
"""
from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Callable

try:
    from .identity_scorer import _drain, _log, _pump
except ImportError:  # run as a script from tools/
    from identity_scorer import _drain, _log, _pump

READY_PREFIX = "RETAKE_REALISM_READY="
REPORT_PREFIX = "RETAKE_REALISM_REPORT="
READY_TIMEOUT_SECONDS = 180.0
MAX_FAILURES = 2
LEAK_MB = 1024
MIN_FREE_MB = 1024
ENV_FLAG = "RETAKE_PERSISTENT_REALISM"


def persistent_realism_enabled(environ=None) -> bool:
    """Opt-in only: the operator sets RETAKE_PERSISTENT_REALISM=1."""
    return (environ if environ is not None else os.environ).get(ENV_FLAG) == "1"


def _mb(memory: Any, key: str) -> int | None:
    value = memory.get(key) if isinstance(memory, dict) else None
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


class PersistentRealismWorker:
    def __init__(
        self, python: str | Path, worker: Path, models_dir: Path, *, call_timeout: float,
        popen: Callable[..., Any] = subprocess.Popen, popen_options: dict[str, Any] | None = None,
        ready_timeout: float = READY_TIMEOUT_SECONDS, clock: Callable[[], float] = time.monotonic,
        leak_mb: int = LEAK_MB, min_free_mb: int = MIN_FREE_MB,
    ) -> None:
        self.python = str(python)
        self.worker = Path(worker)
        self.models_dir = Path(models_dir)
        self.call_timeout = call_timeout
        self.ready_timeout = ready_timeout
        self.leak_mb = leak_mb
        self.min_free_mb = min_free_mb
        self._popen = popen
        self._popen_options = dict(popen_options or {})
        self._clock = clock
        self._lock = threading.Lock()
        self._process: Any = None
        self._lines: "queue.Queue[str | None] | None" = None
        self._stderr: deque = deque(maxlen=40)
        self._next_id = 0
        self._baseline: int | None = None
        self.failures = 0
        self.disabled = False
        self.stats = {"calls": 0, "starts": 0, "loads": 0, "reused": 0, "fallbacks": 0, "timeouts": 0,
                      "leak_restarts": 0, "budget_restarts": 0, "peak_mb": 0}
        self.last_error = ""

    def _alive(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def _kill(self) -> None:
        process, self._process, self._lines = self._process, None, None
        self._baseline = None
        if process is None:
            return
        for step in (lambda: process.stdin and process.stdin.close(), process.kill, lambda: process.wait(timeout=5)):
            try:
                step()
            except Exception:
                pass

    def _read_until(self, prefix: str, deadline: float, request_id: int | None = None) -> dict[str, Any]:
        assert self._lines is not None
        while True:
            remaining = deadline - self._clock()
            if remaining <= 0:
                raise TimeoutError("realism worker did not answer in time")
            try:
                line = self._lines.get(timeout=min(remaining, 1.0))
            except queue.Empty:
                if not self._alive():
                    raise RuntimeError("realism worker exited")
                continue
            if line is None:
                raise RuntimeError("realism worker exited")
            if not line.startswith(prefix):
                continue  # diffusers' own log lines
            try:
                payload = json.loads(line[len(prefix):])
            except json.JSONDecodeError:
                raise RuntimeError("malformed answer") from None
            if not isinstance(payload, dict):
                raise RuntimeError("malformed answer")
            if request_id is not None and payload.get("id") != request_id:
                continue
            return payload

    def _start(self) -> None:
        if not self.worker.is_file():
            raise FileNotFoundError("realism worker missing")
        self._stderr = deque(maxlen=40)
        options = dict(self._popen_options)
        options.setdefault("env", {**os.environ, "PYTHONIOENCODING": "utf-8"})
        process = self._popen(
            [self.python, str(self.worker), "--models-dir", str(self.models_dir), "--serve"],
            cwd=str(self.worker.parent), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", bufsize=1, **options)
        lines: "queue.Queue[str | None]" = queue.Queue()
        threading.Thread(target=_pump, args=(process.stdout, lines), daemon=True).start()
        threading.Thread(target=_drain, args=(process.stderr, self._stderr), daemon=True).start()
        self._process, self._lines = process, lines
        ready = self._read_until(READY_PREFIX, self._clock() + self.ready_timeout)
        if ready.get("ok") is not True:
            raise RuntimeError("realism worker not ready")
        self.stats["starts"] += 1

    def render(self, request: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
        """("ok", report) with the worker's report (which may itself say ok
        False with checkpointed candidates), ("timeout", None) when the call
        ran out of time, or ("fallback", None) to use the one-shot process."""
        if self.disabled:
            return "fallback", None
        with self._lock:
            try:
                if not self._alive():
                    self._kill()
                    self._start()
                self._next_id += 1
                request_id = self._next_id
                self._process.stdin.write(json.dumps({**request, "id": request_id}) + "\n")
                self._process.stdin.flush()
                report = self._read_until(REPORT_PREFIX, self._clock() + self.call_timeout, request_id)
            except TimeoutError:
                self.stats["timeouts"] += 1
                self._kill()
                _log("[Gerçekçilik] Kalıcı işçi süre sınırını aştı; ara adaylar kalite kontrolüne alınacak.")
                return "timeout", None
            except Exception as error:
                self.failures += 1
                self.stats["fallbacks"] += 1
                self.last_error = type(error).__name__
                self._kill()
                if self.failures >= MAX_FAILURES:
                    self.disabled = True
                _log("[Gerçekçilik] Kalıcı işçi kullanılamadı; bu aday için tek seferlik sürece dönülüyor"
                     + ("; bu işte kapatıldı." if self.disabled else "."))
                return "fallback", None
            self.failures = 0
            self.stats["calls"] += 1
            for key in ("loads", "reused"):
                value = report.get(key)
                if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                    self.stats[key] += value
            self._check_memory(report.get("memory"))
            return "ok", report

    def _check_memory(self, memory: Any) -> None:
        allocated, free = _mb(memory, "allocated_mb"), _mb(memory, "free_mb")
        if allocated is not None:
            self.stats["peak_mb"] = max(self.stats["peak_mb"], allocated)
            if self._baseline is None:
                self._baseline = allocated
            elif allocated - self._baseline > self.leak_mb:
                self.stats["leak_restarts"] += 1
                _log("[Gerçekçilik] Kalıcı işçinin bellek kullanımı büyüdü; işçi yeniden başlatılacak.")
                self._kill()
                return
        if free is not None and free < self.min_free_mb:
            self.stats["budget_restarts"] += 1
            _log("[Gerçekçilik] Ekran kartında boş bellek azaldı; kalıcı işçi kapatıldı.")
            self._kill()

    def close(self) -> None:
        with self._lock:
            if self._process is None:
                return
            if self._alive():
                try:
                    self._process.stdin.write(json.dumps({"op": "close"}) + "\n")
                    self._process.stdin.flush()
                    self._process.wait(timeout=10)
                except Exception:
                    pass
            self._kill()

    def header(self) -> str:
        """X-Retake-Realism-Persistent value (counts only)."""
        s = self.stats
        return (f"on;calls={s['calls']};starts={s['starts']};loads={s['loads']};reused={s['reused']};"
                f"fallbacks={s['fallbacks']};timeouts={s['timeouts']};leak-restarts={s['leak_restarts']};"
                f"budget-restarts={s['budget_restarts']};peak-mb={s['peak_mb']}"
                + (";disabled" if self.disabled else ""))
