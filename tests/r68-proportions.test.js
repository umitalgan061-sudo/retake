import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { describeProportions, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("R68 proportions line names wider, narrower and eye-span changes per candidate", () => {
  assert.equal(describeProportions("v1;photo=0.82,0.42;1:1.02,+0.01;2:1.12,-0.05;3:na;4:0.90,na"),
    "Yüz oranları (genişlik/yükseklik ve göz aralığı, fotoğrafa göre; yalnız rapor, baş ölçeği kapısı yalnız yüksekliğe bakar): "
    + "1. aday fotoğrafa yakın; 2. aday yüz 1.12 kat daha geniş/kısa, gözler daha yakın (-0.05); 3. aday ölçülmedi; 4. aday yüz 0.90 kat daha dar/uzun.");
  assert.equal(describeProportions("v1;status=unmeasured:photo-face"), "Yüz oranları (fotoğrafa göre): ölçülemedi (unmeasured:photo-face).");
  for (const value of ["", "v1;photo=0.8,0.4", "v1;photo=0.82,0.42;1:x"]) assert.equal(describeProportions(value), "", value);
  assert.match(buildDiagnosticReport({ headers: { "x-retake-redraw-proportions": "v1;photo=0.82,na;1:1.00,na" } }), /Yüz oranları/);
});

test("R68 release pins its revision and shell cache", async () => {
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-20261216-r(6[8-9]|[7-9]\d|[1-9]\d{2,})$/);
  const sw = await readFile(new URL("../sw.js", import.meta.url), "utf8");
  assert.match(sw, /const SHELL_CACHE = "retake-shell-v(7[3-9]|[8-9]\d|[1-9]\d{2,})";/);
});
