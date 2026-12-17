import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { describeMultiMetric, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("R59 multi-metric line names the three-metric pick and today's choice", () => {
  assert.equal(describeMultiMetric("v1;used=1;pick=2;agree=0;metrics=identity,scale,naturalness;1:0.820,1.14,80.0;2:0.810,1.01,90.0"),
    "Çok ölçütlü seçim (gölge, seçimi değiştirmez; ölçütler: kimlik, baş ölçeği, doğallık): aday 2 (kimlik 0.810, baş 1.01, doğallık 90.0) — "
    + "bugünkü seçim aday 1 (kimlik 0.820, baş 1.14, doğallık 80.0).");
  assert.equal(describeMultiMetric("v1;used=1;pick=1;agree=1;metrics=identity,scale;1:0.820,1.02,na"),
    "Çok ölçütlü seçim (gölge, seçimi değiştirmez; ölçütler: kimlik, baş ölçeği): aday 1 (kimlik 0.820, baş 1.02, doğallık ölçülmedi) — bugünkü seçimle aynı.");
  assert.equal(describeMultiMetric("v1;status=unmeasured"), "Çok ölçütlü seçim (gölge, seçimi değiştirmez): ölçülemedi (unmeasured).");
});

test("R59 multi-metric rejects other formats", () => {
  for (const value of ["", undefined, "v1;used=1;pick=3;agree=0;metrics=identity;1:0.820,1.14,80.0",
    "v1;used=1;pick=1;agree=1;metrics=evil;1:0.820,1.14,80.0", "v1;status=<b>"]) {
    assert.equal(describeMultiMetric(value), "", String(value));
  }
  const report = buildDiagnosticReport({ headers: { "x-retake-redraw-multi-metric": "v1;used=1;pick=1;agree=1;metrics=identity;1:0.820,1.02,na" } });
  assert.match(report, /Çok ölçütlü seçim \(gölge/);
});

test("R59 release pins its revision and shell cache", async () => {
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-20261216-r(59|[6-9]\d|[1-9]\d{2,})$/);
  const sw = await readFile(new URL("../sw.js", import.meta.url), "utf8");
  assert.match(sw, /const SHELL_CACHE = "retake-shell-v(6[6-9]|[7-9]\d|[1-9]\d{2,})";/);
});
