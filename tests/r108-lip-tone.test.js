import test from "node:test";
import assert from "node:assert/strict";
import { describeLipTone, describeMultiObjective, buildDiagnosticReport } from "../src/diagnostics.js";

test("R108 lip line gives the change against the skin and the warnings", () => {
  assert.equal(describeLipTone("v1;lips=+27.2,-9.9,+6.8;teeth=closed;flags=lips-pale,lips-lighter"),
    "Dudak ve diş tonu (çevredeki cilde göre fotoğraf–sonuç farkı; tahmini ölçüm, yalnız rapor, seçimi değiştirmez): "
    + "dudak parlaklığı cilde göre +%27, kırmızılık −9,9, ağız kapalı. Uyarı: dudak solmuş görünüyor, dudak cilde göre açılmış.");
  assert.match(describeLipTone("v1;lips=+0.0,+0.0,+0.0;teeth=-42.3;flags=teeth-duller"), /diş parlaklığı −%42\. Uyarı: dişler matlaşmış veya kaybolmuş\.$/);
  assert.match(describeLipTone("v1;lips=+1.0,+0.2,-0.1;teeth=hidden"), /diş görünmüyor\.$/);
});

test("R108 unmeasured, malformed and the multi-objective names", () => {
  assert.equal(describeLipTone("v1;status=unmeasured:too-small"), "Dudak ve diş tonu (motor ölçümü): ölçülemedi (too-small).");
  assert.equal(describeLipTone("v1;lips=<b>"), "");
  assert.equal(describeLipTone(""), "");
  assert.match(describeMultiObjective("v1;status=no-eligible;candidates=2;winner=v1;measured=identity,lips;vetoes=lips-pale,teeth-duller"),
    /kimlik, dudak\/diş tonu ile birlikte .*uyarı: dudak solmuş, dişler matlaşmış\/kaybolmuş/);
  const report = buildDiagnosticReport({ headers: { "x-retake-lip-tone": "v1;lips=+0.0,+0.0,+0.0;teeth=closed" } });
  assert.match(String(report.text ?? report), /Dudak ve diş tonu \(çevredeki/);
});
