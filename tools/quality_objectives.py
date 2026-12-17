"""R106: several quality objectives side by side, in shadow (report only).

The Ultra selector is identity-first with bounded tie-breaks. This module looks
at every measured candidate of a job with several objectives at once and
reports, without changing the choice:

* whether the chosen candidate is *dominated*: another candidate is at least as
  good on every shared measured objective and clearly better on one;
* which of the chosen candidate's measurements are *vetoes* (lowered eyelids,
  a moved or diverging gaze (R107), a lip or tooth tone change (R108), a lighter or
  smoothed beard than the person's own (R109),
  a lost mouth opening, a strong tone drift, a weak photographic region);
* the *balanced* pick: among candidates without vetoes whose identity is within
  a small band of the best identity, the one whose weakest quality objective is
  highest (maximin). A higher identity alone never wins when an anatomy or
  photo measurement got clearly worse.

Objectives that were not measured are left out; a missing value is never
treated as good. ArcFace cosine stays a similarity, not a percentage.
"""
from __future__ import annotations

import math
import re
from typing import Any, Iterable

IDENTITY_BAND = 0.010      # balanced pick may give up at most this much cosine
IDENTITY_TIE = 0.002       # identity differences below this are a tie
QUALITY_STEP = 0.03        # a "clear" quality difference (0..1 scale ≈ 3 points of 100)
EYE_LOWERED = 0.70         # same line as fine_features.EYE_HEIGHT_LOWERED
MOUTH_LOST = 0.60          # an open mouth keeping < 60 % of its opening
TONE_STRONG = 6.0          # residual chroma drift (a*, b* units) after the tone step
REGION_WEAK = 45.0         # a naturalness region below this (0..100)
GAZE_SHIFTED = 0.12        # same line as fine_features.GAZE_SHIFTED (eye widths)
LIP_FLAGS = ("lips-pale", "lips-flushed", "lips-lighter", "lips-darker", "teeth-brighter", "teeth-duller")
BEARD_FLAGS = ("beard-lighter", "beard-smoothed")
QUALITY_KEYS = ("naturalness", "regions", "eyes", "gaze", "mouth", "lips", "beard", "tone")
MAX_CANDIDATES = 120


def _float(value: Any, low: float, high: float) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and low <= number <= high else None


def _fields(value: Any) -> dict[str, str]:
    rows = str(value or "").split(";")
    if not rows or rows[0] != "v1":
        return {}
    return {key: item for key, _, item in (row.partition("=") for row in rows[1:]) if key}


def objectives(headers: dict[str, str]) -> tuple[dict[str, float], list[str]]:
    """(measured objectives, vetoes) for one candidate. Quality objectives are 0..1."""
    h = {str(k).lower(): v for k, v in (headers or {}).items()}
    out: dict[str, float] = {}
    vetoes: list[str] = []
    identity = _float(h.get("x-retake-similarity"), -1, 1)
    if identity is not None:
        out["identity"] = identity
    natural = _float(h.get("x-retake-naturalness"), 0, 100)
    if natural is not None:
        out["naturalness"] = natural / 100
    regions = {}
    for part in str(h.get("x-retake-naturalness-checks") or "").split(","):
        name, sep, raw = part.partition("=")
        value = _float(raw, 0, 100) if sep and name in ("border", "tone", "grain", "detail", "light") else None
        if value is not None:
            regions[name] = value
    if regions:
        weakest = min(regions, key=regions.get)
        out["regions"] = regions[weakest] / 100
        if regions[weakest] < REGION_WEAK:
            vetoes.append(f"region-{weakest}")
    eye = _fields(h.get("x-retake-eye-height"))
    heights = [value for value in (_float(eye.get(side), 0, 5) for side in ("eye_r", "eye_l")) if value is not None]
    if heights:
        out["eyes"] = min(1.0, min(heights))
        if min(heights) <= EYE_LOWERED or eye.get("lowered"):
            vetoes.append("eyes-lowered")
    gaze = _fields(h.get("x-retake-gaze-shift"))
    moved = _float(gaze.get("max"), 0, 5)
    if moved is not None:
        out["gaze"] = max(0.0, 1 - moved / (2 * GAZE_SHIFTED))
        if moved >= GAZE_SHIFTED or gaze.get("shifted"):
            vetoes.append("gaze-shifted")
        if gaze.get("diverged") == "1":
            vetoes.append("gaze-diverged")
    mouth = _fields(h.get("x-retake-mouth-alignment"))
    keep = _float(mouth.get("keep"), 0, 5)
    if keep is not None:
        out["mouth"] = min(1.0, keep)
        if keep < MOUTH_LOST:
            vetoes.append("mouth-opening")
    lip = _fields(h.get("x-retake-lip-tone"))
    lip_values = re.fullmatch(r"([+-]\d{1,3}\.\d),([+-]\d{1,3}\.\d),([+-]\d{1,3}\.\d)", lip.get("lips", ""))
    if lip_values:
        light, red = abs(float(lip_values.group(1))), abs(float(lip_values.group(2)))
        out["lips"] = max(0.0, 1 - max(red / 9.0, light / 40.0))
        vetoes.extend(flag for flag in str(lip.get("flags") or "").split(",") if flag in LIP_FLAGS)
    beard = _fields(h.get("x-retake-beard-tone"))
    gap = _float(beard.get("gap"), -255, 255)
    if gap is not None:
        out["beard"] = max(0.0, 1 - max(0.0, gap) / 40.0)
        vetoes.extend(flag for flag in str(beard.get("flags") or "").split(",") if flag in BEARD_FLAGS)
    tone = _fields(h.get("x-retake-tone-drift"))
    after = re.fullmatch(r"([+-]?\d{1,3}(?:\.\d+)?),([+-]?\d{1,3}(?:\.\d+)?)", tone.get("after", ""))
    if after:
        drift = math.hypot(float(after.group(1)), float(after.group(2)))
        out["tone"] = max(0.0, 1 - drift / (2 * TONE_STRONG))
        if drift >= TONE_STRONG:
            vetoes.append("tone-drift")
    return out, vetoes


