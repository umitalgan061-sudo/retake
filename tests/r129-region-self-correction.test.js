import { test } from "node:test";
import assert from "node:assert/strict";
import { describeSelfCorrectionRun } from "../src/diagnostics.js";

test("R129 per-region run is described in Turkish with time and budget", () => {
  const text = describeSelfCorrectionRun("v1;eyes=applied;mouth=side-regressed-lips;ms=812;budget=30");
  assert.match(text, /bölge bazlı/);
  assert.match(text, /göz: doğrulandı ve uygulandı/);
  assert.match(text, /ağız: dudak\/diş tonunu bozacağı/);
  assert.match(text, /0\.8 sn, bütçe 30 sn/);
});

test("R129 budget skip and legacy R119 header still read", () => {
  assert.match(describeSelfCorrectionRun("v1;eyes=budget-skipped;ms=31000;budget=30"), /süre bütçesi/);
  assert.match(describeSelfCorrectionRun("v1;step=eyes;result=applied"), /bir kez daha denendi/);
  assert.equal(describeSelfCorrectionRun("off"), "");
});
