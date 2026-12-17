"""Explicit offline audit of an already exported native PNG.

No HTTP upload, generation, production decision, or automatic model install.
Run only with the local engine stopped; reference and output bytes stay private.
"""
from __future__ import annotations
import argparse
import contextlib
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import socket
import sys
import tempfile
import uuid

from PIL import Image, ImageChops, ImageDraw
try:
    from . import calibration_lab as lab
    from . import facefusion_identity_worker as worker
except ImportError:
    import calibration_lab as lab
    import facefusion_identity_worker as worker

MAX_PIXELS = 16_000_000

def read_image(root, name, png_only=False):
    path = lab.private_file(root, name)
    raw = path.read_bytes()
    if len(raw) > lab.MAX_FILE:
        raise ValueError("image exceeds limit")
    with Image.open(io.BytesIO(raw)) as image:
        if (image.format not in ("PNG", "JPEG") or (png_only and image.format != "PNG")
                or image.width * image.height > MAX_PIXELS or min(image.size) < 32
                or getattr(image, "n_frames", 1) != 1 or image.getexif().get(274, 1) != 1):
            raise ValueError("invalid image or orientation")
    with Image.open(io.BytesIO(raw)) as image:
        image.verify()
    with Image.open(io.BytesIO(raw)) as image:
        return raw, image.convert("RGBA")

def rect(value, size):
    if not isinstance(value, list) or len(value) != 4 or any(type(n) is not int for n in value):
        raise ValueError("integer rectangle required")
    l,t,r,b=value
    if not (0 <= l < r <= size[0] and 0 <= t < b <= size[1]):
        raise ValueError("rectangle outside image")
    return tuple(value)

def overlaps(a,b):
    return max(a[0],b[0]) < min(a[2],b[2]) and max(a[1],b[1]) < min(a[3],b[3])

def protection_metrics(target, output, edit, protected):
    """Independent RGBA comparison; rectangles are user annotations, not segmentation."""
    if target.size != output.size:
        raise ValueError("native size mismatch")
    width,height=target.size
    outside_count=outside_changed=protected_count=protected_changed=0
    outside_max=protected_max=0
    for y in range(0,height,256):
        for x in range(0,width,256):
            w,h=min(256,width-x),min(256,height-y)
            box=(x,y,x+w,y+h)
            delta=ImageChops.difference(target.crop(box),output.crop(box))
            channels=delta.split()
            maximum=channels[0]
            for channel in channels[1:]:
                maximum=ImageChops.lighter(maximum,channel)
            for name,rects in (("outside",[edit]),("protected",protected)):
                mask=Image.new("L",(w,h),255 if name=="outside" else 0)
                draw=ImageDraw.Draw(mask)
                for l,t,r,b in rects:
                    if overlaps((l,t,r,b),box):
                        draw.rectangle((max(l,x)-x,max(t,y)-y,min(r,x+w)-x-1,min(b,y+h)-y-1),
                                       fill=0 if name=="outside" else 255)
                count=mask.histogram()[255]
                hist=ImageChops.multiply(maximum,mask).histogram()
                changed=sum(hist[1:])
                peak=max((i for i in range(1,256) if hist[i]),default=0)
                if name=="outside":
                    outside_count+=count;outside_changed+=changed;outside_max=max(outside_max,peak)
                else:
                    protected_count+=count;protected_changed+=changed;protected_max=max(protected_max,peak)
    return {"outside_checked":outside_count,"outside_changed":outside_changed,"outside_max":outside_max,
            "protected_checked":protected_count,"protected_changed":protected_changed,"protected_max":protected_max}

def load_manifest(root,name):
    path=lab.private_file(root,name)
    if path.stat().st_size>65536:
        raise ValueError("manifest too large")
    data=json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data,dict) or set(data)!={"case","target","output","references","face","edit","protected"}:
        raise ValueError("invalid audit manifest")
    if not isinstance(data["case"],str) or not re.fullmatch(r"[a-z0-9-]{1,48}",data["case"]):
        raise ValueError("anonymous case required")
    target_raw,target=read_image(root,data["target"])
    final_raw,final=read_image(root,data["output"],True)
    if target.size!=final.size:
        raise ValueError("native size mismatch")
    face,edit=rect(data["face"],target.size),rect(data["edit"],target.size)
    if not (edit[0]<=face[0]<face[2]<=edit[2] and edit[1]<=face[1]<face[3]<=edit[3]):
        raise ValueError("selected face must be inside edit rectangle")
    if min(face[2]-face[0],face[3]-face[1])<32:
        raise ValueError("selected face too small for audit")
    if not isinstance(data["protected"],list) or len(data["protected"])>8:
        raise ValueError("invalid protected rectangles")
    protected=[rect(v,target.size) for v in data["protected"]]
    if any(overlaps(face,p) for p in protected):
        raise ValueError("ambiguous selected face rectangle")
    refs=data["references"]
    if not isinstance(refs,list) or len(refs)!=25:
        raise ValueError("25 reference images required")
    references=[]
    total=0
    for name in refs:
        raw,img=read_image(root,name)
        img.close()
        total+=len(raw)
        if total>lab.MAX_BODY:
            raise ValueError("reference budget exceeded")
        references.append(raw)
    digests=[hashlib.sha256(v).digest() for v in references]
    if len(set(digests))!=25 or any(hashlib.sha256(v).digest() in digests for v in (target_raw,final_raw)):
        raise ValueError("duplicate or target reference")
    if target_raw==final_raw:
        raise ValueError("output equals input bytes")
    return data["case"],target,final,face,edit,protected,references,final_raw

