"""R105: Retake local benchmark lab (started by the user on their own computer).

Komutlar:
  katalog                     kaydedilmiş test senaryolarını listeler
  calistir --mod hizli|tam    senaryoları sırayla yerel motorda yeniden oynatır
  rapor --calisma ID          bir çalışmanın Türkçe toplu raporunu yazar
  karsilastir --onceki A --yeni B   iki çalışmayı veya iki rapor dosyasını karşılaştırır

Fotoğraflar yalnız bu bilgisayarda (~/.retake/benchmark) kalır. Raporlarda
fotoğraf, dosya adı, klasör yolu, EXIF veya konum yoktur; yalnız motorun
sayısal başlıkları ve sürümler yazılır.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
import sys
import time
from typing import Any, Callable
import urllib.error
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quality_benchmark  # noqa: E402  (R55 run log and revision comparison, reused)
from benchmark_catalog import (  # noqa: E402
    FEATURES, KIND_LABELS, KINDS, REPLAY_HEADER, SCENARIOS, catalog_root, clear_hold, write_hold, engine_headers, list_cases, load_case,
    parse_report_headers, replay_body, summarize, run_conditions, condition_changes, flags_line,
)

ROOT = Path(__file__).resolve().parents[1]
ENGINE = "http://127.0.0.1:8765"
ORIGIN = "http://127.0.0.1:4173"
LIVE_SHELL = "https://retake06-ua.web.app/sw.js"
MIN_FREE_RAM_MB = 4096
RUN_ID = r"\d{8}-\d{6}(?:-\d)?"
RESOURCE_WAIT_SECONDS = 15 * 60


def conditions_now(state: dict[str, Any] | None) -> dict[str, Any]:
    """R132: what this run was made under (flags, models, seeds), from /health."""
    conditions = run_conditions(state)
    try:
        import generative_portrait
        conditions["redraw_seeds"] = generative_portrait.redraw_seeds(generative_portrait.DEFAULT_CANDIDATES)
    except Exception:  # noqa: BLE001 - the seed list is informative only
        conditions["redraw_seeds"] = None
    return conditions


def load_conditions(value: str, root: Path) -> dict[str, Any] | None:
    if not re.fullmatch(RUN_ID, value):
        return None
    try:
        info = json.loads((root / "runs" / value / "run.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return info.get("conditions") if isinstance(info.get("conditions"), dict) else None
MODES = {"hizli": ("standard", 45 * 60), "tam": (None, 150 * 60)}
# R115: which capture a run replays. A redraw replays the local FLUX request
# unchanged (quality depth does not apply); the mode sets only the time limit.
TUR = {"degistirme": "swap", "cizim": "redraw"}
ENDPOINTS = {"swap": "/api/face-swap", "redraw": "/api/generate"}
ID_STEP, NAT_STEP, TIME_SHARE = .005, 3.0, .05


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def read_token(home: Path | None = None) -> str:
    try:
        return ((home or Path.home()) / ".retake" / "pairing-token").read_text(encoding="utf-8-sig").strip()
    except OSError:
        return ""


def engine_request(path: str, token: str, body: bytes | None = None, content_type: str | None = None,
                   extra: dict[str, str] | None = None, timeout: float = 60) -> tuple[int, dict[str, str], bytes]:
    if not re.fullmatch(r"/health|/api/face-swap|/api/generate|/api/jobs/[A-Za-z0-9_-]{8,128}(?:/result|/finish)?", path):
        raise ValueError("invalid local endpoint")
    headers = {"Origin": ORIGIN, **(extra or {})}
    if token:
        headers["X-Retake-Token"] = token
    if content_type:
        headers["Content-Type"] = content_type
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    request = urllib.request.Request(ENGINE + path, data=body, headers=headers)
    try:
        with opener.open(request, timeout=timeout) as response:
            limit = 96 * 1024 * 1024 if path.endswith("/result") else 4 * 1024 * 1024
            raw = response.read(limit + 1)
            if len(raw) > limit:
                raise ValueError("oversized response")
            return response.status, dict(response.headers), raw
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers or {}), error.read(65536)


def revision_tag(text: str | None) -> str | None:
    match = re.search(r"portrait-quality-\d{8}-(r\d{1,4})", text or "")
    return match.group(1) if match else None


def installed_revision(root: Path = ROOT) -> str | None:
    try:
        match = re.search(r'QUALITY_PIPELINE_REVISION = "([^"]+)"',
                          (root / "tools" / "facefusion_local_server.py").read_text(encoding="utf-8"))
    except OSError:
        return None
    return match.group(1) if match else None


def live_shell(fetch: Callable[[str], str] | None = None) -> str | None:
    """The live web site's shell version (no personal data is sent)."""
    try:
        if fetch is None:
            with urllib.request.urlopen(LIVE_SHELL, timeout=8) as response:
                text = response.read(4096).decode("utf-8", "replace")
        else:
            text = fetch(LIVE_SHELL)
    except (OSError, ValueError, urllib.error.URLError):
        return None
    match = re.search(r"retake-shell-v\d+", text)
    return match.group(0) if match else None


