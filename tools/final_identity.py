"""R91: exact PNG selected-face verification, scoped to an in-memory job.

No arbitrary file paths, no new model, no full-photo largest-face fallback.
The result verifies identity on the selected crop, not all visual quality or
the truth of the browser's full-image protection proof.
"""
import hashlib
import io
import math
from pathlib import Path
import re
from email import policy
from email.parser import BytesParser
import json

MAX_PNG=25*1024*1024
MAX_PIXELS=64_000_000

def parse_request(content_type,body):
    if not content_type.lower().startswith("multipart/form-data;") or len(body)>MAX_PNG+16384:
        raise ValueError("invalid verification request")
    msg=BytesParser(policy=policy.default).parsebytes(("Content-Type: "+content_type+"\r\nMIME-Version: 1.0\r\n\r\n").encode()+body)
    if not msg.is_multipart():raise ValueError("invalid multipart")
    fields={}
    for part in msg.iter_parts():
        name=part.get_param("name",header="content-disposition")
        if part.get_content_disposition()!="form-data" or name not in ("metadata","final") or name in fields:
            raise ValueError("unexpected field")
        fields[name]=part.get_payload(decode=True)
    if set(fields)!={"metadata","final"} or not fields["metadata"] or len(fields["metadata"])>2048:
        raise ValueError("missing verification data")
    meta=json.loads(fields["metadata"])
    if not isinstance(meta,dict) or set(meta)!={"rank","candidateSha256"} or type(meta["rank"]) is not int or not 1<=meta["rank"]<=6 or not isinstance(meta["candidateSha256"],str) or not re.fullmatch(r"[a-f0-9]{64}",meta["candidateSha256"]):
        raise ValueError("invalid candidate")
    if not fields["final"] or len(fields["final"])>MAX_PNG:raise ValueError("invalid PNG size")
    return meta["rank"],meta["candidateSha256"],fields["final"]

def digest(raw):return hashlib.sha256(raw).hexdigest()

def load_png(raw):
    from PIL import Image
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_PNG or not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("invalid PNG")
    with Image.open(io.BytesIO(raw)) as img:
        if img.format!="PNG" or img.width*img.height>MAX_PIXELS or min(img.size)<64 or getattr(img,"n_frames",1)!=1:
            raise ValueError("unsupported PNG")
        return img.convert("RGB")

def crop_selected(image,ctx):
    from PIL import Image
    size=ctx["size"]; b=ctx["bounds"]
    values=[size.get("width"),size.get("height"),*(b.get(k) for k in ("x","y","width","height"))]
    if any(type(v) not in (float,int) or not math.isfinite(v) for v in values):raise ValueError("geometry unmeasured")
    w,h,x,y,bw,bh=values
    if min(w,h,bw,bh)<=0 or min(x,y)<0 or x+bw>w+1 or y+bh>h+1:raise ValueError("invalid geometry")
    sx=image.width/w;sy=image.height/h
    if abs(sx/sy-1)>.015:raise ValueError("aspect mismatch")
    left,top,right,bottom=x*sx,y*sy,(x+bw)*sx,(y+bh)*sy
    if min(right-left,bottom-top)<24:raise ValueError("selected face too small")
    mx=(right-left)*.20;my=(bottom-top)*.20
    box=(max(0,math.floor(left-mx)),max(0,math.floor(top-my)),
         min(image.width,math.ceil(right+mx)),min(image.height,math.ceil(bottom+my)))
    for other in ctx.get("protect",[]):
        ox,oy,ow,oh=(other[k] for k in ("x","y","width","height"))
        if min(box[2],(ox+ow)*sx)>max(box[0],ox*sx) and min(box[3],(oy+oh)*sy)>max(box[1],oy*sy):
            raise ValueError("ambiguous nearby face")
    crop=image.crop(box)
    # Same canonical edge for both stages; do not enlarge the whole photo.
    scale=512/max(crop.size)
    size=(max(1,round(crop.width*scale)),max(1,round(crop.height*scale)))
    expected=[(left-box[0])*size[0]/crop.width,(top-box[1])*size[1]/crop.height,
              (right-box[0])*size[0]/crop.width,(bottom-box[1])*size[1]/crop.height]
    return crop.resize(size,Image.Resampling.LANCZOS),expected

def valid_detection(found,expected):
    try:
        a,b,c,d=map(float,found);x,y,z,w=expected
        if not all(math.isfinite(v) for v in (a,b,c,d)) or c<=a or d<=b:return False
        width,height=z-x,w-y
        return (.60<=(c-a)/width<=1.40 and .60<=(d-b)/height<=1.40
            and abs((a+c-x-z)/2)<=.20*width and abs((b+d-y-w)/2)<=.20*height)
    except (TypeError,ValueError,ZeroDivisionError):return False

def verify(job,rank,candidate_hash,png,scorer,temp):
    ctx=job.get("final_verify")
    rows=job.get("candidates")
    if job.get("status")!="done" or not isinstance(ctx,dict) or not rows or type(rank) is not int or not 1<=rank<=len(rows):
        raise ValueError("job or candidate unavailable")
    candidate=rows[rank-1][0]
    if digest(candidate)!=candidate_hash:raise ValueError("wrong candidate bytes")
    before,eb=crop_selected(load_png(candidate),ctx)
    final,ef=crop_selected(load_png(png),ctx)
    paths=[Path(temp)/"verify-before.png",Path(temp)/"verify-final.png"]
    before.save(paths[0],"PNG");final.save(paths[1],"PNG")
    measured=scorer(ctx["centroid"],paths)
    result={"rank":rank,"candidate_sha256":candidate_hash,"final_sha256":digest(png),"status":"unmeasured",
            "scope":"selected-single-face-png"}
    if not measured or len(measured)!=2 or any(len(v)!=2 for v in measured):return result
    values,boxes=measured
    if any(type(v) not in (int,float) or not math.isfinite(v) or not -1<=v<=1 for v in values):return result
    if not valid_detection(boxes[0],eb) or not valid_detection(boxes[1],ef):return result
    result.update(before=values[0],after=values[1],status="passed" if values[1]>=values[0] else "identity-regressed")
    return result
