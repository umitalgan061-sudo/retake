import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { describePose, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("R65 pose line names turn, tilt and expression differences per candidate", () => {
  assert.equal(describePose("v1;photo=+0.05,-2.1,0.38,0.36;1:+0.01,+1.0,+0.02,-0.01;2:na;3:-0.09,+6.0,+0.07,+0.05"),
    "Baş açısı ve ifade (fotoğrafa göre, 5 yüz noktasından; yalnız rapor, seçimi değiştirmez): 1. aday fotoğrafa yakın; "
    + "2. aday ölçülmedi; 3. aday baş sola daha dönük, 6° farklı eğik, ağız daha geniş, göz-ağız mesafesi uzun.");
  assert.equal(describePose("v1;status=unmeasured:no-landmarks"), "Baş açısı ve ifade (fotoğrafa göre): ölçülemedi (unmeasured:no-landmarks).");
  for (const value of ["", "v1;photo=0.05,1,0.3,0.3", "v1;photo=+0.05,-2.1,0.38,0.36;1:+1,+1,+1,+1"]) {
    assert.equal(describePose(value), "", value);
  }
  assert.match(buildDiagnosticReport({ headers: { "x-retake-redraw-pose": "v1;photo=+0.00,+0.0,0.30,0.40;1:+0.00,+0.0,+0.00,+0.00" } }),
    /Baş açısı ve ifade/);
});

test("R65 release pins its revision and shell cache", async () => {
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-20261216-r(6[5-9]|[7-9]\d|[1-9]\d{2,})$/);
  const sw = await readFile(new URL("../sw.js", import.meta.url), "utf8");
  assert.match(sw, /const SHELL_CACHE = "retake-shell-v(7\d|[8-9]\d|[1-9]\d{2,})";/);
});
