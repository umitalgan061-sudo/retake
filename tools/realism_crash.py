"""R99: why the local realism worker ended without a report.

The 17 Dec mirror job stopped its realism finalists with ``worker-crash`` and
the report could not say why. The exit is classified from the return code and
the last lines of stderr only (no paths or text are kept), together with how
full system RAM was at that moment, so a memory crash can be told apart from a
driver or import failure.
"""
from __future__ import annotations

import re

# Windows NTSTATUS exit codes the worker can die with.
_NTSTATUS = {
    0xC0000005: "access-violation",
    0xC00000FD: "stack-overflow",
    0xC0000409: "fast-fail",
    0xC0000017: "ram-oom",
    0xC000012D: "ram-oom",  # commitment limit (page file exhausted)
}
_PATTERNS = (
    ("cuda-oom", re.compile(r"CUDA out of memory|OutOfMemoryError|CUBLAS_STATUS_ALLOC_FAILED|"
                            r"cudaErrorMemoryAllocation|out of memory on device", re.I)),
    ("ram-oom", re.compile(r"\bMemoryError\b|Unable to allocate|std::bad_alloc|"
                           r"DefaultCPUAllocator: not enough memory|paging file is too small", re.I)),
    ("cuda-error", re.compile(r"CUDA error|cudnn|device-side assert|CUDA_ERROR", re.I)),
    ("import-error", re.compile(r"ModuleNotFoundError|ImportError|DLL load failed", re.I)),
    ("model-missing", re.compile(r"FileNotFoundError|No such file or directory", re.I)),
)
CLASSES = ("cuda-oom", "ram-oom", "cuda-error", "import-error", "model-missing", "access-violation",
           "stack-overflow", "fast-fail", "killed", "exception", "no-report", "unknown")


def exit_code_text(returncode) -> str:
    if not isinstance(returncode, int) or isinstance(returncode, bool):
        return "none"
    if returncode < 0 or returncode > 255:
        return f"0x{returncode & 0xFFFFFFFF:08X}"
    return str(returncode)


def classify_worker_exit(returncode, stderr: str | None) -> str:
    """One of CLASSES; stderr is read, never stored."""
    tail = "\n".join(str(stderr or "").splitlines()[-60:])
    for name, pattern in _PATTERNS:
        if pattern.search(tail):
            return name
    if isinstance(returncode, int) and not isinstance(returncode, bool):
        code = returncode & 0xFFFFFFFF
        if code in _NTSTATUS:
            return _NTSTATUS[code]
        if returncode in (-9, 137, -15, 143):
            return "killed"
        if returncode == 0:
            return "no-report"
    if "Traceback (most recent call last)" in tail:
        return "exception"
    return "unknown"


def record_crash(state: dict | None, returncode, stderr: str | None, memory=None) -> str:
    """Count the crash in the job state and return its class."""
    kind = classify_worker_exit(returncode, stderr)
    if state is None:
        return kind
    state["crashes"] = int(state.get("crashes", 0)) + 1
    state["crash_class"] = kind
    state["crash_code"] = exit_code_text(returncode)
    if memory:
        total, used = memory
        if total > 0:
            state["crash_ram"] = round(100 * used / total)
    return kind


def crash_header(state: dict | None) -> str:
    """X-Retake-Realism-Crash: v1;crashes=0 or the last crash's class."""
    if not state or not state.get("crashes"):
        return "v1;crashes=0"
    parts = [f"crashes={int(state['crashes'])}", f"class={state.get('crash_class', 'unknown')}",
             f"rc={state.get('crash_code', 'none')}"]
    if isinstance(state.get("crash_ram"), int):
        parts.append(f"ram={state['crash_ram']}")
    parts.append("retry=on" if state.get("retry") else "retry=off")
    return "v1;" + ";".join(parts)


def _seconds(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if 0 <= value < 86400 else None


def record_launch(state: dict | None, report: dict | None) -> None:
    """R111: one worker launch, with its own reported load and render time.

    Every finalist starts a fresh worker process, so the diffusion models are
    loaded again each time. Only the numbers the worker itself reported are
    kept; a launch without a report counts but adds no seconds.
    """
    if state is None:
        return
    state["launches"] = int(state.get("launches", 0)) + 1
    if not isinstance(report, dict):
        return
    load = _seconds(report.get("load_seconds"))
    render = _seconds(report.get("render_seconds"))
    if load is not None:
        state["load_reports"] = int(state.get("load_reports", 0)) + 1
        state["load_total"] = float(state.get("load_total", 0.0)) + load
        if "first_load" not in state:
            state["first_load"] = load
    if render is not None:
        state["render_total"] = float(state.get("render_total", 0.0)) + render


def reload_header(state: dict | None) -> str:
    """X-Retake-Realism-Reload: how much time model reloading took.

    would_save_s is an estimate (est=1): if one worker stayed loaded across
    finalists, the loads after the first one would not repeat. It is not a
    measurement of a persistent worker, which does not exist yet.
    """
    if not state or not state.get("launches"):
        return "v1;launches=0"
    parts = [f"launches={int(state['launches'])}"]
    reports = int(state.get("load_reports", 0))
    parts.append(f"reports={reports}")
    if reports:
        total = float(state.get("load_total", 0.0))
        first = float(state.get("first_load", 0.0))
        parts += [f"load_s={total:.1f}", f"first_load_s={first:.1f}",
                  f"render_s={float(state.get('render_total', 0.0)):.1f}"]
        if reports >= 2:
            parts += [f"would_save_s={max(0.0, total - first):.1f}", "est=1"]
    return "v1;" + ";".join(parts)
