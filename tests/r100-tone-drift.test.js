import test from "node:test";
import assert from "node:assert/strict";
import { describeToneDrift, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("R100 tone drift line names the direction, before and after, and the partial cap", () => {
  assert.equal(describeToneDrift("v1;before=+7.4,-1.2;after=+3.1,-0.3;cap=hit;mode=partial"),
    "Ten ilişkisi farkı (Lab, düzeltme öncesi → sonrası; yalnız ölçüm): yüz daha yeşil 7,4 → 3,1; yüz daha sarı 1,2 → 0,3. Kısmi düzeltme sınırı (×0,75, en çok 5) farkın tamamını kapatmaya yetmedi.");
  assert.match(describeToneDrift("v1;before=-3.0,+2.0;after=+1.0,+0.2;cap=ok;mode=full"), /yüz daha kırmızı 3,0 → ters yöne 1,0; yüz daha mavi 2,0 → 0,2\.$/);
  assert.match(describeToneDrift("v1;before=+0.2,+0.1;after=+0.1,+0.0;cap=ok;mode=partial"), /belirgin fark yok/);
  assert.equal(describeToneDrift("v1;status=unmeasured"), "Ten ilişkisi farkı (motor ölçümü): ölçülemedi.");
  for (const value of ["", "v1;status=not-attempted", "before=+1.0,+1.0", "v1;before=abc", undefined]) assert.equal(describeToneDrift(value), "", String(value));
});

test("R100 report carries the tone drift line and the revision reached three digits", () => {
  const report = buildDiagnosticReport({ headers: { "x-retake-tone-drift": "v1;before=+6.0,+0.0;after=+2.5,+0.0;cap=hit;mode=partial", "x-retake-skin-tone": "applied" } });
  assert.match(report, /Ten ilişkisi farkı/);
  assert.match(EXPECTED_QUALITY_REVISION, /-r(1\d\d|[2-9]\d\d)$/);
});
