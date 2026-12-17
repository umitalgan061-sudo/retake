"""R102: adaptive round budget for the Ultra search (shadow by default).

The 17 Dec snow-photo Max job verified 24 grid rounds; the peak identity
stopped rising at round 8 and the next 16 rounds (about 19 minutes) added
nothing. The R73 shadow header saw the plateau, and the R85 experimental stop
only runs with adaptive recovery and without the NVIDIA jury.

This module keeps a per-round trace (seconds, identity of the round, identity
and naturalness of the kept best) and decides, from that trace alone, the
round at which a multi-objective plateau rule would have stopped. A round is a
*meaningful gain* when any of these holds:

* the raw verified identity peak rises by at least ``ID_GAIN``;
* the kept best rises by at least ``ID_GAIN`` in identity;
* the kept best gains at least ``NAT_GAIN`` naturalness points while its
  identity stays within ``ID_TOLERANCE`` of the previous best.

The rule stops only after ``min_rounds`` verified rounds, only when the last
``patience`` verified rounds brought no meaningful gain, and only when a
verified best exists (the search never ends without a usable result). The
header compares the would-stop point with what the full search delivered, so
each real job measures what stopping would have saved and what it would have
lost. Nothing here launches a model or changes a decision; the engine breaks
the loop on it only with ``RETAKE_ADAPTIVE_ROUNDS=1``.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Sequence

ID_GAIN = 0.005
NAT_GAIN = 3.0
ID_TOLERANCE = 0.003
# depth -> (minimum verified rounds, patience in verified rounds)
POLICY = {"deep": (6, 4), "max": (8, 6)}
MAX_TRACE = 64


@dataclass(frozen=True)
class Round:
    variation: int
    seconds: float
    identity: float | None          # this round's verified identity; None = unverified
    best_identity: float | None     # kept best after this round
    best_naturalness: float | None
    peak: float | None              # raw verified peak after this round


def _finite(value, low=-1.0, high=100.0):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and low <= value <= high


def meaningful_gain(previous: Round | None, current: Round) -> bool:
    if current.identity is None:
        return False
    if previous is None:
        return True
    if _finite(current.peak) and (not _finite(previous.peak) or current.peak >= previous.peak + ID_GAIN):
        return True
    if not _finite(current.best_identity):
        return False
    if not _finite(previous.best_identity) or current.best_identity >= previous.best_identity + ID_GAIN:
        return True
    return (_finite(current.best_naturalness) and _finite(previous.best_naturalness)
            and current.best_naturalness >= previous.best_naturalness + NAT_GAIN
            and current.best_identity >= previous.best_identity - ID_TOLERANCE)


def stop_index(trace: Sequence[Round], depth_name: str) -> int | None:
    """Chronological index (0-based, into ``trace``) after which the rule stops."""
    policy = POLICY.get(depth_name)
    if policy is None:
        return None
    min_rounds, patience = policy
    verified, since_gain, last_verified = 0, 0, None
    for index, current in enumerate(trace):
        if current.identity is None:
            continue
        verified += 1
        since_gain = 0 if meaningful_gain(last_verified, current) else since_gain + 1
        last_verified = current
        if verified >= min_rounds and since_gain >= patience and _finite(current.best_identity):
            return index
    return None


def should_stop(trace: Sequence[Round], depth_name: str) -> bool:
    """True when the rule fires on the last round of ``trace``."""
    return bool(trace) and stop_index(trace, depth_name) == len(trace) - 1


def _fmt(value, digits=4):
    return f"{value:.{digits}f}" if _finite(value) else "x"


def trace_header(trace: Iterable[Round]) -> str:
    """``v1;<variation>:<seconds>:<identity>:<best>:<naturalness>|…`` (x = unmeasured)."""
    parts = [f"{r.variation}:{max(0.0, r.seconds):.0f}:{_fmt(r.identity)}:{_fmt(r.best_identity)}:{_fmt(r.best_naturalness, 0)}"
             for r in list(trace)[:MAX_TRACE]]
    return "v1;" + "|".join(parts) if parts else "v1;status=empty"


def parse_trace(value: str) -> list[Round]:
    """Inverse of ``trace_header`` for offline simulation; malformed rounds are skipped."""
    text = str(value or "").strip()
    if not text.startswith("v1;") or text.startswith("v1;status"):
        return []
    rounds: list[Round] = []
    peak = None

    def number(raw, low, high):
        if raw == "x":
            return None
        try:
            parsed = float(raw)
        except ValueError:
            return None
        return parsed if _finite(parsed, low, high) else None
    for item in text[3:].split("|")[:MAX_TRACE]:
        fields = item.split(":")
        if len(fields) != 5 or not fields[0].isdigit():
            continue
        seconds = number(fields[1], 0, 86400)
        identity = number(fields[2], -1, 1)
        if identity is not None:
            peak = identity if peak is None else max(peak, identity)
        rounds.append(Round(int(fields[0]), seconds or 0.0, identity, number(fields[3], -1, 1),
                            number(fields[4], 0, 100), peak))
    return rounds


def decision_header(trace: Sequence[Round], depth_name: str, *, active: bool = False) -> str:
    """Compare the would-stop point with the full search (report only)."""
    mode = "active" if active else "shadow"
    if depth_name not in POLICY:
        return f"v1;mode={mode};status=not-applicable:{depth_name}"
    verified = [r for r in trace if r.identity is not None]
    if not verified:
        return f"v1;mode={mode};status=unmeasured"
    index = stop_index(trace, depth_name)
    final = verified[-1]
    if index is None:
        return (f"v1;mode={mode};status=no-stop;verified={len(verified)};final={_fmt(final.best_identity)};"
                f"peak={_fmt(final.peak)}")
    at = trace[index]
    after = trace[index + 1:]
    saved_s = sum(r.seconds for r in after)
    saved_rounds = sum(1 for r in after if r.identity is not None)
    loss = (final.best_identity - at.best_identity) if _finite(final.best_identity) and _finite(at.best_identity) else None
    peak_loss = (final.peak - at.peak) if _finite(final.peak) and _finite(at.peak) else None
    nat_loss = (final.best_naturalness - at.best_naturalness
                if _finite(final.best_naturalness) and _finite(at.best_naturalness) else None)
    status = "stopped" if active else "would-stop"
    return (f"v1;mode={mode};status={status};at={sum(1 for r in trace[:index + 1] if r.identity is not None)};"
            f"verified={len(verified)};saved_rounds={saved_rounds};saved_s={saved_s:.0f};"
            f"best_at_stop={_fmt(at.best_identity)};final={_fmt(final.best_identity)};"
            f"loss={_fmt(loss)};peak_loss={_fmt(peak_loss)};nat_loss={_fmt(nat_loss, 1)}")
