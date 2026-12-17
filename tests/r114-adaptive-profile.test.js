import test from "node:test";
import assert from "node:assert/strict";
import { adaptiveProfileAllowed } from "../src/depth.js";
import { describeAdaptiveProfile, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";
import { readFileSync } from "node:fs";

test("R114 adaptive finishing is offered only for a local engine that supports it, at deep or max", () => {
  assert.equal(adaptiveProfileAllowed({ supported: true, depth: "max" }), true);
  assert.equal(adaptiveProfileAllowed({ supported: true, depth: "deep" }), true);
  assert.equal(adaptiveProfileAllowed({ supported: true, depth: "standard" }), false);
  assert.equal(adaptiveProfileAllowed({ supported: false, depth: "max" }), false);
  assert.equal(adaptiveProfileAllowed({ supported: true, remote: true, depth: "max" }), false);
  assert.equal(adaptiveProfileAllowed(), false);
});

test("R114 toggle is off by default and the report explains what happened", () => {
  const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
  assert.match(html, /<input id="adaptiveProfileToggle" type="checkbox" autocomplete="off">/);
  assert.doesNotMatch(html, /id="adaptiveProfileToggle"[^>]*checked/);
  assert.match(describeAdaptiveProfile("on;stopped=yes"), /kalan turlar atlandı/);
  assert.match(describeAdaptiveProfile("on;stopped=no"), /erken durdurma olmadı/);
  for (const value of ["off", "", "on", "<b>", undefined]) assert.equal(describeAdaptiveProfile(value), "", String(value));
  const report = buildDiagnosticReport({ headers: { "x-retake-adaptive-profile": "on;stopped=yes" } });
  assert.match(String(report.text ?? report), /Adaptif bitirme \(deneysel, senin seçimin\)/);
  assert.match(EXPECTED_QUALITY_REVISION, /-r(11[6-9]|1[2-9]\d|[2-9]\d{2})$/);
});
