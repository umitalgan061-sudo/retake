"""Per-job stage timing and resource sampling (R56, Package B, report only).

Nothing here changes a decision: the job reports where its time went and how
much GPU/system memory the device used while it ran. Every measurement can
fail; a failure is reported as ``unmeasured`` and never breaks the job.

VRAM comes from ``nvidia-smi`` and is **device-wide** (other programs count
too); RAM is the system's used memory, not this process alone. Both are labelled
that way in the report.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
import time
from typing import Any, Callable

# Engine stage index (JOB_STAGES order) -> short report key.
STAGE_KEYS = ("references", "identity", "reinforce", "appearance", "composite", "realism", "measure")
PHASE_KEYS = {"refine": "refine", "realism": "realism-final", "extra": "extra", "judge": "judge",
              "hold": "hold", "analysis": "analysis", "generate": "generate", "references": "references",
              "measure": "measure"}
KEY = re.compile(r"^[a-z][a-z-]{0,23}$")
SAMPLE_INTERVAL_SECONDS = 2.0
NVIDIA_TIMEOUT_SECONDS = 5.0
MAX_SAMPLES = 20000   # ~11 h at 2 s: bounded memory for a runaway job


class StageClock:
    """Wall-clock seconds per stage key. ``enter`` closes the running stage."""

    def __init__(self, clock: Callable[[], float] = time.monotonic, queued: float = 0.0) -> None:
        self._clock = clock
        self.queued = max(0.0, float(queued or 0.0))
        self._started = clock()
        self._current: str | None = None
        self._since = 0.0
        self.seconds: dict[str, float] = {}
        self.counts: dict[str, int] = {}
        self._lock = threading.Lock()

    def enter(self, key: str | None) -> None:
        now = self._clock()
        with self._lock:
            if key is not None and key == self._current:
                return  # the same stage reported again (a cached pass, a progress tick)
            if self._current is not None:
                self.seconds[self._current] = self.seconds.get(self._current, 0.0) + max(0.0, now - self._since)
            if key is not None and KEY.match(key):
                self._current = key
                self.counts[key] = self.counts.get(key, 0) + 1
            else:
                self._current = None
            self._since = now

    def stage(self, index: int) -> None:
        self.enter(STAGE_KEYS[int(index) % len(STAGE_KEYS)])

    def phase(self, kind: str) -> None:
        self.enter(PHASE_KEYS.get(kind))

    def header(self) -> str:
        """``v1;identity=182.4x6;realism=95.0x1;…;queue=0.0;total=643.1`` (seconds × entries).
        ``queue`` is the wait from the request to the worker start; model loading runs inside
        each stage's subprocess and is not separated (reported as unmeasured by the web)."""
        self.enter(None)
        total = max(0.0, self._clock() - self._started)
        parts = [f"{key}={value:.1f}x{self.counts.get(key, 0)}"
                 for key, value in sorted(self.seconds.items(), key=lambda item: -item[1])[:16]]
        return ";".join(["v1", *parts, f"queue={self.queued:.1f}", f"total={total:.1f}"])


def _no_window() -> dict[str, Any]:
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}


def query_gpu(runner: Callable[..., Any] = subprocess.run) -> dict[str, Any] | None:
    """First GPU: name, total and used VRAM (MB), utilisation (%), or None."""
    binary = shutil.which("nvidia-smi")
    if binary is None:
        return None
    completed = runner(
        [binary, "--query-gpu=name,memory.total,memory.used,utilization.gpu", "--format=csv,noheader,nounits"],
        capture_output=True, text=True, timeout=NVIDIA_TIMEOUT_SECONDS, check=False, **_no_window())
    if completed.returncode != 0:
        return None
    line = (completed.stdout or "").strip().splitlines()[:1]
    fields = [field.strip() for field in line[0].split(",")] if line else []
    if len(fields) != 4:
        return None
    try:
        total, used, util = float(fields[1]), float(fields[2]), float(fields[3])
    except ValueError:
        return None
    if not (0 < total < 10_000_000 and 0 <= used <= total and 0 <= util <= 100):
        return None
    name = re.sub(r"[^A-Za-z0-9 ._-]", "", fields[0])[:40].strip() or "gpu"
    return {"name": name, "total": total, "used": used, "util": util}


