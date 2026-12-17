import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { buildDiagnosticReport, describePhotoProfile, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

const PROFILE = "v1;status=ok;face=462;sharp=3773.99;noise=0.401;block=1.009;motion=0.24;luma=156;cct=7150;light=right:0.206;dof=deep;pose=frontal:3.1/-2.0/0.4;eyes=open;mouth=closed";
const PLAN = "mode=shadow;route=high-quality-swap;budget=4;boost=1024;stages=realism,fine_regions,grain_match;difficulty=0.1;factors=none";

test("R53 shows the photo profile and labels the plan as advisory", () => {
  const report = buildDiagnosticReport({ headers: { "x-retake-photo-profile": PROFILE, "x-retake-plan": PLAN } });
  assert.match(report, /Fotoğraf analizi: yüz 462 px · poz frontal/);
  assert.match(report, /renk sıcaklığı ≈ 7150 K \(yaklaşık\)/);
  assert.match(report, /Bakış, ifade, gözlük, örtülme, sakal\/saç: ölçülmedi/);
  assert.match(report, /Önerilen plan \(gölge mod, kararları henüz değiştirmez\): yüksek kaliteli yüz değiştirme · aday bütçesi 4/);
});

test("R53 never shows unmeasured as good and rejects odd values", () => {
  const lines = describePhotoProfile({ "x-retake-photo-profile": "v1;status=ok;face=90;pose=unmeasured;eyes=unmeasured" });
  assert.match(lines[0], /poz ölçülmedi/);
  assert.match(lines[0], /gözler ölçülmedi/);
  assert.deepEqual(describePhotoProfile({ "x-retake-photo-profile": "<img src=x>" }), []);
  assert.deepEqual(describePhotoProfile({ "x-retake-plan": "mode=shadow;route=evil" }), []);
  assert.match(describePhotoProfile({ "x-retake-photo-profile": "v1;status=unreadable" })[0], /yapılamadı \(unreadable\)/);
});

test("R53 revision and shell cache", async () => {
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-\d{8}-r(5[3-9]|[6-9]\d|[1-9]\d{2,})$/);
  const sw = await readFile(new URL("../sw.js", import.meta.url), "utf8");
  assert.match(sw, /const SHELL_CACHE = "retake-shell-v(6\d|[7-9]\d|[1-9]\d{2,})";/);
});
