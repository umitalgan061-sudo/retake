"""Offline, bounded preparation of a candidate LoRA dataset.

Only explicitly selected, independently verified same-person face photographs
belong in a training dataset. The video bank is a separate capture session.
No network, training, model activation or automatic identity assertion occurs.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import re
from pathlib import Path

SUFFIXES={".jpg",".jpeg",".png",".webp"}
VISIBLE={f"front-{n}" for n in (1,2,3)} | {f"{side}-{a}" for side in ("left","right") for a in (15,30,45)}
MAX_BYTES=25*1024*1024
MAX_PIXELS=20_000_000

def digest_file(path):
    if path.is_symlink() or not path.is_file() or not 1<=path.stat().st_size<=MAX_BYTES:
        raise ValueError("invalid photo")
    return hashlib.sha256(path.read_bytes()).hexdigest()

def originals(folder):
    root=Path(folder)
    manifest=json.loads((root/"manifest.json").read_text(encoding="utf-8"))
    names=manifest["images"]
    if not isinstance(names,list) or len(names)!=25 or len(set(names))!=25:
        raise ValueError("expected original 25-photo bank")
    for name in names:
        if not isinstance(name,str) or Path(name).name!=name or "/" in name or "\\" in name or Path(name).suffix.lower() not in SUFFIXES:
            raise ValueError("invalid original filename")
    return [root/name for name in names]

def dense_candidates(folder, limit=12):
    root=Path(folder)
    rows=json.loads((root/"manifest.json").read_text(encoding="utf-8"))
    entries=rows["entries"]
    if rows["version"]!=1 or not 1<=len(entries)<=128 or type(limit)!=int or not 0<=limit<=24:
        raise ValueError("invalid dense bank")
    names=set(); hashes=set(); ranked=[]
    for e in entries:
        name=e["file"]; h=e["sha256"]
        if not re.fullmatch(r"frame-[0-9]{4}\.jpeg",name) or name in names or h in hashes:
            raise ValueError("duplicate or invalid dense entry")
        names.add(name); hashes.add(h)
        p=root/name
        if digest_file(p)!=h or p.stat().st_size!=e["size"]:
            raise ValueError("dense bank integrity failed")
        if e["slot"] in VISIBLE:
            t=e["timeApproxSeconds"]; q=e["sharpness"]
            if not all(type(x) in (float,int) and math.isfinite(x) and x>=0 for x in (t,q)):
                raise ValueError("invalid frame measurements")
            ranked.append((e,p))
    ranked.sort(key=lambda row:(-row[0]["sharpness"],row[0]["file"]))
    chosen=[]; count={}
    for e,p in ranked:
        if len(chosen)>=limit: break
        if count.get(e["slot"],0)>=2 or any(abs(t-e["timeApproxSeconds"])<.45 for _,t in chosen):
            continue
        chosen.append((p,e["timeApproxSeconds"]))
        count[e["slot"]]=count.get(e["slot"],0)+1
    return [p for p,_ in chosen]

def audit(original_dir,dense_dir,validation_dir=None,limit=12):
    primary=originals(original_dir)
    supplemental=dense_candidates(dense_dir,limit)
    hashes=set()
    for p in primary+supplemental:
        h=digest_file(p)
        if h in hashes: raise ValueError("duplicate training source")
        hashes.add(h)
    # Exclude the entire video capture session, not only sampled candidates.
    dense_manifest=json.loads((Path(dense_dir)/"manifest.json").read_text(encoding="utf-8"))
    hashes.update(e["sha256"] for e in dense_manifest["entries"])
    holdout=[]
    if validation_dir is not None:
        folder=Path(validation_dir)
        if folder.resolve() in {Path(original_dir).resolve(),Path(dense_dir).resolve()}:
            raise ValueError("validation must be a separate capture session")
        for p in sorted(folder.iterdir()):
            if p.suffix.lower() not in SUFFIXES: continue
            h=digest_file(p)
            if h in hashes: raise ValueError("duplicate training/validation source")
            hashes.add(h); holdout.append(p)
            if len(holdout)>100: raise ValueError("too many validation images")
        if holdout:
            try:
                from .visual_duplicate import reject_visual_overlap
            except ImportError:
                from visual_duplicate import reject_visual_overlap
            all_dense=[Path(dense_dir)/e["file"] for e in dense_manifest["entries"]]
            reject_visual_overlap(holdout,primary+all_dense)
    return {"primary":len(primary),"supplementalCandidates":len(supplemental),
            "validationCount":len(holdout),"validationReady":False,
            "needsIndependentSessionConfirmation":True,"needsIdentityAndFaceChecks":True,
            "exactDuplicateCheckPassed":True,"visualDuplicateCheckPassed":bool(holdout),"trainingStarted":False}

def main():
    root=Path(__file__).resolve().parents[1]
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--originals",type=Path,default=root/"reference-faces")
    p.add_argument("--dense",type=Path,default=root/"head-references"/"dense")
    p.add_argument("--validation",type=Path)
    p.add_argument("--limit",type=int,default=12)
    a=p.parse_args()
    print(json.dumps(audit(a.originals,a.dense,a.validation,a.limit),indent=2))
if __name__=="__main__":
    main()
