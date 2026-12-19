// R139: engine and GPU status centre. Turns the engine's /health answer into
// short Turkish rows. Pure: no network, no DOM. Anything the engine did not
// report reads "ölçülmedi" or "bilinmiyor"; nothing is assumed to be fine.

export const AUTO_UPDATE_TEXT = Object.freeze({
  "up-to-date": "güncel",
  "updated": "güncellendi",
  "updated-web-failed": "motor güncellendi, web dosyaları güncellenemedi",
  "rolled-back": "sorunlu sürüm geri alındı",
  "rollback-failed": "geri alma başarısız",
  "not-main": "ana dalda değil, güncellenmedi",
  "dirty-worktree": "yerel değişiklik var, güncellenmedi",
  "fetch-failed": "GitHub'a ulaşılamadı",
  "not-fast-forward": "geçmiş uyuşmuyor, güncellenmedi",
  "known-bad": "bilinen sorunlu sürüm atlandı",
  "ci-pending": "testler sürüyor, bekleniyor",
  "ci-failed": "testleri geçmeyen sürüm atlandı",
  "ci-unknown": "test sonucu okunamadı, beklendi",
  "busy": "motor meşguldü, ertelendi",
  "deferred": "ertelendi",
  "engine-offline": "motor kapalıydı",
  "manual-engine": "motor elle başlatılmış, güncelleme atlandı",
  "benchmark-running": "test koşusu sürüyordu, ertelendi",
  "locked": "başka bir güncelleme sürüyordu",
  "error": "hata",
  "low-disk": "diskte yer az, güncelleme bekletildi"
});

const BAD_UPDATES = new Set(["rollback-failed", "error", "updated-web-failed"]);
const WARN_UPDATES = new Set(["low-disk", "rolled-back", "fetch-failed", "ci-failed", "known-bad", "not-fast-forward", "dirty-worktree", "not-main"]);

// Opt-in engine behaviours that must stay off until real GPU tests (R55 §4.5).
export const EXPERIMENTAL_FLAGS = Object.freeze([
  ["persistent_realism", "kalıcı gerçekçilik süreci"],
  ["self_correction_executor", "öz düzeltme"],
  ["self_correction_regions", "bölge başına öz düzeltme"],
  ["gaze_repair", "bakış onarımı"],
  ["lip_repair", "dudak/diş tonu onarımı"],
  ["beard_repair", "sakal tonu onarımı"],
  ["expression_lock", "ifade kilidi"],
  ["scene_tone", "sahne tonu"],
  ["anatomy_first", "önce anatomi"],
  ["reference_weights", "referans ağırlıkları"],
  ["local_calibration", "yerel kalibrasyon"]
]);

const REVISION = /^portrait-quality-(\d{8})-r(\d+)$/;
const SHORT_SHA = /^[0-9a-f]{7,12}$/;

function revisionOrder(value) {
  const match = REVISION.exec(String(value || ""));
  return match ? [Number(match[1]), Number(match[2])] : null;
}

/** "current", "older", "newer" or "unknown" against the revision this web build expects. */
export function revisionState(engine, expected) {
  const have = revisionOrder(engine);
  const want = revisionOrder(expected);
  if (!have || !want) return "unknown";
  if (have[0] === want[0] && have[1] === want[1]) return "current";
  return have[0] < want[0] || (have[0] === want[0] && have[1] < want[1]) ? "older" : "newer";
}

export function relativeTime(seconds, nowMs) {
  if (!Number.isFinite(seconds) || !Number.isFinite(nowMs)) return "";
  const minutes = Math.round((nowMs / 1000 - seconds) / 60);
  if (minutes < 0) return "";
  if (minutes < 1) return "az önce";
  if (minutes < 60) return `${minutes} dk önce`;
  const hours = Math.round(minutes / 60);
  return hours < 48 ? `${hours} saat önce` : `${Math.round(hours / 24)} gün önce`;
}

const finite = (value, low, high) => Number.isFinite(value) && value >= low && value <= high;

