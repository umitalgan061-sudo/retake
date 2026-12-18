"""R126: does the target photo's hair look like the person's own hair?

"Yüz değiştir" (face swap) replaces the inner face only; the head, hairline
and hair stay from the input photo. On 18 Dec (beach photo) the result kept
the input's hair, which did not match the person, while the automatic method
had chosen a face swap because the face was frontal and large enough.

This module measures, on the target and on the 25 references, a small band of
pixels just above and beside the detected face box (hairline, temples) and
compares three numbers relative to the same photo's own skin:

* ``rel_luma``  — hair lightness minus skin lightness (Lab L, 0..100),
* ``rel_chroma`` — hair colour minus skin colour (Lab a/b distance sign-free
  as two components),
* ``coverage``  — share of the band that is not skin (hair, or bald/forehead).

Relative values cancel much of the scene light: harsh sun brightens skin and
hair together. Background pixels can enter the band (sky, a wall), so the
verdict needs a large difference beyond the references' own spread and at
least five measured references; anything that cannot be measured reports
``unmeasured``. Report-only (``X-Retake-Hair-Match``): it never changes the
route or the result. The browser shows it as a recommendation to use the
"Baştan çiz" (head redraw) method, which redraws hair from the references.
"""
from __future__ import annotations

import math
from statistics import median
from typing import Any, Mapping, Sequence

MIN_REFERENCES = 5
MIN_BAND_PIXELS = 120
# Lab distance to the face's own skin median under which a pixel is "skin".
SKIN_DISTANCE = 16.0
# Minimum absolute differences that count, whatever the reference spread.
LUMA_DIFF, CHROMA_DIFF, COVERAGE_DIFF = 22.0, 14.0, .40
SPREAD_FACTOR = 3.0


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def box_from_bounds(bounds: Mapping[str, Any] | None) -> list[float] | None:
    """{x, y, width, height} → [x0, y0, x1, y1] or None."""
    if not isinstance(bounds, Mapping):
        return None
    values = [_number(bounds.get(key)) for key in ("x", "y", "width", "height")]
    if any(value is None for value in values) or values[2] <= 0 or values[3] <= 0:
        return None
    x, y, width, height = values
    return [x, y, x + width, y + height]


def measure_hair(image, box: Sequence[float] | None) -> dict[str, float] | None:
    """Hair band statistics of one BGR photo around one face box (pixels)."""
    import cv2
    import numpy as np
    if image is None or getattr(image, "ndim", 0) != 3 or box is None or len(box) != 4:
        return None
    values = [_number(value) for value in box]
    if any(value is None for value in values):
        return None
    x0, y0, x1, y1 = values
    width, height = x1 - x0, y1 - y0
    if width < 24 or height < 24:
        return None
    rows, cols = image.shape[:2]
    # Work on a bounded scale: the face box about 160 px wide.
    scale = min(1.0, 160.0 / width)
    if scale < 1.0:
        image = cv2.resize(image, (max(1, round(cols * scale)), max(1, round(rows * scale))), interpolation=cv2.INTER_AREA)
        x0, y0, x1, y1, width, height = (v * scale for v in (x0, y0, x1, y1, width, height))
        rows, cols = image.shape[:2]
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB).astype(np.float32)
    lab[:, :, 0] *= 100.0 / 255.0
    lab[:, :, 1:] -= 128.0

    def region(ax0, ay0, ax1, ay1):
        a = max(0, int(round(ax0))); b = max(0, int(round(ay0)))
        c = min(cols, int(round(ax1))); d = min(rows, int(round(ay1)))
        if c <= a or d <= b:
            return np.zeros((0, 3), np.float32)
        return lab[b:d, a:c].reshape(-1, 3)

    # Skin: cheeks and nose (inner lower-middle face), away from brows and beard.
    skin = region(x0 + .25 * width, y0 + .42 * height, x1 - .25 * width, y0 + .68 * height)
    if len(skin) < 60:
        return None
    skin_median = np.median(skin, axis=0)
    # Hairline band above the box and two temple strips beside its upper half.
    band = np.concatenate([
        region(x0 + .08 * width, y0 - .22 * height, x1 - .08 * width, y0 + .04 * height),
        region(x0 - .14 * width, y0 + .02 * height, x0 + .04 * width, y0 + .38 * height),
        region(x1 - .04 * width, y0 + .02 * height, x1 + .14 * width, y0 + .38 * height),
    ])
    if len(band) < MIN_BAND_PIXELS:
        return None
    distance = np.linalg.norm(band - skin_median, axis=1)
    hair = band[distance >= SKIN_DISTANCE]
    coverage = float(len(hair)) / float(len(band))
    result = {"coverage": round(coverage, 3), "skin_luma": round(float(skin_median[0]), 1)}
    if len(hair) >= MIN_BAND_PIXELS // 3:
        hair_median = np.median(hair, axis=0)
        result.update({
            "rel_luma": round(float(hair_median[0] - skin_median[0]), 1),
            "rel_a": round(float(hair_median[1] - skin_median[1]), 1),
            "rel_b": round(float(hair_median[2] - skin_median[2]), 1),
        })
    return result


