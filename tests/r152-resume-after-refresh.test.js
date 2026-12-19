import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  RESUME_KEY, RESUME_MAX_AGE_MS, parseResume, photoMatches, resumableResult, resumeJobState, resumeNotice, resumeRecord
} from "../src/job-resume.js";

const photo = { sha256: "a".repeat(64), width: 3000, height: 2000 };
const crop = { x: 1000, y: 400, width: 900, height: 1100, face: { x: 210.5, y: 300.25, width: 480, height: 520.5 } };
const render = { width: 760, height: 928 };
const base = { jobId: "job_ABCDEFGH12", crop, render, photo, faceIndex: 0, startedAt: 1_000_000 };

test("R152 the stored record holds only the compositing context, no photo or name", () => {
  const text = resumeRecord(base);
  const record = JSON.parse(text);
  assert.deepEqual(Object.keys(record).sort(), ["crop", "faceIndex", "jobId", "photo", "render", "startedAt", "v"]);
  assert.deepEqual(Object.keys(record.photo).sort(), ["height", "sha256", "width"]);
  assert.deepEqual(record.crop.face, crop.face);
  assert.doesNotMatch(text, /name|path|exif|gps|data:|blob:/i);
  assert.equal(RESUME_KEY, "retake-resume-swap-v1");
});

test("R152 invalid parts are refused, never repaired", () => {
  assert.equal(resumeRecord({ ...base, jobId: "../x" }), null);
  assert.equal(resumeRecord({ ...base, crop: { ...crop, width: 0.5 } }), null);
  assert.equal(resumeRecord({ ...base, crop: { ...crop, face: null } }), null);
  assert.equal(resumeRecord({ ...base, crop: { ...crop, x: 2500 } }), null, "the crop must lie inside the photo");
  assert.equal(resumeRecord({ ...base, photo: { ...photo, sha256: "nothex" } }), null);
  assert.equal(resumeRecord({ ...base, render: { width: 0, height: 10 } }), null);
  assert.equal(resumeRecord({ ...base, faceIndex: -1 }), null);
  assert.equal(resumeRecord({ ...base, startedAt: NaN }), null);
});

test("R152 a record reads back within 24 hours of the start only", () => {
  const text = resumeRecord(base);
  assert.equal(parseResume(text, base.startedAt + 1000).jobId, base.jobId);
  assert.equal(parseResume(text, base.startedAt + RESUME_MAX_AGE_MS + 1), null);
  assert.equal(parseResume(text, base.startedAt - 1), null);
  assert.equal(parseResume("{", base.startedAt), null);
  assert.equal(parseResume(JSON.stringify({ ...JSON.parse(text), v: 2 }), base.startedAt), null);
});

test("R152 the result goes back only onto the same photo", () => {
  const record = parseResume(resumeRecord(base), base.startedAt);
  assert.equal(photoMatches(record, photo), true);
  assert.equal(photoMatches(record, { ...photo, sha256: "b".repeat(64) }), false);
  assert.equal(photoMatches(record, { ...photo, width: 2999 }), false);
  assert.equal(photoMatches(record, null), false);
  assert.equal(photoMatches(null, photo), false);
});

test("R152 engine states and which results can be put back", () => {
  assert.equal(resumeJobState(404, null), "gone");
  assert.equal(resumeJobState(200, { status: "running" }), "running");
  assert.equal(resumeJobState(200, { status: "queued" }), "running");
  assert.equal(resumeJobState(200, { status: "done" }), "done");
  assert.equal(resumeJobState(200, { status: "error" }), "failed");
  assert.equal(resumeJobState(500, null), "unknown");
  const headers = (map) => (name) => map[name] ?? null;
  assert.equal(resumableResult(headers({ "X-Retake-Ultra": "on", "X-Retake-Alpha-Transport": "binary" })), true);
  assert.equal(resumableResult(headers({ "X-Retake-Ultra": "on", "X-Retake-Alpha-Transport": "binary", "X-Retake-Edit-Mode": "portrait" })), false);
  assert.equal(resumableResult(headers({ "X-Retake-Ultra": "on" })), false, "no lossless transport, no guess");
  assert.equal(resumableResult(headers({})), false);
  assert.equal(resumableResult(null), false);
  assert.match(resumeNotice("running", false), /Aynı fotoğrafı yeniden seçersen/);
  assert.match(resumeNotice("done", false), /bitti/);
  assert.match(resumeNotice("done", true), /geri getiriliyor/);
  assert.equal(resumeNotice("gone", false), "");
});

test("R152 the page stores, checks and clears the record around a swap job", () => {
  const app = readFileSync(new URL("../app.js", import.meta.url), "utf8");
  const sw = readFileSync(new URL("../sw.js", import.meta.url), "utf8");
  assert.match(sw, /"\.\/src\/job-resume\.js"/);
  // Only an Ultra swap stores it, before waiting on the engine.
  assert.match(app, /if \(!direct && !useOpenaiPortrait && !benchmark\) \{\n\s+resumeJobId = await rememberResume\(accepted\.job_id, crop, targetSize, targetSnapshot, consentFace\);\n\s+\}\n\s+await waitForEngineJob\(accepted\.job_id/);
  assert.match(app, /\} finally \{\n\s+\/\/ R152:[^\n]*\n\s+forgetResume\(resumeJobId\);/);
  assert.match(app, /checkFaceFusionStatus\(\)\.then\(checkOrphanJob\)\.then\(checkResumeJob\)/);
  const recover = app.slice(app.indexOf("async function recoverResumedResult("), app.indexOf("async function pollEngineJob("));
  assert.match(recover, /applyGeneratedFacePatch\(generated\.image, saved\.crop,/);
  assert.match(recover, /scoresFromHeaders\(headers\)/);
  assert.match(recover, /browser-resume/);
  // Recovery reads the engine only; it never posts or re-sends a job.
  assert.doesNotMatch(recover, /method:\s*"POST"|face-swap|\/generate/);
  const check = app.slice(app.indexOf("async function checkResumeJob("), app.indexOf("async function readResumeJob("));
  assert.match(check, /photoMatches\(saved, await photoFingerprint\(target\)\)/);
  assert.doesNotMatch(check, /method:\s*"POST"/);
  // The normal delivery and the recovery share one header reader.
  assert.match(app, /const scores = scoresFromHeaders\(response\.headers, shapeSummary\);/);
});
