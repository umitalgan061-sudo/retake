"""Always-on seven-minute Retake Ultra search policy.

One identity transfer always starts from the unmodified original crop and the
verified 25 reference photographs. Results are *never* recursively used as a
new target. Search across distinct identity/model-weight and head-fit options,
keeping the best verified result; one candidate is returned to the browser.

The seven-minute minimum is a user-requested elapsed-time contract, not a
promise that extra model calls magically improve identity. CUDA passes can
take longer than seven minutes, and verified jobs may spend the remaining
interval in the clearly labelled final waiting phase.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

# 24 genuinely different blend/weight/head-shape candidates. The execution
# budget cuts off new CUDA rounds after 420s; active CUDA work isn't cancelled.
ULTRA_VARIATIONS = tuple(range(24))
ULTRA_MIN_SECONDS = 420
ULTRA_SEARCH_BUDGET_SECONDS = 420
ULTRA_REALISM_TIE_LOSS = 0.002
ULTRA_SCORE_EPS = 0.001
ULTRA_DETAIL_GAIN = 0.06
# Require a visible 2.5-percentage-point residual halo improvement in an
# identity near-tie before preferring a cleaner photographic boundary.
ULTRA_RIM_GAIN = 0.025
# Photographic naturalness (tools/photo_naturalness.py, 0-100). A candidate
# that clearly looks less like a photograph may not win on a small ArcFace
# lead; one below the floor loses to a natural one that is nearly as close.
ULTRA_NATURALNESS_GAIN = 6.0         # points that count as clearly more natural
ULTRA_NATURALNESS_BAND = 0.010       # ArcFace lead such a gain outweighs
ULTRA_NATURALNESS_FLOOR = 65.0       # below this a result reads as edited
ULTRA_NATURALNESS_FLOOR_BAND = 0.030 # ArcFace lead the floor outweighs


def with_variation(parsed: tuple, variation: int) -> tuple:
    """Deep-copy only the metadata dictionary, preserving original image bytes."""
    if not isinstance(parsed, tuple) or len(parsed) != 7:
        raise ValueError("Ultra işlem isteği eksik.")
    if not isinstance(variation, int) or variation not in ULTRA_VARIATIONS:
        raise ValueError("Ultra varyasyonu geçersiz.")
    if not isinstance(parsed[6], dict):
        raise ValueError("Ultra metadata alanı geçersiz.")
    values = list(parsed)
    values[6] = {**parsed[6], "variation": variation}
    return tuple(values)


def score_from_headers(headers: dict[str, str]) -> float | None:
    try:
        score = float(headers.get("X-Retake-Similarity", ""))
    except (TypeError, ValueError):
        return None
    return score if math.isfinite(score) and -1.0 <= score <= 1.0 else None


def verified_candidate_score(headers):
    # An explicit failed detail gate is never compatible with a valid
    # candidate. The absent field is retained for older internal callers.
    if headers.get("X-Retake-Detail-Gate") not in (None, "passed", "soft-original"):
        return None
    return score_from_headers(headers)


def detail_from_headers(headers: dict[str, str]) -> float | None:
    try:
        score = float(headers.get("X-Retake-Detail-Score", ""))
    except (TypeError, ValueError):
        return None
    return score if math.isfinite(score) and 0.0 <= score <= 1.0 else None


def rim_from_headers(headers: dict[str, str]) -> float | None:
    """Uncalibrated residual dark seam fraction (lower is visually better)."""
    try:
        value = float(headers.get("X-Retake-Rim-Fraction", ""))
    except (ValueError, TypeError):
        return None
    return value if math.isfinite(value) and 0.0 <= value <= 1.0 else None


def naturalness_from_headers(headers: dict[str, str]) -> float | None:
    try:
        value = float(headers.get("X-Retake-Naturalness", ""))
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and 0.0 <= value <= 100.0 else None


def _naturalness_decision(candidate: dict[str, str], best: dict[str, str], new: float, old: float) -> bool | None:
    """True/False when naturalness settles the comparison, None otherwise."""
    new_nat = naturalness_from_headers(candidate)
    old_nat = naturalness_from_headers(best)
    if new_nat is None or old_nat is None:
        return None
    floor = ULTRA_NATURALNESS_FLOOR
    if new_nat >= floor > old_nat and new >= old - ULTRA_NATURALNESS_FLOOR_BAND:
        return True
    if old_nat >= floor > new_nat and old >= new - ULTRA_NATURALNESS_FLOOR_BAND:
        return False
    if abs(new - old) <= ULTRA_NATURALNESS_BAND:
        if new_nat >= old_nat + ULTRA_NATURALNESS_GAIN:
            return True
        if old_nat >= new_nat + ULTRA_NATURALNESS_GAIN:
            return False
    return None


def _photo_detail(headers: dict[str, str]) -> int:
    return (
        int(headers.get("X-Retake-Realism") == "on")
        + int(headers.get("X-Retake-Texture-Source", "average") != "average")
        + int(headers.get("X-Retake-Real-Face") == "on")
    )


# Identity sufficiency. The person's own photos reach a typical ArcFace
# similarity to the identity centroid (leave-one-out "photo level"). A result
# at that level is already as recognisably this person as a real photo of
# them; chasing a higher cosine beyond it mostly rewards swappers that pull
# the ArcFace embedding (InSwapper is driven by ArcFace) at the cost of
# blurred eyes, waxy skin and halos. Above the level, realism decides.
ULTRA_SUFFICIENCY_TOLERANCE = 0.02


def photo_level_from_headers(headers: dict[str, str] | None) -> float | None:
    if not headers:
        return None
    try:
        value = float(headers.get("X-Retake-Identity-Photo-Level", ""))
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and 0.40 <= value <= 0.99 else None


def sufficiency_from_level(level: Any) -> float | None:
    """ArcFace score from which a result counts as this person's photo level."""
    if isinstance(level, bool):
        return None
    try:
        value = float(level)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value) or not 0.40 <= value <= 0.99:
        return None
    return min(0.92, value - ULTRA_SUFFICIENCY_TOLERANCE)


def identity_sufficiency(headers: dict[str, str] | None) -> float | None:
    return sufficiency_from_level(photo_level_from_headers(headers))


def is_identity_sufficient(headers: dict[str, str] | None) -> bool:
    threshold = identity_sufficiency(headers)
    score = score_from_headers(headers) if headers else None
    return threshold is not None and score is not None and score >= threshold


# The advisory jury compares candidates within this ArcFace distance of the
# peak (below the person's photo level). With the 0.002 tie band it almost
# never saw a second candidate (real GPU job: "kimliği eşit ikinci aday
# çıkmadı" in both runs). 0.010 matches ULTRA_NATURALNESS_BAND: small enough
# that the likeness stays, wide enough for the jury to actually choose.
JURY_IDENTITY_BAND = 0.010
# Maximum mode protects the global verified search peak, even above the
# reference sufficiency threshold. This is cosine distance, not probability.
MAX_PEAK_LOSS = 0.010


