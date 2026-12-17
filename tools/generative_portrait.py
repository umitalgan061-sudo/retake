"""R41: regenerate the whole person with a multi-reference image model, then
let Retake's ArcFace verifier choose.

Why: face swapping replaces only the inner face of the target photo with a
128-256 px identity model. Head shape, hairline, ears, neck, light and skin
stay the target's, so many results look pasted. Multi-reference image models
(Gemini "Nano Banana", OpenAI GPT Image) re-render the person as a whole and
keep the scene coherent; a production Gemini 3.1 output already measured
ArcFace 0.8809 against this person's 25 references (photo level 0.8925).
Retake adds what those models lack: several candidates, each measured
against the 25-photo identity, and the closest one delivered.

Data rule: only after the person's per-job consent, the scene photo (at most
2048 px) and at most 8 reference photos (at most 1536 px) go to the chosen
provider over HTTPS, once per candidate. Keys come from this computer's
environment or the git-ignored .env of the Retake folder, never from the
browser, and never appear in logs, headers or errors.

Costs are the provider's (no free tier for these image models on the Gemini
API as of 2026-12); the engine reports an estimate, not a bill.
"""
from __future__ import annotations

import base64
import http.client
import io
import json
import math
import os
import re
import secrets
import socket
import ssl
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping

# R42: "local" = FLUX.2 klein 4B already installed on this computer: free,
# nothing leaves the PC. It redraws the head region (hair, ears, face, neck)
# and the result is composited back into the untouched photo.
PROVIDERS = ("local", "gemini", "openai")
LOCAL_MODEL = "flux2-klein-4b"
LOCAL_REGION_EDGE = 1024
GEMINI_HOST = "generativelanguage.googleapis.com"
GEMINI_DEFAULT_MODEL = "gemini-3.1-flash-image"
OPENAI_HOST = "api.openai.com"
OPENAI_DEFAULT_MODEL = "gpt-image-2"
MODEL_PATTERN = re.compile(r"^[a-z0-9][a-z0-9.-]{2,63}$")
IMAGE_SIZES = ("1K", "2K")
DEFAULT_IMAGE_SIZE = "2K"
# Gemini image aspect ratios (generateContent imageConfig.aspectRatio).
ASPECT_RATIOS = ("1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9", "21:9")
MAX_CANDIDATES = 6
DEFAULT_CANDIDATES = 4
MAX_REFERENCES = 8
MIN_REFERENCES = 2
MAX_SCENE_EDGE = 2048
MAX_REFERENCE_EDGE = 1536
MAX_INSTRUCTION = 300
MAX_RESPONSE_BYTES = 64 * 1024 * 1024
TIMEOUT_SECONDS = 240.0
# USD per delivered image, list prices read 2026-12-10 (Gemini API pricing
# page). Unknown models get no estimate rather than a guessed one.
PRICES_USD = {
    ("gemini", "gemini-3.1-flash-image"): {"1K": 0.067, "2K": 0.101},
    ("gemini", "gemini-3.1-flash-image-preview"): {"1K": 0.067, "2K": 0.101},
    ("gemini", "gemini-3-pro-image"): {"1K": 0.134, "2K": 0.134},
    ("gemini", "gemini-3-pro-image-preview"): {"1K": 0.134, "2K": 0.134},
}
KEY_NAMES = {
    "gemini": ("GEMINI_API_KEY", "RETAKE_GEMINI_API_KEY"),
    "openai": ("RETAKE_OPENAI_API_KEY",),
}
MODEL_NAMES = {"gemini": "RETAKE_GEMINI_MODEL", "openai": "RETAKE_OPENAI_IMAGE_MODEL"}
ROOT = Path(__file__).resolve().parents[1]
ENV_FILES = (".env", "functions/.env", ".dev.vars")
# Fixed words for the diagnostics header; never a provider message.
ERROR_CLASSES = ("auth", "quota", "bad-request", "server", "timeout", "network", "safety",
                 "no-image", "invalid-image", "too-large", "head-size", "error")

# R55: the engine's own head-size check of a local redraw — a second line of
# defence behind the browser's R46/R54 check, so an older site version can not
# polish an oversized head either. Same limits as src/generative.js
# REDRAW_HEAD_SCALE; the face is searched in a 4.5x region (R54).
REDRAW_HEAD_SCALE = (0.85, 1.15)
HEAD_SEARCH_FACTOR = 4.5
HEAD_CENTRE_TOLERANCE = 0.6     # face heights the found face may sit from the chosen face

PROMPT = (
    "Image 1 is the scene. The other images are reference photographs of one real person. "
    "Create a new, completely realistic photograph of the scene in Image 1 in which the main person "
    "is exactly this person from the reference photographs. Re-render the whole visible head and "
    "body of the main person as this person: face shape and proportions, eyes and eye colour, "
    "eyebrows, nose, lips, teeth, cheeks, jaw, chin, beard and moustache, ears, hairline, hair, "
    "neck and skin tone must all match the reference photographs. Keep none of the facial features "
    "of the person shown in Image 1; use Image 1 only for the scene. Do not average the references "
    "into a generic face: keep this person's distinctive features and natural asymmetries. Keep "
    "the scene of Image 1: place, background, objects, clothing, body pose, framing, camera "
    "distance, lens, light direction, colours and time of day. Keep the head the same size relative to "
    "the shoulders and body as in Image 1, with a realistic head-to-body proportion; never enlarge the head. "
    "Head angle, gaze and expression may "
    "follow the scene naturally. The result must look like an untouched camera photograph: real "
    "skin texture with pores and fine hairs, natural light falloff, the same sharpness, focus and "
    "noise as the rest of the image, no retouching, no beautification, no plastic skin, no text, "
    "no watermark, no collage, no split screen."
)


class GenerativeError(RuntimeError):
    """A provider call failed; `kind` is one of ERROR_CLASSES (header-safe)."""

    def __init__(self, kind: str, message: str = "", headers: Mapping[str, str] | None = None):
        super().__init__(message or kind)
        self.kind = kind if kind in ERROR_CLASSES else "error"
        # R58: measurement headers of a redraw that delivered nothing (evidence only).
        self.headers = dict(headers or {})


# --- keys and configuration (no value is ever returned to a caller that logs) ---

def _value_from_file(path: Path, names: tuple[str, ...]) -> str | None:
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    # PowerShell 5 writes UTF-16 by default; editors write UTF-8.
    encoding = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    try:
        lines = raw.decode(encoding).splitlines()
    except UnicodeDecodeError:
        return None
    found: dict[str, str] = {}
    for line in lines:
        line = line.strip()
        if line.startswith("export "):
            line = line[7:].lstrip()
        name, sep, value = line.partition("=")
        name = name.strip()
        if not sep or name not in names:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        else:
            value = value.split(" #", 1)[0].strip()
        if value:
            found.setdefault(name, value)
    for name in names:
        if name in found:
            return found[name]
    return None


def setting(names: tuple[str, ...], env: Mapping[str, str] | None = None,
            env_files: list[Path] | None = None) -> str | None:
    """First non-empty value of `names` from the environment, then .env files.

    With an explicit `env` (tests) no file is read unless `env_files` is given.
    """
    if env is None:
        env = os.environ
        if env_files is None:
            env_files = [ROOT / name for name in ENV_FILES]
    for name in names:
        value = str(env.get(name, "")).strip()
        if value:
            return value
    files = list(env_files or [])
    explicit = str(env.get("RETAKE_ENV_FILE", "")).strip()
    if explicit:
        files.insert(0, Path(explicit).expanduser())
    for path in files:
        value = _value_from_file(path, names)
        if value:
            return value
    return None


@dataclass(frozen=True)
class ProviderConfig:
    provider: str
    model: str
    key: str


def local_available() -> bool:
    try:
        from .managed_flux2 import managed_config
    except ImportError:
        from managed_flux2 import managed_config
    try:
        return managed_config() is not None
    except Exception:
        return False


def provider_config(provider: str, env: Mapping[str, str] | None = None,
                    env_files: list[Path] | None = None) -> ProviderConfig | None:
    if provider not in PROVIDERS:
        return None
    if provider == "local":
        return ProviderConfig("local", LOCAL_MODEL, "") if local_available() else None
    key = setting(KEY_NAMES[provider], env, env_files)
    if not key or len(key) < 8 or any(ch.isspace() for ch in key):
        return None
    default = GEMINI_DEFAULT_MODEL if provider == "gemini" else OPENAI_DEFAULT_MODEL
    model = setting((MODEL_NAMES[provider],), env, env_files) or default
    if not MODEL_PATTERN.fullmatch(model):
        model = default
    return ProviderConfig(provider, model, key)


def available_providers(env: Mapping[str, str] | None = None, env_files: list[Path] | None = None) -> list[str]:
    return [name for name in PROVIDERS if provider_config(name, env, env_files) is not None]


def price_per_image(provider: str, model: str, size: str) -> float | None:
    if provider == "local":
        return 0.0
    if provider == "openai":
        return None
    return (PRICES_USD.get((provider, model)) or {}).get(size)


def summary(env: Mapping[str, str] | None = None, env_files: list[Path] | None = None) -> dict[str, Any]:
    """Health payload: which providers are usable here, with models and list prices. No secrets."""
    providers = {}
    for name in PROVIDERS:
        config = provider_config(name, env, env_files)
        if config is None:
            continue
        providers[name] = {
            "model": config.model,
            "price_usd": {size: price_per_image(name, config.model, size) for size in IMAGE_SIZES},
            "free": name == "local",
        }
    return {"providers": providers, "max_candidates": MAX_CANDIDATES, "default_candidates": DEFAULT_CANDIDATES,
            "max_references": MAX_REFERENCES, "image_sizes": list(IMAGE_SIZES)}


# --- request pieces ---

def nearest_aspect(width: int, height: int, choices: tuple[str, ...] = ASPECT_RATIOS) -> str:
    if not (width > 0 and height > 0):
        raise ValueError("Sahne boyutu geçersiz.")
    ratio = math.log(width / height)

    def distance(choice: str) -> float:
        a, b = (int(part) for part in choice.split(":"))
        return abs(math.log(a / b) - ratio)
    return min(choices, key=distance)


def openai_size(width: int, height: int) -> str:
    ratio = width / height if width > 0 and height > 0 else 1.0
    if ratio < 0.83:
        return "1024x1536"
    if ratio > 1.2:
        return "1536x1024"
    return "1024x1024"


def clean_instruction(value: Any) -> str:
    """The person's optional extra wish, as plain single-line text."""
    if not isinstance(value, str):
        return ""
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", value)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:MAX_INSTRUCTION]


def build_prompt(instruction: str = "") -> str:
    extra = clean_instruction(instruction)
    return PROMPT + (f" Additional request from the person (follow it unless it conflicts with the identity): {extra}" if extra else "")


def encode_jpeg(image_bytes: bytes, max_edge: int, quality: int = 92) -> tuple[bytes, tuple[int, int]]:
    """Re-encode an uploaded photo: EXIF orientation applied, metadata dropped,
    longest edge at most `max_edge`. Returns (jpeg, (width, height))."""
    from PIL import Image, ImageOps
    try:
        with Image.open(io.BytesIO(image_bytes)) as opened:
            image = ImageOps.exif_transpose(opened)
            image = image.convert("RGB")
    except Exception as error:  # Pillow raises many types for bad input
        raise ValueError("Fotoğraf okunamadı.") from error
    width, height = image.size
    if min(width, height) < 64:
        raise ValueError("Fotoğraf çok küçük.")
    scale = min(1.0, max_edge / max(width, height))
    if scale < 1.0:
        image = image.resize((max(1, round(width * scale)), max(1, round(height * scale))), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=quality, optimize=False)
    return buffer.getvalue(), image.size


def gemini_body(scene_jpeg: bytes, reference_jpegs: list[bytes], prompt: str, aspect: str, size: str) -> dict[str, Any]:
    if aspect not in ASPECT_RATIOS or size not in IMAGE_SIZES:
        raise ValueError("Görsel oranı veya boyutu geçersiz.")
    if not MIN_REFERENCES <= len(reference_jpegs) <= MAX_REFERENCES:
        raise ValueError(f"{MIN_REFERENCES}–{MAX_REFERENCES} referans fotoğraf gerekli.")

    def image(raw: bytes) -> dict[str, Any]:
        return {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(raw).decode("ascii")}}
    # Label every image so "Image 1" in the prompt is unambiguous.
    parts: list[dict[str, Any]] = [{"text": prompt}, {"text": "Image 1 (scene):"}, image(scene_jpeg)]
    for index, raw in enumerate(reference_jpegs, start=2):
        parts += [{"text": f"Image {index} (reference photograph of the person):"}, image(raw)]
    return {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "responseModalities": ["TEXT", "IMAGE"],
            "imageConfig": {"aspectRatio": aspect, "imageSize": size},
        },
    }


