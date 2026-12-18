"""Photographic naturalness score (0-100) for an edited face.

A real photograph is self-consistent: the face and its surroundings share one
light, one sensor's grain and sharpness, one skin tone, and nothing marks
where one ends. A replaced face that "looks pasted" breaks at least one of
these. Each check compares the edited photo with the *original* photo, where
the face and its surroundings were consistent by construction:

    border     no step in brightness or colour where the edit ends
    tone       the face keeps the original face-to-neck/ear skin relation
    grain      the face's sensor noise matches the surrounding photo
    detail     facial micro-detail is neither waxy nor over-sharpened
    light      the face is lit from where the original face was lit

The original photo scores 100 on every check. It is an image-consistency
measurement, not a deepfake detector and not proof of authenticity; identity
is measured separately (ArcFace).
"""
from __future__ import annotations

import math
import os
from typing import Any

import cv2
import numpy as np

WEIGHTS = {"border": 0.25, "tone": 0.20, "grain": 0.15, "detail": 0.20, "light": 0.20}
# Error that halves a check's score (calibrated on the user's photos and on
# deliberately broken composites; see tests/test_photo_naturalness.py).
HALF_SCORE = {
    "border": 1.6,     # low-pass jump per 100 px of face width (Lab units)
    "tone": 5.0,       # Lab a/b distance of the face-to-skin relation
    "grain": 0.45,     # |log| ratio of face/surround noise vs original
    "detail": 0.55,    # |log| ratio of facial micro-detail vs original
    "light": 0.35,     # 1 - correlation of the face's broad shading
}
CHANGE_THRESHOLD = 3
UPPER_FACE_SHARE = 0.65
BORDER_PERCENTILE = 80
GRAIN_SIGMA = 0.7


