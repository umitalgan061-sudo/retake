import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import {
  recommendNextStep, redrawCaution, closeFrontalFace, describeEngineHeadGate, buildDiagnosticReport,
  EXPECTED_QUALITY_REVISION, CLOSE_FACE_PX
} from "../src/diagnostics.js";

const local = { generative: { providers: { local: { model: "flux2-klein-4b", free: true } } } };

// The 16 Dec close-up selfie, Max depth: frontal, eyes closed, large face;
// identity 86 % of the person's photo level, naturalness 78.6. The report
// advised "Kişiyi baştan çiz" and the redraw drew the head 2.31x.
const selfie = {
  "x-retake-edit-mode": "ultra", "x-retake-similarity": "0.7676", "x-retake-identity-photo-level": "0.8925",
  "x-retake-identity-sufficient": "no", "x-retake-naturalness": "78.6",
  "browser-input-assessment": "ok",
  "x-retake-photo-profile": "v1;status=ok;face=403;sharp=812.4;noise=0.9;block=1.01;motion=0.18;luma=128;cct=5200;light=left:0.31;dof=deep;pose=frontal:4.2/-3.1/1.0;eyes=closed;mouth=closed"
};
const tennis = {
  "x-retake-edit-mode": "ultra", "x-retake-similarity": "0.8398", "x-retake-identity-photo-level": "0.8925",
  "x-retake-identity-sufficient": "no", "x-retake-naturalness": "81.1",
  "browser-input-assessment": "hard: small-face,turned"
};

test("the 16 Dec close-up selfie is no longer advised to redraw", () => {
  assert.equal(recommendNextStep(selfie, local), "");
  const caution = redrawCaution(selfie, local);
  assert.match(caution, /^Yeniden çizim önerilmiyor: yüz yakın ve önden \(yüz 403 px\)/);
  const report = buildDiagnosticReport({ headers: selfie, health: local });
  assert.doesNotMatch(report, /Önerilen sonraki adım/);
  assert.match(report, /Yeniden çizim önerilmiyor/);
});

test("the browser's own 'ok' assessment is enough when the engine profile is missing", () => {
  const { "x-retake-photo-profile": _, ...browserOnly } = selfie;
  assert.equal(recommendNextStep(browserOnly, local), "");
  assert.deepEqual(closeFrontalFace(browserOnly), { face: null, view: "frontal", source: "browser" });
  assert.match(redrawCaution(browserOnly, local), /yüz yakın ve önden;/);
});

test("small or turned faces still get the redraw advice", () => {
  assert.match(recommendNextStep(tennis, local), /Kişiyi baştan çiz/);
  assert.equal(redrawCaution(tennis, local), "");
  // A hard browser reason wins over a large profile face.
  assert.match(recommendNextStep({ ...tennis, "x-retake-photo-profile": selfie["x-retake-photo-profile"] }, local), /Kişiyi baştan çiz/);
});

test("profile pose or size decides, and unmeasured is not evidence", () => {
  const turned = selfie["x-retake-photo-profile"].replace("pose=frontal:4.2", "pose=three-quarter:28.0");
  assert.equal(closeFrontalFace({ "x-retake-photo-profile": turned, "browser-input-assessment": "ok" }), null);
  const small = selfie["x-retake-photo-profile"].replace("face=403", `face=${CLOSE_FACE_PX - 1}`);
  assert.equal(closeFrontalFace({ "x-retake-photo-profile": small }), null);
  const unmeasured = selfie["x-retake-photo-profile"].replace(/pose=[^;]+/, "pose=unmeasured");
  assert.equal(closeFrontalFace({ "x-retake-photo-profile": unmeasured }), null);
  // Nothing measured: the old rule stands (advice on a short identity).
  const { "browser-input-assessment": _a, "x-retake-photo-profile": _b, ...bare } = selfie;
  assert.match(recommendNextStep(bare, local), /Kişiyi baştan çiz/);
});

test("no caution without a redraw provider, on generative results, or on good results", () => {
  assert.equal(redrawCaution(selfie, null), "");
  assert.equal(redrawCaution({ ...selfie, "x-retake-edit-mode": "generative" }, local), "");
  assert.equal(redrawCaution({ ...selfie, "x-retake-identity-sufficient": "yes", "x-retake-similarity": "0.8800",
    "x-retake-naturalness": "90" }, local), "");
});

test("the engine head-size gate is described, measured or not", () => {
  assert.equal(describeEngineHeadGate({
    "x-retake-redraw-engine-gate": "measured;passed:1,rejected:1,unmeasured:1",
    "x-retake-redraw-engine-scales": "1.02,2.31,na" }),
  "Motorun baş ölçeği kontrolü: 1 aday geçti, 1 aday ölçek dışı, 1 aday ölçülemedi (ölçekler 1.02,2.31,ölçülmedi).");
  assert.match(describeEngineHeadGate({ "x-retake-redraw-engine-gate": "unmeasured:photo-face;unmeasured:4" }),
    /fotoğraftaki yüz ölçülemedi, karar tarayıcı kontrolüne bırakıldı/);
  assert.equal(describeEngineHeadGate({ "x-retake-redraw-engine-gate": "<script>" }), "");
  assert.equal(describeEngineHeadGate({}), "");
});

test("R55 revision and shell", async () => {
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-20261216-r(5[5-9]|[6-9]\d|[1-9]\d{2,})$/);
  const server = await readFile(new URL("../tools/facefusion_local_server.py", import.meta.url), "utf8");
  assert.match(server, /QUALITY_PIPELINE_REVISION = "portrait-quality-20261216-r(5[5-9]|[6-9]\d|[1-9]\d{2,})"/);
  assert.match(server, /X-Retake-Redraw-Engine-Scales, X-Retake-Redraw-Engine-Gate, X-Retake-Redraw-Output-Aspect/);
  const sw = await readFile(new URL("../sw.js", import.meta.url), "utf8");
  assert.match(sw, /const SHELL_CACHE = "retake-shell-v(6[2-9]|[7-9]\d|[1-9]\d{2,})";/);
});
