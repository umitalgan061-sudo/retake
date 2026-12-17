"""R112: what limits the identity score of one result (report only).

Repeating the same swap does not lift a low ArcFace score when the limit lies
elsewhere: the reference photos may not cover the target's head pose, the face
may be too small for the swapper, or the original photo may already score
higher than any swap. This module names those measurable limits from numbers
the engine already has. Every limit is an estimate (``est=1``); nothing here
changes a decision, and an unmeasured value is never treated as a pass.

ArcFace cosine is not a percentage similarity or biometric proof.
"""
from __future__ import annotations

import math
import re
from typing import Any, Mapping, Sequence

# Pose distance at which the engine already accepts a reference as a close
# pose (the "portrait-4" pool uses the same value).
CLOSE_POSE = .18
# The swapper works on a 128 px face; below this the crop is upscaled.
SMALL_FACE_PX = 112
# Pools whose verified scores lie within this band make the same face.
FLAT_POOL_SPREAD = .01
# A result this far below the original photo's own score lost identity.
ORIGINAL_MARGIN = .03
# Within this band of the person's photo level the result is already as alike
# as their own photos are to each other.
REFERENCE_BAND = .01

LIMITS = ("original-higher", "pose-gap", "small-face", "pool-flat", "at-reference-level")
_NAME = re.compile(r"[a-z0-9-]{1,24}")


def _cosine(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and -1 <= number <= 1 else None


def identity_limits(
    achieved: Any,
    before: Any = None,
    reference_level: Any = None,
    pool_scores: Mapping[str, Any] | None = None,
    pose_distances: Sequence[Any] | None = None,
    outliers: Sequence[int] = (),
    face_width: Any = None,
) -> dict[str, Any]:
    """The measured inputs and the limits they point to."""
    result: dict[str, Any] = {"achieved": _cosine(achieved), "before": _cosine(before),
                              "reference_level": _cosine(reference_level), "limits": []}
    scores = {}
    for name, value in (pool_scores or {}).items():
        cosine = _cosine(value)
        if isinstance(name, str) and _NAME.fullmatch(name) and cosine is not None:
            scores[name] = cosine
    result["pools"] = len(scores)
    if scores:
        result["pool_best"] = max(sorted(scores), key=lambda name: scores[name])
        result["pool_spread"] = max(scores.values()) - min(scores.values())
    excluded = {i for i in outliers if type(i) is int}
    distances = []
    if isinstance(pose_distances, (list, tuple)):
        for index, value in enumerate(pose_distances):
            if (index not in excluded and isinstance(value, (int, float)) and not isinstance(value, bool)
                    and math.isfinite(value) and value >= 0):
                distances.append(float(value))
    if len(distances) >= 6:
        result["pose_best"] = min(distances)
        result["pose_close"] = sum(value <= CLOSE_POSE for value in distances)
    width = face_width if isinstance(face_width, (int, float)) and not isinstance(face_width, bool) else None
    if width is not None and math.isfinite(width) and width > 0:
        result["face_px"] = int(round(width))

    limits = result["limits"]
    done, original = result["achieved"], result["before"]
    if done is not None and original is not None and original - done >= ORIGINAL_MARGIN:
        limits.append("original-higher")
    if "pose_close" in result and result["pose_close"] == 0:
        limits.append("pose-gap")
    if "face_px" in result and result["face_px"] < SMALL_FACE_PX:
        limits.append("small-face")
    if result["pools"] >= 3 and result["pool_spread"] < FLAT_POOL_SPREAD:
        limits.append("pool-flat")
    level = result["reference_level"]
    if done is not None and level is not None and done >= level - REFERENCE_BAND:
        limits.append("at-reference-level")
    return result


def identity_limit_header(*args: Any, **kwargs: Any) -> str:
    """X-Retake-Identity-Limit, e.g.
    v1;achieved=0.7180;before=0.8730;ref_level=0.7400;pools=3;pool_best=consensus;
    pool_spread=0.006;pose_best=0.240;pose_close=0;face_px=164;limits=original-higher,pose-gap;est=1
    """
    row = identity_limits(*args, **kwargs)
    if row["achieved"] is None:
        return "v1;status=unmeasured"
    parts = [f"achieved={row['achieved']:.4f}"]
    if row["before"] is not None:
        parts.append(f"before={row['before']:.4f}")
    if row["reference_level"] is not None:
        parts.append(f"ref_level={row['reference_level']:.4f}")
    parts.append(f"pools={row['pools']}")
    if row["pools"]:
        parts += [f"pool_best={row['pool_best']}", f"pool_spread={row['pool_spread']:.3f}"]
    if "pose_best" in row:
        parts += [f"pose_best={row['pose_best']:.3f}", f"pose_close={row['pose_close']}"]
    else:
        parts.append("pose=unmeasured")
    if "face_px" in row:
        parts.append(f"face_px={row['face_px']}")
    parts += [f"limits={','.join(row['limits']) or 'none'}", "est=1"]
    return "v1;" + ";".join(parts)
