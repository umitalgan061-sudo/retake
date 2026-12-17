import test from "node:test";
import assert from "node:assert/strict";
import { recommendNextStep, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

const local = { generative: { providers: { local: { model: "flux2-klein-4b", free: true } } } };
// The 10 Dec tennis-court Max job: small, turned face; identity below the target.
const tennis = {
  "x-retake-edit-mode": "ultra", "x-retake-similarity": "0.8398", "x-retake-identity-photo-level": "0.8925",
  "x-retake-identity-sufficient": "no", "x-retake-naturalness": "81.1",
  "browser-input-assessment": "hard: small-face,turned",
};

test("a small turned face that missed the target points to the free head redraw", () => {
  const text = recommendNextStep(tennis, local);
  assert.match(text, /^Önerilen sonraki adım: “Kişiyi baştan çiz” → “Bu bilgisayar \(ücretsiz\)”/);
  assert.match(text, /küçük veya dönük/);
  assert.match(text, /\(%94\)/);
});

test("no advice without a regeneration provider, for generative results, or for good results", () => {
  assert.equal(recommendNextStep(tennis, null), "");
  assert.equal(recommendNextStep(tennis, { generative: { providers: {} } }), "");
  assert.equal(recommendNextStep({ ...tennis, "x-retake-edit-mode": "generative" }, local), "");
  assert.equal(recommendNextStep({ "x-retake-similarity": "0.8800", "x-retake-identity-photo-level": "0.8925",
    "x-retake-identity-sufficient": "yes", "x-retake-naturalness": "90" }, local), "");
});

test("an unnatural but identity-sufficient result names naturalness", () => {
  const text = recommendNextStep({ "x-retake-similarity": "0.8800", "x-retake-identity-photo-level": "0.8925",
    "x-retake-identity-sufficient": "yes", "x-retake-naturalness": "78" }, local);
  assert.match(text, /görsel doğallıkta/);
});

test("the report carries the advice line and the r43 revision", () => {
  const report = buildDiagnosticReport({ headers: tennis, health: local });
  assert.match(report, /Önerilen sonraki adım:/);
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-\d{8}-r(4[3-9]|[5-9]\d|[1-9]\d{2,})$/);
});
