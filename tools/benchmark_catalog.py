"""R105: the local benchmark catalog. Personal photos never leave this computer.

When the user picks a scenario in the web app ("Test kataloğuna kaydet"), the
local engine stores the exact request bytes the browser sent (scene photo,
reference crops, appearance profile, metadata) under ``~/.retake/benchmark``.
``tools/retake_benchmark.py`` later replays those bytes against the local
engine, so every engine revision is measured on identical input without the
user preparing the photo again. Reports built from the results carry numeric
engine headers only: no photos, file names, paths, EXIF or GPS.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from email import policy
from email.parser import BytesParser
from pathlib import Path
import re
import time
from typing import Any, Callable
import uuid

SCENARIOS = {
    "kar": "Kar fotoğrafı",
    "scooter": "Scooter fotoğrafı",
    "ayna-tisortsuz": "Tişörtsüz ayna fotoğrafı",
    "ayna-pembe-sac": "Pembe saçlı ayna fotoğrafı",
    "gece": "Gece fotoğrafı",
    "kafe": "Kafe fotoğrafı",
    "koltuk": "Koltuk fotoğrafı",
    "paris-gozluk": "Güneş gözlüklü fotoğraf",
    "plaj-sac": "Plaj (saç farkı) fotoğrafı",
    "onden": "Tam önden fotoğraf",
    "profil": "Profil fotoğrafı",
    "sert-gunes": "Sert güneş fotoğrafı",
    "sakalli": "Sakallı fotoğraf",
    "gulumseme": "Gülümseyen fotoğraf",
    "kapali-agiz": "Kapalı ağız fotoğrafı",
    "uzak": "Uzak çekim fotoğrafı",
    "kucuk-yuz": "Küçük yüzlü fotoğraf",
    "yuksek-cozunurluk": "Yüksek çözünürlüklü fotoğraf",
    "kismi-ortulme": "Yüzü kısmen örtülü fotoğraf",
    "karmasik-arka-plan": "Karmaşık arka planlı fotoğraf",
    "diger": "Diğer fotoğraf",
}
REPLAY_HEADER = "X-Retake-Benchmark-Replay"
# R115: a scenario can hold a face-swap capture and a local FLUX redraw
# capture side by side; old catalogs (request.bin/case.json) stay readable.
KINDS = {"swap": ("request.bin", "case.json"), "redraw": ("redraw.bin", "redraw.json")}
KIND_LABELS = {"swap": "yüz değiştirme", "redraw": "yerel FLUX yeniden çizim"}
MAX_CASE_BYTES = 180 * 1024 * 1024
MAX_CATALOG_BYTES = 2 * 1024 * 1024 * 1024
DEPTHS = ("standard", "deep", "max")
REVISION = re.compile(r"portrait-quality-\d{8}-r\d{1,4}")

# Engine headers that carry each program feature's evidence. R68 face
# geometry is measured in the browser and R103/R104 are not built yet, so a
# missing header is reported as "not measured", never as a pass.
FEATURES = (
    ("R58 baş ölçeği", "x-retake-redraw-rescale-shadow"),
    ("R76 bakış", "x-retake-redraw-gaze"),
    ("R95 gren", "x-retake-grain-match"),
    ("R97 göz açıklığı", "x-retake-eye-height"),
    ("R98 ağız", "x-retake-mouth-alignment"),
    ("R99 gerçekçilik çökmesi", "x-retake-realism-crash"),
    ("R100 ten farkı", "x-retake-tone-drift"),
    ("R101 RAM kaynağı", "x-retake-resources"),
    ("R102 adaptif tur", "x-retake-adaptive-rounds"),
    ("R103 aşama darboğazı", "x-retake-stage-resources"),
    ("R104 bellek bütçesi", "x-retake-memory-budget"),
    ("R106 çok ölçütlü kalite", "x-retake-multi-objective"),
    ("R107 bakış yönü", "x-retake-gaze-shift"),
    ("R108 dudak ve diş tonu", "x-retake-lip-tone"),
    ("R109 sakal tonu", "x-retake-beard-tone"),
    ("R110 sahne ışığı", "x-retake-scene-light"),
    ("R111 model yeniden yükleme", "x-retake-realism-reload"),
    ("R112 kimlik sınırları", "x-retake-identity-limit"),
    ("R113 öz düzeltme", "x-retake-self-correction"),
    ("R114 adaptif bitirme", "x-retake-adaptive-profile"),
    ("Aşama süreleri", "x-retake-stage-timing"),
)
BOUNDS = ("gpu", "cpu", "memory", "wait", "mixed", "few")


def stage_bottlenecks(value: Any) -> dict[str, dict[str, Any]]:
    """R103: ``{stage: {"bound": …, "gpu": %, "idle": %, "cpu": %, "n": samples}}`` from
    X-Retake-Stage-Resources; unknown or malformed parts are skipped."""
    out: dict[str, dict[str, Any]] = {}
    for key, item in _fields(value).items():
        if key in ("gpu_idle", "samples", "interval", "status") or not re.fullmatch(r"[a-z][a-z-]{0,23}", key):
            continue
        parts = dict(piece.partition(":")[::2] for piece in item.split(",") if ":" in piece)
        if parts.get("bound") not in BOUNDS:
            continue
        out[key] = {"bound": parts["bound"], "gpu": _number(parts.get("gpu"), 0, 100),
                    "idle": _number(parts.get("idle"), 0, 100), "cpu": _number(parts.get("cpu"), 0, 100),
                    "n": _number(parts.get("n"), 0, 10 ** 6)}
        if len(out) >= 12:
            break
    return out


def catalog_root(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".retake" / "benchmark"


def valid_case(value: Any) -> str | None:
    return value if isinstance(value, str) and value in SCENARIOS else None


def _case_dir(root: Path, slug: str) -> Path:
    if valid_case(slug) is None:
        raise ValueError("unknown scenario")
    return root / "cases" / slug


def _kind_files(kind: str) -> tuple[str, str]:
    if kind not in KINDS:
        raise ValueError("unknown capture kind")
    return KINDS[kind]


def _catalog_bytes(root: Path, skip: str, kind: str = "swap") -> int:
    total = 0
    for item_kind, (request_name, _) in KINDS.items():
        for item in (root / "cases").glob("*/" + request_name):
            if item.parent.name == skip and item_kind == kind:
                continue
            try:
                total += item.stat().st_size
            except OSError:
                pass
    return total


def save_case(slug: str, body: bytes, content_type: str, *, revision: str | None, depth: Any,
              root: Path | None = None, clock: Callable[[], float] = time.time, kind: str = "swap") -> str:
    """Store one scenario's request. Returns ``saved`` or ``refused:<reason>``.

    Replaces only the same scenario's earlier capture of the same kind; never
    deletes another scenario or the other kind to make room."""
    if valid_case(slug) is None:
        return "refused:scenario"
    if kind not in KINDS:
        return "refused:kind"
    if not isinstance(body, (bytes, bytearray)) or not 0 < len(body) <= MAX_CASE_BYTES:
        return "refused:size"
    if not isinstance(content_type, str) or not content_type.lower().startswith("multipart/form-data;") or len(content_type) > 200:
        return "refused:content-type"
    root = root or catalog_root()
    if _catalog_bytes(root, slug, kind) + len(body) > MAX_CATALOG_BYTES:
        return "refused:catalog-full"
    request_name, info_name = _kind_files(kind)
    folder = _case_dir(root, slug)
    folder.mkdir(parents=True, exist_ok=True)
    info = {"slug": slug, "label": SCENARIOS[slug], "kind": kind,
            "captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(clock())),
            "engine_revision": revision if isinstance(revision, str) and REVISION.fullmatch(revision) else None,
            "depth": depth if depth in DEPTHS else None, "bytes": len(body),
            "sha256": hashlib.sha256(body).hexdigest(), "content_type": content_type}
    token = uuid.uuid4().hex
    request_tmp, info_tmp = folder / f".request-{token}.tmp", folder / f".case-{token}.tmp"
    try:
        request_tmp.write_bytes(bytes(body))
        info_tmp.write_text(json.dumps(info, ensure_ascii=True), encoding="utf-8")
        os.replace(request_tmp, folder / request_name)
        os.replace(info_tmp, folder / info_name)
    finally:
        for leftover in (request_tmp, info_tmp):
            try:
                leftover.unlink()
            except OSError:
                pass
    return "saved"


def _read_info(folder: Path, kind: str = "swap") -> dict[str, Any] | None:
    try:
        info = json.loads((folder / _kind_files(kind)[1]).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(info, dict) or valid_case(info.get("slug")) != folder.name:
        return None
    if info.get("kind", "swap") != kind:
        return None
    return info


def list_cases(root: Path | None = None, kind: str = "swap") -> list[dict[str, Any]]:
    root = root or catalog_root()
    request_name, _ = _kind_files(kind)
    rows = []
    for slug in SCENARIOS:
        info = _read_info(root / "cases" / slug, kind)
        if info is None or not (root / "cases" / slug / request_name).is_file():
            continue
        rows.append({"slug": slug, "label": SCENARIOS[slug], "kind": kind, "captured_at": info.get("captured_at"),
                     "engine_revision": info.get("engine_revision"), "depth": info.get("depth"),
                     "megabytes": round(int(info.get("bytes") or 0) / 1048576, 1)})
    return rows


def load_case(slug: str, root: Path | None = None, kind: str = "swap") -> tuple[bytes, str, dict[str, Any]]:
    folder = _case_dir(root or catalog_root(), slug)
    info = _read_info(folder, kind)
    if info is None:
        raise ValueError("scenario not captured")
    body = (folder / _kind_files(kind)[0]).read_bytes()
    if len(body) > MAX_CASE_BYTES or hashlib.sha256(body).hexdigest() != info.get("sha256"):
        raise ValueError("captured request changed or is damaged")
    return body, str(info.get("content_type") or ""), info


def replay_body(body: bytes, content_type: str, depth: str | None = None, kind: str = "swap") -> tuple[bytes, str]:
    """Rebuild a captured request for replay: same parts and bytes, the
    scenario marker removed, optionally another quality depth (face swap
    only). A redraw replay must be a local FLUX request: a capture that would
    send photos to a cloud provider is refused, never replayed."""
    if depth is not None and depth not in DEPTHS:
        raise ValueError("invalid depth")
    _kind_files(kind)
    if kind == "redraw":
        depth = None
    message = BytesParser(policy=policy.default).parsebytes(
        f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8") + body)
    if not message.is_multipart():
        raise ValueError("captured request is not multipart")
    boundary = "retake-bench-" + uuid.uuid4().hex
    out: list[bytes] = []
    found = False
    for part in message.iter_parts():
        if part.get_content_disposition() != "form-data":
            continue
        name = part.get_param("name", header="content-disposition")
        if not isinstance(name, str) or not re.fullmatch(r"[a-z_]{1,32}", name):
            continue
        payload = part.get_payload(decode=True) or b""
        if name == "metadata":
            metadata = json.loads(payload.decode("utf-8"))
            if not isinstance(metadata, dict):
                raise ValueError("invalid metadata")
            metadata.pop("benchmarkCase", None)
            # R154: a replay is a first run; the re-run seed offset is not part of the case.
            metadata.pop("rerunAttempt", None)
            if kind == "redraw" and (metadata.get("provider") != "local" or metadata.get("consent") is not True
                                     or metadata.get("calibrationVariant") is not None):
                raise ValueError("redraw capture is not a local FLUX request")
            if depth is not None:
                metadata["qualityDepth"] = depth
            payload = json.dumps(metadata).encode("utf-8")
            found = True
            head = f'Content-Disposition: form-data; name="metadata"\r\n\r\n'
        else:
            mime = part.get_content_type()
            if not re.fullmatch(r"image/(png|jpeg|webp)", mime):
                raise ValueError("unexpected part")
            extension = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}[mime]
            head = (f'Content-Disposition: form-data; name="{name}"; filename="part-{len(out)}.{extension}"\r\n'
                    f"Content-Type: {mime}\r\n\r\n")
        out += [f"--{boundary}\r\n".encode("ascii") + head.encode("ascii"), payload, b"\r\n"]
    if not found:
        raise ValueError("captured request has no metadata")
    out.append(f"--{boundary}--\r\n".encode("ascii"))
    return b"".join(out), f"multipart/form-data; boundary={boundary}"


# R116: while a lab run is active it keeps a small "hold" file fresh; the
# auto-updater installs nothing while the hold is fresh, so one run never mixes
# engine revisions. Only the run id, the pinned revision and a heartbeat time
# are written. A crashed run's hold goes stale and stops blocking by itself.
HOLD_NAME = "hold.json"
HOLD_STALE_SECONDS = 45 * 60


def write_hold(root: Path, run_id: str, revision: Any, *, clock: Callable[[], float] = time.time) -> bool:
    data = {"run_id": str(run_id)[:40], "beat": round(clock(), 1),
            "revision": revision if isinstance(revision, str) and REVISION.fullmatch(revision) else None}
    tmp = root / f".hold-{uuid.uuid4().hex}.tmp"
    try:
        root.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(data, ensure_ascii=True), encoding="utf-8")
        os.replace(tmp, root / HOLD_NAME)
        return True
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        return False


def read_hold(root: Path, *, clock: Callable[[], float] = time.time) -> dict[str, Any] | None:
    """The active run's hold, or None when absent, unreadable or stale."""
    try:
        data = json.loads((root / HOLD_NAME).read_text(encoding="utf-8"))
        beat = float(data["beat"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not isinstance(data, dict) or not math.isfinite(beat) or not -60 <= clock() - beat <= HOLD_STALE_SECONDS:
        return None
    return data


def clear_hold(root: Path, run_id: str) -> None:
    """Remove the hold only if this run wrote it."""
    try:
        data = json.loads((root / HOLD_NAME).read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("run_id") == str(run_id)[:40]:
            (root / HOLD_NAME).unlink()
    except (OSError, ValueError):
        pass


def _number(value: Any, low: float, high: float) -> float | None:
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and low <= number <= high else None


def _fields(value: Any) -> dict[str, str]:
    rows = str(value or "").split(";")
    if not rows or rows[0] != "v1":
        return {}
    return {key: item for key, _, item in (row.partition("=") for row in rows[1:]) if key}


# R132: the conditions a run was made under, so an old/new comparison can say
# when it is not like for like. Keys mirror retake_full_validation.FLAGS.
EXPERIMENTAL_FLAG_KEYS = ("persistent_realism", "self_correction_executor", "gaze_repair", "lip_repair",
                          "beard_repair", "scene_tone", "anatomy_first", "reference_weights", "expression_lock",
                          "self_correction_regions", "local_calibration")
MODEL_NAME = re.compile(r"[A-Za-z0-9_./:-]{1,80}")


def run_conditions(health: dict[str, Any] | None) -> dict[str, Any]:
    """Flags, models and engine parameters from /health; no paths, no secrets."""
    h = health if isinstance(health, dict) else {}
    models = [m for m in (h.get("identity_models") or []) if isinstance(m, str) and MODEL_NAME.fullmatch(m)][:8]
    generative = h.get("generative") if isinstance(h.get("generative"), dict) else {}
    providers = generative.get("providers") if isinstance(generative.get("providers"), dict) else {}
    redraw = providers.get("local") if isinstance(providers.get("local"), dict) else {}
    redraw_model = redraw.get("model") if isinstance(redraw.get("model"), str) and MODEL_NAME.fullmatch(redraw["model"]) else None
    boost = h.get("pixel_boost")
    return {
        "flags": {key: h.get(key) is True for key in EXPERIMENTAL_FLAG_KEYS if key in h},
        "identity_models": models,
        "redraw_model": redraw_model,
        "face_enhancer": h.get("face_enhancer_enabled") is True,
        "pixel_boost": boost if isinstance(boost, str) and re.fullmatch(r"\d{3,4}x\d{3,4}", boost) else None,
        "default_depth": h.get("ultra_default_depth") if isinstance(h.get("ultra_default_depth"), str)
        and re.fullmatch(r"[a-z]{1,12}", h["ultra_default_depth"]) else None,
        "cuda": h.get("cuda") is True if "cuda" in h else None,
        "self_correction_budget_s": h.get("self_correction_budget_s")
        if isinstance(h.get("self_correction_budget_s"), (int, float)) else None,
    }


CONDITION_LABELS = {"identity_models": "kimlik modelleri", "redraw_model": "yeniden çizim modeli",
                    "face_enhancer": "yüz iyileştirme", "pixel_boost": "piksel büyütme",
                    "default_depth": "varsayılan derinlik", "cuda": "CUDA",
                    "self_correction_budget_s": "öz düzeltme süre bütçesi (sn)",
                    "redraw_seeds": "yeniden çizim tohumları"}


def flags_line(conditions: dict[str, Any] | None) -> str:
    flags = (conditions or {}).get("flags") if isinstance(conditions, dict) else None
    if not isinstance(flags, dict) or not flags:
        return "Deneysel bayraklar: kayıtlı değil."
    on = sorted(key for key, value in flags.items() if value)
    return "Deneysel bayraklar: " + ("açık: " + ", ".join(on) if on else "hepsi kapalı") + "."


def condition_changes(before: dict[str, Any] | None, after: dict[str, Any] | None) -> list[str]:
    """Turkish lines for every condition that differs between two runs.
    An empty list means like for like (or both unknown: then one line says so)."""
    if not isinstance(before, dict) or not isinstance(after, dict) or not before or not after:
        return ["Çalışma koşulları (bayraklar, modeller) önceki çalışmada kayıtlı değil; karşılaştırma koşulları doğrulanamadı."]
    lines = []
    flags_a, flags_b = before.get("flags") or {}, after.get("flags") or {}
    state = lambda flags, key: "kayıtlı değil" if key not in flags else ("açık" if flags[key] else "kapalı")
    for key in EXPERIMENTAL_FLAG_KEYS:
        # missing vs off is only an older engine, not a different condition
        if bool(flags_a.get(key)) != bool(flags_b.get(key)):
            lines.append(f"Deneysel bayrak {key}: {state(flags_a, key)} → {state(flags_b, key)}")
    for key, label in CONDITION_LABELS.items():
        a, b = before.get(key), after.get(key)
        if a != b and not (a is None and b is None):
            show = lambda v: "bilinmiyor" if v is None else (", ".join(v) if isinstance(v, list) else str(v))
            lines.append(f"{label}: {show(a)} → {show(b)}")
    return lines


STAGE_KEY = re.compile(r"[a-z][a-z-]{0,23}")


def stage_seconds(value: Any) -> dict[str, float]:
    """R131: engine wall-clock seconds per stage from X-Retake-Stage-Timing
    (``v1;references=12.3;identity=300.1x5;...;total=1620.0``). ``total`` and
    ``queue`` are not stages; malformed entries are dropped, never guessed."""
    out: dict[str, float] = {}
    for key, item in _fields(value).items():
        if key in ("total", "queue", "status") or not STAGE_KEY.fullmatch(key):
            continue
        seconds = _number(item.partition("x")[0], 0, 10 ** 6)
        if seconds is not None and len(out) < 24:
            out[key] = seconds
    return out


def summarize(headers: dict[str, str]) -> dict[str, Any]:
    """The numbers a comparison needs, from one result's engine headers.
    Missing or malformed values stay ``None`` (reported as not measured)."""
    h = {str(k).lower(): v for k, v in headers.items()}
    resources = _fields(h.get("x-retake-resources"))
    timing = _fields(h.get("x-retake-stage-timing"))
    adaptive = _fields(h.get("x-retake-adaptive-rounds"))
    stage_resources = _fields(h.get("x-retake-stage-resources"))
    budget = _fields(h.get("x-retake-memory-budget"))
    objective = _fields(h.get("x-retake-multi-objective"))
    gaze = _fields(h.get("x-retake-gaze-shift"))
    lip = _fields(h.get("x-retake-lip-tone"))
    beard = _fields(h.get("x-retake-beard-tone"))
    scene = _fields(h.get("x-retake-scene-light"))
    reload = _fields(h.get("x-retake-realism-reload"))
    limit = _fields(h.get("x-retake-identity-limit"))
    correction = _fields(h.get("x-retake-self-correction"))
    revision = h.get("x-retake-quality-revision")
    total = timing.get("total")
    return {
        "revision": revision if isinstance(revision, str) and REVISION.fullmatch(revision) else None,
        "identity": _number(h.get("x-retake-similarity"), -1, 1),
        "peak": _number(h.get("x-retake-ultra-peak-identity"), -1, 1),
        "naturalness": _number(h.get("x-retake-naturalness"), 0, 100),
        "search_stop": (str(h.get("x-retake-ultra-search-stop") or "")[:40] or None),
        "engine_seconds": _number(total, 0, 10 ** 6),
        "stages": stage_seconds(h.get("x-retake-stage-timing")),
        "vram_peak": _number(resources.get("vram_peak"), 0, 10 ** 7),
        "vram_total": _number(resources.get("vram_total"), 0, 10 ** 7),
        "gpu_util_mean": _number(resources.get("util_mean"), 0, 100),
        "ram_peak": _number(resources.get("ram_peak"), 0, 10 ** 8),
        "ram_total": _number(resources.get("ram_total"), 0, 10 ** 8),
        "retake_peak": _number(resources.get("retake_peak"), 0, 10 ** 8),
        "gpu_idle": _number(stage_resources.get("gpu_idle"), 0, 100),
        "bottlenecks": stage_bottlenecks(h.get("x-retake-stage-resources")),
        "memory_checks": _number(budget.get("checks"), 0, 10 ** 4),
        "memory_low": _number(budget.get("low"), 0, 10 ** 4),
        "memory_min_free": _number(budget.get("min_free_ram"), 0, 10 ** 8),
        "memory_mode": budget.get("mode") if budget.get("mode") in ("shadow", "guard") else None,
        "objective_status": objective.get("status") if objective.get("status") in ("agree", "differs", "no-eligible") else None,
        "objective_vetoes": [v for v in str(objective.get("vetoes") or "").split(",") if re.fullmatch(r"[a-z-]{1,24}", v)],
        "gaze_max": _number(gaze.get("max"), 0, 5),
        "gaze_flags": [flag for flag, on in (("shifted", bool(gaze.get("shifted"))),
                                             ("diverged", gaze.get("diverged") == "1")) if on],
        "lip_flags": [f for f in str(lip.get("flags") or "").split(",") if re.fullmatch(r"(lips|teeth)-[a-z]{3,10}", f)],
        "beard_gap": _number(beard.get("gap"), -255, 255),
        "beard_flags": [f for f in str(beard.get("flags") or "").split(",") if f in ("beard-lighter", "beard-smoothed")],
        "scene_profile": [p for p in str(scene.get("profile") or "").split(",")
                          if p in ("low-light", "high-key", "colour-cast", "colour-near-face", "normal")],
        "tone_would": scene.get("tone_would") if scene.get("tone_would") in ("partial", "full", "skip") else None,
        "tone_now": scene.get("tone_now") if scene.get("tone_now") in ("partial", "full") else None,
        "realism_launches": _number(reload.get("launches"), 0, 99),
        "realism_load_s": _number(reload.get("load_s"), 0, 10 ** 6),
        "realism_would_save_s": (_number(reload.get("would_save_s"), 0, 10 ** 6)
                                 if reload.get("est") == "1" else None),
        "identity_limits": [v for v in str(limit.get("limits") or "").split(",")
                            if v in ("original-higher", "pose-gap", "small-face", "pool-flat", "at-reference-level")],
        "correction_defects": _number(correction.get("defects"), 0, 30),
        "correction_retry": [v for v in str(correction.get("would_retry") or "").split(",")
                             if v in ("eyes", "mouth", "tone", "grain", "texture")],
        "adaptive_profile": ({"on;stopped=yes": "stopped", "on;stopped=no": "on", "off": "off"}
                             .get(str(h.get("x-retake-adaptive-profile") or "").strip())),
        "adaptive": adaptive.get("status"),
        "adaptive_saved_s": _number(adaptive.get("saved_s"), 0, 10 ** 6),
        "features": {label: bool(str(h.get(key) or "").strip()) for label, key in FEATURES},
        # R148: per-version visual checks beside identity and naturalness.
        **visual_checks(h),
    }


def visual_checks(h: dict[str, Any]) -> dict[str, Any]:
    """Hair match, regional detail gate, pixels changed outside a redraw's head
    box and whether FLUX had to retry; ``None`` when the header is absent."""
    hair = re.match(r"^v1;status=(similar|differs|unmeasured);", str(h.get("x-retake-hair-match") or ""))
    gate = str(h.get("x-retake-detail-gate") or "")
    outside = re.fullmatch(r"v1;candidates=\d{1,2};changed=(\d{1,9});max=\d{1,3}", str(h.get("x-retake-redraw-outside") or ""))
    retry = h.get("x-retake-flux-retry")
    return {
        "hair": hair.group(1) if hair else None,
        "detail_gate": "passed" if gate == "passed" else "failed" if gate.startswith("failed:") else None,
        "outside_changed": int(outside.group(1)) if outside else None,
        "flux_retry": None if retry is None else bool(str(retry).strip()),
    }


def engine_headers(headers: dict[str, str], *, limit: int = 2000, count: int = 240) -> dict[str, str]:
    """Only the engine's own ``x-retake-*`` headers, bounded, one line each."""
    rows: dict[str, str] = {}
    for key, value in headers.items():
        name = str(key).lower()
        if name.startswith("x-retake-") and re.fullmatch(r"x-retake-[a-z0-9-]{1,60}", name) and len(rows) < count:
            rows[name] = re.sub(r"[\r\n]+", " ", str(value))[:limit]
    return rows


def parse_report_headers(text: str) -> dict[str, dict[str, str]]:
    """``[scenario]`` sections of ``x-retake-name: value`` lines, as written by
    the benchmark report or copied from the web diagnostic report. Lines
    before any section belong to ``rapor``."""
    text = text.replace("\\n", "\n")
    sections: dict[str, dict[str, str]] = {}
    current = "rapor"
    for line in text.splitlines():
        stripped = line.strip()
        section = re.fullmatch(r"\[([a-z0-9-]{1,32})\]", stripped)
        if section:
            current = section.group(1)
            continue
        match = re.match(r"(x-retake-[a-z0-9-]{1,60})\s*:\s*(.*)$", stripped, re.IGNORECASE)
        if match:
            sections.setdefault(current, {})[match.group(1).lower()] = match.group(2).strip()[:2000]
    return sections
