import test from "node:test";
import assert from "node:assert/strict";
import { buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("R45 stop reasons and the matte-outlined seam reach the report", () => {
  const report = buildDiagnosticReport({ headers: {
    "x-retake-ultra-search-stop": "identity-level-reached",
    "x-retake-ultra-realism-stop": "identity-level-convergence",
    "x-retake-upper-seam": "applied-matte",
    "x-retake-ultra-timing": "search=12x64;total=900"
  } });
  assert.match(report, /Arama: kimlik kişinin kendi fotoğraflarının düzeyine ulaştı/);
  assert.match(report, /Gerçekçilik: kimlik fotoğraf düzeyindeydi/);
  assert.match(report, /geçiş bölgesi yüz maskesinden bulundu/);
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-\d{8}-r(4[5-9]|[5-9]\d|[1-9]\d{2,})$/);
});
