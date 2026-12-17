"""R53 Image Intelligence: a structured photographic profile of the target crop
and an advisory processing plan.

SHADOW MODE. The profile and plan are measured and reported with every result
(``X-Retake-Photo-Profile``, ``X-Retake-Plan``) but do not change any engine
decision yet: the user's GPU PC installs green ``main`` automatically, and no
threshold here has been calibrated on real jobs. Once enough real reports pair
a plan with the measured winner, the plan can drive budgets (MASTER_PLAN P1-5).

Rules:
- Every field is either a measurement with its method, or ``unmeasured`` with
  a reason. Nothing unmeasured is ever reported as good.
- Pure CPU (NumPy/OpenCV), no model, no network, no file output. Only numbers
  and fixed words leave this module: never pixels, paths or landmarks.
- Landmarks are the browser's 478-point MediaPipe mesh in crop pixels.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

PROFILE_VERSION = "photo-profile-v1"

# MediaPipe Face Mesh indices (canonical 468 + iris).
LEFT_EYE_OUTER, LEFT_EYE_INNER, LEFT_EYE_TOP, LEFT_EYE_BOTTOM = 33, 133, 159, 145
RIGHT_EYE_OUTER, RIGHT_EYE_INNER, RIGHT_EYE_TOP, RIGHT_EYE_BOTTOM = 263, 362, 386, 374
NOSE_TIP, CHIN, FOREHEAD = 1, 152, 10
MOUTH_LEFT, MOUTH_RIGHT, LIP_TOP, LIP_BOTTOM = 61, 291, 13, 14

# Planner routes, in the vocabulary of the development program.
ROUTES = ("no-change", "minimal-fix", "standard-swap", "high-quality-swap",
          "pose-aware-hybrid", "regional-texture-fix")


def _unmeasured(reason: str) -> dict[str, Any]:
    return {"status": "unmeasured", "reason": reason}


def _measured(value: Any, method: str, **extra: Any) -> dict[str, Any]:
    return {"status": "measured", "value": value, "method": method, **extra}


def _gray(image: np.ndarray) -> np.ndarray:
    import cv2

    if image.ndim == 2:
        return image.astype(np.float32)
    return cv2.cvtColor(image[..., :3], cv2.COLOR_BGR2GRAY).astype(np.float32)


def _box(bounds: dict[str, float], shape: tuple[int, ...]) -> tuple[int, int, int, int]:
    height, width = shape[:2]
    x0 = max(0, int(math.floor(bounds["x"])))
    y0 = max(0, int(math.floor(bounds["y"])))
    x1 = min(width, int(math.ceil(bounds["x"] + bounds["width"])))
    y1 = min(height, int(math.ceil(bounds["y"] + bounds["height"])))
    if x1 - x0 < 8 or y1 - y0 < 8:
        raise ValueError("face box too small")
    return x0, y0, x1, y1


# --- photographic measurements -------------------------------------------

def sharpness(gray: np.ndarray) -> float:
    """Variance of the Laplacian, normalised to a 256 px edge (scale-stable)."""
    import cv2

    scale = 256.0 / max(gray.shape)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else gray
    return float(cv2.Laplacian(small, cv2.CV_32F, ksize=3).var())


def noise_sigma(gray: np.ndarray) -> float:
    """Immerkær's fast noise estimate (grey levels), robust to image content."""
    kernel = np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], dtype=np.float32)
    import cv2

    response = cv2.filter2D(gray, cv2.CV_32F, kernel)[1:-1, 1:-1]
    # Ignore strong edges: they are structure, not noise.
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0)[1:-1, 1:-1]
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1)[1:-1, 1:-1]
    magnitude = np.hypot(gx, gy)
    flat = magnitude <= np.percentile(magnitude, 60)
    values = np.abs(response[flat]) if flat.any() else np.abs(response)
    return float(math.sqrt(math.pi / 2) * values.mean() / 6.0)


