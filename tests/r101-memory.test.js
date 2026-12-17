import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { describeResources, EXPECTED_QUALITY_REVISION, WEB_SHELL_VERSION } from "../src/diagnostics.js";

const FULL = "v1;gpu=NVIDIA RTX A4000;vram_total=16376;vram_peak=7542;vram_mean=2941;util_mean=15;"
  + "ram_total=32458;ram_peak=32305;ram_mean=29000;ram_high=41;retake_peak=21000;retake_mean=15000;retake_procs=4;"
  + "retake_at_ram_peak=19500;commit_total=49000;commit_peak=47100;cpu_mean=17;cpu_peak=58;cpu_samples=1373;"
  + "samples=1374;interval=2";

test("R101 splits a full RAM into Retake processes and other programs", () => {
  const line = describeResources(FULL);
  assert.match(line, /sistem RAM tepe 32305\/32458 MB, ortalama 29000 MB, örneklerin %41'inde %95 ve üstü dolu/);
  assert.match(line, /Retake süreçleri RAM tepe 21000 MB, ortalama 15000 MB \(4 süreç\); sistem RAM tepesindeyken Retake 19500 MB, diğer programlar 12805 MB/);
  assert.match(line, /Windows bellek taahhüdü \(RAM \+ sayfa dosyası\) tepe 47100\/49000 MB/);
});

test("R101 says when Retake's own memory was not measured and keeps old reports unchanged", () => {
  assert.match(describeResources("v1;vram=unmeasured;ram_total=8000;ram_peak=3000;ram_mean=2000;ram_high=0;retake=unmeasured;samples=4;interval=2"),
    /Retake süreçlerinin RAM'i ölçülmedi/);
  const old = describeResources("v1;vram=unmeasured;ram_total=8000;ram_peak=3000;samples=4;interval=2");
  assert.doesNotMatch(old, /Retake süreçleri|ortalama|taahhüdü/);
  // A Retake figure above its own peak, or above total RAM, is not a measurement.
  assert.doesNotMatch(describeResources("v1;ram_total=8000;ram_peak=3000;retake_peak=9000;samples=1"), /RAM tepe 9000/);
  assert.doesNotMatch(describeResources("v1;ram_total=8000;ram_peak=3000;retake_peak=2000;retake_at_ram_peak=5000;samples=1"),
    /diğer programlar/);
});

test("R101 revision, shell and engine stay in step", async () => {
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-20261216-r(10[1-9]|1[1-9]\d|[2-9]\d{2}|\d{4,})$/);
  const server = await readFile(new URL("../tools/facefusion_local_server.py", import.meta.url), "utf8");
  assert.match(server, new RegExp(`QUALITY_PIPELINE_REVISION = "${EXPECTED_QUALITY_REVISION}"`));
  const sw = await readFile(new URL("../sw.js", import.meta.url), "utf8");
  assert.match(sw, new RegExp(`const SHELL_CACHE = "${WEB_SHELL_VERSION}";`));
});
