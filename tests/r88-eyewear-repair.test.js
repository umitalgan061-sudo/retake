import test from "node:test";
import assert from "node:assert/strict";
import {describeEyewearRepair,redrawCandidateEvidence} from "../src/diagnostics.js";
test("R88 reports bounded pixel proposal without claiming removal",()=>{
  assert.match(describeEyewearRepair("v1;status=accepted"),/Tam temizlenme garantisi değildir/);
  assert.match(describeEyewearRepair("v1;status=identity"),/önceki aday korundu/);
  assert.equal(describeEyewearRepair("v1;status=off"),"");
  assert.equal(redrawCandidateEvidence({"x-retake-redraw-eyewear-repair":"v1;status=accepted"},2)["x-retake-redraw-eyewear-repair"],undefined);
});
