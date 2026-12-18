"""R113: the finishing chain as a self-correction loop, in shadow (report only).

The engine already corrects some defects with bounded regional steps (eyes,
mouth, skin tone, grain, native texture): each proposes a candidate, measures
it, keeps it only with a verified gain and the identity floor, and otherwise
keeps the previous image. It runs once, in a fixed order, and each step has
its own trigger. Newer measurements (R97 eye height, R98 mouth, R100 tone,
R107 gaze, R108 lips, R109 beard) can still see a defect after the chain.

This module joins the two: for every defect still measured on the delivered
result (the R106 vetoes) it names the repair step that exists, what that step
did, and whether one more bounded pass of that step would be planned. Nothing
is repaired here; the plan is a shadow until laboratory evidence and the
user's A/B review allow it to run. There is at most one extra pass, so the
loop cannot run forever.
"""
from __future__ import annotations

from typing import Any

try:
    from .quality_objectives import objectives
except ImportError:  # run as a script beside the server
    from quality_objectives import objectives

MAX_EXTRA_PASSES = 1

# defect (R106 veto) -> (repair step, header carrying the step's status)
STEPS = {
    "eyes-lowered": ("eyes", "x-retake-eye-opening"),
    "mouth-opening": ("mouth", "x-retake-mouth-preservation"),
    "tone-drift": ("tone", "x-retake-skin-tone"),
    "region-tone": ("tone", "x-retake-skin-tone"),
    "gaze-shifted": ("gaze", "x-retake-gaze-repair"),
    "lips-pale": ("lips", "x-retake-lip-repair"),
    "lips-flushed": ("lips", "x-retake-lip-repair"),
    "lips-lighter": ("lips", "x-retake-lip-repair"),
    "lips-darker": ("lips", "x-retake-lip-repair"),
    "teeth-brighter": ("lips", "x-retake-lip-repair"),
    "teeth-duller": ("lips", "x-retake-lip-repair"),
    "beard-lighter": ("beard", "x-retake-beard-repair"),
    "region-grain": ("grain", "x-retake-grain-match"),
    "region-detail": ("texture", "x-retake-native-skin"),
}

APPLIED = {"applied", "kept-texture"}
REJECTED = {"identity-rejected", "gain-insufficient", "visual-rejected", "detail-rejected", "error",
            "texture-lost", "flat-risk", "scene-skip"}
NOT_TRIED = {"not-attempted", "off", ""}
NO_DEFECT_SEEN = {"matched", "not-needed", "closed", "closed-in-photo"}
CANNOT_MEASURE = {"no-mesh", "too-small", "alignment-uncertain", "matte-uncertain", "unmeasured",
                  "no-profile", "no-hair"}


def outcome(status: Any) -> str:
    """What the repair step did, from its own status header."""
    text = str(status or "").strip().lower()
    if text in APPLIED:
        return "repaired-still-flagged"
    if text in REJECTED:
        return "tried-rejected"
    if text in NOT_TRIED:
        return "not-tried"
    if text in NO_DEFECT_SEEN:
        return "trigger-missed"
    if text in CANNOT_MEASURE:
        return "cannot-measure"
    return "unknown"


def plan(headers: dict[str, Any]) -> dict[str, Any]:
    """Defects left on this result and the shadow repair plan."""
    h = {str(k).lower(): v for k, v in (headers or {}).items()}
    _values, vetoes = objectives(h)
    rows = []
    retry = []
    for defect in dict.fromkeys(vetoes):
        step = STEPS.get(defect)
        if step is None:
            rows.append((defect, "none", "no-method"))
            continue
        name, header = step
        result = outcome(h.get(header))
        rows.append((defect, name, result))
        # Only a step that never looked at this defect gets another pass;
        # a rejected repair already failed its own verification.
        if result in ("not-tried", "trigger-missed") and name not in retry:
            retry.append(name)
    return {"defects": rows, "would_retry": retry[:MAX_EXTRA_PASSES]}


def correction_header(headers: dict[str, Any]) -> str:
    """X-Retake-Self-Correction, e.g.
    v1;mode=shadow;defects=2;eyes-lowered=eyes:trigger-missed;gaze-shifted=none:no-method;would_retry=eyes;max_passes=1
    """
    row = plan(headers)
    if not row["defects"]:
        return "v1;mode=shadow;defects=0"
    parts = ["mode=shadow", f"defects={len(row['defects'])}"]
    parts += [f"{defect}={step}:{result}" for defect, step, result in row["defects"]]
    parts.append("would_retry=" + (",".join(row["would_retry"]) or "none"))
    parts.append(f"max_passes={MAX_EXTRA_PASSES}")
    return "v1;" + ";".join(parts)


