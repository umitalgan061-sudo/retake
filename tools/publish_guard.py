"""R51 publish guard: what the public repository and Firebase Hosting may carry.

Retake's GitHub repository and https://retake06-ua.web.app/ are both public.
hosting_manifest.py already refuses untracked files; this guard adds the
checks that protect personal data inside *tracked* files:

1. Hosting allowlist: every file Firebase would publish must match
   tools/publish_policy.json "hosting_allow", and every published image must
   be listed in one of the reference manifests. A new file type or an
   unlisted photo is refused instead of silently going live.
2. Personal photo inventory: the number of tracked photos per personal folder
   must equal the reviewed count in the policy, so a new face photo cannot be
   committed without an explicit, reviewable policy change.
3. Location metadata: no tracked image may carry GPS coordinates (EXIF GPS IFD
   or XMP GPS fields). ``--strip-location`` removes them losslessly (JPEG
   segments only, the compressed pixels are byte-identical).
4. Forbidden files: model weights, embeddings, keys and env files.
5. Secret patterns in tracked text files (NVIDIA, Google, GitHub, private
   keys, service-account JSON).

Only categories and repository paths are printed: never a matched value,
coordinate or key.
"""
from __future__ import annotations

import argparse
import json
import re
import struct
import subprocess
import sys
from pathlib import Path, PurePosixPath

try:
    from .hosting_manifest import deploy_set, glob_regex
except ImportError:  # executed as a script
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from hosting_manifest import deploy_set, glob_regex