def engine_stopped():
    # Never interrupt a job; refuse any listener at the known engine port.
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as conn:
        conn.settimeout(1)
        return conn.connect_ex(("127.0.0.1",8765)) != 0

def identity_measure(facefusion_dir, root, references, final, face, protected):
    """Existing local ArcFace backend; selected crop must contain exactly one face."""
    with tempfile.TemporaryDirectory(prefix="retake-audit-",dir=root) as tmp:
        folder=Path(tmp)
        models=worker.load_models(facefusion_dir,precheck=False)
        vectors=[]
        for i,raw in enumerate(references):
            p=folder/("reference-%02d.png"%i)
            with Image.open(io.BytesIO(raw)) as image:
                image.convert("RGB").save(p,"PNG")
            vectors.append(worker.embed_largest_face(models,p,require_single=True))
        identity=worker.analyze_identity_embeddings(vectors)
        centroid=worker.identity_centroid(vectors,identity["outlier_indices"])
        def measure(image,path):
            image.convert("RGB").save(path,"PNG")
            try:
                vector=worker.embed_largest_face(models,path,require_single=True)
                score=float(worker.similarity_to_centroid(vector,centroid))
                return round(score,6) if math.isfinite(score) and -1<=score<=1 else None
            except (RuntimeError,ValueError):
                return None
        # No largest-face substitution on group photos. Full frame score only
        # for a one-face frame whose selected crop also measured successfully.
        selected=measure(final.crop(face),folder/"selected.png")
        full=None
        if selected is not None and not protected:
            full=measure(final,folder/"full.png")
        return {"selected_cosine":selected,"single_face_full_cosine":full,
                "reference_outliers":len(identity["outlier_indices"])}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--private-dir",required=True)
    p.add_argument("--manifest",required=True)
    p.add_argument("--run",action="store_true",help="explicit consent to local inference")
    p.add_argument("--engine-stopped",action="store_true",help="confirm engine is stopped")
    args=p.parse_args(argv)
    try:
        root=lab.private_root(args.private_dir)
        case,target,final,face,edit,protected,refs,raw=load_manifest(root,args.manifest)
        evidence=protection_metrics(target,final,edit,protected)
        report={"case":case,"scope":"exported-png","width":final.width,"height":final.height,**evidence,
                "identity_status":"not-run"}
        if not args.run:
            print(json.dumps(report));return 0
        if not args.engine_stopped or not engine_stopped():
            raise ValueError("stop engine first")
        cfg=json.loads((Path.home()/".retake"/"background-config.json").read_text(encoding="utf-8-sig"))
        folder=Path(cfg["facefusion_dir"]).resolve(strict=True)
        if any(v!="verified" for v in lab.model_integrity(folder).values()):
            raise ValueError("local model integrity failed")
        # Suppress worker stdout/stderr, which may contain paths. Temporary
        # images and all vectors are private, never written into the report.
        with open(os.devnull,"w") as sink,contextlib.redirect_stdout(sink),contextlib.redirect_stderr(sink):
            original_cwd=Path.cwd()
            try:
                os.chdir(folder)
                report.update(identity_measure(folder,root,refs,final,face,protected))
            finally:
                os.chdir(original_cwd)
        report["identity_status"]="measured" if report["selected_cosine"] is not None else "unmeasured"
        report["model"]="arcface_w600k_r50"
        report["repository_revision"]=lab.source_tag(lab.ROOT/"tools"/"facefusion_local_server.py",r'QUALITY_PIPELINE_REVISION = "([^"]+)"')
        private={**report,"output_sha256":hashlib.sha256(raw).hexdigest(),
                 "reference_fingerprint":hashlib.sha256(b"".join(hashlib.sha256(v).digest() for v in refs)).hexdigest()}
        with (root/("final-audit-"+uuid.uuid4().hex+".json")).open("x",encoding="utf-8") as handle:
            json.dump(private,handle,indent=2)
        print(json.dumps(report))
        return 0 if report["identity_status"]=="measured" and evidence["outside_checked"]>0 and evidence["outside_changed"]==0 and evidence["protected_changed"]==0 else 2
    except Exception:
        print("Final audit refused: check private manifest, image sizes, local models and stopped engine.",file=sys.stderr)
        return 2

if __name__=="__main__":
    raise SystemExit(main())
