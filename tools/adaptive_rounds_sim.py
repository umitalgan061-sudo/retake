"""R102: offline simulation of the adaptive round budget on saved reports.

Usage (PowerShell, from C:\\AI\\retake)::

    python tools\\adaptive_rounds_sim.py rapor1.txt rapor2.txt

Reads Retake diagnostic report text (the copied report, never a photo) and,
for each report, prints in Turkish where the adaptive rule would have stopped
and what that would have saved and lost. Reports from engine r102 and later
carry the per-round trace, so the simulation is a measurement. Older reports
only carry the R73 plateau line and the search timing: the saving is then an
estimate and the quality loss is "ölçülmedi". Nothing is written anywhere.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adaptive_rounds import POLICY, decision_header, parse_trace, stop_index  # noqa: E402


def headers_of(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for line in text.splitlines():
        match = re.match(r"^\s*(x-retake-[a-z0-9-]{1,60}):\s?(.*)$", line.strip(), re.IGNORECASE)
        if match:
            found.setdefault(match.group(1).lower(), match.group(2).strip())
    return found


def simulate(text: str, depth_override: str | None = None) -> dict[str, object]:
    headers = headers_of(text)
    depth = depth_override or headers.get("x-retake-ultra-depth", "")
    revision = headers.get("x-retake-quality-revision", "ölçülmedi")
    trace = parse_trace(headers.get("x-retake-ultra-round-trace", ""))
    if trace:
        return {"revision": revision, "depth": depth, "kind": "measured",
                "header": decision_header(trace, depth), "stop": stop_index(trace, depth), "rounds": len(trace)}
    plateau = re.match(r"^v1;status=(plateau|no-plateau);verified=(\d+);peak=(-?[\d.]+);target=(-?[\d.]+);first=(\d+)$",
                       headers.get("x-retake-ultra-plateau-shadow", ""))
    timing = re.search(r"search=(\d+)x(\d+)", headers.get("x-retake-ultra-timing", ""))
    if plateau and plateau.group(1) == "plateau" and timing and depth in POLICY:
        verified, first = int(plateau.group(2)), int(plateau.group(5))
        stop_at = max(first, POLICY[depth][0])
        saved_rounds = max(0, verified - stop_at)
        return {"revision": revision, "depth": depth, "kind": "estimated", "saved_rounds": saved_rounds,
                "saved_s": saved_rounds * int(timing.group(2)), "stop_at": stop_at, "verified": verified}
    if plateau and plateau.group(1) == "no-plateau":
        return {"revision": revision, "depth": depth, "kind": "no-plateau", "verified": int(plateau.group(2))}
    return {"revision": revision, "depth": depth, "kind": "unmeasured"}


def describe(result: dict[str, object]) -> str:
    head = f"motor {result['revision']}, derinlik {result['depth'] or 'ölçülmedi'}"
    if result["kind"] == "measured":
        return f"{head}: ölçüm (tur izi) → {result['header']}"
    if result["kind"] == "estimated":
        minutes = round(int(result["saved_s"]) / 60)
        return (f"{head}: tahmin (tur izi yok, R73 durgunluk satırı ve ortalama tur süresi) → "
                f"{result['stop_at']}. doğrulanmış turda dururdu; {result['saved_rounds']} tur, yaklaşık {minutes} dk "
                "kazanılırdı; kalite kaybı ölçülmedi.")
    if result["kind"] == "no-plateau":
        return (f"{head}: tur izi yok; R73 düşük kimlik durgunluğu {result['verified']} turda görülmedi. "
                "Yeni kural kimlik hedefine yakın işlerde de çalışır, ama bu rapordan tahmin edilemez.")
    return f"{head}: tur izi ve durgunluk satırı yok, simülasyon yapılamadı."


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Retake uyarlamalı tur bütçesi çevrimdışı simülasyonu")
    parser.add_argument("reports", nargs="+", help="kopyalanan tanı raporu metin dosyaları")
    parser.add_argument("--depth", choices=sorted(POLICY), help="raporda derinlik yoksa kullanılacak derinlik")
    args = parser.parse_args(argv)
    total_s, measured_loss = 0, []
    for number, path in enumerate(args.reports, 1):
        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError as error:
            print(f"Rapor {number}: okunamadı ({type(error).__name__}).")
            continue
        result = simulate(text, args.depth)
        print(f"Rapor {number}: {describe(result)}")
        if result["kind"] == "estimated":
            total_s += int(result["saved_s"])
        if result["kind"] == "measured":
            saved = re.search(r"saved_s=(\d+)", str(result["header"]))
            loss = re.search(r";loss=(-?\d\.\d{4})", str(result["header"]))
            total_s += int(saved.group(1)) if saved else 0
            if loss:
                measured_loss.append(float(loss.group(1)))
    print(f"Toplam kazanılabilecek arama süresi: yaklaşık {round(total_s / 60)} dk"
          + (f"; ölçülen en büyük kimlik kaybı {max(measured_loss):.4f}" if measured_loss else "; kimlik kaybı ölçülmedi") + ".")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
