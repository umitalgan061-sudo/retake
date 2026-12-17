import test from "node:test";
import assert from "node:assert/strict";
import { describeBeardTone, describeMultiObjective, buildDiagnosticReport } from "../src/diagnostics.js";

test("R109 beard line compares the delivered lower face with the person's own", () => {
  assert.equal(describeBeardTone("v1;delivered=-25.6,-1.0,-1.9;photo=-0.3,+0.2,-0.1;person=-50.0,+1.0,+3.0;gap=+24.4;texture=1.31;flags=beard-lighter"),
    "Sakal tonu (alt yüzün yanağa göre farkı, Lab L; tahmini ölçüm, yalnız rapor, seçimi değiştirmez): "
    + "sonuçta alt yüz yanaktan −26 L, kişinin kendi fotoğraflarında −50 L (fark +24), ince doku yanağın 1,31 katı. "
    + "Uyarı: sakal kişinin kendisinden belirgin açık.");
  assert.match(describeBeardTone("v1;delivered=-0.3,+0.2,-0.1;photo=-0.3,+0.2,-0.1;person=unmeasured;texture=1.44"),
    /alt yüz yanaktan 0 L, kişinin profili ölçülmedi, ince doku yanağın 1,44 katı\.$/);
});

test("R109 unmeasured, malformed and names", () => {
  assert.equal(describeBeardTone("v1;status=unmeasured:no-mesh"), "Sakal tonu (motor ölçümü): ölçülemedi (no-mesh).");
  assert.equal(describeBeardTone("v1;delivered=<b>"), "");
  assert.equal(describeBeardTone(""), "");
  assert.match(describeMultiObjective("v1;status=no-eligible;candidates=2;winner=v1;measured=identity,beard;vetoes=beard-lighter"),
    /kimlik, sakal tonu ile birlikte .*uyarı: sakal kişinin kendisinden açık/);
  const report = buildDiagnosticReport({ headers: { "x-retake-beard-tone": "v1;delivered=-1.0,+0.0,+0.0;photo=-1.0,+0.0,+0.0;person=unmeasured;texture=1.40" } });
  assert.match(String(report.text ?? report), /Sakal tonu \(alt yüzün/);
});
