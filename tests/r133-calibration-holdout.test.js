import { test } from "node:test";
import assert from "node:assert/strict";
import { describeCalibrationHoldout } from "../src/diagnostics.js";

test("R133 explains the held-out test of the learned Ultra order", () => {
  assert.match(describeCalibrationHoldout("v1;jobs=3;pairs=14;agreement=0.500;status=unproven"),
    /desteklemiyor .*3 bağımsız iş, 14 karşılaştırma, uyum 0,50; 0,50 rastgele düzeydir\)\. Seçim kuralları değişmedi\./);
  assert.match(describeCalibrationHoldout("v1;jobs=0;pairs=0;agreement=none;status=insufficient"), /uyum ölçülmedi/);
  assert.match(describeCalibrationHoldout("v1;jobs=4;pairs=20;agreement=0.700;status=supported"), /destekliyor/);
});

test("R133 ignores missing, off or malformed headers", () => {
  for (const value of [undefined, "", "v1;status=off", "v1;status=error", "v1;jobs=1;pairs=1;agreement=0.5;status=supported",
    "v1;jobs=1;pairs=1;agreement=0.500;status=<b>"]) {
    assert.equal(describeCalibrationHoldout(value), "");
  }
});
