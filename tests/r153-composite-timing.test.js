import { test } from "node:test";
import assert from "node:assert/strict";
import { buildDiagnosticReport, describeCompositeTiming } from "../src/diagnostics.js";

test("R153 the composite parts are described in plain words, with files built", () => {
  const line = describeCompositeTiming("v1;blends=301.2x30/96;rescue=200.3x30/120;choose=40.1x30;geometry=12.0x30");
  assert.match(line, /^Birleştirme adımının içi \(motor ölçümü, tüm turların toplamı\): /);
  assert.match(line, /ton ve referans karışımları 301 sn ×30 \(96 dosya\)/);
  assert.match(line, /yedek kimlik adayları 200 sn ×30 \(120 dosya\)/);
  assert.match(line, /karışım seçimi \(kimlik ölçümü\) 40 sn ×30/);
});

test("R153 an empty, broken or unknown value says nothing rather than guess", () => {
  assert.equal(describeCompositeTiming("v1;status=empty"), "");
  assert.equal(describeCompositeTiming("v1;status=error:ValueError"), "");
  assert.equal(describeCompositeTiming(""), "");
  assert.equal(describeCompositeTiming("v1;other=3.0x1"), "");
  assert.equal(describeCompositeTiming("v1;blends=1x2"), "");
});

test("R153 the line goes into the copied report next to the stage timing", () => {
  const report = buildDiagnosticReport({ headers: {
    "x-retake-stage-timing": "v1;composite=673.6x24;identity=444.4x24;queue=0.0;total=2642.9",
    "x-retake-composite-timing": "v1;blends=400.0x24/72;choose=60.0x24"
  } });
  const stage = report.indexOf("Aşama süreleri");
  const parts = report.indexOf("Birleştirme adımının içi");
  assert.ok(stage >= 0 && parts > stage, report);
});
