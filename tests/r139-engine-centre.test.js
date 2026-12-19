import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  engineStatusRows, revisionState, relativeTime, describeGpu, describeAutoUpdate, enabledExperiments, AUTO_UPDATE_TEXT
} from "../src/engine-status.js";
import { describeResources } from "../src/diagnostics.js";

const expected = "portrait-quality-20261216-r133";
const now = Date.UTC(2026, 11, 19, 12, 0, 0);
const health = {
  ok: true, cuda: true, quality_revision: expected, busy: false,
  auto_update: { enabled: true, last_result: "up-to-date", checked_at: now / 1000 - 600, installed: "dd112a29d4ae", rolled_back: 0 },
  gpu: { measured: true, name: "NVIDIA RTX A4000", vram_total_mb: 16376, vram_used_mb: 2100, vram_free_mb: 14276, utilization: 3, scope: "device" },
  last_job_telemetry: { resources: "v1;gpu=NVIDIA RTX A4000;vram_total=16376;vram_peak=9800;vram_mean=7000;util_mean=81;samples=40", total_seconds: 512.4 },
  local_result_recovery: true, local_result_ttl_seconds: 3600, personal_model: false
};
const byLabel = (rows) => Object.fromEntries(rows.map((row) => [row.label, row]));

test("R139 a healthy engine reads as healthy, with measured numbers only", () => {
  const rows = byLabel(engineStatusRows(health, { expectedRevision: expected, nowMs: now, describeResources }));
  assert.equal(rows["Bağlantı"].tone, "ok");
  assert.equal(rows["GPU hızlandırma"].value, "CUDA hazır");
  assert.match(rows["Kalite paketi"].value, /r133 \(bu web sürümüyle aynı\)/);
  assert.match(rows["Otomatik güncelleme"].value, /^güncel · son denetim 10 dk önce · kurulu dd112a2$/);
  assert.equal(rows["GPU"].value, "NVIDIA RTX A4000 · VRAM 2100/16376 MB dolu · kullanım %3");
  assert.equal(rows["Şu an"].value, "boşta");
  assert.match(rows["Son iş"].value, /^süre 512 sn · Kaynaklar .*VRAM tepe 9800\/16376 MB/);
  assert.equal(rows["Deneysel ayarlar"].value, "hepsi kapalı (varsayılan)");
  assert.match(rows["Sonuç kurtarma"].value, /60 dk/);
  assert.equal(rows["Kişisel model"].value, "yok");
});

test("R139 nothing unmeasured is shown as good", () => {
  const rows = byLabel(engineStatusRows({ ok: true }, { expectedRevision: expected, nowMs: now }));
  assert.equal(rows["GPU hızlandırma"].tone, "bad");
  assert.equal(rows["Kalite paketi"].value, "doğrulanamadı");
  assert.equal(rows["Otomatik güncelleme"].value, "bilinmiyor");
  assert.equal(rows["GPU"].value, "ölçülmedi");
  assert.equal(rows["Şu an"].value, "bilinmiyor");
  assert.equal(rows["Son iş"].value, "bu açılıştan beri iş yok");
  assert.equal(describeGpu({ measured: true, name: "X", vram_total_mb: 100, vram_used_mb: 500 }).value, "X · VRAM ölçülmedi");
  assert.equal(describeGpu({ measured: true, name: "<b>", vram_total_mb: 100, vram_used_mb: 95 }).tone, "warn");
  const offline = engineStatusRows(null, { error: "Eşleştirilen motora ulaşılamadı." });
  assert.deepEqual(offline, [{ label: "Bağlantı", value: "Eşleştirilen motora ulaşılamadı.", tone: "bad" }]);
});

test("R139 revision, update and experiment states are reported honestly", () => {
  assert.equal(revisionState(expected, expected), "current");
  assert.equal(revisionState("portrait-quality-20261216-r132", expected), "older");
  assert.equal(revisionState("portrait-quality-20261217-r1", expected), "newer");
  assert.equal(revisionState("garbage", expected), "unknown");
  assert.equal(describeAutoUpdate({ enabled: false }, now).value, "kapalı (motor elle güncellenir)");
  assert.equal(describeAutoUpdate({ enabled: true, last_result: "rollback-failed", checked_at: null, installed: "", rolled_back: 2 }, now).tone, "bad");
  assert.match(describeAutoUpdate({ enabled: true, last_result: "rolled-back", rolled_back: 1 }, now).value, /geri alındı · 1 sorunlu sürüm engelli/);
  assert.equal(describeAutoUpdate({ enabled: true, last_result: "made-up" }, now).value, "henüz denetlenmedi");
  for (const decision of ["up-to-date", "not-main", "dirty-worktree", "fetch-failed", "not-fast-forward", "known-bad", "ci-pending",
    "ci-failed", "ci-unknown", "busy", "deferred", "engine-offline", "manual-engine", "benchmark-running", "updated",
    "updated-web-failed", "rolled-back", "rollback-failed", "locked", "error"]) assert.ok(AUTO_UPDATE_TEXT[decision], decision);
  assert.deepEqual(enabledExperiments({ gaze_repair: true, lip_repair: "1", beard_repair: true }), ["bakış onarımı", "sakal tonu onarımı"]);
  const rows = byLabel(engineStatusRows({ ...health, gaze_repair: true, quality_revision: "portrait-quality-20261216-r130",
    personal_model: true, personal_model_mode: "trial" }, { expectedRevision: expected, nowMs: now }));
  assert.equal(rows["Deneysel ayarlar"].tone, "warn");
  assert.match(rows["Kalite paketi"].value, /eski/);
  assert.match(rows["Kişisel model"].value, /deneme adayı.*bağımsız doğrulanmadı/);
  assert.equal(relativeTime(now / 1000 - 3 * 3600, now), "3 saat önce");
  assert.equal(relativeTime(now / 1000 + 60, now), "");
});

test("R139 the auto-update decisions shown match the engine's own list", () => {
  const source = readFileSync(new URL("../tools/retake_auto_update.py", import.meta.url), "utf8");
  const block = source.slice(source.indexOf("DECISIONS = frozenset({"), source.indexOf("})", source.indexOf("DECISIONS = frozenset({")));
  const decisions = [...block.matchAll(/"([a-z-]+)"/g)].map((match) => match[1]);
  assert.ok(decisions.length >= 20);
  assert.deepEqual(decisions.filter((decision) => !AUTO_UPDATE_TEXT[decision]), []);
});

test("R139 the centre is wired to /health only and refreshes on demand", () => {
  const app = readFileSync(new URL("../app.js", import.meta.url), "utf8");
  const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
  const module = readFileSync(new URL("../src/engine-status.js", import.meta.url), "utf8");
  assert.match(html, /<details id="engineCentre"[^>]*>\s*<summary>Motor ve GPU durumu<\/summary>/);
  assert.match(readFileSync(new URL("../sw.js", import.meta.url), "utf8"), /"\.\/src\/engine-status\.js"/);
  assert.doesNotMatch(module, /fetch\(|XMLHttpRequest|document\./);
  const centre = app.slice(app.indexOf("function renderEngineCentre"), app.indexOf("function initializeEngineCentre"));
  assert.doesNotMatch(centre, /fetch\(|engineFetch/);
  assert.match(app, /state\.engineHealth = response\.ok && health && typeof health === "object" \? health : null;/);
  assert.match(app, /initializeEngineCentre\(\);/);
});
