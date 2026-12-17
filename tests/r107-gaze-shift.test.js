import test from "node:test";
import assert from "node:assert/strict";
import { describeGazeShift, describeMultiObjective, buildDiagnosticReport } from "../src/diagnostics.js";

test("R107 gaze line gives each eye's move in eye widths and flags divergence", () => {
  assert.equal(describeGazeShift("v1;eye_r=+0.150,+0.000;eye_l=-0.140,+0.000;max=0.150;shifted=eye_r,eye_l;diverged=1"),
    "Bakış yönü (koyu iris/göz bebeği merkezinin fotoğrafa göre kayması; tahmini ölçüm, yalnız rapor, seçimi değiştirmez): "
    + "sağ göz göz genişliğinin %15'i kadar (bakış kaymış görünüyor), sol göz göz genişliğinin %14'i kadar (bakış kaymış görünüyor). "
    + "İki göz ters yönlere kaymış görünüyor.");
  assert.match(describeGazeShift("v1;eye_r=+0.010,+0.000;eye_l=closed;max=0.010"), /sağ göz göz genişliğinin %1'i kadar, sol göz fotoğrafta kapalı\/dar\.$/);
});

test("R107 unmeasured and malformed", () => {
  assert.equal(describeGazeShift("v1;status=unmeasured:no-mesh"), "Bakış yönü (motor ölçümü): ölçülemedi (no-mesh).");
  assert.match(describeGazeShift("v1;eye_r=closed;eye_l=closed;status=unmeasured:no-open-eye"), /sağ göz fotoğrafta kapalı\/dar, sol göz fotoğrafta kapalı\/dar\.$/);
  assert.equal(describeGazeShift("v1;eye_r=<b>"), "");
  assert.equal(describeGazeShift(""), "");
});

test("R107 gaze is named in the multi-objective line and in the report", () => {
  assert.match(describeMultiObjective("v1;status=no-eligible;candidates=2;winner=v1;measured=identity,gaze;vetoes=gaze-shifted,gaze-diverged"),
    /kimlik, bakış yönü ile birlikte .*uyarı: bakış yönü kaymış, gözler farklı yönlere bakıyor/);
  const report = buildDiagnosticReport({ headers: { "x-retake-gaze-shift": "v1;eye_r=+0.000,+0.000;eye_l=+0.000,+0.000;max=0.000" } });
  assert.match(String(report.text ?? report), /Bakış yönü \(koyu iris/);
});
