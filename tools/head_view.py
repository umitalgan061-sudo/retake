"""Separate local FLUX route for manually selected head views, without ArcFace."""
from __future__ import annotations
import base64
import io
from PIL import Image
try:
    from .nim_photo_edit import local_json, managed_request
    from .portrait_edit import decode_proposal, png_bytes
except ImportError:
    from nim_photo_edit import local_json, managed_request
    from portrait_edit import decode_proposal, png_bytes

MODEL = "retake-local/flux2-klein-4b"
MAX_BODY = 8 * 1024 * 1024
PROMPT = ("Edit the head in the FIRST photograph using the head appearance from the SECOND reference. "
          "Match the first image's existing head orientation and silhouette, scale, camera focus, lighting and shadows. "
          "If the first photo shows the back of a head, preserve that view: do not add a face. "
          "Reproduce visible hair, ears, skin or nape only as supported by the matching reference. "
          "Keep the surroundings, clothing and occlusions in the first image. No collage or text.")

def validate_head_request(payload):
    if not isinstance(payload, dict) or set(payload) != {"images"}:
        raise ValueError("Geçersiz kafa isteği.")
    images = payload["images"]
    if not isinstance(images, list) or len(images) != 2:
        raise ValueError("İki kafa kırpımı gerekli.")
    for value in images:
        prefix = "data:image/png;base64,"
        if not isinstance(value, str) or not value.startswith(prefix) or len(value) > MAX_BODY // 2:
            raise ValueError("Kafa kırpımı geçersiz.")
        raw = base64.b64decode(value[len(prefix):], validate=True)
        with Image.open(io.BytesIO(raw)) as im:
            if im.format != "PNG" or im.size != (512,512):
                raise ValueError("Kafa kırpımı 512x512 PNG olmalı.")
            im.verify()
    return images

def angular_identity_ok(score, photo_level):
    """Only a measured source close to the existing identity bank qualifies."""
    import math
    return (type(score) in (float,int) and math.isfinite(score)
            and type(photo_level) in (float,int) and math.isfinite(photo_level)
            and -1 <= score <= 1 and 0 < photo_level <= 1
            and score >= max(.55, photo_level-.08))

def generate_head_view(payload, editors):
    images = validate_head_request(payload)
    if MODEL not in (editors or {}):
        raise RuntimeError("Yerel FLUX.2 Klein kurulu veya yapılandırılmış değil.")
    port = editors[MODEL]
    request = managed_request if port == 0 else local_json
    if not request(port,"/v1/health/ready",timeout=3):
        raise RuntimeError("Yerel FLUX hazır değil.")
    result = request(port,"/v1/images/edits",{"model":MODEL,"prompt":PROMPT,"image":images,"n":1,"response_format":"b64_json"},timeout=360)
    pixels = decode_proposal(result)
    if pixels.shape[:2] != (512,512):
        raise ValueError("Yerel model beklenen kırpımı döndürmedi.")
    return png_bytes(pixels)
