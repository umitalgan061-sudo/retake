import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { describeLight, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("R66 light line names the photo's light and how the face differs", () => {
  assert.equal(describeLight("v1;side=-14.0;dL=+7.5;dside=+9.0;dvert=-1.0;dcontrast=-10.2"),
    "Yüzdeki ışık (fotoğrafa göre, Lab L; yalnız rapor): fotoğrafta ışık soldan; yüz daha aydınlık (+7.5), "
    + "yan ışık zayıf (+9.0), ışık daha düz, gölgeler silik (-10.2).");
  assert.equal(describeLight("v1;side=+2.0;dL=+1.0;dside=-12.0;dvert=+0.5;dcontrast=+9.0"),
    "Yüzdeki ışık (fotoğrafa göre, Lab L; yalnız rapor): fotoğrafta ışık önden; ışık yönü farklı (-12.0), gölgeler daha derin (+9.0).");
  assert.match(describeLight("v1;side=+20.0;dL=+1.0;dside=-1.0;dvert=+0.5;dcontrast=+1.0"), /sağdan; parlaklık, yön ve gölge fotoğrafa yakın\.$/);
  assert.equal(describeLight("v1;status=unmeasured"), "Yüzdeki ışık (fotoğrafa göre): ölçülemedi (unmeasured).");
  for (const value of ["", "v1;side=1;dL=1;dside=1;dvert=1;dcontrast=1", "v1;side=+1.0"]) {
    assert.equal(describeLight(value), "", value);
  }
  assert.match(buildDiagnosticReport({ headers: { "x-retake-redraw-light": "v1;side=+0.0;dL=+0.0;dside=+0.0;dvert=+0.0;dcontrast=+0.0" } }),
    /Yüzdeki ışık/);
});

test("R66 release pins its revision and shell cache", async () => {
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-20261216-r(6[6-9]|[7-9]\d|[1-9]\d{2,})$/);
  const sw = await readFile(new URL("../sw.js", import.meta.url), "utf8");
  assert.match(sw, /const SHELL_CACHE = "retake-shell-v(7[1-9]|[8-9]\d|[1-9]\d{2,})";/);
});
