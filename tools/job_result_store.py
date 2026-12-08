"""Bounded local-only retention of completed engine PNGs, never input photos."""
from __future__ import annotations
import json
import math
import os
import re
import tempfile
import threading
import time
from pathlib import Path

TTL_SECONDS = 24 * 60 * 60
MAX_RESULTS = 3
MAX_PNG = 32 * 1024 * 1024
MAX_METADATA = 64 * 1024
PNG = b"\x89PNG\r\n\x1a\n"
ID = re.compile(r"[A-Za-z0-9_-]{20,40}")
HEADER = re.compile(r"X-Retake-[A-Za-z0-9-]{1,100}", re.I)

class LocalResultStore:
    def __init__(self, root=None, clock=time.time):
        self.root = Path(root) if root is not None else Path.home() / ".retake" / "job-results"
        self.clock = clock
        self.lock = threading.RLock()

    def _path(self, job_id):
        if not isinstance(job_id, str) or not ID.fullmatch(job_id):
            raise ValueError("Invalid job id")
        return self.root / (job_id + ".result")

    def _remove(self, path):
        try:
            path.unlink()
        except OSError:
            pass

    def prune(self):
        with self.lock:
            try:
                if self.root.is_symlink():
                    return
                paths = []
                for path in self.root.glob("*.result"):
                    if not ID.fullmatch(path.stem) or path.is_symlink() or not path.is_file():
                        continue
                    modified = path.stat().st_mtime
                    if self.clock() - modified >= TTL_SECONDS:
                        self._remove(path)
                    else:
                        paths.append((modified, path))
                for _, path in sorted(paths, reverse=True)[MAX_RESULTS:]:
                    self._remove(path)
                # Remove crash-left partial writes only after they are stale.
                for path in self.root.glob(".pending-*"):
                    if not path.is_symlink() and path.is_file() and self.clock() - path.stat().st_mtime >= TTL_SECONDS:
                        self._remove(path)
            except OSError:
                pass

    def save(self, job):
        with self.lock:
            temporary = None
            try:
                path = self._path(job["id"])
                result = job["result"]
                if not isinstance(result, bytes) or not result.startswith(PNG) or len(result) > MAX_PNG:
                    return False
                headers = {k: v for k, v in job.get("headers", {}).items()
                           if isinstance(k, str) and HEADER.fullmatch(k) and isinstance(v, str)
                           and len(v) <= 4096 and "\r" not in v and "\n" not in v}
                meta = {k: job[k] for k in ("id", "created", "step", "total", "round", "depth", "direct_portrait") if k in job}
                meta.update(status="done", stage="Yerel sonuç kurtarıldı", finished=self.clock(), headers=headers)
                raw = json.dumps(meta, ensure_ascii=True, allow_nan=False).encode("ascii")
                if len(raw) > MAX_METADATA:
                    return False
                self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
                if self.root.is_symlink():
                    return False
                with tempfile.NamedTemporaryFile(dir=self.root, prefix=".pending-", delete=False) as out:
                    temporary = Path(out.name)
                    out.write(len(raw).to_bytes(4, "big"))
                    out.write(raw)
                    out.write(result)
                    out.flush()
                    os.fsync(out.fileno())
                os.utime(temporary, (self.clock(), self.clock()))
                os.replace(temporary, path)
                self.prune()
                return True
            except (OSError, ValueError, TypeError, KeyError):
                return False
            finally:
                if temporary is not None:
                    self._remove(temporary)

    def load(self, job_id):
        with self.lock:
            try:
                path = self._path(job_id)
                if self.root.is_symlink() or path.is_symlink() or not path.is_file():
                    return None
                if self.clock() - path.stat().st_mtime >= TTL_SECONDS:
                    self._remove(path)
                    return None
                with path.open("rb") as inp:
                    size = int.from_bytes(inp.read(4), "big")
                    if not 0 < size <= MAX_METADATA:
                        return None
                    meta = json.loads(inp.read(size))
                    result = inp.read(MAX_PNG + 1)
                if not isinstance(meta, dict) or meta.get("id") != job_id or meta.get("status") != "done":
                    return None
                if not result.startswith(PNG) or len(result) > MAX_PNG:
                    return None
                if not all(type(meta.get(k)) in (int, float) and math.isfinite(meta[k]) for k in ("created", "finished", "step", "total")):
                    return None
                headers = meta.get("headers")
                if not isinstance(headers, dict) or any(not isinstance(k, str) or not HEADER.fullmatch(k) or not isinstance(v, str) or len(v)>4096 or "\r" in v or "\n" in v for k,v in headers.items()):
                    return None
                meta["result"] = result
                return meta
            except (OSError, ValueError, TypeError, KeyError):
                return None
