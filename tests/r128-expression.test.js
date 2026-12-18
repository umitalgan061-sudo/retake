import test from "node:test";
import assert from "node:assert/strict";
import { mouthStateFromRatio } from "../src/generative.js";
import { describeExpressionLock, describeRestorationIdentity } from "../src/diagnostics.js";

test("R128 mouth state has an unknown band and rejects bad input", () => {
  assert.equal(mouthStateFromRatio(0.02), "closed");
  assert.equal(mouthStateFromRatio(0.3), "open");
  assert.equal(mouthStateFromRatio(0.1), "unknown");
  assert.equal(mouthStateFromRatio(NaN), "unknown");
  assert.equal(mouthStateFromRatio(undefined), "unknown");
  assert.equal(mouthStateFromRatio(-1), "unknown");
});

test("R128 expression lock line says shadow vs on and never claims compliance", () => {
  assert.match(describeExpressionLock("v1;mode=shadow;mouth=closed"), /kapalı \(yalnız rapor\).*diş gösterilmez/);
  assert.match(describeExpressionLock("v1;mode=on;mouth=open"), /ölçülmedi/);
  assert.equal(describeExpressionLock("v1;mode=on;mouth=wide"), "");
});

test("R128 restoration identity is described as a cosine difference, not a percent", () => {
  assert.equal(describeRestorationIdentity("v1;applied=0"), "Göz/ağız onarımları: hiçbiri uygulanmadı.");
  const line = describeRestorationIdentity("v1;applied=2;total=-0.0006;mouth=-0.0008;eyes=+0.0002");
  assert.match(line, /ağız içi -0,0008, göz açıklığı \+0,0002 · toplam -0,0006/);
  assert.match(line, /yüzde değil/);
  assert.equal(describeRestorationIdentity("v1;applied=1;total=5%"), "");
});
