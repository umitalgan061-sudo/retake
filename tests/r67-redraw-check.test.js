import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { describeRedrawCheck, buildDiagnosticReport } from "../src/diagnostics.js";

const LOCAL = { "x-retake-edit-mode": "generative", "x-retake-generative-provider": "local" };
const CALM = {
  ...LOCAL,
  "x-retake-redraw-tone": "v1;da=+0.5;db=-0.2;shift=none;applied=0",
  "x-retake-redraw-transitions": "v1;top=1.0;left=0.8;right=0.9;bottom=1.2;worst=bottom;texture=1.02",
  "x-retake-redraw-pose": "v1;photo=+0.05,-2.1,0.38,0.36;1:+0.01,+1.0,+0.02,-0.01",
  "x-retake-redraw-light": "v1;side=-14.0;dL=+1.0;dside=+2.0;dvert=-1.0;dcontrast=-2.0",
  "x-retake-redraw-proportions": "v1;photo=0.82,0.42;1:1.02,+0.01"
};

test("R67 summary says close to the photo when every check is calm", () => {
  assert.equal(describeRedrawCheck(CALM),
    "Otomatik kalite özeti (teslim edilen yeniden çizim, yalnız rapor; kimlik puanı bunları içermez): ölçülen boyutlarda fotoğrafa yakın.");
});

test("R67 summary gathers every difference and names what was not measured", () => {
  const line = describeRedrawCheck({
    ...CALM,
    "x-retake-redraw-tone": "v1;da=+3.4;db=+0.2;shift=redder;applied=0",
    "x-retake-redraw-transitions": "v1;top=1.0;left=0.8;right=0.9;bottom=6.4;worst=bottom;texture=0.62",
    "x-retake-redraw-pose": "v1;status=unmeasured:no-landmarks",
    "x-retake-redraw-light": "v1;side=-14.0;dL=+7.0;dside=+9.0;dvert=-1.0;dcontrast=-10.0"
  });
  assert.equal(line, "Otomatik kalite özeti (teslim edilen yeniden çizim, yalnız rapor; kimlik puanı bunları içermez): "
    + "fotoğraftan farklı: ten rengi kırmızıya kaymış, çene-boyun kenarında renk sıçraması (6.4), kenarda cilt fotoğraftan pürüzsüz, "
    + "yüz daha aydınlık, yan ışık fotoğraftan farklı, ışık daha düz; ölçülemeyen: baş açısı/ifade.");
  assert.match(describeRedrawCheck({ ...CALM, "x-retake-redraw-proportions": "v1;photo=0.82,0.42;1:1.12,-0.05" }),
    /yüz oranı değişmiş \(1\.12 kat\), göz aralığı değişmiş\.$/);
  assert.match(describeRedrawCheck({ ...CALM, "x-retake-redraw-proportions": "" }), /ölçülemeyen: yüz oranları\.$/);
  assert.match(describeRedrawCheck({ ...CALM, "x-retake-redraw-pose": "v1;photo=+0.05,-2.1,0.38,0.36;1:-0.09,+6.0,+0.07,+0.00" }),
    /baş fotoğraftan farklı yöne dönük \(-0\.09\), baş 6° farklı eğik, ifade \(ağız\) değişmiş\./);
});

test("R67 summary is honest about older engines and silent outside local redraw", () => {
  assert.equal(describeRedrawCheck(LOCAL),
    "Otomatik kalite özeti (yeniden çizim): ölçülemedi (ten rengi, baş kenarı, baş açısı/ifade, ışık, yüz oranları); motor r66'dan eski olabilir.");
  assert.equal(describeRedrawCheck({}), "");
  assert.equal(describeRedrawCheck({ ...CALM, "x-retake-generative-provider": "gemini" }), "");
  assert.match(buildDiagnosticReport({ headers: CALM }), /Otomatik kalite özeti/);
});

test("R67 shell cache", async () => {
  const sw = await readFile(new URL("../sw.js", import.meta.url), "utf8");
  assert.match(sw, /const SHELL_CACHE = "retake-shell-v(7[2-9]|[8-9]\d|[1-9]\d{2,})";/);
});
