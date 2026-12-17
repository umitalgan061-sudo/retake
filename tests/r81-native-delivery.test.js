import test from "node:test";
import assert from "node:assert/strict";
import {chooseRedrawCandidate,verifiedNativeDelivery,nativeProofPassed,redrawRunDiagnostics} from "../src/generative.js";
import {describeRedrawOutside} from "../src/diagnostics.js";
const pass="v1;checked=1234;changed=0;max=0";
test("R81 accepts only bounded, exact native pixel proof",()=>{
  assert.equal(nativeProofPassed(pass),true);
  for(const value of ["", "v1;status=unmeasured","v1;checked=0;changed=0;max=0",
    "v1;checked=64000001;changed=0;max=0","v1;checked=12;changed=1;max=0","v1;checked=12;changed=0;max=1"]) {
    assert.equal(nativeProofPassed(value),false);
  }
});
test("R81 verified alternatives replace failed head-gate winner, no engine-copy fallback",()=>{
  const items=[{scale:1,nativeProof:"v1;status=unmeasured"},{scale:1,nativeProof:pass},{scale:2,nativeProof:pass},{scale:1,nativeProof:pass}];
  const result=verifiedNativeDelivery(items,chooseRedrawCandidate(items));
  assert.deepEqual(result.order,[3,1]);
  assert.equal(result.decision.index,1);
  assert.equal(result.decision.status,"native-next-candidate");
  const rejected=[{scale:1,nativeProof:"v1;status=unmeasured"}];
  assert.deepEqual(verifiedNativeDelivery(rejected,chooseRedrawCandidate(rejected)).order,[]);
});
test("R81 selected rank remains actual engine rank if an intermediate download was missing",()=>{
  assert.equal(redrawRunDiagnostics([{rank:1,scale:1},{rank:3,scale:1}],12,1)["browser-redraw-chosen"],"3");
});
test("R81 no positive final proof attached to engine copy, inconsistent count rejected",()=>{
  const base={"x-retake-edit-mode":"generative","x-retake-generative-provider":"local","browser-redraw-native":"replace;factor=1.000;faces=0"};
  assert.match(describeRedrawOutside({...base,"browser-redraw-native-output":"engine-copy","browser-redraw-native-proof":pass}),/motor kopyası/);
  assert.doesNotMatch(describeRedrawOutside({...base,"browser-redraw-native-output":"engine-copy","browser-redraw-native-proof":pass}),/çözümlenerek doğrulandı/);
  assert.match(describeRedrawOutside({...base,"browser-redraw-native-proof":"v1;checked=1000;changed=0;max=3"}),/eşitliği doğrulanmadı/);
});