def system_memory() -> tuple[float, float] | None:
    """(total MB, used MB) of the whole system, or None."""
    try:
        if sys.platform == "win32":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong),
                            ("total", ctypes.c_ulonglong), ("available", ctypes.c_ulonglong),
                            ("page_total", ctypes.c_ulonglong), ("page_available", ctypes.c_ulonglong),
                            ("virtual_total", ctypes.c_ulonglong), ("virtual_available", ctypes.c_ulonglong),
                            ("extended", ctypes.c_ulonglong)]
            status = Status()
            status.length = ctypes.sizeof(Status)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return None
            total, available = status.total, status.available
        else:
            values: dict[str, int] = {}
            with open("/proc/meminfo", encoding="ascii") as handle:
                for line in handle:
                    name, _, rest = line.partition(":")
                    if name in ("MemTotal", "MemAvailable"):
                        values[name] = int(rest.split()[0]) * 1024
            total, available = values["MemTotal"], values["MemAvailable"]
    except Exception:
        return None
    if total <= 0 or not 0 <= available <= total:
        return None
    return total / 1048576, (total - available) / 1048576


def parse_linux_cpu_times(line: str) -> tuple[int, int] | None:
    """Cumulative device CPU (total, busy) ticks. Do not double-count guests."""
    fields = line.split()
    if not fields or fields[0] != "cpu" or len(fields) < 5:
        return None
    try:
        values = [int(v) for v in fields[1:9]]
    except ValueError:
        return None
    if any(v < 0 for v in values):
        return None
    total = sum(values)
    idle = values[3] + (values[4] if len(values) > 4 else 0)
    return (total, total - idle) if total > 0 else None


def system_cpu_times() -> tuple[int, int] | None:
    """Device-wide CPU counters, with no extra dependency."""
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes
            idle, kernel, user = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
            if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
                return None
            def ticks(value):
                return (int(value.dwHighDateTime) << 32) | int(value.dwLowDateTime)
            total = ticks(kernel) + ticks(user)
            busy = total - ticks(idle)
            return (total, busy) if total > 0 and 0 <= busy <= total else None
        if sys.platform.startswith("linux"):
            with open("/proc/stat", encoding="ascii") as handle:
                return parse_linux_cpu_times(handle.readline())
    except Exception:
        return None
    return None


def cpu_percent(previous: tuple[int, int] | None, current: tuple[int, int] | None) -> float | None:
    if previous is None or current is None:
        return None
    total, busy = current[0] - previous[0], current[1] - previous[1]
    return 100.0 * busy / total if total > 0 and 0 <= busy <= total else None


_SNAPSHOT_LOCK = threading.Lock()
_SNAPSHOT: dict[str, Any] = {"at": -1e9, "value": None}
SNAPSHOT_MAX_AGE_SECONDS = 15.0


def gpu_snapshot(query: Callable[[], dict[str, Any] | None] = query_gpu,
                 clock: Callable[[], float] = time.monotonic) -> dict[str, Any]:
    """R57: the device's VRAM for /health, cached so polling never floods nvidia-smi.
    ``{"measured": False}`` when there is no reading; VRAM is device-wide."""
    with _SNAPSHOT_LOCK:
        now = clock()
        if now - _SNAPSHOT["at"] < SNAPSHOT_MAX_AGE_SECONDS and _SNAPSHOT["value"] is not None:
            return dict(_SNAPSHOT["value"])
        try:
            reading = query()
        except Exception:
            reading = None
        value: dict[str, Any] = ({"measured": True, "name": reading["name"], "vram_total_mb": round(reading["total"]),
                                  "vram_used_mb": round(reading["used"]),
                                  "vram_free_mb": round(reading["total"] - reading["used"]),
                                  "utilization": round(reading["util"]), "scope": "device"}
                                 if reading is not None else {"measured": False})
        _SNAPSHOT.update(at=now, value=value)
        return dict(value)


