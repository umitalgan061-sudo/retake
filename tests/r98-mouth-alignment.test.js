import test from "node:test";
import assert from "node:assert/strict";
import { describeMouthAlignment, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("R98 mouth line reports the kept opening and separates jaw closure from misplacement", () => {
  const text = describeMouthAlignment("v1;full=7.8;anchor=0.5;keep=0.21", "alignment-uncertain");
  assert.match(text, /%21'i korundu \(ağız kapanmış görünüyor\)/);
  assert.match(text, /ağız bölgesi kayması 7\.8 px, üst dudak bandı kayması 0\.5 px/);
  assert.match(text, /yalnız rapor, seçimi değiştirmez/);
  assert.match(text, /ağzın kapanmasından geliyor/);
  const shifted = describeMouthAlignment("v1;full=5.2;anchor=4.9;keep=0.30", "alignment-uncertain");
  assert.doesNotMatch(shifted, /kapanmasından/);
  assert.doesNotMatch(describeMouthAlignment("v1;full=0.4;anchor=0.2;keep=0.97", "matched"), /kapanmış|kapanmasından/);
  assert.match(describeMouthAlignment("v1;full=3.0;anchor=weak;keep=unmeasured"), /zayıf eşleşti/);
  assert.equal(describeMouthAlignment("v1;status=unmeasured:small-face"), "Ağız açıklığı (motor ölçümü): ölçülemedi (small-face).");
  for (const value of ["", "full=1", "v1;status=closed-in-photo", undefined]) assert.equal(describeMouthAlignment(value), "", String(value));
});

test("R98 report carries the mouth line and the revision moved forward", () => {
  const report = buildDiagnosticReport({ headers: { "x-retake-mouth-alignment": "v1;full=6.0;anchor=0.4;keep=0.20", "x-retake-mouth-preservation": "alignment-uncertain" } });
  assert.match(report, /Ağız açıklığı \(yalnız rapor/);
  assert.match(EXPECTED_QUALITY_REVISION, /-r(9[8-9]|[1-9]\d{2,})$/);
});
