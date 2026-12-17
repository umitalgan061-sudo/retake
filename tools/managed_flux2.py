"""Opt-in, one-shot local FLUX worker. No listener, network, or persistent GPU."""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time
import threading
from pathlib import Path

MODEL = "retake-local/flux2-klein-4b"
MAX_BODY = 32 * 1024 * 1024
MAX_RESPONSE = 32 * 1024 * 1024
FAILURE_COOLDOWN_SECONDS = 120
_FAILURE_LOCK = threading.Lock()
_retry_after = 0.0
_last_failure = ""
_failure_count = 0
_last_error_class = ""
_last_oom_retries = 0   # R63: seeds the last successful job had to retry after a GPU memory error
_OOM_RETRY = re.compile(rb"^RETAKE_FLUX_OOM_RETRY=(\d{1,2})\s*$")
# R33: a load/launch failure can be transient (host RAM or VRAM still held by
# another stage). A job may try FLUX once more after the cooldown; dependency,
# model-file, capability, inference and output failures are never retried.
RETRYABLE_JOB_FAILURES = frozenset({"worker-load", "worker-failed", "host-memory",
                                    "gpu-memory", "windows-native-crash"})
_ERROR_CLASS = re.compile(rb"^RETAKE_FLUX_ERROR=([A-Za-z_][A-Za-z0-9_.]{0,79})\s*$")

class ManagedFluxError(RuntimeError):
    def __init__(self, category, error_class=""):
        super().__init__("Managed FLUX edit failed: " + category)
        self.category = category
        self.error_class = error_class


def error_class_from(stderr):
    """Exception class name the worker printed; never message, path or prompt."""
    for line in reversed(stderr.splitlines()):
        match = _ERROR_CLASS.match(line.strip())
        if match:
            return match.group(1).decode("ascii")
    return ""


def failure_category(stderr, code):
    text = stderr.lower()
    if any(x in text for x in (b'out of memory', b'outofmemoryerror', b'cuda_error_out_of_memory',
                               b'insufficient available gpu memory')):
        return 'gpu-memory'
    # R33: torch's CPU allocator reports "DefaultCPUAllocator: not enough
    # memory"; that was misfiled as a generic worker-load failure.
    if any(x in text for x in (b'winerror 1455', b'paging file is too small', b'cannot allocate memory', b'memoryerror',
                               b'defaultcpuallocator', b'not enough memory', b'unable to allocate', b'bad_alloc')):
        return 'host-memory'
    if b'bf16 support' in text or b'bf16 not supported' in text:
        return 'gpu-capability'
    if any(x in text for x in (b'no such file', b'localentrynotfounderror', b'not a valid model', b'safetensorerror')):
        return 'model-files'
    if code & 0xffffffff in (0xc0000409, 0xc0000005, 0xc00000fd):
        return 'windows-native-crash'
    if any(x in text for x in (b'modulenotfounderror', b'importerror', b'dll load failed')):
        return 'dependency'
    if b'cuda' in text and b'error' in text:
        return 'cuda-runtime'
    # Progress is emitted before each stage, so even an abrupt process exit
    # can be attributed to the last stage reached. Never expose raw stderr.
    markers = {b"RETAKE_FLUX_STAGE="+stage.encode(): "worker-"+stage
               for stage in ("input", "load", "inference", "output")}
    for line in reversed(stderr.splitlines()):
        if line.strip() in markers:
            return markers[line.strip()]
    return "worker-failed"

def oom_retries_from(stderr):
    """R63: how many seeds the worker retried after a GPU memory error (0 when none)."""
    found = [int(m.group(1)) for m in (_OOM_RETRY.match(line.strip()) for line in stderr.splitlines()) if m]
    return max(found) if found else 0


