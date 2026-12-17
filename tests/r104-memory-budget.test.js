import test from "node:test";
import assert from "node:assert/strict";
import { describeMemoryBudget, buildDiagnosticReport } from "../src/diagnostics.js";

const SHADOW = "v1;mode=shadow;checks=9;low=2;would_wait=2;min_free_ram=1810;min_free_commit=2400;"
  + "threshold_ram=3072;threshold_commit=4096;steps=facefusion:7,realism:2;low_steps=realism:2";

test("R104 shadow line says the decision did not change", () => {
  assert.equal(describeMemoryBudget(SHADOW),
    "Bellek bütçesi (gölge, karar değişmedi): 9 ağır adımın 2 tanesinde boş bellek eşiğin altındaydı (RAM eşiği 3072 MB); "
    + "en düşük boş RAM 1810 MB, en düşük boş taahhüt (RAM + sayfa dosyası) 2400 MB. "
    + "Koruma açık olsaydı şu adımlardan önce beklerdi: fotogerçekçilik ×2.");
});

test("R104 guard, healthy, unmeasured and malformed", () => {
  const guard = describeMemoryBudget("v1;mode=guard;checks=4;low=1;recovered=1;continued_low=0;waited_s=9;min_free_ram=1500;threshold_ram=3072;threshold_commit=4096;low_steps=realism:1");
  assert.match(guard, /^Bellek koruması açık \(deneysel\): .* toplam 9 sn beklendi; 1 adımda bellek düzeldi, 0 adımda düşük kaldı/);
  assert.match(guard, /Hiçbir uygulama kapatılmadı\.$/);
  assert.equal(describeMemoryBudget("v1;mode=shadow;checks=5;low=0;would_wait=0;min_free_ram=9000;threshold_ram=3072;threshold_commit=4096"),
    "Bellek bütçesi: 5 ağır adımın hiçbirinde bellek eşiğin altına inmedi (en düşük boş RAM 9000 MB).");
  assert.equal(describeMemoryBudget("v1;mode=shadow;checks=2;status=unmeasured"), "Bellek bütçesi ölçülmedi.");
  assert.equal(describeMemoryBudget("v1;mode=shadow;checks=0;status=no-heavy-step"), "");
  assert.equal(describeMemoryBudget("v1;mode=shadow;checks=2;low=5"), "");
  assert.equal(describeMemoryBudget("v1;mode=<b>"), "");
});

test("R104 line is part of the diagnostic report", () => {
  const report = buildDiagnosticReport({ headers: { "x-retake-memory-budget": SHADOW } });
  assert.match(String(report.text ?? report), /Bellek bütçesi \(gölge/);
});