ROOT = Path(__file__).resolve().parent.parent
POLICY = Path(__file__).with_name("publish_policy.json")
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".gif", ".tif", ".tiff"}
FORBIDDEN_SUFFIXES = {
    ".npy", ".npz", ".onnx", ".safetensors", ".pt", ".pth", ".ckpt", ".bin", ".pkl", ".pickle",
    ".mlmodel", ".p8", ".p12", ".pfx", ".pem", ".key", ".mov", ".mp4", ".heic", ".heif",
}
FORBIDDEN_NAMES = re.compile(r"(^|/)(\.env(\..+)?|\.dev\.vars(\..+)?|Secrets\.xcconfig|.*service-account.*\.json)$", re.I)
ALLOWED_TEMPLATES = {".env.example", "functions/.env.example", ".dev.vars.example"}
SECRET_PATTERNS = (
    ("nvidia-api-key", re.compile(rb"nvapi-[A-Za-z0-9_\-]{30,}")),
    ("google-api-key", re.compile(rb"AIza[0-9A-Za-z_\-]{35}")),
    ("github-token", re.compile(rb"(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{60,}")),
    ("private-key", re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----\s*[A-Za-z0-9+/=]{40}")),
    ("service-account", re.compile(rb'"type"\s*:\s*"service_account"[\s\S]{0,4000}"private_key"\s*:\s*"-----BEGIN')),
    ("huggingface-token", re.compile(rb"hf_[A-Za-z0-9]{34,}")),
)
TEXT_SUFFIXES = {".js", ".mjs", ".cjs", ".py", ".ps1", ".json", ".md", ".html", ".css", ".yml", ".yaml",
                 ".toml", ".txt", ".swift", ".plist", ".pbxproj", ".webmanifest", ".example", ".sh", ".xcconfig", ""}
MAX_TEXT_BYTES = 4 * 1024 * 1024
XMP_GPS = re.compile(rb"exif:GPS(?:Latitude|Longitude)|GPSLatitude|GPSLongitude")


# --- location metadata ---------------------------------------------------

def _tiff_has_gps(tiff: bytes) -> bool:
    """True when an EXIF/TIFF block's IFD0 points to a non-empty GPS IFD."""
    if len(tiff) < 8:
        return False
    order = {b"II": "<", b"MM": ">"}.get(tiff[:2])
    if order is None:
        return False
    try:
        (ifd,) = struct.unpack(order + "I", tiff[4:8])
        (count,) = struct.unpack(order + "H", tiff[ifd:ifd + 2])
        for index in range(min(count, 512)):
            entry = tiff[ifd + 2 + index * 12: ifd + 14 + index * 12]
            tag, _kind, _n, value = struct.unpack(order + "HHII", entry)
            if tag == 0x8825:
                (gps_count,) = struct.unpack(order + "H", tiff[value:value + 2])
                return gps_count > 0
    except struct.error:
        return True  # unreadable EXIF in a public image: treat as unsafe
    return False


def jpeg_segments(data: bytes):
    """Yield (marker, start, end) for header segments up to start-of-scan."""
    if not data.startswith(b"\xff\xd8"):
        raise ValueError("not a JPEG")
    pos = 2
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            raise ValueError("corrupt JPEG header")
        marker = data[pos + 1]
        if marker == 0xFF:
            pos += 1
            continue
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            pos += 2
            continue
        (length,) = struct.unpack(">H", data[pos + 2:pos + 4])
        end = pos + 2 + length
        if length < 2 or end > len(data):
            raise ValueError("corrupt JPEG segment")
        yield marker, pos, end
        if marker == 0xDA:
            return
        pos = end


def _jpeg_location_segments(data: bytes) -> list[tuple[int, int]]:
    found = []
    for marker, start, end in jpeg_segments(data):
        if marker != 0xE1:
            continue
        body = data[start + 4:end]
        if body.startswith(b"Exif\x00\x00") and _tiff_has_gps(body[6:]):
            found.append((start, end))
        elif body.startswith(b"http://ns.adobe.com/xap/1.0/") and XMP_GPS.search(body):
            found.append((start, end))
    return found


def _jpeg_orientation(data: bytes) -> int:
    for marker, start, end in jpeg_segments(data):
        body = data[start + 4:end]
        if marker == 0xE1 and body.startswith(b"Exif\x00\x00"):
            tiff = body[6:]
            order = {b"II": "<", b"MM": ">"}.get(tiff[:2])
            if order is None:
                return 1
            try:
                (ifd,) = struct.unpack(order + "I", tiff[4:8])
                (count,) = struct.unpack(order + "H", tiff[ifd:ifd + 2])
                for index in range(min(count, 512)):
                    tag, _k, _n = struct.unpack(order + "HHI", tiff[ifd + 2 + index * 12: ifd + 10 + index * 12])
                    if tag == 0x0112:
                        (value,) = struct.unpack(order + "H", tiff[ifd + 10 + index * 12: ifd + 12 + index * 12])
                        return value
            except struct.error:
                return 0
    return 1


def _riff_png_has_gps(data: bytes) -> bool:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        pos = 8
        while pos + 12 <= len(data):
            (length,) = struct.unpack(">I", data[pos:pos + 4])
            kind = data[pos + 4:pos + 8]
            chunk = data[pos + 8:pos + 8 + length]
            if kind == b"eXIf" and _tiff_has_gps(chunk):
                return True
            if kind in (b"iTXt", b"tEXt", b"zTXt") and XMP_GPS.search(chunk):
                return True
            if kind == b"IEND":
                break
            pos += 12 + length
        return False
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        pos = 12
        while pos + 8 <= len(data):
            kind = data[pos:pos + 4]
            (length,) = struct.unpack("<I", data[pos + 4:pos + 8])
            chunk = data[pos + 8:pos + 8 + length]
            if kind == b"EXIF" and _tiff_has_gps(chunk[6:] if chunk.startswith(b"Exif\x00\x00") else chunk):
                return True
            if kind == b"XMP " and XMP_GPS.search(chunk):
                return True
            pos += 8 + length + (length & 1)
        return False
    return False


def has_location(data: bytes) -> bool:
    if data.startswith(b"\xff\xd8"):
        try:
            if _jpeg_location_segments(data):
                return True
        except ValueError:
            return True
        # iPhone JPEGs embed secondary images (HDR gain map, MPF) after the
        # main one; each can carry its own EXIF block.
        start = data.find(b"Exif\x00\x00")
        while start != -1:
            if _tiff_has_gps(data[start + 6:]):
                return True
            start = data.find(b"Exif\x00\x00", start + 6)
        return bool(XMP_GPS.search(data))
    return _riff_png_has_gps(data)


def strip_jpeg_location(data: bytes) -> bytes:
    """Drop only the EXIF/XMP segments that carry GPS; pixels stay byte-identical.

    Refuses images whose EXIF orientation is not 1: dropping that EXIF block
    would rotate the photo on screen.
    """
    segments = _jpeg_location_segments(data)
    if not segments:
        return data
    if _jpeg_orientation(data) not in (1,):
        raise ValueError("EXIF orientation is not 1; strip manually to keep the photo upright")
    out, pos = [], 0
    for start, end in segments:
        out.append(data[pos:start])
        pos = end
    out.append(data[pos:])
    result = b"".join(out)
    if has_location(result):
        raise ValueError("location metadata remained after stripping")
    return result


# --- repository checks -----------------------------------------------------

def tracked(root: Path) -> list[str]:
    done = subprocess.run(["git", "ls-files", "-z"], cwd=str(root), capture_output=True, check=False)
    if done.returncode != 0:
        raise RuntimeError("git ls-files failed")
    return [item.decode("utf-8") for item in done.stdout.split(b"\0") if item]


def _matches(path: str, patterns: list[str]) -> bool:
    return any(glob_regex(pattern).match(path) for pattern in patterns)


def manifest_images(root: Path, policy: dict) -> set[str]:
    listed: set[str] = set()
    for item in policy.get("image_manifests", []):
        path = root / item["manifest"]
        if not path.is_file():
            continue
        rows = json.loads(path.read_text(encoding="utf-8")).get(item["field"], [])
        for row in rows:
            name = row if isinstance(row, str) else (row or {}).get("file")
            if isinstance(name, str) and PurePosixPath(name).name == name:
                listed.add(f"{item['folder']}/{name}")
    return listed


def check(root: Path = ROOT, policy_path: Path = POLICY, files: list[str] | None = None) -> list[tuple[str, str]]:
    """Return (category, repository path) problems; empty means safe to publish."""
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    files = tracked(root) if files is None else files
    problems: list[tuple[str, str]] = []

    for path in files:
        suffix = PurePosixPath(path).suffix.lower()
        if path in ALLOWED_TEMPLATES:
            continue
        if suffix in FORBIDDEN_SUFFIXES or path.endswith((".mlmodelc", ".mlpackage")) or FORBIDDEN_NAMES.search(path):
            problems.append(("forbidden-file", path))

    for path in files:
        file = root / path
        suffix = PurePosixPath(path).suffix.lower()
        if not file.is_file() or file.is_symlink():
            continue
        if suffix in IMAGE_SUFFIXES:
            if has_location(file.read_bytes()):
                problems.append(("image-location-metadata", path))
        elif suffix in TEXT_SUFFIXES and file.stat().st_size <= MAX_TEXT_BYTES and path not in ALLOWED_TEMPLATES:
            data = file.read_bytes()
            for name, pattern in SECRET_PATTERNS:
                if pattern.search(data):
                    problems.append((f"secret:{name}", path))

    counts: dict[str, int] = {}
    for path in files:
        if PurePosixPath(path).suffix.lower() in IMAGE_SUFFIXES:
            folder = str(PurePosixPath(path).parent)
            counts[folder] = counts.get(folder, 0) + 1
    for folder, rule in (policy.get("personal_photo_folders") or {}).items():
        if counts.get(folder, 0) != rule.get("tracked_images"):
            problems.append(("personal-photo-count-changed", folder))

    hosting = json.loads((root / "firebase.json").read_text(encoding="utf-8")).get("hosting") or {}
    published = deploy_set(root, list(hosting.get("ignore") or []))
    allow = list(policy.get("hosting_allow") or [])
    listed = manifest_images(root, policy)
    for path in sorted(published):
        if not _matches(path, allow):
            problems.append(("hosting-not-allowlisted", path))
        elif PurePosixPath(path).suffix.lower() in IMAGE_SUFFIXES and path.startswith(
                tuple(f"{folder}/" for folder in policy.get("personal_photo_folders", {}))) and path not in listed:
            problems.append(("hosting-unlisted-photo", path))
    return problems


def strip_tracked_locations(root: Path = ROOT) -> list[str]:
    changed = []
    for path in tracked(root):
        file = root / path
        if PurePosixPath(path).suffix.lower() in {".jpg", ".jpeg"} and file.is_file():
            data = file.read_bytes()
            if has_location(data):
                file.write_bytes(strip_jpeg_location(data))
                changed.append(path)
    return changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--strip-location", action="store_true",
                        help="losslessly remove GPS metadata from tracked JPEGs, then check")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if args.strip_location:
        for path in strip_tracked_locations(root):
            print("location metadata removed: " + path)
    try:
        problems = check(root)
    except (OSError, ValueError, RuntimeError, KeyError) as error:
        print(f"Publish guard could not run: {type(error).__name__}")
        return 2
    if problems:
        print(f"REFUSED: {len(problems)} publish problem(s):")
        for category, path in problems[:50]:
            print(f"  {category}: {path}")
        return 1
    print("Publish guard: allowlist, photo inventory, location metadata and secret scan passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
