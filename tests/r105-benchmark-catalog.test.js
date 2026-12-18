import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { BENCHMARK_SCENARIOS, benchmarkCase, benchmarkOptions, describeBenchmarkCapture } from "../src/benchmark-catalog.js";
import { EXPECTED_QUALITY_REVISION, WEB_SHELL_VERSION } from "../src/diagnostics.js";

test("R105 only known scenario names are sent", () => {
  assert.equal(benchmarkCase("kar"), "kar");
  assert.equal(benchmarkCase("ayna-pembe-sac"), "ayna-pembe-sac");
  for (const bad of ["", "../kar", "KAR", "C:/foto.jpg", null, 3, "toString"]) assert.equal(benchmarkCase(bad), null);
  assert.equal(Object.keys(BENCHMARK_SCENARIOS).length, 21);
});

test("R105 capture receipts read in Turkish and stay honest", () => {
  assert.match(describeBenchmarkCapture("kar", "saved"), /Kar fotoğrafı test kataloğuna kaydedildi \(yalnız bu bilgisayarda\)/);
  assert.match(describeBenchmarkCapture("gece", "refused:catalog-full"), /2 GB sınırına/);
  assert.match(describeBenchmarkCapture("kafe", "refused:size"), /kaydedilemedi; iş normal sürüyor/);
  assert.match(describeBenchmarkCapture("koltuk", undefined), /motoru güncelle/);
  assert.equal(describeBenchmarkCapture("x", "saved"), "");
  const options = benchmarkOptions(["kar", "bogus"]);
  assert.equal(options[0].label, "Kar fotoğrafı (kayıtlı, yenisiyle değişir)");
  assert.equal(options[1].label, "Scooter fotoğrafı");
});

test("R105 release wiring", async () => {
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-2026\d{4}-r1\d\d$/);
  assert.match(WEB_SHELL_VERSION, /^retake-shell-v1\d\d$/);
  const sw = await readFile(new URL("../sw.js", import.meta.url), "utf8");
  assert.match(sw, /const SHELL_CACHE = "retake-shell-v1\d\d";/);
  assert.match(sw, /"\.\/src\/benchmark-catalog\.js"/);
  const app = await readFile(new URL("../app.js", import.meta.url), "utf8");
  assert.match(app, /const scenario = !benchmark && !direct && state\.faceFusionStatus\.benchmarkCatalog \? benchmarkCase\(benchmarkSelect\?\.value\) : null;/);
  assert.match(app, /if \(scenario\) \{ metadata\.benchmarkCase = scenario; benchmarkSelect\.value = ""; \}/);
  const html = await readFile(new URL("../index.html", import.meta.url), "utf8");
  assert.match(html, /id="benchmarkCaseRow"[^>]*hidden/);
});