def gemini_image(payload: Any) -> bytes:
    """The first non-thought image of the first candidate, or a classified error."""
    if not isinstance(payload, dict):
        raise GenerativeError("error", "Yanıt geçersiz.")
    feedback = payload.get("promptFeedback")
    if isinstance(feedback, dict) and feedback.get("blockReason"):
        raise GenerativeError("safety", "İstek sağlayıcının güvenlik filtresine takıldı.")
    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], dict):
        raise GenerativeError("no-image", "Sağlayıcı aday döndürmedi.")
    first = candidates[0]
    content = first.get("content") if isinstance(first.get("content"), dict) else {}
    for part in content.get("parts") or []:
        if not isinstance(part, dict) or part.get("thought") is True:
            continue
        inline = part.get("inlineData") or part.get("inline_data")
        if not isinstance(inline, dict):
            continue
        data = inline.get("data")
        if isinstance(data, str) and data:
            try:
                return base64.b64decode(data, validate=True)
            except (ValueError, TypeError) as error:
                raise GenerativeError("invalid-image", "Görsel verisi çözülemedi.") from error
    reason = str(first.get("finishReason") or "")
    if reason in ("SAFETY", "IMAGE_SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "IMAGE_PROHIBITED_CONTENT"):
        raise GenerativeError("safety", "Sağlayıcı görseli güvenlik nedeniyle üretmedi.")
    raise GenerativeError("no-image", "Sağlayıcı görsel döndürmedi.")


def classify_status(status: int) -> str:
    if status in (401, 403):
        return "auth"
    if status == 429:
        return "quota"
    if status == 413:
        return "too-large"
    if 400 <= status < 500:
        return "bad-request"
    return "server"


def _https_json(host: str, path: str, body: bytes, headers: dict[str, str],
                connection: Callable[..., Any] | None = None, timeout: float = TIMEOUT_SECONDS) -> Any:
    """Exactly one POST, never retried (a retry could be billed twice)."""
    factory = connection or (lambda: http.client.HTTPSConnection(host, timeout=timeout,
                                                                    context=ssl.create_default_context()))
    conn = factory()
    try:
        conn.request("POST", path, body, headers)
        response = conn.getresponse()
        raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise GenerativeError("too-large", "Yanıt çok büyük.")
        if response.status != 200:
            raise GenerativeError(classify_status(response.status), f"HTTP {response.status}")
        try:
            return json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise GenerativeError("error", "Yanıt JSON değil.") from error
    except GenerativeError:
        raise
    except (socket.timeout, TimeoutError) as error:
        raise GenerativeError("timeout", "Sağlayıcı zamanında yanıt vermedi.") from error
    except (OSError, http.client.HTTPException) as error:
        raise GenerativeError("network", "Sağlayıcıya bağlanılamadı.") from error
    finally:
        conn.close()


GEMINI_API_VERSIONS = ("v1", "v1beta")


def generate_gemini(config: ProviderConfig, scene_jpeg: bytes, reference_jpegs: list[bytes], prompt: str,
                    aspect: str, size: str, connection: Callable[..., Any] | None = None) -> bytes:
    """generateContent on v1; a rejected request (HTTP 4xx other than auth or
    quota, which is not billed) is tried once on v1beta, where image options
    appear first."""
    body = json.dumps(gemini_body(scene_jpeg, reference_jpegs, prompt, aspect, size)).encode("utf-8")
    headers = {"Content-Type": "application/json", "x-goog-api-key": config.key}
    for attempt, version in enumerate(GEMINI_API_VERSIONS):
        try:
            payload = _https_json(GEMINI_HOST, f"/{version}/models/{config.model}:generateContent", body,
                                  headers, connection)
        except GenerativeError as error:
            if error.kind == "bad-request" and attempt + 1 < len(GEMINI_API_VERSIONS):
                continue
            raise
        return gemini_image(payload)
    raise GenerativeError("bad-request", "Sağlayıcı isteği kabul etmedi.")


def openai_body(model: str, scene_jpeg: bytes, reference_jpegs: list[bytes], prompt: str, size: str) -> tuple[bytes, str]:
    boundary = secrets.token_hex(24)
    parts = []
    for name, value in (("model", model), ("prompt", prompt), ("size", size), ("quality", "high"),
                        ("output_format", "png"), ("n", "1")):
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    for index, raw in enumerate([scene_jpeg, *reference_jpegs]):
        parts.extend((f'--{boundary}\r\nContent-Disposition: form-data; name="image[]"; filename="image-{index + 1}.jpg"\r\n'
                      'Content-Type: image/jpeg\r\n\r\n'.encode(), raw, b"\r\n"))
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), boundary


def openai_image(payload: Any) -> bytes:
    rows = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        raise GenerativeError("no-image", "Sağlayıcı görsel döndürmedi.")
    data = rows[0].get("b64_json")
    if not isinstance(data, str) or not data:
        raise GenerativeError("no-image", "Sağlayıcı görsel döndürmedi.")
    try:
        return base64.b64decode(data, validate=True)
    except (ValueError, TypeError) as error:
        raise GenerativeError("invalid-image", "Görsel verisi çözülemedi.") from error


def generate_openai(config: ProviderConfig, scene_jpeg: bytes, reference_jpegs: list[bytes], prompt: str,
                    size: str, connection: Callable[..., Any] | None = None) -> bytes:
    body, boundary = openai_body(config.model, scene_jpeg, reference_jpegs, prompt, size)
    payload = _https_json(OPENAI_HOST, "/v1/images/edits", body, {
        "Content-Type": f"multipart/form-data; boundary={boundary}", "Authorization": f"Bearer {config.key}"}, connection)
    return openai_image(payload)


LOCAL_PROMPT = (
    "Image 1 is a crop of a real photograph. The other images show one real person. Redraw the head of the "
    "person in Image 1 as exactly this person: face shape, eyes, eyebrows, nose, lips, cheeks, jaw, chin, "
    "beard and moustache, ears, hairline, hair and neck must match the reference images. Keep the clothing, "
    "background, framing, head position, light direction and colours of Image 1. The head must stay "
    "exactly the same size as the head in Image 1, with the same distance from chin to shoulders and a "
    "visible neck; never draw a larger head. Natural expression. "
    "Photorealistic camera photo with real skin texture, same sharpness and noise as Image 1, no retouching, "
    "no text."
)


def head_region(width: int, height: int, bounds: Mapping[str, float]) -> tuple[int, int, int, int]:
    """Box (left, top, right, bottom), possibly outside the photo, around the
    head: hair above, ears beside, neck below the detected face."""
    x, y, w, h = (float(bounds[key]) for key in ("x", "y", "width", "height"))
    cx, cy = x + w / 2, y + h / 2 + 0.12 * h
    half_w, half_h = 1.15 * max(w, 0.8 * h), 1.30 * h
    return (round(cx - half_w), round(cy - half_h), round(cx + half_w), round(cy + half_h))


def context_region(width: int, height: int, bounds: Mapping[str, float]) -> tuple[int, int, int, int]:
    """R47: what the model sees — the head with the upper body around it.
    Shown only the tight head box, FLUX.2 Klein drew a portrait-sized head
    (14 Dec: about 1.4× too tall on the same body). With the shoulders and
    chest in view it keeps the head in proportion to the body; only the head
    box is pasted back."""
    x, y, w, h = (float(bounds[key]) for key in ("x", "y", "width", "height"))
    cx, cy = x + w / 2, y + h / 2
    half_w = 2.4 * max(w, 0.8 * h)
    return (round(cx - half_w), round(cy - 1.6 * h), round(cx + half_w), round(cy + 3.4 * h))


def fit_inside(box: tuple[int, int, int, int], width: int, height: int) -> tuple[int, int, int, int]:
    """R54: the box moved into the photo, and cut to the photo where it is larger.
    16 Dec selfie: the R47 context of a close-up face reached about 40 % past the
    photo; FLUX.2 Klein saw edge-smeared padding and drew the head 2.3x too big."""
    def axis(low: int, high: int, size: int) -> tuple[int, int]:
        if high - low >= size:
            return 0, size
        if low < 0:
            return 0, high - low
        if high > size:
            return size - (high - low), size
        return low, high
    left, right = axis(int(box[0]), int(box[2]), int(width))
    top, bottom = axis(int(box[1]), int(box[3]), int(height))
    return left, top, right, bottom


def redraw_boxes(width: int, height: int, bounds: Mapping[str, float]) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int]]:
    """(head box, context box), both inside the photo; the head box inside the context."""
    context = fit_inside(context_region(width, height, bounds), width, height)
    head = head_region(width, height, bounds)
    head = (max(head[0], context[0]), max(head[1], context[1]), min(head[2], context[2]), min(head[3], context[3]))
    if head[2] - head[0] < 16 or head[3] - head[1] < 16:
        raise GenerativeError("invalid-image", "Seçilen yüz fotoğrafın dışında kalıyor.")
    return head, context


def head_patch(context_out, context_box, box):
    """The head box cut from the model's output of the larger context box."""
    from PIL import Image
    c_left, c_top, c_right, c_bottom = context_box
    left, top, right, bottom = box
    full = context_out.convert("RGB").resize((c_right - c_left, c_bottom - c_top), Image.LANCZOS)
    return full.crop((left - c_left, top - c_top, right - c_left, bottom - c_top))


def crop_padded(image, box):
    """Crop with edge-replicated padding (the model needs the whole head box)."""
    import numpy as np
    left, top, right, bottom = box
    array = np.asarray(image)
    height, width = array.shape[:2]
    pad = ((max(0, -top), max(0, bottom - height)), (max(0, -left), max(0, right - width)), (0, 0))
    padded = np.pad(array, pad, mode="edge")
    return padded[top + pad[0][0]:bottom + pad[0][0], left + pad[1][0]:right + pad[1][0]]


def head_mask(size: tuple[int, int], feather: float = 0.10):
    """Soft ellipse over head and neck inside the region (1 inside, 0 at the frame)."""
    import numpy as np
    width, height = size
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    nx = (xx + 0.5 - width / 2) / (width * 0.47)
    ny = (yy + 0.5 - height * 0.50) / (height * 0.49)
    distance = np.sqrt(nx * nx + ny * ny)
    return np.clip((1.0 - distance) / feather, 0.0, 1.0)


def composite_region(scene, region_out, box):
    """Paste the redrawn head into the untouched photo with a soft mask and a
    colour correction measured on the region's frame (scenery around the head)."""
    import numpy as np
    from PIL import Image
    left, top, right, bottom = box
    width, height = right - left, bottom - top
    patch = np.asarray(region_out.convert("RGB").resize((width, height), Image.LANCZOS)).astype(np.float32)
    original = crop_padded(scene, box).astype(np.float32)
    mask = head_mask((width, height))
    frame = mask < 0.02
    if np.count_nonzero(frame) >= 64:
        shift = np.median(original[frame] - patch[frame], axis=0)
        patch = patch + np.clip(shift, -18, 18)
    blended = original * (1 - mask[:, :, None]) + patch * mask[:, :, None]
    result = np.asarray(scene).copy()
    full_h, full_w = result.shape[:2]
    x0, y0, x1, y1 = max(0, left), max(0, top), min(full_w, right), min(full_h, bottom)
    result[y0:y1, x0:x1] = np.clip(np.rint(blended[y0 - top:y1 - top, x0 - left:x1 - left]), 0, 255).astype(np.uint8)
    return Image.fromarray(result)


def redraw_seeds(count: int, attempt: int = 0) -> list[int]:
    """R50: seeds of one redraw. Attempt 0 keeps the original seeds; each
    later attempt of the same photo gets MAX_CANDIDATES unused ones (a rerun
    of the 14 Dec padel photo gave the identical picture three times)."""
    start = max(0, int(attempt)) * MAX_CANDIDATES
    return [1009 + 7919 * (start + index) for index in range(count)]


def generate_local(scene_jpeg: bytes, reference_pngs: list[bytes], bounds: Mapping[str, float], count: int,
                   prompt: str, request: Callable[..., Any] | None = None, limit: int | None = None,
                   attempt: int = 0, report: dict[str, Any] | None = None) -> list[bytes]:
    """One FLUX.2 klein load on this computer, `count` seeds; returns full-photo PNGs.

    R55: ``report`` (a dict) receives ``output_aspect``, the largest relative
    difference between the aspect ratio FLUX returned and the one it was sent.
    head_patch stretches the output onto the context box, so a different
    aspect would change the head's proportions (R54 hypothesis 3)."""
    from PIL import Image
    if request is None or limit is None:
        try:
            from .managed_flux2 import managed_request, managed_portrait_limit, MODEL
        except ImportError:
            from managed_flux2 import managed_request, managed_portrait_limit, MODEL
        request = request or (lambda payload, timeout: managed_request(0, "/v1/images/edits", payload, timeout=timeout))
        limit = limit or managed_portrait_limit()
        model = MODEL
    else:
        model = "retake-local/flux2-klein-4b"
    with Image.open(io.BytesIO(scene_jpeg)) as opened:
        scene = opened.convert("RGB")
    box, context = redraw_boxes(scene.width, scene.height, bounds)
    region = Image.fromarray(crop_padded(scene, context))
    scale = min(1.0, LOCAL_REGION_EDGE / max(region.size))
    sent = region.resize((max(16, round(region.width * scale)), max(16, round(region.height * scale))), Image.LANCZOS) \
        if scale < 1 else region

    def data_url(image_or_bytes, kind="png"):
        if isinstance(image_or_bytes, bytes):
            raw = image_or_bytes
        else:
            buffer = io.BytesIO()
            image_or_bytes.save(buffer, "PNG")
            raw = buffer.getvalue()
        return f"data:image/{kind};base64," + base64.b64encode(raw).decode("ascii")
    references = []
    for raw in reference_pngs[:max(1, limit)]:
        with Image.open(io.BytesIO(raw)) as opened:
            references.append(data_url(opened.convert("RGB")))
    seeds = redraw_seeds(count, attempt)
    payload = {"model": model, "prompt": prompt[:2000], "n": 1, "response_format": "b64_json",
               "image": [data_url(sent), *references], "seeds": seeds}
    try:
        response = request(payload, 360 + 120 * (count - 1))
    except Exception as error:
        category = getattr(error, "category", "")
        kind = {"gpu-memory": "server", "host-memory": "server", "timeout": "timeout",
                "cooldown": "quota"}.get(category, "error")
        raise GenerativeError(kind, "Yerel FLUX çalıştırılamadı.") from error
    rows = response.get("data") if isinstance(response, dict) else None
    if not isinstance(rows, list) or len(rows) != count:
        raise GenerativeError("no-image", "Yerel FLUX görsel döndürmedi.")
    outputs = []
    aspect_error = 0.0
    for row in rows:
        try:
            raw = base64.b64decode(row["b64_json"], validate=True)
            with Image.open(io.BytesIO(raw)) as opened:
                aspect_error = max(aspect_error, aspect_difference(sent.size, opened.size))
                composite = composite_region(scene, head_patch(opened, context, box), box)
        except Exception as error:
            raise GenerativeError("invalid-image", "Yerel FLUX çıktısı okunamadı.") from error
        buffer = io.BytesIO()
        composite.save(buffer, "PNG")
        outputs.append(buffer.getvalue())
    if report is not None:
        report["output_aspect"] = round(aspect_error, 4)
        try:
            from .managed_flux2 import clean_worker_timings
        except ImportError:
            from managed_flux2 import clean_worker_timings
        report["worker_timings"] = clean_worker_timings(response.get("retake_timings"))
    return outputs


