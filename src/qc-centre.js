// R140: quality-control centre. One row per check for the shown look, from
// what the engine and the browser actually measured. Pure: no network, no DOM.
// A check with no measurement reads "ölçülmedi"; nothing is assumed to pass,
// and an ArcFace cosine is never shown as a percentage likeness.
import {
  describeEyewearResidueDiagnostic, describeResources, describeToneDrift, parseHairMatch, validQualityRevision
} from "./diagnostics.js";
import { revisionState } from "./engine-status.js";

export const QC_STATUS_TEXT = Object.freeze({ ok: "tamam", warn: "uyarı", fail: "sorun", info: "bilgi", unmeasured: "ölçülmedi" });
const NATURALNESS_LABELS = { border: "kenar", tone: "ten tonu", grain: "doku", detail: "ayrıntı", light: "ışık" };
const REGION_LABELS = { eyes: "gözler", nose: "burun", mouth: "ağız", lower_face: "çene" };

const cosine = (value) => value.toFixed(4).replace(".", ",");
const row = (label, status, text) => ({ label, status, text });

function identityCheck(item) {
  if (item.touchUp) return row("Kimlik", "unmeasured", "bölgesel düzeltmeden sonra yeniden ölçülmedi");
  const final = Number.isFinite(item.similarity) ? item.similarity : null;
  if (final === null) return row("Kimlik", "unmeasured", "kimlik ölçümü gelmedi");
  const before = Number.isFinite(item.before) ? item.before : null;
  const scale = "ArcFace kosinüsü, benzerlik yüzdesi değildir";
  if (before === null) return row("Kimlik", "info", `kosinüs ${cosine(final)}; orijinal ölçülemedi (${scale})`);
  const gain = final - before;
  return row("Kimlik", gain > 0.0005 ? "ok" : "warn",
    `kosinüs ${cosine(final)}, orijinal ${cosine(before)} (${gain > 0.0005 ? "arttı" : "artmadı"}; ${scale})`);
}

function outsideCheck(item, headers) {
  const label = "Maske dışı koruma";
  if (item.touchUp) return row(label, "ok", "kaynak görünümden türetildi; pikseller yalnız orijinale doğru değişti");
  if (item.generative) {
    const measured = /^v1;candidates=(\d{1,2});changed=(\d{1,9});max=(\d{1,3})$/.exec(String(headers["x-retake-redraw-outside"] || ""));
    if (!measured) return row(label, "unmeasured", "baş kutusu dışı ölçümü gelmedi");
    return measured[2] === "0"
      ? row(label, "ok", "motor ölçtü: baş kutusu dışında değişen piksel yok")
      : row(label, "fail", `motor ölçtü: baş kutusu dışında ${measured[2]} piksel değişti`);
  }
  if (item.faceEdit && Number.isFinite(item.faceEdit.changedRatio)) {
    return row(label, "ok", "tarayıcı denetledi: yüz maskesi dışında değişen piksel yok");
  }
  return row(label, "unmeasured", "maske dışı denetim kaydı yok");
}

function detailCheck(item) {
  const gate = String(item.detailGate || "");
  if (gate === "passed") return row("Bölgesel ayrıntı", "ok", "motorun göz/burun/ağız/çene ayrıntı kontrolü geçti");
  if (gate.startsWith("failed:")) {
    const region = REGION_LABELS[gate.slice(7).split("-")[0]] || "yüz";
    return row("Bölgesel ayrıntı", "warn", `zayıf bölge: ${region}`);
  }
  return row("Bölgesel ayrıntı", "unmeasured", "ayrıntı kontrolü gelmedi");
}

function naturalnessCheck(headers) {
  const measured = new Map();
  const invalid = new Set();
  for (const part of String(headers["x-retake-naturalness-checks"] || "").split(",")) {
    const match = /^(border|tone|grain|detail|light)=(\d+(?:\.\d+)?)$/.exec(part.trim());
    if (!match) continue;
    const value = Number(match[2]);
    if (value > 100 || (measured.has(match[1]) && measured.get(match[1]) !== value)) invalid.add(match[1]);
    else measured.set(match[1], value);
  }
  for (const key of invalid) measured.delete(key);
  if (measured.size === 0) return row("Doğallık", "unmeasured", "görsel doğallık ölçümü gelmedi");
  const weak = [...measured].filter(([, value]) => value < 80);
  const text = [...measured].map(([key, value]) => `${NATURALNESS_LABELS[key]} ${Math.round(value)}/100`).join(", ");
  return row("Doğallık", weak.length ? "warn" : "ok", weak.length ? `80 altı: ${weak.map(([key]) => NATURALNESS_LABELS[key]).join(", ")} · ${text}` : text);
}

