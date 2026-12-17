import test from "node:test";
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {planLocalRecovery} from "../src/generative.js";
const outcome={identitySufficient:"no",similarity:.463,diagnostics:{"x-retake-ultra-plateau-shadow":"v1;status=plateau;verified=24;peak=0.4628;target=0.8725;first=8"}};
const args={enabled:true,method:"auto",local:true,outcome,maxCandidates:6};
test("R75 only produces a bounded experiment after measured low plateau",()=>{
  assert.deepEqual(planLocalRecovery(args),{candidates:2,reason:"low-identity-plateau"});
  assert.equal(planLocalRecovery({...args,maxCandidates:1}).candidates,1);
  for (const x of [{enabled:false},{method:"swap"},{local:false},{remote:true},{external:true},{ask:true},{accessories:{eyewear:"remove"}},{maxCandidates:0},{outcome:null},{outcome:{...outcome,similarity:.86}},{outcome:{...outcome,identitySufficient:"yes"}},{outcome:{...outcome,diagnostics:{}}}]) assert.equal(planLocalRecovery({...args,...x}),null);
});
test("R75 defaults off, disables recursive fallback and keeps incumbent",async()=>{
  const html=await readFile(new URL("../index.html",import.meta.url),"utf8");
  const app=await readFile(new URL("../app.js",import.meta.url),"utf8");
  assert.match(html,/id="adaptiveRecoveryToggle" type="checkbox" autocomplete="off">/);
  assert.match(app,/provider:"local", polish:false, fallbackToSwap:false, candidates:plan.candidates/);
  assert.match(app,/state.results.indexOf\(incumbent\)/);
});
