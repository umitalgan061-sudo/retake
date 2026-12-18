import { test } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { earlyFinishState } from "../src/job-delivery.js";

test("R117: Şimdi bitir only for a running Ultra search on an engine that supports it", () => {
  const job = { status: "running", ultra: true, generative: false, finish_requested: false };
  assert.equal(earlyFinishState(job), "available");
  assert.equal(earlyFinishState({ ...job, status: "queued" }), "available");
  assert.equal(earlyFinishState({ ...job, finish_requested: true }), "requested");
  assert.equal(earlyFinishState({ ...job, status: "done" }), "hidden");
  assert.equal(earlyFinishState({ ...job, ultra: false }), "hidden");
  assert.equal(earlyFinishState({ ...job, generative: true }), "hidden");
  const older = { ...job };
  delete older.finish_requested;
  assert.equal(earlyFinishState(older), "hidden");
  assert.equal(earlyFinishState(null), "hidden");
});

test("R117: the button exists, posts to the engine and is hidden after the wait", async () => {
  const [html, app] = await Promise.all([
    readFile(new URL("../index.html", import.meta.url), "utf8"),
    readFile(new URL("../app.js", import.meta.url), "utf8")
  ]);
  assert.match(html, /id="earlyFinishButton"[^>]*hidden/);
  assert.match(app, /"\/finish", \{\s*method: "POST"/);
  assert.match(app, /response\.status !== 202/);
  const hide = app.slice(app.indexOf("function hideWaitStage()"), app.indexOf("async function waitForEngineJob"));
  assert.match(hide, /earlyFinishButton\.hidden = true/);
});
