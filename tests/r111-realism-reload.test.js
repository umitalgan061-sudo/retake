import test from "node:test";
import assert from "node:assert/strict";
import { describeRealismReload, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("R111 reload line gives the reported seconds and marks the saving as an estimate", () => {
  assert.equal(describeRealismReload("v1;launches=3;reports=2;load_s=80.0;first_load_s=42.0;render_s=116.5;would_save_s=38.0;est=1"),
    "Gerçekçilik süreci: 3 kez başlatıldı, model yükleme toplam 80,0 sn (ilki 42,0 sn), işleme toplam 116,5 sn. "
    + "Süreç açık kalsaydı yaklaşık 38,0 sn kazanılabilirdi (tahmin, ölçülmedi).");
  assert.equal(describeRealismReload("v1;launches=1;reports=1;load_s=42.0;first_load_s=42.0;render_s=61.5"),
    "Gerçekçilik süreci: 1 kez başlatıldı, model yükleme toplam 42,0 sn (ilki 42,0 sn), işleme toplam 61,5 sn.");
  assert.equal(describeRealismReload("v1;launches=2;reports=0"),
    "Gerçekçilik süreci: 2 kez başlatıldı; model yükleme süresi raporlanmadı (ölçülmedi).");
});

test("R111 ignores empty or malformed values and appears in the report", () => {
  for (const value of ["", "v1;launches=0", "launches=2", "v1;launches=x", undefined]) assert.equal(describeRealismReload(value), "", String(value));
  assert.equal(describeRealismReload("v1;launches=2;load_s=<b>;first_load_s=1.0"), "Gerçekçilik süreci: 2 kez başlatıldı; model yükleme süresi raporlanmadı (ölçülmedi).");
  const report = buildDiagnosticReport({ headers: { "x-retake-realism-reload": "v1;launches=2;reports=2;load_s=60.0;first_load_s=30.0;render_s=40.0;would_save_s=30.0;est=1" } });
  assert.match(String(report.text ?? report), /Süreç açık kalsaydı yaklaşık 30,0 sn/);
  assert.match(EXPECTED_QUALITY_REVISION, /-r(1[1-9]\d|[2-9]\d{2})$/);
});
