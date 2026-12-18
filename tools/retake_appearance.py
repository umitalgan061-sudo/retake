"""The person's own beard and stubble, measured from the references.

Swap models render facial hair lighter and thinner than it is (a 256 px face,
smoothed). The 25-photo appearance profile (references aligned on the eyes
and averaged, sent by the browser) still carries the right *relative* tone:
how much darker, and of what colour, the lower face is than the cheeks. That
is independent of the scene light, so the swapped face's lower face is moved
towards the same relation. Hair-like pixels (darker than the cheek) take most
of the change; bare skin barely moves.

Measured on the user's photos (OpenCV Lab, lower face minus cheeks): the
references -70 L, the swap -46 L; corrected to -64 L with the ArcFace
similarity unchanged.
"""
from __future__ import annotations

import cv2
import numpy as np

# Canonical layout of the browser's aligned profile (createAlignedReferenceCanvas).
PROFILE_SIZE = (512, 682)          # width, height
PROFILE_EYES = ((168.0, 238.0), (344.0, 238.0))
BEARD_STRENGTH = 0.8
MAX_DARKEN = 45.0                  # Lab L units
MAX_CHROMA_SHIFT = 12.0
# The references' colour relation depends on their light (indoor shots make
# a beard look grey against the cheek); carried in full it greys the beard in
# a sunny photo. Darkness carries over, colour only a little.
CHROMA_SHARE = 0.25
MIN_CORRECTION = 4.0               # smaller differences are measurement noise

# MediaPipe face-mesh points.
LOWER_FACE = [2, 98, 205, 207, 214, 135, 138, 172, 136, 150, 149, 176, 148, 152, 377, 400, 378, 379, 365, 367,
              364, 434, 427, 425, 327]
LIPS = [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185]
CHEEKS = (50, 280)


