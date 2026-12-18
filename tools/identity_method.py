"""R124: anatomy before identity score, and which identity method won.

The Ultra selector is identity-first with bounded tie-breaks. R106 measures,
per candidate, anatomy defects (lowered eyelids, a moved or diverging gaze, a
lost mouth opening) but only reports them. Two things here:

* ``with_anatomy_first`` (opt-in, ``RETAKE_ANATOMY_FIRST=1``, default off)
  wraps the selector: a candidate that adds an anatomy defect never replaces
  one without it, however high its ArcFace; a candidate with fewer anatomy
  defects replaces one with more when its identity is within the R106 band.
  Only anatomy measured on both candidates counts: a missing measurement is
  never treated as clean. Every candidate has already passed the identity
  gates, so identity stays bounded. Anything else goes to the old rule.
* ``identity_method_header`` (report only): per identity swap model, how many
  verified candidates it made, its best identity and how many of them were
  anatomy-clean, and which model an anatomy-first choice would favour. Used
  to learn per photo type which method suits it; nothing changes.

ArcFace cosine is a similarity, not a percentage or a proof of identity.
"""
from __future__ import annotations

import os
import re
from typing import Any, Callable, Iterable

try:
    from .quality_objectives import IDENTITY_BAND, objectives
except ImportError:  # pragma: no cover - the engine runs tools/ as a script directory
    from quality_objectives import IDENTITY_BAND, objectives

# R106 veto → the objective it is measured on. Appearance vetoes (lip/beard
# tone, tone drift, weak regions) belong to the finishing steps, not here.
ANATOMY_VETOES = {"eyes-lowered": "eyes", "gaze-shifted": "gaze", "gaze-diverged": "gaze",
                  "mouth-opening": "mouth"}
_MODEL = re.compile(r"[a-z0-9_]{1,32}")


def anatomy_first_enabled(env=None) -> bool:
    env = os.environ if env is None else env
    return env.get("RETAKE_ANATOMY_FIRST") == "1"


def _anatomy(headers: dict[str, str] | None) -> tuple[dict[str, float], set[str]]:
    values, vetoes = objectives(headers or {})
    return values, {veto for veto in vetoes if veto in ANATOMY_VETOES}


def anatomy_preference(candidate: dict[str, str] | None, best: dict[str, str] | None) -> bool | None:
    """True/False when anatomy decides between two verified candidates, else None."""
    new_values, new_vetoes = _anatomy(candidate)
    old_values, old_vetoes = _anatomy(best)
    if "identity" not in new_values or "identity" not in old_values:
        return None
    shared = {key for key in set(ANATOMY_VETOES.values()) if key in new_values and key in old_values}
    if not shared:
        return None
    new_count = sum(1 for veto in new_vetoes if ANATOMY_VETOES[veto] in shared)
    old_count = sum(1 for veto in old_vetoes if ANATOMY_VETOES[veto] in shared)
    if new_count > old_count:
        return False
    if new_count < old_count and new_values["identity"] >= old_values["identity"] - IDENTITY_BAND:
        return True
    return None


class AnatomyFirst:
    """Selector wrapper; counts the decisions anatomy changed (for the report)."""

    def __init__(self, prefer: Callable[[dict[str, str], dict[str, str] | None], bool]):
        self.prefer = prefer
        self.overrides = 0
        self.kept_clean = 0

    def __call__(self, candidate: dict[str, str], best: dict[str, str] | None) -> bool:
        base = self.prefer(candidate, best)
        if best is None:
            return base
        try:
            decided = anatomy_preference(candidate, best)
        except Exception:
            decided = None
        if decided is None or decided == base:
            return base
        if decided:
            self.overrides += 1
        else:
            self.kept_clean += 1
        return decided

    def header(self) -> str:
        return f"v1;on;switched={self.overrides};kept_clean={self.kept_clean}"


def with_anatomy_first(prefer, enabled: bool | None = None):
    """The selector to use: wrapped when the flag is on, unchanged otherwise."""
    on = anatomy_first_enabled() if enabled is None else enabled
    return AnatomyFirst(prefer) if on else prefer


def anatomy_first_header(selector: Any) -> str:
    """X-Retake-Anatomy-First value."""
    return selector.header() if isinstance(selector, AnatomyFirst) else "off"


def identity_method_header(records: Iterable[tuple[Any, dict[str, str]]], winner_headers: dict[str, str] | None) -> str:
    """Report-only X-Retake-Identity-Method: per swap model ``n/best/clean`` and the anatomy-first pick."""
    models: dict[str, list[tuple[float, bool]]] = {}
    for _spec, headers in records or ():
        model = str((headers or {}).get("X-Retake-Identity-Model") or "")
        if not _MODEL.fullmatch(model):
            continue
        values, vetoes = _anatomy(headers)
        if "identity" not in values or not any(key in values for key in ("eyes", "gaze", "mouth")):
            measured = "identity" in values
            if measured:
                models.setdefault(model, []).append((values["identity"], False))
            continue
        models.setdefault(model, []).append((values["identity"], not vetoes))
    if not models:
        return "v1;status=unmeasured"
    winner = str((winner_headers or {}).get("X-Retake-Identity-Model") or "")
    parts = ["v1", f"winner={winner if _MODEL.fullmatch(winner) else 'unknown'}"]
    clean_best: dict[str, float] = {}
    for model in sorted(models)[:4]:
        rows = models[model]
        clean = [identity for identity, ok in rows if ok]
        parts.append(f"{model}={len(rows)}/{max(i for i, _ in rows):.3f}/{len(clean)}")
        if clean:
            clean_best[model] = max(clean)
    would = max(clean_best, key=lambda m: (clean_best[m], m)) if clean_best else "none"
    parts.append(f"anatomy_first_would={would}")
    return ";".join(parts)
