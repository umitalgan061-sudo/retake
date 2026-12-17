import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {WEB_SHELL_VERSION,resultShellEvidence,redrawPolishEvidence,buildDiagnosticReport} from "../src/diagnostics.js";
import {redrawRunDiagnostics} from "../src/generative.js";
test("R82 result shell reflects actual browser shell and not engine",()=>{
  const sw=readFileSync(new URL("../sw.js",import.meta.url),"utf8");
  assert.ok(sw.includes('const SHELL_CACHE = "'+WEB_SHELL_VERSION+'"'));
  const evidence=resultShellEvidence({"x-retake-quality-revision":"portrait-quality-20261216-r77"});
  assert.equal(evidence["browser-result-shell"],WEB_SHELL_VERSION);
  assert.equal(evidence["x-retake-quality-revision"],"portrait-quality-20261216-r77");
});
test("R82 redraw PNG proof is upstream-only after polish",()=>{
  const proof="v1;checked=200;changed=0;max=0";
  const copied=redrawPolishEvidence({"browser-redraw-native-proof":proof,"browser-redraw-native-output":"verified-native","browser-redraw-rank":"2","unrelated":"private"});
  assert.equal(copied["browser-redraw-upstream-native-proof"],proof);
  assert.equal(copied["browser-redraw-native-proof"],undefined);
  assert.equal(copied["browser-redraw-rank"],"2");
  assert.equal(copied.unrelated,undefined);
  assert.match(buildDiagnosticReport({headers:{"browser-chain":"redraw-polish",...copied}}),/yalnız ara yeniden çizime aittir/);
});
test("R82 missing candidate retains rank slot, no compacted arrays",()=>{
  const out=redrawRunDiagnostics([{rank:1,scale:1,similarity:.8},{rank:3,scale:1.1,similarity:.7}],12,1);
  assert.equal(out["browser-redraw-scales"],"1.00,na,1.10");
  assert.equal(out["browser-redraw-similarities"],"0.800,na,0.700");
  assert.equal(out["browser-redraw-chosen"],"3");
});
