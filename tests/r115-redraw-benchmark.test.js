import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { benchmarkOptions, describeBenchmarkCapture, redrawBenchmarkCase } from "../src/benchmark-catalog.js";

test("R115 only a local FLUX redraw on a capable engine sends the scenario", () => {
  assert.equal(redrawBenchmarkCase({ provider: "local", redrawSupported: true, value: "kar" }), "kar");
  assert.equal(redrawBenchmarkCase({ provider: "gemini", redrawSupported: true, value: "kar" }), null);
  assert.equal(redrawBenchmarkCase({ provider: "openai", redrawSupported: true, value: "kar" }), null);
  assert.equal(redrawBenchmarkCase({ provider: "local", redrawSupported: false, value: "kar" }), null);
  assert.equal(redrawBenchmarkCase({ provider: "local", redrawSupported: true, value: "../kar" }), null);
  assert.equal(redrawBenchmarkCase(), null);
});

test("R115 receipts and option labels name the redraw capture", () => {
  assert.match(describeBenchmarkCapture("kar", "saved", "redraw"), /Kar fotoğrafı \(yeniden çizim\) test kataloğuna kaydedildi \(yalnız bu bilgisayarda\)/);
  assert.match(describeBenchmarkCapture("kar", "refused:size", "redraw"), /kaydedilemedi; iş normal sürüyor/);
  assert.match(describeBenchmarkCapture("kar", "saved"), /^Kar fotoğrafı test kataloğuna/);
  const options = benchmarkOptions(["kar"], ["kar", "gece", "bogus"]);
  assert.equal(options[0].label, "Kar fotoğrafı (kayıtlı: değiştirme, yeniden çizim; aynı türden yenisiyle değişir)");
  assert.equal(options[4].label, "Gece fotoğrafı (kayıtlı: yeniden çizim; aynı türden yenisiyle değişir)");
  assert.equal(benchmarkOptions(["kar"])[0].label, "Kar fotoğrafı (kayıtlı, yenisiyle değişir)");
});

test("R115 app wiring sends the scenario only with the local redraw and clears the pick", async () => {
  const app = await readFile(new URL("../app.js", import.meta.url), "utf8");
  assert.match(app, /redrawBenchmarkCase\(\{ provider, redrawSupported: state\.faceFusionStatus\?\.benchmarkRedraw, value: benchmarkSelect\?\.value \}\)/);
  assert.match(app, /if \(redrawScenario\) benchmarkSelect\.value = "";/);
  assert.match(app, /\.\.\.\(redrawScenario \? \{ benchmarkCase: redrawScenario \} : \{\}\)/);
  assert.match(app, /benchmarkRedraw: health\.benchmark_redraw === true/);
  const html = await readFile(new URL("../index.html", import.meta.url), "utf8");
  assert.match(html, /Bulut sağlayıcılarla yapılan çizimler kaydedilmez/);
});
