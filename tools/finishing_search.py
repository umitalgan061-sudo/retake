"""Bounded, immutable local finishing proposals; no additional model calls."""
from __future__ import annotations
import numpy as np


def finishing_variants(base, proposal, strengths=(.35,.65,1.0)):
    """Blend RGB deltas only inside the existing authorized extent.

    Both inputs contain preblended RGB. Alpha is an extent, not opacity.
    Never modify geometry or outside pixels, and skip duplicate/no-op variants.
    """
    if (base is None or proposal is None or base.dtype != np.uint8
            or proposal.dtype != np.uint8 or base.shape != proposal.shape
            or base.ndim != 3 or base.shape[2] != 4
            or not np.array_equal(base[:,:,3],proposal[:,:,3])):
        return []
    mask = base[:,:,3] > 0
    if np.any(base[~mask] != proposal[~mask]):
        return []
    delta = proposal[:,:,:3].astype(np.float32)-base[:,:,:3].astype(np.float32)
    if not np.any(delta[mask]):
        return []
    result = []
    for strength in strengths:
        if not 0 < strength <= 1:
            continue
        candidate = base.copy()
        candidate[:,:,:3] = np.clip(np.rint(base[:,:,:3]+delta*strength),0,255).astype(np.uint8)
        if np.array_equal(candidate,base) or any(np.array_equal(candidate,old) for _,old in result):
            continue
        result.append((strength,candidate))
    return result


def select_measured_finish(rows, floor, incumbent, *, minimum_gain=0.0):
    """Rows contain path, strength, measured gain, verified identity.

    Pick the strongest measured improvement within the identity floor.
    Invalid metrics cannot promote an output. This does not loosen any
    upstream visual or regional guard.
    """
    import math
    valid = []
    for path,strength,gain,identity in rows:
        if (not isinstance(gain,(int,float)) or not math.isfinite(gain)
                or not isinstance(identity,(int,float)) or not math.isfinite(identity)
                or gain < minimum_gain or not -1 <= identity <= 1
                or identity < max(floor,incumbent-.002)):
            continue
        valid.append((path,strength,gain,identity))
    return max(valid,key=lambda row:(row[2],row[3],-row[1])) if valid else None
