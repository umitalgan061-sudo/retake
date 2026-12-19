import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { PENDING_JOB_KEY, PENDING_JOB_MAX_AGE_MS, orphanJobState, parsePendingJob, pendingJobRecord } from "../src/job-delivery.js";

const now = Date.UTC(2026, 11, 19, 12, 0, 0);

test("R142 only the job id, kind and start time are kept, and only if valid", () => {
  const text = pendingJobRecord("Abc_def-123456", "swap", now);
  assert.deepEqual(JSON.parse(text), { v: 1, jobId: "Abc_def-123456", kind: "swap", startedAt: now });
  assert.equal(pendingJobRecord("short", "swap", now), null);
  assert.equal(pendingJobRecord("Abc_def-123456", "upload", now), null);
  assert.equal(pendingJobRecord("Abc_def-123456", "redraw", NaN), null);
  assert.equal(PENDING_JOB_KEY, "retake-pending-job-v1");
});

test("R142 a saved job is read back only while fresh and well-formed", () => {
  const text = pendingJobRecord("Abc_def-123456", "redraw", now);
  assert.deepEqual(parsePendingJob(text, now + 60_000), { jobId: "Abc_def-123456", kind: "redraw", startedAt: now });
  assert.equal(parsePendingJob(text, now + PENDING_JOB_MAX_AGE_MS + 1), null);
  assert.equal(parsePendingJob(text, now - 1), null);
  assert.equal(parsePendingJob("{not json", now), null);
  assert.equal(parsePendingJob(JSON.stringify({ v: 1, jobId: "../../etc", kind: "swap", startedAt: now }), now), null);
  assert.equal(parsePendingJob(null, now), null);
});

test("R142 the orphan's state comes from the engine, never assumed", () => {
  assert.equal(orphanJobState(404, null), "gone");
  assert.equal(orphanJobState(200, { status: "running" }), "running");
  assert.equal(orphanJobState(200, { status: "queued" }), "running");
  assert.equal(orphanJobState(200, { status: "done" }), "finished");
  assert.equal(orphanJobState(200, { status: "error" }), "finished");
  assert.equal(orphanJobState(500, null), "unknown");
  assert.equal(orphanJobState(200, { status: "weird" }), "unknown");
});

test("R142 the page remembers while waiting, warns before leaving and offers only a stop", () => {
  const app = readFileSync(new URL("../app.js", import.meta.url), "utf8");
  const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
  assert.match(app, /rememberPendingJob\(jobId, kind\);\n  try \{\n    await pollEngineJob\(jobId, total, readEngine\);\n  \} finally \{\n    forgetPendingJob\(jobId\);/);
  assert.match(app, /window\.addEventListener\("beforeunload", \(event\) => \{\n    if \(!state\.activeJobId\) return;/);
  assert.match(app, /checkFaceFusionStatus\(\)\.then\(checkOrphanJob\)/);
  assert.match(app, /waitForEngineJob\(accepted\.job_id, accepted\.total \|\| candidates \+ 3, readEngine, "redraw"\)/);
  const orphan = app.slice(app.indexOf("async function checkOrphanJob"), app.indexOf("async function pollEngineJob"));
  // It reads the job and may ask to cancel it; it never starts, retries or sends a photo.
  assert.match(orphan, /"\/cancel", \{ method: "POST" \}/);
  assert.doesNotMatch(orphan, /face-swap|\/api\/generate|FormData|\/finish/);
  assert.doesNotMatch(app.slice(app.indexOf("function rememberPendingJob"), app.indexOf("async function checkOrphanJob")), /localStorage/);
  assert.match(html, /<div id="orphanJobNote" class="orphan-job-note" role="status" hidden>/);
});
