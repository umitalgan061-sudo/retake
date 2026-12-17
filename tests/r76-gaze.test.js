import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { describeGaze, describeRedrawCheck, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("R76 gaze line names where the eyes look against the photo", () => {
  assert.equal(describeGaze("v1;photo=-0.62;1:+0.05;2:-0.55;3:na"),
    "Bakış yönü (göz beyazının iris çevresindeki dağılımından tahmin; yalnız rapor, seçimi değiştirmez): "
    + "fotoğrafta görüntünün sağına; 1. aday ileri (kameraya) bakıyor, fotoğraftan farklı; 2. aday fotoğrafa yakın; 3. aday ölçülemedi.");
  assert.equal(describeGaze("v1;status=unmeasured:photo-eyes"), "Bakış yönü (fotoğrafa göre): ölçülemedi (unmeasured:photo-eyes).");
  for (const value of ["", "v1;photo=-0.6", "v1;photo=-0.62;1:+5"]) assert.equal(describeGaze(value), "", value);
  assert.match(buildDiagnosticReport({ headers: { "x-retake-redraw-gaze": "v1;photo=+0.40;1:+0.38" } }), /Bakış yönü/);
});

test("R76 quality summary flags a gaze change only when measured", () => {
  const base = { "x-retake-edit-mode": "generative", "x-retake-generative-provider": "local",
    "x-retake-redraw-pose": "v1;photo=+0.04,-4.8,0.37,0.37;1:+0.01,+4.7,+0.02,-0.02" };
  assert.match(describeRedrawCheck({ ...base, "x-retake-redraw-gaze": "v1;photo=-0.62;1:+0.05" }), /bakış yönü fotoğraftan farklı \(tahmin\)/);
  assert.doesNotMatch(describeRedrawCheck({ ...base, "x-retake-redraw-gaze": "v1;photo=-0.62;1:-0.50" }), /bakış/);
  assert.doesNotMatch(describeRedrawCheck(base), /bakış/);
});

test("R76 release pins its revision and shell cache", async () => {
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-20261216-r(7[6-9]|[89]\d|[1-9]\d{2,})$/);
  const sw = await readFile(new URL("../sw.js", import.meta.url), "utf8");
  assert.match(sw, /const SHELL_CACHE = "retake-shell-v(79|[89]\d|[1-9]\d{2,})";/);
});
