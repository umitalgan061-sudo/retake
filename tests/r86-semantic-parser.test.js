import test from "node:test";
import assert from "node:assert/strict";
import {describeSemanticCoverage,buildDiagnosticReport} from "../src/diagnostics.js";
test("R86 semantic labels are measured counts, not removal proof",()=>{
  const value="v1;photo=262144,120,100000,300;1:260000,0,90000,400;2:na";
  assert.match(describeSemanticCoverage(value),/0\/260000 gözlük etiketli piksel/);
  assert.match(describeSemanticCoverage(value),/kalıntı yokluğu kanıtı değildir/);
  assert.equal(describeSemanticCoverage("v1;photo=100,60,50,0"),"");
  assert.match(buildDiagnosticReport({headers:{"browser-redraw-semantic":value}}),/BiSeNet/);
});
