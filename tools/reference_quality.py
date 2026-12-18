"""R125: per-photo reference quality and dynamic reference weights.

The 25 reference photos are not equally useful for every target photo: a
blurred or badly exposed photo carries less facial detail, and a photo lit
very differently from the target pulls the swap toward the wrong skin and
shadow pattern. The browser already sends a fixed 1..3 weight per photo and
the engine lowers ArcFace outliers to 1; nothing looked at sharpness,
exposure or light compatibility with *this* target.

This module measures those three things on the references themselves and
proposes per-target weights. It is report-only by default
(``X-Retake-Reference-Quality``); with ``RETAKE_REFERENCE_WEIGHTS=1`` the
proposed weights shape the source pools, which are then still judged by the
measured ArcFace score of the generated results (a weight never wins alone).

Rules: a measurement that cannot be made changes nothing; an ArcFace outlier
is never raised; a weight only moves by one step and stays in 1..3; the
proposal needs at least 5 measurable photos.
"""
from __future__ import annotations

import math
import os
from statistics import median
from typing import Any, Mapping, Sequence

MIN_MEASURED = 5
# A photo this much less sharp than the set's own median is "blurry".
BLUR_RATIO = .45
# Mean face luminance (0..255) outside this range is badly exposed.
DARK_LUMA, BRIGHT_LUMA = 55.0, 205.0
# Clipped (≤5 or ≥250) pixel share above which exposure is lost.
CLIP_SHARE = .18
# Face luminance difference to the target considered "differently lit".
LIGHT_FAR = 55.0
CLOSE_POSE = .18


def reference_weights_enabled(env: Mapping[str, str] | None = None) -> bool:
    return (env if env is not None else os.environ).get("RETAKE_REFERENCE_WEIGHTS") == "1"


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def measure_image(image) -> dict[str, float] | None:
    """Sharpness, mean luminance and clipped share of one BGR or gray image."""
    import cv2
    import numpy as np
    if image is None or getattr(image, "size", 0) == 0:
        return None
    gray = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    height, width = gray.shape[:2]
    if min(height, width) < 24:
        return None
    # Compare photos of different resolutions on one scale.
    scale = 256.0 / max(height, width)
    small = cv2.resize(gray, (max(1, round(width * scale)), max(1, round(height * scale))), interpolation=cv2.INTER_AREA)
    h, w = small.shape[:2]
    core = small[int(h * .15):int(h * .85), int(w * .2):int(w * .8)]
    if core.size == 0:
        return None
    sharpness = float(cv2.Laplacian(core, cv2.CV_64F).var())
    luma = float(core.mean())
    clipped = float(np.mean((core <= 5) | (core >= 250)))
    return {"sharpness": round(sharpness, 2), "luma": round(luma, 1), "clipped": round(clipped, 3)}


def measure_face_luma(image, bounds: Mapping[str, Any] | None) -> float | None:
    """Mean luminance inside the target face box (pixel coordinates)."""
    import cv2
    if image is None or not isinstance(bounds, Mapping):
        return None
    values = [_number(bounds.get(key)) for key in ("x", "y", "width", "height")]
    if any(value is None for value in values):
        return None
    x, y, width, height = values
    rows, cols = image.shape[:2]
    left, top = max(0, int(x + width * .2)), max(0, int(y + height * .2))
    right, bottom = min(cols, int(x + width * .8)), min(rows, int(y + height * .8))
    if right - left < 8 or bottom - top < 8:
        return None
    crop = image[top:bottom, left:right]
    gray = crop if crop.ndim == 2 else cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    return round(float(gray.mean()), 1)


def measure_paths(paths: Sequence[Any]) -> list[dict[str, float] | None]:
    import cv2
    result = []
    for path in paths:
        try:
            result.append(measure_image(cv2.imread(str(path), cv2.IMREAD_COLOR)))
        except Exception:
            result.append(None)
    return result


def classify(quality: Sequence[Mapping[str, float] | None], target_luma: float | None) -> list[set[str]]:
    """Per photo: subset of {blurry, dark, bright, clipped, light-far}."""
    sharp = [q["sharpness"] for q in quality if q and _number(q.get("sharpness")) is not None]
    reference = median(sharp) if len(sharp) >= MIN_MEASURED else None
    labels: list[set[str]] = []
    for q in quality:
        found: set[str] = set()
        if q:
            if reference and q["sharpness"] < reference * BLUR_RATIO:
                found.add("blurry")
            if q["luma"] < DARK_LUMA:
                found.add("dark")
            elif q["luma"] > BRIGHT_LUMA:
                found.add("bright")
            if q["clipped"] > CLIP_SHARE:
                found.add("clipped")
            if target_luma is not None and abs(q["luma"] - target_luma) > LIGHT_FAR:
                found.add("light-far")
        labels.append(found)
    return labels


def dynamic_weights(
    weights: Sequence[int],
    quality: Sequence[Mapping[str, float] | None],
    *,
    outliers: Sequence[int] = (),
    medians: Sequence[float] | None = None,
    pose_distances: Sequence[float | None] | None = None,
    target_luma: float | None = None,
) -> tuple[list[int], list[set[str]]]:
    """Proposed 1..3 weights for this target, and the reasons per photo."""
    count = len(weights)
    base = [int(w) for w in weights]
    if len(quality) != count or sum(1 for q in quality if q) < MIN_MEASURED:
        return base, [set() for _ in range(count)]
    labels = classify(quality, target_luma)
    skip = {i for i in outliers if type(i) is int and 0 <= i < count}
    agreement = None
    if isinstance(medians, (list, tuple)) and len(medians) == count and all(_number(v) is not None for v in medians):
        agreement = median(float(v) for v in medians)
    proposed: list[int] = []
    for index, weight in enumerate(base):
        reasons = labels[index]
        if index in skip:
            proposed.append(1)
            continue
        if reasons & {"blurry", "clipped"}:
            weight = 1
        elif reasons & {"dark", "bright", "light-far"}:
            weight = max(1, weight - 1)
        else:
            pose = pose_distances[index] if isinstance(pose_distances, (list, tuple)) and len(pose_distances) == count else None
            agrees = agreement is not None and float(medians[index]) >= agreement
            if _number(pose) is not None and pose <= CLOSE_POSE and agrees and quality[index]:
                weight = min(3, weight + 1)
                reasons.add("close-sharp")
        proposed.append(weight)
    return proposed, labels


def reference_quality_header(
    quality: Sequence[Mapping[str, float] | None],
    labels: Sequence[set[str]],
    before: Sequence[int],
    after: Sequence[int],
    *,
    enabled: bool,
    target_luma: float | None,
) -> str:
    measured = sum(1 for q in quality if q)
    if measured < MIN_MEASURED:
        return f"v1;status=unmeasured;measured={measured}"
    def count(name):
        return sum(1 for found in labels if name in found)
    changed = sum(1 for a, b in zip(before, after) if a != b)
    parts = [
        "v1", f"mode={'on' if enabled else 'shadow'}", f"n={len(quality)}", f"measured={measured}",
        f"blurry={count('blurry')}", f"dark={count('dark')}", f"bright={count('bright')}", f"clipped={count('clipped')}",
        f"light_far={count('light-far') if target_luma is not None else 'na'}", f"close_sharp={count('close-sharp')}",
        f"changed={changed}", f"weight={sum(before)}>{sum(after)}",
    ]
    return ";".join(parts)
