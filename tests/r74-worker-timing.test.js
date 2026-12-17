import test from "node:test";
import assert from "node:assert/strict";
import {describeRedrawWorkerTiming,buildDiagnosticReport} from "../src/diagnostics.js";
test("R74 measured wall time separates load from inference",()=>{
  const v="v1;input=0.123;load=30.000;inference=150.000;encode=1.000";
  assert.match(describeRedrawWorkerTiming(v),/model yükleme 30\.0 sn · üretim 150\.0 sn/);
  assert.match(buildDiagnosticReport({headers:{"browser-redraw-worker-timing":v}}),/işçi başlangıcı dahil değil/);
  assert.match(describeRedrawWorkerTiming("v1;status=unmeasured"),/ölçülmedi/);
  assert.equal(describeRedrawWorkerTiming(v.replace("30.000","99999.000")),"");
});
