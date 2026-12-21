import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  MAX_RERUN_ENTRIES, describeRerun, previousRuns, readRuns, recordRun, rerunDialog, rerunInputKey, rerunPlan, serializeRuns
} from "../src/rerun.js";

const A = "a".repeat(64);
const B = "b".repeat(64);

test("R154 the job key changes with any input that changes the job", async () => {
  const base = { referenceKey: B, faceIndex: 0, depth: "max", method: "auto", judge: false, full: false };
  const key = await rerunInputKey(A, base);
  assert.match(key, /^[a-f0-9]{64}$/);
  assert.equal(await rerunInputKey(A, { ...base }), key);
  for (const change of [{ faceIndex: 1 }, { depth: "deep" }, { method: "swap" }, { judge: true }, { full: true }, { referenceKey: A }]) {
    assert.notEqual(await rerunInputKey(A, { ...base, ...change }), key, JSON.stringify(change));
  }
  assert.notEqual(await rerunInputKey(B, base), key);
  assert.equal(await rerunInputKey("x", base), null);
  assert.equal(await rerunInputKey(A, { ...base, faceIndex: -1 }), null);
});

test("R154 runs are counted per key, capped, and stored as hashes only", () => {
  let runs = [];
  runs = recordRun(runs, A, "r136", 1);
  runs = recordRun(runs, A, "r137", 2);
  assert.deepEqual(previousRuns(runs, A), { count: 2, revision: "r137" });
  assert.deepEqual(previousRuns(runs, B), { count: 0, revision: "" });
  const text = serializeRuns(runs);
  assert.deepEqual(readRuns(text), runs);
  assert.doesNotMatch(text, /name|path|exif|data:|blob:/i);
  let many = [];
  for (let i = 0; i < MAX_RERUN_ENTRIES + 5; i++) many = recordRun(many, i.toString(16).padStart(64, "0"), "r", i);
  assert.equal(many.length, MAX_RERUN_ENTRIES);
  assert.deepEqual(readRuns("{"), []);
  assert.deepEqual(readRuns(JSON.stringify({ v: 1, runs: [{ key: "x", count: 1, revision: "r", at: 1 }] })), []);
});

test("R154 the person is asked only when the same inputs ran on this engine version", () => {
  assert.deepEqual(rerunPlan({ count: 0, revision: "" }, { revision: "r137", supported: true }), { attempt: 0, ask: false, supported: true });
  assert.deepEqual(rerunPlan({ count: 2, revision: "r137" }, { revision: "r137", supported: true }), { attempt: 2, ask: true, supported: true });
  // A newer engine may already give another result: no question, but still new seeds.
  assert.deepEqual(rerunPlan({ count: 1, revision: "r136" }, { revision: "r137", supported: true }), { attempt: 1, ask: false, supported: true });
  // An engine without the feature: asked (it would repeat), and no attempt is sent.
  assert.deepEqual(rerunPlan({ count: 1, revision: "r135" }, { revision: "r135", supported: false }), { attempt: 0, ask: true, supported: false });
});

test("R154 the dialog says honestly what a re-run changes", () => {
  const yes = rerunDialog({ supported: true }, 44);
  assert.equal(yes.confirmLabel, "Farklı aramayla başlat");
  assert.match(yes.message, /yeni tohumlarla/);
  assert.match(yes.message, /garanti değil/);
  assert.match(yes.message, /44 dakika/);
  const old = rerunDialog({ supported: false });
  assert.equal(old.confirmLabel, "Yine de başlat");
  assert.match(old.message, /aynı sonucu verir/);
  assert.match(describeRerun("v1;attempt=2;realism_seed_base=20007"), /2\. tekrar.*20007/);
  assert.equal(describeRerun("v1;attempt=x"), "");
});

test("R154 the page asks before the route, sends the count and records delivered runs", () => {
  const app = readFileSync(new URL("../app.js", import.meta.url), "utf8");
  const primary = app.slice(app.indexOf("async function runPrimaryEdit("), app.indexOf("const redrawAttemptsInMemory"));
  assert.ok(primary.indexOf("const rerun = await prepareRerun();") < primary.indexOf('if (route.route === "redraw")'));
  assert.match(primary, /if \(!rerun\) return;/);
  assert.match(primary, /earlyRecovery, rerun \}\)/);
  assert.match(app, /metadata\.rerunAttempt = Math\.min\(999, options\.rerun\.attempt\);/);
  assert.match(app, /rerun: options\.rerun\n/);
  assert.match(app, /rememberRun\(options\.rerun\.key,/);
  const prepare = app.slice(app.indexOf("async function prepareRerun("), app.indexOf("async function runPrimaryEdit("));
  assert.doesNotMatch(prepare, /fetch\(|engineFetch|FormData/);
  const sw = readFileSync(new URL("../sw.js", import.meta.url), "utf8");
  assert.match(sw, /"\.\/src\/rerun\.js"/);
});
