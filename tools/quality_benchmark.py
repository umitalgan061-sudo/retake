#!/usr/bin/env python3
"""Local quality benchmark: contract, recorder and reporter (R55, Package A).

Runs on the user's PC. The photos never leave it and are never read here: the
recorder only reads a Retake diagnostic report ("Tanı raporunu kopyala"), which
contains no image, file name or folder path, and keeps a whitelisted set of
numbers. A run log is a JSON Lines file the user keeps in a private folder
(for example ``C:\\RetakePrivate\\benchmark\\runs.jsonl``).

Protocol (RETAKE_QUALITY_BENCHMARK.md): the same target, references, depth and
seed are run on the old and the new engine revision; each report is recorded
with a case id and a category; ``report`` compares two revisions.

Honesty rules: a value missing from the report is ``unmeasured`` (``None``),
never zero; differences from fewer than ``MIN_SAMPLES`` runs per side are
labelled as insufficient evidence; ArcFace cosine is not a percentage.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Callable, Iterable

SCHEMA_VERSION = 1
MIN_SAMPLES = 3

# Program section 25 categories.
CATEGORIES = (
    "close-selfie", "frontal", "three-quarter", "profile", "small-face", "far-sport",
    "group", "night", "glasses", "beard", "occlusion", "mixed-light", "motion-blur",
    "low-resolution", "wide-angle",
)
CASE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
REVISION = re.compile(r"^portrait-quality-\d{8}-r\d{2,3}$")
DEPTHS = ("fast", "standard", "ultra", "max", "generative")


def _number(value: str, low: float, high: float) -> float | None:
    try:
        number = float(str(value).strip().replace(",", "."))
    except ValueError:
        return None
    return number if math.isfinite(number) and low <= number <= high else None


def _cosine(value: str) -> float | None:
    return _number(value, -1.0, 1.0)


def _scales(value: str) -> list[float | None] | None:
    parts = [part for part in str(value).split(",") if part.strip()]
    if not parts or len(parts) > 12:
        return None
    return [None if part.strip() == "na" else _number(part, 0.0, 20.0) for part in parts]


def _checks(value: str) -> dict[str, float]:
    found: dict[str, float] = {}
    for part in str(value).split(","):
        name, _, raw = part.partition("=")
        number = _number(raw, 0.0, 100.0)
        if re.fullmatch(r"[a-z_]{1,24}", name.strip()) and number is not None:
            found[name.strip()] = number
    return found


# metric -> (report key, parser). Only these leave the report.
SCALAR_METRICS: dict[str, tuple[str, Callable[[str], Any]]] = {
    "identity_cosine": ("x-retake-similarity", _cosine),
    "identity_before_cosine": ("x-retake-similarity-before", _cosine),
    "identity_photo_level": ("x-retake-identity-photo-level", _cosine),
    "naturalness": ("x-retake-naturalness", lambda value: _number(value, 0.0, 100.0)),
    "elapsed_seconds": ("x-retake-ultra-elapsed", lambda value: _number(value, 0.0, 86400.0)),
    "rounds": ("x-retake-ultra-rounds", lambda value: _number(value, 0.0, 1000.0)),
    "redraw_seconds": ("browser-redraw-seconds", lambda value: _number(value, 0.0, 86400.0)),
    "redraw_output_aspect": ("x-retake-redraw-output-aspect", lambda value: _number(value, 0.0, 10.0)),
    "browser_redraw_head_scale": ("browser-redraw-head-scale", lambda value: _number(value, 0.0, 20.0)),
}
HIGHER_IS_BETTER = {"identity_cosine": True, "identity_relative": True, "naturalness": True,
                    "elapsed_seconds": False, "redraw_seconds": False, "peak_vram_mb": False, "engine_seconds": False,
                    "peak_ram_mb": False}


def parse_report(text: str) -> dict[str, str]:
    """``name: value`` lines of the report's "Sonuç ölçümleri" section, plus the
    depth and the connected engine revision lines."""
    fields: dict[str, str] = {}
    in_results = False
    for raw in str(text).splitlines():
        line = raw.strip()
        if line.startswith("Seçilen derinlik:"):
            fields["@depth"] = line.split(":", 1)[1].strip().lower()
        elif line.startswith("Şu an bağlı motorun kalite sürümü:"):
            fields["@engine"] = line.split(":", 1)[1].strip()
        elif line == "Sonuç ölçümleri:":
            in_results = True
        elif in_results:
            if not line or line.endswith(":") and ":" not in line[:-1]:
                in_results = False
                continue
            name, sep, value = line.partition(": ")
            if sep and re.fullmatch(r"[a-z0-9-]{1,64}", name):
                fields[name] = value.strip()
    return fields


def _field(header: str, key: str) -> str:
    """One ``key=value`` field of an R56 ``v1;…`` telemetry header ("" when absent)."""
    parts = str(header).split(";")
    if not parts or parts[0] != "v1":
        return ""
    for part in parts[1:]:
        name, sep, value = part.partition("=")
        if sep and name == key:
            return value
    return ""


def build_record(report: str, case: str, category: str, *, peak_vram_mb: float | None = None,
                 peak_ram_mb: float | None = None, recorded_at: float | None = None) -> dict[str, Any]:
    if not CASE_ID.match(case or ""):
        raise ValueError("case: 1-40 küçük harf, rakam veya tire (yol veya ad değil)")
    if category not in CATEGORIES:
        raise ValueError("category: " + ", ".join(CATEGORIES))
    fields = parse_report(report)
    revision = fields.get("x-retake-quality-revision", "")
    if not REVISION.match(revision):
        raise ValueError("Raporda sonucu üreten kalite sürümü yok; yalnız tam tanı raporu kaydedilir.")
    metrics: dict[str, Any] = {}
    for metric, (key, parse) in SCALAR_METRICS.items():
        metrics[metric] = parse(fields[key]) if key in fields else None
    cosine, level = metrics["identity_cosine"], metrics["identity_photo_level"]
    metrics["identity_relative"] = (round(100 * cosine / level, 1)
                                    if cosine is not None and level is not None and 0.4 <= level <= 0.99 else None)
    for name, value in _checks(fields.get("x-retake-naturalness-checks", "")).items():
        metrics["check_" + name] = value
    metrics["redraw_engine_scales"] = _scales(fields.get("x-retake-redraw-engine-scales", ""))
    metrics["browser_redraw_scales"] = _scales(fields.get("browser-redraw-scales", ""))
    # R56: the engine reports device-wide peaks; a value the user measured wins.
    resources = fields.get("x-retake-resources", "")
    reported_vram = _number(_field(resources, "vram_peak"), 0.0, 1_000_000.0)
    reported_ram = _number(_field(resources, "ram_peak"), 0.0, 10_000_000.0)
    metrics["peak_vram_mb"] = (_number(peak_vram_mb, 0.0, 1_000_000.0) if peak_vram_mb is not None else reported_vram)
    metrics["peak_ram_mb"] = (_number(peak_ram_mb, 0.0, 10_000_000.0) if peak_ram_mb is not None else reported_ram)
    metrics["engine_seconds"] = _number(_field(fields.get("x-retake-stage-timing", ""), "total"), 0.0, 86400.0)
    depth = fields.get("@depth", "")
    engine = fields.get("@engine", "")
    return {
        "schema": SCHEMA_VERSION,
        "case": case,
        "category": category,
        "revision": revision,
        "engine_revision": engine if REVISION.match(engine) else None,
        "depth": depth if depth in DEPTHS else None,
        "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(recorded_at)),
        "metrics": metrics,
        "unmeasured": sorted(name for name, value in metrics.items() if value is None),
    }


def read_runs(path: Path) -> list[dict[str, Any]]:
    runs = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            record = json.loads(line)
            if record.get("schema") == SCHEMA_VERSION:
                runs.append(record)
    return runs


def _median(values: Iterable[Any]) -> tuple[float | None, int]:
    numbers = [value for value in values if isinstance(value, (int, float)) and not isinstance(value, bool)]
    return (statistics.median(numbers) if numbers else None, len(numbers))


def _fmt(value: float | None) -> str:
    if value is None:
        return "ölçülmedi"
    text = f"{value:.4f}" if abs(value) < 1 else f"{value:.1f}"
    return text.replace(".", ",")


def compare(runs: list[dict[str, Any]], baseline: str, candidate: str) -> str:
    """Turkish markdown comparison of two revisions, per case."""
    lines = [f"# Retake benchmark: {baseline} → {candidate}", "",
             "Değerler gerçek motor raporlarından. ArcFace kosinüsü yüzde değildir. "
             f"Bir tarafta {MIN_SAMPLES} ölçümden az varsa fark kanıt sayılmaz.", ""]
    cases = sorted({(run["category"], run["case"]) for run in runs
                    if run["revision"] in (baseline, candidate)})
    if not cases:
        return "\n".join(lines + ["Bu iki sürüm için kayıt yok."])
    metrics = ("identity_cosine", "identity_relative", "naturalness", "elapsed_seconds",
               "redraw_seconds", "redraw_output_aspect", "engine_seconds", "peak_vram_mb", "peak_ram_mb")
    for category, case in cases:
        side = {revision: [run for run in runs if run["case"] == case and run["revision"] == revision]
                for revision in (baseline, candidate)}
        lines += [f"## {case} ({category})", "",
                  f"Kayıt: {len(side[baseline])} eski · {len(side[candidate])} yeni", "",
                  "| Ölçüm | Eski (medyan, n) | Yeni (medyan, n) | Fark |", "| --- | --- | --- | --- |"]
        for metric in metrics:
            old, n_old = _median(run["metrics"].get(metric) for run in side[baseline])
            new, n_new = _median(run["metrics"].get(metric) for run in side[candidate])
            if old is None or new is None:
                diff = "ölçülmedi"
            else:
                delta = new - old
                diff = ("+" if delta >= 0 else "") + _fmt(delta)
                if min(n_old, n_new) < MIN_SAMPLES:
                    diff += " (yetersiz örnek)"
                elif metric in HIGHER_IS_BETTER:
                    better = delta > 0 if HIGHER_IS_BETTER[metric] else delta < 0
                    diff += " (iyi)" if better and delta else " (kötü)" if delta else ""
            lines.append(f"| {metric} | {_fmt(old)}, {n_old} | {_fmt(new)}, {n_new} | {diff} |")
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Retake yerel benchmark kaydı ve karşılaştırması")
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add", help="tanı raporundan bir ölçüm kaydı ekle")
    add.add_argument("--report", required=True, type=Path, help="kopyalanan tanı raporu (.txt)")
    add.add_argument("--case", required=True)
    add.add_argument("--category", required=True, choices=CATEGORIES)
    add.add_argument("--runs", required=True, type=Path, help="JSONL kayıt dosyası (özel klasörde)")
    add.add_argument("--peak-vram-mb", type=float)
    add.add_argument("--peak-ram-mb", type=float)
    report = sub.add_parser("report", help="iki kalite sürümünü karşılaştır")
    report.add_argument("--runs", required=True, type=Path)
    report.add_argument("--baseline", required=True)
    report.add_argument("--candidate", required=True)
    args = parser.parse_args(argv)
    if args.command == "add":
        record = build_record(args.report.read_text(encoding="utf-8-sig"), args.case, args.category,
                              peak_vram_mb=args.peak_vram_mb, peak_ram_mb=args.peak_ram_mb)
        args.runs.parent.mkdir(parents=True, exist_ok=True)
        with args.runs.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        print(f"Kaydedildi: {record['case']} · {record['revision']} · ölçülmeyen {len(record['unmeasured'])} alan")
        return 0
    if not (REVISION.match(args.baseline) and REVISION.match(args.candidate)):
        parser.error("baseline/candidate: portrait-quality-YYYYMMDD-rNN")
    print(compare(read_runs(args.runs), args.baseline, args.candidate))
    return 0


if __name__ == "__main__":
    sys.exit(main())
