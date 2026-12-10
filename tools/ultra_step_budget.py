"""R38: adaptive budgets for Ultra steps that often measure no gain.

Three production Max reports (r32, r32, r34) spent ~28 minutes per job on
steps that never changed the result: compass refinement (0/8 wins in all
three), the managed FLUX editor (9 launches / 781 s, "detail-gain-
insufficient" in both jobs where it ran) and the NVIDIA jury (split vote and
abstained runoff in all three).

Two layers, both advisory -- acceptance gates, identity bands and selection
rules are unchanged; a step that is cut simply produces no new candidate:

* In-job: a step stops after ``patience`` consecutive attempts without a
  measured gain (``InJobPatience``); a gain resets the count.
* Across jobs: per reference bank (the same anonymous hash the Ultra
  calibration uses), a step that produced no gain in each of the last three
  jobs where it ran is run in "probe" mode (a small budget). Every fourth job
  runs it in full again, so a change of photo or pipeline is noticed.

The store (``ultra-steps.json`` in the Retake cache) holds counts only: no
photo, path, score or reference data.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

try:
    from .retake_cache import DEFAULT_CACHE_DIR
except ImportError:  # pragma: no cover - script execution
    from retake_cache import DEFAULT_CACHE_DIR

STEPS = ("refine", "flux", "jury")
STORE_VERSION = 1
# Bump only when a step's meaning changes enough that old outcomes no longer
# predict new ones (not on every quality revision).
STEP_EPOCH = "r38"
DEFAULT_PATH = DEFAULT_CACHE_DIR / "ultra-steps.json"
HISTORY = 6
FRUITLESS_JOBS = 3
EXPLORE_EVERY = 4
MAX_BANKS = 8

# In-job patience: consecutive attempts without a gain before a step stops.
FULL_PATIENCE = {"refine": 4, "flux": 2}
PROBE_PATIENCE = {"refine": 2, "flux": 1}
# A refinement step within this identity distance of the incumbent is a
# near miss: the neighbourhood is still promising, so it does not count.
REFINE_NEAR_MISS = 0.002


@dataclass
class StepPlan:
    modes: dict[str, str] = field(default_factory=lambda: {step: "full" for step in STEPS})
    job_index: int = 0

    def mode(self, step: str) -> str:
        return self.modes.get(step, "full")

    def patience(self, step: str) -> int:
        table = PROBE_PATIENCE if self.mode(step) == "probe" else FULL_PATIENCE
        return table.get(step, 0)

    def header(self) -> str:
        return ",".join(f"{step}:{self.mode(step)}" for step in STEPS)


class InJobPatience:
    """Consecutive-no-gain counter for one step within one job.

    A near miss (within REFINE_NEAR_MISS of the incumbent) used to pause the
    counter entirely. R40: a production Max job ran all 8 refinements with 0
    wins because steps on a flat identity plateau kept landing within 0.002;
    two near misses now count as one fruitless step. A win resets both.
    """

    def __init__(self, patience: int):
        self.patience = max(1, int(patience))
        self.stale = 0
        self.near = 0
        self.attempts = 0
        self.wins = 0

    def record(self, gained: bool, near_miss: bool = False) -> None:
        self.attempts += 1
        if gained:
            self.wins += 1
            self.stale = 0
            self.near = 0
        elif near_miss:
            self.near += 1
        else:
            self.stale += 1

    @property
    def fruitless(self) -> int:
        return self.stale + self.near // 2

    @property
    def exhausted(self) -> bool:
        return self.fruitless >= self.patience


def _clean_outcomes(value: Any) -> list[list[int]]:
    rows = []
    for item in value if isinstance(value, list) else []:
        if (isinstance(item, list) and len(item) == 2 and all(type(n) is int and 0 <= n <= 1000 for n in item)
                and item[1] <= item[0]):
            rows.append([item[0], item[1]])
    return rows[-HISTORY:]


class StepHistory:
    """Thread-safe JSON store; a corrupt or foreign file is treated as empty."""

    def __init__(self, path: Path | None = None, enabled: bool = True):
        self.path = (path or DEFAULT_PATH).expanduser()
        self.enabled = enabled
        self._lock = threading.Lock()

    def _load(self) -> dict[str, Any]:
        empty = {"version": STORE_VERSION, "epoch": STEP_EPOCH, "banks": {}}
        try:
            if self.path.stat().st_size > 256 * 1024:
                return empty
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return empty
        if (not isinstance(data, dict) or data.get("version") != STORE_VERSION
                or data.get("epoch") != STEP_EPOCH or not isinstance(data.get("banks"), dict)):
            return empty
        banks = {}
        for key, entry in data["banks"].items():
            if not isinstance(key, str) or not 8 <= len(key) <= 64 or not isinstance(entry, dict):
                continue
            jobs = entry.get("jobs")
            steps = entry.get("steps") if isinstance(entry.get("steps"), dict) else {}
            banks[key] = {
                "jobs": jobs if type(jobs) is int and 0 <= jobs < 10 ** 6 else 0,
                "updated": float(entry.get("updated", 0)) if isinstance(entry.get("updated"), (int, float)) else 0.0,
                "steps": {step: _clean_outcomes(steps.get(step)) for step in STEPS},
            }
        data["banks"] = banks
        return data

    def _save(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        banks = data["banks"]
        if len(banks) > MAX_BANKS:
            for key in sorted(banks, key=lambda k: banks[k].get("updated", 0))[: len(banks) - MAX_BANKS]:
                del banks[key]
        handle, temporary = tempfile.mkstemp(prefix=".ultra-steps-", dir=str(self.path.parent))
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                json.dump(data, stream, separators=(",", ":"))
            os.replace(temporary, self.path)
        except BaseException:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise

    def plan(self, bank: str) -> StepPlan:
        if not self.enabled or not bank:
            return StepPlan()
        with self._lock:
            entry = self._load()["banks"].get(bank)
        if not entry:
            return StepPlan()
        job_index = entry["jobs"]
        exploring = (job_index + 1) % EXPLORE_EVERY == 0
        modes = {}
        for step in STEPS:
            recent = entry["steps"].get(step, [])[-FRUITLESS_JOBS:]
            fruitless = len(recent) == FRUITLESS_JOBS and all(attempts > 0 and wins == 0 for attempts, wins in recent)
            modes[step] = "probe" if fruitless and not exploring else "full"
        return StepPlan(modes, job_index)

    def record(self, bank: str, outcomes: Mapping[str, tuple[int, int]], clock=time.time) -> None:
        """One job's (attempts, wins) per step; a step not attempted is no evidence."""
        if not self.enabled or not bank:
            return
        with self._lock:
            data = self._load()
            entry = data["banks"].setdefault(bank, {"jobs": 0, "updated": 0.0, "steps": {s: [] for s in STEPS}})
            entry["jobs"] += 1
            entry["updated"] = float(clock())
            for step, (attempts, wins) in outcomes.items():
                if step not in STEPS or type(attempts) is not int or type(wins) is not int:
                    continue
                if attempts <= 0 or not 0 <= wins <= attempts:
                    continue
                entry["steps"][step] = (entry["steps"].get(step, []) + [[min(attempts, 1000), min(wins, 1000)]])[-HISTORY:]
            self._save(data)

    def summary(self) -> dict[str, Any]:
        """Counts for /health: how many people are tracked and steps in probe."""
        if not self.enabled:
            return {"enabled": False, "banks": 0, "probing": 0}
        with self._lock:
            banks = self._load()["banks"]
        probing = 0
        for entry in banks.values():
            for step in STEPS:
                recent = entry["steps"].get(step, [])[-FRUITLESS_JOBS:]
                if len(recent) == FRUITLESS_JOBS and all(a > 0 and w == 0 for a, w in recent):
                    probing += 1
        return {"enabled": True, "banks": len(banks), "probing": probing}
