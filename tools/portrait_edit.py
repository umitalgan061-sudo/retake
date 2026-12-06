"""One original-target, reference-guided portrait proposal per Ultra job."""
from __future__ import annotations

import base64
import hashlib
import http.client
import io
import json
import math
import os
import secrets

import cv2
import numpy as np
from PIL import Image

try:
    from .managed_flux2 import MODEL as MANAGED_MODEL, managed_portrait_limit
    from .nim_photo_edit import MODELS, MAX_RESPONSE, local_json, managed_request
    from .retake_detail import FACE_OVAL, INNER_MOUTH
except ImportError:
    from managed_flux2 import MODEL as MANAGED_MODEL, managed_portrait_limit
    from nim_photo_edit import MODELS, MAX_RESPONSE, local_json, managed_request
    from retake_detail import FACE_OVAL, INNER_MOUTH

OPENAI_MODEL = "gpt-image-2"
PROMPT = (
    "Edit only the central face in the FIRST photograph. Replace its identity with the one "
    "individual shown in the additional reference portraits. Reproduce the person's eyes, "
    "brows, nose, lips, cheekbones, jaw, chin, moustache and beard as seen in the references. "
    "Seat the jaw and beard naturally against the original neck. Match the first photo's "
    "head size, pose, gaze, expression, light direction, shadows, skin exposure, focus and "
    "camera grain at the original distance. Preserve the subject's actual eye openings, brow "
    "asymmetry, beard density and moustache outline. Use the nearby neck and under-chin shadow "
    "to match the room light; do not import the lighting of a selfie. Keep hair, glasses, occlusions, clothing and "
    "surroundings in their original positions. Return the first photograph with the same "
    "framing and scale. No collage, retouching, artificial pores, text or watermark."
)


def portrait_indices(weights, report, distances, exclude=None):
    """Rank close poses by fit and source quality. Missing poses are reserve sources."""
    outliers = {i for i in report.get("outlier_indices", ()) if type(i) is int}
    medians = report.get("reference_median_similarities") or ()

    def rank(i):
        d = distances[i] if distances and i < len(distances) else None
        known = type(d) in (float, int) and math.isfinite(d) and 0 <= d <= .18
        agreement = medians[i] if i < len(medians) else None
        agreement = agreement if type(agreement) in (float, int) and math.isfinite(agreement) else 0
        # Compare small bands of similar poses before preferring a sharper face.
        # A missing measurement is a better reserve than a known incompatible pose.
        measured = type(d) in (float, int) and math.isfinite(d) and d >= 0
        group = 0 if known else 2 if measured else 1
        return (group, int(d / .015) if measured else 0, -weights[i], -agreement, d if measured else 0, i)
    return sorted((i for i in range(len(weights)) if i != exclude and i not in outliers), key=rank)


def local_portrait_candidates(base, full, local=True):
    """Reuse a single rendered proposal; never accumulate edits or change alpha.

    Partial strengths keep the locally verified structure when the generative
    proposal has useful detail but full replacement loses identity.
    """
    if (base.shape != full.shape or base.dtype != np.uint8 or full.dtype != np.uint8
            or base.ndim != 3 or base.shape[2] != 4):
        raise ValueError("Portre aday boyutu geçersiz.")
    if np.array_equal(base, full):
        return
    strengths = (.35, .65, 1.0) if local else (1.0,)
    previous = None
    for strength in strengths:
        pixels = base.copy()
        pixels[:, :, :3] = cv2.addWeighted(base[:, :, :3], 1-strength, full[:, :, :3], strength, 0)
        # Transparent pixels belong to the original image, including hidden RGB.
        pixels[base[:, :, 3] == 0] = base[base[:, :, 3] == 0]
        if np.array_equal(pixels, base) or (previous is not None and np.array_equal(previous, pixels)):
            continue
        previous = pixels
        yield strength, pixels


