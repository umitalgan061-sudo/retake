import { test } from "node:test";
import assert from "node:assert/strict";
import { describeModels, engineStatusRows } from "../src/engine-status.js";

test("R143 the status centre shows the model check without assuming a pass", () => {
  assert.equal(describeModels(undefined).value, "ölçülmedi");
  assert.equal(describeModels({ status: "pending" }).tone, "muted");
  assert.equal(describeModels({ status: "off" }).value, "denetim kapalı");
  assert.deepEqual(describeModels({ status: "ok", verified: 14, unhashed: 1 }),
    { value: "14 model doğrulandı, 1 model doğrulanamadı (karşılaştırma dosyası yok)", tone: "ok" });
  const broken = describeModels({ status: "fail", mismatched: ["inswapper_128", "<script>"], unreadable: ["arcface"] });
  assert.equal(broken.tone, "bad");
  assert.match(broken.value, /inswapper_128, arcface/);
  assert.doesNotMatch(broken.value, /script/);
  assert.equal(describeModels({ status: "info" }).tone, "muted");
  const rows = engineStatusRows({ ok: true, cuda: true, model_integrity: { status: "fail", mismatched: ["x"] } }, {});
  assert.equal(rows.find((row) => row.label === "Modeller").tone, "bad");
});
