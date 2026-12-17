import test from "node:test";
import assert from "node:assert/strict";
import { describeSelfCorrection, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("R113 lists the remaining defects, what the repair step did and the shadow plan", () => {
  assert.equal(describeSelfCorrection("v1;mode=shadow;defects=2;eyes-lowered=eyes:trigger-missed;gaze-shifted=none:no-method;would_retry=eyes;max_passes=1"),
    "Öz düzeltme (gölge): kalan kusurlar: göz kapakları alçalmış (onarım adımı kusuru görmedi); bakış kaymış (henüz onarım yöntemi yok). "
    + "Plan: göz adımı bir kez daha denenirdi; şimdilik uygulanmadı.");
  assert.equal(describeSelfCorrection("v1;mode=shadow;defects=1;beard-lighter=none:no-method;would_retry=none;max_passes=1"),
    "Öz düzeltme (gölge): kalan kusurlar: sakal açık kalmış (henüz onarım yöntemi yok). Ek onarım planlanmadı.");
  assert.equal(describeSelfCorrection("v1;mode=shadow;defects=0"), "Öz düzeltme (gölge): teslim edilen sonuçta ölçülen kusur kalmadı.");
});

test("R113 ignores malformed values and appears in the report", () => {
  for (const value of ["", "v1;defects=1", "v1;mode=shadow;defects=x", "v1;mode=shadow;defects=1;<b>=x:y", undefined])
    assert.equal(describeSelfCorrection(value), "", String(value));
  const report = buildDiagnosticReport({ headers: { "x-retake-self-correction": "v1;mode=shadow;defects=1;tone-drift=tone:tried-rejected;would_retry=none;max_passes=1" } });
  assert.match(String(report.text ?? report), /ten rengi kaymış \(onarım denendi/);
  assert.match(EXPECTED_QUALITY_REVISION, /-r(11[5-9]|1[2-9]\d|[2-9]\d{2})$/);
});