def _lab(image: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(np.clip(image, 0, 255).astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)


def _score(error: float, half: float) -> float:
    return float(100.0 * 0.5 ** (max(0.0, error) / half))


def changed_mask(result: np.ndarray, original: np.ndarray) -> np.ndarray:
    """Where the edit changed the photo (filled, uint8 0/1)."""
    changed = (np.max(cv2.absdiff(result, original), axis=2) >= CHANGE_THRESHOLD).astype(np.uint8)
    changed = cv2.morphologyEx(changed, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(changed, 8)
    if count <= 1:
        return changed
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    region = (labels == largest).astype(np.uint8)
    # Fill holes (eyes or mouth the edit left untouched).
    flood = region.copy()
    pad = np.zeros((region.shape[0] + 2, region.shape[1] + 2), np.uint8)
    cv2.floodFill(flood, pad, (0, 0), 1)
    return region | (1 - flood)


def face_change_mask(result, original, region):
    """One visible-pixel measurement mask for scoring and correction."""
    x, y, w, h = region
    limit = np.zeros(result.shape[:2], np.uint8)
    cv2.rectangle(limit, (int(x - .35*w), int(y - .45*h)),
                  (int(x + 1.35*w), int(y + 1.3*h)), 1, -1)
    return changed_mask(cv2.GaussianBlur(result, (0, 0), 1.5),
                        cv2.GaussianBlur(original, (0, 0), 1.5)) & limit


def _rings(mask: np.ndarray, face_width: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(face core, inner band, outer ring) boolean masks."""
    k = max(3, int(face_width * 0.04)) | 1
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    core = cv2.erode(mask, kernel, iterations=2) > 0
    wide = max(5, int(face_width * 0.22)) | 1
    outer = (cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (wide, wide))) > 0) & (mask == 0)
    band = (cv2.dilate(mask, kernel) > 0) & ~(cv2.erode(mask, kernel) > 0)
    return core, band, outer


BORDER_CHANNELS = ("brightness", "red-green", "yellow-blue")
TONE_SHIFTS = ("redder", "greener", "yellower", "bluer")


def border_error(
    result: np.ndarray, original: np.ndarray, mask: np.ndarray, face_width: float,
    within: np.ndarray | None = None, details: dict | None = None
) -> float:
    """Low-pass step of the change (L, a, b) across the edit's edge, per 100 px of face width.

    Only where the original photo is smooth across the edge (skin continuing
    into skin): where the edit ends on an edge the photo already had (the
    hairline, a collar, the beard line) a change in tone is not a seam.
    """
    edge = cv2.Canny(mask * 255, 50, 150) > 0
    if not edge.any():
        return 0.0
    band = cv2.dilate(edge.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    if within is not None and (band & within).sum() >= 30:
        band &= within
    lab_original = _lab(original)
    broad = cv2.GaussianBlur(lab_original[:, :, 0], (0, 0), 3.0)
    texture = np.hypot(cv2.Sobel(broad, cv2.CV_32F, 1, 0), cv2.Sobel(broad, cv2.CV_32F, 0, 1))
    smooth = band & (texture <= np.percentile(texture[band], 50))
    if smooth.sum() >= 30:
        band = smooth
    change = cv2.GaussianBlur(_lab(result) - lab_original, (0, 0), 3.0)
    weights = (1.0, 1.6, 1.6)   # colour steps read worse than brightness steps
    steps = []
    for channel, weight in enumerate(weights):
        plane = change[:, :, channel]
        gradient = np.hypot(cv2.Sobel(plane, cv2.CV_32F, 1, 0), cv2.Sobel(plane, cv2.CV_32F, 0, 1))
        # 80th percentile: a seam runs along the edge; a few hair strands
        # crossing the edge are isolated points and must not decide.
        steps.append(weight * float(np.percentile(gradient[band], BORDER_PERCENTILE)))
    if details is not None:
        # R39: which channel decides the score (diagnosis only).
        details["border_channel"] = BORDER_CHANNELS[int(np.argmax(steps))]
    return max(steps) * 100.0 / max(face_width, 1.0)


def _tone_evidence(lab_r, lab_o, core, outer):
    if core.sum() < 50 or outer.sum() < 50:
        return None
    face_o = np.median(lab_o[core][:, 1:], axis=0)
    lum_o = float(np.median(lab_o[core][:, 0]))
    chroma = np.linalg.norm(lab_o[:, :, 1:] - face_o, axis=2)
    skin = outer & (chroma < 12.0) & (np.abs(lab_o[:, :, 0] - lum_o) < 45.0)
    if skin.sum() < 40:
        return None
    relation_o = face_o - np.median(lab_o[skin][:, 1:], axis=0)
    face_r = np.median(lab_r[core][:, 1:], axis=0)
    relation_r = face_r - np.median(lab_r[skin][:, 1:], axis=0)
    return relation_o - relation_r, face_o, lum_o


def tone_error(result: np.ndarray, original: np.ndarray, core: np.ndarray, outer: np.ndarray,
               details: dict | None = None) -> float | None:
    """Change of the face-to-surrounding-skin colour relation (Lab a/b)."""
    evidence = _tone_evidence(_lab(result), _lab(original), core, outer)
    if evidence is None:
        return None
    if details is not None:
        # R39: evidence is original relation minus result relation; the
        # result's face moved by its negative (a: +red/-green, b: +yellow/-blue).
        shift = -np.asarray(evidence[0], dtype=float)
        axis = int(np.argmax(np.abs(shift)))
        if abs(float(shift[axis])) >= 0.5:
            details["tone_shift"] = TONE_SHIFTS[axis * 2 + (0 if shift[axis] > 0 else 1)]
    return float(np.linalg.norm(evidence[0]))


TONE_FACTOR, TONE_CAP = .75, 5.0
TONE_FULL_FACTOR, TONE_FULL_CAP = 1.0, 8.0


def face_tone_drift(original, composite, bounds):
    """R100: Lab (a, b) the face needs to regain the photo's face-to-skin relation.

    Same evidence the tone check and the candidate use (visible pixels, the
    measured change mask and its outer skin ring). Positive a = toward red
    (the face read greener), positive b = toward yellow. None: unmeasured.
    """
    if (original is None or composite is None or original.ndim != 3 or original.shape[2] != 3
            or composite.ndim != 3 or composite.shape[:2] != original.shape[:2]):
        return None
    try:
        x, y, w, h = (float(bounds[key]) for key in ("x", "y", "width", "height"))
    except (TypeError, ValueError, KeyError):
        return None
    if not all(math.isfinite(v) for v in (x, y, w, h)) or min(w, h) < 48:
        return None
    if composite.shape[2] == 4:
        visible = np.where(composite[:, :, 3:4] > 0, composite[:, :, :3], original)
    else:
        visible = composite[:, :, :3]
    mask = face_change_mask(visible, original, (x, y, w, h))
    core, _, outer = _rings(mask, w)
    evidence = _tone_evidence(_lab(visible), _lab(original), core, outer)
    return None if evidence is None else np.asarray(evidence[0], dtype=float)


def tone_drift_header(before, after, factor=TONE_FACTOR, cap=TONE_CAP, attempted=True) -> str:
    """X-Retake-Tone-Drift: drift before/after the R31 tone step and whether the cap bit."""
    if not attempted:
        return "v1;status=not-attempted"
    if before is None:
        return "v1;status=unmeasured"
    parts = [f"before={before[0]:+.1f},{before[1]:+.1f}"]
    parts.append("after=unmeasured" if after is None else f"after={after[0]:+.1f},{after[1]:+.1f}")
    capped = bool(np.any(np.abs(factor * np.asarray(before)) > cap))
    parts.append(f"cap={'hit' if capped else 'ok'}")
    parts.append(f"mode={'full' if factor >= TONE_FULL_FACTOR else 'partial'}")
    return "v1;" + ";".join(parts)


def face_tone_candidate(original, composite, bounds, factor=TONE_FACTOR, cap=TONE_CAP):
    """Offer a small chroma correction supported by surrounding skin."""
    if (original is None or composite is None or original.ndim != 3 or original.shape[2] != 3
            or composite.shape != (*original.shape[:2], 4)):
        return None
    x, y, w, h = (float(bounds[key]) for key in ("x", "y", "width", "height"))
    if not all(math.isfinite(v) for v in (x, y, w, h)) or min(w, h) < 48:
        return None
    x0, y0 = max(0, int(x - .35*w)), max(0, int(y - .45*h))
    x1 = min(original.shape[1], math.ceil(x + 1.35*w))
    y1 = min(original.shape[0], math.ceil(y + 1.3*h))
    if min(x1-x0, y1-y0) < 48:
        return None
    source = original[y0:y1, x0:x1]
    patch = composite[y0:y1, x0:x1]
    matte = patch[:, :, 3].astype(np.float32) / 255
    visible = np.where(matte[:, :, None] > 0, patch[:, :, :3], source)
    lab_o, lab_r = _lab(source), _lab(visible)
    # Alpha is transport extent, NOT the changed-pixel region. Use the same
    # visible pixels and mask as final_naturalness, including its outer ring.
    full_visible = np.where(composite[:, :, 3:4] > 0, composite[:, :, :3], original)
    measured_mask = face_change_mask(full_visible, original, (x, y, w, h))
    full_core, _, full_outer = _rings(measured_mask, w)
    evidence = _tone_evidence(_lab(full_visible), _lab(original), full_core, full_outer)
    core = full_core[y0:y1, x0:x1]
    if evidence is None:
        return None
    drift, chroma, luma = evidence
    if np.linalg.norm(drift) < 2:
        return None
    # Restrict the change to upper-face skin supported by both images.
    # The lower beard, lip pigments and dark eyelashes keep their colour.
    similar = np.linalg.norm(lab_o[:, :, 1:] - chroma, axis=2)
    brightness = np.maximum(np.abs(lab_o[:, :, 0]-luma), np.abs(lab_r[:, :, 0]-luma))
    upper = np.clip((y + .70*h - np.arange(y0,y1)) / (.14*h), 0, 1)[:,None]
    # A smooth interior fade avoids adding a new hard color seam.
    distance = cv2.distanceTransform((matte > 0).astype(np.uint8), cv2.DIST_L2, 5)
    interior = np.clip(distance / max(2., .045*w), 0, 1)
    weight = (interior * core * upper * np.clip((20-similar)/10,0,1)
              * np.clip((45-brightness)/20,0,1))
    shift = np.clip(factor * drift, -cap, cap)
    corrected = lab_r.copy()
    corrected[:, :, 1:] += weight[:, :, None] * shift
    modified = np.clip(np.rint(corrected), 0, 255).astype(np.uint8)
    changed = np.any(modified[:, :, 1:] != lab_r[:, :, 1:], axis=2)
    if np.count_nonzero(changed) < 32:
        return None
    rgb = cv2.cvtColor(modified, cv2.COLOR_LAB2BGR)
    result = composite.copy()
    result[y0:y1, x0:x1, :3][changed] = rgb[changed]
    return result


def _noise_level(gray: np.ndarray, region: np.ndarray) -> float | None:
    """Fine-grain level (sensor noise + pore texture) on the flat pixels of a region.

    Mean |residual| below ~1 px, measured where the broad image is flat, so
    edges and features do not count. Median-based estimators read ~0 on phone
    JPEGs; this one separates real skin grain from smoothed skin.
    """
    if region.sum() < 80:
        return None
    residual = gray - cv2.GaussianBlur(gray, (0, 0), GRAIN_SIGMA)
    broad = cv2.GaussianBlur(gray, (0, 0), 2.0)
    gradient = np.hypot(cv2.Sobel(broad, cv2.CV_32F, 1, 0), cv2.Sobel(broad, cv2.CV_32F, 0, 1))
    flat = region & (gradient < np.percentile(gradient[region], 50))
    if flat.sum() < 40:
        return None
    return float(np.mean(np.abs(residual[flat]))) + 0.05


GRAIN_MATCH_MAX_GAIN = 2.5
GRAIN_MATCH_MIN_LOG = 0.08
GRAIN_MATCH_DITHER_SEED = 48


def grain_match_candidate(original, composite, bounds, allow_smoothing=True, report=None):
    """R48/R49: bring the face's fine grain back to the photo's face/surround relation.

    The swap and its upscaling smooth the skin (14 Dec padel: grain 73, the
    weakest check). This scales the face's OWN sub-pixel luminance residual,
    read exactly as ``grain_error`` reads it, on flat upper-face skin inside
    the delivered matte. It never copies texture from the original photo and
    leaves eyes, brows, lips, beard strokes and the matte boundary untouched;
    8-bit rounding is stochastic (fixed seed) so a sub-level gain survives.

    R49: the check reads the whole measured face core (a beard included),
    but only skin is changed. r48 applied the whole-core ratio (at most
    1.8x) to the skin alone, and production rejected it without saying which
    gate (padel r48: "visual-rejected" also meant "gain too small"). The skin
    gain is now searched so that the simulated result, dithering included,
    reaches the noise level the check expects (at most 2.5x, +/-6 levels).
    ``allow_smoothing=False`` (the target is itself a generated redraw)
    never makes the face smoother. ``report`` receives "want" and "skin".
    Returns a BGRA proposal (same alpha) or None when there is nothing to fix.
    """
    if (original is None or composite is None or original.ndim != 3 or original.shape[2] != 3
            or composite.shape != (*original.shape[:2], 4)):
        return None
    try:
        x, y, w, h = (float(bounds[key]) for key in ("x", "y", "width", "height"))
    except (KeyError, TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in (x, y, w, h)) or min(w, h) < 48:
        return None
    visible = np.where(composite[:, :, 3:4] > 0, composite[:, :, :3], original)
    mask = face_change_mask(visible, original, (x, y, w, h))
    if mask is None or int(mask.sum()) < 100:
        return None
    core, _, outer = _rings(mask, w)
    gray_o = cv2.cvtColor(original, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gray_r = cv2.cvtColor(visible, cv2.COLOR_BGR2GRAY).astype(np.float32)
    values = [_noise_level(gray, region) for gray, region in
              ((gray_o, core), (gray_o, outer), (gray_r, core), (gray_r, outer))]
    if any(value is None for value in values):
        return None
    face_o, ring_o, face_r, ring_r = values
    wanted = ring_r * face_o / ring_o
    ratio = wanted / face_r
    if isinstance(report, dict):
        report["want"] = round(float(ratio), 3)
    if not math.isfinite(ratio) or abs(math.log(ratio)) < GRAIN_MATCH_MIN_LOG:
        return None
    if ratio < 1 and not allow_smoothing:
        return None
    residual = gray_r - cv2.GaussianBlur(gray_r, (0, 0), GRAIN_SIGMA)
    broad = cv2.GaussianBlur(gray_r, (0, 0), 2.0)
    gradient = np.hypot(cv2.Sobel(broad, cv2.CV_32F, 1, 0), cv2.Sobel(broad, cv2.CV_32F, 0, 1))
    distance = cv2.distanceTransform((composite[:, :, 3] > 0).astype(np.uint8), cv2.DIST_L2, 5)
    interior = distance >= max(2.0, 0.03 * w)
    # Above the mouth: a new beard is real content, not grain to rescale.
    rows = np.arange(original.shape[0], dtype=np.float32)[:, None]
    upper = np.clip((y + 0.66 * h - rows) / (0.08 * h), 0, 1)
    region = core & interior & (upper > 0)
    if region.sum() < 80:
        return None
    flat = region & (gradient < np.percentile(gradient[region], 60)) & (np.abs(residual) < 9)
    if flat.sum() < 40:
        return None
    weight = cv2.GaussianBlur(flat.astype(np.float32), (0, 0), 1.0) * region * upper
    # Skin grain is about one level: plain rounding would erase most of a
    # 20-40 % gain. Round stochastically (fixed seed: reproducible) so the
    # expected value of every pixel is exactly its scaled residual.
    dither = np.random.default_rng(GRAIN_MATCH_DITHER_SEED).random(gray_r.shape, dtype=np.float32)
    active = weight > 0
    base = visible.astype(np.float32)

    def delta_for(gain):
        return np.clip((gain - 1.0) * residual * weight, -6, 6)

    def apply(gain):
        # Exactly the delivered pixels: 8-bit channels, the same dither.
        moved = np.floor(base + delta_for(gain)[:, :, None] + dither[:, :, None])
        return np.where(active[:, :, None], np.clip(moved, 0, 255), base).astype(np.uint8)

    def measured(gain):
        gray = cv2.cvtColor(apply(gain), cv2.COLOR_BGR2GRAY).astype(np.float32)
        level = _noise_level(gray, core)
        return None if level is None else abs(math.log(level / wanted))

    # Golden-section search of the skin gain on the simulated check.
    low, high = (1.0, GRAIN_MATCH_MAX_GAIN) if ratio > 1 else (1 / GRAIN_MATCH_MAX_GAIN, 1.0)
    golden = (math.sqrt(5) - 1) / 2
    a, b = high - golden * (high - low), low + golden * (high - low)
    fa, fb = measured(a), measured(b)
    for _ in range(14):
        if fa is None or fb is None:
            return None
        if fa <= fb:
            high, b, fb = b, a, fa
            a = high - golden * (high - low)
            fa = measured(a)
        else:
            low, a, fa = a, b, fb
            b = low + golden * (high - low)
            fb = measured(b)
    gain = float((low + high) / 2)
    if isinstance(report, dict):
        report["skin"] = round(gain, 3)
    adjusted = apply(gain)
    changed = region & np.any(adjusted != visible, axis=2) & (composite[:, :, 3] > 0)
    if np.count_nonzero(changed) < 32:
        return None
    result = composite.copy()
    result[:, :, :3][changed] = adjusted[changed]
    return result


def grain_error(result: np.ndarray, original: np.ndarray, core: np.ndarray, outer: np.ndarray) -> float | None:
    gray_o = cv2.cvtColor(original, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gray_r = cv2.cvtColor(result, cv2.COLOR_BGR2GRAY).astype(np.float32)
    values = [_noise_level(gray, region) for gray, region in
              ((gray_o, core), (gray_o, outer), (gray_r, core), (gray_r, outer))]
    if any(value is None for value in values):
        return None
    face_o, ring_o, face_r, ring_r = values
    return abs(math.log((face_r / ring_r) / (face_o / ring_o)))


def detail_error(result: np.ndarray, original: np.ndarray, core: np.ndarray) -> float | None:
    """|log| change of facial micro-detail energy (waxy or over-sharpened)."""
    if core.sum() < 80:
        return None
    gray_o = cv2.cvtColor(original, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gray_r = cv2.cvtColor(result, cv2.COLOR_BGR2GRAY).astype(np.float32)
    high_o = gray_o - cv2.GaussianBlur(gray_o, (0, 0), 1.25)
    high_r = gray_r - cv2.GaussianBlur(gray_r, (0, 0), 1.25)
    energy_o = math.sqrt(float(np.mean(high_o[core] ** 2)))
    energy_r = math.sqrt(float(np.mean(high_r[core] ** 2)))
    if energy_o < 0.6:
        return None   # a very soft original has no texture level to compare with
    return abs(math.log((energy_r + 0.25) / (energy_o + 0.25)))


def light_error(result: np.ndarray, original: np.ndarray, core: np.ndarray, face_width: float) -> float | None:
    """1 - correlation of the face's broad shading with the original's."""
    if core.sum() < 200:
        return None
    sigma = max(2.0, face_width * 0.10)
    broad = lambda image: cv2.GaussianBlur(_lab(image)[:, :, 0], (0, 0), sigma)
    a, b = broad(result)[core], broad(original)[core]
    a, b = a - a.mean(), b - b.mean()
    spread = math.sqrt(float((a * a).sum()) * float((b * b).sum()))
    if spread < 1e-6 or float(np.std(b)) < 1.5:
        return None   # flat light: no direction to compare
    return 1.0 - float((a * b).sum()) / spread


def naturalness(
    result: np.ndarray,
    original: np.ndarray,
    face_width: float | None = None,
    mask: np.ndarray | None = None,
    region: tuple[float, float, float, float] | None = None,
) -> dict[str, Any]:
    """{'score': 0..100 | None, 'checks': {name: 0..100}, 'errors': {...}}."""
    if result is None or original is None or result.shape != original.shape or result.ndim != 3:
        return {"score": None, "checks": {}, "errors": {}}
    result = result[:, :, :3]
    original = original[:, :, :3]
    if mask is None:
        changed = None
        if region is not None:
            # Only the face's neighbourhood counts: a re-saved photo differs
            # by a few levels everywhere.
            x, y, w, h = region
            changed = face_change_mask(result, original, region)
            if face_width is None:
                face_width = float(w)
        mask = changed if changed is not None else changed_mask(result, original)
    else:
        mask = (mask > 0).astype(np.uint8)
    if int(mask.sum()) < 100:
        return {"score": 100.0, "checks": {name: 100.0 for name in WEIGHTS}, "errors": {}}
    if face_width is None:
        x, y, w, h = cv2.boundingRect(mask)
        face_width = float(max(w, 1))
    core, _, outer = _rings(mask, face_width)
    # Seams and light are read on the upper face (forehead, temples, cheeks):
    # below the mouth a new beard is real content, it may end on the jaw line
    # and darkens the broad shading. The jaw rim has its own detector.
    x, y, w, h = cv2.boundingRect(mask)
    upper = np.zeros(mask.shape, bool)
    upper[: y + int(h * UPPER_FACE_SHARE)] = True
    details: dict[str, str] = {}
    errors = {
        "border": border_error(result, original, mask, face_width, upper, details),
        "tone": tone_error(result, original, core, outer, details),
        "grain": grain_error(result, original, core, outer),
        "detail": detail_error(result, original, core),
        "light": light_error(result, original, core & upper, face_width),
    }
    checks = {name: round(_score(error, HALF_SCORE[name]), 1) for name, error in errors.items() if error is not None}
    if not checks:
        return {"score": None, "checks": {}, "errors": errors}
    total_weight = sum(WEIGHTS[name] for name in checks)
    # Weighted geometric mean: one broken check cannot be averaged away.
    log_mean = sum(WEIGHTS[name] * math.log(max(checks[name], 1.0) / 100.0) for name in checks) / total_weight
    return {
        "score": round(100.0 * math.exp(log_mean), 1),
        "checks": checks,
        "errors": {name: (None if value is None else round(float(value), 4)) for name, value in errors.items()},
        "details": details,
    }


WORDS = {
    "border": "kenar",
    "tone": "ten uyumu",
    "grain": "gren",
    "detail": "detay",
    "light": "ışık",
}


def weakest(report: dict[str, Any]) -> str | None:
    checks = report.get("checks") or {}
    if not checks:
        return None
    name = min(checks, key=checks.get)
    return WORDS.get(name, name) if checks[name] < 70 else None


# R110: report-only scene light profile and the tone strategy an adaptive
# step *would* pick. The R100 tone step uses one setting for every photo
# (partial ×0.75 ±5, or full with the operator flag). A night photo's skin
# ring is noisy, a snow photo clips, a coloured cast is part of the scene, and
# pink hair next to the face colours the ring the tone step compares with.
# Measured on the photo alone (the face box excluded); nothing is changed.
SCENE_DARK_L = 28.0        # median L* (0..100) below this: low light
SCENE_BRIGHT_L = 72.0      # median L* above this, or many clipped pixels: high key
SCENE_CLIPPED = 0.10       # share of pixels at L* ≥ 96
SCENE_CAST = 4.0           # near-neutral surfaces this far from grey: a coloured cast
NEUTRAL_CHROMA = 15.0      # surfaces below this chroma are grey-ish, so they show the cast
NEUTRAL_SHARE = 0.15       # at least this share of the scene must be near-neutral
RING_CHROMA = 28.0         # median chroma of the ring around the face: strong colour nearby
SCENE_PROFILES = ("low-light", "high-key", "colour-cast", "colour-near-face")


def scene_light(original: np.ndarray, bounds) -> dict[str, Any] | None:
    """Photo-only light measurements (L* 0..100, a*/b* centred) and profiles."""
    if original is None or original.ndim != 3 or original.shape[2] < 3:
        return None
    try:
        x, y, w, h = (float(bounds[key]) for key in ("x", "y", "width", "height"))
    except (TypeError, ValueError, KeyError):
        return None
    if not all(math.isfinite(v) for v in (x, y, w, h)) or min(w, h) < 48:
        return None
    height, width = original.shape[:2]
    lab = _lab(original[:, :, :3])
    lightness = lab[:, :, 0] * (100.0 / 255.0)
    a, b = lab[:, :, 1] - 128.0, lab[:, :, 2] - 128.0
    face = np.zeros((height, width), bool)
    x0, y0 = max(0, int(x)), max(0, int(y))
    x1, y1 = min(width, int(math.ceil(x + w))), min(height, int(math.ceil(y + h)))
    if x1 - x0 < 8 or y1 - y0 < 8:
        return None
    face[y0:y1, x0:x1] = True
    scene = ~face
    if int(scene.sum()) < 500:
        scene = np.ones_like(face)
    pad = int(round(0.35 * max(w, h)))
    ring = np.zeros_like(face)
    ring[max(0, y0 - pad):min(height, y1 + pad), max(0, x0 - pad):min(width, x1 + pad)] = True
    ring &= ~face
    median_l = float(np.median(lightness[scene]))
    clipped = float(np.mean(lightness[scene] >= 96.0))
    neutral = scene & (np.hypot(a, b) < NEUTRAL_CHROMA) & (lightness > 8.0) & (lightness < 96.0)
    cast = ((float(np.median(a[neutral])), float(np.median(b[neutral])))
            if int(neutral.sum()) >= NEUTRAL_SHARE * int(scene.sum()) else None)
    ring_chroma = float(np.median(np.hypot(a[ring], b[ring]))) if int(ring.sum()) >= 200 else None
    profiles = []
    if median_l < SCENE_DARK_L:
        profiles.append("low-light")
    if median_l > SCENE_BRIGHT_L or clipped >= SCENE_CLIPPED:
        profiles.append("high-key")
    if cast is not None and math.hypot(*cast) >= SCENE_CAST:
        profiles.append("colour-cast")
    if ring_chroma is not None and ring_chroma >= RING_CHROMA:
        profiles.append("colour-near-face")
    return {"luma": median_l, "clipped": clipped, "cast": cast, "ring_chroma": ring_chroma, "profiles": profiles}


def adaptive_tone_choice(profiles) -> tuple[str, str]:
    """(mode, reason) an adaptive tone step would use for these profiles (shadow)."""
    profiles = set(profiles or ())
    if "colour-near-face" in profiles:
        return "skip", "colour-near-face"      # the skin ring is coloured by hair/clothes
    if "low-light" in profiles:
        return "partial", "low-light"          # noisy ring: keep the smaller step
    if "high-key" in profiles:
        return "partial", "high-key"           # clipped skin carries no colour
    if "colour-cast" in profiles:
        return "full", "colour-cast"           # the cast belongs to the scene: match it
    return "partial", "normal"


def scene_light_header(original, bounds, current_mode: str = "partial") -> str:
    """Report-only X-Retake-Scene-Light value (R110)."""
    measured = scene_light(original, bounds)
    if measured is None:
        return "v1;status=unmeasured"
    would, reason = adaptive_tone_choice(measured["profiles"])
    parts = [f"luma={measured['luma']:.0f}", f"clipped={measured['clipped']:.2f}",
             "cast=unmeasured" if measured["cast"] is None else f"cast={measured['cast'][0]:+.1f},{measured['cast'][1]:+.1f}",
             "ring_chroma=unmeasured" if measured["ring_chroma"] is None else f"ring_chroma={measured['ring_chroma']:.0f}",
             "profile=" + (",".join(measured["profiles"]) or "normal"),
             f"tone_now={current_mode}", f"tone_would={would}", f"reason={reason}"]
    return "v1;" + ";".join(parts)


# R123: opt-in adaptive scene tone (RETAKE_SCENE_TONE=1, default off). The
# R110 profile picks the setting of the existing face-only tone step: skip it
# when strong colour next to the face (hair, clothes) colours the skin ring it
# compares with, keep the smaller step for noisy low-light or clipped
# high-key rings, and match fully when a measured cast belongs to the scene.
# The tone step still changes only face skin inside its matte, and its result
# is still kept only when measured_finish shows a gain; nothing else in the
# photo is recoloured.
def scene_tone_enabled(env=None) -> bool:
    env = os.environ if env is None else env
    return env.get("RETAKE_SCENE_TONE") == "1"


def scene_tone_settings(original, bounds, operator_full: bool = False):
    """(mode, reason, factor, cap) for the tone step; mode 'skip' means do not run it.

    Unmeasured scene: the operator's setting stays (reason 'unmeasured').
    """
    measured = scene_light(original, bounds)
    if measured is None:
        mode, reason = ("full" if operator_full else "partial"), "unmeasured"
    else:
        mode, reason = adaptive_tone_choice(measured["profiles"])
    if mode == "full":
        return mode, reason, TONE_FULL_FACTOR, TONE_FULL_CAP
    if mode == "partial":
        return mode, reason, TONE_FACTOR, TONE_CAP
    return "skip", reason, 0.0, 0.0


def scene_tone_header(enabled: bool, mode: str | None = None, reason: str | None = None,
                      status: str | None = None) -> str:
    """X-Retake-Scene-Tone value (R123)."""
    if not enabled:
        return "v1;status=off"
    if mode is None:
        return f"v1;status={status or 'not-attempted'}"
    return f"v1;mode={mode};reason={reason or 'unknown'};status={status or 'not-attempted'}"
