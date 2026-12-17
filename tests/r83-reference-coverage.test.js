import test from "node:test";
import assert from "node:assert/strict";
import {chooseGenerativeReferences,referenceCoverage} from "../src/generative.js";
import {describeReferenceCoverage,redrawPolishEvidence} from "../src/diagnostics.js";
test("R83 available entries fill the budget before ranking and exclude target",()=>{
  assert.deepEqual(chooseGenerativeReferences([.1,.2,.3,.4,.5],[1,1,1,1,1],2,2,[1,2,3,4]),[1,3]);
  assert.deepEqual(chooseGenerativeReferences(null,null,2,0,[0,1,2]),[1,2]);
  assert.deepEqual(chooseGenerativeReferences([.1,.2],[1,1],4,-1,[]),[]);
});
test("R83 coverage is aggregate and alternative rank stays shadow",()=>{
  const selected=chooseGenerativeReferences([.1,.2,.3,.4],[1,.1,.9,.8],2,-1,[0,1,2,3]);
  assert.deepEqual(selected,[0,1]);
  const value=referenceCoverage([.1,.2,.3,.4],[1,.1,.9,.8],[0,1,2,3],selected);
  assert.equal(value,"v1;available=4;selected=2;pose=4;selected_pose=2;quality=4;shadow_overlap=1");
  assert.match(describeReferenceCoverage(value),/karar değiştirmez/);
  assert.equal(describeReferenceCoverage("v1;available=4;selected=2;pose=1;selected_pose=2;quality=4;shadow_overlap=1"),"");
});
test("R83 missing evidence never asserts a shadow result",()=>{
  assert.match(referenceCoverage(null,[1,1],[0,1],[0,1]),/pose=0;selected_pose=0;quality=2;shadow_overlap=na$/);
  assert.deepEqual(redrawPolishEvidence(null),{});
});
