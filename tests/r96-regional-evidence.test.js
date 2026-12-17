import test from "node:test";
import assert from "node:assert/strict";
import { POSE_KEY_POINTS } from "../src/real-face.js";
import { summarizeReferenceCoverage, describeReferenceBankCoverage } from "../src/identity-profile.js";
function descriptor(width=.4, offset=0, shifted=false) {
  const d=POSE_KEY_POINTS.flatMap(()=>[0,.2]);
  const put=(id,x,y)=>{const i=POSE_KEY_POINTS.indexOf(id)*2;d[i]=x;d[i+1]=y;};
  put(33,-.5,0);put(263,.5,0);put(1,offset,.4);
  put(98,-width/2,.4);put(327,width/2,.4);
  put(58,-.6,.8);put(288,.6,.8);
  put(159,-.35,.1);put(145,-.35,.1);
  if(shifted) for(let i=0;i<d.length;i+=2)d[i]+=.25;
  return d;
}
test("regional statistics report robust median, dispersion and support per view",()=>{
  const rows=[.4,.4,.5,.6,2].map(w=>descriptor(w));
  rows.push(...Array.from({length:5},()=>descriptor(.8,-.3)));
  const s=summarizeReferenceCoverage(rows,rows.map(()=>3),10);
  const f=s.views.front.regional;
  assert.equal(f.canonicalCount,5);
  assert.deepEqual(f.metrics.noseWidth,{count:5,median:.5,mad:.1});
  assert.deepEqual(f.metrics.jawWidth,{count:5,median:1.2,mad:0});
  assert.deepEqual(f.metrics.leftEyeOpening,{count:5,median:0,mad:0});
  assert.equal(s.views.imageLeft.regional.metrics.noseWidth.median,.8);
  assert.equal(s.views.imageRight.regional.metrics.noseWidth.median,null);
  assert.match(describeReferenceBankCoverage(s),/güven aralığı değil/);
});
test("noncanonical and undersampled rows do not acquire regional evidence",()=>{
  const rows=[descriptor(),descriptor(),descriptor(),descriptor(),descriptor(.4,0,true),null];
  const s=summarizeReferenceCoverage(rows,[],6);
  assert.equal(s.views.front.regional.canonicalCount,4);
  assert.deepEqual(s.views.front.regional.metrics.noseWidth,{count:4,median:null,mad:null});
});
test("zero-width structural placeholders are unmeasured",()=>{
  const rows=Array.from({length:5},()=>descriptor(0));
  const s=summarizeReferenceCoverage(rows,[],5);
  assert.deepEqual(s.views.front.regional.metrics.noseWidth,{count:0,median:null,mad:null});
});
