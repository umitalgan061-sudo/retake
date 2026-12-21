// R154: the same photo, the same 25 references and the same settings gave
// byte-identical results five times on the first real GPU runs (21 Dec): every
// model step is deterministic, so a re-run repeated the same 44-minute job.
// The browser now counts earlier runs of the same inputs and asks before a
// re-run; the engine then gives the realism finalists new diffusion seeds.
// Only hashes and counts are kept in this browser (no photo, name or path).

export const RERUN_STORAGE_KEY = "retake-rerun-v1";
export const MAX_RERUN_ENTRIES = 20;
export const MAX_RERUN_ATTEMPT = 999;
const HEX = /^[a-f0-9]{64}$/;

/** A key for "the same job": photo bytes, reference set, face, depth, method and switches. */
export async function rerunInputKey(fileHash, { referenceKey, faceIndex, depth, method, judge, full } = {}) {
  if (!HEX.test(String(fileHash || "")) || !HEX.test(String(referenceKey || "")) || !Number.isInteger(faceIndex) || faceIndex < 0 ||
      typeof depth !== "string" || typeof method !== "string" || !globalThis.crypto?.subtle) return null;
  const text = JSON.stringify(["rerun-v1", fileHash, referenceKey, faceIndex, depth, method, Boolean(judge), Boolean(full)]);
  const digest = await globalThis.crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(digest), (value) => value.toString(16).padStart(2, "0")).join("");
}

/** Stored runs, oldest dropped first; anything malformed is ignored, never repaired. */
export function readRuns(text) {
  try {
    const parsed = JSON.parse(String(text || ""));
    if (!parsed || parsed.v !== 1 || !Array.isArray(parsed.runs)) return [];
    return parsed.runs.filter((run) => run && HEX.test(String(run.key || "")) && Number.isInteger(run.count) &&
      run.count >= 1 && run.count <= MAX_RERUN_ATTEMPT && typeof run.revision === "string" && run.revision.length <= 80 &&
      Number.isFinite(run.at)).slice(-MAX_RERUN_ENTRIES);
  } catch {
    return [];
  }
}

export function previousRuns(runs, key) {
  const run = Array.isArray(runs) ? runs.find((item) => item.key === key) : null;
  return run ? { count: run.count, revision: run.revision } : { count: 0, revision: "" };
}

/** The list after one more delivered run of ``key`` on ``revision``. */
export function recordRun(runs, key, revision, now) {
  if (!HEX.test(String(key || ""))) return Array.isArray(runs) ? runs : [];
  const before = previousRuns(runs, key);
  const rest = (Array.isArray(runs) ? runs : []).filter((item) => item.key !== key);
  const entry = { key, count: Math.min(MAX_RERUN_ATTEMPT, before.count + 1), revision: String(revision || "").slice(0, 80),
    at: Number.isFinite(now) ? Math.round(now) : 0 };
  return [...rest, entry].slice(-MAX_RERUN_ENTRIES);
}

export function serializeRuns(runs) {
  return JSON.stringify({ v: 1, runs: (Array.isArray(runs) ? runs : []).slice(-MAX_RERUN_ENTRIES) });
}

/**
 * What a run should do. ``attempt`` goes to the engine (0 = first run). The
 * person is asked only when the same inputs already ran on this engine version.
 */
export function rerunPlan(previous, { revision = "", supported = false } = {}) {
  const count = Number.isInteger(previous?.count) && previous.count > 0 ? Math.min(previous.count, MAX_RERUN_ATTEMPT) : 0;
  if (count === 0) return { attempt: 0, ask: false, supported: Boolean(supported) };
  const sameEngine = Boolean(revision) && previous.revision === revision;
  return { attempt: supported ? count : 0, ask: sameEngine, supported: Boolean(supported) };
}

export function rerunDialog(plan, minutes) {
  const duration = Number.isFinite(minutes) && minutes > 0 ? ` Süre yine yaklaşık ${Math.round(minutes)} dakika.` : "";
  if (plan.supported) {
    return {
      title: "Bu fotoğraf aynı ayarlarla zaten işlendi",
      message: "Aynı fotoğraf, aynı referanslar ve aynı ayarlar bu motor sürümünde daha önce çalıştırıldı; aynı girdiler aynı sonucu verir. " +
        "Bu kez gerçekçilik adımı yeni tohumlarla çalışır, böylece farklı adaylar denenir. Yüz değiştirme turları aynı kalır; " +
        "sonuç değişebilir ama daha iyi olacağı garanti değil." + duration,
      confirmLabel: "Farklı aramayla başlat",
      cancelLabel: "Vazgeç"
    };
  }
  return {
    title: "Bu fotoğraf aynı ayarlarla zaten işlendi",
    message: "Bilgisayarındaki motor henüz farklı arama yapamıyor; aynı girdiler büyük olasılıkla aynı sonucu verir. " +
      "Motor kendini güncelleyince yeni tohumlarla çalışabilecek." + duration,
    confirmLabel: "Yine de başlat",
    cancelLabel: "Vazgeç"
  };
}

export function describeRerun(value) {
  const match = /^v1;attempt=(\d{1,3});realism_seed_base=(\d{1,10})$/.exec(String(value || ""));
  if (!match) return "";
  return `Yeniden çalıştırma: aynı fotoğraf ve ayarlarla ${match[1]}. tekrar; gerçekçilik adımı yeni tohumlarla çalıştı (taban ${match[2]}). Yüz değiştirme turları ilk çalıştırmayla aynı.`;
}
