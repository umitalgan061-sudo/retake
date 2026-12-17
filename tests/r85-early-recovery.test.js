import test from "node:test";
import assert from "node:assert/strict";
import {allowEarlyRecovery} from "../src/generative.js";
import {buildDiagnosticReport} from "../src/diagnostics.js";
const args={enabled:true,method:"auto",local:true};
test("R85 opt-in is limited to local automatic jobs",()=>{
  assert.equal(allowEarlyRecovery(args),true);
  for(const x of [{enabled:false},{method:"swap"},{local:false},{remote:true},{external:true},{ask:true},{accessories:{eyewear:"remove"}}])
    assert.equal(allowEarlyRecovery({...args,...x}),false);
});
test("R85 describes only grid interruption, not a successful recovery",()=>{
  assert.match(buildDiagnosticReport({headers:{"x-retake-ultra-search-stop":"experimental-low-plateau"}}),/en az 12 doğrulanmış tur.*grid atlandı/);
});
