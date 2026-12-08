import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const root = new URL("../", import.meta.url);

test("maximum-quality autopilot is the default product surface", async () => {
  const [html, css, app] = await Promise.all([
    readFile(new URL("index.html", root), "utf8"),
    readFile(new URL("styles.css", root), "utf8"),
    readFile(new URL("app.js", root), "utf8")
  ]);
  assert.match(html, /<body class="retake-autopilot">/);
  assert.match(css, /\.retake-autopilot #swapButton/);
  assert.match(app, /runFaceFusionEdit\(\{ automatic: true \}\)/);
  assert.match(app, /requestedDepth\("max"/);
});

test("autopilot waits for the engine, face and all 25 references", async () => {
  const app = await readFile(new URL("app.js", root), "utf8");
  assert.match(app, /readyReferences === MAX_REFERENCE_FACES/);
  assert.match(app, /state\.faceFusionStatus\.configured/);
  assert.match(app, /state\.autoRunTargetToken === state\.targetLoadToken/);
});

test("silent local autopilot cannot silently enable a cloud route", async () => {
  const app = await readFile(new URL("app.js", root), "utf8");
  assert.match(app, /automatic && !state\.engine\.remote && !useOpenaiPortrait && !useNvidiaJudge/);
});