def max_peak_acceptable(headers, peak):
    score = verified_candidate_score(headers) if headers else None
    return score is not None and math.isfinite(peak) and score >= peak - MAX_PEAK_LOSS - 1e-9


def jury_identity_acceptable(headers: dict[str, str], peak_identity: float) -> bool:
    score = score_from_headers(headers)
    return score is not None and (score >= peak_identity - JURY_IDENTITY_BAND or is_identity_sufficient(headers))


def identity_acceptable(headers: dict[str, str], peak_identity: float) -> bool:
    """Near the strongest candidate, or already at the person's photo level."""
    score = score_from_headers(headers)
    return score is not None and (score >= peak_identity - ULTRA_REALISM_TIE_LOSS or is_identity_sufficient(headers))


def realism_order(headers: dict[str, str]) -> tuple:
    """Sort key among identity-sufficient candidates (larger is better)."""
    rim = rim_from_headers(headers)
    detail = detail_from_headers(headers)
    return (
        headers.get("X-Retake-Identity-Reinforced") != "on",
        -(rim if rim is not None else 1.0),
        fine_quality_from_headers(headers) or 0.0,
        reference_appearance_from_headers(headers) or 0.0,
        detail if detail is not None else 0.0,
        _photo_detail(headers),
        score_from_headers(headers) or -1.0,
    )


def prefer_sufficient_candidate(candidate: dict[str, str], best: dict[str, str]) -> bool:
    component = component_preference(candidate, best)
    if component is not None:
        return component
    # 1. A 256 px render beats the 128 px InSwapper reinforcement.
    new_reinforced = candidate.get("X-Retake-Identity-Reinforced") == "on"
    old_reinforced = best.get("X-Retake-Identity-Reinforced") == "on"
    if new_reinforced != old_reinforced:
        return not new_reinforced
    # 2. A visibly cleaner hairline/jaw outline.
    new_rim, old_rim = rim_from_headers(candidate), rim_from_headers(best)
    if new_rim is not None and old_rim is not None:
        if new_rim + ULTRA_RIM_GAIN < old_rim:
            return True
        if old_rim + ULTRA_RIM_GAIN < new_rim:
            return False
    # 3. Eyes, brows and lips measurably closer to the photo (v26).
    fine = fine_preference(candidate, best)
    if fine is not None:
        return fine
    appearance = reference_appearance_preference(candidate, best)
    if appearance is not None:
        return appearance
    # 4. More of the real photo's eye/nose/mouth detail.
    new_detail, old_detail = detail_from_headers(candidate), detail_from_headers(best)
    if new_detail is not None and old_detail is not None and abs(new_detail - old_detail) > ULTRA_DETAIL_GAIN / 2:
        return new_detail > old_detail
    if _photo_detail(candidate) != _photo_detail(best):
        return _photo_detail(candidate) > _photo_detail(best)
    # 5. Only then identity, as a tie-breaker.
    return (score_from_headers(candidate) or -1.0) > (score_from_headers(best) or -1.0) + ULTRA_SCORE_EPS


def original_identity_priority(candidate, incumbent):
    """Protect an attained original-photo score before aesthetic tie-breaks.

    Compare only shared measured baselines. This is a pairwise priority,
    not a universal threshold or an instruction to reject every edit.
    """
    a, b = score_from_headers(candidate), score_from_headers(incumbent)
    before_a = _header_cosine(candidate, "X-Retake-Similarity-Before")
    before_b = _header_cosine(incumbent, "X-Retake-Similarity-Before")
    if None in (a, b, before_a, before_b) or abs(before_a-before_b) > ULTRA_REALISM_TIE_LOSS:
        return None
    threshold = max(before_a, before_b) - ULTRA_REALISM_TIE_LOSS
    meets_a, meets_b = a >= threshold-1e-9, b >= threshold-1e-9
    if meets_a != meets_b:
        return meets_a
    return None


def prefer_ultra_candidate(
    candidate: dict[str, str], best: dict[str, str] | None
) -> bool:
    """Identity-first with *bounded* regional sharpness / realism tie-breaking.

    ArcFace cosine is NOT a calibrated percentage or proof of identity.
    Do not discard a measurable gain solely because it is smaller than an
    arbitrary old threshold. Also don't trade meaningful identity for beauty.
    """
    new = verified_candidate_score(candidate)
    if new is None:
        return False
    if best is None:
        return True
    old = verified_candidate_score(best)
    if old is None:
        return True
    original_priority = original_identity_priority(candidate, best)
    if original_priority is not None:
        return original_priority
    decided = _naturalness_decision(candidate, best, new, old)
    if decided is not None:
        return decided
    new_sufficient = is_identity_sufficient(candidate)
    old_sufficient = is_identity_sufficient(best)
    if new_sufficient and old_sufficient:
        return prefer_sufficient_candidate(candidate, best)
    if new_sufficient != old_sufficient and identity_sufficiency(candidate) == identity_sufficiency(best):
        return new_sufficient
    if new > old + ULTRA_REALISM_TIE_LOSS:
        return True
    if old > new + ULTRA_REALISM_TIE_LOSS:
        return False

    # A weighted naturalness score can conceal a severe regional defect.
    # Within the narrow identity tie, compare measured seam/grain/lighting
    # evidence before choosing generic sharpness.
    component = component_preference(candidate, best)
    if component is not None:
        return component

    # ArcFace gets first priority; in a tight identity tie, favor a genuinely
    # less visible hairline/jaw outline BEFORE generic texture sharpness.
    # Never treat a missing/invalid quality measurement as a perfect seam.
    new_rim = rim_from_headers(candidate)
    old_rim = rim_from_headers(best)
    if new_rim is not None and old_rim is not None:
        if new_rim + ULTRA_RIM_GAIN < old_rim:
            return True
        if old_rim + ULTRA_RIM_GAIN < new_rim:
            return False

    # Inside the identity tie band: more natural finest features first.
    fine = fine_preference(candidate, best)
    if fine is True and new >= old - ULTRA_REALISM_TIE_LOSS:
        return True
    if fine is False and new <= old + ULTRA_SCORE_EPS:
        return False

    appearance = reference_appearance_preference(candidate, best)
    if appearance is True and new >= old - ULTRA_REALISM_TIE_LOSS:
        return True
    if appearance is False and new <= old + ULTRA_SCORE_EPS:
        return False
    new_detail = detail_from_headers(candidate)
    old_detail = detail_from_headers(best)
    if new_detail is not None and old_detail is not None:
        if new_detail > old_detail + ULTRA_DETAIL_GAIN and new >= old - ULTRA_REALISM_TIE_LOSS:
            return True
        if old_detail > new_detail + ULTRA_DETAIL_GAIN and new <= old + ULTRA_SCORE_EPS:
            return False

    if new > old + ULTRA_SCORE_EPS:
        return True
    if old > new + ULTRA_SCORE_EPS:
        # A near tie can still select a reliably more photographic candidate.
        return _photo_detail(candidate) > _photo_detail(best)
    return _photo_detail(candidate) > _photo_detail(best)


