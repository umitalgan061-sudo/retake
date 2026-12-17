import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { describeProtectedFaces, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("R62 protected faces line says whether the redraw had touched other people", () => {
  assert.equal(describeProtectedFaces("v1;faces=2;changed=34.5,0.0;restored=3"),
    "Diğer kişilerin yüzleri (2 kişi) korundu: yeniden çizim 3 adayda bu yüzlere dokunmuştu "
    + "(en çok ortalama 34.5/255 fark); fotoğrafın kendi pikselleri geri kondu.");
  assert.equal(describeProtectedFaces("v1;faces=1;changed=0.0;restored=0"),
    "Diğer kişilerin yüzleri (1 kişi) korundu: hiçbir aday bu yüzlere dokunmadı.");
  assert.equal(describeProtectedFaces("v1;status=error:ValueError"),
    "Diğer kişilerin yüzleri: koruma çalışmadı (error:ValueError); adaylar üretildiği gibi.");
  for (const value of ["", "v1;faces=0;listed=0", "v1;faces=0;listed=2", "v1;faces=1;changed=x;restored=0"]) {
    assert.equal(describeProtectedFaces(value), "", value);
  }
  assert.match(buildDiagnosticReport({ headers: { "x-retake-redraw-protected-faces": "v1;faces=1;changed=0.0;restored=0" } }),
    /Diğer kişilerin yüzleri \(1 kişi\) korundu/);
});

test("R62 the redraw request lists the other detected faces, never the chosen one", async () => {
  const app = await readFile(new URL("../app.js", import.meta.url), "utf8");
  assert.match(app, /protectFaces(?::| =) targetSnapshot\.faces\.map\(\(face, index\) => \(index === faceIndex \? null/);
  assert.match(app, /faceBounds, \.\.\.\(local \? \{ attempt \} : \{\}\),\s+protectFaces,/, "the list goes into the request");
});

test("R62 release pins its revision and shell cache", async () => {
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-20261216-r(6[2-9]|[7-9]\d|[1-9]\d{2,})$/);
  const sw = await readFile(new URL("../sw.js", import.meta.url), "utf8");
  assert.match(sw, /const SHELL_CACHE = "retake-shell-v(6[89]|[7-9]\d|[1-9]\d{2,})";/);
});
