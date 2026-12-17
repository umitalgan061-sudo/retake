import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { describeRedrawTone, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("R60 redraw tone line says the drift and whether the flag corrected it", () => {
  assert.equal(describeRedrawTone("v1;da=+3.1;db=-0.4;shift=redder;applied=0"),
    "Yeniden çizilen yüzün ten rengi (fotoğraftaki yüzün cildine göre, Lab): a +3.1, b -0.4, kırmızıya kaymış; "
    + "düzeltme uygulanmadı (deneysel bayrak kapalı).");
  assert.equal(describeRedrawTone("v1;da=+3.1;db=-0.4;shift=redder;applied=1;after=+0.6/-0.1"),
    "Yeniden çizilen yüzün ten rengi (fotoğraftaki yüzün cildine göre, Lab): a +3.1, b -0.4, kırmızıya kaymış; "
    + "düzeltildi (deneysel bayrak), düzeltme sonrası a +0.6, b -0.1.");
  assert.equal(describeRedrawTone("v1;da=+0.4;db=-0.3;shift=none;applied=0"),
    "Yeniden çizilen yüzün ten rengi (fotoğraftaki yüzün cildine göre, Lab): a +0.4, b -0.3, belirgin kayma yok; "
    + "düzeltme uygulanmadı (deneysel bayrak kapalı).");
  assert.equal(describeRedrawTone("v1;status=unmeasured"), "Yeniden çizilen yüzün ten rengi: ölçülemedi (unmeasured).");
  for (const value of ["", "v1;da=3.1;db=0;shift=redder;applied=0", "v1;da=+3.1;db=-0.4;shift=pink;applied=0"]) {
    assert.equal(describeRedrawTone(value), "", value);
  }
  assert.match(buildDiagnosticReport({ headers: { "x-retake-redraw-tone": "v1;da=+3.1;db=-0.4;shift=redder;applied=0" } }),
    /Yeniden çizilen yüzün ten rengi/);
});

test("R60 release pins its revision and shell cache", async () => {
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-20261216-r(6\d|[7-9]\d|[1-9]\d{2,})$/);
  const sw = await readFile(new URL("../sw.js", import.meta.url), "utf8");
  assert.match(sw, /const SHELL_CACHE = "retake-shell-v(6[7-9]|[7-9]\d|[1-9]\d{2,})";/);
});
