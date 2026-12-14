// R41: regenerate with a multi-reference image model, verified by ArcFace.
import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import {
  chooseGenerativeReferences, describeGenerativeCost, fitWithin, generativeFaceBounds, MAX_GENERATIVE_REFERENCES
} from "../src/generative.js";
import { describeGenerative, relativeIdentity } from "../src/quality.js";
import { buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("R41 references closest to the target pose go first, never the target itself", () => {
  const distances = [0.30, null, 0.05, 0.12, 0.05, 0.40, 0.01, 0.20, 0.09, 0.02];
  const weights = [3, 3, 1, 2, 3, 1, 2, 1, 1, 2];
  assert.deepEqual(chooseGenerativeReferences(distances, weights, 4), [6, 9, 4, 2], "equal distance: higher weight first");
  assert.deepEqual(chooseGenerativeReferences(distances, weights, 4, 6), [9, 4, 2, 8]);
  assert.equal(chooseGenerativeReferences(distances, weights, 20).length, MAX_GENERATIVE_REFERENCES);
  assert.deepEqual(chooseGenerativeReferences(null, [1, 5, 2], 2), [1, 2], "without poses the best-weighted photos");
  assert.deepEqual(chooseGenerativeReferences([], [], 3), []);
});

test("R41 face bounds follow the scaled scene and stay inside it", () => {
  assert.deepEqual(generativeFaceBounds({ x: 0.36, y: 0.25, width: 0.13, height: 0.11 }, 848, 1247, 1),
    { x: 305.28, y: 311.75, width: 110.24, height: 137.17 });
  assert.deepEqual(generativeFaceBounds({ x: 0.9, y: 0.9, width: 0.3, height: 0.3 }, 1000, 1000, 0.5),
    { x: 450, y: 450, width: 50, height: 50 });
  assert.equal(generativeFaceBounds({ x: 0.1, y: 0.1, width: 0, height: 0.2 }, 100, 100), null);
  assert.equal(generativeFaceBounds(null, 100, 100), null);
  assert.deepEqual(fitWithin(5120, 2880, 2048), { width: 2048, height: 1152, scale: 0.4 });
  assert.deepEqual(fitWithin(848, 1247, 2048), { width: 848, height: 1247, scale: 1 }, "never enlarged");
});

test("R41 cost text is a list-price estimate, none invented for OpenAI", () => {
  assert.equal(describeGenerativeCost("gemini", { price_usd: { "1K": 0.067, "2K": 0.101 } }, 4, "2K"),
    "Tahmini ücret: 4 × 0,101 $ = 0,40 $ (liste fiyatı; Gemini görüntü modellerinin ücretsiz API kotası yok). Her aday ayrı bir istektir.");
  assert.match(describeGenerativeCost("openai", {}, 2, "2K"), /ücret tahmini yapmaz/);
  assert.match(describeGenerativeCost("gemini", { price_usd: { "2K": null } }, 3, "2K"), /3 aday ayrı ayrı faturalanır/);
});

test("R41 relative identity: 100 is the person's own photo level, a stranger stays near 0", () => {
  assert.equal(relativeIdentity(0.8865, 0.8925), 99);
  assert.equal(relativeIdentity(0.8809, 0.8925), 99);
  assert.equal(relativeIdentity(0.84, 0.8925), 94);
  assert.equal(relativeIdentity(0.0618, 0.8925), 7);
  assert.equal(relativeIdentity(0.95, 0.8925), 100, "capped");
  assert.equal(relativeIdentity(-0.2, 0.8925), 0);
  for (const level of [null, "", 0.2, 1.2, "nan"]) assert.equal(relativeIdentity(0.88, level), null);
});

const HEADERS = {
  "x-retake-edit-mode": "generative", "x-retake-generative-provider": "gemini",
  "x-retake-generative-model": "gemini-3.1-flash-image", "x-retake-generative-requested": "4",
  "x-retake-generative-delivered": "3", "x-retake-generative-scores": "0.8900,0.8700,0.8500,",
  "x-retake-generative-errors": "quota:1", "x-retake-generative-cost": "0.303",
  "x-retake-similarity": "0.8900", "x-retake-similarity-before": "0.8809", "x-retake-identity-photo-level": "0.8925"
};

test("R41 generative line uses fixed words and engine numbers only", () => {
  assert.equal(describeGenerative(HEADERS),
    "Yeniden üretim: Gemini (gemini-3.1-flash-image) · 4 adaydan 3 tanesi üretildi · adayların kosinüsü 0,8900 · 0,8700 · 0,8500 (en yüksek seçildi) · üretilemeyen: 1 × kota/hız sınırı · ücret 0,30 $ (tahmini)");
  assert.equal(describeGenerative({ ...HEADERS, "x-retake-edit-mode": "ultra" }), "");
  assert.equal(describeGenerative({ ...HEADERS, "x-retake-generative-provider": "<img>" }), "");
  const odd = describeGenerative({ ...HEADERS, "x-retake-generative-model": "x y", "x-retake-generative-errors": "pwned:9,timeout:2",
    "x-retake-generative-cost": "1e9" });
  assert.doesNotMatch(odd, /x y|pwned|1e9/);
  assert.match(odd, /2 × zaman aşımı/);
});

test("R41 report explains the relative score and the regeneration", () => {
  const report = buildDiagnosticReport({ headers: { ...HEADERS, "x-retake-quality-revision": EXPECTED_QUALITY_REVISION },
    health: { quality_revision: EXPECTED_QUALITY_REVISION, generative: { providers: { gemini: { model: "gemini-3.1-flash-image" } } } } });
  assert.match(report, /Yeniden üretim: Gemini \(gemini-3\.1-flash-image\)/);
  assert.match(report, /Kimlik kendi fotoğraflarına göre: %100 \(%100 = kişinin kendi fotoğraflarının ortak kimliğe tipik benzerliği/);
  assert.match(report, /generative: \{"providers"/);
});

test("R41 page has the regenerate panel and the shell caches its module", async () => {
  const [html, sw, app] = await Promise.all([readFile("index.html", "utf8"), readFile("sw.js", "utf8"), readFile("app.js", "utf8")]);
  for (const id of ["generativeRow", "generativeProvider", "generativeCandidates", "generativeSize", "generativeInstruction",
    "generativeCost", "generativeButton", "generativeNote", "useResultAsTargetButton", "generativePolish"]) {
    assert.match(html, new RegExp(`id="${id}"`), id);
    assert.match(app, new RegExp(`\\$\\("#${id}"\\)`), id);
  }
  assert.match(sw, /"\.\/src\/generative\.js"/);
  assert.match(app, /"\/api\/generate"/);
  assert.match(app, /consent: true/);
});

test("R42 free local provider: first in the list, no upload, no cost, polish chain", async () => {
  const { PROVIDER_ORDER, PROVIDER_LABELS, MAX_LOCAL_REFERENCES } = await import("../src/generative.js");
  assert.deepEqual([...PROVIDER_ORDER], ["local", "gemini", "openai"]);
  assert.equal(PROVIDER_LABELS.local, "Bu bilgisayar (ücretsiz)");
  assert.equal(MAX_LOCAL_REFERENCES, 4);
  assert.match(describeGenerativeCost("local", { price_usd: { "2K": 0 }, free: true }, 4, "2K"),
    /^Ücretsiz: bu bilgisayarın ekran kartında çalışır, fotoğraflar bilgisayardan çıkmaz/);
  const line = describeGenerative({ ...HEADERS, "x-retake-generative-provider": "local", "x-retake-generative-model": "flux2-klein-4b",
    "x-retake-generative-cost": "", "x-retake-generative-errors": "" });
  assert.match(line, /^Yeniden üretim: bu bilgisayar \(flux2-klein-4b\)/);
  assert.match(line, /kafa bölgesi yeniden çizildi · ücretsiz$/);
  const app = await readFile("app.js", "utf8");
  assert.match(app, /if \(polishBlob\) await polishRegenerated\(polishBlob, polishMeta\);/);
  assert.match(app, /runFaceFusionEdit\(\{ automatic: true, depth: "standard", chain: "redraw-polish", redrawDiagnostics \}\)/);
});
