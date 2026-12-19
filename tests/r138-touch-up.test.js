import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  addStroke, canRedo, canUndo, clampBrush, compositeTouchUp, createTouchUpHistory, describeTouchUp, normalizeStroke,
  paintStroke, previewSize, rasterizeStrokes, redoStroke, resizeMask, restoredShare, touchUpAction, undoStroke,
  MAX_BRUSH, MIN_BRUSH, MAX_STROKES
} from "../src/touch-up.js";

const stroke = (mode, x, y, radius = 0.1) => ({ mode, radius, points: [{ x, y }] });

test("R138 strokes are validated, never guessed", () => {
  assert.equal(normalizeStroke(null), null);
  assert.equal(normalizeStroke({ mode: "erase", radius: 0.1, points: [{ x: 0.5, y: 0.5 }] }), null);
  assert.equal(normalizeStroke({ mode: "restore", radius: 0.1, points: [] }), null);
  assert.equal(normalizeStroke({ mode: "restore", radius: 0.1, points: [{ x: NaN, y: 1 }] }), null);
  const clean = normalizeStroke({ mode: "keep", radius: 5, points: [{ x: -1, y: 2 }], pointerId: 7 });
  assert.deepEqual(clean, { mode: "keep", radius: MAX_BRUSH, points: [{ x: 0, y: 1 }] });
  assert.equal(clampBrush(0), MIN_BRUSH);
  assert.equal(clampBrush("x"), 0.04);
});

test("R138 undo and redo walk the stroke list; a new stroke clears redo", () => {
  let history = createTouchUpHistory();
  assert.equal(canUndo(history), false);
  assert.equal(undoStroke(history), history);
  history = addStroke(history, stroke("restore", 0.2, 0.2));
  history = addStroke(history, stroke("restore", 0.8, 0.8));
  assert.equal(history.strokes.length, 2);
  history = undoStroke(history);
  assert.equal(history.strokes.length, 1);
  assert.ok(canRedo(history));
  history = redoStroke(history);
  assert.equal(history.strokes.length, 2);
  assert.equal(history.strokes[1].points[0].x, 0.8);
  history = undoStroke(history);
  history = addStroke(history, stroke("keep", 0.5, 0.5));
  assert.equal(canRedo(history), false);
  assert.equal(addStroke(history, { mode: "nope" }), history);
  let long = createTouchUpHistory();
  for (let i = 0; i < MAX_STROKES + 5; i++) long = addStroke(long, stroke("restore", 0.5, 0.5));
  assert.equal(long.strokes.length, MAX_STROKES);
});

test("R138 the soft brush restores, the keep brush takes it back, undo repaints the same mask", () => {
  const width = 40, height = 20;
  const restored = rasterizeStrokes([stroke("restore", 0.25, 0.5, 0.1)], width, height);
  const centre = 10 + 10 * width;
  assert.equal(restored[centre], 1);
  assert.equal(restored[39 + 10 * width], 0);
  // The edge fades instead of cutting a hard line.
  const edge = Array.from(restored).filter((value) => value > 0 && value < 1);
  assert.ok(edge.length > 0);
  const kept = rasterizeStrokes([stroke("restore", 0.25, 0.5, 0.1), stroke("keep", 0.25, 0.5, 0.1)], width, height);
  assert.equal(kept[centre], 0);
  // A dragged stroke covers the line between its points.
  const line = paintStroke(new Float32Array(width * height), width, height,
    { mode: "restore", radius: 0.05, points: [{ x: 0.1, y: 0.5 }, { x: 0.9, y: 0.5 }] });
  assert.equal(line[20 + 10 * width], 1);
  let history = addStroke(addStroke(createTouchUpHistory(), stroke("restore", 0.25, 0.5)), stroke("restore", 0.75, 0.5));
  const once = rasterizeStrokes(undoStroke(history).strokes, width, height);
  assert.deepEqual(once, rasterizeStrokes([stroke("restore", 0.25, 0.5)], width, height));
});

