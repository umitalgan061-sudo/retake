"""Local paired quality evaluation; no automatic activation or uploads."""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import median
import numpy as np
from PIL import Image
try:
    from .personal_dataset_audit import audit, digest_file
    from .visual_duplicate import reject_visual_overlap
    from .identity_consistency import similarity_to_centroid
except ImportError:
    from personal_dataset_audit import audit, digest_file
    from visual_duplicate import reject_visual_overlap
    from identity_consistency import similarity_to_centroid

MAX_PIXELS=20_000_000
MIN_CASES=8
MAX_CASES=32

def load_pixels(path, mode):
    digest_file(path)
    with Image.open(path) as image:
        if image.width*image.height>MAX_PIXELS:
            raise ValueError("image pixel limit")
        return np.asarray(image.convert(mode))

def binary_mask(pixels):
    if pixels.ndim != 2 or not np.all((pixels == 0) | (pixels == 255)):
        raise ValueError("mask must contain only binary 0/255 pixels")
    return pixels == 255

def outside_error(original, output, mask):
    if original.shape!=output.shape or original.ndim!=3 or original.shape[2]!=3 or mask.shape!=original.shape[:2]:
        raise ValueError("geometry mismatch")
    if mask.dtype != np.bool_ or not 64 <= int(np.count_nonzero(mask)) or float(mask.mean()) > .80:
        raise ValueError("invalid mask coverage: at least 64 edited pixels, at most 80 percent")
    # A full-body shot may contain a face covering far less than 1%.
    # Do not dilute local leaks: evaluate both global outside and a nearby
    # region in the paired evaluator below.
    delta=np.abs(original.astype(np.int16)-output.astype(np.int16))
    outside=delta[~mask]
    return float(outside.mean()),float(np.any(outside>2,axis=1).mean())

def nearby_outside_error(original, output, mask):
    """Measure leakage in a bounded ring around the edited region."""
    outside_error(original, output, mask)
    ys,xs = np.nonzero(mask)
    pad = max(8, int(max(ys.max()-ys.min()+1, xs.max()-xs.min()+1)*.25))
    y0,y1 = max(0,int(ys.min())-pad), min(mask.shape[0],int(ys.max())+pad+1)
    x0,x1 = max(0,int(xs.min())-pad), min(mask.shape[1],int(xs.max())+pad+1)
    region = ~mask[y0:y1,x0:x1]
    if not np.any(region):
        return outside_error(original,output,mask)
    delta = np.abs(original[y0:y1,x0:x1].astype(np.int16)-output[y0:y1,x0:x1].astype(np.int16))[region]
    return float(delta.mean()), float(np.any(delta>2,axis=1).mean())

