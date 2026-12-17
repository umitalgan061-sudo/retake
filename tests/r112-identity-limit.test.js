import test from "node:test";
import assert from "node:assert/strict";
import { describeIdentityLimit, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("R112 names the limits in Turkish with the measured numbers", () => {
  assert.equal(describeIdentityLimit("v1;achieved=0.7180;before=0.8730;ref_level=0.7400;pools=3;pool_best=consensus;pool_spread=0.006;pose_best=0.300;pose_close=0;face_px=164;limits=original-higher,pose-gap,pool-flat;est=1"),
    "Kimliği sınırlayan etkenler (motor tahmini): orijinal fotoğraftaki yüz sonuçtan daha yüksek puan alıyor; takas kimlik kaybettiriyor; "
    + "referans fotoğraflarından hiçbiri bu baş açısına yakın değil; farklı referans grupları aynı sonucu verdi, referans seçimi burada fark yaratmıyor "
    + "(orijinal 0,873, sonuç 0,718, yakın açılı referans 0, 3 referans grubu arasında fark 0,006). ArcFace kosinüsü yüzde benzerlik değildir.");
  assert.equal(describeIdentityLimit("v1;achieved=0.7000;pools=0;pose=unmeasured;limits=none;est=1"),
    "Kimliği sınırlayan etkenler (motor tahmini): ölçülen etkenlerde belirgin bir sınır görülmedi (baş açısı karşılaştırması ölçülmedi). ArcFace kosinüsü yüzde benzerlik değildir.");
});

test("R112 unmeasured, malformed and in the report", () => {
  assert.equal(describeIdentityLimit("v1;status=unmeasured"), "Kimliği sınırlayan etkenler: ölçülemedi.");
  for (const value of ["", "limits=pose-gap", "v1;achieved=<b>;limits=pose-gap", undefined]) assert.equal(describeIdentityLimit(value), "", String(value));
  assert.doesNotMatch(describeIdentityLimit("v1;achieved=0.7000;pools=0;limits=<script>;est=1"), /script/);
  const report = buildDiagnosticReport({ headers: { "x-retake-identity-limit": "v1;achieved=0.7000;pools=0;pose_best=0.300;pose_close=0;limits=pose-gap;est=1" } });
  assert.match(String(report.text ?? report), /bu baş açısına yakın değil/);
  assert.match(EXPECTED_QUALITY_REVISION, /-r(11[4-9]|1[2-9]\d|[2-9]\d{2})$/);
});
