import test from "node:test";
import assert from "node:assert/strict";
import { describeGazeRepair, describeSelfCorrectionRun, describeSelfCorrection } from "../src/diagnostics.js";

test("R120 gaze repair is described only when it did something", () => {
  assert.equal(describeGazeRepair("off"), "");
  assert.equal(describeGazeRepair("matched"), "");
  assert.match(describeGazeRepair("applied"), /orijinalden/);
  assert.match(describeGazeRepair("identity-rejected"), /uygulanmadı/);
  assert.equal(describeGazeRepair("<b>"), "");
});

test("R119 extra pass is described without inventing results", () => {
  assert.equal(describeSelfCorrectionRun("off"), "");
  assert.match(describeSelfCorrectionRun("v1;step=none"), /ek onarım yoktu/);
  assert.match(describeSelfCorrectionRun("v1;step=eyes;result=applied"), /göz adımı.*uygulandı/);
  assert.match(describeSelfCorrectionRun("v1;step=mouth;result=weird"), /bilinmiyor/);
  assert.equal(describeSelfCorrectionRun("v1;step=tone;result=applied"), "");
});

test("R120 the shadow plan can name the gaze step", () => {
  assert.match(describeSelfCorrection("v1;mode=shadow;defects=1;gaze-shifted=gaze:not-tried;would_retry=gaze;max_passes=1"), /bakış adımı/);
});

test("R121 lip repair is described only when it did something", async () => {
  const { describeLipRepair } = await import("../src/diagnostics.js");
  assert.equal(describeLipRepair("off"), "");
  assert.equal(describeLipRepair("matched"), "");
  assert.match(describeLipRepair("applied"), /ağız açıklığı değişmedi/);
  assert.match(describeLipRepair("gain-insufficient"), /uygulanmadı/);
});

test("R122 beard repair explains refusals and says nothing when off", async () => {
  const { describeBeardRepair } = await import("../src/diagnostics.js");
  assert.equal(describeBeardRepair("off"), "");
  assert.equal(describeBeardRepair("matched"), "");
  assert.match(describeBeardRepair("applied"), /kıl benzeri/);
  assert.match(describeBeardRepair("texture-lost"), /yama/);
});

test("R123 scene tone is described only when the opt-in step ran", async () => {
  const { describeSceneTone } = await import("../src/diagnostics.js");
  assert.equal(describeSceneTone("v1;status=off"), "");
  assert.equal(describeSceneTone("v1;status=not-eligible"), "");
  assert.match(describeSceneTone("v1;mode=skip;reason=colour-near-face;status=scene-skip"), /atlandı; fotoğrafın rengine dokunulmadı/);
  assert.match(describeSceneTone("v1;mode=full;reason=colour-cast;status=applied"), /tam eşleme seçildi ve yalnız yüz teninde uygulandı/);
  assert.match(describeSceneTone("v1;mode=partial;reason=low-light;status=gain-insufficient"), /küçük adım seçildi; yeterli iyileşme/);
  assert.equal(describeSceneTone("v1;mode=partial;reason=normal;status=not-attempted"), "");
});

test("R124 anatomy-first and identity method lines", async () => {
  const { describeAnatomyFirst, describeIdentityMethod } = await import("../src/diagnostics.js");
  assert.equal(describeAnatomyFirst("off"), "");
  assert.match(describeAnatomyFirst("v1;on;switched=0;kept_clean=0"), /seçimi değiştirmedi/);
  assert.match(describeAnatomyFirst("v1;on;switched=0;kept_clean=2"), /2 kez kimlik puanı daha yüksek ama anatomisi bozuk aday reddedildi/);
  assert.equal(describeIdentityMethod("v1;status=unmeasured"), "");
  const line = describeIdentityMethod("v1;winner=hyperswap_1b_256;alphaface_256=2/0.812/2;hyperswap_1b_256=2/0.820/1;anatomy_first_would=alphaface_256");
  assert.match(line, /AlphaFace 2 aday \(2 anatomisi temiz\)/);
  assert.match(line, /en iyi kimlik AlphaFace ile geldi/);
});
