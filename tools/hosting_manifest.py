"""Refuse a Firebase Hosting deploy that would publish an untracked local file.

firebase.json publishes the repository root ("public": ".") minus a deny
list. A deploy from the work PC therefore also uploads whatever happens to
sit in the folder and is not on that list: gitignored private reference
photos (/private-assets/, local reference-faces/*.jpg), embeddings (*.npy),
logs or caches. R35 found the newest PC-built release estimated at ~122 MB
while the git-tracked publishable files total ~60 MB.

This check reproduces Firebase's file listing (glob v10 "ignore"
semantics: a pattern excludes only the paths it matches in full; a folder's
contents are excluded only by a pattern such as "dir/**"). R37: R35 wrongly
treated "**/.*" as excluding the contents of ".git", while Firebase uploads
them; PC releases served the local .git folder. Any ".git/" path is refused
outright, and every other publishable file must be tracked by git. Paths are
printed on the local console only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path


def glob_regex(pattern: str) -> re.Pattern:
    """Translate a Firebase/minimatch ignore glob to an anchored regex."""
    pattern = pattern.strip().lstrip("/")
    out, index = [], 0
    while index < len(pattern):
        if pattern.startswith("**/", index):
            out.append("(?:.*/)?")
            index += 3
        elif pattern.startswith("**", index):
            out.append(".*")
            index += 2
        elif pattern[index] == "*":
            out.append("[^/]*")
            index += 1
        elif pattern[index] == "?":
            out.append("[^/]")
            index += 1
        else:
            out.append(re.escape(pattern[index]))
            index += 1
    return re.compile("^" + "".join(out) + "$")


# Firebase adds these to every hosting ignore list (lib/listFiles.js).
FIREBASE_DEFAULT_IGNORES = ("**/firebase-debug.log", "**/firebase-debug.*.log", ".firebase/*")
PROBES = ("__retake_probe__", "__retake_probe__/__retake_probe__.x", ".__retake_probe__")


def ignored(relative: str, patterns: list[re.Pattern]) -> bool:
    """glob semantics: only a full-path match excludes a path."""
    return any(regex.match(relative) for regex in patterns)


def folder_fully_ignored(relative_dir: str, patterns: list[re.Pattern]) -> bool:
    """Safe pruning: every probe child (file, nested, dotfile) is excluded."""
    return all(ignored(relative_dir + "/" + probe, patterns) for probe in PROBES)


def deploy_set(root: Path, ignore: list[str]) -> set[str]:
    patterns = [glob_regex(item) for item in (*FIREBASE_DEFAULT_IGNORES, *ignore)
                if isinstance(item, str) and item.strip()]
    found: set[str] = set()
    for folder, directories, files in os.walk(root, followlinks=True):
        base = Path(folder).relative_to(root).as_posix()
        base = "" if base == "." else base + "/"
        directories[:] = [name for name in directories if not folder_fully_ignored(base + name, patterns)]
        for name in files:
            relative = base + name
            if not ignored(relative, patterns):
                found.add(relative)
    return found


def tracked_files(root: Path) -> set[str]:
    completed = subprocess.run(["git", "ls-files", "-z"], cwd=str(root), capture_output=True, check=False)
    if completed.returncode != 0:
        raise RuntimeError("git ls-files failed")
    return {item.decode("utf-8") for item in completed.stdout.split(b"\0") if item}


def untracked_publishable(root: Path) -> list[str]:
    config = json.loads((root / "firebase.json").read_text(encoding="utf-8"))
    hosting = config.get("hosting") or {}
    if hosting.get("public") != ".":
        raise RuntimeError("unexpected hosting public directory")
    publishable = deploy_set(root, list(hosting.get("ignore") or []))
    # A repository folder is never publishable, tracked or not.
    forbidden = {path for path in publishable if path == ".git" or path.startswith(".git/") or "/.git/" in path}
    return sorted((publishable - tracked_files(root)) | forbidden)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    args = parser.parse_args(argv)
    try:
        extra = untracked_publishable(args.root.resolve())
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Hosting manifest could not be verified: {type(error).__name__}")
        return 2
    if extra:
        print(f"REFUSED: {len(extra)} untracked file(s) would be published to Firebase Hosting:")
        for path in extra[:20]:
            print("  " + path)
        if len(extra) > 20:
            print(f"  ... and {len(extra) - 20} more")
        print("Move them out of the Retake folder (or add them to firebase.json hosting.ignore), then retry.")
        return 1
    print("Hosting manifest: every publishable file is tracked by git.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
