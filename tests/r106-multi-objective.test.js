import test from "node:test";
import assert from "node:assert/strict";
import { describeMultiObjective, buildDiagnosticReport } from "../src/diagnostics.js";

test("R106 differs line names the gains and the identity cost", () => {
  const text = describeMultiObjective("v1;status=differs;candidates=9;winner=v4;measured=identity,naturalness,regions,eyes;"
    + "vetoes=eyes-lowered;balanced=v7;identity_cost=-0.0060;gains=naturalness:+0.12,eyes:+0.35");
  assert.equal(text, "Çok ölçütlü kalite (gölge, seçim değişmedi): 9 aday kimlik, doğallık, en zayıf fotoğraf bölgesi, göz açıklığı ile birlikte karşılaştırıldı; "
    + "seçilen adayda uyarı: göz kapakları düşmüş; dengeli seçim başka bir adayı alırdı (doğallık +12 puan, göz açıklığı +35 puan; kimlik kosinüsü -0,0060).");
});

test("R106 agree, no-eligible, unmeasured and malformed", () => {
  assert.match(describeMultiObjective("v1;status=agree;candidates=5;winner=v2;measured=identity,naturalness;balanced=v2;identity_cost=+0.0000"),
    /dengeli seçim de aynı adayı alırdı\.$/);
  assert.match(describeMultiObjective("v1;status=no-eligible;candidates=1;winner=v1;measured=identity,regions;vetoes=region-border"),
    /seçilen adayda uyarı: kenar geçişi zayıf; uyarısız ve kimliği yakın bir aday yoktu\.$/);
  assert.equal(describeMultiObjective("v1;status=unmeasured:winner;candidates=0;winner=v1"), "Çok ölçütlü kalite karşılaştırması ölçülmedi.");
  assert.equal(describeMultiObjective("v1;status=<x>"), "");
});

test("R106 line is in the diagnostic report", () => {
  const report = buildDiagnosticReport({ headers: { "x-retake-multi-objective": "v1;status=agree;candidates=5;winner=v2;measured=identity;balanced=v2;identity_cost=+0.0000" } });
  assert.match(String(report.text ?? report), /Çok ölçütlü kalite \(gölge/);
});
