import test from "node:test";
import assert from "node:assert/strict";
import {POSE_KEY_POINTS} from "../src/real-face.js";
import {summarizeReferenceCoverage,describeReferenceBankCoverage} from "../src/identity-profile.js";
function descriptor(offset=0){
  const d=POSE_KEY_POINTS.flatMap(()=>[0,0.2]);
  function put(id,x,y){const i=POSE_KEY_POINTS.indexOf(id)*2;d[i]=x;d[i+1]=y;}
  put(33,-.5,0);put(263,.5,0);put(1,offset,.4);
  put(10,0,-.8);put(152,0,1.2);put(234,-.8,.6);put(454,.8,.6);
  put(61,-.35,.8);put(291,.35,.8);put(98,-.2,.4);put(327,.2,.4);
  put(133,-.2,0);put(362,.2,0);
  return d;
}
test("coverage separates approximate views and normalizes frontal ratios",()=>{
  const s=summarizeReferenceCoverage([descriptor(),descriptor(),descriptor(),descriptor(-.2),descriptor(.3)], [3,2,1,2,3],5);
  assert.equal(s.views.front.count,3);
  assert.equal(s.views.front.ratios.faceHeight,2);
  assert.equal(s.views.front.ratios.mouthWidth,.7);
  assert.equal(s.views.imageLeft.count,1);
  assert.equal(s.views.imageRight.count,1);
  assert.equal(s.views.imageLeft.ratios.faceHeight,null);
  assert.deepEqual(s.weightCounts,[1,2,2]);
  assert.deepEqual(s.missing,["imageLeft","imageRight"]);
  assert.match(describeReferenceBankCoverage(s),/3B anatomi değildir/);
});
test("missing and malformed descriptors are not front views",()=>{
  const bad=descriptor();bad[0]=NaN;
  const s=summarizeReferenceCoverage([null,bad,[1,2],descriptor()], [null,4,2],5);
  assert.equal(s.unknown,4);
  assert.equal(s.views.front.count,1);
  assert.equal(s.views.front.ratios.faceHeight,null);
  assert.equal(s.unknownWeights,4);
  assert.match(describeReferenceBankCoverage(summarizeReferenceCoverage(null,null)),/ölçülmedi/);
});
