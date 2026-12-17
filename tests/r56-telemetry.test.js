import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { describeStageTiming, describeResources, buildDiagnosticReport, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("R56 stage timing names the longest stages and says model loading is not separated", () => {
  const line = describeStageTiming("v1;identity=182.4x6;realism-final=95.0x1;judge=0.2x1;queue=0.0;total=643.1");
  assert.equal(line, "Aşama süreleri (motor ölçümü): kimlik geçişi 182 sn ×6 · son fotogerçekçilik 95 sn · toplam 643 sn, "
    + "işe başlama beklemesi 0.0 sn. Model yükleme ayrıca ölçülmedi (aşama süresinin içinde).");
});

test("R56 stage timing rejects anything that is not the engine's format", () => {
  for (const value of ["", "v1;status=error:RuntimeError", "v1;total=12.0", "v2;identity=1.0x1;total=1.0",
    "v1;identity=1.0x1;total=1.0<script>", undefined]) {
    assert.equal(describeStageTiming(value), "", String(value));
  }
});

test("R56 resources report device peaks, and unmeasured parts as ölçülmedi", () => {
  assert.equal(describeResources("v1;gpu=NVIDIA GeForce RTX 4070;vram_total=12282;vram_peak=11020;vram_mean=8400;util_mean=74;"
    + "ram_total=32611;ram_peak=21000;samples=320;interval=2"),
  "Kaynaklar (cihaz geneli, iş süresince, 320 örnek): NVIDIA GeForce RTX 4070 VRAM tepe 11020/12282 MB, ortalama 8400 MB, "
    + "GPU kullanımı ort. %74 · sistem RAM tepe 21000/32611 MB.");
  assert.equal(describeResources("v1;vram=unmeasured:no-reading;ram=unmeasured;samples=0;interval=2"),
    "Kaynaklar (cihaz geneli, iş süresince, 0 örnek): VRAM ölçülmedi · sistem RAM ölçülmedi.");
  // A peak above the total is not a measurement.
  assert.match(describeResources("v1;gpu=X;vram_total=100;vram_peak=200;ram=unmeasured;samples=1"), /VRAM ölçülmedi/);
  assert.equal(describeResources("v1;gpu=<img>"), "");
});

test("R56 report carries both lines", () => {
  const report = buildDiagnosticReport({
    headers: {
      "x-retake-quality-revision": EXPECTED_QUALITY_REVISION,
      "x-retake-stage-timing": "v1;identity=10.0x1;queue=0.0;total=12.0",
      "x-retake-resources": "v1;vram=unmeasured:no-reading;ram_total=8000;ram_peak=3000;samples=4;interval=2"
    }
  });
  assert.match(report, /Aşama süreleri \(motor ölçümü\): kimlik geçişi 10 sn · toplam 12 sn/);
  assert.match(report, /VRAM ölçülmedi · sistem RAM tepe 3000\/8000 MB/);
});

test("R56 revision, exposed headers and shell", async () => {
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-20261216-r(5[6-9]|[6-9]\d|[1-9]\d{2,})$/);
  const server = await readFile(new URL("../tools/facefusion_local_server.py", import.meta.url), "utf8");
  assert.match(server, /QUALITY_PIPELINE_REVISION = "portrait-quality-20261216-r(5[6-9]|[6-9]\d|[1-9]\d{2,})"/);
  assert.match(server, /X-Retake-Stage-Timing, X-Retake-Resources/);
  const sw = await readFile(new URL("../sw.js", import.meta.url), "utf8");
  assert.match(sw, /const SHELL_CACHE = "retake-shell-v(6[3-9]|[7-9]\d|[1-9]\d{2,})";/);
});


test("R72 CPU measurements are separate and range checked", () => {
  assert.match(describeResources("v1;vram=unmeasured;ram_total=32000;ram_peak=30000;cpu_mean=53;cpu_peak=96;cpu_samples=40;samples=41;interval=2"), /CPU kullanımı ort\. %53, tepe %96 \(40 aralık\)/);
  assert.match(describeResources("v1;vram=unmeasured;ram=unmeasured;cpu=unmeasured;samples=0;interval=2"), /CPU ölçülmedi/);
  assert.match(describeResources("v1;vram=unmeasured;ram=unmeasured;cpu_mean=80;cpu_peak=20;cpu_samples=3"), /CPU ölçülmedi/);
});