def free_ram_mb() -> float | None:
    try:
        from job_telemetry import system_memory
        value = system_memory()
    except Exception:
        return None
    return None if value is None else max(0.0, value[0] - value[1])


def health(request: Callable[..., Any], token: str) -> dict[str, Any] | None:
    try:
        status, _, raw = request("/health", token)
        value = json.loads(raw) if status == 200 else None
    except (OSError, ValueError, urllib.error.URLError):
        return None
    return value if isinstance(value, dict) else None


def wait_for_resources(request: Callable[..., Any], token: str, *, clock=time.monotonic, sleep=time.sleep,
                       memory: Callable[[], float | None] = free_ram_mb, say=print,
                       limit: float = RESOURCE_WAIT_SECONDS) -> tuple[str, dict[str, Any] | None]:
    """Wait (never close anything) until the engine is idle and enough RAM is
    free. Returns ``ready``, ``engine-unreachable`` or ``resources-unavailable``."""
    started, last = clock(), None
    while True:
        state = health(request, token)
        if state is None:
            return "engine-unreachable", None
        free = memory()
        reason = ("motor başka bir işi işliyor" if state.get("busy") is True
                  else f"boş RAM {free:.0f} MB, en az {MIN_FREE_RAM_MB} MB bekleniyor"
                  if free is not None and free < MIN_FREE_RAM_MB else None)
        if reason is None:
            return "ready", state
        if clock() - started >= limit:
            say(f"  Kaynak beklemesi {round(limit / 60)} dakikayı geçti ({reason}); senaryo atlandı.")
            return "resources-unavailable", state
        if reason != last:
            say(f"  Bekleniyor: {reason}. Hiçbir uygulama kapatılmaz.")
            last = reason
        sleep(30)


def replay(slug: str, mode: str, request: Callable[..., Any], token: str, *, clock=time.monotonic,
           sleep=time.sleep, root: Path | None = None, keep_image: bool = True,
           run_dir: Path | None = None, say=print, kind: str = "swap",
           beat: Callable[[], None] | None = None,
           on_job: Callable[[str], None] | None = None) -> dict[str, Any]:
    depth, timeout = MODES[mode]
    if kind not in KINDS:
        raise ValueError("unknown capture kind")
    if kind == "redraw":
        depth = None
    body, content_type, info = load_case(slug, root, kind)
    body, content_type = replay_body(body, content_type, depth, kind)
    started = clock()
    status, _, raw = request(ENDPOINTS[kind], token, body, content_type, {REPLAY_HEADER: "1"}, 300)
    if status != 202:
        return {"status": "rejected", "http": status, "seconds": round(clock() - started, 1)}
    accepted = json.loads(raw)
    if kind == "redraw" and accepted.get("generative") is not True:
        return {"status": "rejected", "seconds": round(clock() - started, 1)}
    job = accepted.get("job_id", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,128}", job):
        return {"status": "rejected", "seconds": round(clock() - started, 1)}
    if on_job is not None:
        on_job(job)
    path, last = "/api/jobs/" + job, None
    while True:
        if clock() - started > timeout:
            return {"status": "timeout", "seconds": round(clock() - started, 1)}
        code, _, raw = request(path, token)
        state = json.loads(raw) if code == 200 else {}
        if code != 200 or state.get("status") == "error":
            return {"status": "engine-error", "seconds": round(clock() - started, 1)}
        if state.get("status") == "done":
            break
        if beat is not None:
            beat()
        stage = str(state.get("stage") or "")[:60]
        if stage and stage != last:
            say(f"  {round((clock() - started) / 60)} dk · {stage}")
            last = stage
        sleep(5)
    code, headers, png = request(path + "/result", token)
    if code != 200 or not png.startswith(b"\x89PNG\r\n\x1a\n"):
        return {"status": "result-missing", "seconds": round(clock() - started, 1)}
    if kind == "redraw" and str({k.lower(): v for k, v in headers.items()}.get("x-retake-edit-mode") or "") != "generative":
        return {"status": "result-missing", "seconds": round(clock() - started, 1)}
    if keep_image and run_dir is not None:
        (run_dir / f"{slug}{'-cizim' if kind == 'redraw' else ''}.png").write_bytes(png)
    return {"status": "done", "seconds": round(clock() - started, 1), "captured_depth": info.get("depth"),
            "depth": depth or info.get("depth"), "headers": engine_headers(headers)}


