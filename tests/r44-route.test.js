import test from "node:test";
import assert from "node:assert/strict";
import { chooseEditRoute, describeEditRoute } from "../src/generative.js";
import { assessInputDifficulty, describeExpressionChange } from "../src/quality.js";
import { describeJuryError, recommendNextStep, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

const providers = { local: { model: "flux2-klein-4b", free: true } };
const hard = { level: "hard", reasons: ["small-face", "turned"] };

test("automatic method redraws a small or turned face when the local model exists", () => {
  assert.deepEqual(chooseEditRoute({ method: "auto", assessment: hard, providers }),
    { route: "redraw", reason: "hard-input", reasons: ["small-face", "turned"] });
  assert.equal(chooseEditRoute({ method: "auto", assessment: { level: "limited", reasons: ["small-face"] }, providers }).route, "redraw");
  assert.equal(chooseEditRoute({ method: "auto", assessment: { level: "ok", reasons: [] }, providers }).route, "swap");
  assert.deepEqual(chooseEditRoute({ method: "auto", assessment: { level: "hard", reasons: ["no-mesh"] }, providers }), { route: "redraw", reason: "uncertain-input", reasons: ["no-mesh"] });
  assert.equal(chooseEditRoute({ method: "auto", assessment: hard, providers: { gemini: {} } }).route, "swap");
  assert.match(describeEditRoute(chooseEditRoute({ method: "auto", assessment: hard, providers })), /yüz küçük, baş yana dönük/);
});

test("an explicit choice is kept; redraw without a local model falls back and says so", () => {
  assert.equal(chooseEditRoute({ method: "swap", assessment: hard, providers }).route, "swap");
  assert.equal(chooseEditRoute({ method: "redraw", assessment: { level: "ok", reasons: [] }, providers }).route, "redraw");
  const fallback = chooseEditRoute({ method: "redraw", assessment: hard, providers: {} });
  assert.deepEqual(fallback, { route: "swap", reason: "no-local-model" });
  assert.match(describeEditRoute(fallback), /yerel FLUX\.2 Klein bulunamadı/);
  assert.equal(chooseEditRoute({ method: "nonsense", assessment: hard, providers }).route, "redraw");
});

test("lowered lids are reported as an expression change", () => {
  const geometry = (rightEye, leftEye, mouthOpen = 0.02) => ({ width: 95, height: 123, values: { rightEye, leftEye, mouthOpen } });
  // The 11 Dec padel photo.
  assert.equal(describeExpressionChange({ source: geometry(0.30, 0.23), delivered: geometry(0.19, 0.13) }),
    "Son PNG’de iki göz de belirgin daha kapalı");
  assert.equal(describeExpressionChange({ source: geometry(0.30, 0.23), delivered: geometry(0.29, 0.13) }),
    "Son PNG’de sol göz belirgin daha kapalı");
  assert.equal(describeExpressionChange({ source: geometry(0.30, 0.23), delivered: geometry(0.28, 0.22) }), "");
  assert.equal(describeExpressionChange({ source: geometry(0.27, 0.41, 0.14), delivered: geometry(0.29, 0.40, 0.07) }),
    "Son PNG’de ağız açıklığı belirgin azaldı");
});

test("jury errors and the eye-opening step reach the report", () => {
  assert.equal(describeJuryError({ "x-retake-nvidia-judge": "error", "x-retake-nvidia-judge-error": "http-502",
    "x-retake-nvidia-judge-reason": "PROJECT_AI_UPSTREAM_FAILED", "x-retake-nvidia-judge-transient-retry": "failed" }),
    "NVIDIA jürisi: oy alınamadı (http-502, NVIDIA tarafı yanıt vermedi); bir kez daha denendi, yine başarısız. Seçim yerel ölçümlerle yapıldı.");
  assert.match(describeJuryError({ "x-retake-nvidia-judge": "abstain", "x-retake-nvidia-judge-transient-retry": "recovered" }), /ikinci deneme/);
  const report = buildDiagnosticReport({ headers: { "x-retake-eye-opening": "applied", "x-retake-ultra-timing": "search=1x1;total=1" } });
  assert.match(report, /Göz açıklığı: yüz değiştirmenin indirdiği/);
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-\d{8}-r(4[4-9]|[5-9]\d|[1-9]\d{2,})$/);
});

test("a polished redraw is not sent back to the redraw", () => {
  const headers = { "x-retake-similarity": "0.8124", "x-retake-identity-photo-level": "0.8925",
    "x-retake-identity-sufficient": "no", "browser-input-assessment": "hard: small-face,turned" };
  const health = { generative: { providers } };
  assert.match(recommendNextStep(headers, health), /Kişiyi baştan çiz/);
  assert.equal(recommendNextStep({ ...headers, "browser-chain": "redraw-polish" }, health), "");
});


test("R70: missing geometry cannot be classified as clear input", () => {
  const assessment = assessInputDifficulty({ faceWidth: 508, faceHeight: 508, yaw: null, meshFound: true });
  assert.equal(assessment.level, "hard");
  assert.deepEqual(assessment.reasons, ["pose-unmeasured"]);
  assert.equal(chooseEditRoute({ assessment, providers }).reason, "uncertain-input");
  assert.equal(chooseEditRoute({ assessment: null, providers }).reason, "uncertain-input");
  assert.equal(chooseEditRoute({ assessment, providers: {} }).reason, "no-local-model-uncertain");
  assert.equal(chooseEditRoute({ method: "swap", assessment, providers }).reason, "chosen");
  assert.match(describeEditRoute(chooseEditRoute({ assessment, providers })), /doğrulanamadı/);
  const clear = assessInputDifficulty({ faceWidth: 508, faceHeight: 508, yaw: 0, meshFound: true });
  assert.equal(chooseEditRoute({ assessment: clear, providers }).reason, "clear-input");
});