export function describeGpu(gpu) {
  if (!gpu || gpu.measured !== true) return { value: "ölçülmedi", tone: "muted" };
  const name = /^[A-Za-z0-9 ._()-]{1,60}$/.test(gpu.name || "") ? gpu.name : "GPU";
  const total = gpu.vram_total_mb, used = gpu.vram_used_mb;
  if (!finite(total, 1, 1e6) || !finite(used, 0, total)) return { value: `${name} · VRAM ölçülmedi`, tone: "muted" };
  const parts = [`${name}`, `VRAM ${Math.round(used)}/${Math.round(total)} MB dolu`];
  if (finite(gpu.utilization, 0, 100)) parts.push(`kullanım %${Math.round(gpu.utilization)}`);
  return { value: parts.join(" · "), tone: used / total >= 0.9 ? "warn" : "ok" };
}

/** R141: free space where jobs write; the engine refuses a job below the minimum. */
export function describeDisk(free, minimum) {
  if (!finite(free, 0, 1e9)) return { value: "ölçülmedi", tone: "muted" };
  const gb = (mb) => (mb / 1024).toFixed(1).replace(".", ",") + " GB";
  if (!finite(minimum, 1, 1e6)) return { value: `${gb(free)} boş`, tone: "ok" };
  if (free < minimum) return { value: `${gb(free)} boş; iş için en az ${gb(minimum)} gerekiyor, yeni iş reddedilir`, tone: "bad" };
  return { value: `${gb(free)} boş (iş için en az ${gb(minimum)})`, tone: free < minimum * 3 ? "warn" : "ok" };
}

/** R143: the engine's background CRC check of the FaceFusion models. */
export function describeModels(summary) {
  if (!summary || typeof summary !== "object") return { value: "ölçülmedi", tone: "muted" };
  const names = (list) => (Array.isArray(list) ? list : []).filter((name) => /^[A-Za-z0-9 ._+-]{1,60}$/.test(name)).join(", ");
  const count = (value) => (Number.isInteger(value) && value >= 0 ? value : 0);
  if (summary.status === "pending") return { value: "denetim henüz yapılmadı (motor boştayken bir kez yapılır)", tone: "muted" };
  if (summary.status === "off") return { value: "denetim kapalı", tone: "muted" };
  if (summary.status === "fail") {
    const broken = [names(summary.mismatched), names(summary.unreadable)].filter(Boolean).join(", ");
    return { value: `bozuk veya okunamayan model: ${broken || "adı okunamadı"}; doğrulama aracını çalıştır`, tone: "bad" };
  }
  if (summary.status === "ok") {
    const unhashed = count(summary.unhashed);
    return { value: `${count(summary.verified)} model doğrulandı` + (unhashed ? `, ${unhashed} model doğrulanamadı (karşılaştırma dosyası yok)` : ""), tone: "ok" };
  }
  if (summary.status === "info") return { value: "karşılaştırma dosyası olmadığı için doğrulanamadı", tone: "muted" };
  return { value: "ölçülmedi", tone: "muted" };
}

export function describeAutoUpdate(update, nowMs) {
  if (!update || typeof update !== "object") return { value: "bilinmiyor", tone: "muted" };
  if (update.enabled !== true) return { value: "kapalı (motor elle güncellenir)", tone: "muted" };
  const text = AUTO_UPDATE_TEXT[update.last_result] || "henüz denetlenmedi";
  const parts = [text];
  const when = relativeTime(update.checked_at, nowMs);
  if (when) parts.push(`son denetim ${when}`);
  if (SHORT_SHA.test(update.installed || "")) parts.push(`kurulu ${update.installed.slice(0, 7)}`);
  if (Number.isInteger(update.rolled_back) && update.rolled_back > 0) parts.push(`${update.rolled_back} sorunlu sürüm engelli`);
  const tone = BAD_UPDATES.has(update.last_result) ? "bad" : WARN_UPDATES.has(update.last_result) ? "warn" : "ok";
  return { value: parts.join(" · "), tone };
}

export function enabledExperiments(health) {
  if (!health || typeof health !== "object") return [];
  return EXPERIMENTAL_FLAGS.filter(([key]) => health[key] === true).map(([, label]) => label);
}

/**
 * Rows for the status centre. `error` is the message when /health could not be
 * read; then only the connection row is shown, because nothing else is known.
 */
