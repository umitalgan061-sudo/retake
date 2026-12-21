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

    @property
    def current(self) -> str | None:
        """R103: the stage running now (``None`` between stages), for the sampler."""
        with self._lock:
            return self._current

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


def system_commit() -> tuple[float, float] | None:
    """R101: Windows commit charge (limit MB, used MB), or None elsewhere.

    The commit limit is RAM plus the page file; running out of it is what makes
    Windows refuse allocations even while some RAM still looks free."""
    if sys.platform != "win32":
        return None
    try:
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
        total, available = status.page_total, status.page_available
    except Exception:
        return None
    if total <= 0 or not 0 <= available <= total:
        return None
    return total / 1048576, (total - available) / 1048576


def descendants(parents: dict[int, int], root: int) -> set[int]:
    """``root`` and every process whose parent chain reaches it (cycle safe)."""
    children: dict[int, list[int]] = {}
    for pid, parent in parents.items():
        if pid != parent:
            children.setdefault(parent, []).append(pid)
    found, stack = {root}, [root]
    while stack and len(found) < 4096:
        for child in children.get(stack.pop(), ()):
            if child not in found:
                found.add(child)
                stack.append(child)
    return found


def _linux_process_tree(root: int) -> tuple[float, int] | None:
    parents: dict[int, int] = {}
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        try:
            with open(f"/proc/{name}/stat", encoding="ascii", errors="replace") as handle:
                stat = handle.read()
            parents[int(name)] = int(stat[stat.rindex(")") + 2:].split()[1])
        except (OSError, ValueError, IndexError):
            continue
    page = os.sysconf("SC_PAGE_SIZE")
    total, count = 0, 0
    for pid in descendants(parents, root):
        try:
            with open(f"/proc/{pid}/statm", encoding="ascii") as handle:
                total += int(handle.read().split()[1]) * page
            count += 1
        except (OSError, ValueError, IndexError):
            continue
    return (total / 1048576, count) if count else None


def _windows_process_tree(root: int) -> tuple[float, int] | None:
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                    ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                    ("parent", wintypes.DWORD), ("priority", ctypes.c_long), ("flags", wintypes.DWORD),
                    ("exe", wintypes.WCHAR * 260)]

    class Counters(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("faults", wintypes.DWORD),
                    ("peak_working_set", ctypes.c_size_t), ("working_set", ctypes.c_size_t),
                    ("quota_peak_paged", ctypes.c_size_t), ("quota_paged", ctypes.c_size_t),
                    ("quota_peak_nonpaged", ctypes.c_size_t), ("quota_nonpaged", ctypes.c_size_t),
                    ("pagefile", ctypes.c_size_t), ("peak_pagefile", ctypes.c_size_t)]

    kernel32 = ctypes.windll.kernel32
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.OpenProcess.restype = wintypes.HANDLE
    snapshot = kernel32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if not snapshot or snapshot == wintypes.HANDLE(-1).value:
        return None
    parents: dict[int, int] = {}
    try:
        entry = Entry()
        entry.size = ctypes.sizeof(Entry)
        ok = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while ok and len(parents) < 65536:
            parents[int(entry.pid)] = int(entry.parent)
            ok = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    total, count = 0, 0
    for pid in descendants(parents, root):
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            continue
        try:
            counters = Counters()
            counters.size = ctypes.sizeof(Counters)
            if kernel32.K32GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.size):
                total += counters.working_set
                count += 1
        finally:
            kernel32.CloseHandle(handle)
    return (total / 1048576, count) if count else None


def retake_memory(root: int | None = None) -> tuple[float, int] | None:
    """R101: resident RAM (MB) of this engine process and all its children
    (realism worker, FLUX, FaceFusion runs), and how many processes that was.
    None when it cannot be read; never raises."""
    try:
        root = os.getpid() if root is None else root
        if sys.platform == "win32":
            return _windows_process_tree(root)
        if os.path.isdir("/proc"):
            return _linux_process_tree(root)
    except Exception:
        return None
    return None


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


