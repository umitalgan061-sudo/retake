"""Prepare a local, identity-screened candidate training dataset, never activate it."""
from __future__ import annotations

import argparse
import json
import math
import shutil
import tempfile
from pathlib import Path

try:
    from .personal_dataset_audit import audit, originals, dense_candidates, digest_file
    from .identity_consistency import analyze_identity_embeddings, identity_centroid, similarity_to_centroid, photo_level_similarities
except ImportError:
    from personal_dataset_audit import audit, originals, dense_candidates, digest_file
    from identity_consistency import analyze_identity_embeddings, identity_centroid, similarity_to_centroid, photo_level_similarities

ROOT=Path(__file__).resolve().parents[1]

def select_verified(primary, supplemental, embed):
    embeddings=[embed(p) for p in primary]
    report=analyze_identity_embeddings(embeddings)
    if report["hard_conflict"] or report["outlier_indices"]:
        raise ValueError("original identity bank needs manual review")
    centroid=identity_centroid(embeddings)
    scores=sorted(photo_level_similarities(embeddings))
    if len(scores)!=len(primary):
        raise ValueError("incomplete leave-one-out calibration")
    # Conservative engineering threshold derived from the genuine photo bank.
    # This is a screening criterion, not biometric proof.
    threshold=max(.45,scores[(len(scores)-1)//4]-.05)
    accepted=[]
    rejected=0
    for p in supplemental:
        try:
            score=similarity_to_centroid(embed(p),centroid)
            if math.isfinite(score) and score>=threshold:
                accepted.append(p)
            else:
                rejected+=1
        except (RuntimeError,ValueError):
            rejected+=1
    return accepted,{"originalCount":len(primary),"supplementalAccepted":len(accepted),
                     "supplementalRejected":rejected,"screeningThreshold":round(threshold,4),
                     "manualReviewRequired":True,"trainingStarted":False,"automaticActivation":False}

def prepare(original_dir,dense_dir,destination,embed,limit=12):
    destination=Path(destination).expanduser().resolve()
    if destination.is_relative_to(ROOT.resolve()):
        raise ValueError("training output must be outside the repository")
    if destination.exists() or not destination.parent.is_dir():
        raise ValueError("choose a new folder under an existing local directory")
    audit(original_dir,dense_dir,limit=limit)
    primary=originals(original_dir)
    supplemental=dense_candidates(dense_dir,limit)
    # Snapshot the sources before measuring. Never copy a changed source.
    expected={p:digest_file(p) for p in primary+supplemental}
    accepted,report=select_verified(primary,supplemental,embed)
    temp=Path(tempfile.mkdtemp(prefix=".retake-dataset-",dir=destination.parent))
    try:
        for i,p in enumerate(primary+accepted,1):
            target=temp/f"photo-{i:03d}{p.suffix.lower()}"
            shutil.copyfile(p,target)
            if digest_file(target)!=expected[p]:
                raise ValueError("source changed during preparation")
        (temp/"audit.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
        if destination.exists():
            raise FileExistsError("destination appeared during preparation")
        temp.rename(destination)
    finally:
        if temp.exists():shutil.rmtree(temp)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--facefusion-dir",type=Path,required=True)
    p.add_argument("--destination",type=Path,required=True)
    p.add_argument("--limit",type=int,default=12)
    a=p.parse_args()
    try:
        from .facefusion_identity_worker import load_models,embed_largest_face
    except ImportError:
        from facefusion_identity_worker import load_models,embed_largest_face
    models=load_models(a.facefusion_dir)
    report=prepare(ROOT/"reference-faces",ROOT/"head-references"/"dense",a.destination,
                   lambda path:embed_largest_face(models,path,require_single=True),a.limit)
    print(json.dumps(report,indent=2))

if __name__=="__main__":
    main()
