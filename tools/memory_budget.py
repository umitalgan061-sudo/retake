"""R104: memory budget before heavy steps (shadow by default, report first).

Before the engine starts a step that loads models in a new process (a FaceFusion
run, the realism worker), it checks how much system RAM and, on Windows, how much
commit charge (RAM + page file) is still free.

* Shadow (default): only records what a guard *would* have done, in the
  ``X-Retake-Memory-Budget`` header. Nothing waits, nothing changes.
* ``RETAKE_MEMORY_GUARD=1`` (experimental, off by default): when memory is low the
  engine pauses before the step, collects its own garbage and polls until memory
  recovers or the bounded wait runs out, then continues anyway. It never closes,
  kills or lowers the priority of any program, and never changes Windows settings.

Every reading can fail; a failure is reported as ``unmeasured`` and never stops
a job. Aggressive policies stay off until real Windows measurements exist.
"""
from __future__ import annotations

import gc
import os
import re
import threading
import time
from typing import Any, Callable

try:
    from .job_telemetry import system_commit, system_memory
except ImportError:  # run as a script from tools/
    from job_telemetry import system_commit, system_memory

FLAG = "RETAKE_MEMORY_GUARD"
FREE_RAM_MB = 3072.0        # below this much free RAM a step counts as "low"
FREE_COMMIT_MB = 4096.0     # Windows only: free commit charge (RAM + page file)
WAIT_MAX_SECONDS = 90.0     # the guard's longest pause before one step
POLL_SECONDS = 3.0
MAX_EVENTS = 400
LABEL = re.compile(r"^[a-z][a-z-]{0,23}$")

_ACTIVE: "MemoryBudget | None" = None
_ACTIVE_LOCK = threading.Lock()


def guard_enabled(environ: dict[str, str] | None = None) -> bool:
    return (environ if environ is not None else os.environ).get(FLAG, "0") == "1"


def _number(name: str, default: float, environ: dict[str, str] | None) -> float:
    raw = (environ if environ is not None else os.environ).get(name, "")
    try:
        value = float(raw)
    except ValueError:
        return default
    return value if 0 < value < 10 ** 7 else default