def aspect_difference(sent: tuple[int, int], returned: tuple[int, int]) -> float:
    """|returned aspect / sent aspect - 1|; 0 for the same shape."""
    try:
        ratio = (returned[0] / returned[1]) / (sent[0] / sent[1])
    except (TypeError, ZeroDivisionError, IndexError):
        return 0.0
    return abs(ratio - 1.0) if math.isfinite(ratio) else 0.0


# --- R55: engine-side head-size gate ---------------------------------------

def head_search_box(width: int, height: int, bounds: Mapping[str, float],
                    factor: float = HEAD_SEARCH_FACTOR) -> tuple[int, int, int, int] | None:
    """Square region around the chosen face (factor x its larger side), inside
    the photo; the same region is cut from the scene and from every candidate."""
    try:
        x, y, w, h = (float(bounds[key]) for key in ("x", "y", "width", "height"))
    except (KeyError, TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in (x, y, w, h)) or w <= 0 or h <= 0:
        return None
    cx, cy, side = x + w / 2, y + h / 2, max(w, h) * factor
    box = (max(0, round(cx - side / 2)), max(0, round(cy - side / 2)),
           min(width, round(cx + side / 2)), min(height, round(cy + side / 2)))
    return box if box[2] - box[0] >= 32 and box[3] - box[1] >= 32 else None


def head_scales(source: list[float] | None, found: list[list[float] | None],
                bounds: Mapping[str, float], crop: tuple[int, int, int, int]) -> tuple[str, list[float | None]]:
    """(status, scale per candidate). Face height (forehead to chin) is the
    scale measure, as in the browser. A face found away from the chosen face
    (another person in a group photo) is not the head and counts as unmeasured.
    status: "measured", or "unmeasured:<reason>" when the photo's own face
    could not be measured — then nothing is judged."""
    def centre_ok(box: list[float], reference: tuple[float, float], height: float) -> bool:
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        return math.hypot(cx - reference[0], cy - reference[1]) <= HEAD_CENTRE_TOLERANCE * height
    try:
        x, y, w, h = (float(bounds[key]) for key in ("x", "y", "width", "height"))
    except (KeyError, TypeError, ValueError):
        return "unmeasured:no-bounds", [None] * len(found)
    chosen = (x + w / 2 - crop[0], y + h / 2 - crop[1])
    if source is None:
        return "unmeasured:photo-face", [None] * len(found)
    source_height = source[3] - source[1]
    if source_height < 16 or not centre_ok(source, chosen, max(h, source_height)):
        return "unmeasured:photo-face", [None] * len(found)
    origin = ((source[0] + source[2]) / 2, (source[1] + source[3]) / 2)
    scales: list[float | None] = []
    for box in found:
        if box is None or not centre_ok(box, origin, source_height):
            scales.append(None)
        else:
            scales.append(round((box[3] - box[1]) / source_height, 3))
    return "measured", scales


def head_gate(status: str, scales: list[float | None],
              limits: tuple[float, float] = REDRAW_HEAD_SCALE) -> tuple[list[int], dict[str, int]]:
    """Indices that may go on. With a measured photo face, a candidate passes
    only with a measured head inside the limits (unmeasured is not good:
    16 Dec, the unmeasured candidate was the giant head). When the photo's own
    face was not measured nothing is judged and every candidate goes on, to the
    browser's own check."""
    if status != "measured":
        return list(range(len(scales))), {"unmeasured": len(scales)}
    keep = [index for index, scale in enumerate(scales)
            if scale is not None and limits[0] <= scale <= limits[1]]
    counts = {"passed": len(keep),
              "rejected": sum(1 for scale in scales if scale is not None and not limits[0] <= scale <= limits[1]),
              "unmeasured": sum(1 for scale in scales if scale is None)}
    return keep, counts


def format_head_scales(scales: list[float | None]) -> str:
    return ",".join("na" if scale is None else f"{scale:.2f}" for scale in scales)


# --- R58: shadow test of shrinking an oversized redrawn head ----------------

RESCALE_SHADOW_MAX = 6


def rescale_head(scene, candidate, head_box: tuple[int, int, int, int],
                 source_centre: tuple[float, float], candidate_centre: tuple[float, float], scale: float):
    """The candidate's redrawn head region shrunk by 1/scale about its face centre,
    moved onto the photo's face centre and blended into the untouched photo with
    the same soft head mask, scaled alike. Shadow evidence only (R58): the photo
    outside the shrunk mask is the original, so nothing of the large head is left."""
    import numpy as np
    from PIL import Image
    left, top, right, bottom = head_box
    factor = 1.0 / float(scale)
    patch = candidate.convert("RGB").crop(head_box)
    width = max(8, round(patch.width * factor))
    height = max(8, round(patch.height * factor))
    small = np.asarray(patch.resize((width, height), Image.LANCZOS)).astype(np.float32)
    mask = head_mask((width, height))
    # where the patch's top-left corner lands so that the candidate face centre maps onto the photo's
    x0 = round(source_centre[0] + (left - candidate_centre[0]) * factor)
    y0 = round(source_centre[1] + (top - candidate_centre[1]) * factor)
    result = np.asarray(scene.convert("RGB")).astype(np.float32).copy()
    full_h, full_w = result.shape[:2]
    ax0, ay0, ax1, ay1 = max(0, x0), max(0, y0), min(full_w, x0 + width), min(full_h, y0 + height)
    if ax1 <= ax0 or ay1 <= ay0:
        return scene.convert("RGB")
    region = small[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0]
    alpha = mask[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0, None]
    result[ay0:ay1, ax0:ax1] = result[ay0:ay1, ax0:ax1] * (1 - alpha) + region * alpha
    return Image.fromarray(np.clip(np.rint(result), 0, 255).astype(np.uint8))


def rescale_shadow_header(scales: list[float | None], before: list[float | None],
                          after_scales: list[float | None], after: list[float | None],
                          keep: list[int], limits: tuple[float, float] = REDRAW_HEAD_SCALE,
                          natural_before: list[float | None] | None = None,
                          natural_after: list[float | None] | None = None) -> str:
    """``v1;1:2.06>1.02@0.787>0.751~86.2>90.4;2:skip;…;better=1;natural=1`` per
    ranked candidate: head scale (anatomy) before > after shrinking, identity on
    the head crop before > after, photo naturalness (0-100, R33 checks against
    the untouched photo) before > after. ``better`` counts shrunk candidates
    back inside the limits whose identity beats the first candidate the gate
    keeps (the one used today) without losing naturalness; ``natural`` counts
    shrunk candidates whose naturalness did not drop. No single number decides:
    a candidate only counts as better when scale, identity and naturalness agree."""
    def number(value: float | None, digits: int) -> str:
        return "na" if value is None else f"{value:.{digits}f}"
    natural_before = natural_before or [None] * len(scales)
    natural_after = natural_after or [None] * len(scales)
    parts, better, natural = ["v1"], 0, 0
    used = before[keep[0]] if keep and before[keep[0]] is not None else None
    for index, scale in enumerate(scales):
        if after[index] is None and after_scales[index] is None:
            parts.append(f"{index + 1}:skip")
            continue
        old_natural, new_natural = natural_before[index], natural_after[index]
        parts.append(f"{index + 1}:{number(scale, 2)}>{number(after_scales[index], 2)}"
                     f"@{number(before[index], 3)}>{number(after[index], 3)}"
                     f"~{number(old_natural, 1)}>{number(new_natural, 1)}")
        kept_natural = old_natural is not None and new_natural is not None and new_natural >= old_natural - 1.0
        natural += kept_natural
        fixed = after_scales[index]
        if (fixed is not None and limits[0] <= fixed <= limits[1] and after[index] is not None
                and (used is None or after[index] > used) and kept_natural):
            better += 1
    parts.append(f"better={better}")
    parts.append(f"natural={natural}")
    return ";".join(parts)


def crop_naturalness(scene, image, crop: tuple[int, int, int, int], bounds: Mapping[str, float]) -> float | None:
    """R33 naturalness (0-100) of ``image`` against the untouched photo on the head
    search crop, or None when it cannot be measured (never a default good value)."""
    try:
        import numpy as np
        try:
            from . import photo_naturalness
        except ImportError:
            import photo_naturalness  # type: ignore
        if image.size != scene.size:
            return None
        bgr = lambda picture: np.ascontiguousarray(np.asarray(picture.convert("RGB").crop(crop))[:, :, ::-1])
        region = (float(bounds["x"]) - crop[0], float(bounds["y"]) - crop[1],
                  float(bounds["width"]), float(bounds["height"]))
        score = photo_naturalness.naturalness(bgr(image), bgr(scene), region=region).get("score")
        return None if score is None else float(score)
    except Exception:  # evidence only
        return None


# --- R59: multi-metric choice among heads at photo scale (shadow) -----------

MULTI_METRIC_NAMES = ("identity", "scale", "naturalness")
# Identity differences inside this band are treated as noise between candidates
# (ArcFace scores of one candidate vary by about 0.01-0.02 between runs); a
# candidate further below the best identity is never chosen for its other metrics.
MULTI_METRIC_IDENTITY_BAND = 0.03
# Values equal after rounding share a rank (1.01x and 0.99x are equally good).
MULTI_METRIC_ROUNDING = {"identity": 3, "scale": 2, "naturalness": 0}


def multi_metric_pick(identities: list[float | None], scales: list[float | None],
                      naturals: list[float | None]) -> tuple[int | None, list[str]]:
    """(index of the candidate a three-metric choice would take, metrics used).

    No single number decides and no weights are invented: a metric is used
    only when it was measured for every candidate (unmeasured is not good);
    dominated candidates and candidates more than MULTI_METRIC_IDENTITY_BAND
    below the best identity drop out; among the rest the lowest rank sum over
    the used metrics wins, ties to identity. A larger head is never better:
    the scale metric is the distance from the photo's own head size."""
    count = len(identities)
    if count == 0:
        return None, []
    columns: dict[str, list[float]] = {}
    for name, values, better_high in (("identity", identities, True), ("scale", scales, False),
                                      ("naturalness", naturals, True)):
        if all(isinstance(value, (int, float)) and math.isfinite(value) for value in values):
            columns[name] = [round(float(value) if better_high else -abs(float(value) - 1.0),
                                   MULTI_METRIC_ROUNDING[name]) for value in values]
    if "identity" not in columns:
        return None, list(columns)
    used = [name for name in MULTI_METRIC_NAMES if name in columns]

    def dominated(a: int) -> bool:
        return any(all(columns[n][b] >= columns[n][a] for n in used) and any(columns[n][b] > columns[n][a] for n in used)
                   for b in range(count) if b != a)
    best_identity = max(columns["identity"])
    eligible = [index for index in range(count) if not dominated(index)
                and columns["identity"][index] >= best_identity - MULTI_METRIC_IDENTITY_BAND - 1e-9]

    def rank(name: str, index: int) -> int:   # shared rank for equal values
        return sum(1 for other in range(count) if columns[name][other] > columns[name][index])
    pick = min(eligible, key=lambda index: (sum(rank(name, index) for name in used), -columns["identity"][index], index))
    return pick, used


def multi_metric_header(identities: list[float | None], scales: list[float | None],
                        naturals: list[float | None]) -> str:
    """``v1;used=1;pick=2;agree=0;metrics=identity,scale,naturalness;1:0.820,1.14,86.0;…``
    Candidates in delivered order; ``used`` is today's choice (identity first)."""
    def number(value: float | None, digits: int) -> str:
        return "na" if not (isinstance(value, (int, float)) and math.isfinite(value)) else f"{value:.{digits}f}"
    pick, used = multi_metric_pick(identities, scales, naturals)
    if pick is None:
        return "v1;status=unmeasured"
    parts = ["v1", "used=1", f"pick={pick + 1}", f"agree={int(pick == 0)}", "metrics=" + ",".join(used)]
    for index in range(len(identities)):
        parts.append(f"{index + 1}:{number(identities[index], 3)},{number(scales[index], 2)},{number(naturals[index], 1)}")
    return ";".join(parts)


# --- R60: skin tone drift of the redrawn face (Package H; shadow + flag) ----

TONE_SHIFT_NAMES = ("redder", "greener", "yellower", "bluer")
TONE_MATCH_LIMIT = 6.0   # Lab units; a larger drift is a different light, not a tint to remove
TONE_MATCH_MIN = 1.5     # below this the drift is within skin variation


def face_core_box(bounds: Mapping[str, float], width: int, height: int) -> tuple[int, int, int, int] | None:
    """Cheeks, nose and forehead without hair, beard or the frame (inner part of the face box)."""
    try:
        x, y, w, h = (float(bounds[key]) for key in ("x", "y", "width", "height"))
    except (KeyError, TypeError, ValueError):
        return None
    box = (max(0, round(x + .22 * w)), max(0, round(y + .18 * h)),
           min(width, round(x + .78 * w)), min(height, round(y + .62 * h)))
    return box if box[2] - box[0] >= 12 and box[3] - box[1] >= 12 else None


