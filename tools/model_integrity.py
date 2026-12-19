"""R143: FaceFusion model integrity (CRC32 against each model's ``.hash`` file,
FaceFusion's own format). Shared by the full validation tool and the engine,
which checks once in the background after it starts. Model names only: no
paths, sizes of personal files or anything about photos."""
from __future__ import annotations

import re
import threading
import time
import zlib
from pathlib import Path
from typing import Any, Callable

HASH = re.compile(r"[0-9a-f]{8}")


def crc32_file(path: Path, chunk: int = 4 * 1024 * 1024) -> str:
    value = 0
    with path.open("rb") as handle:
        while True:
            block = handle.read(chunk)
            if not block:
                break
            value = zlib.crc32(block, value)
    return format(value & 0xFFFFFFFF, "08x")


def model_integrity(models_dir: Path | None, *, hasher: Callable[[Path], str] = crc32_file) -> dict[str, Any]:
    """CRC32 of each FaceFusion model against its ``.hash`` file. Model names only."""
    if models_dir is None or not models_dir.is_dir():
        return {"status": "unmeasured", "reason": "model klasörü yok"}
    verified, mismatched, unhashed, unreadable = [], [], [], []
    for path in sorted(models_dir.glob("*.onnx")):
        name = path.stem[:60]
        hash_file = path.with_suffix(".hash")
        try:
            expected = hash_file.read_text(encoding="utf-8", errors="replace").strip().lower() if hash_file.is_file() else None
        except OSError:
            expected = None
        if not expected or not HASH.fullmatch(expected):
            unhashed.append(name)
            continue
        try:
            actual = hasher(path)
        except OSError:
            unreadable.append(name)
            continue
        (verified if actual == expected else mismatched).append(name)
    total = len(verified) + len(mismatched) + len(unhashed) + len(unreadable)
    status = "fail" if mismatched or unreadable else ("ok" if verified else ("info" if total else "unmeasured"))
    return {"status": status, "total": total, "verified": verified, "mismatched": mismatched,
            "unhashed": unhashed, "unreadable": unreadable}


def public_summary(report: dict[str, Any] | None, checked_at: float | None = None) -> dict[str, Any]:
    """The /health form: counts, plus the names of broken models (at most 10)."""
    if not isinstance(report, dict) or report.get("status") not in {"ok", "fail", "info", "unmeasured"}:
        return {"status": "pending"}
    names = lambda key: [str(name)[:60] for name in report.get(key, [])][:10]
    return {
        "status": report["status"],
        "total": int(report.get("total", 0) or 0),
        "verified": len(report.get("verified", [])),
        "unhashed": len(report.get("unhashed", [])),
        "mismatched": names("mismatched"),
        "unreadable": names("unreadable"),
        "checked_at": round(checked_at) if isinstance(checked_at, (int, float)) else None,
    }


class BackgroundModelCheck:
    """Runs one integrity pass in a daemon thread; never blocks a job and never
    deletes or re-downloads anything. ``summary()`` is safe to call any time."""

    def __init__(self, models_dir: Path | None, *, hasher: Callable[[Path], str] = crc32_file,
                 clock: Callable[[], float] = time.time):
        self.models_dir, self.hasher, self.clock = models_dir, hasher, clock
        self._lock = threading.Lock()
        self._summary: dict[str, Any] = {"status": "pending"}
        self._thread: threading.Thread | None = None

    def run(self) -> dict[str, Any]:
        try:
            report = model_integrity(self.models_dir, hasher=self.hasher)
        except Exception:
            report = {"status": "unmeasured"}
        summary = public_summary(report, self.clock())
        with self._lock:
            self._summary = summary
        return summary

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self.run, name="retake-model-integrity", daemon=True)
            self._thread.start()

    def summary(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._summary)