def should_continue_ultra(
    completed_rounds: int, elapsed_seconds: float,
    total_rounds: int = len(ULTRA_VARIATIONS),
    budget_seconds: float = ULTRA_SEARCH_BUDGET_SECONDS
) -> bool:
    return 0 <= completed_rounds < total_rounds and elapsed_seconds < budget_seconds


# Search aspirations, not identity guarantees. Median pairwise reference
# cosine is an imperfect guide, not a calibrated threshold for a person.
ULTRA_EXTRA_FINALISTS = 2
ULTRA_EXTRA_START_BUDGET_SECONDS = 240
ULTRA_PROFILE_MARGIN = .065

def _header_cosine(headers, name):
    try:
        value = float(headers.get(name, ""))
    except (ValueError, TypeError):
        return None
    return value if math.isfinite(value) and -1 <= value <= 1 else None

def identity_aspiration(headers):
    median = _header_cosine(headers, "X-Retake-Identity-Median-Similarity")
    before = _header_cosine(headers, "X-Retake-Similarity-Before")
    # Use the measured leave-one-out reference level when it exists. The
    # old pairwise median is on a different scale and could report a
    # completed search while the output remained below photo sufficiency.
    target = identity_sufficiency(headers)
    if target is None:
        if median is None or median < .30:
            return None
        target = min(.93, max(.55, median + ULTRA_PROFILE_MARGIN))
    if before is not None:
        target = max(target, before)
    return target

def identity_gain(headers):
    after = score_from_headers(headers)
    before = _header_cosine(headers, "X-Retake-Similarity-Before")
    return None if after is None or before is None else after - before

def needs_extra_finalist(headers):
    # A strong original may exceed the reference sufficiency level.
    # Respect the higher aspiration even for an otherwise sufficient result.
    target = identity_aspiration(headers)
    score = score_from_headers(headers)
    return target is not None and score is not None and score < target - ULTRA_SCORE_EPS

def naturalness_checks(headers):
    """Only validated measured components; conflicting duplicates are unknown."""
    values, invalid = {}, set()
    for part in str(headers.get("X-Retake-Naturalness-Checks", "")).split(","):
        name, sep, raw = part.partition("=")
        if not sep or name not in ("border", "tone", "grain", "detail", "light"):
            continue
        try:
            value = float(raw)
        except (TypeError, ValueError):
            invalid.add(name)
            continue
        if not math.isfinite(value) or not 0 <= value <= 100:
            invalid.add(name)
            continue
        if name in values and values[name] != value:
            invalid.add(name)
        values[name] = value
    return {name:value for name,value in values.items() if name not in invalid}


def component_preference(candidate, incumbent):
    """Prefer healthier measured photographic components without inventing data."""
    new, old = naturalness_checks(candidate), naturalness_checks(incumbent)
    shared = new.keys() & old.keys()
    if not {"border", "grain"} <= shared:
        return None
    # A substantial regression in any measured region vetoes the preference.
    worse = any(new[k] < old[k] - 10 for k in shared)
    better = any(old[k] < new[k] - 10 for k in shared)
    if worse and better:
        return None
    if worse:
        return False
    if better:
        return True
    weak_new = min(new[k] for k in shared)
    weak_old = min(old[k] for k in shared)
    if weak_new >= weak_old + 5:
        return True
    if weak_old >= weak_new + 5:
        return False
    return None


def low_identity_plateau_header(scores, headers):
    """R73: measured chronological verified scores, shadow only.
    First plateau requires >=8 verified rounds and <=.004 peak gain across
    the last 6 rounds, with a measured aspiration missed by at least .08.
    Never marks insufficient or unmeasured identity as convergence.
    """
    target = identity_aspiration(headers or {})
    values = list(scores)
    if target is None or not values or any(not isinstance(s,(int,float)) or not math.isfinite(s) or not -1 <= s <= 1 for s in values):
        return "v1;status=unmeasured"
    peak = max(values)
    first = None
    for count in range(8,len(values)+1):
        previous = max(values[:count-6])
        current = max(values[:count])
        if target-current >= .08 and current-previous <= .004:
            first = count
            break
    return (f"v1;status={'plateau' if first is not None else 'no-plateau'};verified={len(values)};"
            f"peak={peak:.4f};target={target:.4f};first={first or 0}")


def experimental_low_identity_stop(scores, headers, depth_name, stale_rounds, *, consent=False, local_available=False):
    """R85: only interrupt the grid on a current, sustained low plateau.
    Existing refinement/finalist gates remain intact; no model launch here.
    A historical plateau followed by a recent gain is not a stop signal.
    """
    if consent is not True or local_available is not True or depth_name not in ("deep", "max") or stale_rounds < 4:
        return False
    target = identity_aspiration(headers or {})
    chosen = verified_candidate_score(headers or {})
    values = list(scores)
    if (target is None or chosen is None or len(values) < 12 or
            any(type(v) not in (int, float) or not math.isfinite(v) or not -1 <= v <= 1 for v in values)):
        return False
    peak = max(values)
    return (target - peak >= .08 and target - chosen >= .08
            and peak - max(values[:-6]) <= .004)


def adaptive_search_stop(headers, depth_name, completed, stale_rounds):
    """Only stop a deep search when identity AND all visual evidence are strong.

    Unmet aspirations and missing diagnostics never count as convergence.
    Preserve the standard mode's existing search contract.
    """
    if depth_name not in ("deep", "max") or completed < 8 or stale_rounds < 4:
        return False
    if verified_candidate_score(headers) is None or not is_identity_sufficient(headers):
        return False
    if needs_extra_finalist(headers):
        return False
    checks = naturalness_checks(headers)
    if set(checks) != {"border", "tone", "grain", "detail", "light"}:
        return False
    natural = naturalness_from_headers(headers)
    detail = detail_from_headers(headers)
    appearance = reference_appearance_from_headers(headers)
    return (natural is not None and natural >= 92
            and min(checks.values()) >= 85
            and detail is not None and detail >= .85
            and appearance is not None and appearance >= .80)


def max_realism_converged(headers, peak, attempts, stale_attempts):
    """Stop only after actual expensive attempts with no selection gain."""
    if attempts < 3 or stale_attempts < 2 or headers.get("X-Retake-Realism") != "on":
        return False
    if not max_peak_acceptable(headers,peak) or not is_identity_sufficient(headers) or needs_extra_finalist(headers):
        return False
    checks=naturalness_checks(headers)
    natural=naturalness_from_headers(headers)
    detail=detail_from_headers(headers)
    appearance=reference_appearance_from_headers(headers)
    return (set(checks)=={"border","tone","grain","detail","light"}
            and min(checks.values())>=85 and natural is not None and natural>=92
            and detail is not None and detail>=.85 and appearance is not None and appearance>=.80)

