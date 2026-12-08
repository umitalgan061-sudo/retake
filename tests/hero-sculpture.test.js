import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const root = new URL("../", import.meta.url);

test("the legacy hero placeholder cannot flash before the WebGL sculpture", async () => {
  const [html, css, sculpture] = await Promise.all([
    readFile(new URL("index.html", root), "utf8"),
    readFile(new URL("styles.css", root), "utf8"),
    readFile(new URL("src/forma-sculpture.js", root), "utf8")
  ]);

  for (const legacyClass of ["liquid-stone", "sculpture-halo", "sculpture-glint"]) {
    assert.doesNotMatch(html, new RegExp(legacyClass));
    assert.doesNotMatch(css, new RegExp(legacyClass));
  }
  assert.match(html, /id="heroSculpture" class="sculpture-host"/);
  assert.match(css, /\.sculpture-host\[data-gl="on"\] \.sculpture-canvas \{ opacity: 1; \}/);
  assert.match(sculpture, /host\.dataset\.gl = "on"/);
});
