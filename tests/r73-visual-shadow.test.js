import test from "node:test";
import assert from "node:assert/strict";
import {describeEyewearShadow,describePlateauShadow,buildDiagnosticReport} from "../src/diagnostics.js";
test("R73 reports pixel proxy without claiming removal",()=>{
  const v="v1;mode=shadow;photo=20,10,5;1:5,0,1;2:na";
  assert.match(describeEyewearShadow(v),/adaylar 1: 5\/0\/1 · 2: ölçülmedi/);
  assert.match(describeEyewearShadow(v),/temizlendi onayı değildir/);
  assert.equal(describeEyewearShadow(v.replace("20,10,5","101,10,5")),"");
  assert.match(buildDiagnosticReport({headers:{"browser-redraw-eyewear-shadow":v}}),/koyu çizgi ölçümü/);
});
test("R73 low identity plateau is not a successful convergence",()=>{
  const v="v1;status=plateau;verified=24;peak=0.4628;target=0.8725;first=8";
  assert.match(describePlateauShadow(v),/8\. doğrulanmış turda/);
  assert.match(describePlateauShadow(v),/henüz uygulanmadı/);
  assert.equal(describePlateauShadow("v1;status=unmeasured"),"");
});