GPU_BUSY = 70.0        # R103: mean GPU use that reads as GPU-bound
GPU_IDLE = 20.0        # a sample below this is "GPU waiting"
CPU_BUSY = 60.0        # device-wide CPU mean that reads as CPU-bound
MAX_STAGE_BUCKETS = 16
OUTSIDE_STAGE = "between"


def classify_stage(bucket: dict[str, float]) -> str:
    """R103 (report only, an estimate): what most likely held a stage back.
    ``gpu`` busy GPU, ``memory`` system RAM at >=95 % in most samples, ``cpu``
    busy CPU with a waiting GPU, ``wait`` GPU and CPU both low (model loading,
    disk, process start or one busy core: device-wide CPU hides a single-thread
    bottleneck), ``mixed`` otherwise, ``few`` with under three samples."""
    count = bucket.get("n", 0)
    if count < 3:
        return "few"
    util = bucket["util_sum"] / bucket["gpu_n"] if bucket.get("gpu_n") else None
    cpu = bucket["cpu_sum"] / bucket["cpu_n"] if bucket.get("cpu_n") else None
    if bucket.get("ram_n") and bucket["ram_high"] / bucket["ram_n"] >= .5:
        return "memory"
    if util is not None and util >= GPU_BUSY:
        return "gpu"
    if cpu is not None and cpu >= CPU_BUSY and (util is None or util < 40):
        return "cpu"
    if util is not None and util < 25 and (cpu is None or cpu < 35):
        return "wait"
    return "mixed" if util is not None or cpu is not None else "few"