def record_failure(category, code=0, error_class=""):
    global _retry_after, _last_failure, _failure_count, _last_error_class
    with _FAILURE_LOCK:
        _retry_after = time.monotonic() + FAILURE_COOLDOWN_SECONDS
        _last_failure = str(category)
        _last_error_class = str(error_class)
        _failure_count += 1
    try:
        suffix = f"; error={error_class}" if error_class else ""
        print(f'[NIM] Managed FLUX failed: {category}; code={code}{suffix}; cooldown={FAILURE_COOLDOWN_SECONDS}s', flush=True)
    except (OSError, UnicodeError):
        pass  # Diagnostics must never replace the actual worker error.

def reset_failure():
    global _retry_after, _last_failure, _last_error_class
    with _FAILURE_LOCK:
        _retry_after = 0.0
        _last_failure = ""
        _last_error_class = ""


def managed_diagnostics():
    """Aggregate operational state only; never paths, prompts or images."""
    with _FAILURE_LOCK:
        remaining=max(0,round(_retry_after-time.monotonic()))
        return {"last_failure":_last_failure,"failure_count":_failure_count,
                "cooldown_seconds":remaining,"last_error_class":_last_error_class,
                "last_oom_retries":_last_oom_retries}


def flux_job_blocked(job):
    """True when this job must not launch FLUX again (read-only check)."""
    if not isinstance(job, dict) or not job.get("failure"):
        return False
    if job["failure"] not in RETRYABLE_JOB_FAILURES or job.get("retry"):
        return True
    return managed_diagnostics()["cooldown_seconds"] > 0


def claim_flux_attempt(job):
    """Permit a launch; after a retryable failure, spend the single retry."""
    if flux_job_blocked(job):
        return False
    if isinstance(job, dict) and job.get("failure"):
        job["retry"] = "attempted"
    return True


def note_flux_success(job):
    """A launch after a failure produced an edit: the job recovered."""
    if isinstance(job, dict) and job.get("failure"):
        job["failure"] = ""
        job["error_class"] = ""
        job["retry"] = "recovered"


def note_flux_failure(job, error):
    if isinstance(job, dict):
        job["failure"] = error.category
        job["error_class"] = getattr(error, "error_class", "")
        if job.get("retry") == "attempted":
            job["retry"] = "failed"


def proof_path():
    return Path.home() / ".retake" / "flux2-managed.json"

def read_proof():
    try:
        record = json.loads(proof_path().read_text(encoding="utf-8-sig"))
        return record if isinstance(record, dict) else {}
    except (OSError, ValueError):
        return {}


def managed_portrait_limit():
    proof = read_proof()
    return 4 if proof.get("synthetic_edit_passed") is True and proof.get("portrait_references_tested") == 4 else 2


def managed_config():
    try:
        cfg = read_proof()
        python = Path.home() / "retake-flux2-venv" / "Scripts" / "python.exe"
        model = Path.home() / "retake-models" / "FLUX.2-klein-4B"
        if (cfg.get("model") == MODEL and cfg.get("ready") is True
                and cfg.get("synthetic_edit_passed") is True
                and cfg.get("offload") == "sequential" and cfg.get("max_edge") == 512
                and python.is_file() and (model / "model_index.json").is_file()):
            return python, model
    except (OSError, ValueError, AttributeError):
        pass
    return None

def isolated_env():
    env = os.environ.copy()
    prefix = env.pop("CONDA_PREFIX", "")
    if prefix:
        root = os.path.normcase(os.path.abspath(prefix))
        env["PATH"] = os.pathsep.join(p for p in env.get("PATH", "").split(os.pathsep)
            if p and not (os.path.normcase(os.path.abspath(p)) == root
                          or os.path.normcase(os.path.abspath(p)).startswith(root + os.sep)))
    for key in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "CONDA_DEFAULT_ENV"):
        env.pop(key, None)
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    return env

def clean_worker_timings(value):
    """Only four bounded numeric durations; no paths, prompts or unknown keys."""
    import math
    keys = ("input", "load", "inference", "encode")
    if not isinstance(value, dict) or set(value) != set(keys):
        return None
    if any(type(value[k]) not in (int,float) or not math.isfinite(value[k]) or not 0 <= value[k] <= 86400 for k in keys):
        return None
    return {k: round(float(value[k]),3) for k in keys}