def select_portrait_candidate(rows, identity_band=.002):
    """Identity first; choose naturalness only within a narrow verified tie."""
    if not rows:
        return None
    rows = [row for row in rows if row[1] is not None and math.isfinite(row[1])]
    if not rows:
        return None
    peak = max(row[1] for row in rows)
    eligible = [row for row in rows if row[1] >= peak-identity_band]
    return max(eligible, key=lambda row: (
        row[2] if row[2] is not None and math.isfinite(row[2]) else -math.inf,
        row[1], -row[3]))


def openai_available():
    return bool(os.environ.get("RETAKE_OPENAI_API_KEY", "").strip())


def openai_edit(images):
    """Fixed destination and exactly one POST, including after an ambiguous timeout."""
    key = os.environ.get("RETAKE_OPENAI_API_KEY", "").strip()
    if not key:
        raise ValueError("OpenAI API anahtarı tanımlı değil.")
    boundary = secrets.token_hex(24)
    parts = []
    for name, value in (("model", OPENAI_MODEL), ("prompt", PROMPT), ("size", "1024x1024"),
                        ("quality", "high"), ("output_format", "png"), ("n", "1")):
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    for i, raw in enumerate(images):
        parts.extend((f'--{boundary}\r\nContent-Disposition: form-data; name="image[]"; filename="crop-{i}.png"\r\nContent-Type: image/png\r\n\r\n'.encode(), raw, b"\r\n"))
    parts.append(f"--{boundary}--\r\n".encode())
    conn = http.client.HTTPSConnection("api.openai.com", timeout=240)
    try:
        conn.request("POST", "/v1/images/edits", b"".join(parts), {
            "Content-Type": f"multipart/form-data; boundary={boundary}", "Authorization": f"Bearer {key}"})
        resp = conn.getresponse()
        if resp.status != 200:
            raise RuntimeError(f"OpenAI HTTP {resp.status}")
        raw = resp.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise ValueError("Düzenleme yanıtı çok büyük.")
        return json.loads(raw)
    finally:
        conn.close()


def local_edit(model, port, images):
    request = managed_request if port == 0 else local_json
    if not request(port, "/v1/health/ready", timeout=3):
        raise RuntimeError("Yerel düzenleyici hazır değil.")
    payload = {"model": model, "prompt": PROMPT, "n": 1, "response_format": "b64_json",
               "image": ["data:image/png;base64," + base64.b64encode(raw).decode() for raw in images]}
    return request(port, "/v1/images/edits", payload, timeout=360)


def square_crop(image, bounds):
    """Square local context, in native coordinates, including a face near an image edge."""
    h, w = image.shape[:2]
    x, y, fw, fh = (bounds[k] for k in ("x", "y", "width", "height"))
    side = min(math.ceil(max(fw, fh) * 1.65), max(w, h))
    left = round(x + fw / 2 - side / 2)
    top = round(y + fh / 2 - side / 2)
    x0, y0 = max(0, left), max(0, top)
    x1, y1 = min(w, left + side), min(h, top + side)
    roi = image[y0:y1, x0:x1]
    square = cv2.copyMakeBorder(roi, y0-top, top+side-y1, x0-left, left+side-x1, cv2.BORDER_REPLICATE)
    return square, (left, top, side)


def png_bytes(image):
    ok, buf = cv2.imencode(".png", image)
    if not ok:
        raise ValueError("Portre kırpımı kodlanamadı.")
    return buf.tobytes()


def decode_proposal(response):
    rows = response.get("data") if isinstance(response, dict) else None
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise ValueError("Düzenleyici tek kare döndürmeli.")
    data = rows[0].get("b64_json")
    if not isinstance(data, str) or len(data) > MAX_RESPONSE:
        raise ValueError("Düzenleme yanıtı geçersiz.")
    raw = base64.b64decode(data, validate=True)
    with Image.open(io.BytesIO(raw)) as im:
        if im.format not in ("PNG", "JPEG", "WEBP") or im.width != im.height or not 64 <= im.width <= 2048:
            raise ValueError("Düzenlenen kırpım boyutu geçersiz.")
        return cv2.cvtColor(np.asarray(im.convert("RGB")), cv2.COLOR_RGB2BGR)