class ResourceSampler:
    """Samples device VRAM and system RAM on a daemon thread while a job runs."""

    def __init__(self, interval: float = SAMPLE_INTERVAL_SECONDS,
                 gpu: Callable[[], dict[str, Any] | None] = query_gpu,
                 memory: Callable[[], tuple[float, float] | None] = system_memory,
                 cpu: Callable[[], tuple[int, int] | None] = system_cpu_times,
                 process: Callable[[], tuple[float, int] | None] = retake_memory,
                 commit: Callable[[], tuple[float, float] | None] = system_commit,
                 stage: Callable[[], str | None] | None = None) -> None:
        self.interval = max(0.05, float(interval))
        self._gpu, self._memory, self._cpu = gpu, memory, cpu
        self._process, self._commit = process, commit
        # R101: Retake's own process tree beside the system figure, so a full
        # RAM can be told apart: this engine's processes or other programs.
        self.retake: list[float] = []
        self.retake_procs = 0
        self.retake_at_ram_peak: float | None = None
        self.commit_total = 0.0
        self.commit: list[float] = []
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
        # R103: each sample is also filed under the stage running when it was taken.
        self._stage = stage
        self.stages: dict[str, dict[str, float]] = {}

    def _bucket(self) -> dict[str, float] | None:
        if self._stage is None:
            return None
        try:
            key = self._stage()
        except Exception:
            key = None
        key = key if isinstance(key, str) and KEY.match(key) else OUTSIDE_STAGE
        if key not in self.stages:
            # One slot is kept for OUTSIDE_STAGE, so the total never passes the bound.
            if key != OUTSIDE_STAGE and len([k for k in self.stages if k != OUTSIDE_STAGE]) >= MAX_STAGE_BUCKETS - 1:
                key = OUTSIDE_STAGE
            self.stages.setdefault(key, {"n": 0, "gpu_n": 0, "util_sum": 0.0, "util_max": 0.0, "gpu_idle": 0,
                                         "vram_max": 0.0, "cpu_n": 0, "cpu_sum": 0.0, "cpu_max": 0.0,
                                         "ram_n": 0, "ram_max": 0.0, "ram_high": 0})
        return self.stages[key]

    def sample(self) -> None:
        # Bound attempts even if RAM cannot be measured.
        if self._attempts >= MAX_SAMPLES:
            return
        self._attempts += 1
        bucket = self._bucket()
        if bucket is not None:
            bucket["n"] += 1
        try:
            current = self._cpu()
            utilization = cpu_percent(self._previous_cpu, current)
            if current is not None:
                self._previous_cpu = current
            if utilization is not None:
                self.cpu.append(utilization)
                if bucket is not None:
                    bucket["cpu_n"] += 1
                    bucket["cpu_sum"] += utilization
                    bucket["cpu_max"] = max(bucket["cpu_max"], utilization)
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
                if bucket is not None:
                    bucket["gpu_n"] += 1
                    bucket["util_sum"] += reading["util"]
                    bucket["util_max"] = max(bucket["util_max"], reading["util"])
                    bucket["gpu_idle"] += 1 if reading["util"] < GPU_IDLE else 0
                    bucket["vram_max"] = max(bucket["vram_max"], reading["used"])
        try:
            memory = self._memory()
        except Exception:
            memory = None
        if memory is not None:
            self.ram_total = memory[0]
            self.ram.append(memory[1])
            if bucket is not None:
                bucket["ram_n"] += 1
                bucket["ram_max"] = max(bucket["ram_max"], memory[1])
                bucket["ram_high"] += 1 if memory[1] >= .95 * memory[0] else 0
        try:
            tree = self._process()
        except Exception:
            tree = None
        if tree is not None and tree[0] >= 0:
            self.retake.append(tree[0])
            self.retake_procs = max(self.retake_procs, int(tree[1]))
            if memory is not None and memory[1] >= max(self.ram):
                self.retake_at_ram_peak = tree[0]
        try:
            charge = self._commit()
        except Exception:
            charge = None
        if charge is not None:
            self.commit_total = charge[0]
            self.commit.append(charge[1])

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
        """``v1;gpu=…;vram_total=…;vram_peak=…;vram_mean=…;util_mean=…;ram_total=…;ram_peak=…;
        ram_mean=…;ram_high=…;retake_peak=…;retake_mean=…;retake_procs=…;retake_at_ram_peak=…;samples=n``.
        Missing parts say ``unmeasured``; VRAM is device-wide, RAM system-wide;
        ``ram_high`` is the share of samples at or above 95 % of RAM; the
        ``retake_*`` fields are this engine's process tree (resident memory)."""
        parts = ["v1"]
        if self.vram:
            parts += [f"gpu={self.gpu_name.replace(';', ' ')}", f"vram_total={self.vram_total:.0f}",
                      f"vram_peak={max(self.vram):.0f}", f"vram_mean={sum(self.vram) / len(self.vram):.0f}",
                      f"util_mean={sum(self.util) / len(self.util):.0f}"]
        else:
            parts.append("vram=unmeasured:" + (self.gpu_error or "no-sample"))
        if self.ram:
            high = sum(1 for used in self.ram if used >= .95 * self.ram_total)
            parts += [f"ram_total={self.ram_total:.0f}", f"ram_peak={max(self.ram):.0f}",
                      f"ram_mean={sum(self.ram) / len(self.ram):.0f}",
                      f"ram_high={round(100 * high / len(self.ram))}"]
        else:
            parts.append("ram=unmeasured")
        if self.retake:
            parts += [f"retake_peak={max(self.retake):.0f}", f"retake_mean={sum(self.retake) / len(self.retake):.0f}",
                      f"retake_procs={self.retake_procs}"]
            if self.retake_at_ram_peak is not None and self.ram:
                parts.append(f"retake_at_ram_peak={min(self.retake_at_ram_peak, max(self.ram)):.0f}")
        else:
            parts.append("retake=unmeasured")
        if self.commit:
            parts += [f"commit_total={self.commit_total:.0f}", f"commit_peak={max(self.commit):.0f}"]
        if self.cpu:
            parts += [f"cpu_mean={sum(self.cpu) / len(self.cpu):.0f}", f"cpu_peak={max(self.cpu):.0f}",
                      f"cpu_samples={len(self.cpu)}"]
        else:
            parts.append("cpu=unmeasured")
        parts += [f"samples={max(len(self.vram), len(self.ram), len(self.cpu))}", f"interval={self.interval:g}"]
        return ";".join(parts)


    def stage_header(self) -> str:
        """R103 (report only): ``v1;identity=n:40,gpu:23,gpu_max:98,idle:61,vram:9811,cpu:18,
        cpu_max:41,ram:24012,high:0,bound:wait;…;gpu_idle=58;samples=n``. ``gpu``/``cpu`` are
        means (%), ``idle`` the share of the stage's GPU samples under 20 %, ``bound`` the
        estimate from :func:`classify_stage`; missing parts are left out, never zero."""
        if self._stage is None:
            return "v1;status=unmeasured:no-stage-source"
        if not self.stages:
            return "v1;status=unmeasured:" + ("disabled" if self.gpu_error == "disabled" else "no-sample")
        parts = ["v1"]
        ordered = sorted(self.stages.items(), key=lambda item: -item[1]["n"])
        for key, bucket in ordered[:12]:
            fields = [f"n:{int(bucket['n'])}"]
            if bucket["gpu_n"]:
                fields += [f"gpu:{bucket['util_sum'] / bucket['gpu_n']:.0f}", f"gpu_max:{bucket['util_max']:.0f}",
                           f"idle:{100 * bucket['gpu_idle'] / bucket['gpu_n']:.0f}", f"vram:{bucket['vram_max']:.0f}"]
            if bucket["cpu_n"]:
                fields += [f"cpu:{bucket['cpu_sum'] / bucket['cpu_n']:.0f}", f"cpu_max:{bucket['cpu_max']:.0f}"]
            if bucket["ram_n"]:
                fields += [f"ram:{bucket['ram_max']:.0f}", f"high:{100 * bucket['ram_high'] / bucket['ram_n']:.0f}"]
            fields.append("bound:" + classify_stage(bucket))
            parts.append(f"{key}=" + ",".join(fields))
        gpu_samples = sum(bucket["gpu_n"] for bucket in self.stages.values())
        if gpu_samples:
            idle = sum(bucket["gpu_idle"] for bucket in self.stages.values())
            parts.append(f"gpu_idle={round(100 * idle / gpu_samples)}")
        parts += [f"samples={sum(int(bucket['n']) for bucket in self.stages.values())}", f"interval={self.interval:g}"]
        return ";".join(parts)