function toneCheck(headers) {
  const text = describeToneDrift(headers["x-retake-tone-drift"]);
  if (!text || /ölçülemedi/.test(text)) return row("Ten ve renk", "unmeasured", "ten ilişkisi ölçümü gelmedi");
  return row("Ten ve renk", "info", text.replace(/^Ten ilişkisi farkı \(motor ölçümü\):\s*/, "").replace(/\.$/, ""));
}

function hairCheck(headers) {
  const parsed = parseHairMatch(headers["x-retake-hair-match"]);
  if (!parsed || parsed.status === "unmeasured") return row("Saç", "unmeasured", "saç uyumu ölçümü gelmedi");
  if (parsed.status === "similar") return row("Saç", "ok", `saç referanslara benziyor (${parsed.refs} referans)`);
  const words = { tone: "açıklık", colour: "renk", coverage: "saç çizgisi/yoğunluk" };
  return row("Saç", "warn", `referanslardan farklı: ${parsed.reasons.map((reason) => words[reason]).join(", ")}`);
}

function accessoryCheck(headers) {
  const text = describeEyewearResidueDiagnostic(headers["browser-redraw-eyewear-residue"]);
  const status = /status=(residue|partial|clear|uncertain|unmeasured)/.exec(String(headers["browser-redraw-eyewear-residue"] || ""));
  if (!text || !status || status[1] === "unmeasured" || status[1] === "uncertain") {
    return row("Aksesuar kalıntısı", "unmeasured", "gözlük kalıntısı ölçümü gelmedi");
  }
  if (status[1] === "clear") return row("Aksesuar kalıntısı", "info", "belirgin gözlük çizgisi ölçülmedi; temizlendi onayı değildir");
  return row("Aksesuar kalıntısı", "warn", status[1] === "residue" ? "gözlük kalıntısı olası" : "gözlük kısmen kalmış olabilir");
}

function timeCheck(headers) {
  const total = /;total=(\d{1,6}(?:\.\d)?)$/.exec(String(headers["x-retake-stage-timing"] || ""));
  if (!total) return row("Süre", "unmeasured", "aşama süresi gelmedi");
  return row("Süre", "info", `motorda toplam ${Math.round(Number(total[1]))} sn`);
}

function resourceCheck(headers) {
  const text = describeResources(headers["x-retake-resources"]);
  if (!text) return row("GPU ve bellek", "unmeasured", "kaynak ölçümü gelmedi");
  return row("GPU ve bellek", "info", text.replace(/^Kaynaklar[^:]*:\s*/, "").replace(/\.$/, ""));
}

function revisionCheck(headers, expectedRevision) {
  const revision = validQualityRevision(headers["x-retake-quality-revision"]);
  if (!revision) return row("Kalite paketi", "unmeasured", "sonucu üreten motor sürümü gelmedi");
  const state = revisionState(revision, expectedRevision);
  return state === "older"
    ? row("Kalite paketi", "warn", `${revision}: bu web sürümünün beklediğinden eski`)
    : row("Kalite paketi", "ok", revision);
}

export function qcChecks(item, { expectedRevision = "" } = {}) {
  if (!item || typeof item !== "object") return [];
  const headers = item.diagnostics && typeof item.diagnostics === "object" ? item.diagnostics : {};
  return [
    identityCheck(item),
    outsideCheck(item, headers),
    detailCheck(item),
    naturalnessCheck(headers),
    toneCheck(headers),
    hairCheck(headers),
    accessoryCheck(headers),
    timeCheck(headers),
    resourceCheck(headers),
    revisionCheck(headers, expectedRevision)
  ];
}

export function qcSummary(rows) {
  const counts = { ok: 0, warn: 0, fail: 0, info: 0, unmeasured: 0 };
  for (const entry of rows) if (entry.status in counts) counts[entry.status] += 1;
  const parts = [];
  if (counts.fail) parts.push(`${counts.fail} sorun`);
  if (counts.warn) parts.push(`${counts.warn} uyarı`);
  if (counts.ok) parts.push(`${counts.ok} tamam`);
  if (counts.info) parts.push(`${counts.info} bilgi`);
  if (counts.unmeasured) parts.push(`${counts.unmeasured} ölçülmedi`);
  return { counts, text: parts.join(" · ") };
}