def match_scene_cast(patch, original, oval):
    """Remove a consistent editor color cast measured on nearby unedited scenery."""
    radius = max(2, round(min(oval.shape) * .04))
    ring = cv2.dilate(oval, cv2.getStructuringElement(cv2.MORPH_ELLIPSE,
                       (2*radius+1, 2*radius+1))) > oval
    if np.count_nonzero(ring) < 32:
        return patch
    delta = original[ring].astype(np.int16) - patch[ring].astype(np.int16)
    shift = np.median(delta, axis=0)
    # A moved background or changed hair is not illumination evidence.
    if np.mean(np.max(np.abs(delta - shift), axis=1) <= 8) < .70:
        return patch
    return np.clip(patch.astype(np.int16) + np.clip(np.rint(shift), -18, 18),
                   0, 255).astype(np.uint8)


def align_proposal(base, patch, points):
    """Correct a common small translation, without warping the person's proportions."""
    gray = cv2.cvtColor(base, cv2.COLOR_BGR2GRAY)
    edited = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    eye_span = float(np.linalg.norm(points[33] - points[263]))
    if eye_span < 8:
        return None
    h, w = gray.shape
    # Include context on either side of the lips so a moustache edge alone
    # cannot masquerade as a displaced mouth.
    radius = max(3, round(.20 * eye_span))

    def locate(image, a, b, search):
        cx, cy = np.rint((points[a] + points[b]) / 2).astype(int)
        x, y = cx-radius, cy-radius
        if x < search or y < search or cx+radius+search >= w or cy+radius+search >= h:
            return None
        template = gray[y:cy+radius+1, x:cx+radius+1]
        if template.std() < 3:
            return None
        region = image[y-search:cy+radius+search+1, x-search:cx+radius+search+1]
        corr = cv2.matchTemplate(region, template, cv2.TM_CCOEFF_NORMED)
        _, peak, _, offset = cv2.minMaxLoc(corr)
        return peak, np.array(offset) - search

    eyes = ((33, 133), (263, 362))
    def consistent(image):
        matched = 0
        eye_matched = 0
        for a, b in (*eyes, (1, 4), (61, 291)):
            match = locate(image, a, b, max(3, round(.14 * eye_span)))
            if match is None or match[0] < .45:
                continue
            if np.linalg.norm(match[1]) > max(2, eye_span*.085):
                return False
            matched += 1
            if (a, b) in eyes:
                eye_matched += 1
        # Nose and mouth alone cannot establish gaze or eye placement.
        return matched >= 2 and eye_matched >= 1

    if consistent(edited):
        return patch
    # A model may move the entire face within an otherwise square output.
    # Require both eyes to agree independently before moving any pixels.
    wide = max(4, round(.40 * eye_span))
    offsets = [locate(edited, a, b, wide) for a, b in eyes]
    if any(match is None or match[0] < .78 for match in offsets):
        return None
    first, second = (match[1] for match in offsets)
    delta = (first + second) / 2
    if np.linalg.norm(first-second) > .14*eye_span or not 2 <= np.linalg.norm(delta) <= wide:
        return None
    transform = np.float32([[1, 0, -delta[0]], [0, 1, -delta[1]]])
    aligned = cv2.warpAffine(patch, transform, (w, h), borderMode=cv2.BORDER_REPLICATE)
    return aligned if consistent(cv2.cvtColor(aligned, cv2.COLOR_BGR2GRAY)) else None


