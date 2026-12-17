import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { describeRescaleShadow, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("R58 shrink shadow lists scale, identity and naturalness before and after", () => {
  assert.equal(describeRescaleShadow("v1;1:2.06>1.03@0.787>0.751~80.0>88.5;2:skip;3:1.31>na@0.690>na~na>na;better=1;natural=1"),
    "Küçültme deneyi (gölge, seçimi değiştirmez): aday 1 baş 2.06→1.03, kimlik 0.787→0.751, doğallık 80.0→88.5 · "
    + "aday 3 baş 1.31→ölçülmedi, kimlik 0.690→ölçülmedi, doğallık ölçülmedi→ölçülmedi. "
    + "Ölçek sınırına dönüp kimliği seçilen adaydan yüksek kalan ve doğallığı düşmeyen: 1; doğallığı düşmeyen: 1.");
  assert.equal(describeRescaleShadow("v1;1:skip;2:skip;better=0;natural=0"),
    "Küçültme deneyi (gölge, seçimi değiştirmez): ölçek dışı büyük baş yoktu.");
  assert.equal(describeRescaleShadow("v1;status=unmeasured"), "Küçültme deneyi (gölge, seçimi değiştirmez): ölçülemedi (unmeasured).");
  assert.equal(describeRescaleShadow("v1;status=error:MemoryError"),
    "Küçültme deneyi (gölge, seçimi değiştirmez): ölçülemedi (error:MemoryError).");
});

test("R58 shrink shadow rejects anything that is not the engine's format", () => {
  for (const value of ["", undefined, "v1;1:2.06>1.03@0.787>0.751", "v2;1:skip;better=0", "v1;1:<b>;better=0",
    "v1;status=<img>", "v1;1:2.06>1.03@0.787>0.751~80>88;better=1"]) {
    assert.equal(describeRescaleShadow(value), "", String(value));
  }
});

test("R58 report shows the shadow line, and a redraw that delivered nothing from the engine state", () => {
  const withHeader = buildDiagnosticReport({ headers: {
    "x-retake-edit-mode": "generative",
    "x-retake-redraw-rescale-shadow": "v1;1:2.06>1.03@0.787>0.751~80.0>88.5;better=1;natural=1",
  } });
  assert.match(withHeader, /Küçültme deneyi \(gölge, seçimi değiştirmez\): aday 1 baş 2\.06→1\.03/);
  const failed = buildDiagnosticReport({ headers: {}, health: { last_redraw_evidence: {
    outcome: "head-size", scales: "2.06,1.31", rescale_shadow: "v1;1:2.06>1.02@0.787>0.70~82.0>84.0;2:1.31>1.01@0.70>0.69~85.0>85.5;better=0;natural=2",
  } } });
  assert.match(failed, /Son yeniden çizim hiçbir aday teslim etmedi \(bütün başlar ölçek dışı\)\. Küçültme deneyi/);
  assert.match(failed, /last_redraw_evidence/);
  // A delivered result never borrows the engine's last evidence.
  const delivered = buildDiagnosticReport({ headers: { "x-retake-edit-mode": "generative" },
    health: { last_redraw_evidence: { outcome: "head-size", rescale_shadow: "v1;1:skip;better=0;natural=0" } } });
  assert.doesNotMatch(delivered, /Son yeniden çizim hiçbir aday/);
});

test("R58 release pins its revision and shell cache", async () => {
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-20261216-r(5[8-9]|[6-9]\d|[1-9]\d{2,})$/);
  const sw = await readFile(new URL("../sw.js", import.meta.url), "utf8");
  assert.match(sw, /const SHELL_CACHE = "retake-shell-v(6[5-9]|[7-9]\d|[1-9]\d{2,})";/);
});
