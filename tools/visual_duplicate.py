"""Local near-duplicate screening for held-out photos, not face identity matching.

Detect common recompression, resize and EXIF orientation transformations.
Heuristic only: cannot prove independent capture or detect arbitrary crops.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from PIL import Image, ImageOps

MAX_PIXELS = 20_000_000

@dataclass(frozen=True)
class Fingerprint:
    aspect: float
    rgb: np.ndarray
    gradient: np.ndarray

def fingerprint(path):
    with Image.open(path) as src:
        if src.width * src.height > MAX_PIXELS or min(src.size) < 16:
            raise ValueError("invalid duplicate-screen image size")
        image = ImageOps.exif_transpose(src).convert("RGB")
        rgb = np.asarray(image.resize((32,32), Image.Resampling.LANCZOS), dtype=np.float32)
        gray = np.asarray(image.convert("L").resize((17,16), Image.Resampling.LANCZOS), dtype=np.int16)
        return Fingerprint(image.width / image.height, rgb, gray[:,1:] > gray[:,:-1])

def near_duplicate(a, b):
    if abs(a.aspect/b.aspect - 1) > .035:
        return False
    mean_delta = float(np.abs(a.rgb-b.rgb).mean())
    hamming = float(np.mean(a.gradient != b.gradient))
    # Both color-layout and structural evidence must agree. Very close
    # thumbnails also catch smooth photos whose gradient bits are unstable.
    return mean_delta <= 2.5 or (mean_delta <= 7.0 and hamming <= .10)

def reject_visual_overlap(heldout, known):
    bank = [fingerprint(path) for path in known]
    for path in heldout:
        item = fingerprint(path)
        if any(near_duplicate(item, other) for other in bank):
            raise ValueError("held-out visual near-duplicate detected")
        bank.append(item)
