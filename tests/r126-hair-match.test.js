import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describeHairMatch, hairRedrawAdvice, parseHairMatch } from "../src/diagnostics.js";

test("R126 hair match header is parsed strictly", () => {
  assert.equal(parseHairMatch(""), null);
  assert.equal(parseHairMatch("v2;status=differs;refs=3"), null);
  assert.deepEqual(parseHairMatch("v1;status=differs;refs=24;reasons=tone+colour+evil;luma=-31"),
    { status: "differs", refs: 24, reasons: ["tone", "colour"] });
});

test("R126 hair match is described and never claims a result", () => {
  assert.equal(describeHairMatch("v1;status=unmeasured;refs=0"), "Saç uyumu: ölçülmedi.");
  assert.match(describeHairMatch("v1;status=similar;refs=25;reasons=none"), /benziyor/);
  const line = describeHairMatch("v1;status=differs;refs=25;reasons=tone;luma=-30");
  assert.match(line, /açıklık/);
  assert.match(line, /yalnız öneri/);
});

test("R126 redraw advice appears only after a swap whose hair differs", () => {
  const differs = "v1;status=differs;refs=25;reasons=colour;colour=20";
  assert.match(hairRedrawAdvice(differs, "auto:swap:clear-input"), /Baştan çiz/);
  assert.match(hairRedrawAdvice(differs, "swap:swap:chosen"), /Baştan çiz/);
  assert.equal(hairRedrawAdvice(differs, undefined), "");
  assert.equal(hairRedrawAdvice(differs, "redraw-polish"), "");
  assert.equal(hairRedrawAdvice("v1;status=similar;refs=25;reasons=none", "auto:swap:clear-input"), "");
  assert.equal(hairRedrawAdvice("v1;status=unmeasured;refs=0", "auto:swap:clear-input"), "");
});

test("R126 the method radios name the three scopes honestly", () => {
  const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
  assert.match(html, /yalnız yüz; kafa ve saç girişten kalır/);
  assert.match(html, /tam baş \+ kimlik/);
});