def compare_scores(rows):
    if not MIN_CASES<=len(rows)<=MAX_CASES:
        raise ValueError("8 to 32 paired cases required")
    keys=("baselineIdentity","candidateIdentity","baselineOutsideMean","candidateOutsideMean","baselineOutsideChanged","candidateOutsideChanged")
    for row in rows:
        for key in keys:
            value=row[key]
            if type(value) not in (int,float) or not math.isfinite(value):
                raise ValueError("missing or invalid measurement")
            if key.endswith("Identity") and not -1<=value<=1:
                raise ValueError("invalid cosine")
            if key.endswith("Changed") and not 0<=value<=1:
                raise ValueError("invalid changed fraction")
            if key.endswith("Mean") and not 0<=value<=255:
                raise ValueError("invalid pixel delta")
    b=[r["baselineIdentity"] for r in rows]; c=[r["candidateIdentity"] for r in rows]
    gains=[y-x for x,y in zip(b,c)]
    # Conservative engineering defaults, not statistical or biometric proof.
    reasons=[]
    if median(gains)<.005: reasons.append("median-identity-gain-below-0.005")
    if sorted(c)[len(c)//4]<sorted(b)[len(b)//4]-.01: reasons.append("lower-tail-identity-regression")
    if min(gains)<-.03: reasons.append("individual-identity-regression")
    if any(r["candidateOutsideMean"]>r["baselineOutsideMean"]+.05 or
           r["candidateOutsideChanged"]>r["baselineOutsideChanged"]+.001 for r in rows):
        reasons.append("outside-mask-regression")
    ring_keys=("baselineRingMean","candidateRingMean","baselineRingChanged","candidateRingChanged")
    if any(any(k in row for k in ring_keys) for row in rows):
        for row in rows:
            for key in ring_keys:
                value=row.get(key)
                if type(value) not in (int,float) or not math.isfinite(value) or not 0<=value<=(255 if key.endswith("Mean") else 1):
                    raise ValueError("invalid local ring measurement")
        if any(r["candidateRingMean"]>r["baselineRingMean"]+.05 or r["candidateRingChanged"]>r["baselineRingChanged"]+.001 for r in rows):
            reasons.append("near-mask-regression")
    return {"cases":len(rows),"medianBaselineIdentity":round(median(b),6),
            "medianCandidateIdentity":round(median(c),6),"worstPairedIdentityChange":round(min(gains),6),
            "numericalGatePassed":not reasons,"reasons":reasons,
            "visualReviewRequired":True,"automaticActivation":False}

def evaluate(cases_dir, original_dir, dense_dir, facefusion_dir, *, embed=None):
    root=Path(cases_dir)
    cases=json.loads((root/"cases.json").read_text(encoding="utf-8"))["cases"]
    if not isinstance(cases,list) or not MIN_CASES<=len(cases)<=MAX_CASES:
        raise ValueError("8 to 32 paired cases required")
    # Each case has one unique held-out identity photo, input, mask and outputs.
    paths=[]
    seen=set()
    for case in cases:
        row={}
        for key in ("reference","target","mask","baseline","candidate"):
            name=case[key]
            if not isinstance(name,str) or Path(name).name!=name or "/" in name or "\\" in name:
                raise ValueError("invalid case file path")
            path=root/name
            digest_file(path)
            row[key]=path
        ref_hash=digest_file(row["reference"])
        if ref_hash in seen: raise ValueError("duplicate held-out reference")
        seen.add(ref_hash); paths.append(row)
    # Dedicated folder checks are not proof of independent capture. Explicit
    # confirmation is required at CLI; exact match with ANY dense frame fails.
    audit(original_dir,dense_dir)
    original_manifest=json.loads((Path(original_dir)/"manifest.json").read_text(encoding="utf-8"))
    known={digest_file(Path(original_dir)/n) for n in original_manifest["images"]}
    dense_manifest=json.loads((Path(dense_dir)/"manifest.json").read_text(encoding="utf-8"))
    known.update(e["sha256"] for e in dense_manifest["entries"])
    if known & seen: raise ValueError("held-out photo overlaps known reference bank")
    known_paths = [Path(original_dir)/n for n in original_manifest['images']]
    known_paths += [Path(dense_dir)/e['file'] for e in dense_manifest['entries']]
    reject_visual_overlap([row['reference'] for row in paths], known_paths)
    if embed is None:
        try:
            from .facefusion_identity_worker import load_models, embed_largest_face
        except ImportError:
            from facefusion_identity_worker import load_models, embed_largest_face
        models=load_models(Path(facefusion_dir))
        embed=lambda p:embed_largest_face(models,p)
    measured=[]
    for case in paths:
        target=load_pixels(case["target"],"RGB")
        mask=binary_mask(load_pixels(case["mask"],"L"))
        baseline=load_pixels(case["baseline"],"RGB")
        candidate=load_pixels(case["candidate"],"RGB")
        bm,bc=outside_error(target,baseline,mask)
        cm,cc=outside_error(target,candidate,mask)
        br,bf=nearby_outside_error(target,baseline,mask)
        cr,cf=nearby_outside_error(target,candidate,mask)
        ref=embed(case["reference"])
        measured.append({"baselineIdentity":similarity_to_centroid(embed(case["baseline"]),ref),
                         "candidateIdentity":similarity_to_centroid(embed(case["candidate"]),ref),
                         "baselineOutsideMean":bm,"candidateOutsideMean":cm,
                         "baselineOutsideChanged":bc,"candidateOutsideChanged":cc,
                         "baselineRingMean":br,"candidateRingMean":cr,
                         "baselineRingChanged":bf,"candidateRingChanged":cf})
    return compare_scores(measured)

def main():
    root=Path(__file__).resolve().parents[1]
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cases",required=True,type=Path)
    p.add_argument("--facefusion-dir",required=True,type=Path)
    p.add_argument("--confirm-independent-session",action="store_true")
    a=p.parse_args()
    if not a.confirm_independent_session:
        p.error("Confirm the independent held-out capture session before evaluation.")
    result=evaluate(a.cases,root/"reference-faces",root/"head-references"/"dense",a.facefusion_dir)
    print(json.dumps(result,indent=2))
    return 0 if result["numericalGatePassed"] else 1

if __name__=="__main__":
    raise SystemExit(main())
