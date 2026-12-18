import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { compareChoices, resolveCompareBase, inspectorStrength, inspectorAction } from "../src/studio.js";

test("R135 compare choices list the original and every other result", () => {
  const a = {}, b = { favorite: true }, c = {};
  assert.deepEqual(compareChoices([a, b, c], c), [
    { value: "original", label: "Orijinal" },
    { value: "0", label: "Görünüm 1" },
    { value: "1", label: "Görünüm 2 ♥" }
  ]);
  assert.deepEqual(compareChoices(null, a), [{ value: "original", label: "Orijinal" }]);
});

test("R135 a candidate base falls back to the original when it is gone or shown", () => {
  const a = {}, b = {};
  assert.equal(resolveCompareBase([a, b], b, a), a);
  assert.equal(resolveCompareBase([a, b], a, a), null);
  assert.equal(resolveCompareBase([b], b, a), null);
  assert.equal(resolveCompareBase([a, b], b, null), null);
});

test("R135 the inspector shows the result at the strength that will be saved", () => {
  assert.equal(inspectorStrength({}, null, 0.6), 0.6);
  assert.equal(inspectorStrength({ generative: true }, null, 0.6), 1);
  assert.equal(inspectorStrength({}, {}, 0.6), 1);
  assert.equal(inspectorStrength({}, null, 7), 1);
  assert.equal(inspectorStrength({}, null, NaN), 1);
  assert.equal(inspectorAction({ key: "l", target: {} }), "layout");
});

test("R135 side-by-side panes share the inspector view and are wired", () => {
  const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
  const app = readFileSync(new URL("../app.js", import.meta.url), "utf8");
  for (const id of ["inspectorBase", "inspectorLayout", "inspectorSide", "inspectorSideBase", "inspectorSideResult", "inspectorNote"]) {
    assert.match(html, new RegExp(`id="${id}"`));
    assert.match(app, new RegExp(`\\$\\("#${id}"\\)`));
  }
  assert.match(app, /querySelectorAll\("\.inspector-layer"\)\) layer\.style\.transform = transform/);
  assert.match(app, /bindInspectorSurface\(pane\)/);
  assert.match(app, /inspectorResult\.style\.opacity = String\(strength\)/);
});