export function engineStatusRows(health, { expectedRevision = "", nowMs = Date.now(), error = "", remote = false,
  describeResources = null } = {}) {
  if (!health || typeof health !== "object" || health.ok !== true) {
    return [{ label: "Bağlantı", value: error || "Motora ulaşılamadı.", tone: "bad" }];
  }
  const rows = [];
  rows.push({ label: "Bağlantı", value: remote ? "eşleştirilen bilgisayardaki motor yanıt veriyor" : "bu cihazdaki motor yanıt veriyor", tone: "ok" });
  rows.push(health.cuda === true
    ? { label: "GPU hızlandırma", value: "CUDA hazır", tone: "ok" }
    : { label: "GPU hızlandırma", value: "CUDA bulunamadı; iş başlamaz", tone: "bad" });
  const revision = String(health.quality_revision || "");
  const state = revisionState(revision, expectedRevision);
  rows.push({
    label: "Kalite paketi",
    value: state === "current" ? `${revision} (bu web sürümüyle aynı)`
      : state === "newer" ? `${revision} (web sürümünden yeni; uyumlu)`
      : state === "older" ? `${revision} (eski; motorun güncellenmesi bekleniyor)`
      : "doğrulanamadı",
    tone: state === "older" ? "warn" : state === "unknown" ? "bad" : "ok"
  });
  const update = describeAutoUpdate(health.auto_update, nowMs);
  rows.push({ label: "Otomatik güncelleme", ...update });
  rows.push({ label: "GPU", ...describeGpu(health.gpu) });
  rows.push({ label: "Disk", ...describeDisk(health.disk_free_mb, health.disk_min_mb) });
  rows.push({ label: "Modeller", ...describeModels(health.model_integrity) });
  rows.push(health.busy === true
    ? { label: "Şu an", value: "bir iş çalışıyor", tone: "warn" }
    : health.busy === false ? { label: "Şu an", value: "boşta", tone: "ok" } : { label: "Şu an", value: "bilinmiyor", tone: "muted" });
  const telemetry = health.last_job_telemetry;
  if (telemetry && typeof telemetry === "object") {
    const parts = [];
    if (finite(telemetry.total_seconds, 0, 86400)) parts.push(`süre ${Math.round(telemetry.total_seconds)} sn`);
    const resources = typeof describeResources === "function" ? describeResources(telemetry.resources) : "";
    if (resources) parts.push(resources.replace(/\.$/, ""));
    rows.push({ label: "Son iş", value: parts.length ? parts.join(" · ") : "ölçülmedi", tone: parts.length ? "ok" : "muted" });
  } else {
    rows.push({ label: "Son iş", value: "bu açılıştan beri iş yok", tone: "muted" });
  }
  const experiments = enabledExperiments(health);
  rows.push(experiments.length
    ? { label: "Deneysel ayarlar", value: `açık: ${experiments.join(", ")} (GPU testi bekliyor)`, tone: "warn" }
    : { label: "Deneysel ayarlar", value: "hepsi kapalı (varsayılan)", tone: "ok" });
  if (health.local_result_recovery === true) {
    const minutes = finite(health.local_result_ttl_seconds, 1, 7 * 86400) ? Math.round(health.local_result_ttl_seconds / 60) : null;
    rows.push({ label: "Sonuç kurtarma", value: minutes ? `açık, yalnız bu bilgisayarda ${minutes} dk saklanır` : "açık, yalnız bu bilgisayarda", tone: "ok" });
  } else {
    rows.push({ label: "Sonuç kurtarma", value: "kapalı", tone: "muted" });
  }
  const personal = health.personal_model === true;
  rows.push({
    label: "Kişisel model",
    value: !personal ? "yok"
      : health.personal_model_independently_validated === true ? "var, bağımsız doğrulamadan geçti"
      : health.personal_model_mode === "trial" ? "deneme adayı: temel modelle yarışır, bağımsız doğrulanmadı"
      : "var, bağımsız doğrulanmadı",
    tone: personal && health.personal_model_independently_validated !== true ? "warn" : "ok"
  });
  return rows;
}
