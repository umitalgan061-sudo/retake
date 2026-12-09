"""Local candidate integrity and explicit trial selection. No network or uploads."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from pathlib import Path

WEIGHTS="pytorch_lora_weights.safetensors"
TRIAL="personal-lora-trial.json"
NAME=re.compile(r"personal-lora-candidate-[a-zA-Z0-9_-]{1,64}")


def verify_model(folder):
    folder=Path(folder)
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("invalid LoRA directory")
    weights=folder/WEIGHTS
    meta=folder/"person.json"
    if weights.is_symlink() or meta.is_symlink() or not weights.is_file() or not meta.is_file():
        raise ValueError("incomplete LoRA")
    if not 0<weights.stat().st_size<=128*1024*1024 or not 0<meta.stat().st_size<=16384:
        raise ValueError("LoRA size limit")
    info=json.loads(meta.read_text(encoding="utf-8-sig"))
    if not isinstance(info,dict) or info.get("trigger")!="rtkperson":
        raise ValueError("invalid LoRA metadata")
    digest=hashlib.sha256(weights.read_bytes()).hexdigest()
    if digest!=info.get("weights_sha256"):
        raise ValueError("LoRA checksum mismatch")
    return info


def selection(models):
    root=Path(models)
    active=root/"personal-lora"
    marker=root/TRIAL
    # An active model must have explicit validation metadata; a trial can
    # compete against baseline, but is never called independently validated.
    try:
        info=verify_model(active)
        if info.get("independent_validation") is True and info.get("candidate") is False:
            return active,"validated"
    except (OSError,ValueError,TypeError):
        pass
    try:
        if marker.is_symlink() or not 0<marker.stat().st_size<=4096:
            raise ValueError("invalid trial marker")
        data=json.loads(marker.read_text(encoding="utf-8-sig"))
        name=data["candidate"]
        if not isinstance(name,str) or not NAME.fullmatch(name):
            raise ValueError("invalid trial name")
        path=root/name
        info=verify_model(path)
        if info.get("candidate") is not True or info["weights_sha256"]!=data.get("sha256"):
            raise ValueError("trial model changed")
        return path,"trial"
    except (OSError,ValueError,TypeError,KeyError):
        return None,"off"


def enable_trial(models,name):
    root=Path(models)
    if not NAME.fullmatch(name):
        raise ValueError("invalid candidate name")
    info=verify_model(root/name)
    if info.get("candidate") is not True:
        raise ValueError("not a training candidate")
    # No moving, replacing, or promoting weights. Marker only.
    marker=root/TRIAL
    if marker.is_symlink():
        raise ValueError("invalid trial marker")
    import tempfile
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=root,delete=False) as file:
        temp=Path(file.name)
        json.dump({"candidate":name,"sha256":info["weights_sha256"]},file)
    try:
        temp.replace(marker)
    finally:
        temp.unlink(missing_ok=True)
    return selection(root)[1]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--models-dir",required=True,type=Path)
    g=p.add_mutually_exclusive_group()
    g.add_argument("--trial")
    g.add_argument("--off",action="store_true")
    a=p.parse_args()
    if a.trial:
        enable_trial(a.models_dir,a.trial)
    elif a.off:
        (a.models_dir/TRIAL).unlink(missing_ok=True)
    path,mode=selection(a.models_dir)
    print(json.dumps({"personal_model":path is not None,"mode":mode,
                      "independent_validation":mode=="validated","automatic_activation":False}))
if __name__=="__main__":
    main()