def jpeg_blockiness(gray: np.ndarray) -> float:
    """Ratio of luminance steps on the 8 px grid to steps elsewhere (1.0 = none)."""
    if min(gray.shape) < 32:
        return 1.0
    dx = np.abs(np.diff(gray, axis=1))
    dy = np.abs(np.diff(gray, axis=0))
    cols = np.arange(dx.shape[1])
    rows = np.arange(dy.shape[0])
    on_x, off_x = dx[:, cols % 8 == 7].mean(), dx[:, cols % 8 != 7].mean()
    on_y, off_y = dy[rows % 8 == 7, :].mean(), dy[rows % 8 != 7, :].mean()
    return float((on_x + on_y) / max(off_x + off_y, 1e-6))


def motion_blur(gray: np.ndarray) -> dict[str, float]:
    """Gradient-energy anisotropy (structure tensor coherence, 0..1) and angle.

    Directional motion blur removes gradients along the motion, leaving the
    remaining energy strongly oriented. Natural faces have coherence ~0.1-0.3.
    """
    import cv2

    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1)
    jxx, jyy, jxy = float((gx * gx).mean()), float((gy * gy).mean()), float((gx * gy).mean())
    trace = jxx + jyy
    if trace <= 1e-6:
        return {"coherence": 0.0, "angle": 0.0}
    root = math.sqrt((jxx - jyy) ** 2 + 4 * jxy * jxy)
    angle = 0.5 * math.degrees(math.atan2(2 * jxy, jxx - jyy))
    return {"coherence": root / trace, "angle": angle}


def exposure(gray: np.ndarray) -> dict[str, float]:
    return {"mean": float(gray.mean()), "clipped_high": float((gray >= 250).mean()),
            "clipped_low": float((gray <= 5).mean())}


def color_temperature(image: np.ndarray) -> dict[str, Any]:
    """Approximate correlated colour temperature (McCamy) of mid-tone pixels.

    This is the scene's colour cast, not a calibrated Kelvin reading.
    """
    rgb = image[..., 2::-1].reshape(-1, 3).astype(np.float64) / 255.0
    luma = rgb @ np.array([0.2126, 0.7152, 0.0722])
    mid = rgb[(luma > 0.15) & (luma < 0.9)]
    if len(mid) < 64:
        return {"kelvin": None, "cast": "unknown"}
    linear = np.where(mid <= 0.04045, mid / 12.92, ((mid + 0.055) / 1.055) ** 2.4).mean(axis=0)
    xyz = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]]) @ linear
    total = xyz.sum()
    if total <= 1e-9:
        return {"kelvin": None, "cast": "unknown"}
    x, y = xyz[0] / total, xyz[1] / total
    n = (x - 0.3320) / (0.1858 - y) if abs(0.1858 - y) > 1e-9 else 0.0
    kelvin = 449 * n ** 3 + 3525 * n ** 2 + 6823.3 * n + 5520.33
    kelvin = float(min(15000.0, max(1500.0, kelvin)))
    cast = "warm" if kelvin < 4500 else "cool" if kelvin > 7000 else "neutral"
    return {"kelvin": round(kelvin), "cast": cast}


