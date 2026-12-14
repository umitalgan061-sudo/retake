import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { describeRoute, recommendNextStep, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("the report says which way the run went", () => {
  assert.equal(describeRoute("redraw-rejected:head-size:1.37,1.42,na"),
    "Yol: kişi önce baştan çizildi; 3 adayın hiçbirinde baş boyutu korunmadı (oranlar 1,37 · 1,42 · ölçülemedi; izin verilen 0,85–1,15), bu yüzden orijinal fotoğrafta yüz değiştirme yapıldı.");
  assert.equal(describeRoute("auto:swap:clear-input"), "Yol: Otomatik → yüz yeterince büyük ve düz olduğu için yüz değiştirme seçildi.");
  assert.match(describeRoute("redraw-failed"), /tamamlanamadı/);
  assert.equal(describeRoute(""), "");
  const report = buildDiagnosticReport({ headers: { "browser-route": "auto:swap:clear-input", "x-retake-ultra-timing": "total=1" } });
  assert.match(report, /Yol: Otomatik/);
  assert.equal(EXPECTED_QUALITY_REVISION, "portrait-quality-20261214-r47");
});

test("a swap that followed a rejected redraw is not sent back to the redraw", () => {
  const headers = { "x-retake-similarity": "0.8124", "x-retake-identity-photo-level": "0.8925",
    "x-retake-identity-sufficient": "no", "browser-input-assessment": "hard: small-face,turned" };
  const health = { generative: { providers: { local: {} } } };
  assert.match(recommendNextStep(headers, health), /Kişiyi baştan çiz/);
  assert.equal(recommendNextStep({ ...headers, "browser-route": "redraw-rejected:head-size:1.37" }, health), "");
});

test("runs start without a panel unless asked or paid", async () => {
  const app = await readFile(new URL("../app.js", import.meta.url), "utf8");
  const html = await readFile(new URL("../index.html", import.meta.url), "utf8");
  assert.match(html, /id="askBeforeRunToggle" type="checkbox" autocomplete="off">/);
  assert.doesNotMatch(html, /id="askBeforeRunToggle"[^>]*checked/);
  assert.match(app, /const quietStart = !askBeforeRun\(\) && !useOpenaiPortrait;/);
  assert.match(app, /const consent = benchmark \|\| localAutopilot \|\| quietStart \|\| await showAppDialog/);
  assert.match(app, /const consent = \(local && !askBeforeRun\(\)\) \|\|/);
});