# R40: an input that already shows the person. Production Max report: the
# original face measured ArcFace 0.8809 against a photo level of 0.8925
# (sufficiency 0.8725), i.e. it already looked like the references as much as
# their own photos do. The swap of a face with its own identity changes few
# pixels, so 8 of 24 rounds were rejected by the "meaningful change" gate
# (NoOpSwapError) and 38 minutes bought +0.0056 cosine. For such an input a
# small edit is the correct answer, not a failure, and a long search measures
# nothing new.
INPUT_IDENTITY_STATES = ("already-matching", "below-level", "unmeasured", "reference-photo")
INPUT_MATCHED_MIN_ROUNDS = 6      # verified rounds before an early stop
INPUT_MATCHED_STALE_ROUNDS = 3    # rounds without a new winner or peak
INPUT_MATCHED_GAIN = 0.010        # |cosine change| that counts as no identity change
INPUT_MATCHED_NATURALNESS = 85.0  # the kept candidate must already look natural
INPUT_MATCHED_MIN_CHECK = 70.0


def input_identity_status(before: Any, photo_level: Any) -> str:
    """Whether the untouched input already reaches the person's photo level.

    Uses the same threshold that counts a *result* as sufficient, so an input
    meeting it is, by the engine's own definition, already a success on
    identity. Missing or invalid measurements are "unmeasured", never a match.
    """
    threshold = sufficiency_from_level(photo_level)
    if isinstance(before, bool):
        return "unmeasured"
    try:
        value = float(before)
    except (TypeError, ValueError):
        return "unmeasured"
    if threshold is None or not math.isfinite(value) or not -1.0 <= value <= 1.0:
        return "unmeasured"
    return "already-matching" if value >= threshold else "below-level"


def input_matched_mode(state: Any, metadata: Any) -> bool:
    """The relaxed small-edit rules apply only to a measured match that is not
    the self-test benchmark or a photo taken from the reference bank itself:
    there a real transfer is the point and the strict gate stays."""
    if not isinstance(state, dict) or state.get("status") != "already-matching":
        return False
    if isinstance(metadata, dict) and (metadata.get("selfTest") is True
                                       or type(metadata.get("exactReferenceIndex")) is int):
        return False
    return True


def _natural_enough(headers) -> bool:
    natural = naturalness_from_headers(headers)
    checks = naturalness_checks(headers)
    return (natural is not None and natural >= INPUT_MATCHED_NATURALNESS
            and bool(checks) and min(checks.values()) >= INPUT_MATCHED_MIN_CHECK)


def input_matched_identity_met(headers) -> bool:
    """For an input that already is the person, the original's own cosine is
    met within measurement noise: no extra identity finalist is owed."""
    score = verified_candidate_score(headers) if headers else None
    before = _header_cosine(headers, "X-Retake-Similarity-Before") if headers else None
    return score is not None and before is not None and score >= before - INPUT_MATCHED_GAIN


def input_matched_search_stop(headers, depth_name, completed, stale_rounds):
    """Stop a deep/max grid early when the input already matches and no
    verified candidate changes identity measurably, either way.

    A real gain (≥ +0.010) keeps searching to exploit it; a real loss keeps
    searching for a variant that preserves the person; an unnatural best
    keeps searching for a more natural one.
    """
    if depth_name not in ("deep", "max") or completed < INPUT_MATCHED_MIN_ROUNDS:
        return False
    if stale_rounds < INPUT_MATCHED_STALE_ROUNDS:
        return False
    if verified_candidate_score(headers) is None or not is_identity_sufficient(headers):
        return False
    gain = identity_gain(headers)
    if gain is None or abs(gain) >= INPUT_MATCHED_GAIN:
        return False
    return _natural_enough(headers)


def input_matched_realism_converged(headers, peak, attempts, stale_attempts):
    """max_realism_converged for an input that already matches.

    The detail and reference-appearance scores measure a transfer towards the
    references; for a face that already is the person they are often
    unmeasurable (soft original detail, small face), which made the normal
    rule unreachable and ran every finalist. All five measured naturalness
    checks must still be high, and the identity guards are unchanged.
    """
    if attempts < 3 or stale_attempts < 2 or headers.get("X-Retake-Realism") != "on":
        return False
    if (not max_peak_acceptable(headers, peak) or not is_identity_sufficient(headers)
            or not input_matched_identity_met(headers)):
        return False
    checks = naturalness_checks(headers)
    natural = naturalness_from_headers(headers)
    return (set(checks) == {"border", "tone", "grain", "detail", "light"}
            and min(checks.values()) >= 85 and natural is not None and natural >= 92)


# R45: identity at the person's own photo level. 14 Dec Max report: the best
# verified candidate (round 8) reached ArcFace 0.8956 against a photo level of
# 0.8925 (%100 relative) and the next 16 grid rounds (17 min) never beat it;
# the strict convergence rule above never fired because border (77) and
# reference appearance (0.66) were below its bars. Above the photo level the
# grid cannot add identity, and the remaining weak visual checks have their
# own stages (extra search, upper seam, realism), so the grid stops.
LEVEL_REACHED_MIN_ROUNDS = 8
LEVEL_REACHED_STALE_ROUNDS = 4
LEVEL_REACHED_NATURALNESS = 85.0
LEVEL_REACHED_MIN_CHECK = 70.0


def identity_level_reached(headers) -> bool:
    """The verified candidate looks like the person at least as much as the
    person's own photos look like their shared identity."""
    if not headers:
        return False
    score = verified_candidate_score(headers)
    level = photo_level_from_headers(headers)
    return score is not None and level is not None and score >= level and is_identity_sufficient(headers)


def level_reached_search_stop(headers, depth_name, completed, stale_rounds):
    """Stop a deep/max grid once identity is at the photo level, has not moved
    for four rounds and the candidate already looks natural."""
    if depth_name not in ("deep", "max") or completed < LEVEL_REACHED_MIN_ROUNDS:
        return False
    if stale_rounds < LEVEL_REACHED_STALE_ROUNDS or not identity_level_reached(headers):
        return False
    natural = naturalness_from_headers(headers)
    checks = naturalness_checks(headers)
    return (natural is not None and natural >= LEVEL_REACHED_NATURALNESS
            and set(checks) == {"border", "tone", "grain", "detail", "light"}
            and min(checks.values()) >= LEVEL_REACHED_MIN_CHECK)


def level_reached_realism_converged(headers, peak, attempts, stale_attempts):
    """Realism finalists stop helping once identity is at the photo level and
    the result is clearly natural; detail/appearance bars do not apply here."""
    if attempts < 3 or stale_attempts < 2 or headers.get("X-Retake-Realism") != "on":
        return False
    if not max_peak_acceptable(headers, peak) or not identity_level_reached(headers):
        return False
    checks = naturalness_checks(headers)
    natural = naturalness_from_headers(headers)
    return (set(checks) == {"border", "tone", "grain", "detail", "light"}
            and min(checks.values()) >= 75 and natural is not None and natural >= 92)