def _spread(values: Sequence[float]) -> float:
    center = median(values)
    return median(abs(value - center) for value in values)


def compare(target: Mapping[str, Any] | None, references: Sequence[Mapping[str, Any] | None]) -> dict[str, Any]:
    """Verdict ``differs`` / ``similar`` / ``unmeasured`` with the numbers."""
    measured = [item for item in references if isinstance(item, Mapping)]
    result: dict[str, Any] = {"status": "unmeasured", "references": len(measured)}
    if not isinstance(target, Mapping) or len(measured) < MIN_REFERENCES:
        return result
    reasons: list[str] = []
    numbers: dict[str, float] = {}
    coverages = [float(item["coverage"]) for item in measured if _number(item.get("coverage")) is not None]
    if len(coverages) >= MIN_REFERENCES and _number(target.get("coverage")) is not None:
        diff = float(target["coverage"]) - median(coverages)
        numbers["coverage"] = round(diff, 3)
        if abs(diff) > max(COVERAGE_DIFF, SPREAD_FACTOR * _spread(coverages)):
            reasons.append("coverage")
    lumas = [float(item["rel_luma"]) for item in measured if _number(item.get("rel_luma")) is not None]
    if len(lumas) >= MIN_REFERENCES and _number(target.get("rel_luma")) is not None:
        diff = float(target["rel_luma"]) - median(lumas)
        numbers["luma"] = round(diff, 1)
        if abs(diff) > max(LUMA_DIFF, SPREAD_FACTOR * _spread(lumas)):
            reasons.append("tone")
    colours = [(float(item["rel_a"]), float(item["rel_b"])) for item in measured
               if _number(item.get("rel_a")) is not None and _number(item.get("rel_b")) is not None]
    if (len(colours) >= MIN_REFERENCES and _number(target.get("rel_a")) is not None
            and _number(target.get("rel_b")) is not None):
        ca, cb = median(a for a, _ in colours), median(b for _, b in colours)
        diff = math.hypot(float(target["rel_a"]) - ca, float(target["rel_b"]) - cb)
        spread = median(math.hypot(a - ca, b - cb) for a, b in colours)
        numbers["colour"] = round(diff, 1)
        if diff > max(CHROMA_DIFF, SPREAD_FACTOR * spread):
            reasons.append("colour")
    if not numbers:
        return result
    result.update({"status": "differs" if reasons else "similar", "reasons": reasons, **numbers})
    return result


def hair_match_header(comparison: Mapping[str, Any]) -> str:
    """``v1;status=differs;refs=24;reasons=tone+colour;luma=-31.2;colour=18.4;coverage=.12``"""
    status = comparison.get("status") if comparison.get("status") in {"differs", "similar"} else "unmeasured"
    parts = ["v1", f"status={status}", f"refs={int(comparison.get('references') or 0)}"]
    if status != "unmeasured":
        parts.append("reasons=" + ("+".join(comparison.get("reasons") or []) or "none"))
        for key in ("luma", "colour", "coverage"):
            value = _number(comparison.get(key))
            if value is not None:
                parts.append(f"{key}={value:g}")
    return ";".join(parts)[:160]


def measure_hair_match(target_image, target_bounds, reference_paths: Sequence[Any],
                       reference_boxes: Sequence[Any] | None) -> str:
    """Engine entry point; every failure reports ``unmeasured``."""
    import cv2
    target = measure_hair(target_image, box_from_bounds(target_bounds))
    references: list[dict[str, float] | None] = []
    boxes = list(reference_boxes or [])
    if len(boxes) == len(reference_paths):
        for path, box in zip(reference_paths, boxes):
            try:
                references.append(measure_hair(cv2.imread(str(path), cv2.IMREAD_COLOR), box))
            except Exception:  # an unreadable photo is simply not measured
                references.append(None)
    return hair_match_header(compare(target, references))