class MemoryBudget:
    """One job's checkpoints. Thread-safe; bounded memory."""

    def __init__(self, enabled: bool | None = None,
                 memory: Callable[[], tuple[float, float] | None] = system_memory,
                 commit: Callable[[], tuple[float, float] | None] = system_commit,
                 sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic,
                 environ: dict[str, str] | None = None) -> None:
        self.enabled = guard_enabled(environ) if enabled is None else bool(enabled)
        self.free_ram_mb = _number("RETAKE_MEMORY_GUARD_FREE_MB", FREE_RAM_MB, environ)
        self.free_commit_mb = _number("RETAKE_MEMORY_GUARD_COMMIT_MB", FREE_COMMIT_MB, environ)
        self.wait_max = min(_number("RETAKE_MEMORY_GUARD_WAIT_S", WAIT_MAX_SECONDS, environ), 600.0)
        self._memory, self._commit, self._sleep, self._clock = memory, commit, sleep, clock
        self._lock = threading.Lock()
        self.checks = 0
        self.low = 0
        self.unmeasured = 0
        self.recovered = 0
        self.continued_low = 0
        self.waited = 0.0
        self.min_free_ram: float | None = None
        self.min_free_commit: float | None = None
        self.labels: dict[str, int] = {}
        self.low_labels: dict[str, int] = {}

    def reading(self) -> tuple[float | None, float | None]:
        """(free RAM MB, free commit MB); either is ``None`` when unmeasured."""
        try:
            ram = self._memory()
        except Exception:
            ram = None
        try:
            charge = self._commit()
        except Exception:
            charge = None
        free_ram = ram[0] - ram[1] if ram is not None else None
        free_commit = charge[0] - charge[1] if charge is not None else None
        return free_ram, free_commit

    def is_low(self, free_ram: float | None, free_commit: float | None) -> bool:
        return ((free_ram is not None and free_ram < self.free_ram_mb)
                or (free_commit is not None and free_commit < self.free_commit_mb))

    def _note(self, free_ram: float | None, free_commit: float | None) -> None:
        if free_ram is not None:
            self.min_free_ram = free_ram if self.min_free_ram is None else min(self.min_free_ram, free_ram)
        if free_commit is not None:
            self.min_free_commit = (free_commit if self.min_free_commit is None
                                    else min(self.min_free_commit, free_commit))

    def checkpoint(self, label: str) -> str:
        """Called before a heavy step. Returns ``ok``, ``unmeasured``, ``would-wait``
        (shadow), ``recovered`` or ``continued-low`` (guard). Never raises."""
        try:
            return self._checkpoint(label)
        except Exception:
            return "unmeasured"

    def _checkpoint(self, label: str) -> str:
        label = label if isinstance(label, str) and LABEL.match(label) else "step"
        free_ram, free_commit = self.reading()
        with self._lock:
            if self.checks >= MAX_EVENTS:
                return "ok"
            self.checks += 1
            if len(self.labels) < 16 or label in self.labels:
                self.labels[label] = self.labels.get(label, 0) + 1
            self._note(free_ram, free_commit)
            if free_ram is None and free_commit is None:
                self.unmeasured += 1
                return "unmeasured"
            if not self.is_low(free_ram, free_commit):
                return "ok"
            self.low += 1
            if len(self.low_labels) < 16 or label in self.low_labels:
                self.low_labels[label] = self.low_labels.get(label, 0) + 1
            if not self.enabled:
                return "would-wait"
        # Guard on: a bounded pause; the lock is not held while waiting.
        gc.collect()
        started = self._clock()
        while self._clock() - started < self.wait_max:
            self._sleep(min(POLL_SECONDS, max(0.0, self.wait_max - (self._clock() - started))))
            free_ram, free_commit = self.reading()
            with self._lock:
                self._note(free_ram, free_commit)
            if not self.is_low(free_ram, free_commit):
                with self._lock:
                    self.waited += self._clock() - started
                    self.recovered += 1
                return "recovered"
        with self._lock:
            self.waited += self._clock() - started
            self.continued_low += 1
        return "continued-low"

    def header(self) -> str:
        """``v1;mode=shadow;checks=9;low=2;would_wait=2;min_free_ram=1810;min_free_commit=…;
        threshold_ram=3072;threshold_commit=4096;steps=facefusion:7,realism:2;low_steps=realism:2``.
        In guard mode ``recovered``, ``continued_low`` and ``waited_s`` replace ``would_wait``."""
        with self._lock:
            parts = ["v1", "mode=" + ("guard" if self.enabled else "shadow"), f"checks={self.checks}"]
            if self.checks == 0:
                parts.append("status=no-heavy-step")
                return ";".join(parts)
            if self.unmeasured == self.checks:
                parts.append("status=unmeasured")
                return ";".join(parts)
            parts.append(f"low={self.low}")
            if self.enabled:
                parts += [f"recovered={self.recovered}", f"continued_low={self.continued_low}",
                          f"waited_s={self.waited:.0f}"]
            else:
                parts.append(f"would_wait={self.low}")
            if self.unmeasured:
                parts.append(f"unmeasured={self.unmeasured}")
            if self.min_free_ram is not None:
                parts.append(f"min_free_ram={max(0.0, self.min_free_ram):.0f}")
            if self.min_free_commit is not None:
                parts.append(f"min_free_commit={max(0.0, self.min_free_commit):.0f}")
            parts += [f"threshold_ram={self.free_ram_mb:.0f}", f"threshold_commit={self.free_commit_mb:.0f}"]
            if self.labels:
                parts.append("steps=" + ",".join(f"{k}:{v}" for k, v in sorted(self.labels.items())))
            if self.low_labels:
                parts.append("low_steps=" + ",".join(f"{k}:{v}" for k, v in sorted(self.low_labels.items())))
            return ";".join(parts)


def activate(budget: "MemoryBudget | None") -> None:
    """Make ``budget`` the running job's (one job runs at a time, under the inference lock)."""
    global _ACTIVE
    with _ACTIVE_LOCK:
        _ACTIVE = budget


def checkpoint(label: str) -> str:
    """Module-level hook for the heavy-step launchers; a no-op outside a job."""
    with _ACTIVE_LOCK:
        budget = _ACTIVE
    return budget.checkpoint(label) if budget is not None else "inactive"


def describe(value: Any) -> dict[str, Any]:
    """Parsed header for the local lab (unknown parts ignored)."""
    rows = str(value or "").split(";")
    if not rows or rows[0] != "v1":
        return {}
    return {key: item for key, _, item in (row.partition("=") for row in rows[1:]) if key}
