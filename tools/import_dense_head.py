#!/usr/bin/env python3
"""Validate and import a supplemental reference ZIP without extracting arbitrary paths."""
import argparse
import hashlib
import io
import json
import math
import re
import tempfile
import zipfile
from pathlib import Path
from PIL import Image

PREFIX = "head-references/dense/"
MAX_FRAME = 2 * 1024 * 1024
MAX_COUNT = 128
MAX_MANIFEST = 65536
MAX_PIXELS = 24_000_000
SLOTS = {"front-1", "front-2", "front-3", "rear-1", "rear-2"}
SLOTS.update(f"{side}-{a}" for side in ("right", "left") for a in (15,30,45,60,75,90))
SLOTS.update(f"rear-{side}-{a}" for side in ("right", "left") for a in (120,150))
SLOTS.update(f"{side}-{a}" for side in ("above", "below") for a in (15,30))

def _read(z, name, cap):
    info = z.getinfo(name)
    if info.file_size > cap or info.flag_bits & 1:
        raise ValueError("oversize or encrypted entry")
    with z.open(info) as f:
        data = f.read(cap + 1)
    if len(data) != info.file_size or len(data) > cap:
        raise ValueError("archive size mismatch")
    return data

def _number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0

def import_bank(archive, destination, *, check_only=False):
    destination = Path(destination)
    with zipfile.ZipFile(archive) as z:
        files = [i.filename for i in z.infolist() if not i.is_dir()]
        if len(files) != len(set(files)) or not 2 <= len(files) <= MAX_COUNT + 1:
            raise ValueError("duplicate or excessive archive entries")
        raw = _read(z, PREFIX + "manifest.json", MAX_MANIFEST)
        manifest = json.loads(raw)
        entries = manifest.get("entries")
        if manifest.get("version") != 1 or not isinstance(entries,list) or not 1 <= len(entries) <= MAX_COUNT:
            raise ValueError("invalid manifest")
        names, hashes = set(), set()
        for e in entries:
            name, digest = e["file"], e["sha256"]
            if not isinstance(name,str) or not re.fullmatch(r"frame-[0-9]{4}\.jpeg",name) or name in names:
                raise ValueError("invalid frame name")
            if not isinstance(digest,str) or not re.fullmatch(r"[a-f0-9]{64}",digest) or digest in hashes:
                raise ValueError("invalid or duplicate digest")
            if e["slot"] not in SLOTS or type(e["size"]) is not int or not 4 <= e["size"] <= MAX_FRAME:
                raise ValueError("invalid frame metadata")
            if not all(type(e[k]) is int and 100 <= e[k] <= 8192 for k in ("width","height")) or not all(_number(e[k]) for k in ("sharpness","timeApproxSeconds")):
                raise ValueError("invalid frame dimensions or quality")
            if e['width'] * e['height'] > MAX_PIXELS:
                raise ValueError('frame pixel budget exceeded')
            names.add(name)
            hashes.add(digest)
        if set(files) != {PREFIX + n for n in names | {"manifest.json"}}:
            raise ValueError("unexpected or missing archive files")
        if not check_only and (destination.exists() or destination.is_symlink()):
            raise FileExistsError("destination exists; existing reference bank preserved")
        total = 0
        parent = destination.parent
        if not check_only:
            parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent if not check_only else None) as tmp:
            stage = Path(tmp) / "dense"
            stage.mkdir()
            for e in entries:
                data = _read(z,PREFIX+e["file"],MAX_FRAME)
                if len(data) != e["size"] or not data.startswith(bytes([255,216,255])) or not data.endswith(bytes([255,217])) or hashlib.sha256(data).hexdigest() != e["sha256"]:
                    raise ValueError("frame integrity mismatch")
                # Hash/signature alone cannot establish that a JPEG is decodable.
                with Image.open(io.BytesIO(data)) as image:
                    if image.format != "JPEG" or image.size != (e["width"], e["height"]):
                        raise ValueError("decoded JPEG dimensions mismatch")
                    image.load()
                total += len(data)
                if not check_only:
                    (stage/e["file"]).write_bytes(data)
            if not check_only:
                (stage/"manifest.json").write_bytes(raw)
                if destination.exists() or destination.is_symlink():
                    raise FileExistsError("destination appeared during validation")
                stage.rename(destination)
    counts = {slot: 0 for slot in sorted(SLOTS)}
    for entry in entries:
        counts[entry["slot"]] += 1
    return {"frames":len(entries),"bytes":total,"checkOnly":check_only,
            "slotsCovered":sum(n > 0 for n in counts.values()),
            "missingSlots":[slot for slot,n in counts.items() if not n],
            "perSlot":counts, "independentValidationReady":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("--destination",type=Path,default=Path(__file__).resolve().parents[1]/"head-references"/"dense")
    parser.add_argument("--check-only",action="store_true")
    args=parser.parse_args()
    print(json.dumps(import_bank(args.archive,args.destination,check_only=args.check_only)))

if __name__=="__main__":
    main()
