"""R86: offline BiSeNet semantic masks for a measured selected face.

Contract: FaceFusion 3.9.2 face_masker.py / choices.py / face_helper.py,
bisenet_resnet_34, 512 RGB ImageNet normalized, 19-class logits.
Only upstream documented class IDs are exposed; no inferred hair/sakal labels.
No downloader, remote requests, image or embedding persistence. CRC checks the
installed asset against its local sidecar (integrity, not publisher authenticity).
"""
from pathlib import Path
import re
import zlib

REGIONS = {"skin": 1, "left-eyebrow": 2, "right-eyebrow": 3,
           "left-eye": 4, "right-eye": 5, "glasses": 6, "nose": 10,
           "mouth": 11, "upper-lip": 12, "lower-lip": 13}
# Normalized FFHQ 5-point geometry from the pinned upstream face_helper.
FFHQ = ((.37691676,.46864664),(.62285697,.46912813),(.50123859,.61331904),
        (.39308822,.72541100),(.61150205,.72490465))
EDGE = 512
MAX_MODEL_BYTES = 512*1024*1024

def checked_model(facefusion_dir):
    model = Path(facefusion_dir)/".assets"/"models"/"bisenet_resnet_34.onnx"
    sidecar = model.with_suffix(".hash")
    try:
        if not model.is_file() or not sidecar.is_file() or not 0 < model.stat().st_size <= MAX_MODEL_BYTES:
            return None
        if sidecar.stat().st_size > 64:
            return None
        expected = sidecar.read_text(encoding="ascii").strip().lower()
        if not re.fullmatch(r"[a-f0-9]{8}",expected):
            return None
        crc=0
        with model.open("rb") as handle:
            for block in iter(lambda:handle.read(1024*1024),b""):
                crc=zlib.crc32(block,crc)
        return model if format(crc,"08x")==expected else None
    except (OSError,UnicodeError):
        return None

def semantic_masks(image, points, session):
    """Real model labels in aligned 512px space, with valid-pixel mask.
    Abstain on small/invalid geometry or unknown model output contract.
    Masks are model estimates, never proof that an accessory is absent.
    """
    import cv2
    import numpy as np
    try:
        marks=np.asarray(points,dtype=np.float32)
        if marks.shape!=(5,2) or not np.isfinite(marks).all() or np.linalg.norm(marks[1]-marks[0])<24:
            return None
        w,h=image.size
        if w<48 or h<48 or not ((marks>=0)&(marks<np.array([w,h]))).all():
            return None
        target=np.asarray(FFHQ,dtype=np.float32)*EDGE
        matrix,_=cv2.estimateAffinePartial2D(marks,target,method=cv2.LMEDS)
        if matrix is None or not np.isfinite(matrix).all():
            return None
        projected=cv2.transform(marks.reshape(1,5,2),matrix)[0]
        if np.linalg.norm(projected-target,axis=1).max()>28:
            return None
        rgb=np.asarray(image.convert("RGB"))
        aligned=cv2.warpAffine(rgb,matrix,(EDGE,EDGE))
        valid=cv2.warpAffine(np.ones((h,w),np.uint8),matrix,(EDGE,EDGE),flags=cv2.INTER_NEAREST)>0
        if valid.mean()<.65:
            return None
        normalized=aligned.astype(np.float32)/255.
        normalized=(normalized-np.array([.485,.456,.406],np.float32))/np.array([.229,.224,.225],np.float32)
        inputs=session.get_inputs()
        if len(inputs)!=1 or inputs[0].name!="input":
            return None
        raw=session.run(None,{"input":np.ascontiguousarray(normalized.transpose(2,0,1)[None])})
        if not raw:
            return None
        logits=np.asarray(raw[0])
        if logits.ndim!=4 or logits.shape[:2]!=(1,19) or not all(1<=x<=EDGE for x in logits.shape[2:]) or not np.isfinite(logits).all():
            return None
        labels=logits[0].argmax(axis=0).astype(np.uint8)
        if labels.shape!=(EDGE,EDGE):
            labels=cv2.resize(labels,(EDGE,EDGE),interpolation=cv2.INTER_NEAREST)
        masks={name:(labels==index)&valid for name,index in REGIONS.items()}
        if masks["skin"].sum()<valid.sum()*.01:
            return None
        return {"valid":valid, "regions":masks, "affine":matrix}
    except Exception:
        return None

def coverage(result):
    if result is None:
        return None
    m=result["regions"]
    return tuple(int(v.sum()) for v in (result["valid"],m["glasses"],m["skin"],m["left-eye"]|m["right-eye"]))

def make_parser(facefusion_dir):
    """One lazy CPU session per job, no GPU residency or download."""
    model=checked_model(facefusion_dir)
    if model is None:
        return None
    try:
        import onnxruntime as ort
        opts=ort.SessionOptions()
        opts.intra_op_num_threads=2
        opts.inter_op_num_threads=1
        session=ort.InferenceSession(str(model),sess_options=opts,providers=["CPUExecutionProvider"])
        return lambda image,points:coverage(semantic_masks(image,points,session))
    except Exception:
        return None

def semantic_header(photo,candidates):
    def fmt(v):
        return "na" if v is None else ",".join(str(x) for x in v)
    return "v1;photo="+fmt(photo)+"".join(f";{i}:{fmt(v)}" for i,v in enumerate(candidates[:6],1))
