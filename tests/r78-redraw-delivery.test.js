import test from "node:test";
import assert from "node:assert/strict";
import {chooseRedrawCandidate,redrawDeliveryOrder,historyEvictionIndex} from "../src/generative.js";
import {redrawCandidateEvidence,describeRedrawCheck} from "../src/diagnostics.js";
test("R78 reject oversized and unmeasured candidates; eligible winner last",()=>{
  const items=[{scale:2.31},{scale:1.12},{scale:null},{scale:.99}];
  assert.deepEqual(redrawDeliveryOrder(items,chooseRedrawCandidate(items)),[3,1]);
  const rejected=[{scale:2.31},{scale:null}];
  assert.deepEqual(redrawDeliveryOrder(rejected,chooseRedrawCandidate(rejected)),[]);
  assert.deepEqual(redrawDeliveryOrder(items,{index:0}),[]);
});
test("R78 never evicts the protected incumbent on bounded comparison",()=>{
  const old={}, next={}, later={};
  assert.equal(historyEvictionIndex([old,next,later],old),1);
  assert.equal(historyEvictionIndex([old,next,later],later),0);
});
test("R78 quality summary uses selected rank and does not copy rank-one tone",()=>{
  const headers={"x-retake-edit-mode":"generative","x-retake-generative-provider":"local",
    "x-retake-redraw-tone":"v1;da=+3.0;db=+0.0;shift=redder;applied=0",
    "x-retake-redraw-pose":"v1;photo=+0.04,-4.8,0.37,0.37;1:+0.01,+4.7,+0.02,-0.02;2:+0.12,+1.0,+0.01,+0.01"};
  const selected={...redrawCandidateEvidence(headers,2),"browser-redraw-rank":"2"};
  assert.equal(selected["x-retake-redraw-tone"],undefined);
  assert.match(describeRedrawCheck(selected),/baş fotoğraftan farklı yöne dönük/);
  assert.doesNotMatch(describeRedrawCheck(selected),/ten rengi.*kaymış/);
  assert.equal(redrawCandidateEvidence(headers,1)["x-retake-redraw-tone"],headers["x-retake-redraw-tone"]);
});
