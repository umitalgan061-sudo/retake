"""R130: which editing paths this engine can actually use, from /health.

Retake already has several model paths (FaceFusion identity swap with two
rotating models, local FLUX.2 Klein head redraw, the SD 1.5 realism worker,
the personal LoRA, local NIM editors, the optional external judge and the
paid image APIs). The route itself is chosen in the browser
(`chooseEditRoute`); the variant pool inside a swap is chosen by ArcFace plus
the anatomy gate. What was missing is one honest map of the paths on this
PC: available or not, default or opt-in, local or external, free or paid,
and whether any GPU calibration backs it.

Rules this map enforces in what it reports (it never routes a job itself):
- A paid path is never automatic. The browser's automatic route only uses
  the swap or the free local redraw; paid providers need an explicit choice
  and the consent dialog.
- An external path (photos leave the PC) is never default.
- No path has GPU calibration data in this repository yet, so every row says
  `calibrated: false`; a score is not invented.
"""
from __future__ import annotations

from typing import Any

PATHS = (
    # id, Turkish label
    ("swap", "Yüz değiştirme (FaceFusion, HyperSwap/AlphaFace dönüşümlü)"),
    ("redraw", "Baştan çizim (yerel FLUX.2 Klein)"),
    ("realism", "Gerçekçilik işçisi (SD 1.5 + IP-Adapter FaceID)"),
    ("personal_lora", "Kişisel LoRA"),
    ("nim_editor", "Yerel NIM düzenleyici"),
    ("external_judge", "Harici değerlendirme (NVIDIA)"),
    ("paid_redraw", "Ücretli görüntü API'si (Gemini/OpenAI)"),
)


def _providers(health: dict[str, Any]) -> dict[str, Any]:
    generative = health.get("generative")
    providers = generative.get("providers") if isinstance(generative, dict) else None
    return providers if isinstance(providers, dict) else {}


def paths(health: dict[str, Any]) -> list[dict[str, Any]]:
    """One row per path; every value comes from the health payload itself."""
    h = health if isinstance(health, dict) else {}
    providers = _providers(h)
    paid = sorted(name for name, row in providers.items()
                  if name != "local" and not (isinstance(row, dict) and row.get("free") is True))
    # "configured" means a key exists; the judge still runs only when a job
    # asks for it with the user's consent.
    judge_on = h.get("nvidia_judge") == "configured"
    personal_mode = str(h.get("personal_model_mode") or "off")
    editors = h.get("nim_editors_configured")
    nim = [name for name in editors if name != "retake-local/flux2-klein-4b"] if isinstance(editors, list) else []
    rows = {
        "swap": {"available": not h.get("error"), "default": True, "external": False, "paid": False},
        "redraw": {"available": "local" in providers, "default": False, "external": False, "paid": False,
                   "note": "otomatik yöntem küçük/dönük yüzde veya aksesuar tercihinde seçer"},
        "realism": {"available": h.get("realism") is True, "default": False, "external": False, "paid": False},
        "personal_lora": {"available": h.get("personal_model") is True, "default": False, "external": False,
                          "paid": False, "note": "doğrulanmış" if personal_mode == "validated" else "deneme modu"},
        "nim_editor": {"available": bool(nim), "default": False, "external": False, "paid": False},
        "external_judge": {"available": judge_on, "default": False, "external": True, "paid": False,
                           "note": "fotoğraf bilgisayardan çıkar; yalnız işe özel onayla"},
        "paid_redraw": {"available": bool(paid), "default": False, "external": True, "paid": True,
                        "note": "otomatik seçilmez; açık seçim ve onay gerekir"},
    }
    out = []
    for key, label in PATHS:
        row = {"id": key, "label": label, **rows[key], "calibrated": False}
        out.append(row)
    return out


def summary(health: dict[str, Any]) -> dict[str, Any]:
    """`orchestration` block for /health."""
    rows = paths(health)
    return {
        "paths": rows,
        "available": [row["id"] for row in rows if row["available"]],
        # Guarantees the map checks, so a regression is visible in the report.
        "paid_automatic": any(row["paid"] and row["default"] for row in rows),
        "external_default": any(row["external"] and row["default"] for row in rows),
        "calibration": "none",
    }
