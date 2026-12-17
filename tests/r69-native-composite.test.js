import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { parseRedrawBox, nativeCompositePlan, nativeCompositeDiagnostic } from "../src/generative.js";
import { describeRedrawOutside, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

const BOX = "v1;scene=2048x1536;box=700,200,1100,760;mask=ellipse";

test("R69 reads the engine's head box and refuses malformed or outside boxes", () => {
  assert.deepEqual(parseRedrawBox(BOX), { sceneWidth: 2048, sceneHeight: 1536, left: 700, top: 200, right: 1100, bottom: 760 });
  for (const value of ["", null, "v1;scene=2048x1536;box=700,200,1100,760", "v1;scene=2048x1536;box=700,200,2100,760;mask=ellipse",
    "v1;scene=2048x1536;box=700,200,705,760;mask=ellipse", "v2;scene=2048x1536;box=700,200,1100,760;mask=ellipse"]) {
    assert.equal(parseRedrawBox(value), null, String(value));
  }
});

test("R69 replaces losslessly when the photo was sent at its own size", () => {
  const box = parseRedrawBox("v1;scene=1600x1200;box=500,100,900,600;mask=ellipse");
  const plan = nativeCompositePlan(box, { width: 1600, height: 1200 }, { width: 1600, height: 1200 },
    [{ x: 880, y: 150, width: 120, height: 150 }, { x: 10, y: 10, width: 50, height: 50 }]);
  assert.equal(plan.mode, "replace");
  assert.equal(plan.factor, 1);
  assert.deepEqual(plan.source, { x: 500, y: 100, width: 400, height: 500 });
  assert.deepEqual(plan.patch, { x: 500, y: 100, width: 400, height: 500 });
  assert.deepEqual(plan.protect, [{ x: 880, y: 150, width: 120, height: 150 }], "only faces that touch the head box");
  assert.equal(nativeCompositeDiagnostic(plan), "replace;factor=1.000;faces=1");
});

test("R69 enlarged heads become a comparison view, never the default", () => {
  const plan = nativeCompositePlan(parseRedrawBox(BOX), { width: 2048, height: 1536 }, { width: 4032, height: 3024 });
  assert.equal(plan.mode, "compare");
  assert.equal(plan.factor, 1.969);
  assert.deepEqual(plan.patch, { x: 1378, y: 394, width: 788, height: 1102 });
  assert.equal(nativeCompositeDiagnostic(plan, false), "error;factor=1.969;faces=0");
});

test("R69 does nothing when sizes do not line up", () => {
  const box = parseRedrawBox(BOX);
  assert.equal(nativeCompositePlan(null).reason, "no-box");
  assert.equal(nativeCompositePlan(box, { width: 2000, height: 1536 }, { width: 4032, height: 3024 }).reason, "size-mismatch");
  assert.equal(nativeCompositePlan(box, { width: 2048, height: 1536 }, { width: 4032, height: 2000 }).reason, "aspect");
  assert.equal(nativeCompositePlan(box, { width: 2048, height: 1536 }, { width: 1024, height: 768 }).reason, "scale");
  assert.equal(nativeCompositePlan(box, { width: 2048, height: 1536 }, { width: NaN, height: 1 }).reason, "no-size");
  assert.equal(nativeCompositeDiagnostic(nativeCompositePlan(null)), "off:no-box");
});

test("R69 report says whether the outside stayed the photo's own", () => {
  const base = { "x-retake-edit-mode": "generative", "x-retake-generative-provider": "local" };
  assert.equal(describeRedrawOutside({ ...base, "x-retake-redraw-outside": "v1;candidates=6;changed=0;max=0", "browser-redraw-native": "replace;factor=1.000;faces=0" }),
    "Maske dışı koruma: motorun kopyasında baş kutusu dışında hiçbir piksel değişmedi (6 aday); "
    + "sonuç fotoğrafın kendi çözünürlüğünde; yalnız yeniden çizilen baş yerleştirildi; nihai PNG piksel eşitliği doğrulanmadı.");
  assert.match(describeRedrawOutside({ ...base, "x-retake-redraw-outside": "v1;candidates=2;changed=14;max=60", "browser-redraw-native": "compare;factor=1.969;faces=1" }),
    /14 piksel değişti \(en büyük fark 60\/255\); bu kural ihlali; fotoğraf motora 1\.969 kat küçültülerek gönderildi; .*karşılaştırmanı bekliyor\.$/);
  assert.match(describeRedrawOutside({ ...base, "browser-redraw-native": "off:no-box" }), /motor r69'dan eski olabilir.*baş kutusunu bildirmedi/);
  assert.equal(describeRedrawOutside({ "x-retake-edit-mode": "portrait" }), "");
  assert.match(buildDiagnosticReport({ headers: { ...base, "x-retake-redraw-outside": "v1;status=unmeasured:size" } }), /motor kutu dışını ölçemedi \(unmeasured:size\)/);
});

test("R69 release pins its revision and shell cache, and the app pastes before polishing", async () => {
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-20261216-r(69|[7-9]\d|[1-9]\d{2,})$/);
  const sw = await readFile(new URL("../sw.js", import.meta.url), "utf8");
  assert.match(sw, /const SHELL_CACHE = "retake-shell-v(7[4-9]|[8-9]\d|[1-9]\d{2,})";/);
  const app = await readFile(new URL("../app.js", import.meta.url), "utf8");
  const paste = app.indexOf("planNativeRedraw(downloaded.blob");
  assert.ok(paste > app.indexOf("chooseRedrawCandidate(ranked)"), "choice is made on the engine's copy first");
  assert.ok(paste < app.indexOf("polishBlob = ranked[decision.index].blob"), "polish starts from the pasted photo");
  assert.match(app, /for \(const index of deliveryOrder\)/);
});
