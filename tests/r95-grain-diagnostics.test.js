import test from "node:test";
import assert from "node:assert/strict";
import {describeRedrawGrainRepair} from "../src/diagnostics.js";
test("grain report never claims final PNG verification",()=>{
 const h={"x-retake-redraw-grain-repair":"v1;status=accepted","x-retake-redraw-grain-gain":"v1;before=60.0;after=65.0"};
 assert.match(describeRedrawGrainRepair(h),/nihai PNG ölçümü değil/);
 assert.match(describeRedrawGrainRepair({...h,"x-retake-redraw-grain-gain":"v1;before=65.0;after=60.0"}),/doğrulanmadı/);
 assert.match(describeRedrawGrainRepair({"x-retake-redraw-grain-repair":"v1;status=identity"}),/uygulanmadı/);
 assert.equal(describeRedrawGrainRepair({}),"");
});