def light_direction(face_gray: np.ndarray) -> dict[str, Any]:
    """Key-light side from the face's left/right luminance (image axes).

    x > 0: brighter on the image's right side. contrast = |x|, the strength
    of the shadow side; flat/frontal light gives values near 0. Only the
    horizontal axis decides: top/bottom luminance on a face is dominated by
    brows, eyes, beard and nostrils (R53 check on real photos read 0.4
    "bottom light" on evenly lit faces), so y is reported, never used.
    """
    height, width = face_gray.shape
    # Inner face only: hair and background at the box edge are not lighting.
    inner = face_gray[height // 6: height - height // 10, width // 6: width - width // 6]
    h, w = inner.shape
    left, right = float(inner[:, : w // 2].mean()), float(inner[:, w - w // 2:].mean())
    top, bottom = float(inner[: h // 2].mean()), float(inner[h - h // 2:].mean())
    mean = max(float(inner.mean()), 1.0)
    x, y = (right - left) / mean, (bottom - top) / mean
    contrast = abs(x)
    side = "frontal" if contrast < 0.08 else "right" if x > 0 else "left"
    return {"x": round(x, 3), "y": round(y, 3), "contrast": round(contrast, 3), "key": side}


def depth_of_field(gray: np.ndarray, box: tuple[int, int, int, int]) -> dict[str, Any]:
    """Background-to-face sharpness ratio. < ~0.35 suggests shallow focus."""
    x0, y0, x1, y1 = box
    mask = np.ones(gray.shape, dtype=bool)
    pad_x, pad_y = (x1 - x0) // 4, (y1 - y0) // 4
    mask[max(0, y0 - pad_y): y1 + pad_y, max(0, x0 - pad_x): x1 + pad_x] = False
    if mask.mean() < 0.15:
        return {"ratio": None, "focus": "unknown"}
    import cv2

    lap = np.abs(cv2.Laplacian(gray, cv2.CV_32F, ksize=3))
    face = float(lap[y0:y1, x0:x1].mean())
    background = float(lap[mask].mean())
    if face <= 1e-6:
        return {"ratio": None, "focus": "unknown"}
    ratio = background / face
    return {"ratio": round(ratio, 3), "focus": "shallow" if ratio < 0.35 else "deep"}


# --- geometry from the mesh -------------------------------------------------

def mesh_geometry(landmarks: Any) -> dict[str, Any]:
    """Pose, eye opening and mouth opening from the 478-point mesh.

    Yaw/pitch are image-plane proxies (degrees, approximate), not a solved 3D
    head pose: the browser mesh's z is not metric.
    """
    if not isinstance(landmarks, (list, tuple)) or len(landmarks) < 468:
        return {"pose": _unmeasured("no 478-point mesh"), "eyes": _unmeasured("no 478-point mesh"),
                "mouth": _unmeasured("no 478-point mesh")}
    points = np.asarray([[float(p[0]), float(p[1])] for p in landmarks[:478]], dtype=np.float64)
    if not np.isfinite(points).all():
        raise ValueError("non-finite landmarks")

    def dist(a: int, b: int) -> float:
        return float(np.linalg.norm(points[a] - points[b]))

    left_eye = (points[LEFT_EYE_OUTER] + points[LEFT_EYE_INNER]) / 2
    right_eye = (points[RIGHT_EYE_OUTER] + points[RIGHT_EYE_INNER]) / 2
    ocular = float(np.linalg.norm(right_eye - left_eye))
    if ocular < 4:
        return {"pose": _unmeasured("eyes too close to measure"), "eyes": _unmeasured("eyes too close to measure"),
                "mouth": _unmeasured("eyes too close to measure")}
    roll = math.degrees(math.atan2(right_eye[1] - left_eye[1], right_eye[0] - left_eye[0]))
    # Yaw: the nose tip's offset from the eye midpoint along the eye line,
    # relative to half the face width at the eyes (outer corners).
    eye_mid = (left_eye + right_eye) / 2
    axis = (right_eye - left_eye) / ocular
    half_width = max(dist(LEFT_EYE_OUTER, RIGHT_EYE_OUTER) / 2, 1e-6)
    offset = float(np.dot(points[NOSE_TIP] - eye_mid, axis)) / half_width
    yaw = math.degrees(math.asin(max(-1.0, min(1.0, offset * 1.15))))
    # Pitch: where the nose tip sits between the eye line and the chin.
    normal = np.array([-axis[1], axis[0]])
    eye_to_nose = float(np.dot(points[NOSE_TIP] - eye_mid, normal))
    eye_to_chin = float(np.dot(points[CHIN] - eye_mid, normal))
    pitch_ratio = eye_to_nose / eye_to_chin if abs(eye_to_chin) > 1e-6 else 0.42
    pitch = (pitch_ratio - 0.42) * 120.0  # 0.42: neutral ratio on frontal meshes
    abs_yaw = abs(yaw)
    view = ("frontal" if abs_yaw < 15 else "three-quarter" if abs_yaw < 40 else
            "strong-profile" if abs_yaw < 65 else "profile")

    def openness(top: int, bottom: int, outer: int, inner: int) -> float:
        return dist(top, bottom) / max(dist(outer, inner), 1e-6)

    left_open = openness(LEFT_EYE_TOP, LEFT_EYE_BOTTOM, LEFT_EYE_OUTER, LEFT_EYE_INNER)
    right_open = openness(RIGHT_EYE_TOP, RIGHT_EYE_BOTTOM, RIGHT_EYE_OUTER, RIGHT_EYE_INNER)
    mouth = dist(LIP_TOP, LIP_BOTTOM) / max(dist(MOUTH_LEFT, MOUTH_RIGHT), 1e-6)
    eyes_state = "closed" if max(left_open, right_open) < 0.12 else "narrow" if min(left_open, right_open) < 0.18 else "open"
    return {
        "pose": _measured({"yaw": round(yaw, 1), "pitch": round(pitch, 1), "roll": round(roll, 1), "view": view},
                          "mesh image-plane proxy (approximate degrees)"),
        "eyes": _measured({"left": round(left_open, 3), "right": round(right_open, 3), "state": eyes_state,
                           "asymmetry": round(abs(left_open - right_open), 3)}, "eyelid gap / eye width"),
        "mouth": _measured({"opening": round(mouth, 3), "state": "open" if mouth > 0.25 else "closed"},
                           "lip gap / mouth width"),
    }


# --- profile ------------------------------------------------------------------

def photo_profile(image: np.ndarray | None, bounds: dict[str, float], landmarks: Any = None) -> dict[str, Any]:
    """Structured profile of the target crop. Never raises on bad input."""
    if image is None or not isinstance(image, np.ndarray) or image.ndim not in (2, 3) or min(image.shape[:2]) < 16:
        return {"version": PROFILE_VERSION, "status": "unreadable"}
    try:
        box = _box(bounds, image.shape)
    except (KeyError, TypeError, ValueError):
        return {"version": PROFILE_VERSION, "status": "no-face-box"}
    color = image if image.ndim == 3 else np.repeat(image[..., None], 3, axis=2)
    color = color[..., :3]
    gray = _gray(color)
    x0, y0, x1, y1 = box
    face_gray = gray[y0:y1, x0:x1]
    face_px = min(x1 - x0, y1 - y0)
    # Whole-crop meters run on a <= 768 px copy (same ratios, ~4x faster);
    # noise and JPEG blocks need native pixels, so they read the face only.
    import cv2

    shrink = min(1.0, 768.0 / max(gray.shape))
    small_gray = cv2.resize(gray, None, fx=shrink, fy=shrink, interpolation=cv2.INTER_AREA) if shrink < 1 else gray
    small_color = cv2.resize(color, None, fx=shrink, fy=shrink, interpolation=cv2.INTER_AREA) if shrink < 1 else color
    small_box = tuple(int(round(value * shrink)) for value in box)
    profile: dict[str, Any] = {
        "version": PROFILE_VERSION,
        "status": "ok",
        "crop": _measured({"width": int(image.shape[1]), "height": int(image.shape[0])}, "pixels of the sent crop"),
        "face_size": _measured({"min_edge_px": int(face_px),
                                "area_fraction": round((x1 - x0) * (y1 - y0) / float(gray.size), 4)},
                               "browser face box in crop pixels"),
        "sharpness": _measured(round(sharpness(face_gray), 2), "Laplacian variance at 256 px"),
        "noise": _measured(round(noise_sigma(face_gray), 3), "Immerkaer sigma (grey levels)"),
        "jpeg_blockiness": _measured(round(jpeg_blockiness(gray[y0 - y0 % 8:y1, x0 - x0 % 8:x1]), 3),
                                     "8 px grid step ratio (face, crop grid)"),
        "motion_blur": _measured({k: round(v, 3) for k, v in motion_blur(
            cv2.resize(face_gray, None, fx=min(1.0, 384.0 / max(face_gray.shape)),
                       fy=min(1.0, 384.0 / max(face_gray.shape)), interpolation=cv2.INTER_AREA)).items()},
            "structure tensor (face at <= 384 px)"),
        "exposure": _measured({k: round(v, 4) for k, v in exposure(face_gray).items()}, "face luminance"),
        "color_temperature": _measured(color_temperature(small_color), "McCamy CCT of mid-tones (approximate)"),
        "light": _measured(light_direction(face_gray), "half-plane face luminance"),
        "depth_of_field": _measured(depth_of_field(small_gray, small_box), "background/face Laplacian ratio"),
    }
    try:
        profile.update(mesh_geometry(landmarks))
    except (TypeError, ValueError, IndexError):
        profile.update({"pose": _unmeasured("invalid mesh"), "eyes": _unmeasured("invalid mesh"),
                        "mouth": _unmeasured("invalid mesh")})
    for name in ("gaze", "expression", "glasses", "occlusion", "hair_beard", "other_people"):
        profile[name] = _unmeasured("no calibrated detector in the engine yet")
    return profile


def _value(profile: dict[str, Any], name: str) -> Any:
    field = profile.get(name)
    return field.get("value") if isinstance(field, dict) and field.get("status") == "measured" else None


def difficulty(profile: dict[str, Any]) -> dict[str, Any]:
    """0 (easy) .. 1 (hard) with named factors. Unmeasured factors add caution."""
    if profile.get("status") != "ok":
        return {"score": 1.0, "factors": [profile.get("status", "unreadable")]}
    factors: list[tuple[str, float]] = []
    face = (_value(profile, "face_size") or {}).get("min_edge_px", 0)
    if face < 96:
        factors.append(("small-face", 0.35))
    elif face < 192:
        factors.append(("modest-face", 0.15))
    pose = _value(profile, "pose")
    if pose is None:
        factors.append(("pose-unmeasured", 0.55))
    else:
        yaw = abs(pose["yaw"])
        if yaw >= 40:
            factors.append(("strong-yaw", 0.35 if yaw >= 65 else 0.25))
        elif yaw >= 20:
            factors.append(("yaw", 0.1))
        if abs(pose["roll"]) >= 20:
            factors.append(("roll", 0.1))
    if (_value(profile, "sharpness") or 0) < 40:
        factors.append(("soft-or-blurred", 0.15))
    if (_value(profile, "motion_blur") or {}).get("coherence", 0) > 0.6:
        factors.append(("motion-blur", 0.15))
    if (_value(profile, "noise") or 0) > 6:
        factors.append(("noisy", 0.1))
    if (_value(profile, "jpeg_blockiness") or 1) > 1.5:
        factors.append(("jpeg-artifacts", 0.1))
    light = _value(profile, "light") or {}
    if light.get("contrast", 0) > 0.35:
        factors.append(("hard-side-light", 0.1))
    exposure_value = _value(profile, "exposure") or {}
    if exposure_value.get("mean", 128) < 50:
        factors.append(("low-light", 0.15))
    if exposure_value.get("clipped_high", 0) > 0.05:
        factors.append(("clipped-highlights", 0.1))
    eyes = _value(profile, "eyes") or {}
    if eyes.get("state") == "closed":
        factors.append(("eyes-closed", 0.1))
    score = min(1.0, sum(weight for _, weight in factors))
    return {"score": round(score, 2), "factors": [name for name, _ in factors]}


def processing_plan(profile: dict[str, Any], capabilities: dict[str, Any] | None = None,
                    depth: str = "standard") -> dict[str, Any]:
    """Advisory plan: route, candidate budget, resolution, which stages help.

    capabilities: {"realism": bool, "flux": bool, "angle_bank": int} — the
    engine's actual availability; an unavailable stage is never planned.
    """
    capabilities = capabilities or {}
    hard = difficulty(profile)
    if profile.get("status") != "ok":
        return {"route": "no-change", "candidate_budget": 0, "difficulty": hard,
                "reasons": ["target-unreadable"], "mode": "shadow"}
    face = (_value(profile, "face_size") or {}).get("min_edge_px", 0)
    pose = _value(profile, "pose")
    reasons: list[str] = []
    if face < 48:
        route = "minimal-fix"
        reasons.append("face under 48 px: identity transfer cannot be verified reliably")
    elif pose is None:
        route = "pose-aware-hybrid"
        reasons.append("pose unmeasured: do not assume frontal; require geometry evidence before selecting a route")
    elif abs(pose.get("yaw", 0)) >= 40:
        route = "pose-aware-hybrid"
        reasons.append("strong yaw: pick references from the angle bank, check head proportion")
    elif face >= 384 and hard["score"] < 0.3:
        route = "high-quality-swap"
        reasons.append("large, clean face: full pixel boost and fine-region finishing pay off")
    elif hard["score"] >= 0.5 and face < 192:
        route = "regional-texture-fix"
        reasons.append("small/soft face: texture and tone matter more than generative detail")
    else:
        route = "standard-swap"
    base = {"fast": 2, "standard": 4, "deep": 6, "max": 8}.get(depth, 4)
    budget = max(1, round(base * (0.75 + hard["score"])))
    if route == "minimal-fix":
        budget = 1
    pixel_boost = 1024 if face >= 256 else 768 if face >= 128 else 512
    stages = {
        "realism": bool(capabilities.get("realism")) and face >= 128,
        "flux_redraw": bool(capabilities.get("flux")) and face >= 160 and route != "minimal-fix",
        "fine_regions": face >= 192,
        "grain_match": True,
        "eye_retarget": (_value(profile, "eyes") or {}).get("state") == "closed",
    }
    if stages["eye_retarget"]:
        reasons.append("eyes closed in the target: eye opening only if the user asks (HAFIZE 0.3)")
    if route == "pose-aware-hybrid" and int(capabilities.get("angle_bank") or 0) == 0:
        reasons.append("no angle bank available: falls back to the 25 frontal references")
    return {"route": route, "candidate_budget": int(budget), "pixel_boost": pixel_boost,
            "early_stop": hard["score"] < 0.3, "stages": stages, "difficulty": hard,
            "reasons": reasons, "mode": "shadow"}


# --- transport ------------------------------------------------------------------

def profile_header(profile: dict[str, Any]) -> str:
    """Compact, bounded ``key=value`` list; only numbers and fixed words."""
    if profile.get("status") != "ok":
        return f"v1;status={profile.get('status', 'unreadable')}"
    parts = ["v1", "status=ok"]
    face = _value(profile, "face_size") or {}
    parts.append(f"face={face.get('min_edge_px', 0)}")
    for name, key in (("sharpness", "sharp"), ("noise", "noise"), ("jpeg_blockiness", "block")):
        value = _value(profile, name)
        parts.append(f"{key}={value}" if isinstance(value, (int, float)) else f"{key}=unmeasured")
    blur = _value(profile, "motion_blur") or {}
    parts.append(f"motion={blur.get('coherence', 'unmeasured')}")
    exposure_value = _value(profile, "exposure") or {}
    parts.append(f"luma={round(exposure_value.get('mean', 0))}")
    temp = _value(profile, "color_temperature") or {}
    parts.append(f"cct={temp.get('kelvin') or 'unmeasured'}")
    light = _value(profile, "light") or {}
    parts.append(f"light={light.get('key', 'unmeasured')}:{light.get('contrast', '')}")
    dof = _value(profile, "depth_of_field") or {}
    parts.append(f"dof={dof.get('focus', 'unknown')}")
    pose = _value(profile, "pose")
    parts.append("pose=unmeasured" if pose is None else
                 f"pose={pose['view']}:{pose['yaw']}/{pose['pitch']}/{pose['roll']}")
    eyes = _value(profile, "eyes")
    parts.append("eyes=unmeasured" if eyes is None else f"eyes={eyes['state']}")
    mouth = _value(profile, "mouth")
    parts.append("mouth=unmeasured" if mouth is None else f"mouth={mouth['state']}")
    return ";".join(str(part) for part in parts)[:400]


def plan_header(plan: dict[str, Any]) -> str:
    stages = ",".join(name for name, on in (plan.get("stages") or {}).items() if on) or "none"
    hard = plan.get("difficulty") or {}
    factors = ",".join(hard.get("factors") or []) or "none"
    return (f"mode={plan.get('mode', 'shadow')};route={plan.get('route')};budget={plan.get('candidate_budget')};"
            f"boost={plan.get('pixel_boost', '')};stages={stages};difficulty={hard.get('score')};"
            f"factors={factors}")[:400]


def analyze_target(target_bytes: bytes, bounds: dict[str, float], landmarks: Any = None,
                   capabilities: dict[str, Any] | None = None, depth: str = "standard") -> dict[str, str]:
    """Engine entry point: response headers, never an exception."""
    try:
        import cv2

        image = cv2.imdecode(np.frombuffer(target_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
        profile = photo_profile(image, bounds, landmarks)
        plan = processing_plan(profile, capabilities, depth)
        return {"X-Retake-Photo-Profile": profile_header(profile), "X-Retake-Plan": plan_header(plan)}
    except Exception as error:  # analysis is advisory; it must never fail a job
        return {"X-Retake-Photo-Profile": f"v1;status=error:{type(error).__name__}"[:80],
                "X-Retake-Plan": "mode=shadow;route=unknown"}