test("R138 the composite only moves pixels towards the original and keeps the size", () => {
  const original = new Uint8ClampedArray([10, 20, 30, 255, 10, 20, 30, 255]);
  const result = new Uint8ClampedArray([200, 100, 50, 255, 200, 100, 50, 255]);
  const out = compositeTouchUp(original, result, new Float32Array([1, 0.5]), 2, 1);
  assert.deepEqual(Array.from(out), [10, 20, 30, 255, 105, 60, 40, 255]);
  assert.deepEqual(Array.from(compositeTouchUp(original, result, new Float32Array([0, 0]), 2, 1)), Array.from(result));
  assert.throws(() => compositeTouchUp(original, result, new Float32Array(3), 2, 1));
  // Where the engine changed nothing, a touch-up changes nothing either.
  const same = compositeTouchUp(original, original, new Float32Array([1, 0.3]), 2, 1);
  assert.deepEqual(Array.from(same), Array.from(original));
});

test("R138 a preview mask drives the full photo and the share is measured, not assumed", () => {
  assert.deepEqual(previewSize(4000, 3000), { width: 1024, height: 768 });
  assert.deepEqual(previewSize(800, 600), { width: 800, height: 600 });
  const full = resizeMask(new Float32Array([0, 1]), 2, 1, 8, 1);
  assert.equal(full.length, 8);
  assert.equal(full[0], 0);
  assert.equal(full[7], 1);
  assert.ok(full[3] > 0 && full[4] < 1);
  const original = new Uint8ClampedArray([0, 0, 0, 255, 0, 0, 0, 255]);
  const result = new Uint8ClampedArray([90, 0, 0, 255, 0, 0, 0, 255]);
  assert.equal(restoredShare(original, result, new Float32Array([1, 0])), 1);
  assert.equal(restoredShare(original, result, new Float32Array([0, 1])), 0);
  assert.equal(restoredShare(original, original, new Float32Array([1, 1])), null);
  assert.match(describeTouchUp({ strokes: 3, restoredShare: 0.42 }), /3 fırça darbesi.*%42.*yeniden ölçülmedi/);
  assert.match(describeTouchUp({ strokes: 1, restoredShare: null }), /ölçülemedi/);
  assert.equal(describeTouchUp(null), "");
});

test("R138 keyboard: Ctrl+Z, Ctrl+Shift+Z, Ctrl+Y and brush size keys", () => {
  assert.equal(touchUpAction({ key: "z", ctrlKey: true }), "undo");
  assert.equal(touchUpAction({ key: "Z", metaKey: true, shiftKey: true }), "redo");
  assert.equal(touchUpAction({ key: "y", ctrlKey: true }), "redo");
  assert.equal(touchUpAction({ key: "[" }), "brush-down");
  assert.equal(touchUpAction({ key: "]" }), "brush-up");
  assert.equal(touchUpAction({ key: "z" }), null);
  assert.equal(touchUpAction({ key: "z", ctrlKey: true, altKey: true }), null);
});

test("R138 the studio wires the touch-up locally, adds a new look and never offers it for a redrawn photo", () => {
  const app = readFileSync(new URL("../app.js", import.meta.url), "utf8");
  const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
  const sw = readFileSync(new URL("../sw.js", import.meta.url), "utf8");
  const module = readFileSync(new URL("../src/touch-up.js", import.meta.url), "utf8");
  assert.match(html, /id="touchUpButton"[^>]*>Düzelt</);
  assert.match(html, /id="touchUpDialog"/);
  assert.match(html, /id="touchUpUndo"[^>]*disabled/);
  assert.match(sw, /"\.\/src\/touch-up\.js"/);
  assert.match(app, /elements\.touchUpButton\.hidden = item\.generative === true/);
  assert.match(app, /addResult\(blob, item\.label \+ " · bölgesel düzeltme", \{ touchUp: \{ strokes, restoredShare: share \} \}, \{ protect: item \}\)/);
  assert.match(app, /describeTouchUp\(item\.touchUp\)/);
  assert.doesNotMatch(module, /fetch\(|XMLHttpRequest|sendBeacon|WebSocket/);
  const save = app.slice(app.indexOf("async function saveTouchUp"), app.indexOf("function touchUpPoint"));
  assert.doesNotMatch(save, /fetch\(|engineFetch|readEngine/);
});
