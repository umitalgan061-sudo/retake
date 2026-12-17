import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { chooseRedrawCandidate, describeHeadScale, redrawHeadScale, REDRAW_HEAD_SCALE } from "../src/generative.js";
import { buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("the 14 Dec padel redraw is measured as a head 37 % too large", () => {
  const scale = redrawHeadScale({ width: 95, height: 123 }, { width: 133, height: 168 });
  assert.equal(scale, 1.366);
  assert.equal(describeHeadScale(scale), "baş %37 büyük");
  assert.equal(describeHeadScale(1.01), "baş boyutu korundu");
  assert.equal(describeHeadScale(0.9), "baş %10 küçük");
  assert.equal(redrawHeadScale({ height: 20 }, { height: 168 }), null);
  assert.deepEqual(REDRAW_HEAD_SCALE, { min: 0.85, max: 1.15 });
});

test("the closest candidate that keeps the head size goes on to the identity pass", () => {
  assert.deepEqual(chooseRedrawCandidate([{ scale: 1.05 }, { scale: 1.0 }]), { index: 0, status: "kept", scales: [1.05, 1.0] });
  assert.deepEqual(chooseRedrawCandidate([{ scale: 1.37 }, { scale: 1.12 }, { scale: 1.0 }]).index, 1);
  assert.equal(chooseRedrawCandidate([{ scale: 1.37 }, { scale: 1.12 }]).status, "next-candidate");
  // R54: an unmeasured head is never polished.
  assert.deepEqual(chooseRedrawCandidate([{ scale: 1.37 }, { scale: null }]), { index: null, status: "head-size", scales: [1.37, null] });
  assert.deepEqual(chooseRedrawCandidate([{ scale: 1.37 }, { scale: 0.7 }]), { index: null, status: "head-size", scales: [1.37, 0.7] });
  assert.equal(chooseRedrawCandidate([]).status, "head-size");
});

test("the report names the head size of the redraw that was used", () => {
  const report = buildDiagnosticReport({ headers: {
    "browser-redraw-head-scale": "1.120", "browser-redraw-choice": "next-candidate", "x-retake-ultra-timing": "total=1"
  } });
  assert.match(report, /Baş boyutu \(yeniden çizim\): baş %12 büyük \(oran 1,12; izin verilen 0,85–1,15\) · en yakın aday başı büyüttüğü/);
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-\d{8}-r(4[6-9]|[5-9]\d|[1-9]\d{2,})$/);
});

test("the redraw chain owns its target: the automatic start cannot race it", async () => {
  const app = await readFile(new URL("../app.js", import.meta.url), "utf8");
  assert.match(app, /if \(!ready \|\| state\.chainPending \|\|/);
  assert.match(app, /state\.chainPending = true;\s+try \{\s+await setTargetPhoto/);
  assert.match(app, /state\.autoRunTargetToken = state\.targetLoadToken;\s+if \(!state\.target/);
  assert.match(app, /\(failed \|\| headSizeRejected\) && options\.fallbackToSwap === true/);
});