def extra_search_reason(headers, depth_name, *, visual_first=False, exclude=frozenset()):
    """Aspirations schedule work; they never override candidate acceptance.

    R34: ``exclude`` holds reasons whose extra searches already produced no
    measured gain in this job (ExtraSearchBudget); the next weak dimension
    is tried instead of repeating the same fruitless search.
    """
    if verified_candidate_score(headers) is None:
        return ""
    identity = "identity" if needs_extra_finalist(headers) and "identity" not in exclude else ""
    if depth_name not in ("deep", "max") or (identity and not visual_first):
        return identity
    # Treat missing evidence as unknown, not an artificial quality deficit.
    natural = naturalness_from_headers(headers)
    checks = naturalness_checks(headers)

    def weakest_open():
        ordered = sorted(checks.items(), key=lambda item: item[1])
        return next((name for name, value in ordered if value < 80 and name not in exclude), "")
    if natural is not None and natural < 85 and checks:
        weakest = weakest_open()
        if weakest:
            return weakest
    appearance = reference_appearance_from_headers(headers)
    if appearance is not None and appearance < .75 and "reference-appearance" not in exclude:
        return "reference-appearance"
    # A high aggregate can hide low grain. Preserve the established lower
    # face priority and use the measured weakest component for max mode.
    if depth_name == "max" and natural is not None and checks:
        # Any genuinely weak measured component can hide in a high aggregate.
        weakest = weakest_open()
        if weakest:
            return weakest
    return identity


class ExtraSearchBudget:
    """R34: stop repeating an extra-search reason that keeps yielding nothing.

    Production r32: six "reference-appearance" and four "identity" extra
    finalists in a row changed neither the winner nor the peak. After
    ``patience`` consecutive attempts without a measured gain a reason is
    exhausted for the rest of the job; any gain resets its count.
    """

    def __init__(self, patience: int = 2):
        self.patience = max(1, int(patience))
        self.stale: dict[str, int] = {}

    def record(self, reason: str, improved: bool) -> None:
        self.stale[reason] = 0 if improved else self.stale.get(reason, 0) + 1

    def exhausted(self) -> frozenset:
        return frozenset(reason for reason, count in self.stale.items() if count >= self.patience)


def visual_refinement_base(records, incumbent, peak, winner, reason):
    """Find a verified near-tie with a measured gain in the weak region."""
    if reason == "reference-appearance":
        metric, gain = reference_appearance_from_headers, .04
    else:
        metric, gain = lambda headers: naturalness_checks(headers).get(reason), 4
    baseline = metric(incumbent)
    if baseline is None:
        return None
    alternatives = []
    for (variation, _), headers in records:
        if variation == winner or not max_peak_acceptable(headers, peak):
            continue
        value = metric(headers)
        if value is not None and value >= baseline + gain:
            alternatives.append((value, verified_candidate_score(headers), variation))
    return max(alternatives)[2] if alternatives else None


def choose_extra_variations(round_scores, winner_round, count=ULTRA_EXTRA_FINALISTS, fallback=None):
    """Try a different verified variation, then a distinct geometry/weight.

    Only metadata is retained here; the next pass starts on the original.
    Prefer a verified alternative from another swapper-weight family.
    """
    if not 1 <= winner_round <= len(ULTRA_VARIATIONS):
        return []
    winner = ULTRA_VARIATIONS[winner_round - 1]
    families = (1.0,1.0,1.0,.95,1.0,1.0,.90,1.0,.95,.95,.95,.95,.95,.95,.95,.95,.90,.90,.95,.95,.90,.90,.90,.90)
    others = [(variation, score) for variation, score in round_scores.items()
              if variation in ULTRA_VARIATIONS and variation != winner
              and isinstance(score, (float, int)) and math.isfinite(score)]
    others.sort(key=lambda item: (families[item[0]] != families[winner], item[1]), reverse=True)
    choices = [variation for variation, _ in others[:count]]
    # If the time budget allowed only one original round, use one of the
    # different weight/geometry options that has not already been evaluated.
    # A learned schedule supplies the next most promising untried variants.
    untried = [v for v in (fallback or ()) if v in ULTRA_VARIATIONS] or [3, 6, 2, 10, 7]
    for variation in untried:
        if len(choices) >= count:
            break
        if variation != winner and variation not in choices and variation not in round_scores:
            choices.append(variation)
    return choices


def defer_flux_retry(outcome, diagnostics):
    """Reserve the next finalist for local search when diffusion shows no gain.

    Only measured lack of improvement triggers a deferral; missing data does
    not establish failure. This skips one editor retry, not the whole job.
    """
    if outcome not in ("identity-loss", "detail-gain-insufficient"):
        return False
    try:
        identity = float(diagnostics.get("X-Retake-FLUX-Identity-Delta", ""))
        detail = float(diagnostics.get("X-Retake-FLUX-Detail-Delta", ""))
    except (TypeError,ValueError):
        return False
    if not math.isfinite(identity) or not math.isfinite(detail):
        return False
    if outcome == "identity-loss":
        return identity < -.03 and detail <= 0
    raw_skin = diagnostics.get("X-Retake-FLUX-Skin-Gain", "")
    if raw_skin in ("", None):
        # The explicit insufficient-detail outcome plus two measured near-zero
        # deltas warrants a local attempt; missing skin is not a measured gain.
        # A pair of zero values may be an uninitialized report. Require
        # a nonzero measured detail delta before acting without skin evidence.
        return abs(identity) <= .001 and 0 < detail <= .001
    try:
        skin = float(raw_skin)
    except (TypeError,ValueError):
        return False
    return math.isfinite(skin) and identity <= .001 and detail <= .005 and skin <= .005


# --- Quality depth (v23) ---------------------------------------------------
# A bounded seven-minute search can only try a few of the 24 variants. When
# the person prefers the best photo over a quick one, the engine may search
# longer, refine the winner's continuous settings, and give more than one
# finalist the photographic realism pass. Gates and selection rules are the
# same at every depth; depth only buys more measured candidates.

@dataclass(frozen=True)
class UltraDepth:
    name: str
    search_seconds: float          # no new search round starts after this
    extra_finalists: int           # bounded second search when under target
    extra_start_seconds: float
    realism_finalists: int         # distinct candidates given the realism pass
    refinements: int               # compass-search steps around the winner
    refine_seconds: float          # no new refinement starts after this
    expected_minutes: tuple[int, int]
    client_timeout_seconds: int


ULTRA_DEPTHS: dict[str, UltraDepth] = {
    "standard": UltraDepth("standard", ULTRA_SEARCH_BUDGET_SECONDS, ULTRA_EXTRA_FINALISTS,
                           ULTRA_EXTRA_START_BUDGET_SECONDS, 1, 0, 0, (8, 15), 45 * 60),
    "deep": UltraDepth("deep", 1500, 3, 600, 2, 3, 600, (25, 40), 90 * 60),
    "max": UltraDepth("max", 3600, 6, 900, 6, 8, 1200, (60, 120), 180 * 60),
}
# Old browsers send no depth: they keep the seven-minute behaviour.
ULTRA_DEFAULT_DEPTH = "standard"


