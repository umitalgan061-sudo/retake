"""Mesh-guided finishing of the finest facial features (Retake v24).

``match_photo_texture`` matches *one* sharpness ratio over the whole face.
Swaps go soft (or ring) in specific places — eyelashes and lid creases, brow
hair, lip lines, nostril rims, teeth — and the iris often loses its
catchlight, which makes the eyes look dead. A single face-wide ratio cannot
fix that: it sharpens the cheeks while the eyes stay soft.

This module measures every feature on the browser's 478-point target mesh
against the original photo and corrects only that feature:

* soft feature → restore the result's *own* fine and mid detail (bounded
  unsharp gain). No texture is copied from the target, so the target
  person's features cannot leak into the new face;
* over-sharpened feature (halos, ringing) → soften towards the photo's focus;
* lost catchlight → the original photo's specular highlight is put back on
  the iris. A catchlight is the scene's light source, not identity;
* grey, yellow or blown-out eye whites → the sclera's tone is pulled
  towards the photo's own sclera under the same light (bounded Lab shift).

Feature positions in the result are re-aligned with phase correlation, so
head-fit and jaw warps (a few percent of the face width) are tolerated. The
engine keeps a refinement only if ArcFace and the regional detail gate still
verify it. A heuristic finishing step, not an authenticity measure.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import cv2
import numpy as np

MESH_POINTS = 478

# MediaPipe Face Mesh indices. "_r" is the subject's right (image left).
FEATURES: dict[str, tuple[int, ...]] = {
    "eye_r": (33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246),
    "eye_l": (263, 249, 390, 373, 374, 380, 381, 382, 362, 398, 384, 385, 386, 387, 388, 466),
    "brow_r": (46, 53, 52, 65, 55, 70, 63, 105, 66, 107),
    "brow_l": (276, 283, 282, 295, 285, 300, 293, 334, 296, 336),
    "lips": (61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185),
    "nose_tip": (1, 4, 98, 2, 327, 129, 358, 64, 294),
    "mouth_inner": (78, 95, 88, 178, 87, 14, 317, 402, 318, 324, 308, 415, 310, 311, 312, 13, 82, 81, 80, 191),
}
# Point sets that are not an ordered outline: use their convex hull.
HULL_FEATURES = frozenset({"brow_r", "brow_l", "nose_tip"})
# Dilation (fraction of the feature's larger side): eyes include lashes and
# the lid crease, brows their hair, lips the vermilion border.
MARGINS = {"eye": 0.30, "brow": 0.15, "lips": 0.10, "nose": 0.06, "mouth": 0.0}
# (iris centre, iris ring, (upper lid, lower lid, corner, corner)).
IRISES = {
    "eye_r": (468, (469, 470, 471, 472), (159, 145, 33, 133)),
    "eye_l": (473, (474, 475, 476, 477), (386, 374, 362, 263)),
}
FEATURE_LABELS = {
    "eye_r": "sağ göz", "eye_l": "sol göz", "brow_r": "sağ kaş", "brow_l": "sol kaş",
    "lips": "dudak", "nose_tip": "burun ucu", "mouth_inner": "dişler",
}

FINE_SIGMA = 1.0          # lashes, brow hair, pores, sensor grain
MID_SIGMA = 2.4           # lid crease, lip lines, nostril rim
RESTORE_BELOW = 0.90      # softer than 90 % of the photo's detail → restore
SOFTEN_ABOVE = 1.70       # above 170 % → ringing/halo, soften
RESTORE_TARGET = 1.0
SOFTEN_TARGET = 1.25
MAX_RESTORE_GAIN = 1.2    # at most 2.2× the result's own band
MAX_SOFTEN = 0.6
BAND_CLIP = 24.0
MIN_BASELINE = 1.0        # the photo itself has no detail here: nothing to match
MIN_FEATURE_PIXELS = 48
MAX_SHIFT_RATIO = 0.08    # of the face width
MIN_SHIFT_RESPONSE = 0.10
# Catchlights
MIN_IRIS_RADIUS = 2.5
MIN_EYE_OPENNESS = 0.18
HIGHLIGHT_PEAK = 185.0
HIGHLIGHT_CONTRAST = 55.0
MAX_HIGHLIGHT_FRACTION = 0.25
PRESENT_PEAK_LOSS = 25.0
PRESENT_AREA_FRACTION = 0.35
CATCHLIGHT_OPACITY = 0.92
# A catchlight only goes onto a dark iris/pupil: anywhere brighter means
# the alignment is off, and a white dot on the eye white or skin would show.
MAX_DESTINATION_LUMA = 140.0
# Inside the iris only: a wider disk reaches the (bright) sclera.
IRIS_DISK_SCALE = 0.9
# Sclera (eye white) tone, in Lab: trigger, strength and hard caps.
SCLERA_TRIGGER_L = 6.0
SCLERA_TRIGGER_AB = 5.0
SCLERA_STRENGTH = 0.7
SCLERA_MAX_L = 18.0
SCLERA_MAX_AB = 10.0
MIN_SCLERA_PIXELS = 30


def _kind(name: str) -> str:
    return name.split("_", 1)[0]


def _luma(image: np.ndarray) -> np.ndarray:
    return image[:, :, 0] * 0.114 + image[:, :, 1] * 0.587 + image[:, :, 2] * 0.299


def valid_mesh(landmarks: Any, shape: tuple[int, int]) -> np.ndarray | None:
    try:
        points = np.asarray(landmarks, np.float32)
    except (TypeError, ValueError):
        return None
    if points.shape != (MESH_POINTS, 2) or not np.isfinite(points).all():
        return None
    height, width = shape
    margin = 0.25 * max(height, width)
    if (points[:, 0] < -margin).any() or (points[:, 0] > width + margin).any() \
            or (points[:, 1] < -margin).any() or (points[:, 1] > height + margin).any():
        return None
    return points


def feature_mask(points: np.ndarray, name: str, shape: tuple[int, int]) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    """Feathered 0..1 mask of one feature and its pixel bounding box."""
    outline = np.round(points[list(FEATURES[name])]).astype(np.int32)
    if name in HULL_FEATURES:
        outline = cv2.convexHull(outline).reshape(-1, 2)
    binary = np.zeros(shape, np.uint8)
    cv2.fillPoly(binary, [outline], 255)
    x, y, w, h = cv2.boundingRect(outline)
    size = max(w, h)
    grow = int(round(MARGINS[_kind(name)] * size))
    if grow > 0:
        binary = cv2.dilate(binary, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * grow + 1, 2 * grow + 1)))
    sigma = max(1.0, 0.3 * grow) if grow > 0 else 0.8
    mask = cv2.GaussianBlur(binary.astype(np.float32) / 255.0, (0, 0), sigma)
    return mask, (x - grow, y - grow, w + 2 * grow, h + 2 * grow)


def estimate_shift(target_luma: np.ndarray, result_luma: np.ndarray,
                   box: tuple[int, int, int, int], max_shift: float) -> tuple[float, float]:
    """Where the feature sits in the result relative to the photo (px)."""
    height, width = target_luma.shape
    x, y, w, h = box
    pad_x, pad_y = max(8, w // 2), max(8, h // 2)
    x0, y0 = max(0, x - pad_x), max(0, y - pad_y)
    x1, y1 = min(width, x + w + pad_x), min(height, y + h + pad_y)
    if x1 - x0 < 16 or y1 - y0 < 16:
        return 0.0, 0.0
    a = np.ascontiguousarray(target_luma[y0:y1, x0:x1], np.float32)
    b = np.ascontiguousarray(result_luma[y0:y1, x0:x1], np.float32)
    window = cv2.createHanningWindow((x1 - x0, y1 - y0), cv2.CV_32F)
    try:
        (dx, dy), response = cv2.phaseCorrelate(a - a.mean(), b - b.mean(), window)
    except cv2.error:
        return 0.0, 0.0
    if not (math.isfinite(dx) and math.isfinite(dy)) or response < MIN_SHIFT_RESPONSE \
            or math.hypot(dx, dy) > max_shift:
        return 0.0, 0.0
    return float(dx), float(dy)


def _translate(image: np.ndarray, dx: float, dy: float) -> np.ndarray:
    if abs(dx) < 1e-3 and abs(dy) < 1e-3:
        return image
    matrix = np.float32([[1, 0, dx], [0, 1, dy]])
    return cv2.warpAffine(image, matrix, (image.shape[1], image.shape[0]),
                          flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def _band(luma: np.ndarray, low: float, high: float) -> np.ndarray:
    fine = luma if low <= 0 else cv2.GaussianBlur(luma, (0, 0), low)
    return fine - cv2.GaussianBlur(luma, (0, 0), high)


def _energy(band: np.ndarray, weight: np.ndarray) -> float:
    total = float(weight.sum())
    if total < 1.0:
        return 0.0
    return math.sqrt(float((band * band * weight).sum()) / total)


def _ratio(result: float, original: float) -> float:
    return (result + 0.25) / (original + 0.25)


def _quality(ratio: float) -> float:
    return math.exp(-0.72 * abs(math.log(max(1e-6, ratio))))


def _measure(target_luma: np.ndarray, result_luma: np.ndarray, masks: dict[str, tuple[np.ndarray, np.ndarray]]) -> dict[str, dict[str, float]]:
    target_fine, target_mid = _band(target_luma, 0, FINE_SIGMA), _band(target_luma, FINE_SIGMA, MID_SIGMA)
    result_fine, result_mid = _band(result_luma, 0, FINE_SIGMA), _band(result_luma, FINE_SIGMA, MID_SIGMA)
    measured = {}
    for name, (target_mask, result_mask) in masks.items():
        baseline_fine = _energy(target_fine, target_mask)
        if baseline_fine < MIN_BASELINE:
            continue
        measured[name] = {
            "fine": _ratio(_energy(result_fine, result_mask), baseline_fine),
            "mid": _ratio(_energy(result_mid, result_mask), _energy(target_mid, target_mask)),
        }
    return measured


def _iris_geometry(points: np.ndarray, eye: str) -> tuple[np.ndarray, float, float]:
    centre_index, ring, (upper, lower, corner_a, corner_b) = IRISES[eye]
    centre = points[centre_index]
    radius = float(np.mean(np.linalg.norm(points[list(ring)] - centre, axis=1)))
    width = float(np.linalg.norm(points[corner_a] - points[corner_b]))
    openness = float(np.linalg.norm(points[upper] - points[lower])) / max(width, 1e-6)
    return centre, radius, openness


def _disk(shape: tuple[int, int], centre: np.ndarray, radius: float) -> np.ndarray:
    mask = np.zeros(shape, np.uint8)
    cv2.circle(mask, (int(round(centre[0])), int(round(centre[1]))), max(1, int(round(radius))), 1, -1)
    return mask.astype(bool)


def restore_catchlight(target: np.ndarray, result: np.ndarray, points: np.ndarray, eye: str,
                       shift: tuple[float, float], weight: np.ndarray) -> tuple[np.ndarray, str]:
    """Put the photo's own specular highlight back on a dull iris."""
    centre, radius, openness = _iris_geometry(points, eye)
    if radius < MIN_IRIS_RADIUS or openness < MIN_EYE_OPENNESS:
        return result, "closed"
    shape = target.shape[:2]
    disk = _disk(shape, centre, radius * IRIS_DISK_SCALE)
    if int(disk.sum()) < 8:
        return result, "small"
    target_luma = _luma(target.astype(np.float32))
    values = target_luma[disk]
    median, peak = float(np.median(values)), float(values.max())
    if peak < HIGHLIGHT_PEAK or peak - median < HIGHLIGHT_CONTRAST:
        return result, "none-in-photo"
    threshold = max(170.0, median + 0.6 * (peak - median))
    highlight = disk & (target_luma >= threshold)
    area = int(highlight.sum())
    if area == 0 or area > MAX_HIGHLIGHT_FRACTION * int(disk.sum()):
        return result, "not-specular"
    dx, dy = shift
    shifted_disk = _disk(shape, centre + np.float32([dx, dy]), radius * IRIS_DISK_SCALE)
    result_luma = _luma(result)
    result_values = result_luma[shifted_disk]
    if result_values.size and float(result_values.max()) >= peak - PRESENT_PEAK_LOSS \
            and int((result_values >= threshold).sum()) >= PRESENT_AREA_FRACTION * area:
        return result, "present"
    destination = _translate(highlight.astype(np.float32), dx, dy) > 0.5
    if not destination.any() or float(np.median(result_luma[destination])) > MAX_DESTINATION_LUMA:
        return result, "misaligned"
    alpha = cv2.dilate(highlight.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(np.float32)
    alpha = cv2.GaussianBlur(alpha, (0, 0), 0.6) * CATCHLIGHT_OPACITY
    alpha = _translate(alpha, dx, dy) * weight
    light = _translate(target.astype(np.float32), dx, dy)
    restored = result * (1.0 - alpha[:, :, None]) + light * alpha[:, :, None]
    return restored, "restored"


def _sclera_mask(points: np.ndarray, eye: str, shape: tuple[int, int]) -> np.ndarray:
    """Eye opening without its rim (lashes) and without the iris."""
    centre, radius, _ = _iris_geometry(points, eye)
    mask = np.zeros(shape, np.uint8)
    cv2.fillPoly(mask, [np.round(points[list(FEATURES[eye])]).astype(np.int32)], 1)
    mask = cv2.erode(mask, np.ones((3, 3), np.uint8))
    cv2.circle(mask, (int(round(centre[0])), int(round(centre[1]))), max(1, int(round(radius * 1.1))), 0, -1)
    return mask.astype(bool)


def _bright_half_lab(lab: np.ndarray, mask: np.ndarray) -> np.ndarray | None:
    values = lab[mask]
    if len(values) < MIN_SCLERA_PIXELS:
        return None
    # The sclera is the brighter half of the opening; lid shadow and stray
    # lashes are the darker half.
    keep = values[:, 0] >= np.median(values[:, 0])
    return values[keep].mean(axis=0) if keep.sum() >= MIN_SCLERA_PIXELS // 2 else None


def correct_sclera(target: np.ndarray, result: np.ndarray, points: np.ndarray, eye: str,
                   shift: tuple[float, float], weight: np.ndarray) -> tuple[np.ndarray, str]:
    """Match the eye white's tone to the photo's own sclera, bounded."""
    _, radius, openness = _iris_geometry(points, eye)
    if radius < MIN_IRIS_RADIUS or openness < MIN_EYE_OPENNESS:
        return result, "closed"
    shape = target.shape[:2]
    target_mask = _sclera_mask(points, eye, shape)
    result_mask = _translate(target_mask.astype(np.float32), *shift) > 0.5
    if int(target_mask.sum()) < MIN_SCLERA_PIXELS or int(result_mask.sum()) < MIN_SCLERA_PIXELS:
        return result, "small"
    ys, xs = np.nonzero(target_mask | result_mask)
    pad = 4
    y0, y1 = max(0, ys.min() - pad), min(shape[0], ys.max() + pad + 1)
    x0, x1 = max(0, xs.min() - pad), min(shape[1], xs.max() + pad + 1)
    to_lab = lambda image: cv2.cvtColor(np.clip(image[y0:y1, x0:x1], 0, 255).astype(np.float32) / 255.0, cv2.COLOR_BGR2LAB)
    target_lab, result_lab = to_lab(target), to_lab(result)
    reference = _bright_half_lab(target_lab, target_mask[y0:y1, x0:x1])
    current = _bright_half_lab(result_lab, result_mask[y0:y1, x0:x1])
    if reference is None or current is None:
        return result, "small"
    difference = reference - current
    if abs(difference[0]) < SCLERA_TRIGGER_L and max(abs(difference[1]), abs(difference[2])) < SCLERA_TRIGGER_AB:
        return result, "matched"
    delta = np.float32([
        np.clip(difference[0] * SCLERA_STRENGTH, -SCLERA_MAX_L, SCLERA_MAX_L),
        np.clip(difference[1] * SCLERA_STRENGTH, -SCLERA_MAX_AB, SCLERA_MAX_AB),
        np.clip(difference[2] * SCLERA_STRENGTH, -SCLERA_MAX_AB, SCLERA_MAX_AB),
    ])
    feather = cv2.GaussianBlur(result_mask[y0:y1, x0:x1].astype(np.float32), (0, 0), 0.8)
    feather *= weight[y0:y1, x0:x1]
    corrected_lab = result_lab + delta[None, None, :] * feather[:, :, None]
    corrected = cv2.cvtColor(corrected_lab, cv2.COLOR_LAB2BGR) * 255.0
    output = result.copy()
    blend = feather[:, :, None]
    output[y0:y1, x0:x1] = result[y0:y1, x0:x1] * (1.0 - blend) + corrected * blend
    return output, "corrected"


MOUTH_MAX_SHIFT = 2.5


def _phase(a: np.ndarray, b: np.ndarray) -> tuple[float, float, float] | None:
    if a.shape[0] < 8 or a.shape[1] < 16:
        return None
    a = np.ascontiguousarray(a, np.float32)
    b = np.ascontiguousarray(b, np.float32)
    window = cv2.createHanningWindow((a.shape[1], a.shape[0]), cv2.CV_32F)
    try:
        (dx, dy), response = cv2.phaseCorrelate(a - a.mean(), b - b.mean(), window)
    except cv2.error:
        return None
    if not (math.isfinite(dx) and math.isfinite(dy) and math.isfinite(response)):
        return None
    return float(dx), float(dy), float(response)


def mouth_anchor_shift(target_luma: np.ndarray, visible_luma: np.ndarray, points: np.ndarray,
                       face_width: float) -> tuple[float, float, float] | None:
    """Shift of the upper lip band (nose base down to the inner upper lip).

    The mouth patch the R27 gate correlates contains the opening itself, so a
    swap that closed the mouth reads as misaligned exactly when the opening
    changed most. The band between the nose base and the inner upper lip does
    not move when the jaw closes, so it measures placement on its own.
    """
    height, width = target_luma.shape
    left, right = sorted((float(points[78][0]), float(points[308][0])))
    pad = max(8.0, .25 * (right - left))
    x0, x1 = int(max(0, left - pad)), int(min(width, right + pad))
    y0 = int(max(0, float(points[2][1]) - .04 * face_width))
    y1 = int(min(height, float(points[13][1]) - 1))
    if x1 - x0 < 16 or y1 - y0 < 8:
        return None
    return _phase(target_luma[y0:y1, x0:x1], visible_luma[y0:y1, x0:x1])


def mouth_opening_keep(target: np.ndarray, visible: np.ndarray, points: np.ndarray) -> float | None:
    """Share (≤1.5) of the photo's inner-mouth contrast the result keeps."""
    outline = points[list(FEATURES["mouth_inner"])]
    polygon = np.rint(outline * 16).astype(np.int32)
    mask = np.zeros(target.shape[:2], np.uint8)
    cv2.fillPoly(mask, [polygon], 255, lineType=cv2.LINE_8, shift=4)
    inner = mask > 0
    if int(inner.sum()) < 12:
        return None
    _, _, w, _ = cv2.boundingRect(outline)
    ring = (cv2.dilate(mask, np.ones((3, 3), np.uint8), iterations=max(2, w // 12)) > 0) & ~inner
    if int(ring.sum()) < 12:
        return None
    def contrast(image):
        luma = _luma(image[:, :, :3].astype(np.float32))
        return float(np.abs(luma[inner] - np.median(luma[ring])).mean())
    before = contrast(target)
    if before < 8:
        return None
    return round(min(1.5, contrast(visible) / before), 2)


def mouth_alignment_header(target, result, landmarks, face_width) -> str:
    """R98 report: R27 patch shift, upper-lip anchor shift and opening kept."""
    try:
        from .retake_detail import mouth_is_open
    except ImportError:
        from retake_detail import mouth_is_open
    if (target is None or result is None or target.ndim != 3 or result.ndim != 3
            or target.shape[:2] != result.shape[:2] or result.shape[2] != 4):
        return "v1;status=unmeasured:size"
    if not math.isfinite(face_width) or face_width < 48:
        return "v1;status=unmeasured:small-face"
    points = valid_mesh(landmarks, target.shape[:2])
    if points is None:
        return "v1;status=unmeasured:no-mesh"
    if not mouth_is_open(points):
        return "v1;status=closed-in-photo"
    source = target[:, :, :3].astype(np.float32)
    visible = visible_result(target, result).astype(np.float32)
    source_luma, visible_luma = _luma(source), _luma(visible)
    outline = points[list(FEATURES["mouth_inner"])]
    x, y, w, h = cv2.boundingRect(outline)
    parts = []
    full = estimate_shift(source_luma, visible_luma, (x, y, w, h), .08 * face_width)
    parts.append(f"full={math.hypot(*full):.1f}")
    anchor = mouth_anchor_shift(source_luma, visible_luma, points, face_width)
    if anchor is None:
        parts.append("anchor=unmeasured")
    elif anchor[2] < MIN_SHIFT_RESPONSE:
        parts.append("anchor=weak")
    else:
        parts.append(f"anchor={math.hypot(anchor[0], anchor[1]):.1f}")
    keep = mouth_opening_keep(target, visible.astype(np.uint8), points)
    parts.append("keep=unmeasured" if keep is None else f"keep={keep:.2f}")
    return "v1;" + ";".join(parts)


def open_mouth_candidate(target, result, landmarks, face_width, anchor_align=False):
    """Preserve the native mouth opening within the existing swap matte."""
    try:
        from .retake_detail import mouth_is_open
    except ImportError:
        from retake_detail import mouth_is_open

    if (target is None or result is None or target.ndim != 3 or result.ndim != 3
            or target.shape[:2] != result.shape[:2] or result.shape[2] != 4
            or not math.isfinite(face_width) or face_width < 48):
        return None, "unmeasured"
    points = valid_mesh(landmarks, target.shape[:2])
    if points is None:
        return None, "no-mesh"
    if not mouth_is_open(points):
        return None, "closed"

    outline = points[list(FEATURES["mouth_inner"])]
    if np.linalg.norm(points[13] - points[14]) < 2.5:
        return None, "too-small"
    x, y, w, h = cv2.boundingRect(outline)
    height, width = target.shape[:2]
    pad = max(6, w // 2)
    x0, y0, x1, y1 = max(0, x-pad), max(0, y-pad), min(width, x+w+pad), min(height, y+h+pad)
    if x1 - x0 < 16 or y1 - y0 < 16:
        return None, "too-small"
    source = target[y0:y1, x0:x1, :3].astype(np.float32)
    patch = result[y0:y1, x0:x1]
    colour = patch[:, :, :3].astype(np.float32)
    matte = patch[:, :, 3].astype(np.float32) / 255
    visible = np.where(matte[:, :, None] > 0, colour, source)
    dx, dy = estimate_shift(_luma(source), _luma(visible), (x-x0, y-y0, w, h), .08*face_width)
    if math.hypot(dx, dy) > MOUTH_MAX_SHIFT:
        anchor = None
        if anchor_align:
            full_visible = visible_result(target, result).astype(np.float32)
            anchor = mouth_anchor_shift(_luma(target[:, :, :3].astype(np.float32)),
                                        _luma(full_visible), points, face_width)
        if anchor is None or anchor[2] < MIN_SHIFT_RESPONSE \
                or math.hypot(anchor[0], anchor[1]) > MOUTH_MAX_SHIFT:
            return None, "alignment-uncertain"

    polygon = np.rint((outline - (x0, y0)) * 16).astype(np.int32)
    mask = np.zeros(matte.shape, np.uint8)
    cv2.fillPoly(mask, [polygon], 255, lineType=cv2.LINE_AA, shift=4)
    interior = mask.astype(np.float32) / 255
    weight = matte * np.minimum(interior, cv2.GaussianBlur(interior, (0, 0), .65))
    mass = float(weight.sum())
    if mass < 10 or mass < .65 * float(interior.sum()):
        return None, "matte-uncertain"
    difference = np.abs(source - colour).mean(axis=2)
    if float((difference * weight).sum()) < 5 * mass:
        return None, "matched"
    blended = np.rint(colour + (source - colour) * weight[:, :, None]).astype(np.uint8)
    candidate = result.copy()
    candidate[y0:y1, x0:x1, :3] = blended
    return candidate, "proposed"


def refine_fine_features(target: np.ndarray, result: np.ndarray, landmarks: Any,
                         bounds: dict[str, Any]) -> tuple[np.ndarray, dict[str, Any]]:
    """Return (refined image with the result's channels, report)."""
    if target is None or result is None or target.ndim != 3 or result.ndim != 3 \
            or target.shape[:2] != result.shape[:2] or result.shape[2] not in (3, 4):
        return result, {"status": "unmeasured", "reason": "size"}
    shape = target.shape[:2]
    points = valid_mesh(landmarks, shape)
    if points is None:
        return result, {"status": "no-mesh"}
    try:
        face_width = float(bounds["width"])
    except (TypeError, ValueError, KeyError):
        return result, {"status": "unmeasured", "reason": "bounds"}
    if not math.isfinite(face_width) or face_width < 40:
        return result, {"status": "unmeasured", "reason": "bounds"}

    # Work on the features' region only (with room for dilation, blur and
    # the alignment search); everything else is returned untouched.
    used = sorted({index for indices in FEATURES.values() for index in indices}
                  | {index for iris, ring, _ in IRISES.values() for index in (iris, *ring)})
    feature_points = points[used]
    pad = int(math.ceil(0.15 * face_width + 4 * MID_SIGMA + 8))
    x0 = max(0, int(math.floor(feature_points[:, 0].min())) - pad)
    y0 = max(0, int(math.floor(feature_points[:, 1].min())) - pad)
    x1 = min(shape[1], int(math.ceil(feature_points[:, 0].max())) + pad + 1)
    y1 = min(shape[0], int(math.ceil(feature_points[:, 1].max())) + pad + 1)
    if x1 - x0 < 16 or y1 - y0 < 16:
        return result, {"status": "unmeasured", "reason": "region"}
    refined_region, report = _refine_region(
        target[y0:y1, x0:x1], result[y0:y1, x0:x1], points - np.float32([x0, y0]), face_width
    )
    if report.get("status") != "applied":
        return result, report
    output = result.copy()
    output[y0:y1, x0:x1, :3] = refined_region
    return output, report


def _refine_region(target: np.ndarray, result: np.ndarray, points: np.ndarray,
                   face_width: float) -> tuple[np.ndarray, dict[str, Any]]:
    shape = target.shape[:2]
    target_f = target[:, :, :3].astype(np.float32)
    colour = result[:, :, :3].astype(np.float32)
    # Never touch what the matte hides: there the result must stay the photo.
    weight = result[:, :, 3].astype(np.float32) / 255.0 if result.shape[2] == 4 else np.ones(shape, np.float32)
    # Hidden RGB may be stale or undefined in a preblended transport PNG.
    # Measure and filter the visible composite instead, while preserving
    # every original hidden byte when returning the candidate.
    hidden_colour = colour
    if result.shape[2] == 4:
        colour = np.where(weight[:,:,None]>0,colour,target_f)
    target_luma, result_luma = _luma(target_f), _luma(colour)

    try:
        from .retake_detail import mouth_is_open
    except ImportError:
        from retake_detail import mouth_is_open
    names = [name for name in FEATURES if name != "mouth_inner"]
    if mouth_is_open(points):
        names.append("mouth_inner")

    masks: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    shifts: dict[str, tuple[float, float]] = {}
    for name in names:
        mask, box = feature_mask(points, name, shape)
        if float((mask > 0.5).sum()) < MIN_FEATURE_PIXELS:
            continue
        shift = estimate_shift(target_luma, result_luma, box, MAX_SHIFT_RATIO * face_width)
        shifted = _translate(mask, *shift)
        visible = shifted * weight
        # An eye or lip mostly outside the authorized edit matte cannot
        # supply a reliable regional ratio or correction target.
        if float(visible.sum()) < .65 * float(shifted.sum()) or float((visible>.5).sum()) < MIN_FEATURE_PIXELS:
            continue
        masks[name] = (mask, visible)
        shifts[name] = shift

    before = _measure(target_luma, result_luma, masks)
    if not before:
        return hidden_colour, {"status": "unmeasured", "reason": "no-detail"}

    gain_fine = np.zeros(shape, np.float32)
    gain_mid = np.zeros(shape, np.float32)
    soften = np.zeros(shape, np.float32)
    actions: dict[str, str] = {}
    for name, ratios in before.items():
        result_mask = masks[name][1]
        if ratios["fine"] < RESTORE_BELOW:
            gain = min(MAX_RESTORE_GAIN, RESTORE_TARGET / ratios["fine"] - 1.0)
            gain_fine = np.maximum(gain_fine, result_mask * gain)
            if ratios["mid"] < RESTORE_BELOW:
                gain_mid = np.maximum(gain_mid, result_mask * min(MAX_RESTORE_GAIN, RESTORE_TARGET / ratios["mid"] - 1.0) * 0.6)
            actions[name] = "restore"
        elif ratios["fine"] > SOFTEN_ABOVE:
            amount = min(MAX_SOFTEN, 1.0 - SOFTEN_TARGET / ratios["fine"])
            soften = np.maximum(soften, result_mask * amount)
            actions[name] = "soften"
        else:
            actions[name] = "keep"

    refined = colour
    if gain_fine.any() or gain_mid.any() or soften.any():
        blur_fine = cv2.GaussianBlur(colour, (0, 0), FINE_SIGMA)
        blur_mid = cv2.GaussianBlur(colour, (0, 0), MID_SIGMA)
        fine_band = np.clip(colour - blur_fine, -BAND_CLIP, BAND_CLIP)
        mid_band = np.clip(blur_fine - blur_mid, -BAND_CLIP, BAND_CLIP)
        refined = (colour + fine_band * gain_fine[:, :, None] + mid_band * gain_mid[:, :, None]
                   + (blur_fine - colour) * soften[:, :, None])

    catchlights: dict[str, str] = {}
    sclera: dict[str, str] = {}
    for eye in IRISES:
        if eye not in masks:
            catchlights[eye] = sclera[eye] = "unmeasured"
            continue
        # Tone first: a catchlight is painted on top of the corrected eye.
        refined, sclera[eye] = correct_sclera(target_f, refined, points, eye, shifts[eye], weight)
        refined, outcome = restore_catchlight(target_f, refined, points, eye, shifts[eye], weight)
        catchlights[eye] = outcome

    refined = np.clip(np.rint(refined), 0, 255)
    after = _measure(target_luma, _luma(refined), masks)
    quality_before = sum(_quality(item["fine"]) for item in before.values()) / len(before)
    if set(after) != set(before):
        return hidden_colour, {"status":"unmeasured","reason":"region-coverage-changed"}
    quality_after = sum(_quality(after[name]["fine"]) for name in before) / len(before)
    restored = sum(1 for outcome in catchlights.values() if outcome == "restored")
    toned = sum(1 for outcome in sclera.values() if outcome == "corrected")
    changed = restored > 0 or toned > 0 or any(action != "keep" for action in actions.values())

    report = {
        "status": "applied" if changed else "unchanged",
        "features": {
            name: {
                "before": round(before[name]["fine"], 3),
                "after": round(after.get(name, before[name])["fine"], 3),
                "action": actions[name],
                "shift": [round(shifts[name][0], 2), round(shifts[name][1], 2)],
            }
            for name in before
        },
        "quality_before": round(quality_before, 4),
        "quality_after": round(quality_after, 4),
        "catchlights": catchlights,
        "catchlights_restored": restored,
        "sclera": sclera,
        "sclera_corrected": toned,
    }
    refined = np.where(weight[:,:,None]>0,refined,hidden_colour)
    return refined.astype(np.uint8), report


def refine_fine_features_file(original_path: Path, composite_path: Path, output_path: Path,
                              bounds: dict[str, Any], landmarks: Any) -> dict[str, Any]:
    original = cv2.imread(str(original_path), cv2.IMREAD_COLOR)
    composite = cv2.imread(str(composite_path), cv2.IMREAD_UNCHANGED)
    if original is None or composite is None:
        return {"status": "unmeasured", "reason": "unreadable"}
    if composite.ndim == 2:
        composite = cv2.cvtColor(composite, cv2.COLOR_GRAY2BGR)
    refined, report = refine_fine_features(original, composite, landmarks, bounds)
    if report.get("status") == "applied" and not cv2.imwrite(str(output_path), refined):
        raise OSError("İnce bölge iyileştirmesi yazılamadı.")
    return report


# Acceptance in the engine: identity must hold and the features must be
# measurably closer to the photo's own detail (or a catchlight came back).
FINE_IDENTITY_TOLERANCE = 0.003
FINE_MIN_QUALITY_GAIN = 0.01


def accept_fine_refinement(report: dict[str, Any], refined_score: float | None,
                           current_score: float | None, detail_gate_passed: bool) -> tuple[bool, str]:
    if report.get("status") != "applied":
        return False, str(report.get("status", "unmeasured"))
    if not detail_gate_passed:
        return False, "detail-gate"
    if refined_score is None or current_score is None or not math.isfinite(refined_score):
        return False, "identity-unmeasured"
    if refined_score < current_score - FINE_IDENTITY_TOLERANCE:
        return False, "identity-loss"
    if not fine_regions_preserved(report):
        return False, "region-regression"
    gain = float(report.get("quality_after", 0.0)) - float(report.get("quality_before", 0.0))
    if not math.isfinite(gain):
        return False, "unmeasured"
    if (gain < FINE_MIN_QUALITY_GAIN and int(report.get("catchlights_restored", 0)) == 0
            and int(report.get("sclera_corrected", 0)) == 0):
        return False, "no-gain"
    return True, "applied"


def describe_report(report: dict[str, Any]) -> str:
    """Header value: name:before>after per feature, e.g. eye_r:0.712>0.981."""
    features = report.get("features") or {}
    return ",".join(
        f"{name}:{item['before']:.3f}>{item['after']:.3f}" for name, item in features.items()
        if isinstance(item, dict) and name in FEATURES
    )


def fine_regions_preserved(report):
    """A mean gain cannot hide a pronounced loss in either eye or lips."""
    for name,item in (report.get("features") or {}).items():
        if name not in FEATURES or not isinstance(item,dict):
            continue
        try:
            before,after=float(item["before"]),float(item["after"])
        except (TypeError,ValueError,KeyError):
            return False
        if not all(math.isfinite(v) and v>0 for v in (before,after)):
            return False
        tolerance=.08 if _kind(name) in ("eye","lips","mouth") else .12
        if _quality(after)<_quality(before)-tolerance:
            return False
    return True


def delivered_fine_report(report, accepted):
    """Report proposed corrections only when those pixels were committed."""
    if accepted:
        return report
    result=dict(report)
    result["features"]={name:{**item,"after":item.get("before"),"action":"keep"}
                        for name,item in (report.get("features") or {}).items()}
    for key,success in (("catchlights","restored"),("sclera","corrected")):
        outcomes=report.get(key)
        if isinstance(outcomes,dict):
            result[key]={eye:("not-applied" if status==success else status)
                         for eye,status in outcomes.items()}
    result["catchlights_restored"]=0
    result["sclera_corrected"]=0
    return result


# R44: eye opening. Face swapping can lower the lids (the 11 Dec padel photo:
# eye openness 0.30→0.19 and 0.23→0.13). An open eye has a dark iris and a
# bright white against the lid skin; a closed one reads as skin. Inside the
# photo's own eye-opening outline, the result's contrast against its lid ring
# is compared with the photo's, and only a clearly lowered lid is restored
# from the photo's eye interior, within the swap matte. The caller keeps it
# only after the identity floor and visual gates verify the delivered pixels.
EYE_MIN_CONTRAST = 6.0     # luma levels; below it the photo's eye reads closed/too small
EYE_CLOSURE_RATIO = 0.65   # result contrast below 65 % of the photo's → lid lowered
EYE_MIN_GAIN = 0.12        # restored share of the photo's contrast worth keeping
EYE_MIN_PIXELS = 12


def _eye_masks(points: np.ndarray, eye: str, shape: tuple[int, int]):
    outline = np.rint(points[list(FEATURES[eye])] * 16).astype(np.int32)
    interior = np.zeros(shape, np.uint8)
    cv2.fillPoly(interior, [outline], 255, lineType=cv2.LINE_AA, shift=4)
    binary = interior > 127
    if int(binary.sum()) < EYE_MIN_PIXELS:
        return None
    x, y, w, h = cv2.boundingRect(np.argwhere(binary)[:, ::-1].astype(np.int32))
    grow = max(2, int(round(0.25 * h)) + 1)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * grow + 1, 2 * grow + 1))
    outer = cv2.dilate(binary.astype(np.uint8), kernel) > 0
    near = cv2.dilate(binary.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))) > 0
    ring = outer & ~near
    if int(ring.sum()) < EYE_MIN_PIXELS:
        return None
    return interior.astype(np.float32) / 255.0, binary, ring, (x, y, w, h)


def eye_contrast(image: np.ndarray, points: np.ndarray, eye: str) -> float | None:
    """Mean |luma − lid-skin median| inside the photo's eye-opening outline."""
    if image is None or image.ndim != 3:
        return None
    masks = _eye_masks(points, eye, image.shape[:2])
    if masks is None:
        return None
    _, binary, ring, _ = masks
    luma = _luma(image[:, :, :3].astype(np.float32))
    skin = float(np.median(luma[ring]))
    return float(np.abs(luma[binary] - skin).mean())


def _eye_openness(points: np.ndarray, eye: str) -> float:
    upper, lower, corner_a, corner_b = IRISES[eye][2]
    width = float(np.linalg.norm(points[corner_a] - points[corner_b]))
    return float(np.linalg.norm(points[upper] - points[lower])) / width if width > 1 else 0.0


def eye_open_ratio(target: np.ndarray, image: np.ndarray, landmarks: Any, eyes) -> float | None:
    """Mean share (≤1) of the photo's eye contrast that `image` keeps."""
    if target is None or image is None or target.shape[:2] != image.shape[:2]:
        return None
    points = valid_mesh(landmarks, target.shape[:2])
    if points is None:
        return None
    ratios = []
    for eye in eyes:
        before, after = eye_contrast(target, points, eye), eye_contrast(image, points, eye)
        if before is None or after is None or before < EYE_MIN_CONTRAST:
            continue
        ratios.append(min(1.0, after / before))
    return float(np.mean(ratios)) if ratios else None


# R97: eye opening height. The R44 contrast check reads a lowered lid as
# "matched" when the lashes of the lowered lid fill the photo's opening with
# dark pixels (17 Dec scooter photo: the browser re-measured lid openness
# 0.32→0.19 and 0.29→0.17 while the engine reported "matched"). Here every
# row of the photo's opening outline is counted as open when enough of it
# differs from the lid skin; the result keeps a share of the photo's open
# rows. Measured on the photo's mesh, so a shifted eye also reads lower: a
# shadow signal only unless the operator enables the trigger flag.
EYE_HEIGHT_LOWERED = 0.70   # result keeps ≤70 % of the photo's open rows
EYE_HEIGHT_ROW_SHARE = 0.35 # share of a row's pixels that must differ from lid skin
EYE_HEIGHT_MIN_ROWS = 4


def _open_rows(image: np.ndarray, binary: np.ndarray, ring: np.ndarray, box, threshold: float) -> int:
    luma = _luma(image[:, :, :3].astype(np.float32))
    skin = float(np.median(luma[ring]))
    x, y, w, h = box
    rows = 0
    for row in range(y, y + h):
        inside = binary[row, x:x + w]
        if int(inside.sum()) < 2:
            continue
        values = np.abs(luma[row, x:x + w][inside] - skin)
        if float((values > threshold).mean()) >= EYE_HEIGHT_ROW_SHARE:
            rows += 1
    return rows


def eye_opening_heights(target: np.ndarray, image: np.ndarray, landmarks: Any) -> dict[str, Any] | None:
    """{eye: ratio | status}: share of the photo's open rows `image` keeps open."""
    if (target is None or image is None or target.ndim != 3 or image.ndim != 3
            or target.shape[:2] != image.shape[:2]):
        return None
    points = valid_mesh(landmarks, target.shape[:2])
    if points is None:
        return None
    heights: dict[str, Any] = {}
    for eye in ("eye_r", "eye_l"):
        if _eye_openness(points, eye) < MIN_EYE_OPENNESS:
            heights[eye] = "closed-in-photo"
            continue
        masks = _eye_masks(points, eye, target.shape[:2])
        contrast = eye_contrast(target, points, eye)
        if masks is None or contrast is None:
            heights[eye] = "too-small"
            continue
        if contrast < EYE_MIN_CONTRAST:
            heights[eye] = "closed-in-photo"
            continue
        _, binary, ring, box = masks
        threshold = max(8.0, 0.5 * contrast)
        before = _open_rows(target, binary, ring, box, threshold)
        if before < EYE_HEIGHT_MIN_ROWS:
            heights[eye] = "too-small"
            continue
        after = _open_rows(image, binary, ring, box, threshold)
        heights[eye] = round(min(1.5, after / before), 2)
    return heights


def visible_result(target: np.ndarray, result: np.ndarray) -> np.ndarray | None:
    """The delivered pixels: the swap over the photo through its matte."""
    if (target is None or result is None or target.ndim != 3 or result.ndim != 3
            or target.shape[:2] != result.shape[:2]):
        return None
    if result.shape[2] != 4:
        return result[:, :, :3].copy()
    matte = result[:, :, 3:4] > 0
    return np.where(matte, result[:, :, :3], target[:, :, :3]).astype(np.uint8)


def _height_lowered(target, visible, landmarks, eye) -> bool:
    heights = eye_opening_heights(target, visible.astype(np.uint8), landmarks) or {}
    value = heights.get(eye)
    return isinstance(value, float) and value <= EYE_HEIGHT_LOWERED


def eye_height_header(target, result, landmarks, face_width) -> str:
    """Report-only X-Retake-Eye-Height value (R97)."""
    if not math.isfinite(face_width) or face_width < 48:
        return "v1;status=unmeasured:small-face"
    visible = visible_result(target, result)
    heights = eye_opening_heights(target, visible, landmarks) if visible is not None else None
    if heights is None:
        return "v1;status=unmeasured:no-mesh"
    parts = [f"{eye}={value:.2f}" if isinstance(value, float) else f"{eye}={value}"
             for eye, value in heights.items()]
    lowered = [eye for eye, value in heights.items()
               if isinstance(value, float) and value <= EYE_HEIGHT_LOWERED]
    return "v1;" + ";".join(parts) + (";lowered=" + ",".join(lowered) if lowered else "")


def open_eye_candidate(target, result, landmarks, face_width, height_trigger=False):
    """(candidate | None, status, eyes): restore lids the swap lowered."""
    if (target is None or result is None or target.ndim != 3 or result.ndim != 3
            or target.shape[:2] != result.shape[:2] or result.shape[2] != 4
            or not math.isfinite(face_width) or face_width < 48):
        return None, "unmeasured", ()
    points = valid_mesh(landmarks, target.shape[:2])
    if points is None:
        return None, "no-mesh", ()
    shape = target.shape[:2]
    source = target[:, :, :3].astype(np.float32)
    colour = result[:, :, :3].astype(np.float32)
    matte = result[:, :, 3].astype(np.float32) / 255.0
    visible = np.where(matte[:, :, None] > 0, colour, source)
    statuses, lowered, weight = [], [], np.zeros(shape, np.float32)
    for eye in ("eye_r", "eye_l"):
        if _eye_openness(points, eye) < MIN_EYE_OPENNESS:
            statuses.append("closed-in-photo")
            continue
        masks = _eye_masks(points, eye, shape)
        before = eye_contrast(target, points, eye)
        after = eye_contrast(visible.astype(np.uint8), points, eye)
        if masks is None or before is None or after is None:
            statuses.append("too-small")
            continue
        if before < EYE_MIN_CONTRAST:
            statuses.append("closed-in-photo")
            continue
        if after >= EYE_CLOSURE_RATIO * before and not (
                height_trigger and _height_lowered(target, visible, landmarks, eye)):
            statuses.append("matched")
            continue
        interior, _, _, box = masks
        dx, dy = estimate_shift(_luma(source), _luma(visible), box, .05 * face_width)
        if math.hypot(dx, dy) > 2.5:
            statuses.append("alignment-uncertain")
            continue
        soft = np.minimum(interior, cv2.GaussianBlur(interior, (0, 0), .7))
        weight = np.maximum(weight, matte * soft)
        lowered.append(eye)
    if not lowered:
        order = ("alignment-uncertain", "too-small", "matched", "closed-in-photo")
        return None, next((s for s in order if s in statuses), "unmeasured"), ()
    if float(weight.sum()) < EYE_MIN_PIXELS:
        return None, "matte-uncertain", ()
    blended = np.rint(colour + (source - colour) * weight[:, :, None]).clip(0, 255).astype(np.uint8)
    candidate = result.copy()
    candidate[:, :, :3] = blended
    return candidate, "proposed", tuple(lowered)


# R107: report-only gaze check. Each eye's dark iris/pupil centroid inside the
# photo's own eye-opening outline, measured in the photo and in the delivered
# pixels, relative to the eye-corner midpoint and in eye widths. It never
# changes a pixel; quality_objectives reads it as one more shadow objective.
GAZE_DARK_SHARE = 0.25     # darkest quarter of the opening = iris/pupil
GAZE_MIN_PIXELS = 8
GAZE_SHIFTED = 0.12        # of the eye width: the gaze visibly moved
GAZE_DIVERGED = 0.08       # both eyes moved this far, in opposite directions


def _dark_centroid(luma: np.ndarray, binary: np.ndarray) -> np.ndarray | None:
    values = luma[binary]
    if values.size < GAZE_MIN_PIXELS:
        return None
    threshold = float(np.quantile(values, GAZE_DARK_SHARE))
    dark = binary & (luma <= threshold)
    if int(dark.sum()) < GAZE_MIN_PIXELS // 2:
        return None
    weight = np.where(dark, threshold - luma + 1.0, 0.0).astype(np.float64)
    total = float(weight.sum())
    if total <= 0:
        return None
    ys, xs = np.indices(luma.shape)
    return np.array([float((xs * weight).sum()) / total, float((ys * weight).sum()) / total])


def gaze_offsets(target: np.ndarray, image: np.ndarray, landmarks: Any) -> dict[str, Any] | None:
    """Per eye: (dx, dy) gaze move in eye widths, or a reason it was skipped."""
    if (target is None or image is None or target.ndim != 3 or image.ndim != 3
            or target.shape[:2] != image.shape[:2]):
        return None
    points = valid_mesh(landmarks, target.shape[:2])
    if points is None:
        return None
    before_luma = _luma(target[:, :, :3].astype(np.float32))
    after_luma = _luma(image[:, :, :3].astype(np.float32))
    offsets: dict[str, Any] = {}
    for eye in ("eye_r", "eye_l"):
        if _eye_openness(points, eye) < MIN_EYE_OPENNESS:
            offsets[eye] = "closed"
            continue
        masks = _eye_masks(points, eye, target.shape[:2])
        contrast = eye_contrast(target, points, eye)
        if masks is None or contrast is None:
            offsets[eye] = "too-small"
            continue
        if contrast < EYE_MIN_CONTRAST:
            offsets[eye] = "closed"
            continue
        _, binary, _, _ = masks
        corner_a, corner_b = IRISES[eye][2][2], IRISES[eye][2][3]
        width = float(np.linalg.norm(points[corner_a] - points[corner_b]))
        before = _dark_centroid(before_luma, binary)
        after = _dark_centroid(after_luma, binary)
        if width < 6 or before is None or after is None:
            offsets[eye] = "too-small"
            continue
        dx, dy = (after - before) / width
        offsets[eye] = (round(float(dx), 3) + 0.0, round(float(dy), 3) + 0.0)  # no "-0.000"
    return offsets


def gaze_shift_header(target, result, landmarks, face_width) -> str:
    """Report-only X-Retake-Gaze-Shift value (R107)."""
    if not math.isfinite(face_width) or face_width < 48:
        return "v1;status=unmeasured:small-face"
    visible = visible_result(target, result)
    offsets = gaze_offsets(target, visible, landmarks) if visible is not None else None
    if offsets is None:
        return "v1;status=unmeasured:no-mesh"
    parts, shifted, moves = [], [], {}
    for eye, value in offsets.items():
        if isinstance(value, tuple):
            dx, dy = value
            parts.append(f"{eye}={dx:+.3f},{dy:+.3f}")
            moves[eye] = value
            if math.hypot(dx, dy) >= GAZE_SHIFTED:
                shifted.append(eye)
        else:
            parts.append(f"{eye}={value}")
    if not moves:
        return "v1;" + ";".join(parts) + ";status=unmeasured:no-open-eye"
    largest = max(math.hypot(dx, dy) for dx, dy in moves.values())
    extra = f";max={largest:.3f}"
    if shifted:
        extra += ";shifted=" + ",".join(shifted)
    if len(moves) == 2:
        (rx, _), (lx, _) = moves["eye_r"], moves["eye_l"]
        if rx * lx < 0 and min(abs(rx), abs(lx)) >= GAZE_DIVERGED:
            extra += ";diverged=1"
    return "v1;" + ";".join(parts) + extra


# R120: gaze repair (opt-in). Where the R107 check sees an eye whose
# iris/pupil moved, the photo's own eye interior (inside its own opening
# outline, never the lids or the skin) is proposed back at bounded strengths.
# The direction of gaze therefore comes from the photo itself; no iris is
# drawn or moved. A shift that the photo/result alignment cannot confirm is
# skipped. The caller verifies every strength like the other finishing steps.
GAZE_MIN_GAIN = 0.04       # eye widths of shift removed worth keeping


def _surround_shift(target_luma, result_luma, box):
    """Shift (px) of the skin and lids around an eye, or None when the
    correlation is too weak to confirm that nothing moved."""
    height, width = target_luma.shape
    x, y, w, h = box
    pad_x, pad_y = max(8, w // 2), max(8, h)
    x0, y0 = max(0, x - pad_x), max(0, y - pad_y)
    x1, y1 = min(width, x + w + pad_x), min(height, y + h + pad_y)
    if x1 - x0 < 16 or y1 - y0 < 16:
        return None
    a = np.ascontiguousarray(target_luma[y0:y1, x0:x1], np.float32)
    b = np.ascontiguousarray(result_luma[y0:y1, x0:x1], np.float32)
    window = cv2.createHanningWindow((x1 - x0, y1 - y0), cv2.CV_32F)
    try:
        (dx, dy), response = cv2.phaseCorrelate(a - a.mean(), b - b.mean(), window)
    except cv2.error:
        return None
    if not (math.isfinite(dx) and math.isfinite(dy)) or response < MIN_SHIFT_RESPONSE:
        return None
    return float(dx), float(dy)


def gaze_restore_candidate(target, result, landmarks, face_width):
    """(candidate | None, status, eyes): give the photo's gaze back."""
    if (target is None or result is None or target.ndim != 3 or result.ndim != 3
            or target.shape[:2] != result.shape[:2] or result.shape[2] != 4
            or not math.isfinite(face_width) or face_width < 48):
        return None, "unmeasured", ()
    points = valid_mesh(landmarks, target.shape[:2])
    if points is None:
        return None, "no-mesh", ()
    shape = target.shape[:2]
    source = target[:, :, :3].astype(np.float32)
    colour = result[:, :, :3].astype(np.float32)
    matte = result[:, :, 3].astype(np.float32) / 255.0
    visible = np.where(matte[:, :, None] > 0, colour, source)
    offsets = gaze_offsets(target, visible.astype(np.uint8), landmarks)
    if offsets is None:
        return None, "no-mesh", ()
    statuses, shifted, weight = [], [], np.zeros(shape, np.float32)
    for eye in ("eye_r", "eye_l"):
        value = offsets.get(eye)
        if not isinstance(value, tuple):
            statuses.append("closed-in-photo" if value == "closed" else "too-small")
            continue
        if math.hypot(*value) < GAZE_SHIFTED:
            statuses.append("matched")
            continue
        masks = _eye_masks(points, eye, shape)
        if masks is None:
            statuses.append("too-small")
            continue
        interior, binary, _, box = masks
        # Alignment from the lids and skin around the opening only: the moved
        # iris itself must not read as a moved eye.
        near = cv2.dilate(binary.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        source_luma, visible_luma = _luma(source), _luma(visible)
        flat = float(np.median(source_luma[near]))
        aligned = _surround_shift(np.where(near, flat, source_luma), np.where(near, flat, visible_luma), box)
        if aligned is None or math.hypot(*aligned) > 2.5:
            statuses.append("alignment-uncertain")
            continue
        soft = np.minimum(interior, cv2.GaussianBlur(interior, (0, 0), .7))
        weight = np.maximum(weight, matte * soft)
        shifted.append(eye)
    if not shifted:
        order = ("alignment-uncertain", "too-small", "matched", "closed-in-photo")
        return None, next((s for s in order if s in statuses), "unmeasured"), ()
    if float(weight.sum()) < EYE_MIN_PIXELS:
        return None, "matte-uncertain", ()
    blended = np.rint(colour + (source - colour) * weight[:, :, None]).clip(0, 255).astype(np.uint8)
    candidate = result.copy()
    candidate[:, :, :3] = blended
    return candidate, "proposed", tuple(shifted)


def gaze_shift_amount(target, image, landmarks, eyes) -> float | None:
    """Mean gaze move (eye widths) of `eyes` in `image` against the photo."""
    if target is None or image is None:
        return None
    visible = visible_result(target, image)
    offsets = gaze_offsets(target, visible, landmarks) if visible is not None else None
    if offsets is None:
        return None
    moves = [math.hypot(*offsets[eye]) for eye in eyes if isinstance(offsets.get(eye), tuple)]
    return float(np.mean(moves)) if moves and len(moves) == len(eyes) else None


# R108: report-only lip and teeth tone. The swap may hand the photo a lip
# colour or a tooth brightness that does not belong to its light. Both are
# measured *relative to the skin around the mouth*, in the photo and in the
# delivered pixels, so a face that is darker or warmer overall does not count
# as a lip change: colour as red/green chromaticity (unchanged by exposure),
# brightness as a lip-to-skin luma ratio. Never changes a pixel.
LIP_MIN_PIXELS = 40
LIP_PALE = -3.5            # lips lost this much red chromaticity (×100) against the skin
LIP_FLUSHED = 4.5          # lips gained this much red chromaticity against the skin
LIP_LIGHTNESS = 20.0       # lip-to-skin brightness ratio changed this many percent
TEETH_SHARE = 0.30         # brightest 30 % of the opening = teeth
TEETH_CHANGE = 20.0        # teeth-to-skin brightness ratio changed this many percent


def _polygon(points: np.ndarray, name: str, shape: tuple[int, int]) -> np.ndarray:
    mask = np.zeros(shape, np.uint8)
    cv2.fillPoly(mask, [np.rint(points[list(FEATURES[name])] * 16).astype(np.int32)], 255,
                 lineType=cv2.LINE_8, shift=4)
    return mask > 0


def _tone(image: np.ndarray, mask: np.ndarray) -> tuple[float, float, float]:
    """(luma, red chromaticity ×100, green chromaticity ×100) medians of a region."""
    pixels = image[:, :, :3][mask].astype(np.float32)
    total = pixels.sum(axis=1) + 1.0
    luma = pixels[:, 0] * 0.114 + pixels[:, 1] * 0.587 + pixels[:, 2] * 0.299
    return (float(np.median(luma)) + 1.0, float(np.median(pixels[:, 2] / total)) * 100,
            float(np.median(pixels[:, 1] / total)) * 100)


def lip_tone_measure(target: np.ndarray, image: np.ndarray, landmarks: Any) -> dict[str, Any] | None:
    """Lip (and visible teeth) tone change against the surrounding skin."""
    if (target is None or image is None or target.ndim != 3 or image.ndim != 3
            or target.shape[:2] != image.shape[:2]):
        return None
    shape = target.shape[:2]
    points = valid_mesh(landmarks, shape)
    if points is None:
        return None
    outer = _polygon(points, "lips", shape)
    inner = _polygon(points, "mouth_inner", shape)
    lips = outer & ~(cv2.dilate(inner.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0)
    _, _, width, _ = cv2.boundingRect(np.rint(points[list(FEATURES["lips"])]).astype(np.int32))
    grow = max(4, int(round(0.18 * width)))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * grow + 1, 2 * grow + 1))
    near = cv2.dilate(outer.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    skin = (cv2.dilate(outer.astype(np.uint8), kernel) > 0) & ~near
    if int(lips.sum()) < LIP_MIN_PIXELS or int(skin.sum()) < LIP_MIN_PIXELS:
        return {"lips": "too-small"}
    skin_before, skin_after = _tone(target, skin), _tone(image, skin)
    lip_before, lip_after = _tone(target, lips), _tone(image, lips)
    light = (lip_after[0] / skin_after[0]) / (lip_before[0] / skin_before[0]) - 1
    red = (lip_after[1] - skin_after[1]) - (lip_before[1] - skin_before[1])
    green = (lip_after[2] - skin_after[2]) - (lip_before[2] - skin_before[2])
    out: dict[str, Any] = {"lips": (round(100 * light, 1) + 0.0, round(red, 1) + 0.0, round(green, 1) + 0.0)}
    try:
        from .retake_detail import mouth_is_open
    except ImportError:
        from retake_detail import mouth_is_open
    if not mouth_is_open(points) or int(inner.sum()) < LIP_MIN_PIXELS // 2:
        out["teeth"] = "closed"
        return out
    luma = _luma(target[:, :, :3].astype(np.float32))
    threshold = float(np.quantile(luma[inner], 1 - TEETH_SHARE))
    teeth = inner & (luma >= threshold)
    # Teeth must read as teeth in the photo: about as light as the skin or lighter.
    if int(teeth.sum()) < 6 or _tone(target, teeth)[0] < 0.9 * skin_before[0]:
        out["teeth"] = "hidden"
        return out
    ratio = (_tone(image, teeth)[0] / skin_after[0]) / (_tone(target, teeth)[0] / skin_before[0]) - 1
    out["teeth"] = round(100 * ratio, 1) + 0.0
    return out


def lip_tone_header(target, result, landmarks, face_width) -> str:
    """Report-only X-Retake-Lip-Tone value (R108): light %, red, green against the skin."""
    if not math.isfinite(face_width) or face_width < 48:
        return "v1;status=unmeasured:small-face"
    visible = visible_result(target, result)
    measured = lip_tone_measure(target, visible, landmarks) if visible is not None else None
    if measured is None:
        return "v1;status=unmeasured:no-mesh"
    lips, teeth = measured.get("lips"), measured.get("teeth")
    if not isinstance(lips, tuple):
        return "v1;status=unmeasured:" + str(lips)
    light, red, green = lips
    parts = [f"lips={light:+.1f},{red:+.1f},{green:+.1f}",
             f"teeth={teeth:+.1f}" if isinstance(teeth, float) else f"teeth={teeth}"]
    flags = []
    if red <= LIP_PALE:
        flags.append("lips-pale")
    elif red >= LIP_FLUSHED:
        flags.append("lips-flushed")
    if abs(light) >= LIP_LIGHTNESS:
        flags.append("lips-lighter" if light > 0 else "lips-darker")
    if isinstance(teeth, float) and abs(teeth) >= TEETH_CHANGE:
        flags.append("teeth-brighter" if teeth > 0 else "teeth-duller")
    return "v1;" + ";".join(parts) + (";flags=" + ",".join(flags) if flags else "")


# R121: mouth tone repair (opt-in). Where R108 flags the lips (pale, flushed,
# lighter, darker) or teeth that the photo already shows (brighter, duller),
# the delivered lips get the photo's own lip-to-skin relation back: one gain
# per colour channel, inside the photo's lip outline only, bounded to ±20 %.
# Teeth are touched only where the photo shows teeth; a closed or hidden mouth
# stays as it is, and the opening itself is never moved, closed or filled.
LIP_GAIN_LIMIT = 0.20
LIP_MIN_GAIN = 0.10        # deviation (R108 objective scale) removed worth keeping


def _mouth_masks(points: np.ndarray, shape: tuple[int, int]):
    outer = _polygon(points, "lips", shape)
    inner = _polygon(points, "mouth_inner", shape)
    lips = outer & ~(cv2.dilate(inner.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0)
    _, _, width, _ = cv2.boundingRect(np.rint(points[list(FEATURES["lips"])]).astype(np.int32))
    grow = max(4, int(round(0.18 * width)))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * grow + 1, 2 * grow + 1))
    near = cv2.dilate(outer.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    skin = (cv2.dilate(outer.astype(np.uint8), kernel) > 0) & ~near
    return lips, inner, skin


def lip_tone_deviation(target, image, landmarks) -> float | None:
    """How far the lips/teeth moved from the photo, on the R106 objective scale."""
    visible = visible_result(target, image)
    measured = lip_tone_measure(target, visible, landmarks) if visible is not None else None
    if not measured or not isinstance(measured.get("lips"), tuple):
        return None
    light, red, _green = measured["lips"]
    deviation = max(abs(red) / 9.0, abs(light) / 40.0)
    teeth = measured.get("teeth")
    if isinstance(teeth, float):
        deviation = max(deviation, abs(teeth) / 40.0)
    return float(deviation)


def lip_tone_candidate(target, result, landmarks, face_width):
    """(candidate | None, status): give the lips (and shown teeth) the photo's tone relation."""
    if (target is None or result is None or target.ndim != 3 or result.ndim != 3
            or target.shape[:2] != result.shape[:2] or result.shape[2] != 4
            or not math.isfinite(face_width) or face_width < 48):
        return None, "unmeasured"
    points = valid_mesh(landmarks, target.shape[:2])
    if points is None:
        return None, "no-mesh"
    header = lip_tone_header(target, result, landmarks, face_width)
    if "status=unmeasured" in header:
        return None, "too-small"
    flags = header.split("flags=")[1].split(",") if "flags=" in header else []
    if not flags:
        return None, "matched"
    shape = target.shape[:2]
    lips, inner, skin = _mouth_masks(points, shape)
    source = target[:, :, :3].astype(np.float32)
    colour = result[:, :, :3].astype(np.float32)
    matte = result[:, :, 3].astype(np.float32) / 255.0
    visible = np.where(matte[:, :, None] > 0, colour, source)
    out = colour.copy()
    changed = False
    lip_flags = [flag for flag in flags if flag.startswith("lips-")]
    if lip_flags:
        gains = []
        for channel in range(3):
            photo = np.median(source[:, :, channel][lips]) + 1.0
            photo_skin = np.median(source[:, :, channel][skin]) + 1.0
            now = np.median(visible[:, :, channel][lips]) + 1.0
            now_skin = np.median(visible[:, :, channel][skin]) + 1.0
            gains.append(float(np.clip((photo / photo_skin) * now_skin / now,
                                       1 - LIP_GAIN_LIMIT, 1 + LIP_GAIN_LIMIT)))
        soft = cv2.GaussianBlur(lips.astype(np.float32), (0, 0), 1.0) * lips
        weight = (matte * soft)[:, :, None]
        out = out * (1 - weight) + out * np.array(gains, np.float32) * weight
        changed = True
    teeth_flags = [flag for flag in flags if flag.startswith("teeth-")]
    if teeth_flags:
        luma = _luma(source)
        threshold = float(np.quantile(luma[inner], 1 - TEETH_SHARE)) if int(inner.sum()) else 0.0
        teeth = inner & (luma >= threshold)
        if int(teeth.sum()) >= 6:
            photo = float(np.median(luma[teeth])) + 1.0
            photo_skin = float(np.median(luma[skin])) + 1.0
            vis_luma = _luma(visible)
            now = float(np.median(vis_luma[teeth])) + 1.0
            now_skin = float(np.median(vis_luma[skin])) + 1.0
            gain = float(np.clip((photo / photo_skin) * now_skin / now, 1 - LIP_GAIN_LIMIT, 1 + LIP_GAIN_LIMIT))
            soft = cv2.GaussianBlur(teeth.astype(np.float32), (0, 0), .7) * inner
            weight = (matte * soft)[:, :, None]
            out = out * (1 - weight) + out * gain * weight
            changed = True
    if not changed:
        return None, "matched"
    candidate = result.copy()
    candidate[:, :, :3] = np.rint(out).clip(0, 255).astype(np.uint8)
    return candidate, "proposed"
