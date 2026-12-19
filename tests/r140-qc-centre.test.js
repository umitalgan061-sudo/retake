import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { qcChecks, qcSummary, QC_STATUS_TEXT } from "../src/qc-centre.js";

const expected = "portrait-quality-20261216-r133";
const byLabel = (rows) => Object.fromEntries(rows.map((row) => [row.label, row]));

test("R140 a measured face swap reads check by check", () => {
  const item = {
    similarity: 0.8123, before: 0.4210, detailGate: "passed",
    faceEdit: { changedRatio: 0.31, meanDelta: 22.4 },
    diagnostics: {
      "x-retake-naturalness-checks": "border=91,tone=88,grain=76,detail=85,light=90",
      "x-retake-stage-timing": "v1;references=12;identity=300;total=512.4",
      "x-retake-resources": "v1;gpu=NVIDIA RTX A4000;vram_total=16376;vram_peak=9800;vram_mean=7000;util_mean=81;samples=40",
      "x-retake-quality-revision": expected,
      "x-retake-hair-match": "v1;status=differs;refs=4;reasons=tone+coverage"
    }
  };
  const rows = byLabel(qcChecks(item, { expectedRevision: expected }));
  assert.equal(rows["Kimlik"].status, "ok");
  assert.match(rows["Kimlik"].text, /kosinüs 0,8123, orijinal 0,4210 \(arttı; ArcFace kosinüsü, benzerlik yüzdesi değildir\)/);
  assert.doesNotMatch(rows["Kimlik"].text, /%/);
  assert.equal(rows["Maske dışı koruma"].status, "ok");
  assert.equal(rows["Bölgesel ayrıntı"].status, "ok");
  assert.equal(rows["Doğallık"].status, "warn");
  assert.match(rows["Doğallık"].text, /^80 altı: doku · kenar 91\/100/);
  assert.equal(rows["Saç"].status, "warn");
  assert.match(rows["Saç"].text, /açıklık, saç çizgisi\/yoğunluk/);
  assert.equal(rows["Süre"].text, "motorda toplam 512 sn");
  assert.match(rows["GPU ve bellek"].text, /VRAM tepe 9800\/16376 MB/);
  assert.equal(rows["Kalite paketi"].status, "ok");
  assert.equal(rows["Ten ve renk"].status, "unmeasured");
  assert.equal(rows["Aksesuar kalıntısı"].status, "unmeasured");
});

test("R140 nothing missing passes: an empty look is all unmeasured", () => {
  const rows = qcChecks({ diagnostics: {} }, { expectedRevision: expected });
  assert.equal(rows.length, 10);
  assert.deepEqual([...new Set(rows.map((row) => row.status))], ["unmeasured"]);
  assert.equal(qcSummary(rows).text, "10 ölçülmedi");
  assert.deepEqual(qcChecks(null), []);
  for (const status of ["ok", "warn", "fail", "info", "unmeasured"]) assert.ok(QC_STATUS_TEXT[status]);
});

test("R140 weak or broken evidence is a warning or a problem, never a pass", () => {
  const rows = byLabel(qcChecks({
    similarity: 0.40, before: 0.41, detailGate: "failed:mouth-lowtexture", generative: true,
    diagnostics: {
      "x-retake-redraw-outside": "v1;candidates=3;changed=120;max=40",
      "x-retake-quality-revision": "portrait-quality-20261216-r120",
      "x-retake-naturalness-checks": "border=200,tone=bad",
      "browser-redraw-eyewear-residue": "v1;status=residue;photo=10,12,9;candidate=8,9,7"
    }
  }, { expectedRevision: expected }));
  assert.equal(rows["Kimlik"].status, "warn");
  assert.match(rows["Kimlik"].text, /artmadı/);
  assert.equal(rows["Maske dışı koruma"].status, "fail");
  assert.match(rows["Bölgesel ayrıntı"].text, /ağız/);
  assert.equal(rows["Kalite paketi"].status, "warn");
  assert.equal(rows["Doğallık"].status, "unmeasured");
  assert.equal(rows["Aksesuar kalıntısı"].status, "warn");
  const clear = byLabel(qcChecks({ diagnostics: { "browser-redraw-eyewear-residue": "v1;status=clear" } }));
  assert.equal(clear["Aksesuar kalıntısı"].status, "info");
  assert.match(clear["Aksesuar kalıntısı"].text, /temizlendi onayı değildir/);
  assert.equal(qcSummary(Object.values(rows)).text.startsWith("1 sorun · "), true);
});

test("R140 a touched-up look is not re-scored", () => {
  const rows = byLabel(qcChecks({ similarity: 0.9, before: 0.4, touchUp: { strokes: 2, restoredShare: 0.1 }, diagnostics: {} }));
  assert.equal(rows["Kimlik"].status, "unmeasured");
  assert.match(rows["Kimlik"].text, /yeniden ölçülmedi/);
  assert.equal(rows["Maske dışı koruma"].status, "ok");
});

test("R140 the panel is rendered for the shown look without network calls", () => {
  const app = readFileSync(new URL("../app.js", import.meta.url), "utf8");
  const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
  const module = readFileSync(new URL("../src/qc-centre.js", import.meta.url), "utf8");
  assert.match(html, /<details id="qcCentre" class="qc-centre" hidden>/);
  assert.match(readFileSync(new URL("../sw.js", import.meta.url), "utf8"), /"\.\/src\/qc-centre\.js"/);
  assert.match(app, /elements\.qualityBadge\.hidden = !quality;\n  renderQcCentre\(item\);/);
  assert.doesNotMatch(module, /fetch\(|XMLHttpRequest|document\./);
  const render = app.slice(app.indexOf("function renderQcCentre"), app.indexOf("function addResult("));
  assert.doesNotMatch(render, /fetch\(|innerHTML/);
});