def ultra_depth(name: Any) -> UltraDepth:
    return ULTRA_DEPTHS.get(name) if isinstance(name, str) and name in ULTRA_DEPTHS else ULTRA_DEPTHS[ULTRA_DEFAULT_DEPTH]


def depth_summary() -> dict[str, dict[str, Any]]:
    """Health payload: what each depth will do on this engine."""
    return {
        name: {
            "search_seconds": int(depth.search_seconds),
            "extra_finalists": depth.extra_finalists,
            "realism_finalists": depth.realism_finalists,
            "refinements": depth.refinements,
            "expected_minutes": list(depth.expected_minutes),
            "client_timeout_seconds": depth.client_timeout_seconds,
        }
        for name, depth in ULTRA_DEPTHS.items()
    }


# Refinement: the 24 variants are a coarse grid. Around the winner, step the
# continuous settings (lower-face detail strength, head-fit strength) and
# keep a step only when the normal selection rules prefer it. The swapper
# weight is not changed, so the cached FaceFusion passes are reused and a
# refinement costs compositing and scoring, not new identity passes.
REFINE_DETAIL_STEP = 0.06
REFINE_HEAD_STEP = 0.30
REFINE_DETAIL_RANGE = (0.04, 0.40)
REFINE_HEAD_RANGE = (0.0, 1.50)
REFINE_DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))
REFINE_MIN_SCALE = 0.5


def _clamp(value: float, bounds: tuple[float, float]) -> float:
    return min(bounds[1], max(bounds[0], value))


def normalize_refinement(params: Any) -> tuple[float, float, float] | None:
    """A refinement is (swapper weight, detail strength, head-fit strength)."""
    if not isinstance(params, (tuple, list)) or len(params) != 3:
        return None
    values = []
    for value in params:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            return None
        values.append(float(value))
    weight, detail, head = values
    if not 0.5 <= weight <= 1.0:
        return None
    if not REFINE_DETAIL_RANGE[0] - 1e-9 <= detail <= REFINE_DETAIL_RANGE[1] + 1e-9:
        return None
    if not REFINE_HEAD_RANGE[0] - 1e-9 <= head <= REFINE_HEAD_RANGE[1] + 1e-9:
        return None
    return round(weight, 2), round(detail, 3), round(head, 3)


class RefinePlanner:
    """Compass search: keep a direction while it wins, halve the step when
    every neighbour has been measured. Pure bookkeeping, no image work."""

    def __init__(self, start: Any, tried: Any = (), budget: int = 0, *, diagonal: bool = False) -> None:
        best = normalize_refinement(start)
        if best is None:
            # Grid variants may sit outside the refinement box; clamp once.
            weight, detail, head = (float(value) for value in start)
            best = (round(weight, 2), round(_clamp(detail, REFINE_DETAIL_RANGE), 3),
                    round(_clamp(head, REFINE_HEAD_RANGE), 3))
        self.best = best
        self.tried = {best}
        for params in tried:
            try:
                weight, detail, head = (float(value) for value in params)
            except (TypeError, ValueError):
                continue
            self.tried.add((round(weight, 2), round(detail, 3), round(head, 3)))
        self.budget = max(0, int(budget))
        self.used = 0
        self.directions = REFINE_DIRECTIONS + (((1, 1), (-1, -1), (1, -1), (-1, 1)) if diagonal else ())
        self.direction = 0
        self.scale = 1.0
        self._pending: tuple[tuple[float, float, float], int] | None = None

    def _step(self, index: int) -> tuple[float, float, float]:
        weight, detail, head = self.best
        d_sign, h_sign = self.directions[index]
        return (
            weight,
            round(_clamp(detail + d_sign * REFINE_DETAIL_STEP * self.scale, REFINE_DETAIL_RANGE), 3),
            round(_clamp(head + h_sign * REFINE_HEAD_STEP * self.scale, REFINE_HEAD_RANGE), 3),
        )

    def next(self) -> tuple[float, float, float] | None:
        if self.used >= self.budget:
            return None
        while self.scale >= REFINE_MIN_SCALE:
            for offset in range(len(self.directions)):
                index = (self.direction + offset) % len(self.directions)
                candidate = self._step(index)
                if candidate not in self.tried:
                    self.tried.add(candidate)
                    self.used += 1
                    self._pending = (candidate, index)
                    return candidate
            self.scale /= 2
        return None

    def feedback(self, params: Any, improved: bool) -> None:
        if self._pending is None or normalize_refinement(params) != self._pending[0]:
            return
        candidate, index = self._pending
        self._pending = None
        if improved:
            self.best = candidate
            self.direction = index  # momentum: try further the same way
        else:
            self.direction = (index + 1) % len(self.directions)


def with_refinement(parsed: tuple, variation: int, params: Any = None,
                    realism_seed: int | None = None) -> tuple:
    """A variant request with optional refined settings and realism seed.

    Only the engine sets these keys: client metadata is validated into a
    whitelist, so a browser cannot inject either of them.
    """
    request = with_variation(parsed, variation)
    if params is not None:
        normalized = normalize_refinement(params)
        if normalized is None:
            raise ValueError("Ultra ince ayar değeri geçersiz.")
        request[6]["variationParams"] = normalized
    if realism_seed is not None:
        if isinstance(realism_seed, bool) or not isinstance(realism_seed, int) or not 0 <= realism_seed < 2 ** 31:
            raise ValueError("Gerçekçilik tohumu geçersiz.")
        request[6]["realismSeedBase"] = realism_seed
    return request


REALISM_SEED_BASE = 7
REALISM_SEED_STRIDE = 100
# R154: an explicit re-run of the same photo and settings. The first real GPU
# runs (21 Dec) gave byte-identical results five times: every model step is
# deterministic, so the same inputs repeat the same 44-minute job. A re-run
# moves every realism finalist to new diffusion seeds; plans and gates stay.
RERUN_SEED_STRIDE = 10_000
MAX_RERUN_ATTEMPT = 999


def realism_finalist_seed(position: int, rerun: int = 0) -> int | None:
    """Diffusion seed base of a realism finalist; None keeps the worker default.

    ``rerun`` 0 is the first run and gives exactly the old seeds (None for the
    first finalist, base + stride × position for the others).
    """
    position = max(0, int(position))
    if isinstance(rerun, bool) or not isinstance(rerun, int) or not 0 < rerun <= MAX_RERUN_ATTEMPT:
        return None if position == 0 else REALISM_SEED_BASE + REALISM_SEED_STRIDE * position
    return REALISM_SEED_BASE + RERUN_SEED_STRIDE * rerun + REALISM_SEED_STRIDE * position


# The realism worker accepts at most two seeds per identical input
# (reserve_realism_input); a third finalist on that input is skipped.
REALISM_SEEDS_PER_INPUT = 2


