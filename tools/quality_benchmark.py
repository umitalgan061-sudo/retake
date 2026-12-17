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
    "low-resolution", "wide-angle", "high-resolution", "gaze", "hair", "padel",
    "local-lab",  # R105: replays recorded by tools/retake_benchmark.py
)
CASE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
REVISION = re.compile(r"^portrait-quality-\d{8}-r\d{2,3}$")
DEPTHS = ("fast", "standard", "deep", "ultra", "max", "generative")
SHELL = re.compile(r"^retake-shell-v[1-9][0-9]{0,4}$")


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


def _rank_row(header: str, rank: int) -> str:
    parts = str(header).split(";")
    if not parts or parts[0] != "v1":
        return ""
    found = [part.split(":",1)[1] for part in parts[1:] if part.startswith(f"{rank}:")]
    return found[0] if len(found) == 1 else ""


def _redraw_metrics(fields: dict[str,str]) -> dict[str, float | None]:
    # R80: per-candidate values must use the reported candidate rank. Legacy
    # report without rank cannot prove rank-specific data belongs to the view.
    rank = fields.get("browser-redraw-rank","")
    rank = int(rank) if re.fullmatch(r"[1-6]",rank) else None
    def number(value,low,high):
        return _number(value,low,high)
    def header(key):
        return fields.get("x-retake-redraw-"+key, fields.get("browser-redraw-"+key,""))
    values = {"redraw_candidate_rank":rank}
    timings = header("worker-timing")
    for key in ("input","load","inference","encode"):
        values["flux_worker_"+key+"_seconds"] = number(_field(timings,key),0,86400)
    tone = header("tone") if rank == 1 else ""
    for key in ("da","db"):
        values["tone_"+key] = number(_field(tone,key),-255,255)
    gaze = header("gaze")
    photo = number(_field(gaze,"photo"),-1,1)
    found = number(_rank_row(gaze,rank),-1,1) if rank else None
    values["gaze_estimate_abs_delta"] = abs(found-photo) if found is not None and photo is not None else None
    eye = _rank_row(header("eyewear-shadow"),rank).split(",") if rank else []
    for i,key in enumerate(("left","bridge","right")):
        values["eye_dark_"+key+"_percent"] = number(eye[i],0,100) if len(eye)==3 else None
    for key,limits,names in (
        ("pose",((-1,1),(-360,360),(-2,2),(-2,2)),("yaw_proxy_delta","roll_delta_deg","mouth_width_delta","eye_mouth_height_delta")),
        ("proportions",((0,20),(-2,2)),("face_aspect_ratio","eye_span_delta"))):
        row=_rank_row(header(key),rank).split(",") if rank else []
        for i,name in enumerate(names):
            values[name]=number(row[i],*limits[i]) if len(row)==len(names) else None
    proof=fields.get("browser-redraw-native-proof","")
    checked=number(_field(proof,"checked"),1,64_000_000)
    changed=number(_field(proof,"changed"),0,64_000_000)
    max_delta=number(_field(proof,"max"),0,255)
    valid=(checked is not None and changed is not None and max_delta is not None
           and all(v.is_integer() for v in (checked, changed, max_delta))
           and changed<=checked and ((changed==0)==(max_delta==0))
           and fields.get("browser-redraw-native-output") != "engine-copy"
           and fields.get("browser-chain") != "redraw-polish")
    values["native_protected_pixels"]=checked if valid else None
    values["native_changed_pixels"]=changed if valid else None
    values["native_max_channel_delta"]=max_delta if valid else None
    coverage=fields.get("browser-redraw-reference-coverage","")
    counts=[number(_field(coverage,key),0,256) for key in ("available","selected","pose","selected_pose","quality")]
    overlap=number(_field(coverage,"shadow_overlap"),0,8)
    good=(all(v is not None and v.is_integer() for v in counts)
          and counts[1]<=min(counts[0],8) and counts[2]<=counts[0]
          and counts[3]<=min(counts[1],counts[2]) and counts[4]<=counts[0])
    for key,value in zip(("available","selected","pose_known","selected_pose_known","quality_known"),counts):
        values["reference_"+key]=value if good else None
    values["reference_shadow_overlap"]=(overlap if good and overlap is not None and overlap.is_integer()
        and overlap<=counts[1] and counts[2]==counts[0]==counts[4] else None)
    return values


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
    for key in ("cpu_mean","cpu_peak","util_mean"):
        metrics[key] = _number(_field(resources,key),0,100)
    plateau=fields.get("x-retake-ultra-plateau-shadow","")
    metrics["plateau_first_verified_round"] = (_number(_field(plateau,"first"),8,1000)
        if _field(plateau,"status")=="plateau" else None)
    metrics.update(_redraw_metrics(fields))
    depth = fields.get("@depth", "")
    engine = fields.get("@engine", "")
    shell = fields.get("browser-result-shell", "")
    return {
        "schema": SCHEMA_VERSION,
        "case": case,
        "category": category,
        "revision": revision,
        "engine_revision": engine if REVISION.match(engine) else None,
        "web_shell": shell if SHELL.fullmatch(shell) else None,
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
    numbers = [value for value in values if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)]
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
             f"Bir tarafta {MIN_SAMPLES} ölçümden az varsa fark kanıt sayılmaz.",
             "Aynı vaka, kategori ve derinlik ayrı karşılaştırılır. Seed/model/ayar eşitliği bu rapordan doğrulanamaz; farklar betimseldir, nedensel kalite kanıtı değildir.", ""]
    cases = sorted({(run["category"], run["case"], run.get("depth") or "unknown") for run in runs
                    if run["revision"] in (baseline, candidate)})
    if not cases:
        return "\n".join(lines + ["Bu iki sürüm için kayıt yok."])
    metrics = ("identity_cosine", "identity_relative", "naturalness", "elapsed_seconds",
               "redraw_seconds", "redraw_output_aspect", "engine_seconds", "peak_vram_mb", "peak_ram_mb",
               "cpu_mean","cpu_peak","util_mean","flux_worker_input_seconds","flux_worker_load_seconds",
               "flux_worker_inference_seconds","flux_worker_encode_seconds","plateau_first_verified_round",
               "tone_da","tone_db","gaze_estimate_abs_delta","eye_dark_left_percent","eye_dark_bridge_percent",
               "eye_dark_right_percent","yaw_proxy_delta","roll_delta_deg","mouth_width_delta","eye_mouth_height_delta",
               "face_aspect_ratio","eye_span_delta","native_protected_pixels","native_changed_pixels","native_max_channel_delta",
               "reference_available","reference_selected","reference_pose_known","reference_selected_pose_known","reference_quality_known","reference_shadow_overlap")
    for category, case, depth in cases:
        side = {revision: [run for run in runs if run["case"] == case and run["category"] == category
                            and (run.get("depth") or "unknown")==depth and run["revision"] == revision]
                for revision in (baseline, candidate)}
        lines += [f"## {case} ({category}, {depth})", "",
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


def compare_web(runs: list[dict[str, Any]], revision: str, baseline_shell: str, candidate_shell: str) -> str:
    """Compare shell revisions under a single result-producing engine revision.
    No inference from the current site or connected engine is allowed."""
    if not REVISION.fullmatch(revision) or not SHELL.fullmatch(baseline_shell) or not SHELL.fullmatch(candidate_shell) or baseline_shell == candidate_shell:
        raise ValueError("Aynı motor revizyonu ve iki farklı doğrulanmış web kabuğu gerekli.")
    selected = [{**r, "revision": r["web_shell"]} for r in runs
                if r.get("revision")==revision and r.get("web_shell") in (baseline_shell, candidate_shell)]
    return ("Motor sabit: " + revision + ". Yalnız sonuç oluşturulurken kaydedilmiş web kabuğu; eski/eksik kayıtlar hariç.\n\n"
            + compare(selected, baseline_shell, candidate_shell))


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
    web = sub.add_parser("report-web", help="aynı motorla iki web kabuğunu karşılaştır")
    web.add_argument("--runs", required=True, type=Path)
    web.add_argument("--revision", required=True)
    web.add_argument("--baseline-shell", required=True)
    web.add_argument("--candidate-shell", required=True)
    args = parser.parse_args(argv)
    if args.command == "add":
        record = build_record(args.report.read_text(encoding="utf-8-sig"), args.case, args.category,
                              peak_vram_mb=args.peak_vram_mb, peak_ram_mb=args.peak_ram_mb)
        args.runs.parent.mkdir(parents=True, exist_ok=True)
        with args.runs.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        print(f"Kaydedildi: {record['case']} · {record['revision']} · ölçülmeyen {len(record['unmeasured'])} alan")
        return 0
    if args.command == "report-web":
        try:
            result = compare_web(read_runs(args.runs), args.revision, args.baseline_shell, args.candidate_shell)
        except ValueError as exc:
            parser.error(str(exc))
        print(result)
        return 0
    if args.baseline == args.candidate:
        parser.error("iki farklı motor sürümü gerekli; web kabuğu için report-web kullan")
    if not (REVISION.match(args.baseline) and REVISION.match(args.candidate)):
        parser.error("baseline/candidate: portrait-quality-YYYYMMDD-rNN")
    print(compare(read_runs(args.runs), args.baseline, args.candidate))
    return 0


if __name__ == "__main__":
    sys.exit(main())