def _lab(image: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(np.clip(image, 0, 255).astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)


def profile_regions(shape: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    """(lower face, cheeks) boolean masks in the aligned profile."""
    height, width = shape
    sx, sy = width / PROFILE_SIZE[0], height / PROFILE_SIZE[1]
    (lx, ly), (rx, _) = PROFILE_EYES
    distance = rx - lx
    cx = (lx + rx) / 2.0
    point = lambda x, y: (int(round(x * sx)), int(round(y * sy)))
    lower = np.zeros((height, width), np.uint8)
    cv2.ellipse(lower, point(cx, ly + 1.42 * distance), (int(0.72 * distance * sx), int(0.50 * distance * sy)),
                0, 0, 360, 1, -1)
    lower[: point(0, ly + 0.95 * distance)[1]] = 0
    lips = np.zeros_like(lower)
    cv2.ellipse(lips, point(cx, ly + 1.13 * distance), (int(0.34 * distance * sx), int(0.14 * distance * sy)),
                0, 0, 360, 1, -1)
    lower[lips > 0] = 0
    cheeks = np.zeros_like(lower)
    radius = max(2, int(0.10 * distance * sx))
    for side in (-1, 1):
        cv2.circle(cheeks, point(cx + side * 0.54 * distance, ly + 0.55 * distance), radius, 1, -1)
    return lower > 0, cheeks > 0


def profile_beard_offset(profile: np.ndarray) -> np.ndarray:
    """Lab (L, a, b) of the lower face minus the cheeks in the aligned profile."""
    lower, cheeks = profile_regions(profile.shape[:2])
    lab = _lab(profile)
    return lab[lower].mean(axis=0) - lab[cheeks].mean(axis=0)


def face_regions(points: np.ndarray, shape: tuple[int, int], face_width: float) -> tuple[np.ndarray, np.ndarray]:
    """(lower face, cheeks) boolean masks from a 478-point mesh in image pixels."""
    height, width = shape
    lower = np.zeros((height, width), np.uint8)
    cv2.fillPoly(lower, [np.round(points[LOWER_FACE]).astype(np.int32)], 1)
    lips = np.zeros_like(lower)
    cv2.fillPoly(lips, [np.round(points[LIPS]).astype(np.int32)], 1)
    grow = int(max(3, face_width * 0.02)) | 1
    lips = cv2.dilate(lips, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (grow, grow)))
    lower[lips > 0] = 0
    cheeks = np.zeros_like(lower)
    radius = max(2, int(face_width * 0.06))
    for index in CHEEKS:
        cv2.circle(cheeks, tuple(int(v) for v in np.round(points[index])), radius, 1, -1)
    return lower > 0, cheeks > 0


def match_beard(
    composite: np.ndarray,
    alpha: np.ndarray,
    points: np.ndarray,
    reference_offset: np.ndarray,
    face_width: float,
    strength: float = BEARD_STRENGTH
) -> np.ndarray:
    """Move the lower face's tone relative to the cheeks towards the person's.

    Only darkens (a swap that already has a darker beard than the person is
    left alone) and only inside the swap's matte. Returns uint8 BGR.
    """
    lower, cheeks = face_regions(points, composite.shape[:2], face_width)
    inside = alpha.astype(np.float32) / 255.0
    lower &= inside > 0.5
    cheeks &= inside > 0.5
    if lower.sum() < 30 or cheeks.sum() < 10 or strength <= 0:
        return composite
    lab = _lab(composite)
    current = lab[lower].mean(axis=0) - lab[cheeks].mean(axis=0)
    wanted = current + strength * (np.asarray(reference_offset, np.float32) - current)
    change = wanted - current
    change[1:] *= CHROMA_SHARE
    if change[0] > -MIN_CORRECTION and np.abs(change[1:]).max() < MIN_CORRECTION:
        return composite
    cheek_l = float(lab[cheeks][:, 0].mean())
    hair = np.clip((cheek_l - lab[:, :, 0]) / 40.0, 0.0, 1.0) ** 0.7   # darker than the cheek: hair-like
    soft = cv2.GaussianBlur(lower.astype(np.float32), (0, 0), max(1.5, face_width * 0.03)) * inside
    weight = soft * (0.25 + 0.75 * hair)
    mean_weight = float(weight[lower].mean())
    if mean_weight < 1e-3:
        return composite
    gain = change / mean_weight
    gain[0] = float(np.clip(gain[0], -MAX_DARKEN, 0.0))
    gain[1:] = np.clip(gain[1:], -MAX_CHROMA_SHIFT, MAX_CHROMA_SHIFT)
    corrected = lab + weight[:, :, None] * gain[None, None, :]
    converted = cv2.cvtColor(np.clip(corrected, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)
    # Lab round trips shift colours by a unit; touch only corrected pixels.
    out = np.clip(composite, 0, 255).astype(np.uint8).copy()
    touched = weight > 1e-3
    out[touched] = converted[touched]
    return out


# R109: report-only beard check on the delivered pixels. The lower face's tone
# relative to the cheeks (OpenCV Lab, the same units as the profile offset)
# is compared with the person's own relation from the 25-photo profile, and a
# fine-detail ratio (lower face against cheeks) shows whether hair texture
# survived. Never changes a pixel; quality_objectives reads it in shadow.
BEARD_VISIBLE = -15.0      # the person's lower face is at least this much darker: stubble/beard
BEARD_FULL = -25.0         # a clear beard, whose texture should show
BEARD_LIGHTER = 15.0       # delivered beard this much lighter than the person's (L units)
BEARD_SMOOTH = 1.15        # lower-face fine detail below 1.15× the cheeks' reads smoothed
BEARD_MIN_PIXELS = 30


def _fine_energy(luma: np.ndarray, mask: np.ndarray, sigma: float) -> float:
    band = luma - cv2.GaussianBlur(luma, (0, 0), sigma)
    return float(np.sqrt(np.mean(band[mask] ** 2)))


def beard_measure(target: np.ndarray, visible: np.ndarray, points: np.ndarray, face_width: float) -> dict | None:
    """Delivered and photo lower-face/cheek relation (L, a, b) and the delivered texture ratio."""
    lower, cheeks = face_regions(points, target.shape[:2], face_width)
    if int(lower.sum()) < BEARD_MIN_PIXELS or int(cheeks.sum()) < BEARD_MIN_PIXELS // 3:
        return None
    relation = lambda lab: lab[lower].mean(axis=0) - lab[cheeks].mean(axis=0)
    delivered = _lab(visible)
    luma = delivered[:, :, 0]
    sigma = max(0.8, face_width * 0.006)
    cheek_energy = _fine_energy(luma, cheeks, sigma)
    texture = None if cheek_energy < 0.3 else _fine_energy(luma, lower, sigma) / cheek_energy
    return {"delivered": relation(delivered), "photo": relation(_lab(target)), "texture": texture}


def beard_tone_header(target, result, landmarks, face_width, person_offset=None) -> str:
    """Report-only X-Retake-Beard-Tone value (R109)."""
    import math
    if (target is None or result is None or target.ndim != 3 or result.ndim != 3
            or target.shape[:2] != result.shape[:2]):
        return "v1;status=unmeasured:size"
    if not math.isfinite(face_width) or face_width < 48:
        return "v1;status=unmeasured:small-face"
    try:
        points = np.asarray(landmarks, np.float32)
    except (TypeError, ValueError):
        return "v1;status=unmeasured:no-mesh"
    if points.shape != (478, 2) or not np.isfinite(points).all():
        return "v1;status=unmeasured:no-mesh"
    if result.shape[2] == 4:
        matte = result[:, :, 3:4] > 0
        visible = np.where(matte, result[:, :, :3], target[:, :, :3]).astype(np.uint8)
    else:
        visible = result[:, :, :3].astype(np.uint8)
    measured = beard_measure(target[:, :, :3], visible, points, face_width)
    if measured is None:
        return "v1;status=unmeasured:too-small"
    fmt = lambda v: ",".join(f"{float(x):+.1f}" for x in v)
    parts = [f"delivered={fmt(measured['delivered'])}", f"photo={fmt(measured['photo'])}"]
    flags = []
    person = None
    if person_offset is not None:
        try:
            person = np.asarray(person_offset, np.float32).reshape(3)
        except (TypeError, ValueError):
            person = None
        if person is not None and not np.isfinite(person).all():
            person = None
    if person is None:
        parts.append("person=unmeasured")
    else:
        gap = float(measured["delivered"][0] - person[0])
        parts += [f"person={fmt(person)}", f"gap={gap:+.1f}"]
        if person[0] <= BEARD_VISIBLE and gap >= BEARD_LIGHTER:
            flags.append("beard-lighter")
    texture = measured["texture"]
    parts.append("texture=unmeasured" if texture is None else f"texture={texture:.2f}")
    if person is not None and person[0] <= BEARD_FULL and texture is not None and texture < BEARD_SMOOTH:
        flags.append("beard-smoothed")
    return "v1;" + ";".join(parts) + (";flags=" + ",".join(flags) if flags else "")


# R122: beard repair (opt-in). Where R109 flags the delivered beard as clearly
# lighter than the person's own (from the 25-photo profile), only hair-like
# pixels (already darker than the cheek) are darkened, in proportion to how
# hair-like they are; bare skin between hairs does not move, colour does not
# change. A proposal that would flatten the lower face (less tonal spread or
# less fine detail than before) is refused: no dark flat patch is painted to
# make the beard "match". The caller verifies every strength as usual.
BEARD_REPAIR_SHARE = 0.8
BEARD_MIN_GAIN = 4.0       # L units of the gap removed worth keeping


def _beard_inputs(target, result, landmarks, face_width):
    import math
    if (target is None or result is None or target.ndim != 3 or result.ndim != 3
            or target.shape[:2] != result.shape[:2] or result.shape[2] != 4
            or not math.isfinite(face_width) or face_width < 48):
        return None
    try:
        points = np.asarray(landmarks, np.float32)
    except (TypeError, ValueError):
        return None
    if points.shape != (478, 2) or not np.isfinite(points).all():
        return None
    return points


def beard_gap(target, image, landmarks, face_width, person_offset) -> float | None:
    """Delivered lower-face/cheek L minus the person's (positive: lighter beard)."""
    header = beard_tone_header(target, image, landmarks, face_width, person_offset)
    if "gap=" not in header:
        return None
    try:
        return float(header.split("gap=")[1].split(";")[0])
    except ValueError:
        return None


def _spread(luma: np.ndarray, lower: np.ndarray, sigma: float) -> tuple[float, float]:
    return float(luma[lower].std()), _fine_energy(luma, lower, sigma)


def beard_repair_candidate(target, result, landmarks, face_width, person_offset):
    """(candidate | None, status): darken hair-like lower-face pixels toward the person's beard."""
    points = _beard_inputs(target, result, landmarks, face_width)
    if points is None:
        return None, "unmeasured"
    if person_offset is None:
        return None, "no-profile"
    header = beard_tone_header(target, result, landmarks, face_width, person_offset)
    if "status=unmeasured" in header:
        return None, "too-small"
    if "beard-lighter" not in header:
        return None, "matched"
    if "beard-smoothed" in header:
        # Darkening a beard whose hair texture is gone paints a flat patch.
        return None, "texture-lost"
    gap = beard_gap(target, result, landmarks, face_width, person_offset)
    if gap is None or gap <= 0:
        return None, "matched"
    lower, cheeks = face_regions(points, target.shape[:2], face_width)
    matte = result[:, :, 3].astype(np.float32) / 255.0
    visible = np.where(matte[:, :, None] > 0, result[:, :, :3], target[:, :, :3]).astype(np.uint8)
    lab = _lab(visible)
    inside = lower & (matte > 0.5)
    if int(inside.sum()) < BEARD_MIN_PIXELS or int(cheeks.sum()) < BEARD_MIN_PIXELS // 3:
        return None, "too-small"
    cheek_l = float(lab[cheeks][:, 0].mean())
    hair = np.clip((cheek_l - lab[:, :, 0]) / 40.0, 0.0, 1.0) ** 0.7
    soft = cv2.GaussianBlur(lower.astype(np.float32), (0, 0), max(1.5, face_width * 0.03)) * lower
    weight = soft * hair * matte
    mean_weight = float(weight[lower].mean())
    if mean_weight < 0.05:
        return None, "no-hair"
    darken = float(np.clip(BEARD_REPAIR_SHARE * gap / mean_weight, 0.0, MAX_DARKEN))
    corrected = lab.copy()
    corrected[:, :, 0] -= weight * darken
    converted = cv2.cvtColor(np.clip(corrected, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)
    touched = weight > 1e-3
    out = result.copy()
    out[:, :, :3][touched] = converted[touched]
    sigma = max(0.8, face_width * 0.006)
    before = _spread(lab[:, :, 0], lower, sigma)
    after = _spread(_lab(np.where(matte[:, :, None] > 0, out[:, :, :3], target[:, :, :3]))[:, :, 0], lower, sigma)
    if after[0] < 0.98 * before[0] or after[1] < 0.98 * before[1]:
        return None, "flat-risk"
    return out, "proposed"
