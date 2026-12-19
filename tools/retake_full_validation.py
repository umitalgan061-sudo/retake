"""Retake full local validation (one command, user's own computer).

    cd C:\\AI\\retake
    .\\tools\\retake_full_validation.ps1                 # check everything, no GPU job
    .\\tools\\retake_full_validation.ps1 -Calistir hizli # + replay the ready catalog scenarios

What it does, without changing settings or downloading anything:

* versions of each layer, side by side: this repository, GitHub main, the
  running local engine, the published web app (each one "ölçülmedi" when it
  cannot be read; never assumed equal);
* the existing doctor checks (engine, auto-update, GPU, disk, packages,
  models, site), reused as they are;
* CUDA and VRAM from ``nvidia-smi`` and the engine's providers;
* model integrity: every FaceFusion ``.onnx`` with a ``.hash`` file next to
  it is checked against that CRC32 (FaceFusion's own format); a model with
  no hash file is reported as unverified, not as good;
* the local test catalog: which scenarios are captured and which are missing;
* optionally replays the captured scenarios through the existing test lab
  and compares the run with the previous validation's run;
* the experimental flags the engine reports (all default off).

The report (JSON + HTML) stays under ``~/.retake/validation``. It holds no
photos, file names, local paths, EXIF, GPS, tokens or user names. Nothing is
sent anywhere except the same version reads the doctor already makes
(GitHub fetch, the web app's release marker), skipped with ``--offline``.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import benchmark_catalog as catalog  # noqa: E402
import retake_doctor as doctor  # noqa: E402

VALIDATION_VERSION = 1
FLAGS = (
    ("persistent_realism", "R118 kalıcı gerçekçilik işçisi"),
    ("self_correction_executor", "R119 öz düzeltme yürütücüsü"),
    ("gaze_repair", "R120 bakış onarımı"),
    ("lip_repair", "R121 dudak/diş tonu onarımı"),
    ("beard_repair", "R122 sakal onarımı"),
    ("scene_tone", "R123 sahneye uyarlanmış ten tonu"),
    ("anatomy_first", "R124 önce anatomi seçimi"),
    ("reference_weights", "R125 fotoğrafa göre referans ağırlıkları"),
    ("expression_lock", "R128 yeniden çizimde ifade kilidi"),
    ("self_correction_regions", "R129 bölge bazlı öz düzeltme"),
    ("local_calibration", "Yerel kalibrasyon"),
)
STATUS_TR = {"ok": "TAMAM", "warn": "UYARI", "fail": "SORUN", "info": "BİLGİ", "unmeasured": "ÖLÇÜLMEDİ"}
REVISION = re.compile(r"portrait-quality-\d{8}-r\d{1,4}")
SHELL = re.compile(r"retake-shell-v\d{1,4}")
COMMIT = re.compile(r"[0-9a-f]{40}")
FINGERPRINT = re.compile(r"[0-9a-f]{64}")
HASH = re.compile(r"[0-9a-f]{8}")
STAMP = re.compile(r"\d{8}-\d{6}")


# ------------------------------------------------------------------ pieces

from model_integrity import crc32_file, model_integrity  # noqa: E402,F401  (R143: shared with the engine)


def gpu_facts(run: Callable[[list[str], float], tuple[int, str]]) -> dict[str, Any]:
    """Name, VRAM (MiB) and driver from nvidia-smi; unmeasured when it is missing."""
    try:
        code, out = run(["nvidia-smi", "--query-gpu=name,memory.total,memory.used,memory.free,driver_version",
                         "--format=csv,noheader,nounits"], 20)
    except Exception:
        return {"status": "unmeasured", "reason": "nvidia-smi çalışmadı"}
    if code != 0 or not out.strip():
        return {"status": "unmeasured", "reason": "nvidia-smi yanıt vermedi"}
    parts = [p.strip() for p in out.strip().splitlines()[0].split(",")]
    if len(parts) < 5:
        return {"status": "unmeasured", "reason": "nvidia-smi çıktısı okunamadı"}
    def mib(value):
        try:
            return int(float(value))
        except ValueError:
            return None
    name = re.sub(r"[^A-Za-z0-9 ._()-]", "", parts[0])[:60]
    total, used, free = mib(parts[1]), mib(parts[2]), mib(parts[3])
    status = "ok" if total else "unmeasured"
    if total and total < 12000:
        status = "warn"
    return {"status": status, "name": name, "vram_total_mib": total, "vram_used_mib": used,
            "vram_free_mib": free, "driver": re.sub(r"[^0-9.]", "", parts[4])[:20]}


def versions(ctx: doctor.Context, health: dict | None) -> dict[str, Any]:
    """Each layer's version, read separately. ``None`` means not measured."""
    git = ["git", "-C", str(ctx.root)]
    def out(args):
        try:
            code, text = ctx.run([*git, *args], 20)
        except Exception:
            return None
        return text.strip() if code == 0 else None
    head = out(["rev-parse", "HEAD"])
    remote = None if ctx.offline else out(["rev-parse", "origin/main"])
    try:
        shell_match = SHELL.search((ctx.root / "sw.js").read_text(encoding="utf-8"))
    except OSError:
        shell_match = None
    engine_rev = health.get("quality_revision") if isinstance(health, dict) else None
    site_set = live_shell = None
    if not ctx.offline:
        # The release marker holds a fingerprint of the whole publish set
        # (every path + SHA-256), not a commit; compare it with this checkout's.
        try:
            status, _, body = ctx.opener(doctor.SITE_URL + "/retake-release.json", timeout=20,
                                         headers={"Cache-Control": "no-cache"})
            marker = doctor._json(body) if status == 200 else None
            value = marker.get("publishSet") if isinstance(marker, dict) else None
            site_set = value if isinstance(value, str) and FINGERPRINT.fullmatch(value) else None
        except Exception:
            site_set = None
        try:
            status, _, body = ctx.opener(doctor.SITE_URL + "/sw.js", timeout=20, headers={"Cache-Control": "no-cache"})
            found = SHELL.search(body.decode("utf-8", "replace")) if status == 200 else None
            live_shell = found.group(0) if found else None
        except Exception:
            live_shell = None
    local_set = publish_set(ctx.root)
    local_rev = doctor.expected_revision(ctx.root)
    result = {
        "repo_commit": head if head and COMMIT.fullmatch(head) else None,
        "repo_revision": local_rev if local_rev and REVISION.fullmatch(local_rev) else None,
        "repo_shell": shell_match.group(0) if shell_match else None,
        "github_main_commit": remote if remote and COMMIT.fullmatch(remote) else None,
        "engine_revision": engine_rev if isinstance(engine_rev, str) and REVISION.fullmatch(engine_rev) else None,
        "site_publish_set": site_set[:12] if site_set else None,
        "repo_publish_set": local_set[:12] if local_set else None,
        "site_shell": live_shell,
    }
    def same(a, b):
        return None if a is None or b is None else a == b
    result["repo_matches_github"] = same(result["repo_commit"], result["github_main_commit"])
    result["engine_matches_repo"] = same(result["engine_revision"], result["repo_revision"])
    result["site_shell_matches_repo"] = same(result["site_shell"], result["repo_shell"])
    result["site_matches_repo"] = same(site_set, local_set)
    return result