class PartTimer:
    """R153 (report only): wall seconds of named parts inside one stage.

    The first real GPU job (21 Dec) spent 674 s in the composite stage over 24
    rounds while the GPU sat idle 84 % of the time; the stage timing could not
    say which part. Parts are summed over all rounds of a job. Nothing here
    changes a decision, and a failure never breaks the job.
    """

    def __init__(self, clock: Callable[[], float] = time.perf_counter) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self.seconds: dict[str, float] = {}
        self.counts: dict[str, int] = {}
        self.items: dict[str, int] = {}

    def add(self, key: str, seconds: float, items: int | None = None) -> None:
        if not KEY.match(str(key)):
            return
        try:
            value = max(0.0, float(seconds))
        except (TypeError, ValueError):
            return
        with self._lock:
            self.seconds[key] = self.seconds.get(key, 0.0) + value
            self.counts[key] = self.counts.get(key, 0) + 1
            if isinstance(items, int) and items >= 0:
                self.items[key] = self.items.get(key, 0) + items

    def lap(self) -> Callable[[str, int | None], None]:
        """A stopwatch: each call files the time since the previous one under ``key``."""
        state = {"since": self._clock()}

        def mark(key: str, items: int | None = None) -> None:
            now = self._clock()
            self.add(key, now - state["since"], items)
            state["since"] = now
        return mark

    def header(self) -> str:
        """``v1;blends=301.2x24/96;choose=40.1x24;…`` (seconds × entries / items) or ``v1;status=empty``."""
        with self._lock:
            if not self.seconds:
                return "v1;status=empty"
            parts = []
            for key, value in sorted(self.seconds.items(), key=lambda item: -item[1])[:12]:
                text = f"{key}={value:.1f}x{self.counts.get(key, 0)}"
                if key in self.items:
                    text += f"/{self.items[key]}"
                parts.append(text)
            return ";".join(["v1", *parts])