def finalist_specs(records: list, best_spec: tuple, peak_identity: float, count: int, *, protect_peak=False) -> list[tuple]:
    """The winner first, then the next distinct candidates the normal rules
    prefer, for the realism pass. A spec is (variation, params or None).

    R33: several grid variants can produce the identical realism input (a
    small face often does). Such a spec would only be skipped as
    "duplicate-input", so its slot goes to the next preferred candidate.
    """
    if count <= 0:
        return []
    ordered = _preferred_finalists(records, best_spec, peak_identity, len(records) + 1, protect_peak)
    labels = {}
    for spec, headers in records:
        label = str((headers or {}).get("X-Retake-Realism-Input", "") or "")
        if label:
            labels.setdefault(spec, label)
    used: dict[str, int] = {}
    specs = []
    for spec in ordered:
        label = labels.get(spec, "")
        if label and spec != best_spec and used.get(label, 0) >= REALISM_SEEDS_PER_INPUT:
            continue
        if label:
            used[label] = used.get(label, 0) + 1
        specs.append(spec)
        if len(specs) >= count:
            break
    return specs


def _preferred_finalists(records: list, best_spec: tuple, peak_identity: float, count: int, protect_peak: bool) -> list[tuple]:
    specs = [best_spec]
    remaining = [
        (spec, headers) for spec, headers in records
        if spec != best_spec and verified_candidate_score(headers) is not None
        # Exploration is not delivery: Max may invest in a verified candidate
        # within the peak guard even if it is just outside the final tie band.
        # The ordinary final acceptance and identity guards remain unchanged.
        and (max_peak_acceptable(headers, peak_identity) if protect_peak
             else identity_acceptable(headers, peak_identity))
    ]
    # Ensure maximum mode actually invests realism in the strongest verified
    # identity, not only in the aesthetics-first incumbent.
    if protect_peak and remaining and len(specs) < count:
        peak_spec, _ = max(remaining, key=lambda row: verified_candidate_score(row[1]))
        specs.append(peak_spec)
        remaining = [row for row in remaining if row[0] != peak_spec]
    # Spend a limited expensive realism pass on a genuinely distinct
    # regional/fine-detail peak as well as the default identity winner.
    # An already sufficient winner cannot be replaced by a sublevel spec.
    incumbent = next((headers for spec,headers in records if spec == best_spec), {})
    if is_identity_sufficient(incumbent):
        remaining = [(spec,h) for spec,h in remaining if is_identity_sufficient(h)]
    measures = [(reference_appearance_from_headers, .075),
                (fine_quality_from_headers, .075),
                (naturalness_from_headers, 5.0)]
    if protect_peak:
        checks = naturalness_checks(incumbent)
        if checks:
            weakest = min(checks, key=checks.get)
            if checks[weakest] < 80:
                # Reserve one expensive pass for the actually weak dimension
                # before spending all slots on similar high-identity outputs.
                measures.insert(0, (lambda h: naturalness_checks(h).get(weakest), 4.0))
    for measure, minimum_gain in measures:
        if len(specs) >= count or not remaining:
            break
        baseline = measure(incumbent)
        if baseline is None:
            continue
        measured = [(measure(h),spec) for spec,h in remaining if measure(h) is not None]
        if measured:
            value,spec = max(measured,key=lambda row:row[0])
            if value > baseline + minimum_gain:
                specs.append(spec)
                remaining = [item for item in remaining if item[0]!=spec]
    while remaining and len(specs) < count:
        chosen_index = 0
        for index in range(1, len(remaining)):
            if prefer_ultra_candidate(remaining[index][1], remaining[chosen_index][1]):
                chosen_index = index
        spec, _ = remaining.pop(chosen_index)
        if spec not in specs:
            specs.append(spec)
        remaining = [item for item in remaining if item[0] != spec]
    return specs


# --- Job diagnostics (v26) -------------------------------------------------
# One header that says where the time went, so a long job can be tuned from
# a copied report instead of a console log. Format (seconds, rounded):
#   search=19x72;refine=4x31;realism=2x210;extra=1x65;judge=40;hold=0;total=2210
TIMING_PHASES = ("search", "refine", "realism", "extra")


def format_ultra_timing(phases: dict[str, list[float]], judge_seconds: float,
                        hold_seconds: float, total_seconds: float) -> str:
    parts = []
    for name in TIMING_PHASES:
        durations = [value for value in phases.get(name, []) if math.isfinite(value) and value >= 0]
        if durations or name == "search":
            mean = sum(durations) / len(durations) if durations else 0.0
            parts.append(f"{name}={len(durations)}x{round(mean)}")
    for name, value in (("judge", judge_seconds), ("hold", hold_seconds), ("total", total_seconds)):
        parts.append(f"{name}={round(max(0.0, value)) if math.isfinite(value) else 0}")
    return ";".join(parts)


# Finest features in selection: once identity is equal (or sufficient), the
# candidate whose eyes, brows and lips are measurably closer to the photo's
# own detail is the more natural one. Box-region detail stays the next rule.
ULTRA_FINE_GAIN = 0.03


def fine_quality_from_headers(headers: dict[str, str]) -> float | None:
    try:
        value = float(headers.get("X-Retake-Fine-Quality", ""))
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and 0.0 <= value <= 1.0 else None


def fine_preference(candidate: dict[str, str], best: dict[str, str]) -> bool | None:
    """True/False when the finest features clearly differ, else None."""
    new, old = fine_quality_from_headers(candidate), fine_quality_from_headers(best)
    if new is None or old is None or abs(new - old) <= ULTRA_FINE_GAIN:
        return None
    return new > old


def reference_appearance_from_headers(headers):
    try:
        value = float(headers.get("X-Retake-Reference-Appearance", ""))
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and 0 <= value <= 1 else None


def reference_appearance_preference(candidate, best):
    """Measured lower-face contrast/texture fit, not another identity score."""
    new = reference_appearance_from_headers(candidate)
    old = reference_appearance_from_headers(best)
    if new is None or old is None or abs(new-old) <= .075:
        return None
    return new > old


def finishing_identity_floor(anchor, reference_level):
    """One loss allowance for the whole finishing pipeline."""
    level=sufficiency_from_level(reference_level)
    return max(anchor-.004,level) if level is not None and anchor>=level else anchor-.004


def advance_finishing_floor(previous, accepted, reference_level, original=None):
    """An accepted improvement raises the shared floor; no stage can lower it.

    Preserve an attained original-photo baseline using the existing near-tie
    band, without requiring an unachievable original score from every input.
    """
    floor=finishing_identity_floor(accepted,reference_level)
    if original is not None and math.isfinite(original) and -1<=original<=1:
        threshold=original-ULTRA_REALISM_TIE_LOSS
        if accepted>=threshold-1e-9:
            floor=max(floor,threshold)
    return floor if previous is None else max(previous,floor)


