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
