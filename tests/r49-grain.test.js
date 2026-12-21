import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { buildDiagnosticReport, describeFinishes, describeGrainDetail, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";
import { AUTO_REDRAW_CANDIDATES, redrawRunDiagnostics } from "../src/generative.js";

test("grain evidence reads in plain words", () => {
  assert.equal(describeGrainDetail("want=1.23;skin=1.58;best=+6.0"), " (istenen ×1,23 · ciltte ×1,58 · en iyi +6,0 puan)");
  assert.equal(describeGrainDetail("want=1.10;best=-0.4"), " (istenen ×1,10 · en iyi -0,4 puan)");
  assert.equal(describeGrainDetail("want=1.2;evil=<b>"), " (istenen ×1,2)");
  assert.equal(describeGrainDetail(""), "");
  const lines = describeFinishes({ "x-retake-grain-match": "gain-insufficient", "x-retake-grain-detail": "want=1.23;skin=2.50;best=+1.2" });
  assert.deepEqual(lines, ["Cilt greni (yüzün kendi ince dokusu, fotoğrafın grenine göre): denendi; ölçülen kazanım eşiğin altında kaldı (istenen ×1,23 · ciltte ×2,50 · en iyi +1,2 puan)."]);
  assert.match(describeFinishes({ "x-retake-grain-match": "detail-rejected" })[0], /ayrıntı kapısından geçemedi/);
});

test("the report pairs each redraw candidate's head scale with its identity", () => {
  const ranked = [
    { scale: 2.19, similarity: 0.751 }, { scale: 1.114, similarity: 0.742 }, { scale: 2.37, similarity: 0.7351 },
    { scale: 2.66, similarity: null }, { scale: 1.05, similarity: 0.738 }, { scale: null, similarity: 0.7 }
  ];
  const diagnostics = redrawRunDiagnostics(ranked, 180, 1);
  assert.deepEqual(diagnostics, {
    "browser-redraw-scales": "2.19,1.11,2.37,2.66,1.05,na",
    "browser-redraw-similarities": "0.751,0.742,0.735,na,0.738,0.700",
    "browser-redraw-chosen": "2",
    "browser-redraw-seconds": "180"
  });
  const report = buildDiagnosticReport({ headers: {
    "browser-redraw-head-scale": "1.114", "browser-redraw-choice": "next-candidate", ...diagnostics } });
  assert.match(report, /aday oranları sırayla 2,19 · 1,11 · 2,37 · 2,66 · 1,05 · ölçülemedi · kimlik \(kosinüs\) sırayla 0,751 · 0,742 · 0,735 · ölçülemedi · 0,738 · 0,700 · pekiştirilen 2\. aday\./);
  assert.equal(redrawRunDiagnostics([{ scale: 1 }], null)["browser-redraw-similarities"], undefined);
});

test("the automatic redraw draws six candidates, and the release is r49", async () => {
  const app = await readFile(new URL("../app.js", import.meta.url), "utf8");
  const sw = await readFile(new URL("../sw.js", import.meta.url), "utf8");
  assert.equal(AUTO_REDRAW_CANDIDATES, 6);
  assert.match(app, /const candidates = Math\.min\(AUTO_REDRAW_CANDIDATES, Number\(info\?\.max_candidates\) \|\| AUTO_REDRAW_CANDIDATES\);/);
  assert.match(app, /runGenerativeEdit\(\{ automatic, provider: "local", polish: true, fallbackToSwap: !hasAccessoryPreference\(accessories\), route, candidates, accessories(?:, rerun)? \}\)/);
  assert.match(app, /const candidates = Number\.isInteger\(options\.candidates\) && options\.candidates >= 1\s+\? options\.candidates : Number\(elements\.generativeCandidates\.value\);/);
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-\d{8}-r\d+$/);
  assert.match(sw, /const SHELL_CACHE = "retake-shell-v\d+";/);
});
