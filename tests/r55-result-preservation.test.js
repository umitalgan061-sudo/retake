import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { snapshotShownResults, needsChainRestore } from "../src/generative.js";

const file = { name: "selfie.jpg" };
const blobs = ["max", "redraw-1", "redraw-2"].map((name) => ({ name }));
const results = blobs.map((blob, index) => ({ blob, url: "blob:" + index, label: blob.name }));

test("the snapshot keeps the photo, face, every result and which one was shown", () => {
  const saved = snapshotShownResults(results, results[1], { file }, 2);
  assert.equal(saved.file, file);
  assert.equal(saved.faceIndex, 2);
  assert.equal(saved.shownIndex, 1);
  assert.deepEqual(saved.items.map((item) => item.label), ["max", "redraw-1", "redraw-2"]);
  // Object URLs are revoked when the target changes; only blobs survive.
  assert.ok(saved.items.every((item) => !("url" in item) && item.blob));
});

test("a failed or empty identity pass restores what was on screen", () => {
  const saved = snapshotShownResults(results, results[0], { file }, 0);
  assert.equal(needsChainRestore(saved, undefined, null), true, "reinforcement threw");
  assert.equal(needsChainRestore(saved, null, null), true, "no face in the redrawn photo");
  assert.equal(needsChainRestore(saved, { similarity: 0.6 }, null), true, "no result was shown");
  assert.equal(needsChainRestore(saved, { similarity: 0.6 }, { blob: {} }), false, "new result delivered");
});

test("nothing to restore without a photo or results", () => {
  assert.equal(snapshotShownResults(results, results[0], null, 0), null);
  assert.equal(snapshotShownResults([], null, { file }, 0), null);
  assert.equal(needsChainRestore(null, undefined, null), false);
  assert.equal(snapshotShownResults(results, null, { file }, null).shownIndex, 2);
});

test("the redraw-polish chain restores results when the identity pass delivers none", async () => {
  const app = await readFile(new URL("../app.js", import.meta.url), "utf8");
  const chain = app.slice(app.indexOf("async function polishRegenerated"), app.indexOf("async function restoreShownResults"));
  assert.ok(chain.indexOf("snapshotShownResults(") < chain.indexOf("setTargetPhoto("), "snapshot before the target is replaced");
  assert.match(chain, /outcome = await run;/);
  assert.match(chain, /if \(needsChainRestore\(saved, outcome, state\.result\)\) await restoreShownResults\(saved\);/);
  const restore = app.slice(app.indexOf("async function restoreShownResults"), app.indexOf("// R46: head size of a redraw candidate"));
  assert.match(restore, /state\.autoRunTargetToken = state\.targetLoadToken;/, "restoring must not start a new job");
  assert.match(restore, /createObjectURL\(item\.blob\)/);
  assert.match(restore, /selectResult\(saved\.shownIndex\)/);
});
