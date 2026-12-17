import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { normalizeAccessoryPolicy, hasAccessoryPreference, buildAccessoryInstruction, accessoryDiagnostic, chooseEditRoute, describeEditRoute } from "../src/generative.js";
import { buildDiagnosticReport, describeAccessoryEvidence } from "../src/diagnostics.js";

const providers = {local: {free: true}};
const clear = {level: "ok", reasons: []};
const policy = {eyewear: "remove", hat: "keep", earrings: "remove"};

test("R71: explicit preferences use free redraw; no silent swap or cloud fallback", () => {
  assert.equal(chooseEditRoute({assessment: clear, providers}).route, "swap");
  assert.deepEqual(chooseEditRoute({assessment: clear, providers, accessories: policy}), {route:"redraw", reason:"accessory-request"});
  assert.equal(chooseEditRoute({method:"swap", assessment: clear, providers, accessories: policy}).route, "blocked");
  assert.equal(chooseEditRoute({assessment: clear, providers:{gemini:{}}, accessories: policy}).reason, "accessory-no-local-model");
  assert.match(describeEditRoute(chooseEditRoute({assessment: clear, providers, accessories: policy})), /doğrulaması henüz yok/);
});
test("R71: fixed accessory clauses survive the existing 300-character budget", () => {
  const instruction = buildAccessoryInstruction(policy, "x".repeat(500));
  assert.ok(instruction.length <= 300);
  assert.match(instruction, /lenses, rims, arms, shadows and reflections/);
  assert.match(instruction, /Keep the scene's hat unchanged/);
  assert.match(instruction, /Remove the scene's earrings/);
  assert.equal(buildAccessoryInstruction({}, "  normal\nwish  "), "normal wish");
  assert.deepEqual(normalizeAccessoryPolicy({eyewear:"invalid",hat:"keep"}), {eyewear:"auto",hat:"keep",earrings:"auto"});
  assert.equal(hasAccessoryPreference(null), false);
});
test("R71: unverified preference is never described as successful", () => {
  const diagnostic = accessoryDiagnostic(policy);
  assert.match(describeAccessoryEvidence(diagnostic), /gözlük: kaldır.*şapka: koru.*küpe: kaldır.*ölçülmedi/);
  assert.equal(describeAccessoryEvidence(diagnostic.replace("unmeasured","passed")), "");
  assert.equal(accessoryDiagnostic({}), "");
  assert.match(buildDiagnosticReport({headers:{"browser-redraw-accessories":diagnostic}}), /görsel doğrulama gerekiyor/);
});
test("R71: browser preserves report and blocks fallback for accessory edits", async () => {
  const app = await readFile(new URL("../app.js", import.meta.url), "utf8");
  const html = await readFile(new URL("../index.html", import.meta.url), "utf8");
  for (const id of ["generativeEyewear","generativeHat","generativeEarrings"]) assert.match(html, new RegExp('id="'+id+'"'));
  assert.match(app, /fallbackToSwap: !hasAccessoryPreference\(accessories\)/);
  assert.match(app, /options.fallbackToSwap === true && !accessoryEvidence/);
  assert.match(app, /"browser-redraw-accessories": accessoryEvidence/);
});
