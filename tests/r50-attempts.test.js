import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { buildDiagnosticReport, describeFinishes, describeRedrawAttempt, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";
import { advanceRedrawAttempt, redrawPhotoKey, REDRAW_ATTEMPT_PHOTOS } from "../src/generative.js";

test("each run of the same photo is a new attempt; no file name is stored", () => {
  const file = { name: "orjinal.jpg", size: 4_100_000, lastModified: 1797240000000 };
  const key = redrawPhotoKey(file);
  assert.match(key, /^p[0-9a-f]{8}$/);
  assert.equal(redrawPhotoKey({ ...file }), key, "the same photo, the same key");
  assert.notEqual(redrawPhotoKey({ ...file, size: file.size + 1 }), key);
  let saved = {};
  const attempts = [];
  for (let run = 0; run < 3; run += 1) {
    const { attempt, next } = advanceRedrawAttempt(saved, key);
    attempts.push(attempt);
    saved = next;
  }
  assert.deepEqual(attempts, [1, 2, 3], "the first counted run already draws fresh seeds");
  assert.doesNotMatch(JSON.stringify(saved), /orjinal/);
});

test("the attempt store stays small and ignores junk", () => {
  let saved = { junk: 5, "p0000000g": 1, p00000001: -1, p00000002: "x", p00000003: 0 };
  for (let i = 0; i < REDRAW_ATTEMPT_PHOTOS + 10; i += 1) {
    saved = advanceRedrawAttempt(saved, "p" + i.toString(16).padStart(8, "0")).next;
  }
  assert.equal(Object.keys(saved).length, REDRAW_ATTEMPT_PHOTOS);
  assert.ok(Object.keys(saved).every((key) => /^p[0-9a-f]{8}$/.test(key)));
  assert.equal(advanceRedrawAttempt(null, "p00000001").attempt, 1);
  assert.equal(advanceRedrawAttempt({ p00000003: 0 }, "p00000003").attempt, 1);
  assert.equal(advanceRedrawAttempt({ p00000001: 999 }, "p00000001").next.p00000001, 999);
});

test("the report names the attempt and a texture kept on purpose", () => {
  assert.match(describeRedrawAttempt("0"), /sabit ilk tohumlar/);
  assert.equal(describeRedrawAttempt("2"), "Deneme: bu fotoğrafın 2. baştan çizimi (R50'den beri); önceki denemelerden farklı, yeni tohumlarla çizildi.");
  assert.equal(describeRedrawAttempt("abc"), "");
  assert.equal(describeRedrawAttempt(undefined), "");
  const lines = describeFinishes({ "x-retake-grain-match": "kept-texture", "x-retake-grain-detail": "want=0.82" });
  assert.deepEqual(lines, ["Cilt greni (yüzün kendi ince dokusu, fotoğrafın grenine göre): yüz, baştan çizilen hedeften zaten daha dokulu; hedef üretilmiş bir çizim olduğu için yüz ona doğru pürüzsüzleştirilmedi (istenen ×0,82)."]);
  const report = buildDiagnosticReport({ headers: {
    "x-retake-grain-match": "kept-texture", "x-retake-naturalness-checks": "border=81,tone=100,grain=73,detail=98,light=100",
    "x-retake-similarity": "0.8948", "browser-redraw-head-scale": "1.114", "browser-redraw-attempt": "1" } });
  assert.match(report, /zayıf görsel ölçümler: doku 73\/100 \(baştan çizime göre; yüz çizimden daha dokulu, bilerek korundu\)/);
  assert.match(report, /Deneme: bu fotoğrafın 1\. baştan çizimi/);
});

test("the redraw sends its attempt, and the release is r50", async () => {
  const app = await readFile(new URL("../app.js", import.meta.url), "utf8");
  const sw = await readFile(new URL("../sw.js", import.meta.url), "utf8");
  assert.match(app, /const attempt = local \? nextRedrawAttempt\(targetSnapshot\.file\) : 0;/);
  assert.match(app, /consent: true, provider, candidates, imageSize, instruction, faceBounds, \.\.\.\(local \? \{ attempt \} : \{\}\),/);
  assert.match(app, /"browser-redraw-attempt": String\(attempt\)/);
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-\d{8}-r\d+$/);
  assert.match(sw, /const SHELL_CACHE = "retake-shell-v\d+";/);
});