def load_rows(run_dir: Path) -> list[dict[str, Any]]:
    try:
        lines = (run_dir / "results.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    rows = []
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("case") in SCENARIOS:
            rows.append(row)
    return rows


def append_row(run_dir: Path, row: dict[str, Any]) -> None:
    with (run_dir / "results.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=True) + "\n")


def lab_report(headers: dict[str, str], depth: Any, active: Any) -> str:
    """The R55 recorder's report shape, built from the replay's own headers."""
    lines = [f"Seçilen derinlik: {depth or 'bilinmiyor'}", f"Şu an bağlı motorun kalite sürümü: {active or ''}",
             "Sonuç ölçümleri:"]
    lines += [f"{key}: {value}" for key, value in sorted(headers.items())]
    return "\n".join(lines) + "\n"


def record_lab(root: Path, slug: str, row: dict[str, Any], active: Any, kind: str = "swap") -> bool:
    """Also add a finished replay to the R55 run log (``~/.retake/benchmark/runs.jsonl``),
    so ``quality_benchmark.py report`` and revision comparisons use it. A redraw
    is logged as ``<scenario>-cizim`` so it never mixes with the face swap."""
    try:
        record = quality_benchmark.build_record(lab_report(row.get("headers") or {}, row.get("depth"), active),
                                                slug + ("-cizim" if kind == "redraw" else ""), "local-lab")
    except ValueError:
        return False
    record["metrics"]["elapsed_seconds"] = row.get("seconds")
    with (root / "runs.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=True) + "\n")
    return True


def minutes(seconds: Any) -> str:
    if not isinstance(seconds, (int, float)) or not math.isfinite(seconds):
        return "ölçülmedi"
    seconds = int(round(seconds))
    return f"{seconds // 60} dk {seconds % 60} sn" if seconds >= 60 else f"{seconds} sn"


def tr_number(value: Any, digits: int) -> str:
    return "ölçülmedi" if value is None else f"{value:.{digits}f}".replace(".", ",")


STATUS_TEXT = {"done": "tamamlandı", "engine-error": "motor hatası", "timeout": "süre aşıldı",
               "rejected": "motor isteği reddetti", "result-missing": "sonuç alınamadı",
               "cancelled": "iptal edildi", "resources-unavailable": "kaynak yetersiz, atlandı",
               "engine-unreachable": "motora ulaşılamadı", "not-captured": "katalogda yok",
               "version-changed": "motor sürümü değişti, çalışma durduruldu"}


BOUND_TEXT = {"gpu": "GPU yoğun", "cpu": "CPU yoğun", "memory": "sistem RAM dolu",
              "wait": "GPU ve CPU düşük (yükleme, disk veya tek çekirdek)", "mixed": "karışık"}
STAGE_TEXT = {"references": "referanslar", "identity": "kimlik geçişi", "reinforce": "pekiştirme",
              "appearance": "görünüm", "composite": "birleştirme", "realism": "fotogerçekçilik",
              "measure": "ölçüm", "refine": "ince ayar", "realism-final": "son fotogerçekçilik",
              "extra": "ek finalist", "judge": "jüri", "hold": "bekleme", "analysis": "analiz",
              "generate": "aday üretimi", "between": "aşama dışı"}


def describe_bottlenecks(s: dict[str, Any]) -> str:
    """R103: the estimated bottleneck of the stages that took the most samples."""
    rows = sorted(((key, row) for key, row in (s.get("bottlenecks") or {}).items() if row["bound"] in BOUND_TEXT),
                  key=lambda item: -(item[1]["n"] or 0))[:4]
    if not rows:
        return ""
    text = []
    for key, row in rows:
        gpu = f"GPU %{row['gpu']:.0f}" if row["gpu"] is not None else "GPU ölçülmedi"
        idle = f", %{row['idle']:.0f} boşta" if row["idle"] is not None else ""
        text.append(f"{STAGE_TEXT.get(key, key)} {gpu}{idle} → {BOUND_TEXT[row['bound']]}")
    idle = s.get("gpu_idle")
    return ("Darboğaz tahmini: " + " · ".join(text)
            + (f". GPU örneklerin %{idle:.0f}'inde %20 kullanımın altında." if idle is not None else "."))


HAIR_TEXT = {"similar": "saç referanslara benziyor", "differs": "saç referanslardan farklı", "unmeasured": "saç ölçülmedi"}


def visual_parts(s: dict[str, Any]) -> list[str]:
    """R148: hair, regional detail, outside-the-box pixels and FLUX retry, when measured."""
    parts = []
    if s.get("hair"):
        parts.append(HAIR_TEXT[s["hair"]])
    if s.get("detail_gate"):
        parts.append("ayrıntı kontrolü " + ("geçti" if s["detail_gate"] == "passed" else "geçmedi"))
    if s.get("outside_changed") is not None:
        parts.append("baş kutusu dışında değişen piksel yok" if s["outside_changed"] == 0
                     else f"baş kutusu dışında {s['outside_changed']} piksel değişti (kural ihlali)")
    if s.get("flux_retry"):
        parts.append("FLUX yeniden denendi")
    return parts


def visual_changes(a: dict[str, Any], b: dict[str, Any]) -> tuple[list[str], int]:
    """R148: worse/better between two versions on the visual checks; regressions counted."""
    notes, regressions = [], 0
    if a.get("hair") in ("similar", "differs") and b.get("hair") in ("similar", "differs") and a["hair"] != b["hair"]:
        worse = b["hair"] == "differs"
        notes.append("saç " + ("gerileme" if worse else "iyileşme"))
        regressions += worse
    if a.get("detail_gate") and b.get("detail_gate") and a["detail_gate"] != b["detail_gate"]:
        worse = b["detail_gate"] == "failed"
        notes.append("ayrıntı kontrolü " + ("gerileme" if worse else "iyileşme"))
        regressions += worse
    if a.get("outside_changed") is not None and b.get("outside_changed") is not None:
        if a["outside_changed"] == 0 and b["outside_changed"] > 0:
            notes.append(f"baş kutusu dışı gerileme ({b['outside_changed']} piksel)")
            regressions += 1
        elif a["outside_changed"] > 0 and b["outside_changed"] == 0:
            notes.append("baş kutusu dışı iyileşme")
    return notes, regressions


def describe_row(index: int, row: dict[str, Any], expected: str | None) -> list[str]:
    label = SCENARIOS.get(row.get("case"), str(row.get("case")))
    status = row.get("status")
    if status != "done":
        return [f"{index}. {label}: {STATUS_TEXT.get(status, 'hata')} ({minutes(row.get('seconds'))})."]
    s = summarize(row.get("headers") or {})
    produced = revision_tag(s["revision"])
    parts = [f"üreten motor {produced or 'doğrulanamadı'}", minutes(row.get("seconds")),
             f"kimlik {tr_number(s['identity'], 4)} (ham tepe {tr_number(s['peak'], 4)})",
             f"doğallık {tr_number(s['naturalness'], 1)}"]
    if s["vram_peak"] is not None and s["vram_total"]:
        parts.append(f"VRAM tepe {s['vram_peak']:.0f}/{s['vram_total']:.0f} MB")
    if s["gpu_util_mean"] is not None:
        parts.append(f"GPU ort. %{s['gpu_util_mean']:.0f}")
    if s["ram_peak"] is not None and s["ram_total"]:
        parts.append(f"RAM tepe {s['ram_peak']:.0f}/{s['ram_total']:.0f} MB")
    if s["retake_peak"] is not None:
        parts.append(f"Retake süreçleri {s['retake_peak']:.0f} MB")
    if s.get("memory_checks") and s.get("memory_low") is not None:
        parts.append(f"bellek eşiği altında {s['memory_low']:.0f}/{s['memory_checks']:.0f} ağır adım"
                     + (" (gölge)" if s.get("memory_mode") == "shadow" else " (koruma açık)" if s.get("memory_mode") == "guard" else ""))
    if s.get("objective_status"):
        parts.append({"agree": "çok ölçütlü seçim aynı", "differs": "çok ölçütlü seçim farklı aday (gölge)",
                      "no-eligible": "çok ölçütlü seçim: uygun aday yok"}[s["objective_status"]]
                     + (f", uyarı {'/'.join(s['objective_vetoes'])}" if s.get("objective_vetoes") else ""))
    if s.get("gaze_max") is not None:
        parts.append(f"bakış kayması göz genişliğinin %{s['gaze_max'] * 100:.0f}'i (tahmin)"
                     + (" · ters yönlere kaymış" if "diverged" in (s.get("gaze_flags") or []) else ""))
    if s.get("lip_flags"):
        parts.append("dudak/diş uyarısı " + "/".join(s["lip_flags"]) + " (tahmin)")
    if s.get("beard_gap") is not None:
        parts.append(f"sakal kişinin kendisine göre {s['beard_gap']:+.0f} L (tahmin)"
                     + (" · " + "/".join(s["beard_flags"]) if s.get("beard_flags") else ""))
    if s.get("scene_profile") and s.get("tone_would"):
        parts.append("sahne " + "/".join(s["scene_profile"])
                     + (f", ton {s['tone_now']}→{s['tone_would']} (gölge)" if s.get("tone_now") and s["tone_now"] != s["tone_would"] else ""))
    if s.get("identity_limits"):
        parts.append("kimlik sınırı " + "/".join(s["identity_limits"]) + " (tahmin)")
    if s.get("adaptive_profile") in ("on", "stopped"):
        parts.append("adaptif bitirme açık" + (", erken durdu" if s["adaptive_profile"] == "stopped" else ""))
    if s.get("correction_defects"):
        parts.append(f"kalan kusur {s['correction_defects']:.0f}"
                     + (", tekrar denenirdi: " + "/".join(s["correction_retry"]) if s.get("correction_retry") else "")
                     + " (gölge)")
    if s.get("realism_launches") and s.get("realism_load_s") is not None:
        parts.append(f"gerçekçilik süreci {s['realism_launches']:.0f} kez, model yükleme {minutes(s['realism_load_s'])}"
                     + (f", açık kalsa ~{minutes(s['realism_would_save_s'])} (tahmin)"
                        if s.get("realism_would_save_s") is not None else ""))
    if s["adaptive"] == "would-stop" and s["adaptive_saved_s"] is not None:
        parts.append(f"adaptif bütçe {minutes(s['adaptive_saved_s'])} kazandırırdı (gölge)")
    elif s["adaptive"]:
        parts.append(f"adaptif bütçe: {s['adaptive']}")
    parts += visual_parts(s)
    lines = [f"{index}. {label}: tamamlandı · " + " · ".join(parts) + "."]
    bottleneck = describe_bottlenecks(s)
    if bottleneck:
        lines.append("   " + bottleneck)
    if expected and produced and s["revision"] != expected:
        lines.append(f"   Uyarı: bu sonuç {produced} motoruyla üretildi; {revision_tag(expected)} testi sayılmaz.")
    measured = [name for name, ok in s["features"].items() if ok]
    missing = [name for name, ok in s["features"].items() if not ok]
    lines.append("   Ölçülen: " + (", ".join(measured) or "yok") + ".")
    if missing:
        lines.append("   Ölçülmedi (başlık yok): " + ", ".join(missing) + ".")
    return lines


def build_report(info: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    versions = info.get("versions") or {}
    expected = versions.get("active")
    mode = info.get("mode")
    kind = info.get("kind", "swap") if info.get("kind", "swap") in KINDS else "swap"
    mode_text = (("hızlı (standart derinlik)" if mode == "hizli" else "tam kalite (kaydedilen derinlik)") if kind == "swap"
                 else ("kaydedilen FLUX isteği aynen; mod yalnız süre sınırını değiştirir"))
    lines = ["Retake yerel test raporu (R105)",
             f"Çalışma: {info.get('run_id')} · tür: {KIND_LABELS[kind]} · mod: " + mode_text,
             "Sürümler:",
             f"- Canlı web sitesi: {versions.get('live_shell') or 'ölçülemedi'}",
             f"- Bilgisayara kurulu motor (yerel depo): {revision_tag(versions.get('installed')) or 'okunamadı'}",
             f"- Çalışan motor (çalışma başında): {revision_tag(expected) or 'okunamadı'}",
             "- Fotoğrafı üreten motor: her senaryonun satırında ayrı yazıldı.",
             ("- Sürüm sabitleme: çalışma boyunca otomatik güncelleme bekletildi; motor değişirse çalışma durur."
              if expected else "- Sürüm sabitleme: motor sürümü okunamadığı için yapılamadı."),
             *(["Not: yeniden çizimde tarayıcının yaptığı baş ölçeği seçimi ve yerel çözünürlükte yerleştirme "
                "bu raporda yoktur; yalnız motorun ürettiği en iyi aday ölçüldü."] if kind == "redraw" else []),
             "- " + flags_line(info.get("conditions")),
             ("- Tohumlar ve parametreler: her senaryonun ham motor başlıklarında (varyasyon, parametre) ve çalışma kaydında."
              if info.get("conditions") else "- Çalışma koşulları bu eski çalışmada kayıtlı değil."),
             "Senaryolar:"]
    for index, row in enumerate(rows, 1):
        lines += describe_row(index, row, expected)
    done = [row for row in rows if row.get("status") == "done"]
    total = sum(row.get("seconds") or 0 for row in rows if isinstance(row.get("seconds"), (int, float)))
    lines += ["", f"Özet: {len(rows)} senaryodan {len(done)} tanesi tamamlandı, {len(rows) - len(done)} tanesi tamamlanamadı; "
              f"toplam süre {minutes(total)}.",
              "Kimlik değeri ArcFace kosinüsüdür; yüzde benzerlik veya biyometrik kanıt değildir. "
              "Ölçülemeyen alanlar \"ölçülmedi\" yazıldı.", "",
              "--- Ham motor başlıkları (fotoğraf, dosya adı, klasör veya konum içermez) ---"]
    for row in done:
        lines.append(f"[{row['case']}]")
        lines += [f"{key}: {value}" for key, value in sorted((row.get("headers") or {}).items())]
    return "\n".join(lines) + "\n"


def run(args: argparse.Namespace, *, request=engine_request, clock=time.monotonic, sleep=time.sleep,
        root: Path | None = None, say=print, shell_fetch=None, memory=free_ram_mb) -> int:
    root = root or catalog_root()
    token = read_token()
    runs = root / "runs"
    if args.devam:
        if not re.fullmatch(RUN_ID, args.devam) or not (runs / args.devam / "run.json").is_file():
            say("Devam edilecek çalışma bulunamadı.")
            return 2
        run_dir = runs / args.devam
        info = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        if info.get("kind", "swap") not in KINDS:
            say("Devam edilecek çalışmanın türü okunamadı.")
            return 2
    else:
        kind = TUR.get(getattr(args, "tur", "degistirme") or "degistirme", "swap")
        available = {row["slug"] for row in list_cases(root, kind)}
        wanted = list(SCENARIOS) if args.senaryo == "hepsi" else [s.strip() for s in args.senaryo.split(",") if s.strip()]
        unknown = [s for s in wanted if s not in SCENARIOS]
        if unknown:
            say("Bilinmeyen senaryo: " + ", ".join(unknown) + ". Seçenekler: " + ", ".join(SCENARIOS))
            return 2
        cases = [s for s in wanted if s in available]
        if not cases:
            say("Seçilen senaryoların hiçbiri katalogda yok. Önce web uygulamasında \"Test kataloğuna kaydet\" ile bir iş başlat"
                + (" (yerel FLUX ile yeniden çizim)." if kind == "redraw" else "."))
            return 2
        state = health(request, token)
        if state is None:
            say("Yerel motora ulaşılamadı; motoru başlatıp yeniden dene.")
            return 2
        stamp = time.strftime("%Y%m%d-%H%M%S")
        for run_id in [stamp, *(f"{stamp}-{n}" for n in range(2, 10))]:
            run_dir = runs / run_id
            try:
                run_dir.mkdir(parents=True, exist_ok=False)
                break
            except FileExistsError:
                continue
        else:
            say("Çalışma klasörü oluşturulamadı; biraz sonra yeniden dene.")
            return 2
        active = state.get("quality_revision") if isinstance(state.get("quality_revision"), str) else None
        info = {"run_id": run_id, "mode": args.mod, "kind": kind, "cases": cases, "skipped": [s for s in wanted if s not in available],
                "versions": {"installed": installed_revision(), "active": active,
                             "live_shell": None if args.cevrimdisi else live_shell(shell_fetch)},
                "conditions": conditions_now(state)}
        (run_dir / "run.json").write_text(json.dumps(info, ensure_ascii=True), encoding="utf-8")
        if info["skipped"]:
            say("Katalogda olmadığı için atlandı: " + ", ".join(SCENARIOS[s] for s in info["skipped"]))
    kind = info.get("kind", "swap")
    # R116: the engine revision at the run's start is pinned; the auto-updater
    # waits while this run's hold is fresh, and a changed engine stops the run.
    pinned = info["versions"].get("active")
    last_beat = [0.0]

    def beat() -> None:
        now = time.time()
        if now - last_beat[0] >= 60:
            last_beat[0] = now
            write_hold(root, info["run_id"], pinned)

    beat()
    try:
        return _run_cases(args, info, run_dir, root, kind, pinned, beat, request=request, clock=clock, sleep=sleep,
                          say=say, memory=memory, token=token)
    finally:
        clear_hold(root, info["run_id"])


def finish_engine_job(request: Callable[..., Any], token: str, job: str | None, kind: str) -> bool:
    """R117: after Ctrl+C, ask the engine to finish the current Ultra search with
    its best verified candidate so the GPU is freed sooner. Redraw jobs have no
    search to cut short. Never raises: cancelling must always end cleanly."""
    if kind != "swap" or not job or not re.fullmatch(r"[A-Za-z0-9_-]{8,128}", job):
        return False
    try:
        code, _, _ = request(f"/api/jobs/{job}/finish", token, b"{}", "application/json", None, 10)
    except (OSError, ValueError, urllib.error.URLError, KeyboardInterrupt):
        return False
    return code == 202


def _run_cases(args: argparse.Namespace, info: dict[str, Any], run_dir: Path, root: Path, kind: str,
               pinned: Any, beat: Callable[[], None], *, request, clock, sleep, say, memory, token) -> int:
    finished = {row["case"] for row in load_rows(run_dir) if row.get("status") == "done"}
    say(f"Çalışma {info['run_id']} · {KIND_LABELS[kind]} · {len(info['cases'])} senaryo, sırayla.")
    if pinned:
        say(f"Motor sürümü bu çalışma için sabitlendi: {revision_tag(pinned)}. Çalışma bitene kadar otomatik güncelleme bekler.")
    else:
        say("Motor sürümü okunamadı; bu çalışmada sürüm sabitlenemedi.")
    for slug in info["cases"]:
        if slug in finished:
            continue
        say(f"{SCENARIOS[slug]} başlıyor…")
        gate, gate_state = wait_for_resources(request, token, clock=clock, sleep=sleep, memory=memory, say=say)
        if gate != "ready":
            append_row(run_dir, {"case": slug, "status": gate, "seconds": 0})
            if gate == "engine-unreachable":
                say("Motora ulaşılamadı; kalan senaryolar için sonra --devam ile sürdürebilirsin.")
                break
            continue
        now_revision = gate_state.get("quality_revision") if isinstance(gate_state, dict) else None
        if pinned and now_revision != pinned:
            append_row(run_dir, {"case": slug, "status": "version-changed", "seconds": 0})
            say(f"Motor sürümü çalışma başında {revision_tag(pinned)} idi, şimdi {revision_tag(now_revision) or 'okunamadı'}. "
                "Sonuçlar karışmasın diye çalışma durduruldu; yeni sürümü ölçmek için yeni bir çalışma başlat.")
            break
        beat()
        current: list[str] = []
        try:
            row = replay(slug, info["mode"], request, token, clock=clock, sleep=sleep, root=root,
                         keep_image=not args.goruntu_kaydetme, run_dir=run_dir, say=say, kind=kind, beat=beat,
                         on_job=current.append)
        except KeyboardInterrupt:
            append_row(run_dir, {"case": slug, "status": "cancelled", "seconds": 0})
            if finish_engine_job(request, token, current[-1] if current else None, kind):
                say("İptal edildi. Motora o anki aramayı en iyi doğrulanmış adayla hemen bitirmesi söylendi; "
                    f"kısa sürede boşalır. Kalan senaryolar için: -Devam {info['run_id']}")
            else:
                say("İptal edildi. Motor o anki işi bitirene kadar meşgul kalabilir; "
                    f"kalan senaryolar için: -Devam {info['run_id']}")
            return 130
        except (OSError, ValueError, urllib.error.URLError) as error:
            row = {"status": "engine-unreachable" if isinstance(error, (OSError, urllib.error.URLError)) else "rejected", "seconds": 0}
        append_row(run_dir, {"case": slug, **row})
        if row.get("status") == "done":
            record_lab(root, slug, row, info["versions"].get("active"), kind)
        say(f"  {STATUS_TEXT.get(row['status'], row['status'])}, {minutes(row.get('seconds'))}.")
    report = build_report(info, latest_rows(load_rows(run_dir), info["cases"]))
    (run_dir / "rapor.txt").write_text(report, encoding="utf-8")
    say(report)
    say("Rapor dosyası çalışma klasöründe rapor.txt olarak kaydedildi.")
    return 0


def latest_rows(rows: list[dict[str, Any]], order: list[str]) -> list[dict[str, Any]]:
    latest = {row["case"]: row for row in rows}
    return [latest[slug] for slug in order if slug in latest]


def load_side(value: str, root: Path) -> tuple[str, dict[str, dict[str, Any]]]:
    """A run id or a report text file → per-scenario summaries."""
    if re.fullmatch(RUN_ID, value) and (root / "runs" / value).is_dir():
        rows = load_rows(root / "runs" / value)
        result: dict[str, dict[str, Any]] = {}
        for row in rows:
            if row.get("status") == "done":
                result[row["case"]] = {"status": "done", "seconds": row.get("seconds"), **summarize(row.get("headers") or {})}
            else:
                result[row["case"]] = {"status": row.get("status")}
        return value, result
    text = Path(value).read_text(encoding="utf-8", errors="replace")
    return "rapor dosyası", {case: {"status": "done", "seconds": None, **summarize(headers)}
                             for case, headers in parse_report_headers(text).items()}


def verdict(delta: float | None, step: float, higher_better: bool = True) -> str:
    if delta is None:
        return "ölçülmedi"
    if abs(delta) < step:
        return "aynı"
    return "iyileşme" if (delta > 0) == higher_better else "gerileme"


def compare(before: dict[str, dict[str, Any]], after: dict[str, dict[str, Any]]) -> list[str]:
    lines = []
    pairs = [(case, case) for case in after if case in before]
    if not pairs and len(before) == 1 and len(after) == 1:
        pairs = [(next(iter(before)), next(iter(after)))]
    if not pairs:
        return ["Karşılaştırılabilir ortak senaryo yok."]
    regressions = 0
    for old_key, new_key in pairs:
        a, b = before[old_key], after[new_key]
        label = SCENARIOS.get(new_key, new_key)
        if a.get("status") != "done" or b.get("status") != "done":
            lines.append(f"- {label}: önceki {STATUS_TEXT.get(a.get('status'), a.get('status'))}, "
                         f"yeni {STATUS_TEXT.get(b.get('status'), b.get('status'))}.")
            regressions += a.get("status") == "done" and b.get("status") != "done"
            continue
        def delta(key):
            return None if a.get(key) is None or b.get(key) is None else b[key] - a[key]
        identity, nat = delta("identity"), delta("naturalness")
        seconds_a = a.get("engine_seconds") or a.get("seconds")
        seconds_b = b.get("engine_seconds") or b.get("seconds")
        time_delta = None if not seconds_a or not seconds_b else (seconds_b - seconds_a) / seconds_a
        verdicts = [verdict(identity, ID_STEP), verdict(nat, NAT_STEP),
                    verdict(time_delta, TIME_SHARE, higher_better=False)]
        regressions += "gerileme" in verdicts[:2]
        revs = f"{revision_tag(a.get('revision')) or '?'} → {revision_tag(b.get('revision')) or '?'}"
        sign = lambda v, d: "ölçülmedi" if v is None else (("+" if v >= 0 else "") + f"{v:.{d}f}").replace(".", ",")
        parts = [f"kimlik {sign(identity, 4)} ({verdicts[0]})", f"doğallık {sign(nat, 1)} ({verdicts[1]})",
                 f"süre {minutes(seconds_a)} → {minutes(seconds_b)} ({verdicts[2]})"]
        for key, name in (("ram_peak", "RAM tepe"), ("vram_peak", "VRAM tepe")):
            if a.get(key) is not None and b.get(key) is not None:
                parts.append(f"{name} {a[key]:.0f} → {b[key]:.0f} MB")
        visual, visual_regressions = visual_changes(a, b)
        parts += visual
        regressions += visual_regressions and "gerileme" not in verdicts[:2]
        lines.append(f"- {label} ({revs}): " + " · ".join(parts) + ".")
    failures = lambda side: sum(1 for row in side.values() if row.get("status") != "done")
    lines.append(f"Başarısız iş: önceki {failures(before)}/{len(before)}, yeni {failures(after)}/{len(after)}.")
    lines.append("Gerileme görülen senaryo: " + (str(regressions) if regressions else "yok") +
                 ". Tek çalışma kesin kanıt değildir; deneysel özellik bu karşılaştırmayla varsayılan yapılmaz.")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Retake yerel test laboratuvarı (R105)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("katalog")
    runner = sub.add_parser("calistir")
    runner.add_argument("--mod", choices=sorted(MODES), default="hizli")
    runner.add_argument("--tur", choices=sorted(TUR), default="degistirme",
                        help="degistirme: yüz değiştirme kaydı · cizim: yerel FLUX yeniden çizim kaydı")
    runner.add_argument("--senaryo", default="hepsi")
    runner.add_argument("--devam")
    runner.add_argument("--cevrimdisi", action="store_true", help="canlı web sürümünü sorgulama")
    runner.add_argument("--goruntu-kaydetme", action="store_true", help="sonuç PNG'lerini saklama")
    report = sub.add_parser("rapor")
    report.add_argument("--calisma", required=True)
    pair = sub.add_parser("karsilastir")
    pair.add_argument("--onceki", required=True)
    pair.add_argument("--yeni", required=True)
    args = parser.parse_args(argv)
    root = catalog_root()
    if args.command == "katalog":
        rows = list_cases(root)
        redraws = list_cases(root, "redraw")
        if not rows and not redraws:
            print("Katalog boş. Web uygulamasında fotoğrafı hazırlayıp \"Test kataloğuna kaydet\" listesinden senaryoyu seç ve işi başlat.")
        for row in rows:
            print(f"- {row['slug']}: {row['label']} · kayıt {row['captured_at']} · motor {revision_tag(row['engine_revision']) or '?'}"
                  f" · derinlik {row['depth'] or '?'} · {row['megabytes']} MB")
        for row in redraws:
            print(f"- {row['slug']} (yeniden çizim): {row['label']} · kayıt {row['captured_at']}"
                  f" · motor {revision_tag(row['engine_revision']) or '?'} · {row['megabytes']} MB")
        missing = [label for slug, label in SCENARIOS.items() if slug not in {r['slug'] for r in rows}]
        if missing:
            print("Henüz kaydedilmemiş: " + ", ".join(missing))
        if redraws:
            print("Yeniden çizim kayıtlarını oynatmak için: calistir --tur cizim")
        return 0
    if args.command == "calistir":
        return run(args, root=root)
    if args.command == "rapor":
        run_dir = root / "runs" / args.calisma
        if not re.fullmatch(RUN_ID, args.calisma) or not (run_dir / "run.json").is_file():
            print("Çalışma bulunamadı.")
            return 2
        info = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
        text = build_report(info, latest_rows(load_rows(run_dir), info.get("cases") or []))
        (run_dir / "rapor.txt").write_text(text, encoding="utf-8")
        print(text)
        return 0
    revisions = [re.fullmatch(r"r\d{2,4}", value) for value in (args.onceki, args.yeni)]
    if all(revisions):
        try:
            runs = quality_benchmark.read_runs(root / "runs.jsonl")
        except (OSError, ValueError):
            print("Test laboratuvarı kayıt dosyası okunamadı; önce en az bir çalışma tamamla.")
            return 2
        def full(tag):
            names = sorted({run["revision"] for run in runs if run["revision"].endswith("-" + tag)})
            return names[-1] if names else None
        old_name, new_name = full(args.onceki), full(args.yeni)
        if not old_name or not new_name:
            print("Bu motor sürümleri için laboratuvar kaydı yok.")
            return 2
        print(quality_benchmark.compare([run for run in runs if run.get("category") == "local-lab"], old_name, new_name))
        return 0
    try:
        name_a, before = load_side(args.onceki, root)
        name_b, after = load_side(args.yeni, root)
    except OSError:
        print("Karşılaştırılacak çalışma veya rapor dosyası okunamadı.")
        return 2
    print("Retake karşılaştırması (R105): önceki → yeni")
    if re.fullmatch(RUN_ID, args.onceki) or re.fullmatch(RUN_ID, args.yeni):
        changes = condition_changes(load_conditions(args.onceki, root), load_conditions(args.yeni, root))
        print("Koşul farkları: " + ("yok, aynı bayrak ve modellerle karşılaştırıldı." if not changes else ""))
        for line in changes:
            print("- " + line)
    print("\n".join(compare(before, after)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
