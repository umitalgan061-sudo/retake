import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { eyewearResidue, describeEyewearResidue, eyewearResidueDiagnostic } from "../src/generative.js";
import { describeEyewearResidueDiagnostic } from "../src/diagnostics.js";

const header = "v1;mode=shadow;photo=30,22,28;1:20,15,3;2:2,1,0;3:na;4:9,6,20";
const remove = { eyewear: "remove" };

test("R127 removal: residue, clear, uncertain and unmeasured per candidate", () => {
  assert.equal(eyewearResidue(header, 1, remove).status, "residue");
  assert.equal(eyewearResidue(header, 2, remove).status, "clear");
  assert.equal(eyewearResidue(header, 3, remove).status, "unmeasured");
  assert.equal(eyewearResidue(header, 4, remove).status, "uncertain"); // one temple only: could be hair
  assert.equal(eyewearResidue("v1;mode=shadow;photo=30,22,28;1:9,1,0", 1, remove).status, "uncertain");
  assert.equal(eyewearResidue("garbage", 1, remove).status, "unmeasured");
  assert.equal(eyewearResidue(header, 9, remove).status, "unmeasured");
});

test("R127 a photo without dark lines is never called clear", () => {
  const verdict = eyewearResidue("v1;mode=shadow;photo=3,2,1;1:0,0,0", 1, remove);
  assert.equal(verdict.status, "unmeasured");
  assert.equal(verdict.reason, "photo-without-lines");
});

test("R127 keep/auto only reports a half-drawn frame", () => {
  assert.equal(eyewearResidue(header, 1, {})?.status, "partial");
  assert.equal(eyewearResidue("v1;mode=shadow;photo=30,22,28;1:25,20,26", 1, {}), null);   // kept whole
  assert.equal(eyewearResidue("v1;mode=shadow;photo=30,22,28;1:1,0,2", 1, { eyewear: "keep" }), null); // gone whole
  assert.equal(eyewearResidue("garbage", 1, {}), null);
});

test("R127 wording never claims removal and the diagnostic round-trips", () => {
  const clear = eyewearResidue(header, 2, remove);
  assert.doesNotMatch(describeEyewearResidue(clear), /temizlendi|kaldırıldı/);
  const value = eyewearResidueDiagnostic(eyewearResidue(header, 1, remove));
  assert.equal(value, "v1;status=residue;photo=30,22,28;candidate=20,15,3");
  assert.match(describeEyewearResidueDiagnostic(value), /kalıntı olası.*temizlendi onayı değildir/);
  assert.equal(describeEyewearResidueDiagnostic("v1;status=done"), "");
  assert.equal(describeEyewearResidue(null), "");
});

test("R127 the delivered candidate carries the verdict; selection is unchanged", () => {
  const app = readFileSync(new URL("../app.js", import.meta.url), "utf8");
  assert.match(app, /"browser-redraw-eyewear-residue": eyewearResidueDiagnostic/);
  assert.match(app, /const residueOf = \(candidate\) => eyewearResidue\(diagnostics\["x-retake-redraw-eyewear-shadow"\]/);
  const generative = readFileSync(new URL("../src/generative.js", import.meta.url), "utf8");
  const start = generative.indexOf("export function chooseRedrawCandidate");
  const chooser = generative.slice(start, generative.indexOf("\n}\n", start));
  assert.ok(start > 0 && chooser.length > 50);
  assert.doesNotMatch(chooser, /residue/);
});
