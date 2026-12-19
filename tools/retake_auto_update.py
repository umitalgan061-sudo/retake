"""R34 verified auto-update for the local Retake engine (opt-in, per user).

One check per run (Task Scheduler repeats it). A new origin/main commit is
installed only when ALL of these hold:

* the worktree is on ``main`` with no tracked modifications;
* the commit is a fast-forward of the current HEAD and part of origin/main;
* GitHub's "Web quality" workflow finished with success on that exact SHA
  (public REST API, no token, no personal data sent);
* the commit was not rolled back before on this computer;
* the managed background engine answers and is idle (``busy: false``) --
  a photo is never interrupted and an offline engine is never blamed;
* no local benchmark run holds the engine version (R116: a fresh
  ``~/.retake/benchmark/hold.json``), so one lab run never mixes revisions.

Installation is delegated to ``update_retake_ultra.ps1 -Unattended
-TargetCommit <sha>``, which stops the managed engine, fast-forwards to that
exact commit, restarts it and verifies the quality revision. If the engine
does not come back with the new revision, the previous commit is restored
(``-RollbackTo``) and the SHA is remembered as bad.

The state file (~/.retake/auto-update.json) holds commit SHAs, timestamps and
fixed decision words only: no paths, tokens, photos or console output.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

SHA = re.compile(r"^[0-9a-f]{40}$")
REMOTE = re.compile(r"^(?:https://github\.com/|git@github\.com:)([A-Za-z0-9-]+)/([A-Za-z0-9._-]+?)(?:\.git)?/?$")
REVISION = re.compile(r'^QUALITY_PIPELINE_REVISION = "(portrait-quality-\d{8}-r\d{1,4})"$', re.M)
WORKFLOW = "web-quality.yml"
HEALTH_URL = "http://127.0.0.1:8765/health"
HISTORY_LIMIT = 20
BAD_LIMIT = 50
LOCK_STALE_SECONDS = 3 * 60 * 60
UPDATE_TIMEOUT_SECONDS = 25 * 60
# R61: a check that lands during a photo waits for it to finish (polling the
# engine) instead of giving up for 30 minutes; the task's 45-minute limit
# leaves room for the 25-minute update script after this wait.
BUSY_WAIT_SECONDS = 15 * 60
BUSY_POLL_SECONDS = 60
# R61: when the newest main commit's CI is still running (or failed), install
# the newest earlier main commit that passed CI, so frequent merges do not keep
# the PC on an old engine. Looked at newest first, at most this many.
FALLBACK_COMMITS = 10
# R116: same file and staleness as tools/benchmark_catalog.py (HOLD_NAME, HOLD_STALE_SECONDS).
BENCHMARK_HOLD = ("benchmark", "hold.json")
BENCHMARK_HOLD_STALE_SECONDS = 45 * 60

DECISIONS = frozenset({
    "up-to-date", "not-main", "dirty-worktree", "fetch-failed", "not-fast-forward",
    "known-bad", "ci-pending", "ci-failed", "ci-unknown", "busy", "deferred",
    "engine-offline", "manual-engine", "benchmark-running",
    "updated", "updated-web-failed", "rolled-back", "rollback-failed", "locked", "error",
    "low-disk",
})
# R144: a fetch, a checkout and a restart need room; a full disk would leave a
# half-installed update to roll back. Below this, the check waits (nothing changes).
UPDATE_MIN_FREE_MB = 1024


def disk_free_mb(root: Path, usage: Callable[[str], Any] = shutil.disk_usage) -> float | None:
    try:
        return float(usage(str(root)).free) / (1024 * 1024)
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def state_path() -> Path:
    return Path.home() / ".retake" / "auto-update.json"


def read_state(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def write_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, separators=(",", ":")), encoding="utf-8")
    temporary.replace(path)


def public_summary(state: dict[str, Any]) -> dict[str, Any]:
    """The subset the engine may show in /health (SHAs shortened)."""
    def short(value):
        return value[:12] if isinstance(value, str) and SHA.match(value) else ""
    result = state.get("last_result") if state.get("last_result") in DECISIONS else ""
    checked = state.get("checked_at")
    return {
        "enabled": bool(state.get("enabled", False)),
        "last_result": result,
        "checked_at": round(float(checked)) if isinstance(checked, (int, float)) else None,
        "installed": short(state.get("installed")),
        "rolled_back": len([sha for sha in state.get("bad", []) if isinstance(sha, str) and SHA.match(sha)]),
    }


class Git:
    def __init__(self, root: Path, run: Callable[..., subprocess.CompletedProcess] = subprocess.run):
        self.root, self._run = root, run

    def __call__(self, *args: str, check: bool = True) -> str:
        completed = self._run(["git", *args], cwd=str(self.root), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=180, check=False,
                              **_no_window())
        if check and completed.returncode != 0:
            raise RuntimeError("git " + args[0] + " failed")
        return (completed.stdout or "").strip() if completed.returncode == 0 else ""

    def ok(self, *args: str) -> bool:
        completed = self._run(["git", *args], cwd=str(self.root), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=180, check=False,
                              **_no_window())
        return completed.returncode == 0


def _no_window() -> dict[str, Any]:
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}


def repository(git: Git) -> tuple[str, str] | None:
    match = REMOTE.match(git("remote", "get-url", "origin", check=False))
    return (match.group(1), match.group(2)) if match else None


def http_json(url: str, headers: dict[str, str] | None = None, timeout: float = 15) -> Any:
    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "retake-auto-update",
                                                   **(headers or {})})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError("response too large")
    return json.loads(raw.decode("utf-8"))


def ci_status(owner: str, repo: str, sha: str, fetch: Callable[[str], Any] = http_json) -> str:
    """'success', 'pending', 'failure' or 'unknown' for the exact push run on main."""
    url = (f"https://api.github.com/repos/{owner}/{repo}/actions/workflows/{WORKFLOW}/runs"
           f"?head_sha={sha}&branch=main&event=push&per_page=5")
    try:
        payload = fetch(url)
    except (OSError, ValueError, urllib.error.URLError):
        return "unknown"
    runs = [run for run in (payload or {}).get("workflow_runs", [])
            if isinstance(run, dict) and run.get("head_sha") == sha]
    if not runs:
        return "pending"
    latest = max(runs, key=lambda run: str(run.get("created_at", "")))
    if latest.get("status") != "completed":
        return "pending"
    return "success" if latest.get("conclusion") == "success" else "failure"


def engine_health(fetch: Callable[..., Any] = http_json) -> dict[str, Any] | None:
    headers = {}
    token = Path.home() / ".retake" / "pairing-token"
    try:
        if token.is_file():
            headers["X-Retake-Token"] = token.read_text(encoding="utf-8-sig").strip()
    except OSError:
        pass
    try:
        value = fetch(HEALTH_URL, headers=headers, timeout=5)
        return value if isinstance(value, dict) else None
    except (OSError, ValueError, urllib.error.URLError):
        return None


def declared_revision(root: Path) -> str:
    try:
        match = REVISION.search((root / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8"))
    except OSError:
        return ""
    return match.group(1) if match else ""


def run_update_script(root: Path, *args: str, run: Callable[..., Any] = subprocess.run) -> int:
    script = root / "tools" / "update_retake_ultra.ps1"
    command = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
               "-File", str(script), "-Unattended", *args]
    try:
        completed = run(command, cwd=str(root), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        timeout=UPDATE_TIMEOUT_SECONDS, check=False, **_no_window())
    except (OSError, subprocess.TimeoutExpired):
        return 124
    return int(completed.returncode)


def wait_for_revision(expected: str, health: Callable[[], dict[str, Any] | None],
                      sleep: Callable[[float], None] = time.sleep, attempts: int = 40) -> bool:
    for _ in range(attempts):
        current = health()
        if current and current.get("ok") is True and current.get("quality_revision") == expected:
            return True
        sleep(5)
    return False


def benchmark_running(path: Path, clock: Callable[[], float] = time.time) -> bool:
    """R116: a local lab run keeps its hold fresh; a stale or unreadable hold never blocks."""
    try:
        beat = float(json.loads(path.read_text(encoding="utf-8"))["beat"])
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return -60 <= clock() - beat <= BENCHMARK_HOLD_STALE_SECONDS


def check_once(root: Path, *, publish_web: bool = False, git: Git | None = None,
               fetch: Callable[..., Any] = http_json, update: Callable[..., int] | None = None,
               sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.time,
               state_file: Path | None = None,
               disk_usage: Callable[[str], Any] = shutil.disk_usage) -> dict[str, Any]:
    """Run one guarded update check and persist its decision."""
    hold_file = (state_file or state_path()).parent.joinpath(*BENCHMARK_HOLD)
    git = git or Git(root)
    update = update or (lambda *args: run_update_script(root, *args))
    path = state_file or state_path()
    state = read_state(path)
    state["enabled"] = True
    state["checked_at"] = clock()

    def finish(decision: str, **extra: Any) -> dict[str, Any]:
        assert decision in DECISIONS
        state["last_result"] = decision
        entry = {"at": round(state["checked_at"]), "result": decision,
                 **{k: v for k, v in extra.items() if isinstance(v, (str, int, float, bool))}}
        history = [item for item in state.get("history", []) if isinstance(item, dict)]
        # Repeated "nothing to do" checks would push real events out of the log.
        if not history or history[-1].get("result") != decision or decision not in ("up-to-date", "busy", "ci-pending", "engine-offline", "benchmark-running"):
            history.append(entry)
        state["history"] = history[-HISTORY_LIMIT:]
        try:
            write_state(path, state)
        except OSError:
            pass
        return {"result": decision, **extra}

    try:
        if git("rev-parse", "--abbrev-ref", "HEAD") != "main":
            return finish("not-main")
        if git("status", "--porcelain", "--untracked-files=no", check=False):
            return finish("dirty-worktree")
        origin = repository(git)
        if origin is None:
            return finish("error", reason="origin")
        if not git.ok("fetch", "--quiet", "origin", "main"):
            return finish("fetch-failed")
        head = git("rev-parse", "HEAD")
        target = git("rev-parse", "FETCH_HEAD")
        if not (SHA.match(head) and SHA.match(target)):
            return finish("error", reason="sha")
        state.setdefault("installed", head)
        if head == target:
            state["installed"] = head
            return finish("up-to-date")
        free = disk_free_mb(root, disk_usage)
        if free is not None and free < UPDATE_MIN_FREE_MB:
            return finish("low-disk", free_mb=round(free), target=target[:12])
        if not git.ok("merge-base", "--is-ancestor", head, target):
            return finish("not-fast-forward")
        bad = [sha for sha in state.get("bad", []) if isinstance(sha, str) and SHA.match(sha)]
        newest = target
        ci = "known-bad" if target in bad else ci_status(*origin, target, fetch=fetch)
        fallback = False
        if ci != "success":
            # R61: newest earlier commit on main that passed CI (first-parent: merges of main only).
            listed = git("rev-list", "--first-parent", f"--max-count={FALLBACK_COMMITS + 1}", target, "^" + head,
                         check=False).split()
            for candidate in listed:
                if candidate == target or not SHA.match(candidate) or candidate in bad:
                    continue
                if ci_status(*origin, candidate, fetch=fetch) == "success":
                    target, fallback = candidate, True
                    break
        if not fallback and ci != "success":
            if ci == "known-bad":
                return finish("known-bad", target=newest[:12])
            return finish({"pending": "ci-pending", "failure": "ci-failed"}.get(ci, "ci-unknown"), target=newest[:12])
        if fallback and not git.ok("merge-base", "--is-ancestor", head, target):
            return finish("not-fast-forward")
        if benchmark_running(hold_file, clock):
            return finish("benchmark-running", target=target[:12])
        current = engine_health(fetch)
        # An engine that is not running cannot prove the new commit works,
        # and a failed start would wrongly blame (and roll back) the commit.
        if current is None:
            return finish("engine-offline", target=target[:12])
        if current.get("background_mode") is not True:
            return finish("manual-engine")
        waited = 0
        while current is not None and current.get("busy") is not False and waited < BUSY_WAIT_SECONDS:
            sleep(BUSY_POLL_SECONDS)   # R61: let the photo finish, then install
            waited += BUSY_POLL_SECONDS
            current = engine_health(fetch)
        if current is None:
            return finish("engine-offline", target=target[:12])
        if current.get("busy") is not False:
            return finish("busy")
        if benchmark_running(hold_file, clock):   # a lab run may have started while we waited
            return finish("benchmark-running", target=target[:12])
        flags = ["-TargetCommit", target] + ([] if publish_web else ["-SkipDeploy"])
        code = update(*flags)
        moved = git("rev-parse", "HEAD")
        if moved == head:
            # The script refused before changing code (busy, manual engine,
            # unexpected worktree). Not a defect of the commit: retry later.
            return finish("deferred", code=code)
        expected = declared_revision(root)
        healthy = bool(expected) and wait_for_revision(expected, lambda: engine_health(fetch), sleep)
        if moved == target and healthy:
            state["installed"] = target
            state["previous"] = head
            return finish("updated" if code == 0 or not publish_web else "updated-web-failed",
                          target=target[:12], revision=expected,
                          **({"fallback": True, "newest": newest[:12]} if fallback else {}),
                          **({"waited": waited} if waited else {}))
        # Restore the last verified commit; never retry this SHA automatically.
        state["bad"] = (bad + [target])[-BAD_LIMIT:]
        back = update("-RollbackTo", head, "-SkipDeploy")
        restored = git("rev-parse", "HEAD") == head
        old_revision = declared_revision(root)
        if restored and old_revision and wait_for_revision(old_revision, lambda: engine_health(fetch), sleep):
            state["installed"] = head
            return finish("rolled-back", target=target[:12], code=back)
        return finish("rollback-failed", target=target[:12], code=back)
    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
        return finish("error", reason=type(error).__name__)


class Lock:
    """Single run per user; a stale lock (crash) is replaced after 3 hours."""

    def __init__(self, path: Path, clock: Callable[[], float] = time.time):
        self.path, self.clock, self.held = path, clock, False

    def __enter__(self) -> "Lock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                descriptor = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                    handle.write(str(self.clock()))
                self.held = True
                return self
            except FileExistsError:
                try:
                    started = float(self.path.read_text(encoding="utf-8") or 0)
                except (OSError, ValueError):
                    started = 0.0
                if self.clock() - started < LOCK_STALE_SECONDS:
                    return self
                try:
                    self.path.unlink()
                except OSError:
                    return self
        return self

    def __exit__(self, *_exc: Any) -> None:
        if self.held:
            try:
                self.path.unlink()
            except OSError:
                pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--publish-web", action="store_true",
                        help="also publish Firebase Hosting from this PC (firebase CLI must be signed in)")
    parser.add_argument("--status", action="store_true", help="print the public summary and exit")
    parser.add_argument("--disable", action="store_true", help="mark auto-update disabled in the state file")
    args = parser.parse_args(argv)
    path = state_path()
    if args.status:
        print(json.dumps(public_summary(read_state(path)), ensure_ascii=False))
        return 0
    if args.disable:
        state = read_state(path)
        state["enabled"] = False
        write_state(path, state)
        return 0
    config = Path.home() / ".retake" / "background-config.json"
    try:
        # Task Scheduler does not load the Conda profile: reuse the PATH
        # captured when the engine task was installed (git, python, firebase).
        activated = json.loads(config.read_text(encoding="utf-8-sig")).get("activated_path")
        if isinstance(activated, str) and activated:
            os.environ["PATH"] = activated
    except (OSError, ValueError, AttributeError):
        pass
    with Lock(path.with_name("auto-update.lock")) as lock:
        if not lock.held:
            state = read_state(path)
            state["last_result"] = "locked"
            try:
                write_state(path, state)
            except OSError:
                pass
            return 0
        result = check_once(args.root.resolve(), publish_web=args.publish_web)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["result"] not in ("error", "rollback-failed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