class PortraitEdit:
    def __init__(self, provider, limit, edit):
        self.provider, self.limit, self.edit = provider, limit, edit
        self.status = "not-attempted"
        self.count = 0
        self.proposal = None
        self.window = None

    @classmethod
    def for_job(cls, metadata, editors):
        if metadata.get("selfTest") is True:
            return None
        if metadata.get("openaiPortrait") is True and openai_available():
            return cls("OpenAI", 4, openai_edit)
        for model, port in (editors or {}).items():
            if MODELS.get(model, 0) >= 3:
                # Existing installations keep their proven two-input-reference
                # workload until the updated four-reference CUDA probe passes.
                limit = managed_portrait_limit() if model == MANAGED_MODEL and port == 0 else min(4, MODELS[model] - 1)
                return cls(model, limit, lambda images: local_edit(model, port, images))
        return None

    def prepare(self, target, refs, bounds):
        if self.status != "not-attempted":
            return
        self.status = "unavailable"
        if len(refs) < 2:
            return
        # Mark attempted before calling. A network failure must never resubmit a paid edit.
        self.status = "editor-error"
        crop, self.window = square_crop(target, bounds)
        # Do not invent extra pixels for distant faces. Native larger crops
        # can use the existing local worker's 768px capacity.
        size = 1024 if self.provider == "OpenAI" else (768 if crop.shape[0] > 512 else 512)
        crop = cv2.resize(crop, (size, size), interpolation=cv2.INTER_AREA if len(crop) >= size else cv2.INTER_CUBIC)
        images = [png_bytes(crop)]
        seen = set()
        for path in refs:
            if len(seen) == self.limit:
                break
            image = cv2.imread(str(path))
            if image is None:
                # A damaged optional crop must not prevent use of the other
                # verified reference photos. The 25-photo verifier is unchanged.
                continue
            encoded = png_bytes(image)
            digest = hashlib.sha256(encoded).digest()
            if digest not in seen:
                images.append(encoded)
                seen.add(digest)
        if len(seen) < 2:
            self.status = "unavailable"
            return
        self.count = len(seen)
        self.proposal = decode_proposal(self.edit(images))
        self.status = "quality-rejected"

    def composite(self, base, landmarks, original=None, native_scale=1.0):
        """Map only the facial oval back into the existing authorized edit extent."""
        left, top, side = self.window
        h, w = base.shape[:2]
        x, y = max(0, left), max(0, top)
        x1, y1 = min(w, left+side), min(h, top+side)
        fitted = cv2.resize(self.proposal, (side, side), interpolation=cv2.INTER_AREA if len(self.proposal) >= side else cv2.INTER_CUBIC)
        # The browser may enlarge a distant face for FaceFusion. Remove invented
        # high frequencies at the photograph's own sampling rate before scoring.
        if 0 < native_scale < 1:
            native_edge = max(1, round(side * native_scale))
            native = cv2.resize(fitted, (native_edge, native_edge), interpolation=cv2.INTER_AREA)
            fitted = cv2.resize(native, (side, side), interpolation=cv2.INTER_LINEAR)
        patch = fitted[y-top:y1-top, x-left:x1-left]
        points = np.asarray(landmarks) - [x, y]
        region = base[y:y1, x:x1]
        # The editor was given the original pose. A verified FaceFusion baseline
        # may already have changed eye or mouth geometry.
        scene = original[y:y1, x:x1] if original is not None else region[:, :, :3]
        patch = align_proposal(scene, patch, points)
        if patch is None:
            return base
        oval = np.rint(points[FACE_OVAL]).astype(np.int32)
        mask = np.zeros(patch.shape[:2], np.uint8)
        cv2.fillPoly(mask, [oval], 1)
        if original is not None:
            patch = match_scene_cast(patch, scene, mask)
        # Keep visible teeth and the inside of an open mouth in the verified pose.
        if np.linalg.norm(points[13]-points[14]) > .12 * np.linalg.norm(points[61]-points[291]):
            cv2.fillPoly(mask, [np.rint(points[INNER_MOUTH]).astype(np.int32)], 0)
        mask[region[:, :, 3] == 0] = 0
        # Feather inwards, including around protected holes (e.g. glasses).
        dist = cv2.distanceTransform(np.pad(mask, 1), cv2.DIST_L2, 5)[1:-1, 1:-1]
        blend = np.minimum(dist / max(2, side * .025), 1)[:, :, None]
        out = base.copy()
        out[y:y1, x:x1, :3] = np.rint(region[:, :, :3] * (1-blend) + patch * blend).astype(np.uint8)
        return out