def managed_request(port, path, payload=None, timeout=360):
    global _last_oom_retries
    if port != 0:
        raise ValueError("Managed editor is not an HTTP endpoint")
    cfg = managed_config()
    if path == "/v1/health/ready" and payload is None:
        return cfg is not None
    if not cfg or path != "/v1/images/edits" or not isinstance(payload, dict) or payload.get("model") != MODEL:
        raise ValueError("Managed editor unavailable")
    with _FAILURE_LOCK:
        if time.monotonic() < _retry_after:
            raise ManagedFluxError("cooldown")
    data_seeds = payload.get("seeds")
    data = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    if len(data) > MAX_BODY:
        raise ValueError("Managed edit exceeds input limit")
    python, model = cfg
    runner = Path(__file__).with_name("local_flux2_editor.py")
    with tempfile.TemporaryDirectory(prefix="retake-flux2-job-") as folder:
        output = Path(folder) / "response.json"
        args = [str(python), str(runner), "--model-dir", str(model),
                "--offload", "sequential", "--max-edge", "512", "--one-shot-output", str(output)]
        options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        # subprocess.run waits for process exit (and kills on timeout), so
        # model allocations are gone before the next FaceFusion CUDA call.
        # Keep worker stderr private: read only a bounded tail, log a fixed
        # category and numeric exit code, never paths, prompts or image data.
        # R42: a seed batch loads the model once; allow time per extra seed.
        extra = max(0, len(payload.get("seeds") or [0]) - 1)
        budget = min(360 + 120 * extra, timeout)
        deadline = time.monotonic() + budget
        # A generic load failure can be transient (the same model may pass
        # a standalone probe). One clean subprocess retry is permitted,
        # never for OOM, dependency, inference, invalid output or timeout.
        for attempt in range(2):
            try:
                with tempfile.TemporaryFile() as errors:
                    remaining = budget if attempt == 0 else min(120, deadline-time.monotonic())
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired(args, budget)
                    result = subprocess.run(args, input=data, stdout=subprocess.DEVNULL, stderr=errors,
                                            timeout=remaining, check=False, env=isolated_env(), **options)
                    errors.seek(0, os.SEEK_END)
                    errors.seek(max(0, errors.tell() - 16384))
                    detail = errors.read()
            except subprocess.TimeoutExpired:
                record_failure("timeout")
                raise ManagedFluxError("timeout") from None
            except OSError:
                record_failure("launch-failed")
                raise ManagedFluxError("launch-failed") from None
            if not result.returncode:
                _last_oom_retries = oom_retries_from(detail)
                if _last_oom_retries:
                    print(f"[NIM] FLUX recovered {_last_oom_retries} seed(s) after a GPU memory error.", flush=True)
                break
            category = failure_category(detail, result.returncode)
            error_class = error_class_from(detail)
            if attempt == 0 and category == "worker-load" and deadline-time.monotonic() >= 60:
                output.unlink(missing_ok=True)
                print("[NIM] FLUX load failed; one bounded fresh-process retry.",flush=True)
                continue
            record_failure(category, result.returncode, error_class)
            raise ManagedFluxError(category, error_class)
        try:
            if not output.is_file() or not 0 < output.stat().st_size <= MAX_RESPONSE:
                raise ValueError("missing or oversized result")
            payload = json.loads(output.read_text(encoding="utf-8"))
            expected = len(data_seeds) if data_seeds else 1
            rows = payload.get("data") if isinstance(payload, dict) else None
            if (not isinstance(rows, list) or len(rows) != expected
                    or any(not isinstance(row, dict) or not isinstance(row.get("b64_json"), str)
                           or not row["b64_json"].strip() for row in rows)):
                raise ValueError("invalid result")
        except (OSError, ValueError):
            record_failure("invalid-result")
            raise ManagedFluxError("invalid-result") from None
        reset_failure()
        measured = clean_worker_timings(payload.get("retake_timings"))
        # Old workers and malformed optional telemetry remain compatible.
        payload.pop("retake_timings", None)
        if measured is not None:
            payload["retake_timings"] = measured
        return payload