class ResourceSampler:
    """Samples device VRAM and system RAM on a daemon thread while a job runs."""

    def __init__(self, interval: float = SAMPLE_INTERVAL_SECONDS,
                 gpu: Callable[[], dict[str, Any] | None] = query_gpu,
                 memory: Callable[[], tuple[float, float] | None] = system_memory,
                 cpu: Callable[[], tuple[int, int] | None] = system_cpu_times) -> None:
        self.interval = max(0.05, float(interval))
        self._gpu, self._memory, self._cpu = gpu, memory, cpu
        self._attempts = 0
        self._previous_cpu: tuple[int, int] | None = None
        self.cpu: list[float] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.gpu_name = ""
        self.vram_total = 0.0
        self.vram: list[float] = []
        self.util: list[float] = []
        self.ram_total = 0.0
        self.ram: list[float] = []
        self.gpu_error = ""

    def sample(self) -> None:
        # Bound attempts even if RAM cannot be measured.
        if self._attempts >= MAX_SAMPLES:
            return
        self._attempts += 1
        try:
            current = self._cpu()
            utilization = cpu_percent(self._previous_cpu, current)
            if current is not None:
                self._previous_cpu = current
            if utilization is not None:
                self.cpu.append(utilization)
        except Exception:
            pass
        if not self.gpu_error:
            try:
                reading = self._gpu()
            except Exception as error:  # nvidia-smi hung or is broken
                reading, self.gpu_error = None, "error:" + type(error).__name__
            if reading is None and not self.gpu_error:
                self.gpu_error = "no-reading" if not self.vram else ""
            if reading is not None:
                self.gpu_name, self.vram_total = reading["name"], reading["total"]
                self.vram.append(reading["used"])
                self.util.append(reading["util"])
        try:
            memory = self._memory()
        except Exception:
            memory = None
        if memory is not None:
            self.ram_total = memory[0]
            self.ram.append(memory[1])

    def _run(self) -> None:
        while not self._stop.is_set():
            self.sample()
            self._stop.wait(self.interval)

    def start(self) -> "ResourceSampler":
        if os.environ.get("RETAKE_RESOURCE_SAMPLING", "1") == "0":
            self.gpu_error = "disabled"
            return self
        try:
            thread = threading.Thread(target=self._run, name="retake-resources", daemon=True)
            thread.start()
            self._thread = thread
        except Exception as error:  # the job must start even when sampling cannot
            self.gpu_error = "error:" + type(error).__name__
        return self

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=NVIDIA_TIMEOUT_SECONDS + 1)

    def header(self) -> str:
        """``v1;gpu=…;vram_total=…;vram_peak=…;vram_mean=…;util_mean=…;ram_total=…;ram_peak=…;samples=n``.
        Missing parts say ``unmeasured``; VRAM is device-wide, RAM system-wide."""
        parts = ["v1"]
        if self.vram:
            parts += [f"gpu={self.gpu_name.replace(';', ' ')}", f"vram_total={self.vram_total:.0f}",
                      f"vram_peak={max(self.vram):.0f}", f"vram_mean={sum(self.vram) / len(self.vram):.0f}",
                      f"util_mean={sum(self.util) / len(self.util):.0f}"]
        else:
            parts.append("vram=unmeasured:" + (self.gpu_error or "no-sample"))
        if self.ram:
            parts += [f"ram_total={self.ram_total:.0f}", f"ram_peak={max(self.ram):.0f}"]
        else:
            parts.append("ram=unmeasured")
        if self.cpu:
            parts += [f"cpu_mean={sum(self.cpu) / len(self.cpu):.0f}", f"cpu_peak={max(self.cpu):.0f}",
                      f"cpu_samples={len(self.cpu)}"]
        else:
            parts.append("cpu=unmeasured")
        parts += [f"samples={max(len(self.vram), len(self.ram), len(self.cpu))}", f"interval={self.interval:g}"]
        return ";".join(parts)
