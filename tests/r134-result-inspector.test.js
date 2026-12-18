import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { clampView, zoomAt, panBy, resetView, zoomLabel, stepIndex, inspectorAction, evictionIndex, MAX_ZOOM } from "../src/studio.js";

const frame = { width: 400, height: 300 };

test("R134 zoom keeps the point under the pointer still and stays within 1x-8x", () => {
  const view = zoomAt(resetView(), 2, { x: 100, y: 0 }, frame);
  assert.deepEqual(view, { scale: 2, x: -100, y: 0 });
  // The content point that was under the pointer is still there: x + 100 * scale.
  assert.equal(view.x + 100 * view.scale, 100);
  assert.equal(zoomAt(view, 100, { x: 0, y: 0 }, frame).scale, MAX_ZOOM);
  assert.deepEqual(zoomAt(view, 0.01, { x: 50, y: 50 }, frame), { scale: 1, x: 0, y: 0 });
  assert.equal(zoomLabel({ scale: 2.5 }), "%250");
});

test("R134 panning never leaves an empty margin and ignores bad input", () => {
  assert.deepEqual(panBy({ scale: 2, x: 0, y: 0 }, 500, -500, frame), { scale: 2, x: 200, y: -150 });
  assert.deepEqual(panBy(resetView(), 50, 50, frame), { scale: 1, x: 0, y: 0 });
  assert.deepEqual(clampView({ scale: NaN, x: Infinity, y: "a" }, frame), { scale: 1, x: 0, y: 0 });
});

test("R134 history navigation and shortcuts", () => {
  assert.equal(stepIndex(0, -1, 3), 0);
  assert.equal(stepIndex(1, 1, 3), 2);
  assert.equal(stepIndex(2, 1, 3), 2);
  assert.equal(stepIndex(-1, -1, 3), 1);
  assert.equal(stepIndex(0, 1, 0), -1);
  assert.equal(inspectorAction({ key: "ArrowRight", target: { tagName: "DIV" } }), "next");
  assert.equal(inspectorAction({ key: "s", target: { tagName: "BUTTON" } }), "favorite");
  assert.equal(inspectorAction({ key: "s", target: { tagName: "INPUT" } }), null);
  assert.equal(inspectorAction({ key: "f", ctrlKey: true, target: {} }), null);
  assert.equal(inspectorAction({ key: "x", target: {} }), null);
});

test("R134 a favourite is kept when the history is full while an ordinary result can go", () => {
  const a = { favorite: true }, b = {}, c = {}, d = { favorite: true };
  assert.equal(evictionIndex([a, b, c], c), 1);
  assert.equal(evictionIndex([a, b, c], b), 2);
  assert.equal(evictionIndex([a, d, c], c), 0); // all others are favourites: the oldest goes
  assert.equal(evictionIndex([], null), 0);
});

test("R134 inspector is wired and cached offline", () => {
  const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
  const app = readFileSync(new URL("../app.js", import.meta.url), "utf8");
  const sw = readFileSync(new URL("../sw.js", import.meta.url), "utf8");
  for (const id of ["inspectButton", "favoriteButton", "inspectorDialog", "inspectorFrame", "inspectorSplit", "inspectorFullscreen"]) {
    assert.match(html, new RegExp(`id="${id}"`));
  }
  assert.match(app, /evictionIndex\(state\.results, options\.protect\)/);
  assert.match(app, /initializeInspector\(\);/);
  assert.match(sw, /"\.\/src\/studio\.js"/);
});
