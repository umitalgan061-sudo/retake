import { test } from "node:test";
import assert from "node:assert/strict";
import { describeDisk, engineStatusRows } from "../src/engine-status.js";

test("R141 the status centre shows free disk against the engine's minimum", () => {
  assert.deepEqual(describeDisk(undefined, 2048), { value: "ölçülmedi", tone: "muted" });
  assert.equal(describeDisk(40960, 2048).tone, "ok");
  assert.equal(describeDisk(40960, 2048).value, "40,0 GB boş (iş için en az 2,0 GB)");
  assert.equal(describeDisk(5000, 2048).tone, "warn");
  const low = describeDisk(900, 2048);
  assert.equal(low.tone, "bad");
  assert.match(low.value, /yeni iş reddedilir/);
  const rows = engineStatusRows({ ok: true, cuda: true, disk_free_mb: 900, disk_min_mb: 2048 }, {});
  assert.equal(rows.find((row) => row.label === "Disk").tone, "bad");
});