def skin_chroma(image, box) -> tuple[float, float] | None:
    """Median Lab (a, b) of the skin-like pixels in ``box`` (OpenCV Lab, 128 = neutral)."""
    import numpy as np
    import cv2
    region = np.ascontiguousarray(np.asarray(image.convert("RGB").crop(box))[:, :, ::-1])
    lab = cv2.cvtColor(region, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
    lum = lab[:, 0]
    keep = (lum > 40) & (lum < 235)             # not deep shadow or clipped highlight
    if keep.sum() < 50:
        return None
    centre = np.median(lab[keep][:, 1:], axis=0)
    near = keep & (np.linalg.norm(lab[:, 1:] - centre, axis=1) < 14)   # skin, not lips, eyes or stubble
    if near.sum() < 50:
        return None
    a, b = np.median(lab[near][:, 1:], axis=0)
    return float(a), float(b)


def tone_drift(scene, candidate, bounds: Mapping[str, float]) -> tuple[float, float] | None:
    """(da, db): how much the redrawn face skin moved in Lab a (+red) and b (+yellow)
    against the photo's own face skin under the same light; None when unmeasured."""
    if candidate.size != scene.size:
        return None
    box = face_core_box(bounds, *scene.size)
    if box is None:
        return None
    before, after = skin_chroma(scene, box), skin_chroma(candidate, box)
    if before is None or after is None:
        return None
    return after[0] - before[0], after[1] - before[1]


def tone_match(scene, candidate, head_box: tuple[int, int, int, int], drift: tuple[float, float],
               bounds: Mapping[str, float]):
    """The candidate with its redrawn head's skin chroma moved back by the drift,
    smoothly inside the soft head mask (low frequency only: texture, brightness
    and the photo outside the mask are untouched)."""
    import numpy as np
    import cv2
    from PIL import Image
    left, top, right, bottom = head_box
    rgb = np.asarray(candidate.convert("RGB")).copy()
    full_h, full_w = rgb.shape[:2]
    x0, y0, x1, y1 = max(0, left), max(0, top), min(full_w, right), min(full_h, bottom)
    if x1 - x0 < 8 or y1 - y0 < 8:
        return candidate.convert("RGB")
    mask = head_mask((right - left, bottom - top))[y0 - top:y1 - top, x0 - left:x1 - left]
    region = np.ascontiguousarray(rgb[y0:y1, x0:x1, ::-1])
    lab = cv2.cvtColor(region, cv2.COLOR_BGR2LAB).astype(np.float32)
    core = face_core_box(bounds, full_w, full_h)
    measured = skin_chroma(candidate, core) if core is not None else None
    if measured is None:
        return candidate.convert("RGB")
    centre = np.asarray(measured, np.float32)   # the redrawn face's own skin: only skin-coloured pixels move
    skin = np.clip((18 - np.linalg.norm(lab[:, :, 1:] - centre, axis=2)) / 8, 0, 1)
    weight = cv2.GaussianBlur((mask * skin).astype(np.float32), (0, 0), max(2.0, (x1 - x0) * 0.02))
    shift = np.clip(np.asarray(drift, np.float32), -TONE_MATCH_LIMIT, TONE_MATCH_LIMIT)
    lab[:, :, 1:] -= weight[:, :, None] * shift
    fixed = cv2.cvtColor(np.clip(np.rint(lab), 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)[:, :, ::-1]
    rgb[y0:y1, x0:x1] = fixed
    return Image.fromarray(rgb)


def tone_header(drift: tuple[float, float] | None, applied: bool, after: tuple[float, float] | None = None) -> str:
    """``v1;da=+3.1;db=-0.4;shift=redder;applied=0`` (and ``after=`` once corrected)."""
    if drift is None:
        return "v1;status=unmeasured"
    da, db = drift
    axis = 0 if abs(da) >= abs(db) else 1
    value = (da, db)[axis]
    shift = "none" if max(abs(da), abs(db)) < TONE_MATCH_MIN else TONE_SHIFT_NAMES[axis * 2 + (0 if value > 0 else 1)]
    text = f"v1;da={da:+.1f};db={db:+.1f};shift={shift};applied={int(applied)}"
    if after is not None:
        text += f";after={after[0]:+.1f}/{after[1]:+.1f}"
    return text


# R84: a repair is a transaction, not an in-place mutation of scored pixels.
def checked_tone_repair(scene, candidate, bounds, drift, head_box, others, *,
                        centroid, old_score, old_crop_score, source_box, crop,
                        score, measure_faces, temp_dir):
    """Return (PNG, score, crop score, box, landmarks, drift) or a rejection.
    All evidence belongs to the exact proposed pixels. No tolerance for identity
    regression until calibrated; missing geometry or evidence rejects the repair.
    """
    from PIL import ImageChops
    def valid_score(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and -1 <= value <= 1
    if (measure_faces is None or crop is None or source_box is None or
            not valid_score(old_score) or not valid_score(old_crop_score)):
        return None, "unmeasured"
    fixed = tone_match(scene, candidate, head_box, drift, bounds)
    after = tone_drift(scene, fixed, bounds)
    if after is None or math.hypot(*after) >= math.hypot(*drift):
        return None, "tone"
    if outside_change(candidate, fixed, head_box) != (0, 0):
        return None, "protected"
    for other in others:
        x, y, w, h = (other[k] for k in ("x", "y", "width", "height"))
        box = (max(0, math.floor(x)), max(0, math.floor(y)),
               min(candidate.width, math.ceil(x+w)), min(candidate.height, math.ceil(y+h)))
        if ImageChops.difference(candidate.crop(box), fixed.crop(box)).getbbox() is not None:
            return None, "protected"
    full_path = temp_dir / "tone-repair-proposal.png"
    crop_path = temp_dir / "tone-repair-face.png"
    fixed.save(full_path, "PNG")
    fixed.crop(crop).save(crop_path, "PNG")
    measured = list(score(centroid, [full_path]))
    answer = measure_faces(centroid, [crop_path])
    if len(measured) != 1 or not valid_score(measured[0]) or not answer or len(answer) not in (2, 3):
        return None, "unmeasured"
    if len(answer[0]) != 1 or len(answer[1]) != 1 or not valid_score(answer[0][0]):
        return None, "unmeasured"
    status, scales = head_scales(source_box, list(answer[1]), bounds, crop)
    keep, _ = head_gate(status, scales)
    if status != "measured" or not keep:
        return None, "geometry"
    if measured[0] < old_score or answer[0][0] < old_crop_score:
        return None, "identity"
    points = answer[2][0] if len(answer) == 3 and len(answer[2]) == 1 else None
    return (full_path.read_bytes(), measured[0], answer[0][0], answer[1][0], points, after, scales[0]), "accepted"


# R95: experimental redraw grain repair. Reuse the existing measured
# residual adjustment; constrain it to the fully opaque ellipse interior.
def grain_repair_proposal(scene, candidate, bounds, head_box, crop, others):
    import numpy as np
    from PIL import Image
    try:
        from . import photo_naturalness as natural
    except ImportError:
        import photo_naturalness as natural
    if candidate.size != scene.size:
        return None, "geometry", None
    original = np.asarray(scene.convert("RGB").crop(crop))[:, :, ::-1].copy()
    before = np.asarray(candidate.convert("RGB").crop(crop))[:, :, ::-1].copy()
    x,y,w,h = (float(bounds[k]) for k in ("x","y","width","height"))
    region = (x-crop[0],y-crop[1],w,h)
    mask = natural.face_change_mask(before, original, region)
    if mask is None or int(mask.sum()) < 100:
        return None, "unmeasured", None
    # Restrict to full-strength head ellipse; never alter the soft seam.
    l,t,r,b = head_box
    yy,xx = np.mgrid[crop[1]:crop[3],crop[0]:crop[2]]
    allowed = (((xx+.5-(l+r)/2)/((r-l)*.47))**2 +
               ((yy+.5-(t+b)/2)/((b-t)*.49))**2 <= .9**2)
    for other in others:
        ox,oy,ow,oh=(float(other[k]) for k in ("x","y","width","height"))
        allowed &= ~((xx>=math.floor(ox)) & (xx<math.ceil(ox+ow)) &
                     (yy>=math.floor(oy)) & (yy<math.ceil(oy+oh)))
    # The existing helper uses alpha as an edit permission. Restrict only
    # its output; the measured scene/candidate remain unchanged outside it.
    composite = np.dstack((before,np.full(before.shape[:2],255,dtype=np.uint8)))
    proposal = natural.grain_match_candidate(original,composite,
        dict(zip(("x","y","width","height"),region)),allow_smoothing=True)
    if proposal is None:
        return None,"not-needed",None
    fixed = np.where(allowed[:,:,None],proposal[:,:,:3],before)
    if np.count_nonzero(np.any(fixed!=before,axis=2)) < 32:
        return None,"not-needed",None
    old = natural.naturalness(before,original,face_width=w,mask=mask)
    new = natural.naturalness(fixed,original,face_width=w,mask=mask)
    old_checks,new_checks=old.get("checks",{}),new.get("checks",{})
    expected=set(natural.WEIGHTS)
    if set(old_checks)!=expected or set(new_checks)!=expected or not old.get("errors") or not new.get("errors"):
        return None,"unmeasured",None
    if any(not math.isfinite(v) for v in (*old_checks.values(),*new_checks.values())):
        return None,"unmeasured",None
    if new_checks["grain"]<=old_checks["grain"] or any(new_checks[k]<old_checks[k] for k in expected):
        return None,"naturalness",None
    output=candidate.convert("RGB").copy()
    output.paste(Image.fromarray(np.ascontiguousarray(fixed[:,:,::-1])),crop[:2])
    return output,"proposal",(old_checks["grain"],new_checks["grain"])


def checked_grain_repair(scene,candidate,bounds,head_box,others,*,centroid,
                         old_score,old_crop_score,source_box,crop,old_box,old_points,
                         score,measure_faces,temp_dir):
    from PIL import ImageChops
    def valid(v):
        return type(v) in (int,float) and math.isfinite(v) and -1<=v<=1
    if measure_faces is None or crop is None or source_box is None or not valid(old_score) or not valid(old_crop_score):
        return None,"unmeasured"
    proposed,status,gain=grain_repair_proposal(scene,candidate,bounds,head_box,crop,others)
    if proposed is None:
        return None,status
    if outside_change(candidate,proposed,head_box)!=(0,0):
        return None,"protected"
    for other in others:
        x,y,w,h=(other[k] for k in ("x","y","width","height"))
        box=(max(0,math.floor(x)),max(0,math.floor(y)),
             min(candidate.width,math.ceil(x+w)),min(candidate.height,math.ceil(y+h)))
        if ImageChops.difference(candidate.crop(box),proposed.crop(box)).getbbox() is not None:
            return None,"protected"
    full=temp_dir/"grain-repair-proposal.png"
    face=temp_dir/"grain-repair-face.png"
    proposed.save(full,"PNG")
    proposed.crop(crop).save(face,"PNG")
    scores=list(score(centroid,[full]))
    answer=measure_faces(centroid,[face])
    if len(scores)!=1 or not valid(scores[0]) or not answer or len(answer)!=3 or any(len(v)!=1 for v in answer) or not valid(answer[0][0]):
        return None,"unmeasured"
    if scores[0]<old_score or answer[0][0]<old_crop_score:
        return None,"identity"
    new_box,new_points=answer[1][0],answer[2][0]
    status,scales=head_scales(source_box,[new_box],bounds,crop)
    keep,_=head_gate(status,scales)
    if status!="measured" or not keep:
        return None,"geometry"
    # A residual-only repair must not move the measured landmarks more than
    # one pixel. No missing landmark accepted and no broad pose tolerance.
    try:
        if len(old_box)!=4 or len(new_box)!=4 or len(old_points)!=5 or len(new_points)!=5:
            return None,"geometry"
        if any(len(p)!=2 for p in (*old_points,*new_points)):
            return None,"geometry"
        differences=[abs(float(a)-float(b)) for a,b in zip(old_box,new_box)]
        differences += [abs(float(a)-float(b)) for p,q in zip(old_points,new_points) for a,b in zip(p,q)]
        if any(not math.isfinite(v) or v>1 for v in differences):
            return None,"geometry"
    except (TypeError,ValueError):
        return None,"geometry"
    return (full.read_bytes(),scores[0],answer[0][0],new_box,new_points,scales[0],gain),"accepted"


# R88: bounded, transactional repair using an already generated donor.
def checked_eyewear_repair(candidate, donor, bounds, head_box, others, *,
                           centroid, old_score, old_crop_score, source_box, crop,
                           target_points, target_box, donor_points, donor_box,
                           score, measure_faces, parser, temp_dir):
    import numpy as np
    from PIL import ImageChops
    try:
        from .semantic_head_parser import donor_glasses_patch, coverage
    except ImportError:
        from semantic_head_parser import donor_glasses_patch, coverage
    def valid_score(v):
        return type(v) in (int,float) and math.isfinite(v) and -1<=v<=1
    if not valid_score(old_score) or not valid_score(old_crop_score):
        return None,"unmeasured"
    old_pose=pose_features(target_points,target_box)
    donor_pose=pose_features(donor_points,donor_box)
    limits={"yaw":.035,"roll":3.0,"mouth":.035,"height":.035}
    if old_pose is None or donor_pose is None or any(abs(old_pose[k]-donor_pose[k])>v for k,v in limits.items()):
        return None,"pose"
    before_crop=candidate.crop(crop)
    donor_crop=donor.crop(crop)
    before=parser(before_crop,target_points)
    other=parser(donor_crop,donor_points)
    if before is None or other is None:
        return None,"unmeasured"
    proposal=donor_glasses_patch(before_crop,donor_crop,before,other)
    if proposal is None:
        return None,"mask"
    patched,mask=proposal
    fixed=candidate.copy()
    fixed.paste(patched,crop[:2])
    if outside_change(candidate,fixed,head_box)!=(0,0):
        return None,"protected"
    for person in others:
        x,y,w,h=(person[k] for k in ("x","y","width","height"))
        box=(max(0,math.floor(x)),max(0,math.floor(y)),min(candidate.width,math.ceil(x+w)),min(candidate.height,math.ceil(y+h)))
        if ImageChops.difference(candidate.crop(box),fixed.crop(box)).getbbox() is not None:
            return None,"protected"
    full_path=temp_dir/"eyewear-repair-proposal.png"
    crop_path=temp_dir/"eyewear-repair-face.png"
    fixed.save(full_path,"PNG")
    patched.save(crop_path,"PNG")
    measured=list(score(centroid,[full_path]))
    answer=measure_faces(centroid,[crop_path])
    if (len(measured)!=1 or not valid_score(measured[0]) or not answer or len(answer)!=3 or
            any(len(row)!=1 for row in answer) or not valid_score(answer[0][0]) or answer[2][0] is None):
        return None,"unmeasured"
    status,scales=head_scales(source_box,list(answer[1]),bounds,crop)
    allowed,_=head_gate(status,scales)
    if status!="measured" or not allowed:
        return None,"geometry"
    if measured[0]<old_score or answer[0][0]<old_crop_score:
        return None,"identity"
    new_pose=pose_features(answer[2][0],answer[1][0])
    if new_pose is None or any(abs(old_pose[k]-new_pose[k])>v for k,v in limits.items()):
        return None,"pose"
    after=parser(patched,answer[2][0])
    b,a=coverage(before),coverage(after)
    if b is None or a is None or b[1]<=0 or not (.9<=a[0]/b[0]<=1.1):
        return None,"unmeasured"
    # Two independent signals, neither is proof of absence. Require both.
    if a[1]/a[0] >= .8*b[1]/b[0]:
        return None,"semantic"
    old_dark=periocular_dark_lines(candidate,target_points,target_box,crop[:2])
    new_dark=periocular_dark_lines(fixed,answer[2][0],answer[1][0],crop[:2])
    if old_dark is None or new_dark is None or sum(new_dark)>=sum(old_dark):
        return None,"dark-lines"
    return (full_path.read_bytes(),measured[0],answer[0][0],answer[1][0],answer[2][0],scales[0]),"accepted"


# --- R68: face proportions against the photo (report only) ------------------

PROPORTION_NOTE = 0.08   # aspect change worth naming (8%)


def face_proportions(box: Any, points: Any = None) -> dict[str, float | None] | None:
    """Face box width / height, and eye distance / face width from the five
    landmarks (None without landmarks). The head-scale gate looks at height
    only; a face stretched or squeezed sideways (proportions, lens) passes it."""
    try:
        x0, y0, x1, y1 = (float(v) for v in box)
    except (TypeError, ValueError):
        return None
    width, height = x1 - x0, y1 - y0
    if not (math.isfinite(width) and math.isfinite(height)) or width < 8 or height < 8:
        return None
    eyes = None
    try:
        (lx, ly), (rx, ry) = [(float(p[0]), float(p[1])) for p in points[:2]]
        span = math.hypot(rx - lx, ry - ly) / width
        eyes = span if math.isfinite(span) and len(points) == 5 else None
    except (TypeError, ValueError, IndexError):
        eyes = None
    return {"aspect": width / height, "eyes": eyes}


def proportion_header(photo: dict | None, candidates: list[dict | None]) -> str:
    """``v1;photo=0.82,0.42;1:1.04,+0.01;2:0.91,na;3:na`` — the photo's face
    aspect and eye span, then each delivered candidate's aspect relative to the
    photo (1.00 = same) and eye-span difference. Changes nothing."""
    if photo is None:
        return "v1;status=unmeasured:photo-face"
    eyes = "na" if photo["eyes"] is None else f"{photo['eyes']:.2f}"
    parts = [f"v1;photo={photo['aspect']:.2f},{eyes}"]
    for number, found in enumerate(candidates, start=1):
        if found is None:
            parts.append(f"{number}:na")
            continue
        diff = ("na" if found["eyes"] is None or photo["eyes"] is None
                else f"{found['eyes'] - photo['eyes']:+.2f}")
        parts.append(f"{number}:{found['aspect'] / photo['aspect']:.2f},{diff}")
    return ";".join(parts)


# --- R73: local periocular dark-line evidence (shadow, not segmentation) ---
def periocular_dark_lines(image, points, box, crop_origin=(0, 0)):
    """Measure dark linear contrast in eye-aligned temporal/bridge strips.

    A frame or arm can create this signal, but hair, shadows and brows can too.
    Not an eyewear classifier, never an absence proof. Missing geometry abstains.
    Five detector landmarks and box are in the head search crop coordinates.
    """
    import cv2
    import numpy as np
    try:
        p = np.asarray(points, dtype=np.float64)
        b = np.asarray(box, dtype=np.float64)
        origin = np.asarray(crop_origin, dtype=np.float64)
        if p.shape != (5, 2) or b.shape != (4,) or origin.shape != (2,) or not np.isfinite(p).all() or not np.isfinite(b).all():
            return None
        w, h = b[2:] - b[:2]
        left, right = p[:2]
        span = float(np.linalg.norm(right-left))
        if w < 48 or h < 48 or span < 18 or not .25 <= span/w <= .85:
            return None
        # A strong turn or an inconsistent landmark makes the strip ambiguous.
        if not np.all((p >= b[:2]-2) & (p <= b[2:]+2)):
            return None
        axis = (right-left)/span
        normal = np.array([-axis[1], axis[0]])
        middle = (left+right)/2
        if abs(float(np.dot(p[2]-middle, axis))) > .32*span or float(np.dot(p[3:].mean(axis=0)-middle, normal)) < .2*span:
            return None
        # Align the eyes at x=64,128 y=48; keep strips outside the iris/eyelid.
        src = np.float32([left+origin, right+origin, left+normal*span+origin])
        dst = np.float32([[64,48],[128,48],[64,112]])
        transform = cv2.getAffineTransform(src,dst)
        rgb = np.asarray(image.convert("RGB"))
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        aligned = cv2.warpAffine(gray, transform, (192,96))
        valid = cv2.warpAffine(np.ones(gray.shape, np.uint8), transform, (192,96), flags=cv2.INTER_NEAREST)
        # Black-hat responds to narrow dark structures, not a uniformly dark face.
        response = cv2.morphologyEx(aligned, cv2.MORPH_BLACKHAT,
                                    cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(9,9)))
        strips = ((23,51), (82,110), (141,169))
        result = []
        for x0,x1 in strips:
            region = aligned[41:56,x0:x1]
            if valid[41:56,x0:x1].mean() < .98 or np.median(region) < 28:
                return None
            mask = ((response[41:56,x0:x1] >= 22) & (region < 125)).astype(np.uint8)
            # Remove isolated noise: only elongated connected dark structures.
            n, _, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
            area = sum(int(s[cv2.CC_STAT_AREA]) for s in stats[1:n]
                       if s[cv2.CC_STAT_WIDTH] >= 7 and s[cv2.CC_STAT_AREA] >= 10)
            result.append(round(100*area/mask.size))
        return tuple(result)
    except (TypeError, ValueError, IndexError, cv2.error):
        return None


def eyewear_shadow_header(source, candidates):
    def fmt(values):
        return "na" if values is None else ",".join(str(v) for v in values)
    return "v1;mode=shadow;photo=" + fmt(source) + "".join(
        f";{i}:{fmt(v)}" for i,v in enumerate(candidates[:6],1))


# --- R66: light on the face against the photo (report only) -----------------

LIGHT_MIN_PIXELS = 50


def face_light(image, box) -> dict[str, float] | None:
    """Lab lightness of the skin-like pixels in the face core: median brightness,
    side light (right half minus left half), top minus bottom, and shadow depth
    (90th minus 10th percentile). None when too little skin is visible."""
    import numpy as np
    import cv2
    region = np.ascontiguousarray(np.asarray(image.convert("RGB").crop(box))[:, :, ::-1])
    if region.shape[0] < 12 or region.shape[1] < 12:
        return None
    lum = cv2.cvtColor(region, cv2.COLOR_BGR2LAB)[:, :, 0].astype(np.float32)
    keep = (lum > 25) & (lum < 245)
    if keep.sum() < LIGHT_MIN_PIXELS:
        return None
    half_w, half_h = lum.shape[1] // 2, lum.shape[0] // 2
    parts = {"left": (slice(None), slice(0, half_w)), "right": (slice(None), slice(half_w, None)),
             "top": (slice(0, half_h), slice(None)), "bottom": (slice(half_h, None), slice(None))}
    medians = {}
    for name, (rows, cols) in parts.items():
        values = lum[rows, cols][keep[rows, cols]]
        if values.size < LIGHT_MIN_PIXELS // 4:
            return None
        medians[name] = float(np.median(values))
    values = lum[keep]
    return {"brightness": float(np.median(values)), "side": medians["right"] - medians["left"],
            "vertical": medians["top"] - medians["bottom"],
            "contrast": float(np.percentile(values, 90) - np.percentile(values, 10))}


def light_drift(scene, candidate, bounds: Mapping[str, float]) -> tuple[dict, dict] | None:
    """(photo, candidate) light on the same face core box; None when unmeasured."""
    if candidate.size != scene.size:
        return None
    box = face_core_box(bounds, *scene.size)
    if box is None:
        return None
    before, after = face_light(scene, box), face_light(candidate, box)
    if before is None or after is None:
        return None
    return before, after


def light_header(found: tuple[dict, dict] | None) -> str:
    """``v1;side=-12.0;dL=+4.2;dside=+3.1;dvert=-1.0;dcontrast=+5.0`` — the photo's
    own side light, then how the delivered face differs (Lab L units). Changes nothing."""
    if found is None:
        return "v1;status=unmeasured"
    photo, candidate = found
    return (f"v1;side={photo['side']:+.1f};dL={candidate['brightness'] - photo['brightness']:+.1f};"
            f"dside={candidate['side'] - photo['side']:+.1f};dvert={candidate['vertical'] - photo['vertical']:+.1f};"
            f"dcontrast={candidate['contrast'] - photo['contrast']:+.1f}")


# --- R65: pose and expression against the photo (report only) ---------------

POSE_YAW_NOTE = 0.05    # head turn difference worth naming (fraction of face width)
POSE_ROLL_NOTE = 5.0    # tilt difference worth naming (degrees)


def pose_features(points: Any, box: Any) -> dict[str, float] | None:
    """From the detector's five landmarks (left eye, right eye, nose, left and
    right mouth corner) and its face box: head turn (nose offset from the
    eye-mouth axis / face width), tilt (eye line, degrees), mouth width / face
    width, and eye-to-mouth height / face height. None when anything is missing."""
    try:
        (lx, ly), (rx, ry), (nx, _ny), (mlx, mly), (mrx, mry) = [(float(p[0]), float(p[1])) for p in points]
        x0, y0, x1, y1 = (float(v) for v in box)
    except (TypeError, ValueError, IndexError):
        return None
    width, height = x1 - x0, y1 - y0
    values = (lx, ly, rx, ry, nx, mlx, mly, mrx, mry, width, height)
    if not all(math.isfinite(v) for v in values) or width < 8 or height < 8:
        return None
    axis_x = ((lx + rx) / 2 + (mlx + mrx) / 2) / 2
    return {"yaw": (nx - axis_x) / width,
            "roll": math.degrees(math.atan2(ry - ly, rx - lx)),
            "mouth": math.hypot(mrx - mlx, mry - mly) / width,
            "height": ((mly + mry) / 2 - (ly + ry) / 2) / height}


def pose_header(photo: dict[str, float] | None, candidates: list[dict[str, float] | None]) -> str:
    """``v1;photo=+0.05,-2.1,0.38,0.36;1:+0.01,+1.0,+0.02,-0.01;2:na`` — the
    photo's values, then each delivered candidate's differences (turn, tilt,
    mouth, eye-mouth height), in delivered order. Changes nothing."""
    if photo is None:
        return "v1;status=unmeasured:photo-face"
    parts = [f"v1;photo={photo['yaw']:+.2f},{photo['roll']:+.1f},{photo['mouth']:.2f},{photo['height']:.2f}"]
    for number, found in enumerate(candidates, start=1):
        if found is None:
            parts.append(f"{number}:na")
            continue
        parts.append(f"{number}:{found['yaw'] - photo['yaw']:+.2f},{found['roll'] - photo['roll']:+.1f},"
                     f"{found['mouth'] - photo['mouth']:+.2f},{found['height'] - photo['height']:+.2f}")
    return ";".join(parts)


# --- R76: gaze direction against the photo (report only, estimate) ----------

GAZE_NOTE = 0.35        # sclera-asymmetry difference worth naming
GAZE_SIDE = 0.25        # |asymmetry| at or above which the eyes look to one side
GAZE_MIN_EYE_SPAN = 18  # eye-to-eye distance (px) below which gaze is not estimated


def eye_sclera_asymmetry(image: Any, centre: Any, span: float) -> float | None:
    """Where the eye's white shows around the iris, in a window centred on one
    eye landmark: (white right of the iris - white left) / all white. Negative
    when the iris sits toward the image's right (eyes looking right), positive
    toward the left, near 0 when looking ahead. An estimate from pixels only;
    None when the window is off the image or shows too little white."""
    import numpy as np

    try:
        cx, cy = float(centre[0]), float(centre[1])
    except (TypeError, ValueError, IndexError):
        return None
    if not (math.isfinite(cx) and math.isfinite(cy) and math.isfinite(span)):
        return None
    half_w, half_h = max(3, int(round(0.30 * span))), max(2, int(round(0.11 * span)))
    width, height = image.size
    left, top, right, bottom = int(round(cx)) - half_w, int(round(cy)) - half_h, int(round(cx)) + half_w + 1, int(round(cy)) + half_h + 1
    if left < 0 or top < 0 or right > width or bottom > height:
        return None
    window = np.asarray(image.convert("RGB").crop((left, top, right, bottom)), dtype=np.float32)
    lowest = window.min(axis=2)                      # white: high in every channel
    brightness = window.mean(axis=2)
    if float(brightness.max() - brightness.min()) < 40:
        return None                                  # closed or blurred eye: no contrast
    dark = brightness <= np.percentile(brightness, 20)
    white = (lowest >= np.percentile(lowest, 85)) & (lowest >= brightness.min() + 0.6 * (brightness.max() - brightness.min()))
    if int(dark.sum()) < 2 or int(white.sum()) < 4:
        return None
    columns = np.arange(window.shape[1], dtype=np.float32)[None, :].repeat(window.shape[0], axis=0)
    iris_x = float(columns[dark].mean())
    white_x = columns[white]
    right_side, left_side = float((white_x > iris_x + 0.5).sum()), float((white_x < iris_x - 0.5).sum())
    if right_side + left_side < 4:
        return None
    return (right_side - left_side) / (right_side + left_side)


def gaze_features(image: Any, points: Any) -> float | None:
    """Mean sclera asymmetry of the eyes that can be measured (see
    eye_sclera_asymmetry). None when no eye can be measured or the face is
    too small for the estimate."""
    try:
        (lx, ly), (rx, ry) = [(float(p[0]), float(p[1])) for p in list(points)[:2]]
    except (TypeError, ValueError, IndexError):
        return None
    span = math.hypot(rx - lx, ry - ly)
    if not math.isfinite(span) or span < GAZE_MIN_EYE_SPAN:
        return None
    found = [value for value in (eye_sclera_asymmetry(image, (lx, ly), span),
                                 eye_sclera_asymmetry(image, (rx, ry), span)) if value is not None]
    return sum(found) / len(found) if found else None


def gaze_header(photo: float | None, candidates: list[float | None]) -> str:
    """``v1;photo=-0.62;1:+0.05;2:na`` — the photo's estimate, then each
    delivered candidate's own estimate, in delivered order. Changes nothing."""
    if photo is None:
        return "v1;status=unmeasured:photo-eyes"
    parts = [f"v1;photo={photo:+.2f}"]
    for number, found in enumerate(candidates, start=1):
        parts.append(f"{number}:na" if found is None else f"{number}:{found:+.2f}")
    return ";".join(parts)


# --- R64: transitions at the edge of the redrawn head (report only) ----------

TRANSITION_ZONES = ("top", "left", "right", "bottom")   # hair, ear/cheek sides, chin and neck
TRANSITION_MIN_PIXELS = 40


def transition_zones(scene, candidate, head_box) -> dict[str, Any] | None:
    """Colour step across the head mask's edge, per zone, compared with the photo.

    For each zone the Lab median just inside the blend (mask fully on) minus the
    median just outside (photo kept) is taken in the candidate and in the photo;
    the zone's seam is the length of their difference (Lab units, 0 = the edge
    looks as it did). ``texture`` is the candidate's fine-detail level inside the
    edge band relative to outside, divided by the same ratio in the photo
    (1.0 = same grain; below 1 = smoother, plastic-looking skin). Zones with too
    few pixels inside the photo are unmeasured (None). Changes nothing."""
    import cv2
    import numpy as np
    scene_rgb, cand_rgb = np.asarray(scene.convert("RGB")), np.asarray(candidate.convert("RGB"))
    if scene_rgb.shape != cand_rgb.shape:
        return None
    height, width = scene_rgb.shape[:2]
    left, top, right, bottom = head_box
    x0, y0, x1, y1 = max(0, left), max(0, top), min(width, right), min(height, bottom)
    if x1 - x0 < 16 or y1 - y0 < 16:
        return None
    box_w, box_h = right - left, bottom - top
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    nx = (xx - left + 0.5 - box_w / 2) / (box_w * 0.47)
    ny = (yy - top + 0.5 - box_h * 0.50) / (box_h * 0.49)
    distance = np.sqrt(nx * nx + ny * ny)
    angle = np.degrees(np.arctan2(ny, nx))
    zone_of = {"top": (angle >= -135) & (angle < -45), "bottom": (angle >= 45) & (angle < 135),
               "right": (angle >= -45) & (angle < 45), "left": (angle >= 135) | (angle < -135)}
    inner = (distance >= 0.80) & (distance < 0.90)
    outer = (distance >= 1.00) & (distance < 1.10)
    lab = lambda rgb: cv2.cvtColor(rgb[y0:y1, x0:x1], cv2.COLOR_RGB2LAB).astype(np.float32)
    scene_lab, cand_lab = lab(scene_rgb), lab(cand_rgb)
    seams: dict[str, float | None] = {}
    for zone in TRANSITION_ZONES:
        a, b = inner & zone_of[zone], outer & zone_of[zone]
        if np.count_nonzero(a) < TRANSITION_MIN_PIXELS or np.count_nonzero(b) < TRANSITION_MIN_PIXELS:
            seams[zone] = None
            continue
        step_c = np.median(cand_lab[a], axis=0) - np.median(cand_lab[b], axis=0)
        step_o = np.median(scene_lab[a], axis=0) - np.median(scene_lab[b], axis=0)
        seams[zone] = round(float(np.linalg.norm(step_c - step_o)), 1)

    def detail(rgb):
        gray = cv2.cvtColor(rgb[y0:y1, x0:x1], cv2.COLOR_RGB2GRAY).astype(np.float32)
        return np.abs(cv2.Laplacian(gray, cv2.CV_32F, ksize=3))
    texture = None
    if np.count_nonzero(inner) >= TRANSITION_MIN_PIXELS and np.count_nonzero(outer) >= TRANSITION_MIN_PIXELS:
        dc, do = detail(cand_rgb), detail(scene_rgb)
        ratio_c = float(np.median(dc[inner])) / max(1e-3, float(np.median(dc[outer])))
        ratio_o = float(np.median(do[inner])) / max(1e-3, float(np.median(do[outer])))
        if ratio_o > 1e-3:
            texture = round(ratio_c / ratio_o, 2)
    return {"seams": seams, "texture": texture}


def transition_header(found: dict[str, Any] | None) -> str:
    """``v1;top=2.1;left=1.0;right=na;bottom=4.3;worst=bottom;texture=0.82`` or unmeasured."""
    if not found or all(found["seams"].get(zone) is None for zone in TRANSITION_ZONES):
        return "v1;status=unmeasured"
    seams = found["seams"]
    parts = [f"{zone}={'na' if seams.get(zone) is None else f'{seams[zone]:.1f}'}" for zone in TRANSITION_ZONES]
    worst = max((zone for zone in TRANSITION_ZONES if seams.get(zone) is not None), key=lambda zone: seams[zone])
    texture = found.get("texture")
    return ("v1;" + ";".join(parts) + f";worst={worst};texture="
            + ("na" if texture is None else f"{min(texture, 9.99):.2f}"))


# --- R62: other people's faces stay the photo's own pixels ---------------------

PROTECT_MAX_FACES = 8
PROTECT_MARGIN = 0.12      # feather outside another face's box, fraction of its larger side
PROTECT_SELF_MARGIN = 0.15  # the chosen face (and this much around it) is never restored


def clean_face_boxes(values: Any, width: float, height: float, scale: float = 1.0) -> list[dict[str, float]]:
    """Validated other-face boxes (pixels of the scene); bad entries are dropped, never raised."""
    boxes: list[dict[str, float]] = []
    if not isinstance(values, list):
        return boxes
    for value in values[:PROTECT_MAX_FACES]:
        if not isinstance(value, Mapping):
            continue
        try:
            x, y, w, h = (float(value[key]) * scale for key in ("x", "y", "width", "height"))
        except (KeyError, TypeError, ValueError):
            continue
        if not all(math.isfinite(v) for v in (x, y, w, h)) or w < 8 or h < 8:
            continue
        if x < -1 or y < -1 or x + w > width + 1 or y + h > height + 1:
            continue
        boxes.append({"x": x, "y": y, "width": w, "height": h})
    return boxes


def _overlap(a: Mapping[str, float], b: Mapping[str, float]) -> float:
    """Intersection over the smaller box."""
    ix = max(0.0, min(a["x"] + a["width"], b["x"] + b["width"]) - max(a["x"], b["x"]))
    iy = max(0.0, min(a["y"] + a["height"], b["y"] + b["height"]) - max(a["y"], b["y"]))
    smaller = min(a["width"] * a["height"], b["width"] * b["height"])
    return ix * iy / smaller if smaller > 0 else 0.0


def protection_mask(width: int, height: int, bounds: Mapping[str, float], others: list[Mapping[str, float]]):
    """(mask, used boxes): 1 where the photo's own pixels must come back (other
    people's faces, feathered outward), 0 on and around the chosen face. A box
    that is mostly the chosen face (a duplicate detection) is not protected."""
    import numpy as np
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)

    def box_weight(box, margin):
        dx = np.maximum(np.maximum(box["x"] - (xx + 0.5), (xx + 0.5) - (box["x"] + box["width"])), 0)
        dy = np.maximum(np.maximum(box["y"] - (yy + 0.5), (yy + 0.5) - (box["y"] + box["height"])), 0)
        distance = np.sqrt(dx * dx + dy * dy)
        return np.clip(1.0 - distance / max(1.0, margin), 0.0, 1.0)
    mask = np.zeros((height, width), np.float32)
    used = []
    for box in others:
        if _overlap(box, bounds) > 0.3:
            continue
        mask = np.maximum(mask, box_weight(box, PROTECT_MARGIN * max(box["width"], box["height"])))
        used.append(box)
    if used:
        # Another face's own box is always restored; only the feather outside it
        # gives way near the chosen face, and the chosen face's box itself never
        # changes back (a small overlap keeps the redraw there).
        side = max(bounds["width"], bounds["height"])
        grown = {"x": bounds["x"] - PROTECT_SELF_MARGIN * side, "y": bounds["y"] - PROTECT_SELF_MARGIN * side,
                 "width": bounds["width"] + 2 * PROTECT_SELF_MARGIN * side,
                 "height": bounds["height"] + 2 * PROTECT_SELF_MARGIN * side}
        core = mask >= 1.0
        mask = np.where(core, 1.0, mask * (1.0 - box_weight(grown, 0.10 * side)))
        mask *= 1.0 - (box_weight(bounds, 0.0) >= 1.0)
    return mask.astype(np.float32), used


def protect_other_faces(scene, images: list[bytes], bounds: Mapping[str, float],
                        others: list[Mapping[str, float]]) -> tuple[list[bytes], str]:
    """R62: put the photo's own pixels back on other people's faces in every
    candidate (product rule: other faces never change). Returns the images and
    ``v1;faces=N;changed=a,b;restored=K`` — ``changed`` is the largest mean
    difference (0-255) a candidate had inside each protected face before."""
    import numpy as np
    from PIL import Image
    original = np.asarray(scene.convert("RGB")).astype(np.float32)
    height, width = original.shape[:2]
    mask, used = protection_mask(width, height, bounds, others)
    if not used:
        return images, f"v1;faces=0;listed={len(others)}"
    changed = [0.0] * len(used)
    restored = 0
    out = []
    for png in images:
        with Image.open(io.BytesIO(png)) as opened:
            candidate = np.asarray(opened.convert("RGB")).astype(np.float32)
        if candidate.shape != original.shape:
            out.append(png)
            continue
        for index, box in enumerate(used):
            x0, y0 = max(0, int(box["x"])), max(0, int(box["y"]))
            x1, y1 = min(width, int(math.ceil(box["x"] + box["width"]))), min(height, int(math.ceil(box["y"] + box["height"])))
            if x1 > x0 and y1 > y0:
                diff = float(np.abs(candidate[y0:y1, x0:x1] - original[y0:y1, x0:x1]).mean())
                changed[index] = max(changed[index], diff)
        fixed = candidate * (1 - mask[:, :, None]) + original * mask[:, :, None]
        result = np.clip(np.rint(fixed), 0, 255).astype(np.uint8)
        if not np.array_equal(result, candidate.astype(np.uint8)):
            restored += 1
        buffer = io.BytesIO()
        Image.fromarray(result).save(buffer, "PNG")
        out.append(buffer.getvalue())
    return out, (f"v1;faces={len(used)};changed=" + ",".join(f"{value:.1f}" for value in changed)
                 + f";restored={restored}")


def outside_change(scene, candidate, box: tuple[int, int, int, int]) -> tuple[int, int] | None:
    """R69: pixels of a delivered candidate outside the redraw box that differ
    from the photo the engine received: (changed pixel count, largest channel
    difference 0-255). Product rule: both are 0. None when the sizes differ."""
    import numpy as np
    original = np.asarray(scene.convert("RGB")).astype(np.int16)
    found = np.asarray(candidate.convert("RGB")).astype(np.int16)
    if original.shape != found.shape:
        return None
    height, width = original.shape[:2]
    left, top, right, bottom = box
    outside = np.ones((height, width), bool)
    outside[max(0, top):min(height, bottom), max(0, left):min(width, right)] = False
    diff = np.abs(found - original).max(axis=2)[outside]
    if diff.size == 0:
        return 0, 0
    return int(np.count_nonzero(diff)), int(diff.max())


def redraw_box_header(scene_w: int, scene_h: int, box: tuple[int, int, int, int]) -> str:
    """R69: the head box the engine redrew, in the coordinates of the photo it
    received, so the browser can paste only that region into the photo at its
    own resolution: ``v1;scene=2048x1536;box=l,t,r,b;mask=ellipse``."""
    left, top, right, bottom = (int(value) for value in box)
    return f"v1;scene={int(scene_w)}x{int(scene_h)};box={left},{top},{right},{bottom};mask=ellipse"


def outside_header(changes: list[tuple[int, int] | None]) -> str:
    """R69: ``v1;candidates=N;changed=0;max=0`` over every delivered candidate,
    or ``v1;status=unmeasured:size`` when a candidate had another size."""
    if not changes or any(change is None for change in changes):
        return "v1;status=unmeasured:size"
    return (f"v1;candidates={len(changes)};changed={sum(change[0] for change in changes)}"
            f";max={max(change[1] for change in changes)}")


def decode_generated(raw: bytes) -> tuple[bytes, tuple[int, int]]:
    """Validate a generated image and return it as PNG with its size."""
    from PIL import Image
    try:
        with Image.open(io.BytesIO(raw)) as opened:
            if opened.format not in ("PNG", "JPEG", "WEBP"):
                raise GenerativeError("invalid-image", "Beklenmeyen görsel biçimi.")
            image = opened.convert("RGB")
    except GenerativeError:
        raise
    except Exception as error:
        raise GenerativeError("invalid-image", "Üretilen görsel okunamadı.") from error
    width, height = image.size
    if not (256 <= width <= 8192 and 256 <= height <= 8192):
        raise GenerativeError("invalid-image", "Üretilen görselin boyutu geçersiz.")
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue(), (width, height)


def rank_candidates(scores: list[float | None]) -> list[int]:
    """Indices by measured identity, best first; unmeasured candidates last."""
    measured = [index for index, value in enumerate(scores)
                if isinstance(value, (int, float)) and math.isfinite(value)]
    measured.sort(key=lambda index: (-scores[index], index))
    return measured + [index for index in range(len(scores)) if index not in measured]


def format_scores(scores: list[float | None]) -> str:
    return ",".join("" if not (isinstance(value, (int, float)) and math.isfinite(value)) else f"{value:.4f}"
                    for value in scores)


def format_errors(errors: list[str]) -> str:
    counts: dict[str, int] = {}
    for kind in errors:
        key = kind if kind in ERROR_CLASSES else "error"
        counts[key] = counts.get(key, 0) + 1
    return ",".join(f"{name}:{count}" for name, count in sorted(counts.items()))


# --- the job: generate N candidates, measure each against the 25 references ---

@dataclass
class GenerativeResult:
    image: bytes                      # best candidate, PNG
    headers: dict[str, str]
    candidates: list[tuple[bytes, float | None]]   # PNG and cosine, best first


def face_probe(scene_png_path: Path, bounds: Mapping[str, Any], out_path: Path) -> Path | None:
    """The selected face with context (largest face in the crop is the one meant)."""
    from PIL import Image
    try:
        x, y, w, h = (float(bounds[key]) for key in ("x", "y", "width", "height"))
    except (KeyError, TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in (x, y, w, h)) or w <= 0 or h <= 0:
        return None
    with Image.open(scene_png_path) as image:
        width, height = image.size
        cx, cy, side = x + w / 2, y + h / 2, max(w, h) * 2.0
        box = (max(0, round(cx - side / 2)), max(0, round(cy - side / 2)),
               min(width, round(cx + side / 2)), min(height, round(cy + side / 2)))
        if box[2] - box[0] < 32 or box[3] - box[1] < 32:
            return None
        image.convert("RGB").crop(box).save(out_path, "PNG")
    return out_path


def rescale_shadow(scene_path: Path, images: list[bytes], order: list[int], scales: list[float | None],
                   boxes: list[list[float] | None], crop_scores: list[float | None], crop: tuple[int, int, int, int],
                   bounds: Mapping[str, float], scene_w: int, scene_h: int, keep: list[int],
                   centroid: list[float], temp_dir: Path, measure_faces: Callable[..., Any]) -> str:
    """R58 shadow: shrink every candidate whose head is too large back to the
    photo's scale and measure identity and scale again on the same head crop.
    Changes no choice; one extra ArcFace call."""
    from PIL import Image
    limits = REDRAW_HEAD_SCALE
    head_box = redraw_boxes(scene_w, scene_h, bounds)[0]
    source = boxes[0]
    centre = lambda box: (crop[0] + (box[0] + box[2]) / 2, crop[1] + (box[1] + box[3]) / 2)
    targets: list[int] = []
    probes: list[Path] = []
    natural_before: list[float | None] = [None] * len(order)
    natural_after: list[float | None] = [None] * len(order)
    with Image.open(scene_path) as opened:
        scene = opened.convert("RGB")
    for rank, index in enumerate(order[:RESCALE_SHADOW_MAX]):
        scale, box = scales[rank], boxes[rank + 1]
        if scale is None or box is None or scale <= limits[1]:
            continue
        with Image.open(io.BytesIO(images[index])) as opened:
            original = opened.convert("RGB")
        fixed = rescale_head(scene, original, head_box, centre(source), centre(box), scale)
        natural_before[rank] = crop_naturalness(scene, original, crop, bounds)
        natural_after[rank] = crop_naturalness(scene, fixed, crop, bounds)
        path = temp_dir / f"rescaled-{rank + 1}.png"
        fixed.crop(crop).save(path, "PNG")
        targets.append(rank)
        probes.append(path)
    after = [None] * len(order)
    after_scales: list[float | None] = [None] * len(order)
    if probes:
        photo = temp_dir / "head-photo.png"
        answer = measure_faces(centroid, [photo, *probes])
        if answer is None or len(answer) not in (2, 3) or len(answer[1]) != len(probes) + 1:
            return "v1;status=unmeasured"
        status, measured = head_scales(answer[1][0], list(answer[1][1:]), bounds, crop)
        if status != "measured":
            return "v1;status=" + status
        for slot, rank in enumerate(targets):
            after[rank] = answer[0][slot + 1] if len(answer[0]) == len(probes) + 1 else None
            after_scales[rank] = measured[slot]
    return rescale_shadow_header(scales, crop_scores, after_scales, after, keep, limits, natural_before, natural_after)


def generate_and_verify(request: Mapping[str, Any], *, config: ProviderConfig, temp_dir: Path,
                        verify_references: Callable[[list[Path]], Mapping[str, Any]],
                        score: Callable[[list[float], list[Path]], list[float | None]],
                        progress: Callable[[int, str], None] = lambda *_: None,
                        call: Callable[[bytes, list[bytes], str, str, str], bytes] | None = None,
                        local_call: Callable[..., list[bytes]] | None = None,
                        release_gpu: Callable[[], None] = lambda: None,
                        workers: int = 3,
                        measure_faces: Callable[[list[float], list[Path]], Any] | None = None,
                        semantic_parser: Callable | None = None,
                        repair_parser: Callable | None = None) -> GenerativeResult:
    from concurrent.futures import ThreadPoolExecutor

    count = int(request["candidates"])
    size = str(request["imageSize"])
    if not 1 <= count <= MAX_CANDIDATES or size not in IMAGE_SIZES:
        raise ValueError("Aday sayısı veya görsel boyutu geçersiz.")
    progress(0, "kimlik referansları doğrulanıyor")
    reference_paths = []
    for index, raw in enumerate(request["references"], start=1):
        path = temp_dir / f"reference-{index:02d}.png"
        path.write_bytes(raw)
        reference_paths.append(path)
    report = verify_references(reference_paths)
    centroid = report.get("centroid") if isinstance(report, Mapping) else None
    if not centroid:
        raise RuntimeError("Referans kimliği ölçülemedi; aday doğrulaması yapılamaz.")

    scene_jpeg, (scene_w, scene_h) = encode_jpeg(request["target"], MAX_SCENE_EDGE)
    references = [encode_jpeg(raw, MAX_REFERENCE_EDGE)[0] for raw in request["generative_references"]]
    if not MIN_REFERENCES <= len(references) <= MAX_REFERENCES:
        raise ValueError(f"{MIN_REFERENCES}–{MAX_REFERENCES} referans fotoğraf gerekli.")
    # The browser measured the face on the photo it sent; scale it to the scene.
    original_size = request.get("targetSize") or {}
    scale = 1.0
    try:
        scale = scene_w / float(original_size.get("width") or scene_w)
    except (TypeError, ValueError, ZeroDivisionError):
        scale = 1.0
    bounds = {key: float(value) * scale for key, value in (request.get("faceBounds") or {}).items()
              if key in ("x", "y", "width", "height") and isinstance(value, (int, float))}
    scene_path = temp_dir / "scene.png"
    from PIL import Image
    with Image.open(io.BytesIO(scene_jpeg)) as image:
        image.save(scene_path, "PNG")
    probe = face_probe(scene_path, bounds, temp_dir / "scene-face.png") if len(bounds) == 4 else None
    before = score(centroid, [probe])[0] if probe is not None else None

    prompt = build_prompt(request.get("instruction", ""))
    if config.provider == "local":
        extra = clean_instruction(request.get("instruction", ""))
        prompt = LOCAL_PROMPT + (f" Also: {extra}" if extra else "")
    aspect = nearest_aspect(scene_w, scene_h)
    if call is None:
        def call(scene: bytes, refs: list[bytes], text: str, ratio: str, image_size: str) -> bytes:
            if config.provider == "gemini":
                return generate_gemini(config, scene, refs, text, ratio, image_size)
            return generate_openai(config, scene, refs, text, openai_size(scene_w, scene_h))
    progress(1, f"{config.provider} · {count} aday üretiliyor")
    errors: list[str] = []
    images: list[bytes] = []
    finished = 0
    local_report: dict[str, Any] = {}

    def one(_index: int) -> bytes:
        return call(scene_jpeg, references, prompt, aspect, size)
    if config.provider == "local":
        if len(bounds) != 4:
            raise ValueError("Yerel yeniden üretim için yüz konumu gerekli.")
        # Reference crops as sent (PNG/JPEG); one model load for every seed.
        local = local_call or generate_local
        release_gpu()  # the ArcFace scorer must not hold VRAM FLUX needs
        attempt = int(request.get("attempt") or 0)
        extra: dict[str, Any] = {"attempt": attempt} if attempt else {}
        if local_call is None:
            extra["report"] = local_report
        for png in local(scene_jpeg, list(request["generative_references"]), bounds, count, prompt, **extra):
            images.append(decode_generated(png)[0])
        progress(1 + count, f"yerel · {count} aday tamamlandı")
    else:
        with ThreadPoolExecutor(max_workers=max(1, min(workers, count))) as pool:
            futures = [pool.submit(one, index) for index in range(count)]
            for future in futures:
                try:
                    png, _ = decode_generated(future.result())
                    images.append(png)
                except GenerativeError as error:
                    errors.append(error.kind)
                except Exception:  # a provider bug must not hide the other candidates
                    errors.append("error")
                finished += 1
                progress(1 + finished, f"{config.provider} · aday {finished}/{count} tamamlandı")
    if not images:
        kinds = sorted(set(errors)) or ["no-image"]
        raise GenerativeError(kinds[0], "Hiçbir aday üretilemedi.")

    protect_header = ""
    others = clean_face_boxes(request.get("protectFaces"), scene_w, scene_h, scale)
    if others and len(bounds) == 4:
        try:
            with Image.open(scene_path) as opened:
                images, protect_header = protect_other_faces(opened.convert("RGB"), images, bounds, others)
        except Exception as error:  # the candidates stay as generated; the header says why
            protect_header = f"v1;status=error:{type(error).__name__}"[:60]
    elif request.get("protectFaces") is not None:
        protect_header = "v1;faces=0;listed=0"

    progress(count + 1, "adaylar 25 referansla ölçülüyor")
    paths = []
    for index, png in enumerate(images, start=1):
        path = temp_dir / f"candidate-{index}.png"
        path.write_bytes(png)
        paths.append(path)
    scores = list(score(centroid, paths))
    if len(scores) != len(paths):
        scores = [None] * len(paths)
    order = rank_candidates(scores)
    if all(scores[index] is None for index in order):
        raise RuntimeError("Üretilen adayların hiçbirinde yüz doğrulanamadı.")
    gate_headers: dict[str, str] = {}
    if config.provider == "local":
        gate_status, ranked_scales = "unmeasured:no-measure", [None] * len(order)
        face_points: list | None = None
        crop = head_search_box(scene_w, scene_h, bounds)
        if crop is None:
            gate_status = "unmeasured:no-bounds"
        elif measure_faces is not None:
            probes = []
            for index, png in [(-1, None), *[(i, images[i]) for i in order]]:
                path = temp_dir / ("head-photo.png" if index < 0 else f"head-candidate-{index + 1}.png")
                with Image.open(scene_path if png is None else io.BytesIO(png)) as image:
                    image.convert("RGB").crop(crop).save(path, "PNG")
                probes.append(path)
            try:
                answer = measure_faces(centroid, probes)
            except Exception:  # a measuring problem must not fail the redraw itself
                answer = None
            if answer is not None and len(answer) in (2, 3) and len(answer[1]) == len(probes):
                boxes = list(answer[1])
                if len(answer) == 3 and len(answer[2]) == len(probes):
                    face_points = list(answer[2])
                gate_status, ranked_scales = head_scales(boxes[0], boxes[1:], bounds, crop)
                crop_scores = list(answer[0])[1:] if len(answer[0]) == len(probes) else [None] * len(order)
        keep, counts = head_gate(gate_status, ranked_scales)
        rescale_header = ""
        if (gate_status == "measured" and measure_faces is not None
                and os.environ.get("RETAKE_REDRAW_RESCALE_SHADOW", "1") != "0"):
            try:
                rescale_header = rescale_shadow(scene_path, images, order, ranked_scales, boxes, crop_scores, crop,
                                                bounds, scene_w, scene_h, keep, centroid, temp_dir, measure_faces)
            except Exception as error:  # shadow evidence must never fail the redraw
                rescale_header = f"v1;status=error:{type(error).__name__}"[:60]
        gate_headers = {
            "X-Retake-Redraw-Engine-Scales": format_head_scales(ranked_scales),
            "X-Retake-Redraw-Engine-Gate": (gate_status if gate_status != "measured" else "measured")
            + ";" + ",".join(f"{name}:{value}" for name, value in counts.items()),
            "X-Retake-Redraw-Output-Aspect": (f"{local_report['output_aspect']:.4f}"
                                              if isinstance(local_report.get("output_aspect"), float) else ""),
            "X-Retake-Redraw-Rescale-Shadow": rescale_header[:300],
        }
        if not keep:
            raise GenerativeError("head-size", "Yeniden çizilen adayların hiçbirinde baş fotoğraf ölçeğinde değildi; "
                                  "ekrandaki sonuç korunuyor.", headers=gate_headers)
        order = [order[index] for index in keep]
        # R88: at most one donor proposal, only after explicit remove request
        # and local experimental enablement. A rejection never changes bytes.
        eyewear_status = "off"
        if repair_parser is not None and request.get("eyewearRemove") is True:
            eyewear_status = "unmeasured"
            if gate_status=="measured" and face_points is not None and len(order)>=2:
                try:
                    first,second=order[:2]
                    with Image.open(io.BytesIO(images[first])) as opened:
                        incumbent=opened.convert("RGB")
                    with Image.open(io.BytesIO(images[second])) as opened:
                        donor=opened.convert("RGB")
                    proposed,eyewear_status=checked_eyewear_repair(
                        incumbent,donor,bounds,redraw_boxes(scene_w,scene_h,bounds)[0],others,
                        centroid=centroid,old_score=scores[first],old_crop_score=crop_scores[keep[0]],
                        source_box=boxes[0],crop=crop,target_points=face_points[keep[0]+1],
                        target_box=boxes[keep[0]+1],donor_points=face_points[keep[1]+1],
                        donor_box=boxes[keep[1]+1],score=score,measure_faces=measure_faces,
                        parser=repair_parser,temp_dir=temp_dir)
                    if proposed is not None:
                        png,full_score,crop_score,box,points,new_scale=proposed
                        images[first],scores[first]=png,full_score
                        crop_scores[keep[0]],boxes[keep[0]+1]=crop_score,box
                        face_points[keep[0]+1]=points
                        ranked_scales[keep[0]]=new_scale
                        gate_headers["X-Retake-Redraw-Engine-Scales"]=format_head_scales(ranked_scales)
                except Exception:
                    eyewear_status="error"
        gate_headers["X-Retake-Redraw-Eyewear-Repair"]="v1;status="+eyewear_status
        # R84: verify the experimental repair before committing bytes and
        # before computing final candidate pose, gaze, proportion and tone evidence.
        tone_text = ""
        repair_status = "off"
        try:
            with Image.open(scene_path) as opened:
                scene_image = opened.convert("RGB")
            first = order[0]
            with Image.open(io.BytesIO(images[first])) as opened:
                chosen = opened.convert("RGB")
            drift = tone_drift(scene_image, chosen, bounds)
            applied, after = False, None
            if ((request.get("calibrationVariant") == "tone" if request.get("calibrationVariant") is not None
                 else os.environ.get("RETAKE_REDRAW_TONE_MATCH") == "1") and eyewear_status != "accepted"):
                repair_status = "not-needed"
                if drift is None:
                    repair_status = "unmeasured"
                elif TONE_MATCH_MIN <= max(abs(drift[0]), abs(drift[1])) <= TONE_MATCH_LIMIT:
                    if gate_status != "measured":
                        repair_status = "unmeasured"
                    else:
                        proposal, repair_status = checked_tone_repair(
                            scene_image, chosen, bounds, drift, redraw_boxes(scene_w, scene_h, bounds)[0],
                            others, centroid=centroid, old_score=scores[first], old_crop_score=crop_scores[keep[0]],
                            source_box=boxes[0], crop=crop, score=score, measure_faces=measure_faces, temp_dir=temp_dir)
                        if proposal is not None:
                            png, full_score, crop_score, box, points, after, new_scale = proposal
                            images[first], scores[first] = png, full_score
                            crop_scores[keep[0]], boxes[keep[0]+1] = crop_score, box
                            ranked_scales[keep[0]] = new_scale
                            if face_points is not None:
                                face_points[keep[0]+1] = points
                            gate_headers["X-Retake-Redraw-Engine-Scales"] = format_head_scales(ranked_scales)
                            applied = True
                elif max(abs(drift[0]), abs(drift[1])) > TONE_MATCH_LIMIT:
                    repair_status = "out-of-range"
            tone_text = tone_header(drift, applied, after)
        except Exception:
            repair_status = "error"
            tone_text = "v1;status=unmeasured"
        gate_headers["X-Retake-Redraw-Tone"] = tone_text
        gate_headers["X-Retake-Redraw-Tone-Repair"] = "v1;status=" + repair_status
        grain_status="off"
        grain_gain=None
        if request.get("calibrationVariant")=="grain" or (request.get("calibrationVariant") is None and os.environ.get("RETAKE_REDRAW_GRAIN_REPAIR")=="1"):
            grain_status="unmeasured"
            if gate_status=="measured" and face_points is not None and eyewear_status!="accepted" and repair_status!="accepted":
                try:
                    first=order[0]
                    with Image.open(scene_path) as opened:
                        scene_image=opened.convert("RGB")
                    with Image.open(io.BytesIO(images[first])) as opened:
                        incumbent=opened.convert("RGB")
                    proposal,grain_status=checked_grain_repair(scene_image,incumbent,bounds,
                        redraw_boxes(scene_w,scene_h,bounds)[0],others,centroid=centroid,
                        old_score=scores[first],old_crop_score=crop_scores[keep[0]],source_box=boxes[0],
                        crop=crop,old_box=boxes[keep[0]+1],old_points=face_points[keep[0]+1],
                        score=score,measure_faces=measure_faces,temp_dir=temp_dir)
                    if proposal is not None:
                        png,full_score,crop_score,box,points,new_scale,grain_gain=proposal
                        images[first],scores[first]=png,full_score
                        crop_scores[keep[0]],boxes[keep[0]+1]=crop_score,box
                        face_points[keep[0]+1]=points
                        ranked_scales[keep[0]]=new_scale
                        gate_headers["X-Retake-Redraw-Engine-Scales"]=format_head_scales(ranked_scales)
                except Exception:
                    grain_status="error"
        gate_headers["X-Retake-Redraw-Grain-Repair"]="v1;status="+grain_status
        if grain_gain is not None:
            gate_headers["X-Retake-Redraw-Grain-Gain"]=f"v1;before={grain_gain[0]:.1f};after={grain_gain[1]:.1f}"
        multi_header = ""
        if (gate_status == "measured" and crop is not None
                and os.environ.get("RETAKE_REDRAW_MULTI_METRIC_SHADOW", "1") != "0"):
            try:
                with Image.open(scene_path) as opened:
                    scene_image = opened.convert("RGB")
                naturals = []
                for index in order[:RESCALE_SHADOW_MAX]:
                    with Image.open(io.BytesIO(images[index])) as opened:
                        naturals.append(crop_naturalness(scene_image, opened.convert("RGB"), crop, bounds))
                kept = keep[:RESCALE_SHADOW_MAX]
                multi_header = multi_metric_header([scores[index] for index in order[:RESCALE_SHADOW_MAX]],
                                                   [ranked_scales[index] for index in kept], naturals)
            except Exception as error:  # shadow evidence must never fail the redraw
                multi_header = f"v1;status=error:{type(error).__name__}"[:60]
        gate_headers["X-Retake-Redraw-Multi-Metric"] = multi_header[:300]
        # R65 (report only): head turn, tilt, mouth width and eye-mouth height against the photo.
        try:
            if face_points is None:
                pose_text = "v1;status=unmeasured:no-landmarks"
            else:
                ranked = face_points[1:]
                pose_text = pose_header(pose_features(face_points[0], boxes[0]),
                                        [pose_features(ranked[index], boxes[1:][index]) for index in keep[:RESCALE_SHADOW_MAX]])
        except Exception as error:  # evidence must never fail the redraw
            pose_text = f"v1;status=error:{type(error).__name__}"[:60]
        gate_headers["X-Retake-Redraw-Pose"] = pose_text[:300]
        # R76 (report only): where the eyes look, from the white around the iris.
        try:
            if face_points is None:
                gaze_text = "v1;status=unmeasured:no-landmarks"
            else:
                with Image.open(scene_path) as opened:
                    photo_crop = opened.convert("RGB").crop(crop)
                gaze_found = []
                for index in keep[:RESCALE_SHADOW_MAX]:
                    with Image.open(io.BytesIO(images[order[keep.index(index)]])) as opened:
                        gaze_found.append(gaze_features(opened.convert("RGB").crop(crop), face_points[1:][index]))
                gaze_text = gaze_header(gaze_features(photo_crop, face_points[0]), gaze_found)
        except Exception as error:  # evidence must never fail the redraw
            gaze_text = f"v1;status=error:{type(error).__name__}"[:60]
        gate_headers["X-Retake-Redraw-Gaze"] = gaze_text[:300]
        # R68 (report only): face width/height and eye span against the photo.
        try:
            if gate_status != "measured":
                proportion_text = f"v1;status={gate_status}"[:60]
            else:
                marks = face_points if face_points is not None else [None] * len(boxes)
                found = [face_proportions(boxes[1:][index], marks[1:][index]) if ranked_scales[index] is not None
                         else None for index in keep[:RESCALE_SHADOW_MAX]]
                proportion_text = proportion_header(face_proportions(boxes[0], marks[0]), found)
        except Exception as error:  # evidence must never fail the redraw
            proportion_text = f"v1;status=error:{type(error).__name__}"[:60]
        gate_headers["X-Retake-Redraw-Proportions"] = proportion_text[:300]
    best = order[0]
    if config.provider == "local":
        worker_times = local_report.get("worker_timings")
        gate_headers["X-Retake-Redraw-Worker-Timing"] = ("v1;" + ";".join(f"{k}={v:.3f}" for k,v in worker_times.items())
            if worker_times is not None else "v1;status=unmeasured")
        with Image.open(scene_path) as opened:
            scene_image = opened.convert("RGB")
        # R64 (report only): colour step at the head edge per zone, and grain, against the photo.
        try:
            with Image.open(io.BytesIO(images[best])) as opened:
                delivered = opened.convert("RGB")
            transition_text = transition_header(transition_zones(scene_image, delivered,
                                                                 redraw_boxes(scene_w, scene_h, bounds)[0]))
        except Exception as error:  # evidence must never fail the redraw
            transition_text = f"v1;status=error:{type(error).__name__}"[:60]
        gate_headers["X-Retake-Redraw-Transitions"] = transition_text
        # R66 (report only): brightness, side light and shadow depth on the face against the photo.
        try:
            light_text = light_header(light_drift(scene_image, delivered, bounds))
        except Exception as error:  # evidence must never fail the redraw
            light_text = f"v1;status=error:{type(error).__name__}"[:60]
        gate_headers["X-Retake-Redraw-Light"] = light_text
        # R73: per-candidate pixel measurements, after optional tone match.
        # Never change selection or claim that eyewear has been removed.
        try:
            values = [None] * len(order)
            original = None
            if gate_status == "measured" and face_points is not None:
                with Image.open(scene_path) as opened:
                    original = periocular_dark_lines(opened, face_points[0], boxes[0], crop[:2])
                for slot, (index, rank) in enumerate(zip(order, keep)):
                    with Image.open(io.BytesIO(images[index])) as opened:
                        values[slot] = periocular_dark_lines(opened, face_points[rank+1], boxes[rank+1], crop[:2])
            gate_headers["X-Retake-Redraw-Eyewear-Shadow"] = eyewear_shadow_header(original, values)
        except Exception:
            gate_headers["X-Retake-Redraw-Eyewear-Shadow"] = "v1;mode=shadow;photo=na"
        # R86: actual semantic model masks, optional and local. Report only
        # counts in the aligned face; absence of a glasses label proves nothing.
        if semantic_parser is not None:
            try:
                try:
                    from .semantic_head_parser import semantic_header
                except ImportError:
                    from semantic_head_parser import semantic_header
                photo_semantic, candidate_semantics = None, [None]*len(order)
                if gate_status == "measured" and face_points is not None:
                    photo_semantic = semantic_parser(scene_image.crop(crop), face_points[0])
                    for slot, (index, rank) in enumerate(zip(order, keep)):
                        with Image.open(io.BytesIO(images[index])) as opened:
                            candidate_semantics[slot] = semantic_parser(opened.convert("RGB").crop(crop), face_points[rank+1])
                gate_headers["X-Retake-Redraw-Semantic"] = semantic_header(photo_semantic,candidate_semantics)
            except Exception:
                gate_headers["X-Retake-Redraw-Semantic"] = "v1;status=unmeasured"
        # R69 (report only): the redrawn box for the browser's full-resolution paste,
        # and proof that nothing outside it changed in any delivered candidate.
        try:
            head_box = redraw_boxes(scene_w, scene_h, bounds)[0]
            gate_headers["X-Retake-Redraw-Box"] = redraw_box_header(scene_w, scene_h, head_box)
            changes = []
            for index in order:
                with Image.open(io.BytesIO(images[index])) as opened:
                    changes.append(outside_change(scene_image, opened.convert("RGB"), head_box))
            gate_headers["X-Retake-Redraw-Outside"] = outside_header(changes)
        except Exception as error:  # evidence must never fail the redraw
            gate_headers["X-Retake-Redraw-Outside"] = f"v1;status=error:{type(error).__name__}"[:60]
    level = report.get("photo_level_similarity")
    price = price_per_image(config.provider, config.model, size)
    headers = {
        "X-Retake-Edit-Mode": "generative",
        "X-Retake-Generative-Provider": config.provider,
        "X-Retake-Generative-Model": config.model,
        "X-Retake-Generative-Requested": str(count),
        "X-Retake-Generative-Delivered": str(len(order)),
        "X-Retake-Generative-Scores": format_scores([scores[index] for index in order]),
        "X-Retake-Generative-Errors": format_errors(errors),
        "X-Retake-Generative-References": str(len(references)),
        "X-Retake-Generative-Size": (size if config.provider == "gemini" else "head-region"
                                     if config.provider == "local" else openai_size(scene_w, scene_h)),
        "X-Retake-Generative-Aspect": aspect if config.provider == "gemini" else "",
        "X-Retake-Generative-Region": "head-in-body" if config.provider == "local" else "full",
        "X-Retake-Generative-Instruction": "on" if clean_instruction(request.get("instruction", "")) else "off",
        "X-Retake-Generative-Attempt": str(int(request.get("attempt") or 0)) if config.provider == "local" else "",
        "X-Retake-Generative-Cost": "" if not price else f"{price * len(images):.3f}",
        "X-Retake-Similarity": "" if scores[best] is None else f"{scores[best]:.4f}",
        "X-Retake-Similarity-Before": "" if before is None else f"{before:.4f}",
        "X-Retake-Identity-Photo-Level": "" if level is None else str(level),
        "X-Retake-Identity-Median-Similarity": str(report.get("median_similarity", "")),
        "X-Retake-Identity-Pixel-Scope": "generated-full-image",
        **gate_headers,
        "X-Retake-Redraw-Protected-Faces": protect_header[:200],
    }
    return GenerativeResult(images[best], headers, [(images[index], scores[index]) for index in order])
