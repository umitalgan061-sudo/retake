import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const root = new URL("../", import.meta.url);

test("maximum-quality autopilot remains the default after an explicit face pick", async () => {
  const [html, css, app] = await Promise.all([
    readFile(new URL("index.html", root), "utf8"),
    readFile(new URL("styles.css", root), "utf8"),
    readFile(new URL("app.js", root), "utf8")
  ]);
  assert.match(html, /<body class="retake-autopilot">/);
  assert.match(css, /\.retake-autopilot #swapButton/);
  assert.match(app, /runPrimaryEdit\(\{ automatic: true \}\)/);
  assert.match(app, /requestedDepth\("max"/);
});

test("autopilot waits for the engine, a clicked face and all 25 references", async () => {
  const app = await readFile(new URL("app.js", root), "utf8");
  assert.match(app, /readyReferences === MAX_REFERENCE_FACES/);
  assert.match(app, /state\.faceFusionStatus\.configured/);
  assert.match(app, /Number\.isInteger\(state\.selectedFaceIndex\)/);
  assert.match(app, /state\.autoRunTargetToken === state\.targetLoadToken/);
});

test("upload does not preselect face 1; clicking a detected face selects the intended index", async () => {
  const app = await readFile(new URL("app.js", root), "utf8");
  const upload = app.slice(app.indexOf("async function setTargetPhoto"), app.indexOf("function clearTargetPhoto"));
  const selection = app.slice(app.indexOf("function selectTargetFace"), app.indexOf("async function setTargetPhoto"));
  assert.match(upload, /state\.selectedFaceIndex = null;/);
  assert.doesNotMatch(upload, /faces\.length > 0 \? 0 : null/);
  assert.match(app, /elements\.targetCanvas\.addEventListener\("click"/);
  assert.match(app, /if \(candidates\[0\]\) selectTargetFace\(candidates\[0\]\.index\)/);
  assert.match(selection, /state\.selectedFaceIndex = index;/);
  assert.match(selection, /state\.autoRunTargetToken = null;/);
  assert.match(selection, /updateSwapAvailability\(\);/);
});

test("internal single-face benchmark selects its face without triggering normal autopilot", async () => {
  const app = await readFile(new URL("app.js", root), "utf8");
  assert.match(app, /selectTargetFace\(0\);\s+\/\/ Keep the internal benchmark/);
  assert.match(app, /state\.autoRunTargetToken = state\.targetLoadToken;/);
});

test("silent local autopilot cannot silently enable a cloud route", async () => {
  const app = await readFile(new URL("app.js", root), "utf8");
  assert.match(app, /automatic && !state\.engine\.remote && !useOpenaiPortrait && !useNvidiaJudge/);
});