def dominates(a: dict[str, float], b: dict[str, float]) -> bool:
    """``a`` is at least as good on every shared objective and clearly better on one."""
    shared = [key for key in a.keys() & b.keys()]
    if "identity" not in shared or len(shared) < 2:
        return False
    better = False
    for key in shared:
        step = IDENTITY_TIE if key == "identity" else QUALITY_STEP
        if a[key] < b[key] - (step if key == "identity" else 1e-9):
            return False
        if a[key] > b[key] + step:
            better = True
    return better


def _weakest(values: dict[str, float]) -> float | None:
    quality = [values[key] for key in QUALITY_KEYS if key in values]
    return min(quality) if quality else None


def evaluate(candidates: Iterable[tuple[str, dict[str, str]]], winner: str) -> dict[str, Any]:
    """Shadow comparison over ``(label, headers)`` pairs; ``winner`` is the chosen label."""
    rows: dict[str, tuple[dict[str, float], list[str]]] = {}
    for label, headers in candidates:
        if len(rows) >= MAX_CANDIDATES and label not in rows:
            continue
        values, vetoes = objectives(headers)
        if "identity" in values:
            rows[label] = (values, vetoes)  # a later record of the same candidate replaces the earlier one
    result: dict[str, Any] = {"candidates": len(rows), "winner": winner}
    if winner not in rows:
        result["status"] = "unmeasured:winner"
        return result
    won, won_vetoes = rows[winner]
    result["measured"] = [key for key in ("identity", *QUALITY_KEYS) if key in won]
    result["winner_vetoes"] = won_vetoes
    result["dominated_by"] = next((label for label, (values, _) in rows.items()
                                   if label != winner and dominates(values, won)), None)
    best_identity = max(values["identity"] for values, _ in rows.values())
    eligible = [(label, values) for label, (values, vetoes) in rows.items()
                if not vetoes and values["identity"] >= best_identity - IDENTITY_BAND
                and _weakest(values) is not None]
    if not eligible:
        result["balanced"] = None
        result["status"] = "no-eligible"
        return result
    balanced_label, balanced = max(eligible, key=lambda item: (_weakest(item[1]), item[1]["identity"]))
    if (balanced_label != winner and not won_vetoes and _weakest(won) is not None
            and _weakest(balanced) <= _weakest(won) + QUALITY_STEP):
        balanced_label, balanced = winner, won   # not clearly better: keep the selector's choice
    result["balanced"] = balanced_label
    result["identity_cost"] = balanced["identity"] - won["identity"]
    result["gains"] = {key: balanced[key] - won[key] for key in QUALITY_KEYS
                       if key in balanced and key in won and abs(balanced[key] - won[key]) >= QUALITY_STEP}
    result["status"] = "agree" if balanced_label == winner else "differs"
    return result


def header(result: dict[str, Any]) -> str:
    """``v1;status=agree|differs|no-eligible|unmeasured:…;candidates=n;winner=…;measured=…;
    vetoes=…;dominated_by=…;balanced=…;identity_cost=-0.0040;gains=naturalness:+0.05,…``."""
    parts = ["v1", f"status={result.get('status', 'unmeasured')}", f"candidates={result.get('candidates', 0)}",
             f"winner={result.get('winner')}"]
    if result.get("measured"):
        parts.append("measured=" + ",".join(result["measured"]))
    if result.get("winner_vetoes"):
        parts.append("vetoes=" + ",".join(result["winner_vetoes"]))
    if result.get("dominated_by"):
        parts.append(f"dominated_by={result['dominated_by']}")
    if result.get("balanced"):
        parts.append(f"balanced={result['balanced']}")
        parts.append(f"identity_cost={result.get('identity_cost', 0.0):+.4f}")
    if result.get("gains"):
        parts.append("gains=" + ",".join(f"{k}:{v:+.2f}" for k, v in result["gains"].items()))
    return ";".join(parts)


def candidate_label(spec: Any) -> str:
    """A short, path-free label for an Ultra candidate spec ``(variant, refined)``."""
    try:
        variant, refined = spec
    except (TypeError, ValueError):
        return "x"
    base = f"v{int(variant)}" if isinstance(variant, int) and not isinstance(variant, bool) else "v?"
    if refined is None:
        return base
    digest = sum(ord(ch) for ch in repr(refined)) % 997
    return f"{base}r{digest}"