def publish_set(root: Path) -> str | None:
    """SHA-256 fingerprint of this checkout's web publish set, or None."""
    try:
        import verify_live_hosting
        marker = verify_live_hosting.publish_fingerprint(root)
    except Exception:
        return None
    value = marker.get("publishSet") if isinstance(marker, dict) else None
    return value if isinstance(value, str) and FINGERPRINT.fullmatch(value) else None


def auto_update_state(ctx: doctor.Context) -> dict[str, Any]:
    state = doctor._read_json(ctx.retake_dir / "auto-update.json")
    if not isinstance(state, dict) or not state.get("enabled"):
        return {"enabled": False}
    result = str(state.get("last_result") or "")
    checked = state.get("checked_at")
    minutes = max(0, int((ctx.now - checked) // 60)) if isinstance(checked, (int, float)) and not isinstance(checked, bool) else None
    return {"enabled": True, "result": result if re.fullmatch(r"[a-z-]{1,32}", result) else None, "minutes_ago": minutes}


# R145: the twelve failure cases of the reliability programme, each with its guard,
# the test that proves the guard, and what this computer shows right now.
# Nothing here simulates a failure on the user's PC; "bilgi" means the guard
# exists but this report cannot observe it, never that it was tested here.
RELIABILITY_CASES = (
    ("gpu-oom", "GPU belleği yetmezse", "FLUX belleği tek kez boşaltıp yeniden dener; gerçekçilik süreci çökerse aday atlanır, iş bozulmaz",
     "tests/test_r63_flux_oom_retry.py"),
    ("no-cuda", "CUDA yoksa", "web işi başlatmaz ve nedenini söyler; doktor uyarır", "tests/test_retake_doctor.py"),
    ("corrupt-model", "Model bozuksa", "CRC denetimi (bu araç ve motorun açılış sonrası denetimi); hiçbir model silinmez",
     "tests/test_r143_model_integrity.py"),
    ("engine-crash", "Motor çökerse", "gerçekçilik süreci yeniden başlatılır; işin hatası Türkçe döner, web yeniden bağlanmayı dener",
     "tests/test_r99_realism_crash.py"),
    ("browser-refresh", "Sayfa yenilenirse", "çıkışta onay; motorda kalan iş görünür ve durdurulabilir", "tests/r142-orphan-job.test.js"),
    ("offline", "İnternet yoksa", "uygulama kabuğu önbellekten açılır; yerel motor internet gerektirmez (eşleştirilmiş tünel gerektirir)",
     "tests/job-delivery.test.js"),
    ("half-finished", "İş yarıda kalırsa", "biten sonuç bilgisayarda sınırlı süre saklanır; indirme yeniden denenir, iş yeniden başlatılmaz",
     "tests/test_job_result_store.py"),
    ("concurrent", "Aynı anda iki iş", "tek GPU kilidi; ikinci iş 409 ile reddedilir", "tests/test_engine_server.py"),
    ("version-mismatch", "Sürümler uyuşmazsa", "web, motorun kalite paketini karşılaştırır ve eskiyse uyarır", "tests/r139-engine-centre.test.js"),
    ("failed-update", "Güncelleme başarısızsa", "yalnız testten geçmiş commit kurulur; doğrulanamazsa geri alınır ve o commit engellenir",
     "tests/test_auto_update.py"),
    ("low-disk", "Disk dolarsa", "motor işi baştan reddeder (507); güncelleme bekler", "tests/test_r141_low_disk.py"),
    ("hosting-quota", "Firebase kotası", "yayın sürüm saklama sınırına uyar; yayın iş akışı canlı dosyaları doğrular",
     "tests/firebase-hosting-storage.test.js"),
)


def _row(case: tuple[str, str, str, str], status: str, now: str) -> dict[str, Any]:
    key, label, guard, test = case
    return {"case": key, "label": label, "guard": guard, "test": test, "status": status, "now": now}


def reliability_matrix(report: dict[str, Any], health: dict | None) -> list[dict[str, Any]]:
    health = health if isinstance(health, dict) else None
    cases = {case[0]: case for case in RELIABILITY_CASES}
    v = report.get("versions") or {}
    rows: list[dict[str, Any]] = []
    gpu = (health or {}).get("gpu") if health else None
    if isinstance(gpu, dict) and gpu.get("measured") is True and isinstance(gpu.get("vram_free_mb"), (int, float)):
        low = health.get("busy") is False and gpu["vram_free_mb"] < 2000
        rows.append(_row(cases["gpu-oom"], "warn" if low else "info",
                         f"motor boştayken {round(gpu['vram_free_mb'])} MB ekran belleği boş" if low else "koruma var; bu raporda bellek taşması denenmez"))
    else:
        rows.append(_row(cases["gpu-oom"], "unmeasured", "ekran belleği okunamadı"))
    cuda = (health or {}).get("cuda") if health else None
    rows.append(_row(cases["no-cuda"], "unmeasured" if cuda is None else ("ok" if cuda else "fail"),
                     "motor okunamadı" if cuda is None else ("CUDA hazır" if cuda else "CUDA bulunamadı")))
    models = report.get("models") or {}
    model_status = {"ok": "ok", "fail": "fail", "info": "info"}.get(models.get("status"), "unmeasured")
    model_now = {"ok": f"{len(models.get('verified') or [])} model doğrulandı", "fail": "bozuk: " + ", ".join((models.get("mismatched") or []) + (models.get("unreadable") or [])),
                 "info": "karşılaştırma dosyası yok, doğrulanamadı"}.get(model_status, "denetlenmedi")
    rows.append(_row(cases["corrupt-model"], model_status, model_now))
    rows.append(_row(cases["engine-crash"], "info" if health else "fail",
                     "motor yanıt veriyor; çökme bu raporda denenmez" if health else "motor şu an yanıt vermiyor"))
    rows.append(_row(cases["browser-refresh"], "info", "web uygulamasında; bu raporda denenmez"))
    rows.append(_row(cases["offline"], "info", "web uygulamasında; bu raporda denenmez"))
    recovery = (health or {}).get("local_result_recovery") if health else None
    rows.append(_row(cases["half-finished"], "unmeasured" if recovery is None else ("ok" if recovery else "warn"),
                     "motor okunamadı" if recovery is None else ("sonuç kurtarma açık" if recovery else "sonuç kurtarma kapalı")))
    busy = (health or {}).get("busy") if health else None
    rows.append(_row(cases["concurrent"], "unmeasured" if busy is None else "info",
                     "motor okunamadı" if busy is None else ("şu an bir iş çalışıyor" if busy else "motor boşta")))
    match = v.get("engine_matches_repo")
    rows.append(_row(cases["version-mismatch"], "unmeasured" if match is None else ("ok" if match else "warn"),
                     "ölçülmedi" if match is None else ("motor depoyla aynı sürümde" if match else "motor depodan farklı sürümde")))
    update = report.get("auto_update") or {}
    result = update.get("result")
    if not update.get("enabled"):
        rows.append(_row(cases["failed-update"], "info", "otomatik güncelleme kurulu değil"))
    else:
        status = "fail" if result == "rollback-failed" else "warn" if result in ("rolled-back", "low-disk", "error") else "ok" if result else "unmeasured"
        rows.append(_row(cases["failed-update"], status, f"son karar: {result or 'yok'}"))
    free, minimum = (health or {}).get("disk_free_mb"), (health or {}).get("disk_min_mb")
    if isinstance(free, (int, float)) and isinstance(minimum, (int, float)) and minimum > 0:
        status = "fail" if free < minimum else "warn" if free < 3 * minimum else "ok"
        rows.append(_row(cases["low-disk"], status, f"{round(free)} MB boş, iş için en az {round(minimum)} MB"))
    else:
        rows.append(_row(cases["low-disk"], "unmeasured", "motor disk alanını bildirmedi"))
    site = v.get("site_matches_repo")
    rows.append(_row(cases["hosting-quota"], "unmeasured" if site is None else ("ok" if site else "warn"),
                     "ölçülmedi" if site is None else ("yayınlanan dosyalar depoyla aynı" if site else "yayınlanan dosyalar depodan farklı")))
    return rows


def catalog_state(root: Path) -> dict[str, Any]:
    swap = {row["slug"]: row for row in catalog.list_cases(root)}
    redraw = {row["slug"] for row in catalog.list_cases(root, "redraw")}
    ready = [{"slug": slug, "label": catalog.SCENARIOS[slug], "engine_revision": row.get("engine_revision"),
              "depth": row.get("depth"), "redraw": slug in redraw} for slug, row in swap.items()]
    missing = [{"slug": slug, "label": label} for slug, label in catalog.SCENARIOS.items()
               if slug not in swap and slug != "diger"]
    return {"ready": ready, "missing": missing, "redraw_only": sorted(redraw - set(swap))}


def experimental_flags(health: dict | None) -> list[dict[str, Any]]:
    if not isinstance(health, dict):
        return []
    return [{"key": key, "label": label, "on": health.get(key) is True}
            for key, label in FLAGS if key in health]


def orchestration_paths(health: dict | None) -> list[dict[str, Any]]:
    """R130: the engine's own map of editing paths (labels and flags only)."""
    block = health.get("orchestration") if isinstance(health, dict) else None
    rows = block.get("paths") if isinstance(block, dict) else None
    keep = ("id", "label", "available", "default", "external", "paid", "calibrated")
    return [{k: row.get(k) for k in keep} for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def previous_report(out_dir: Path, current: str | None = None) -> dict[str, Any] | None:
    stamps = sorted(p.name for p in out_dir.iterdir() if p.is_dir() and STAMP.fullmatch(p.name)) if out_dir.is_dir() else []
    for stamp in reversed(stamps):
        if stamp == current:
            continue
        try:
            data = json.loads((out_dir / stamp / "rapor.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            return data
    return None


def run_scenarios(mode: str, scenarios: str, offline: bool, root: Path) -> dict[str, Any]:
    """Replay the ready catalog scenarios with the existing test lab (no images kept)."""
    import retake_benchmark as lab
    runs = root / "runs"
    before = {p.name for p in runs.iterdir()} if runs.is_dir() else set()
    args = argparse.Namespace(mod=mode, senaryo=scenarios, tur="degistirme", devam=None,
                              cevrimdisi=offline, goruntu_kaydetme=True)
    code = lab.run(args, root=root)
    after = sorted(p.name for p in runs.iterdir() if p.is_dir() and p.name not in before) if runs.is_dir() else []
    run_id = after[-1] if after else None
    if run_id is None:
        return {"status": "not-run", "exit": code}
    _, summary = lab.load_side(run_id, root)
    return {"status": "done" if code == 0 else "partial", "exit": code, "run_id": run_id, "cases": summary,
            "conditions": lab.load_conditions(run_id, root)}


# R131: where the engine's time goes on this GPU, from the replayed scenarios'
# own stage timing. Measured seconds only; nothing is estimated or extrapolated.
STAGE_LABELS = {
    "references": "referanslar", "identity": "kimlik geçişi", "reinforce": "pekiştirme", "appearance": "görünüm",
    "composite": "birleştirme", "realism": "fotogerçekçilik", "measure": "ölçüm", "refine": "ince ayar",
    "realism-final": "son fotogerçekçilik", "extra": "ek finalist", "judge": "NVIDIA jürisi",
    "hold": "en az süre beklemesi", "analysis": "fotoğraf analizi", "generate": "aday üretimi",
}
STAGE_DELTA_SHARE = 0.10   # a stage change below 10 % ...
STAGE_DELTA_SECONDS = 5.0  # ... or 5 s is measurement noise, not reported


def performance_profile(cases: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Per scenario: total engine seconds, the three longest stages and their share."""
    rows = []
    for slug, case in sorted((cases or {}).items()):
        if not isinstance(case, dict):
            continue
        total = case.get("engine_seconds")
        stages = case.get("stages") if isinstance(case.get("stages"), dict) else {}
        if not isinstance(total, (int, float)) or total <= 0 or not stages:
            rows.append({"case": slug, "status": "unmeasured"})
            continue
        top = sorted(stages.items(), key=lambda item: -item[1])[:3]
        rows.append({"case": slug, "status": "measured", "total": round(float(total), 1),
                     "top": [{"stage": key, "seconds": round(value, 1), "share": round(100 * value / total)}
                             for key, value in top],
                     "unattributed": round(max(0.0, float(total) - sum(stages.values())), 1)})
    return rows


def stage_deltas(previous: dict[str, Any] | None, current: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Stage time changes against the previous validation run, above the noise limits."""
    out = []
    for slug, case in sorted((current or {}).items()):
        prior = (previous or {}).get(slug)
        if not isinstance(case, dict) or not isinstance(prior, dict):
            continue
        now, then = case.get("stages") or {}, prior.get("stages") or {}
        for key in sorted(set(now) & set(then)):
            a, b = then[key], now[key]
            if not a or abs(b - a) < STAGE_DELTA_SECONDS or abs(b - a) / a < STAGE_DELTA_SHARE:
                continue
            out.append({"case": slug, "stage": key, "before": round(a, 1), "after": round(b, 1)})
    return out


# R133: what the learned Ultra order has learned on this PC, and whether the
# held-out jobs (never used for learning) support it. Numbers only.
HOLDOUT_TR = {"insufficient": "yetersiz veri", "supported": "destekleniyor", "unproven": "kanıtlanmadı"}
ENGINE = "http://127.0.0.1:8765"
ORIGIN = "http://127.0.0.1:4173"


def calibration_state(ctx: doctor.Context) -> dict[str, Any]:
    try:
        status, _, body = ctx.opener(ENGINE + "/api/calibration", headers=doctor._pairing_headers(ctx), timeout=8)
        data = json.loads(body.decode("utf-8")) if status == 200 else None
    except Exception:  # noqa: BLE001 - an unreachable engine is reported, not fatal
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("banks"), dict):
        return {"status": "unmeasured"}
    people = []
    for entry in data["banks"].values():
        if not isinstance(entry, dict):
            continue
        holdout = entry.get("holdout") if isinstance(entry.get("holdout"), dict) else {}
        people.append({"jobs": int(entry.get("jobs") or 0), "self_tests": int(entry.get("self_tests") or 0),
                       "variants": len(entry.get("variants") or {}),
                       "holdout_jobs": int(holdout.get("jobs") or 0), "holdout_pairs": int(holdout.get("pairs") or 0),
                       "agreement": holdout.get("agreement") if isinstance(holdout.get("agreement"), (int, float)) else None,
                       "holdout_status": holdout.get("status") if holdout.get("status") in HOLDOUT_TR else "insufficient"})
    return {"status": "measured", "enabled": data.get("enabled") is True, "people": people}


def calibration_lines(state: dict[str, Any] | None) -> list[str]:
    lines = ["", "[Kalibrasyon (öğrenilmiş Ultra sırası, yalnız bu bilgisayarda)]"]
    if not state or state.get("status") != "measured":
        return lines + ["  Ölçülmedi: motordan kalibrasyon özeti alınamadı."]
    if not state.get("people"):
        return lines + ["  Henüz öğrenme yok; Ultra işleri biriktikçe sıra kişiye göre öğrenilir."]
    for index, person in enumerate(state["people"], 1):
        agreement = ("ölçülmedi" if person["agreement"] is None
                     else f"{person['agreement']:.2f}".replace(".", ","))
        lines.append(f"  Kişi {index}: öğrenme {person['jobs']} iş ({person['self_tests']} öz test), {person['variants']} varyasyon ölçüldü; "
                     f"bağımsız test {person['holdout_jobs']} iş, {person['holdout_pairs']} karşılaştırma, uyum {agreement} "
                     f"→ {HOLDOUT_TR[person['holdout_status']]}.")
    lines.append("  Uyum 0,50 rastgele düzeydir; bağımsız test işleri öğrenmeye katılmaz. Sıfırlamak için: "
                 ".\\tools\\retake_full_validation.ps1 -KalibrasyonuSifirla (eski kayıt yedeklenir).")
    return lines


def reset_calibration(ctx: doctor.Context) -> str:
    headers = {"Origin": ORIGIN, **doctor._pairing_headers(ctx)}
    try:
        status, _, body = ctx.opener(ENGINE + "/api/calibration/reset", headers=headers, data=b"", timeout=15, method="POST")
        data = json.loads(body.decode("utf-8") or "{}")
    except Exception:  # noqa: BLE001
        return "Kalibrasyon sıfırlanamadı: motora ulaşılamadı."
    if status == 409:
        return "Kalibrasyon sıfırlanmadı: motor şu anda bir fotoğrafı işliyor; iş bitince yeniden dene."
    if status != 200 or not isinstance(data, dict) or not data.get("ok"):
        return f"Kalibrasyon sıfırlanamadı (HTTP {status})."
    return {"backed-up": "Kalibrasyon sıfırlandı; eski öğrenme yedek olarak saklandı.",
            "empty": "Kalibrasyon zaten boştu; değişiklik yok.",
            "disabled": "Bu motorda öğrenilmiş sıra kapalı; değişiklik yok."}.get(data.get("result"), "Kalibrasyon sıfırlandı.")


def compare_runs(previous: dict[str, Any] | None, current: dict[str, Any] | None, root: Path) -> list[str]:
    if not current or not current.get("cases"):
        return []
    prior = (previous or {}).get("benchmark") or {}
    if not prior.get("cases"):
        return ["Karşılaştırılacak önceki doğrulama çalışması yok; bu çalışma bir sonrakinin tabanı olacak."]
    import retake_benchmark as lab
    # R132: say when the two runs were not made under the same flags/models.
    changes = catalog.condition_changes(prior.get("conditions"), current.get("conditions"))
    head = ["Koşul farkı: " + line for line in changes] if changes else ["Koşullar aynı: bayraklar ve modeller değişmedi."]
    return head + lab.compare(prior["cases"], current["cases"])


# ------------------------------------------------------------------ report

def build(ctx: doctor.Context, *, run_mode: str | None = None, scenarios: str = "hepsi",
          skip_hash: bool = False, out_dir: Path | None = None, clock=time.time) -> dict[str, Any]:
    checks = doctor.collect(ctx)
    _, health = doctor.check_engine(ctx)
    config = doctor._read_json(ctx.retake_dir / "background-config.json") or {}
    folder = str(config.get("facefusion_dir") or "")
    models_dir = Path(folder) / ".assets" / "models" if folder else None
    root = catalog.catalog_root(ctx.home)
    report: dict[str, Any] = {
        "validation_version": VALIDATION_VERSION,
        "created": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(clock())),
        "offline": ctx.offline,
        "versions": versions(ctx, health),
        "auto_update": auto_update_state(ctx),
        "engine": {"reachable": isinstance(health, dict),
                   "cuda": (health or {}).get("cuda") if isinstance(health, dict) else None,
                   "busy": (health or {}).get("busy") if isinstance(health, dict) else None},
        "gpu": gpu_facts(ctx.run),
        "models": {"status": "skipped"} if skip_hash else model_integrity(models_dir),
        "catalog": catalog_state(root),
        "flags": experimental_flags(health),
        "paths": orchestration_paths(health),
        "calibration": calibration_state(ctx) if isinstance(health, dict) else {"status": "unmeasured"},
        "doctor": [asdict(check) for check in checks],
        "benchmark": None,
        "comparison": [],
        "user_pending": [],
    }
    report["reliability"] = reliability_matrix(report, health)
    if run_mode:
        if report["engine"]["reachable"] and report["catalog"]["ready"]:
            report["benchmark"] = run_scenarios(run_mode, scenarios, ctx.offline, root)
        else:
            report["benchmark"] = {"status": "not-run",
                                   "reason": "motor yanıt vermiyor" if not report["engine"]["reachable"] else "katalog boş"}
    previous = previous_report(out_dir) if out_dir else None
    report["comparison"] = compare_runs(previous, report["benchmark"], root)
    cases = (report["benchmark"] or {}).get("cases") if isinstance(report["benchmark"], dict) else None
    report["performance"] = performance_profile(cases)
    report["stage_changes"] = stage_deltas(((previous or {}).get("benchmark") or {}).get("cases"), cases)
    if previous:
        report["previous"] = {"created": previous.get("created"),
                              "engine_revision": (previous.get("versions") or {}).get("engine_revision")}
    pending = report["user_pending"]
    if report["catalog"]["missing"]:
        pending.append("Eksik senaryoları web uygulamasında \"Test kataloğuna kaydet\" ile kaydet: "
                       + ", ".join(row["label"] for row in report["catalog"]["missing"]) + ".")
    if not run_mode:
        pending.append("Gerçek GPU ölçümü için: .\\tools\\retake_full_validation.ps1 -Calistir hizli")
    if not any(row.get("status") == "measured" for row in report["performance"]):
        pending.append("27 dakikalık işin süre dağılımı için o fotoğrafı \"Test kataloğuna kaydet\" ile kaydet ve "
                       ".\\tools\\retake_full_validation.ps1 -Calistir tam ile çalıştır; rapor aşama sürelerini GPU'da ölçer.")
    if any(flag["on"] is False for flag in report["flags"]):
        pending.append("Deneysel bayraklar kapalı; A/B için bir bayrağı açıp aynı senaryoları yeniden çalıştır "
                       "(ör. $env:RETAKE_ANATOMY_FIRST=\"1\" ile motoru yeniden başlat).")
    return report


def _yes(value: Any) -> str:
    return "ölçülmedi" if value is None else ("evet" if value else "HAYIR")


def performance_lines(report: dict[str, Any]) -> list[str]:
    """R131 sections of the text report."""
    lines: list[str] = []
    if report.get("performance"):
        def stage(name):
            return STAGE_LABELS.get(name, name)
        lines += ["", "[GPU süre dağılımı (motor ölçümü)]"]
        for row in report["performance"]:
            if row["status"] != "measured":
                lines.append(f"  {row['case']}: aşama süresi ölçülmedi")
                continue
            parts = ", ".join(f"{stage(t['stage'])} {round(t['seconds'])} sn (%{t['share']})" for t in row["top"])
            lines.append(f"  {row['case']}: toplam {round(row['total'])} sn; en uzun: {parts}"
                         + (f"; aşamaya atanmayan {round(row['unattributed'])} sn" if row["unattributed"] >= 1 else ""))
    if report.get("stage_changes"):
        lines += ["", "[Aşama süresi değişimleri (önceki doğrulamaya göre, ölçüm)]"] + [
            f"  {c['case']} · {STAGE_LABELS.get(c['stage'], c['stage'])}: {round(c['before'])} sn → {round(c['after'])} sn"
            for c in report["stage_changes"]]
    return lines


def render_text(report: dict[str, Any]) -> str:
    v = report["versions"]
    lines = [f"===== RETAKE TAM DOĞRULAMA (v{VALIDATION_VERSION}) =====",
             "Fotoğraf, dosya adı, yerel yol, jeton ve kullanıcı adı içermez.", "", "[Sürümler]"]
    short = lambda c: c[:7] if c else "ölçülmedi"
    lines += [f"  Depo:        {short(v['repo_commit'])} · {v['repo_revision'] or 'ölçülmedi'} · {v['repo_shell'] or 'ölçülmedi'}",
              f"  GitHub main: {short(v['github_main_commit'])} (depo aynı mı: {_yes(v['repo_matches_github'])})",
              f"  Motor:       {v['engine_revision'] or 'ölçülmedi'} (depoyla aynı mı: {_yes(v['engine_matches_repo'])})",
              f"  Web sitesi:  {v['site_shell'] or 'ölçülmedi'} (yayınlanan dosyalar depoyla aynı mı: {_yes(v['site_matches_repo'])}; kabuk aynı mı: {_yes(v['site_shell_matches_repo'])})"]
    a = report.get("auto_update") or {}
    if a.get("enabled"):
        title = doctor.AUTO_UPDATE_TEXT.get(a.get("result") or "", ("info", "henüz kontrol yok"))[1]
        ago = "ölçülmedi" if a.get("minutes_ago") is None else f"{a['minutes_ago']} dk önce"
        lines.append(f"  Otomatik güncelleme: son kontrol {ago} · {title}")
        if v["engine_matches_repo"] is False:
            lines.append("  Not: Motor, main'deki yeni sürümü GitHub testleri yeşil olduktan ve motor boştayken kurar; "
                         "main yeni değiştiyse bir sonraki kontrolde (en çok ~30 dk) güncellenir.")
    else:
        lines.append("  Otomatik güncelleme: kurulu değil")
    g = report["gpu"]
    lines += ["", "[GPU]", "  " + (f"{g.get('name')} · VRAM {g.get('vram_total_mib')} MiB (boş {g.get('vram_free_mib')}) · sürücü {g.get('driver')}"
                                    if g.get("status") != "unmeasured" else "ölçülmedi: " + g.get("reason", "")),
              f"  Motorda CUDA: {_yes(report['engine']['cuda'])}"]
    m = report["models"]
    lines += ["", "[Model bütünlüğü]"]
    if m.get("status") in ("skipped", "unmeasured"):
        lines.append("  ölçülmedi" + (f": {m.get('reason')}" if m.get("reason") else " (atlandı)"))
    else:
        lines.append(f"  {len(m['verified'])} doğrulandı, {len(m['mismatched'])} UYUŞMUYOR, {len(m['unhashed'])} karşılaştırma dosyası yok"
                     + (f", {len(m['unreadable'])} okunamadı" if m["unreadable"] else ""))
        if m["mismatched"]:
            lines.append("  Bozuk olabilir: " + ", ".join(m["mismatched"]))
    c = report["catalog"]
    lines += ["", "[Test kataloğu]",
              "  Hazır: " + (", ".join(row["label"] for row in c["ready"]) or "yok"),
              "  Eksik: " + (", ".join(row["label"] for row in c["missing"]) or "yok")]
    if report["flags"]:
        lines += ["", "[Deneysel bayraklar]"] + [f"  {'AÇIK ' if f['on'] else 'kapalı'} {f['label']}" for f in report["flags"]]
    if report.get("paths"):
        def tags(p):
            out = ["varsayılan" if p["default"] else "isteğe bağlı"]
            if p["external"]:
                out.append("dışarı gönderir")
            if p["paid"]:
                out.append("ücretli")
            out.append("kalibre edildi" if p["calibrated"] else "GPU kalibrasyonu yok")
            return ", ".join(out)
        lines += ["", "[Düzenleme yolları]"] + [
            f"  {'var ' if p['available'] else 'yok '} {p['label']} ({tags(p)})" for p in report["paths"]]
    if report.get("calibration"):
        lines += calibration_lines(report["calibration"])
    b = report.get("benchmark")
    if b:
        lines += ["", "[Senaryo çalıştırma]"]
        if b.get("status") == "not-run":
            lines.append("  çalıştırılmadı: " + str(b.get("reason") or f"çıkış {b.get('exit')}"))
        else:
            lines.append(f"  çalışma {b.get('run_id')} · {len(b.get('cases') or {})} senaryo")
            for slug, row in (b.get("cases") or {}).items():
                label = catalog.SCENARIOS.get(slug, slug)
                if row.get("status") != "done":
                    lines.append(f"  - {label}: {row.get('status')}")
                    continue
                def num(key, fmt):
                    return "ölçülmedi" if row.get(key) is None else format(row[key], fmt)
                lines.append(f"  - {label}: kimlik {num('identity', '.4f')} · doğallık {num('naturalness', '.1f')} · "
                             f"süre {num('engine_seconds', '.0f')} sn · VRAM tepe {num('vram_peak', '.0f')} MB · RAM tepe {num('ram_peak', '.0f')} MB")
    lines += performance_lines(report)
    if report.get("reliability"):
        lines += ["", "[Güvenilirlik (12 durum; koruma ve bu bilgisayardaki durum)]"]
        lines += [f"  {STATUS_TR.get(r['status'], r['status'])} {r['label']}: {r['now']} · koruma: {r['guard']}" for r in report["reliability"]]
    if report["comparison"]:
        lines += ["", "[Önceki doğrulamayla karşılaştırma]"] + ["  " + line for line in report["comparison"]]
    problems = [d for d in report["doctor"] if d["status"] in ("fail", "warn")]
    lines += ["", f"[Tanı] {sum(d['status'] == 'ok' for d in report['doctor'])} tamam, "
                  f"{sum(d['status'] == 'warn' for d in report['doctor'])} uyarı, {sum(d['status'] == 'fail' for d in report['doctor'])} sorun"]
    lines += [f"  {STATUS_TR[d['status']]} [{d['area']}] {d['title']}" for d in problems]
    if report["user_pending"]:
        lines += ["", "[Senin yapman gerekenler]"] + [f"  - {item}" for item in report["user_pending"]]
    lines += ["", "Not: Bu araç ayar değiştirmez, model indirmez; kimlik benzerliği (ArcFace kosinüsü) yüzde değildir.",
              "===== RAPOR SONU ====="]
    return "\n".join(lines) + "\n"


def render_html(report: dict[str, Any]) -> str:
    body = html.escape(render_text(report))
    return ("<!DOCTYPE html><html lang=\"tr\"><head><meta charset=\"utf-8\"><title>Retake doğrulama raporu</title>"
            "<style>body{font:14px/1.5 system-ui,sans-serif;margin:24px;background:#111;color:#eee}"
            "pre{white-space:pre-wrap}</style></head><body><h1>Retake doğrulama raporu</h1><pre>"
            + body + "</pre></body></html>\n")


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Retake tam yerel doğrulama")
    parser.add_argument("--root", type=Path, default=TOOLS.parent)
    parser.add_argument("--home", type=Path, default=Path.home())
    parser.add_argument("--windows-facts", type=Path)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--run", choices=("hizli", "tam"))
    parser.add_argument("--scenarios", default="hepsi")
    parser.add_argument("--skip-model-hash", action="store_true")
    parser.add_argument("--reset-calibration", action="store_true")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    windows = doctor._read_json(args.windows_facts) if args.windows_facts else {}
    ctx = doctor.Context(root=args.root.resolve(), home=args.home, opener=doctor.default_opener,
                         run=doctor.default_runner, windows=windows or {}, offline=args.offline)
    out_dir = args.home / ".retake" / "validation"
    if args.reset_calibration:
        print(reset_calibration(ctx))
    report = build(ctx, run_mode=args.run, scenarios=args.scenarios, skip_hash=args.skip_model_hash, out_dir=out_dir)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    target = out_dir / stamp
    target.mkdir(parents=True, exist_ok=True)
    (target / "rapor.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    (target / "rapor.html").write_text(render_html(report), encoding="utf-8")
    text = render_text(report)
    try:
        sys.stdout.write(text)
    except UnicodeEncodeError:
        sys.stdout.write(text.encode("ascii", "replace").decode("ascii"))
    print(f"Rapor klasörü: %USERPROFILE%\\.retake\\validation\\{stamp} (rapor.json, rapor.html)")
    failed = any(d["status"] == "fail" for d in report["doctor"]) or report["models"].get("status") == "fail"
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
