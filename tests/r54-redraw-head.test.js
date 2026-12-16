import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { chooseRedrawCandidate, redrawRunDiagnostics, REDRAW_SEARCH_FACTORS } from "../src/generative.js";
import { buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

// 16 Dec selfie: "Yeniden üret" measured candidate 1 at 2.31x, the other five
// could not be measured, and the unmeasured candidate 2 was polished.
const selfie = [2.31, null, null, null, null, null].map((scale) => ({ scale }));

test("the 16 Dec selfie redraw is rejected instead of polishing an unmeasured head", () => {
  const decision = chooseRedrawCandidate(selfie);
  assert.equal(decision.index, null);
  assert.equal(decision.status, "head-size");
  assert.equal(redrawRunDiagnostics(selfie)["browser-redraw-scales"], "2.31,na,na,na,na,na");
});

test("no candidate is polished when no head could be measured", () => {
  assert.deepEqual(chooseRedrawCandidate([{ scale: null }, {}]), { index: null, status: "unmeasured", scales: [null, null] });
  // A measured head within the limits still wins, even behind unmeasured ones.
  assert.equal(chooseRedrawCandidate([{ scale: null }, { scale: 1.04 }]).index, 1);
});

test("a redrawn head is searched in a wider region before it counts as unmeasured", async () => {
  assert.deepEqual([...REDRAW_SEARCH_FACTORS], [2.2, 4.5]);
  const app = await readFile(new URL("../app.js", import.meta.url), "utf8");
  assert.match(app, /for \(const factor of REDRAW_SEARCH_FACTORS\)/);
  assert.match(app, /function refineFaceInRegion\(image, box, sourceWidth, sourceHeight, factor = 2\.2\)/);
  // A rejected redraw does not replace the result that was on screen.
  assert.match(app, /const keep = shownBefore \? state\.results\.indexOf\(shownBefore\) : -1;\s+if \(keep >= 0\) selectResult\(keep\);/);
});

test("reports name the outcome, old and new", () => {
  const rejected = buildDiagnosticReport({ headers: {
    "browser-redraw-head-scale": "2.310", "browser-redraw-choice": "head-size", "browser-redraw-scales": "2.31,na"
  } });
  assert.match(rejected, /hiçbir adayda baş boyutu korunmadı/);
  const old = buildDiagnosticReport({ headers: {
    "browser-redraw-head-scale": "", "browser-redraw-choice": "unmeasured", "browser-chain": "redraw-polish"
  } });
  assert.match(old, /R54 öncesi sürüm ölçülmeyen başı kabul ediyordu/);
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-\d{8}-r(5[4-9]|[6-9]\d)$/);
});
