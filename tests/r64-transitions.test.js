import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { describeTransitions, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("R64 transitions line names each zone, the worst one and the grain", () => {
  assert.equal(describeTransitions("v1;top=1.2;left=0.8;right=na;bottom=6.4;worst=bottom;texture=0.62"),
    "Baş kenarındaki geçişler (fotoğrafa göre renk sıçraması, Lab; 0 = fark yok; yalnız rapor): saç çizgisi 1.2, "
    + "sol yan (kulak/yanak) 0.8, sağ yan (kulak/yanak) ölçülmedi, çene-boyun 6.4; en belirgin: çene-boyun; "
    + "kenardaki cilt dokusu 0.62 kat, fotoğraftan pürüzsüz (yapay görünebilir).");
  assert.match(describeTransitions("v1;top=1.0;left=1.0;right=1.0;bottom=1.0;worst=top;texture=1.05"), /fotoğrafla benzer\.$/);
  assert.match(describeTransitions("v1;top=1.0;left=1.0;right=1.0;bottom=1.0;worst=top;texture=na"), /doku ölçülmedi\.$/);
  assert.equal(describeTransitions("v1;status=unmeasured"), "Baş kenarındaki geçişler: ölçülemedi (unmeasured).");
  for (const value of ["", "v1;top=1;left=1;right=1;bottom=1;worst=top;texture=1.00", "v1;top=1.0;worst=up"]) {
    assert.equal(describeTransitions(value), "", value);
  }
  assert.match(buildDiagnosticReport({ headers: {
    "x-retake-redraw-transitions": "v1;top=1.2;left=0.8;right=0.9;bottom=6.4;worst=bottom;texture=0.62" } }),
  /Baş kenarındaki geçişler/);
});

test("R64 release pins its revision and shell cache", async () => {
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-20261216-r(6[4-9]|[7-9]\d|[1-9]\d{2,})$/);
  const sw = await readFile(new URL("../sw.js", import.meta.url), "utf8");
  assert.match(sw, /const SHELL_CACHE = "retake-shell-v(69|[7-9]\d|[1-9]\d{2,})";/);
});