def plan_extra_spec(round_scores, winner_spec, grid, records, attempted, editor_attempted,
                    schedule, local_only, has_editor, local_attempted=None, *, preferred_base=None):
    """Choose genuinely new work; distinguish an editor pass from a local pass.

    First spend local-only time on an unseen grid or refinement. An editor
    can improve a measured candidate, but do not rerun the same spec with
    the same editor. All resulting pixels must pass the ordinary gates.
    """
    winner,params=winner_spec
    local_attempted=set(local_attempted or ())
    if not local_only and has_editor:
        order=choose_extra_variations(round_scores, winner+1, count=len(ULTRA_VARIATIONS), fallback=schedule)
        for variation in order:
            spec=(variation,None)
            # A previously failed local grid does not become a promising
            # editor candidate just because it has no verified score.
            if (spec not in editor_attempted and spec not in attempted
                    and (spec not in local_attempted or variation in round_scores)):
                return spec,False
    # Keep attempted and verified work separate: failures must not recycle
    # the same deterministic local settings in a later phase.
    for variation in schedule:
        spec=(variation,None)
        if variation not in round_scores and spec not in attempted and spec not in local_attempted:
            return spec,True
    # Exhaust the winner's neighbourhood first, then explore a different
    # verified model/geometry base rather than stopping prematurely.
    bases=[winner]+sorted((v for v in round_scores if v!=winner),
                          key=lambda v: round_scores[v], reverse=True)
    if preferred_base in bases and preferred_base != winner:
        bases.remove(preferred_base)
        bases.insert(0, preferred_base)
    for base in bases:
        seen=[grid[v] if p is None else p for (v,p),_ in records if v==base]
        seen.extend(grid[v] if p is None else p for v,p in attempted | local_attempted if v==base)
        anchor=(params or grid[base]) if base==winner else grid[base]
        planner=RefinePlanner(anchor,tried=seen,budget=1)
        next_params=planner.next()
        if next_params is not None:
            return (base,next_params),True
    return None


# Large, independently measured losses should not be traded for an aesthetic
# vote. These are engineering guard bands, not calibrated identity scores.
JURY_MAX_QUALITY_LOSS = .12
JURY_MAX_RIM_INCREASE = .06

def finishing_visual_guard(before, after):
    """Optional finishing may improve one feature but not sacrifice another.

    Compare only valid measured evidence; an established measurement must
    remain available. No-op and identity gates are separate mandatory checks.
    """
    def valid(value):
        return (isinstance(value, (int, float)) and not isinstance(value, bool)
                and math.isfinite(value) and 0 <= value <= 100)
    before, after = before or {}, after or {}
    old, new = before.get("score"), after.get("score")
    if valid(old) and (not valid(new) or new < old - 4):
        return False, "naturalness"
    old_checks, new_checks = before.get("checks") or {}, after.get("checks") or {}
    for key, tolerance in (("border", 6), ("grain", 8), ("detail", 8), ("tone", 8), ("light", 8)):
        old, new = old_checks.get(key), new_checks.get(key)
        if valid(old) and (not valid(new) or new < old - tolerance):
            return False, key
    return True, "passed"


def judge_quality_guard(candidate, incumbent):
    """Check local measurements before allowing an advisory jury switch.

    A missing optional metric is not evidence of an improvement. Old engine
    reports without those fields remain compatible; compare measured pairs.
    """
    # A soft original has nothing to compare: not a detail failure.
    if candidate.get("X-Retake-Detail-Gate") not in ("passed", "soft-original"):
        return False, "detail-gate"
    a,b=score_from_headers(candidate),score_from_headers(incumbent)
    if a is None or b is None:
        return False,"identity-unmeasured"
    if original_identity_priority(candidate, incumbent) is False:
        return False,"original-identity-floor"
    if is_identity_sufficient(incumbent):
        threshold=identity_sufficiency(incumbent)
        if a < threshold:
            return False,"identity-floor"
    else:
        if a < b-JURY_IDENTITY_BAND-1e-9:
            return False,"identity-loss"
    # The local winner can be sufficiently sharp overall while only one
    # region is poor. Require no large drop in measured quality dimensions.
    for name,measure in (("fine-detail",fine_quality_from_headers),
                         ("reference-appearance",reference_appearance_from_headers),
                         ("photo-detail",detail_from_headers)):
        new,old=measure(candidate),measure(incumbent)
        if old is not None and new is None:
            return False,name+"-unmeasured"
        if new is not None and old is not None and new < old-JURY_MAX_QUALITY_LOSS:
            return False,name
    # The jury may not switch to a photo Retake measures as clearly more edited.
    new_nat, old_nat = naturalness_from_headers(candidate), naturalness_from_headers(incumbent)
    if old_nat is not None and new_nat is None:
        return False, "naturalness-unmeasured"
    if new_nat is not None and old_nat is not None and new_nat < old_nat - ULTRA_NATURALNESS_GAIN:
        return False, "naturalness"
    # The weighted aggregate can hide an obvious seam or a lighting failure.
    # Require measured dimensions to remain available and reject major
    # regressions even when gains elsewhere preserve the aggregate.
    old_checks, new_checks = naturalness_checks(incumbent), naturalness_checks(candidate)
    for name, old_value in old_checks.items():
        new_value = new_checks.get(name)
        if new_value is None:
            return False, "naturalness-"+name+"-unmeasured"
        if old_value-new_value > (10 if name == "border" else 15):
            return False, "naturalness-"+name
    new_rim,old_rim=rim_from_headers(candidate),rim_from_headers(incumbent)
    if old_rim is not None and new_rim is None:
        return False,"rim-unmeasured"
    if new_rim is not None and old_rim is not None and new_rim > old_rim+JURY_MAX_RIM_INCREASE:
        return False,"rim"
    # Compare individual native detail ratios as distance from the source's
    # texture, not as a reward for maximum sharpening.
    for key, parser in (("X-Retake-Detail-Regions",regional_quality_values),
                        ("X-Retake-Fine-Detail",fine_region_quality_values)):
        previous=parser(incumbent.get(key,""))
        proposed=parser(candidate.get(key,""))
        for region,old in previous.items():
            new=proposed.get(region)
            if new is None or new < old-.15:
                return False,"region-"+region
    return True,"passed"


def _ratio_quality(value):
    try:
        ratio=float(value)
    except (TypeError,ValueError):
        return None
    if not math.isfinite(ratio) or not .001<=ratio<=1000:
        return None
    return math.exp(-.72*abs(math.log(ratio)))


def regional_quality_values(header):
    allowed={"eyes","nose","mouth","lower_face"}
    values={}
    for part in str(header or "").split(","):
        name,sep,ratio=part.partition(":")
        if sep and name in allowed:
            quality=_ratio_quality(ratio)
            if quality is not None:
                values[name]=quality
    return values


def fine_region_quality_values(header):
    # Engine reports before>after, with rejected finishing proposals reset
    # to the actually delivered ratio.
    allowed={"eye_r","eye_l","brow_r","brow_l","lips","nose_tip","mouth_inner"}
    values={}
    for part in str(header or "").split(","):
        name,sep,pair=part.partition(":")
        _,arrow,after=pair.partition(">")
        if sep and arrow and name in allowed:
            quality=_ratio_quality(after)
            if quality is not None:
                values[name]=quality
    return values
