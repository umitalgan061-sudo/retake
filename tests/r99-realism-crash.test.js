import test from "node:test";
import assert from "node:assert/strict";
import { describeRealismCrash, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("R99 realism crash line names the class, exit code and memory at the crash", () => {
  const text = describeRealismCrash("v1;crashes=1;class=ram-oom;rc=0xC0000005;ram=96;retry=off");
  assert.equal(text, "Gerçekçilik süreci çökmesi: 1 kez, son neden: sistem belleği (RAM) yetmedi (çıkış kodu 0xC0000005). O anda sistem RAM doluluğu: %96, bellek baskısı olası neden.");
  assert.match(describeRealismCrash("v1;crashes=2;class=cuda-oom;rc=1;ram=60;retry=on"), /GPU belleği yetmedi \(çıkış kodu 1\)\. O anda sistem RAM doluluğu: %60\. Tek çökmeden sonra/);
  assert.match(describeRealismCrash("v1;crashes=1;class=weird;rc=none"), /neden belirlenemedi\.$/);
  for (const value of ["", "v1;crashes=0", "crashes=1", "v1;crashes=abc", undefined]) assert.equal(describeRealismCrash(value), "", String(value));
});

test("R99 report carries the crash line next to the worker-crash stop", () => {
  const report = buildDiagnosticReport({ headers: { "x-retake-ultra-realism-stop": "worker-crash", "x-retake-realism-crash": "v1;crashes=1;class=access-violation;rc=0xC0000005;ram=95;retry=off" } });
  assert.match(report, /rapor üretemeden kapandı/);
  assert.match(report, /bellek erişim hatasıyla kapandı/);
  assert.match(EXPECTED_QUALITY_REVISION, /-r(99|[1-9]\d{2,})$/);
});
