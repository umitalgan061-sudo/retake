import test from "node:test";
import assert from "node:assert/strict";
import { describeAdaptiveRounds, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("R102 shadow line says what stopping would have saved and what it would have lost", () => {
  const line = describeAdaptiveRounds("v1;mode=shadow;status=would-stop;at=8;verified=24;saved_rounds=16;saved_s=1152;"
    + "best_at_stop=0.7094;final=0.7094;loss=0.0000;peak_loss=0.0000;nat_loss=0.0");
  assert.equal(line, "Uyarlamalı tur bütçesi (gölge, seçimi değiştirmez): 8. doğrulanmış turda dururdu; 16 tur ve yaklaşık 19 dk kazanılırdı. "
    + "Sonraki turların seçilen adaya katkısı: kimlik 0,0000, ham kimlik tepesi 0,0000, doğallık 0,0 puan (kosinüs, yüzde değil).");
  assert.match(describeAdaptiveRounds("v1;mode=shadow;status=would-stop;at=8;verified=24;saved_rounds=16;saved_s=1152;"
    + "best_at_stop=x;final=0.7094;loss=x;peak_loss=x;nat_loss=x"), /kalite farkı ölçülmedi/);
});

test("R102 active stop, no-stop, unmeasured and malformed values", () => {
  assert.match(describeAdaptiveRounds("v1;mode=active;status=stopped;at=8;verified=8;saved_rounds=0;saved_s=0;"
    + "best_at_stop=0.7094;final=0.7094;loss=0.0000;peak_loss=0.0000;nat_loss=0.0"), /deneysel, açık.*en iyi aday korundu/);
  assert.match(describeAdaptiveRounds("v1;mode=shadow;status=no-stop;verified=24;final=0.8100;peak=0.8131"), /24 doğrulanmış turun hiçbirinde/);
  assert.match(describeAdaptiveRounds("v1;mode=shadow;status=unmeasured"), /ölçülmedi/);
  for (const bad of ["", "v1;mode=shadow;status=would-stop;at=30;verified=24;saved_rounds=0;saved_s=0;best_at_stop=x;final=x;loss=x;peak_loss=x;nat_loss=x",
    "v1;mode=shadow;status=not-applicable:standard", "<img>"]) {
    assert.equal(describeAdaptiveRounds(bad), "", bad);
  }
});

test("R102 report carries the line and the active stop reason", () => {
  const report = buildDiagnosticReport({ headers: {
    "x-retake-quality-revision": EXPECTED_QUALITY_REVISION,
    "x-retake-ultra-search-stop": "adaptive-plateau",
    "x-retake-adaptive-rounds": "v1;mode=active;status=stopped;at=8;verified=8;saved_rounds=0;saved_s=0;best_at_stop=0.7094;final=0.7094;loss=0.0000;peak_loss=0.0000;nat_loss=0.0"
  } });
  assert.match(report, /Arama: deneysel uyarlamalı tur bütçesi açık/);
  assert.match(report, /Uyarlamalı tur bütçesi \(deneysel, açık\)/);
});
