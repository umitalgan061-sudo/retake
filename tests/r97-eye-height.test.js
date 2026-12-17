import test from "node:test";
import assert from "node:assert/strict";
import { describeEyeHeight, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("R97 eye height line reports kept opening rows and the contrast disagreement", () => {
  const text = describeEyeHeight("v1;eye_r=0.58;eye_l=0.95;lowered=eye_r", "matched");
  assert.match(text, /sağ göz %58 \(kapak inmiş görünüyor\), sol göz %95\./);
  assert.match(text, /yalnız rapor, seçimi değiştirmez/);
  assert.match(text, /iki ölçüm ayrışıyor/);
  assert.doesNotMatch(describeEyeHeight("v1;eye_r=1.00;eye_l=0.98", "matched"), /ayrışıyor|inmiş/);
  assert.match(describeEyeHeight("v1;eye_r=closed-in-photo;eye_l=0.90", "closed-in-photo"), /sağ göz fotoğrafta kapalı\/dar, sol göz %90/);
  assert.equal(describeEyeHeight("v1;status=unmeasured:small-face"), "Göz açıklığı yüksekliği (motor ölçümü): ölçülemedi (small-face).");
  for (const value of ["", "eye_r=0.5", "v1;eye_r=abc", undefined]) assert.equal(describeEyeHeight(value), "", String(value));
});

test("R97 report carries the eye height line and the revision moved forward", () => {
  const report = buildDiagnosticReport({ headers: { "x-retake-eye-height": "v1;eye_r=0.60;eye_l=0.59;lowered=eye_r,eye_l", "x-retake-eye-opening": "matched" } });
  assert.match(report, /Göz açıklığı yüksekliği/);
  assert.match(EXPECTED_QUALITY_REVISION, /-r(9[7-9]|[1-9]\d{2,})$/);
});
