import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { cancelState, readJobStatus } from "../src/job-delivery.js";

const respond = (body) => ({ json: async () => body });

test("R137 the cancel button follows the engine's field", () => {
  assert.equal(cancelState({ status: "running" }), "hidden"); // engine before R137
  assert.equal(cancelState({ status: "running", cancel_requested: false }), "available");
  assert.equal(cancelState({ status: "queued", cancel_requested: true }), "requested");
  assert.equal(cancelState({ status: "done", cancel_requested: false }), "hidden");
  assert.equal(cancelState(null), "hidden");
});

test("R137 a cancelled job is reported as cancelled, not as a failure", async () => {
  await assert.rejects(readJobStatus(respond({ status: "error", cancelled: true, error: "İş isteğinle iptal edildi", http_status: 409 })),
    (error) => error.cancelled === true && error.fatal === true && /iptal/.test(error.message));
  await assert.rejects(readJobStatus(respond({ status: "error", error: "boom" })), (error) => error.cancelled === undefined);
});

test("R137 cancel is confirmed, sent to the engine and shown calmly", () => {
  const app = readFileSync(new URL("../app.js", import.meta.url), "utf8");
  const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
  assert.match(html, /id="cancelJobButton"[^>]*hidden/);
  assert.match(app, /showCancelJob\(jobId, job, readEngine\);/);
  assert.match(app, /"\/cancel", \{/);
  assert.match(app, /title: "İş iptal edilsin mi\?"/);
  assert.match(app, /cancelled \? "İş iptal edildi" : "İşlem tamamlanamadı"/);
});
