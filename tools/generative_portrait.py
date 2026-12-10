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

PROVIDERS = ("gemini", "openai")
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
                 "no-image", "invalid-image", "too-large", "error")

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
    "distance, lens, light direction, colours and time of day. Head angle, gaze and expression may "
    "follow the scene naturally. The result must look like an untouched camera photograph: real "
    "skin texture with pores and fine hairs, natural light falloff, the same sharpness, focus and "
    "noise as the rest of the image, no retouching, no beautification, no plastic skin, no text, "
    "no watermark, no collage, no split screen."
)


class GenerativeError(RuntimeError):
    """A provider call failed; `kind` is one of ERROR_CLASSES (header-safe)."""

    def __init__(self, kind: str, message: str = ""):
        super().__init__(message or kind)
        self.kind = kind if kind in ERROR_CLASSES else "error"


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


def provider_config(provider: str, env: Mapping[str, str] | None = None,
                    env_files: list[Path] | None = None) -> ProviderConfig | None:
    if provider not in PROVIDERS:
        return None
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


def generate_and_verify(request: Mapping[str, Any], *, config: ProviderConfig, temp_dir: Path,
                        verify_references: Callable[[list[Path]], Mapping[str, Any]],
                        score: Callable[[list[float], list[Path]], list[float | None]],
                        progress: Callable[[int, str], None] = lambda *_: None,
                        call: Callable[[bytes, list[bytes], str, str, str], bytes] | None = None,
                        workers: int = 3) -> GenerativeResult:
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

    def one(_index: int) -> bytes:
        return call(scene_jpeg, references, prompt, aspect, size)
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
    best = order[0]
    level = report.get("photo_level_similarity")
    price = price_per_image(config.provider, config.model, size)
    headers = {
        "X-Retake-Edit-Mode": "generative",
        "X-Retake-Generative-Provider": config.provider,
        "X-Retake-Generative-Model": config.model,
        "X-Retake-Generative-Requested": str(count),
        "X-Retake-Generative-Delivered": str(len(images)),
        "X-Retake-Generative-Scores": format_scores([scores[index] for index in order]),
        "X-Retake-Generative-Errors": format_errors(errors),
        "X-Retake-Generative-References": str(len(references)),
        "X-Retake-Generative-Size": size if config.provider == "gemini" else openai_size(scene_w, scene_h),
        "X-Retake-Generative-Aspect": aspect if config.provider == "gemini" else "",
        "X-Retake-Generative-Instruction": "on" if clean_instruction(request.get("instruction", "")) else "off",
        "X-Retake-Generative-Cost": "" if price is None else f"{price * len(images):.3f}",
        "X-Retake-Similarity": "" if scores[best] is None else f"{scores[best]:.4f}",
        "X-Retake-Similarity-Before": "" if before is None else f"{before:.4f}",
        "X-Retake-Identity-Photo-Level": "" if level is None else str(level),
        "X-Retake-Identity-Median-Similarity": str(report.get("median_similarity", "")),
        "X-Retake-Identity-Pixel-Scope": "generated-full-image",
    }
    return GenerativeResult(images[best], headers, [(images[index], scores[index]) for index in order])
