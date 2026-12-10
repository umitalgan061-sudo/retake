// R40: inputs that already show the person, honest no-op names, the 3D yaw
// estimate and the age of a recovered result.
import test from "node:test";
import assert from "node:assert/strict";
import { RIGID_INDICES, planShapeWarp, shapeSampleFromMesh, summarizeFaceShape3d } from "../src/face-shape.js";
import { JAW_INDICES, JAW_ANCHOR_INDICES } from "../src/head-geometry.js";
import {
  assessInputDifficulty, describeFluxStatus, describeInputIdentity, estimateYawFromMesh, estimateYawFromShape3d
} from "../src/quality.js";
import { buildDiagnosticReport, describeResultAge, describeUnverifiedRounds, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

// The synthetic head of face-shape.test.js (x right, y down, z away from the camera).
const RIGID_MODEL = {
  33: [-0.95, 0, 0.1], 133: [-0.35, 0.02, 0.05], 263: [0.95, 0, 0.1], 362: [0.35, 0.02, 0.05],
  168: [0, -0.05, -0.05], 6: [0, 0.15, -0.12], 197: [0, 0.35, -0.2], 195: [0, 0.5, -0.27],
  5: [0, 0.68, -0.33], 4: [0, 0.8, -0.38], 1: [0, 0.9, -0.4], 10: [0, -0.9, -0.02], 151: [0, -0.6, -0.08], 9: [0, -0.3, -0.06]
};
const JAW_MODEL = JAW_INDICES.map((_, index) => {
  const angle = Math.PI * index / (JAW_INDICES.length - 1);
  return [-Math.cos(angle) * 1.25, 0.35 + Math.sin(angle) * 1.25, 0.55 - Math.sin(angle) * 0.45];
});
const EXTRA = { 61: [-0.45, 1.15, -0.2], 291: [0.45, 1.15, -0.2], 13: [0, 1.12, -0.28], 14: [0, 1.16, -0.28] };
function rotation(yaw, pitch, roll) {
  const [a, b, c] = [yaw, pitch, roll].map((deg) => deg * Math.PI / 180);
  const ry = [[Math.cos(a), 0, Math.sin(a)], [0, 1, 0], [-Math.sin(a), 0, Math.cos(a)]];
  const rx = [[1, 0, 0], [0, Math.cos(b), -Math.sin(b)], [0, Math.sin(b), Math.cos(b)]];
  const rz = [[Math.cos(c), -Math.sin(c), 0], [Math.sin(c), Math.cos(c), 0], [0, 0, 1]];
  const m = (p, q) => p.map((row) => [0, 1, 2].map((j) => row.reduce((sum, value, k) => sum + value * q[k][j], 0)));
  return m(rz, m(rx, ry));
}
const W = 1000, H = 1200;
function view({ yaw = 0, pitch = 0, roll = 0, scale = 120, flat = false } = {}) {
  const R = rotation(yaw, pitch, roll);
  const project = (p) => {
    const r = [0, 1, 2].map((i) => R[i][0] * p[0] + R[i][1] * p[1] + R[i][2] * p[2]);
    return { x: (500 + scale * r[0]) / W, y: (520 + scale * r[1]) / H, z: flat ? 0 : (scale * r[2]) / W };
  };
  const landmarks = Array.from({ length: 478 }, () => ({ x: 0.5, y: 0.5, z: 0 }));
  for (const [index, p] of Object.entries({ ...RIGID_MODEL, ...EXTRA })) landmarks[index] = project(p);
  JAW_INDICES.forEach((index, i) => { landmarks[index] = project(JAW_MODEL[i]); });
  JAW_ANCHOR_INDICES.forEach((index) => { if (!RIGID_MODEL[index] && !EXTRA[index]) landmarks[index] = project([0, 0.4, 0]); });
  return landmarks;
}

test("R40 3D yaw follows the true head turn, whatever the pitch and roll", () => {
  assert.equal(RIGID_INDICES.slice(0, 4).join(","), "33,133,263,362");
  for (const pose of [{ yaw: 0 }, { yaw: -30 }, { yaw: 30, pitch: 10 }, { yaw: -18, roll: 12 }, { yaw: 40, pitch: -8, roll: -5 }]) {
    const yaw = estimateYawFromShape3d(shapeSampleFromMesh(view(pose), W, H));
    assert.ok(Math.abs(Math.abs(yaw) - Math.abs(pose.yaw)) <= 1, `${JSON.stringify(pose)} -> ${yaw}`);
  }
});

test("R40 3D yaw agrees with the 3D shape fit (the report's 'baş açısı') for frontal references", () => {
  // The shape plan's yaw is relative to the seed reference's pose; with the
  // usual near-frontal reference bank it is the absolute turn.
  const profile = summarizeFaceShape3d([0, 3, -3, 2, -2].map((yaw, index) => ({
    sample: shapeSampleFromMesh(view({ yaw, pitch: index % 2 ? 3 : -2 }), W, H), weight: 1
  })));
  const target = shapeSampleFromMesh(view({ yaw: -30, pitch: 4 }), W, H);
  const plan = planShapeWarp(target, profile);
  assert.ok(plan, "the 3D plan is trusted");
  assert.ok(Math.abs(Math.abs(estimateYawFromShape3d(target)) - Math.abs(plan.yaw)) <= 2, `${estimateYawFromShape3d(target)} vs ${plan.yaw}`);
});

test("R40 a -30° head is 'turned', not 'profile' (the production misreading)", () => {
  const yaw = estimateYawFromShape3d(shapeSampleFromMesh(view({ yaw: -30 }), W, H));
  const assessment = assessInputDifficulty({ faceWidth: 78, faceHeight: 106, yaw });
  assert.deepEqual(assessment.reasons, ["tiny-face", "turned"]);
  assert.match(assessment.text, /baş yana dönük \(yaklaşık 30°\)/);
});

test("R40 3D yaw needs real depth and valid points; the 2D fallback uses tan", () => {
  assert.equal(estimateYawFromShape3d(shapeSampleFromMesh(view({ yaw: -30, flat: true }), W, H)), null);
  assert.equal(estimateYawFromShape3d(null), null);
  assert.equal(estimateYawFromShape3d({ rigid: [[0, 0, 1], [1, 0, 1], [2, 0, Number.NaN], [3, 0, 1]] }), null);
  const mesh = Array.from({ length: 478 }, () => ({ x: 0.5, y: 0.5 }));
  mesh[234] = { x: 0.3, y: 0.5 }; mesh[454] = { x: 0.7, y: 0.5 }; mesh[1] = { x: 0.62, y: 0.52 };
  // Offset 0.6: asin would say 37°, tan says 31°.
  assert.equal(estimateYawFromMesh(mesh), 31);
  mesh[1] = { x: 0.95, y: 0.52 };   // nose beyond the cheek line (extreme turn) stays finite
  assert.ok(estimateYawFromMesh(mesh) > 60);
});

test("R40 input identity text: numbers from the engine, no claim without them", () => {
  const text = describeInputIdentity("already-matching", "0.8809", "0.8925");
  assert.match(text, /zaten kendi fotoğrafları düzeyinde benziyordu \(orijinal 0,8809 ≥ eşik 0,8725, kosinüs\)/);
  assert.match(text, /bilerek küçük tutuldu/);
  assert.match(describeInputIdentity("already-matching", "", "nan"), /benziyordu; yüzdeki/);
  assert.match(describeInputIdentity("reference-photo"), /referans bankasında/);
  for (const status of ["below-level", "unmeasured", "", undefined, "<b>x</b>"]) assert.equal(describeInputIdentity(status, "0.9", "0.89"), "");
});

test("R40 no-op rounds say which gate fired; old engines keep a readable name", () => {
  assert.match(describeUnverifiedRounds("small-change:8"), /yüz değişimi anlamlı eşiğin altında \(yüz zaten referans kişiye benziyor olabilir\) × 8/);
  assert.match(describeUnverifiedRounds("unchanged:2"), /yüz hiç değişmedi \(yüz algılama veya model sorunu olabilir\) × 2/);
  assert.match(describeUnverifiedRounds("NoOpSwapError:8"), /anlamlı yüz değişimi oluşmadı × 8/);
});

test("R40 FLUX stopped by its budget is not 'not configured'", () => {
  assert.equal(describeFluxStatus("budget-stopped"), "FLUX.2 · kazanım getirmediği için bu işte durduruldu");
  assert.equal(describeFluxStatus("not-configured"), "FLUX.2 · yapılandırılmadı");
});

test("R40 report: matched input, early stops, result age and missing newer diagnostics", () => {
  assert.equal(EXPECTED_QUALITY_REVISION, "portrait-quality-20261210-r40");
  const report = buildDiagnosticReport({
    headers: {
      "x-retake-input-identity": "already-matching", "x-retake-similarity-before": "0.8809",
      "x-retake-identity-photo-level": "0.8925", "x-retake-ultra-search-stop": "input-already-matching",
      "x-retake-ultra-realism-stop": "input-matched-convergence",
      "x-retake-quality-revision": "portrait-quality-20261209-r38", "x-retake-finished-at": "2026-12-10T01:11:00Z"
    },
    health: { quality_revision: EXPECTED_QUALITY_REVISION, input_identity_awareness: true },
    createdAt: new Date("2026-12-10T05:11:13Z")
  });
  assert.match(report, /Giriş yüzü referans kişiye zaten kendi fotoğrafları düzeyinde benziyordu/);
  assert.match(report, /Arama: giriş yüzü zaten referans düzeyindeydi ve hiçbir aday kimliği anlamlı değiştirmedi; kalan turlar atlandı\./);
  assert.match(report, /Gerçekçilik: giriş yüzü zaten referans düzeyindeydi/);
  assert.match(report, /yeni sürümün tanıları raporda yok/);
  assert.match(report, /Sonucun üretildiği zaman: 2026-12-10T01:11:00Z \(rapordan 4 saat önce\)/);
  assert.match(report, /input_identity_awareness: true/);
  // A newer result than the engine (or the same revision) adds no such note.
  const same = buildDiagnosticReport({ headers: { "x-retake-quality-revision": EXPECTED_QUALITY_REVISION }, health: { quality_revision: EXPECTED_QUALITY_REVISION } });
  assert.doesNotMatch(same, /tanıları raporda yok/);
});

test("R40 result age: strict format, recent results get no age", () => {
  const now = new Date("2026-12-10T05:00:00Z");
  assert.equal(describeResultAge("2026-12-10T04:50:00Z", now), "Sonucun üretildiği zaman: 2026-12-10T04:50:00Z");
  assert.equal(describeResultAge("2026-12-10T04:20:00Z", now), "Sonucun üretildiği zaman: 2026-12-10T04:20:00Z (rapordan 40 dk önce)");
  assert.equal(describeResultAge("2026-12-08T04:00:00Z", now), "Sonucun üretildiği zaman: 2026-12-08T04:00:00Z (rapordan 2 gün önce)");
  for (const value of ["", "yesterday", "2026-12-10 04:00:00", "2026-12-10T04:00:00+03:00", null]) assert.equal(describeResultAge(value, now), "");
});
