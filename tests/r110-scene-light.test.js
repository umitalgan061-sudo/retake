import test from "node:test";
import assert from "node:assert/strict";
import { describeSceneLight, buildDiagnosticReport } from "../src/diagnostics.js";

test("R110 scene light names the profile and the shadow tone choice", () => {
  assert.equal(describeSceneLight("v1;luma=60;clipped=0.00;cast=unmeasured;ring_chroma=77;profile=colour-near-face;tone_now=partial;tone_would=skip;reason=colour-near-face"),
    "Sahne ışığı (fotoğrafın kendisinden, gölge): yüzün yanında güçlü renk (saç/kıyafet). "
    + "Uyarlamalı ton seçimi ton düzeltmesini atlamayı seçerdi; motor bugünkü ayarda kaldı (kısmi ton düzeltmesi).");
  assert.equal(describeSceneLight("v1;luma=7;clipped=0.00;cast=unmeasured;ring_chroma=2;profile=low-light;tone_now=partial;tone_would=partial;reason=low-light"),
    "Sahne ışığı (fotoğrafın kendisinden, gölge): loş/gece ışığı. Uyarlamalı ton seçimi de bugünkü ayarı (kısmi ton düzeltmesi) seçerdi.");
});

test("R110 unmeasured, malformed and in the report", () => {
  assert.equal(describeSceneLight("v1;status=unmeasured"), "Sahne ışığı (motor ölçümü): ölçülemedi.");
  assert.equal(describeSceneLight("v1;profile=<x>;tone_would=full"), "");
  assert.equal(describeSceneLight(""), "");
  const report = buildDiagnosticReport({ headers: { "x-retake-scene-light": "v1;luma=54;clipped=0.00;cast=+0.0,+0.0;ring_chroma=0;profile=normal;tone_now=partial;tone_would=partial;reason=normal" } });
  assert.match(String(report.text ?? report), /Sahne ışığı \(fotoğrafın kendisinden/);
});
