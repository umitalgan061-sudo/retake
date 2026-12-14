import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { buildDiagnosticReport, describeFinishes, describeUltraTiming, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";
import { redrawRunDiagnostics } from "../src/generative.js";
import { describeFluxStatus } from "../src/quality.js";

// The 14 Dec padel polish (r47) with what R48 adds from the redraw stage.
const PADEL = {
  "x-retake-ultra-timing": "search=6x95;realism=1x253;judge=44;hold=0;total=869",
  "browser-chain": "redraw-polish",
  "browser-redraw-head-scale": "1.114",
  "browser-redraw-head-limits": "0.85-1.15",
  "browser-redraw-choice": "next-candidate",
  "browser-redraw-scales": "1.24,1.11,na,1.31",
  "browser-redraw-seconds": "131",
  "x-retake-flux-status": "redraw-polish",
  "x-retake-grain-match": "applied",
  "x-retake-native-skin": "accepted",
  "x-retake-native-lower-face": "insufficient-evidence",
  "x-retake-skin-tone": "not-attempted"
};

test("the redraw's own time is part of the wait", () => {
  assert.equal(describeUltraTiming(PADEL["x-retake-ultra-timing"], "131"),
    "Süre: baştan çizim 2 dk · 6 tur × 2 dk · 1 gerçekçilik × 4 dk · jüri 44 sn · toplam 17 dk");
  assert.equal(describeUltraTiming(PADEL["x-retake-ultra-timing"]),
    "Süre: 6 tur × 2 dk · 1 gerçekçilik × 4 dk · jüri 44 sn · toplam 14 dk");
  for (const bad of ["-5", "1e3", "abc", "", null, undefined]) {
    assert.doesNotMatch(describeUltraTiming(PADEL["x-retake-ultra-timing"], bad), /baştan çizim/);
  }
});

test("every redraw candidate's head scale reaches the report", () => {
  assert.deepEqual(redrawRunDiagnostics([{ scale: 1.2401 }, { scale: 1.114 }, { scale: null }, {}], 131),
    { "browser-redraw-scales": "1.24,1.11,na,na", "browser-redraw-seconds": "131" });
  assert.deepEqual(redrawRunDiagnostics([{ scale: 1 }], -1), { "browser-redraw-scales": "1.00" });
  const report = buildDiagnosticReport({ headers: PADEL });
  assert.match(report, /Süre: baştan çizim 2 dk .* toplam 17 dk/);
  assert.match(report, /sonraki uygun aday kullanıldı · aday oranları sırayla 1,24 · 1,11 · ölçülemedi · 1,31\./);
});

test("finishes and the skipped FLUX are named in plain words", () => {
  const lines = describeFinishes(PADEL);
  assert.ok(lines.includes("Cilt dokusu (alın/yanak greni fotoğrafa göre): uygulandı (kimlik ve görsel kapılardan geçti)."));
  assert.ok(lines.includes("Alt yüz/sakal dokusu: fark ölçülemeyecek kadar küçüktü; dokunulmadı."));
  assert.ok(lines.includes("Cilt greni (yüzün kendi ince dokusu, fotoğrafın grenine göre): uygulandı (kimlik ve görsel kapılardan geçti)."));
  assert.ok(!describeFinishes({ "x-retake-grain-match": "not-needed" }).length, "not-needed stays silent");
  assert.ok(lines.some((line) => /hedef zaten yerel FLUX ile baştan çizildiği için/.test(line)));
  assert.ok(!lines.some((line) => /Ten tonu/.test(line)), "a finish that was not attempted says nothing");
  assert.deepEqual(describeFinishes({}), []);
  assert.match(describeFluxStatus("redraw-polish"), /yeniden çalıştırılmadı/);
});

test("the polish of a redraw tells the engine, and the release is r48", async () => {
  const app = await readFile(new URL("../app.js", import.meta.url), "utf8");
  const sw = await readFile(new URL("../sw.js", import.meta.url), "utf8");
  assert.match(app, /if \(options\?\.chain === "redraw-polish" && !direct && !benchmark\) metadata\.redrawPolish = true;/);
  assert.match(app, /\.\.\.redrawRunDiagnostics\(ranked, redrawSeconds(, decision\.index)?\)/);
  assert.match(app, /describeUltraTiming\(item\.ultraTiming, item\.diagnostics\?\.\["browser-redraw-seconds"\]\)/);
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-\d{8}-r\d+$/);
  assert.match(sw, /const SHELL_CACHE = "retake-shell-v\d+";/);
});
