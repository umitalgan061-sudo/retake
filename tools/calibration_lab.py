"""Local-only, explicitly armed calibration runner. No downloads or remote URLs.

Normal invocation is read-only preflight. --run requires a paired loopback
engine explicitly started with RETAKE_LOCAL_CALIBRATION=1. Each experiment
uses identical source bytes and seed schedule within a matched pair.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.request
import urllib.error
import uuid
import zlib

VARIANTS = {"baseline", "tone", "semantic", "eyewear", "grain"}
PROFILES = {"quick": ("tone", 1), "standard": ("tone", 3), "eyewear": ("eyewear", 3),
            "semantic": ("semantic", 3), "grain": ("grain", 3)}
ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "http://127.0.0.1:4173"
ENGINE = "http://127.0.0.1:8765"
MAX_FILE = 25*1024*1024
MAX_BODY = 180*1024*1024
REQUIRED_MODELS = ("yoloface_8n", "arcface_w600k_r50")

def valid_variant(value):
    return isinstance(value,str) and value in VARIANTS

def model_integrity(folder, semantic=False):
    """FaceFusion local CRC sidecar integrity, not publisher authenticity."""
    names = REQUIRED_MODELS + (("bisenet_resnet_34",) if semantic else ())
    result = {}
    for name in names:
        asset=Path(folder)/".assets"/"models"/(name+".onnx")
        side=asset.with_suffix(".hash")
        status="missing"
        try:
            if asset.is_file() and side.is_file():
                status="invalid"
                if 0 < asset.stat().st_size <= 1024**3 and side.stat().st_size <=64:
                    expected=side.read_text(encoding="ascii").strip().lower()
                    crc=0
                    with asset.open("rb") as handle:
                        for block in iter(lambda:handle.read(1024*1024),b""):
                            crc=zlib.crc32(block,crc)
                    if re.fullmatch(r"[0-9a-f]{8}",expected) and format(crc,"08x")==expected:
                        status="verified"
        except (OSError,UnicodeError):
            status="invalid"
        result[name]=status
    return result

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def local_request(path, token, body=None, content_type=None):
    if not re.fullmatch(r"/health|/api/generate|/api/jobs/[A-Za-z0-9_-]{8,128}(?:/result)?",path):
        raise ValueError("invalid local endpoint")
    headers={"Origin":ORIGIN,"X-Retake-Token":token}
    if content_type: headers["Content-Type"]=content_type
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    req=urllib.request.Request(ENGINE+path,data=body,headers=headers)
    with opener.open(req,timeout=60) as response:
        limit=64*1024*1024 if path.endswith("/result") else 1024*1024
        raw=response.read(limit+1)
        if len(raw)>limit: raise ValueError("oversized response")
        return response.status,dict(response.headers),raw

def source_tag(path,pattern):
    try:
        match=re.search(pattern,path.read_text(encoding="utf-8"))
        return match.group(1) if match else None
    except OSError: return None

def read_token():
    return (Path.home()/".retake"/"pairing-token").read_text(encoding="utf-8-sig").strip()

def health(token, request=local_request):
    status,_,raw=request("/health",token)
    if status!=200: raise ValueError("health unavailable")
    value=json.loads(raw)
    if not isinstance(value,dict): raise ValueError("health invalid")
    return value

def preflight(token, request=local_request):
    revision=source_tag(ROOT/"tools"/"facefusion_local_server.py",r'QUALITY_PIPELINE_REVISION = "([^"]+)"')
    shell=source_tag(ROOT/"sw.js",r'(retake-shell-v\d+)')
    report={"python":sys.version.split()[0],"cpu_threads":os.cpu_count(),"repository_revision":revision,
            "repository_shell":shell,"engine_revision":None,"ready":False,"models":{},"gpu":None}
    try:
        cfg=json.loads((Path.home()/".retake"/"background-config.json").read_text(encoding="utf-8-sig"))
        folder=Path(cfg["facefusion_dir"])
        report["models"]=model_integrity(folder,True)
        report["installed_onnx_count"]=sum(p.is_file() for p in (folder/".assets"/"models").glob("*.onnx"))
    except (OSError,KeyError,ValueError,TypeError): pass
    try:
        out=subprocess.run(["nvidia-smi","--query-gpu=memory.total,memory.used,utilization.gpu",
             "--format=csv,noheader,nounits"],capture_output=True,text=True,timeout=15,check=True)
        report["gpu"]=[list(map(int,row.split(","))) for row in out.stdout.strip().splitlines()]
    except (OSError,ValueError,subprocess.SubprocessError): pass
    try:
        import psutil
        report["ram_bytes"]=int(psutil.virtual_memory().total)
    except (ImportError,OSError): report["ram_bytes"]=None
    try:
        h=health(token,request)
        actual=h.get("quality_revision")
        report["engine_revision"]=actual if isinstance(actual,str) and re.fullmatch(r"portrait-quality-\d{8}-r\d+",actual) else None
        report["cuda"]=h.get("cuda") is True
        report["armed"]=h.get("local_calibration") is True
        report["ready"]=bool(token and revision and actual==revision and h.get("ok") is True and h.get("paired") is True
           and h.get("busy") is False and h.get("cuda") is True and h.get("managed_flux2") is True and report["armed"])
    except (OSError,ValueError,urllib.error.URLError): pass
    return report

def private_root(value):
    path=Path(value).resolve(strict=True)
    if not path.is_dir() or path==ROOT or ROOT in path.parents or path in ROOT.parents:
        raise ValueError("private directory must be outside repository")
    # Refuse other git worktrees too.
    if any((p/".git").exists() for p in (path,*path.parents)):
        raise ValueError("private directory cannot be in git")
    return path

def private_file(root, name):
    if not isinstance(name,str) or Path(name).is_absolute(): raise ValueError("relative private file required")
    p=(root/name).resolve(strict=True)
    if root not in p.parents or not p.is_file() or not 0<p.stat().st_size<=MAX_FILE:
        raise ValueError("invalid private file")
    return p

def load_case(root, filename):
    manifest=private_file(root,filename)
    if manifest.stat().st_size>65536: raise ValueError("manifest too large")
    data=json.loads(manifest.read_text(encoding="utf-8-sig"))
    if not isinstance(data,dict) or set(data)-{"case","target","references","generative_references","faceBounds","protectFaces","instruction"}:
        raise ValueError("invalid case schema")
    if not re.fullmatch(r"[a-z0-9-]{1,48}",data.get("case","")): raise ValueError("use anonymous case ID")
    refs=data["references"]; heads=data["generative_references"]
    if not isinstance(refs,list) or len(refs)!=25 or not isinstance(heads,list) or not 2<=len(heads)<=8:
        raise ValueError("25 identity crops and 2-8 generation references required")
    from PIL import Image
    files=[]
    total_bytes=0
    for kind,names in (("target",[data["target"]]),("reference",refs),("generative_reference",heads)):
        for name in names:
            path=private_file(root,name)
            total_bytes+=path.stat().st_size
            if total_bytes>MAX_BODY-65536: raise ValueError("case exceeds request budget")
            raw=path.read_bytes()
            if len(raw)>MAX_FILE: raise ValueError("file changed during read")
            import io
            with Image.open(io.BytesIO(raw)) as img:
                if img.format not in ("PNG","JPEG") or img.width*img.height>16_000_000 or min(img.size)<32:
                    raise ValueError("unsupported image")
                if img.getexif().get(274,1)!=1: raise ValueError("normalize EXIF orientation first")
                size=img.size
                mime="image/png" if img.format=="PNG" else "image/jpeg"
            # Pillow PNG getexif() can load the stream. Verify a fresh reader.
            with Image.open(io.BytesIO(raw)) as img:
                img.verify()
            files.append((kind,mime,raw))
            if kind=="target": target_size={"width":size[0],"height":size[1]}
    if len({hashlib.sha256(x[2]).digest() for x in files if x[0]=="reference"})!=25:
        raise ValueError("duplicate identity reference bytes")
    if any(files[0][2]==x[2] for x in files[1:]):
        raise ValueError("target must not be a reference")
    bounds=data["faceBounds"]
    if not isinstance(bounds,dict) or set(bounds)!={"x","y","width","height"} or any(type(v) not in (int,float) or not math.isfinite(v) for v in bounds.values()):
        raise ValueError("invalid selected face")
    if min(bounds["x"],bounds["y"])<0 or min(bounds["width"],bounds["height"])<4 or bounds["x"]+bounds["width"]>size_value(target_size,"width") or bounds["y"]+bounds["height"]>size_value(target_size,"height"):
        raise ValueError("selected face outside target")
    protect=data.get("protectFaces")
    if not isinstance(protect,list) or len(protect)>8:
        raise ValueError("explicit protected face list required")
    for box in protect:
        if not isinstance(box,dict) or set(box)!=set(bounds) or any(type(v) not in (int,float) or not math.isfinite(v) for v in box.values()):
            raise ValueError("invalid protected face")
        if min(box["x"],box["y"])<0 or min(box["width"],box["height"])<4 or box["x"]+box["width"]>target_size["width"] or box["y"]+box["height"]>target_size["height"]:
            raise ValueError("protected face outside target")
    instruction=data.get("instruction","")
    if not isinstance(instruction,str) or len(instruction)>300: raise ValueError("invalid instruction")
    meta={"consent":True,"provider":"local","candidates":2,"imageSize":"1K","faceBounds":bounds,
          "protectFaces":protect,"targetSize":target_size,"instruction":instruction}
    return data["case"],files,meta

def size_value(size,key):
    return size[key]

def multipart(files,metadata):
    boundary="retake-"+uuid.uuid4().hex
    parts=[]
    def part(name,raw,extra=""):
        parts.extend([("--"+boundary+"\r\nContent-Disposition: form-data; name=\""+name+"\""+extra+"\r\n\r\n").encode(),raw,b"\r\n"])
    part("metadata",json.dumps(metadata).encode())
    for i,(kind,mime,raw) in enumerate(files):
        extension="png" if mime=="image/png" else "jpg"
        part(kind,raw,f'; filename="input-{i}.{extension}"\r\nContent-Type: {mime}')
    parts.append(("--"+boundary+"--\r\n").encode())
    if sum(map(len,parts))>MAX_BODY: raise ValueError("request too large")
    return b"".join(parts),"multipart/form-data; boundary="+boundary

def matched_schedule(variant,repeats):
    if variant not in VARIANTS-{"baseline"} or type(repeats) is not int or not 1<=repeats<=3:
        raise ValueError("invalid experiment")
    # Alternate order to reduce warmup bias. Same attempt => same seeds.
    return [(i,v) for i in range(repeats) for v in (("baseline",variant) if i%2==0 else (variant,"baseline"))]

def numeric_header(headers,name,lo,hi):
    try:
        value=float(headers.get(name,""))
        return value if math.isfinite(value) and lo<=value<=hi else None
    except (TypeError,ValueError): return None

def run_job(token,files,meta,variant,attempt,revision,request=local_request,clock=time.monotonic,sleep=time.sleep):
    start=clock()
    body,ctype=multipart(files,{**meta,"attempt":attempt,"calibrationVariant":variant})
    status,_,raw=request("/api/generate",token,body,ctype)
    if status!=202: raise ValueError("job not accepted")
    accepted=json.loads(raw); jid=accepted.get("job_id","")
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,128}",jid) or accepted.get("generative") is not True:
        raise ValueError("invalid job receipt")
    path="/api/jobs/"+jid
    while clock()-start<1800:
        status,_,raw=request(path,token)
        if status!=200: raise ValueError("job status unavailable")
        state=json.loads(raw).get("status")
        if state=="error": return {"status":"engine-error","seconds":round(clock()-start,2)}
        if state=="done": break
        if state not in ("queued","running"): raise ValueError("invalid job state")
        sleep(3)
    else: raise TimeoutError("job may still be running; do not restart automatically")
    status,headers,png=request(path+"/result",token)
    h={k.lower():v for k,v in headers.items()}
    if status!=200 or not png.startswith(b"\x89PNG\r\n\x1a\n") or h.get("x-retake-quality-revision")!=revision or h.get("x-retake-calibration-variant")!=variant:
        raise ValueError("result provenance mismatch")
    # A signature alone is not evidence of a complete, decodable image.
    width,height,model=validate_result_png(png,h,attempt)
    # No image, filename, job ID or biometric vector in numeric report.
    cosine=numeric_header(h,"x-retake-similarity",-1,1)
    return {"status":"measured" if cosine is not None else "identity-unmeasured","seconds":round(clock()-start,2),
        "cosine":cosine,
        "semantic_glasses_fraction":semantic_glasses_fraction(h.get("x-retake-redraw-semantic")),
        "photo_level":numeric_header(h,"x-retake-identity-photo-level",-1,1),
        "grain_repair":safe_status(h.get("x-retake-redraw-grain-repair")),
        "grain_gain":grain_gain(h.get("x-retake-redraw-grain-gain")),
        "tone_repair":safe_status(h.get("x-retake-redraw-tone-repair")),
        "eyewear_repair":safe_status(h.get("x-retake-redraw-eyewear-repair")),
        "engine_scope":"motor-only","png_width":width,"png_height":height,
        "model":model,"outside_evidence":outside_evidence(h.get("x-retake-redraw-outside"))}

def validate_result_png(raw,headers,attempt):
    """Validate the actual motor PNG and bind it to the local redraw receipt.

    The motor can resize and JPEG-normalize its scene. This is not proof
    of native browser delivery or equality against the original file.
    """
    import io
    from PIL import Image
    if headers.get("x-retake-generative-provider")!="local" or headers.get("x-retake-generative-attempt")!=str(attempt):
        raise ValueError("result provider or attempt mismatch")
    model=headers.get("x-retake-generative-model","")
    if not isinstance(model,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,127}",model):
        raise ValueError("missing or invalid model receipt")
    box=re.fullmatch(r"v1;scene=(\d{1,5})x(\d{1,5});box=(\d{1,5}),(\d{1,5}),(\d{1,5}),(\d{1,5});mask=ellipse",
                     headers.get("x-retake-redraw-box",""))
    if box is None: raise ValueError("missing redraw geometry")
    width,height,left,top,right,bottom=map(int,box.groups())
    if not (0<width*height<=16_000_000 and 0<=left<right<=width and 0<=top<bottom<=height):
        raise ValueError("invalid redraw geometry")
    try:
        with Image.open(io.BytesIO(raw)) as image:
            if image.format!="PNG" or image.size!=(width,height) or getattr(image,"n_frames",1)!=1:
                raise ValueError("PNG format or scene size mismatch")
            image.verify()
        with Image.open(io.BytesIO(raw)) as image:
            image.load()
    except (OSError,SyntaxError,Image.DecompressionBombError) as error:
        raise ValueError("invalid PNG payload") from error
    return width,height,model

def outside_evidence(value):
    # Motor-reported candidate aggregate, NOT an independent native PNG check.
    match=re.fullmatch(r"v1;candidates=([1-6]);changed=(\d{1,9});max=(\d{1,3})",str(value or ""))
    if not match: return "unmeasured"
    _,changed,maximum=map(int,match.groups())
    if maximum>255 or (changed==0)!=(maximum==0): return "unmeasured"
    return "unchanged" if changed==0 else "changed"

def paired_delta(first,second):
    """Compare only matched, measured motor results; never select a winner."""
    rows={first.get("variant"):first,second.get("variant"):second}
    base=rows.get("baseline")
    variant=next((v for k,v in rows.items() if k!="baseline"),None)
    keys=("case","attempt","revision","seeds","model","png_width","png_height","engine_scope")
    if not base or not variant or any(base.get(k) is None or base.get(k)!=variant.get(k) for k in keys):
        raise ValueError("unmatched experiment receipts")
    if base.get("status")!="measured" or variant.get("status")!="measured":
        raise ValueError("unmeasured pair")
    def delta(key):
        a,b=base.get(key),variant.get(key)
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in (a,b)): return None
        return round(b-a,6)
    return {"variant":variant["variant"],"attempt":base["attempt"],"cosine_delta":delta("cosine"),
            "seconds_delta":delta("seconds"),"grain_repair_gain":[base.get("grain_gain"),variant.get("grain_gain")],
            "grain_repair_status":[base.get("grain_repair"),variant.get("grain_repair")],"semantic_glasses_fraction_delta":delta("semantic_glasses_fraction"),
            "outside_evidence":[base.get("outside_evidence"),variant.get("outside_evidence")],
            "scope":"motor-only","decision":"none"}

def semantic_glasses_fraction(value):
    rows=str(value or "").split(";")
    found=[row[2:] for row in rows[1:] if row.startswith("1:")]
    if rows[0]!="v1" or len(found)!=1 or not re.fullmatch(r"\d{1,6},\d{1,6},\d{1,6},\d{1,6}",found[0]):
        return None
    total,glasses,skin,eyes=map(int,found[0].split(","))
    return glasses/total if 0<total<=262144 and glasses+skin+eyes<=total else None

def grain_gain(value):
    match=re.fullmatch(r"v1;before=(\d{1,3}\.\d);after=(\d{1,3}\.\d)",str(value or ""))
    if not match: return None
    before,after=map(float,match.groups())
    return round(after-before,1) if 0<=before<after<=100 else None

def safe_status(value):
    match=re.fullmatch(r"v1;status=([a-z-]{1,24})",str(value or ""))
    return match.group(1) if match else None

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile",choices=sorted(PROFILES),default="quick")
    p.add_argument("--private-dir")
    p.add_argument("--case")
    p.add_argument("--run",action="store_true")
    args=p.parse_args(argv)
    try: token=read_token()
    except OSError: token=""
    report=preflight(token)
    variant,repeats=PROFILES[args.profile]
    report["plan"]=[{"attempt":i,"variant":v} for i,v in matched_schedule(variant,repeats)]
    print(json.dumps(report,ensure_ascii=True,indent=2))
    if not args.run: return 0
    try:
        if not report["ready"] or not args.private_dir or not args.case:
            raise ValueError("preflight or private case missing")
        needed=REQUIRED_MODELS+(("bisenet_resnet_34",) if variant in ("semantic","eyewear") else ())
        if any(report["models"].get(k)!="verified" for k in needed):
            raise ValueError("required local model integrity not verified")
        root=private_root(args.private_dir);case,files,meta=load_case(root,args.case)
        if variant=="eyewear": meta["eyewearRemove"]=True
        # The private JSONL alone binds all input bytes and settings. The
        # digest is not printed or submitted to the engine.
        digest=hashlib.sha256(json.dumps(meta,sort_keys=True).encode())
        for kind,mime,raw in files:
            digest.update(kind.encode()+b"\0"+mime.encode()+b"\0"+hashlib.sha256(raw).digest())
        input_fingerprint=digest.hexdigest()
        # Exclusive new report, never overwrite a user file.
        output=root/("calibration-"+uuid.uuid4().hex+".jsonl")
        with output.open("x",encoding="utf-8") as handle:
            previous=None
            for attempt,mode in matched_schedule(variant,repeats):
                row={"case":case,"attempt":attempt,"variant":mode,"revision":report["engine_revision"],
                     "seeds":[1009+7919*(attempt*6+i) for i in range(2)]}
                try: row.update(run_job(token,files,meta,mode,attempt,report["engine_revision"]))
                except Exception:
                    row["status"]="transport-or-validation-error"
                    handle.write(json.dumps({**row,"input_fingerprint":input_fingerprint})+"\n");handle.flush()
                    print(json.dumps(row));return 2
                handle.write(json.dumps({**row,"input_fingerprint":input_fingerprint})+"\n");handle.flush()
                print(json.dumps(row))
                if row["status"]!="measured": return 2
                if previous is None:
                    previous=row
                else:
                    try: comparison=paired_delta(previous,row)
                    except ValueError:
                        handle.write(json.dumps({"record":"pair","status":"unmatched","input_fingerprint":input_fingerprint})+"\n")
                        return 2
                    handle.write(json.dumps({"record":"pair",**comparison,"input_fingerprint":input_fingerprint})+"\n")
                    handle.flush()
                    print(json.dumps({"record":"pair",**comparison}))
                    previous=None
        return 0
    except Exception:
        print("Calibration refused: check local pairing, models, private manifest and explicit engine enablement.",file=sys.stderr)
        return 2

if __name__=="__main__":
    raise SystemExit(main())