# R119: the executor (opt-in). Of the planned extra passes only the two steps
# whose own trigger has a measured alternative can run: the eye step with the
# R97 opening-height trigger, and the mouth step with the R98 alignment. Both
# use the same candidate tournament, detail/visual gates and identity floor as
# the first pass; a rejected proposal leaves the image untouched.
EXECUTABLE = ("eyes", "mouth")
EXECUTOR_FLAG = "RETAKE_SELF_CORRECTION"


def executor_enabled(environ=None) -> bool:
    import os
    return (environ if environ is not None else os.environ).get(EXECUTOR_FLAG) == "1"


def executable_retry(headers: dict[str, Any]) -> list[str]:
    """The planned extra pass, if it is one the executor can run (at most one)."""
    steps = [name for _defect, name, result in plan(headers)["defects"]
             if name in EXECUTABLE and result in ("not-tried", "trigger-missed")]
    return list(dict.fromkeys(steps))[:MAX_EXTRA_PASSES]


def run_header(step: str | None, result: str) -> str:
    """X-Retake-Self-Correction-Run: off, v1;step=none, or v1;step=eyes;result=applied."""
    if step is None:
        return "v1;step=none"
    return f"v1;step={step};result={result}"


# R129: self-correction per region, still opt-in. Three additions to R119:
#
# 1. Per region: with RETAKE_SELF_CORRECTION_REGIONS=1 each executable region
#    (eyes, mouth) may get its own single extra pass, instead of one pass for
#    the whole face. Never more than one pass per region, so the loop is
#    bounded by the number of regions (2) and cannot repeat.
# 2. Cross-region guard: a winning proposal is applied only if the
#    neighbouring measurement did not get worse by more than that step's own
#    meaningful gain (eye pass -> gaze shift, mouth pass -> lip/teeth tone).
#    Otherwise the region keeps its previous pixels ("side-regressed-…").
#    Unmeasurable neighbours do not block, and are reported as such.
# 3. Time budget: passes stop starting once the extra-pass time exceeds
#    RETAKE_SELF_CORRECTION_BUDGET_S (default 30 s, 5–120). A started pass is
#    never cut mid-way; the skipped region says "budget-skipped".
REGIONS_FLAG = "RETAKE_SELF_CORRECTION_REGIONS"
BUDGET_FLAG = "RETAKE_SELF_CORRECTION_BUDGET_S"
DEFAULT_BUDGET_S = 30.0
BUDGET_RANGE = (5.0, 120.0)
MAX_PASSES_PER_REGION = 1
# region -> neighbouring measurement it must not worsen
SIDE_CHECK = {"eyes": "gaze", "mouth": "lips"}


def regions_enabled(environ=None) -> bool:
    import os
    return (environ if environ is not None else os.environ).get(REGIONS_FLAG) == "1"


def budget_seconds(environ=None) -> float:
    import os
    raw = (environ if environ is not None else os.environ).get(BUDGET_FLAG, "")
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return DEFAULT_BUDGET_S
    if value != value:  # NaN
        return DEFAULT_BUDGET_S
    return min(BUDGET_RANGE[1], max(BUDGET_RANGE[0], value))


def executable_retries(headers: dict[str, Any], per_region: bool) -> list[str]:
    """Extra passes to run: one per region with per_region, else R119's single pass."""
    steps = [name for _defect, name, result in plan(headers)["defects"]
             if name in EXECUTABLE and result in ("not-tried", "trigger-missed")]
    steps = list(dict.fromkeys(steps))
    return steps[:len(EXECUTABLE) * MAX_PASSES_PER_REGION] if per_region else steps[:MAX_EXTRA_PASSES]


def side_regressed(before: float | None, after: float | None, tolerance: float) -> bool | None:
    """True when the neighbour got worse by more than `tolerance`; None if unmeasured.

    Both measurements are deviations from the photo (lower is better)."""
    if before is None or after is None:
        return None
    return (after - before) > tolerance


def regions_run_header(results: list[tuple[str, str]], ms: int, budget: float) -> str:
    """X-Retake-Self-Correction-Run for R129, e.g.
    v1;eyes=applied;mouth=side-regressed-lips;ms=812;budget=30
    """
    if not results:
        return "v1;step=none"
    parts = [f"{step}={result}" for step, result in results]
    parts += [f"ms={max(0, int(ms))}", f"budget={int(round(budget))}"]
    return "v1;" + ";".join(parts)
