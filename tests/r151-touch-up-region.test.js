import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  compositeTouchUp, maskBounds, previewSize, rasterizeStrokes, resizeMask, resizeMaskRegion, targetRegion
} from "../src/touch-up.js";

// Small deterministic generator, so a failure always reproduces.
function rng(seed) {
  let value = seed >>> 0;
  return () => ((value = (value * 1664525 + 1013904223) >>> 0) / 2 ** 32);
}

function randomStrokes(random, count) {
  return Array.from({ length: count }, () => ({
    mode: random() < 0.75 ? "restore" : "keep",
    radius: 0.01 + random() * 0.08,
    points: Array.from({ length: 1 + Math.floor(random() * 4) }, () => ({ x: random(), y: random() }))
  }));
}

test("R151 the region resize equals the full resize, and is exactly zero outside", () => {
  const cases = [[1500, 1000, 1], [997, 1499, 2], [640, 480, 3], [2000, 333, 4]];
  for (const [width, height, seed] of cases) {
    const random = rng(seed);
    const size = previewSize(width, height);
    const mask = rasterizeStrokes(randomStrokes(random, 3), size.width, size.height);
    const full = resizeMask(mask, size.width, size.height, width, height);
    const region = targetRegion(maskBounds(mask, size.width, size.height), size.width, size.height, width, height);
    assert.ok(region, "strokes paint something");
    const part = resizeMaskRegion(mask, size.width, size.height, width, height, region);
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < width; x++) {
        const value = full[y * width + x];
        const inside = x >= region.x && x < region.x + region.width && y >= region.y && y < region.y + region.height;
        if (inside) assert.equal(part[(y - region.y) * region.width + (x - region.x)], value);
        else if (value !== 0) assert.fail(`non-zero mask outside the region at ${x},${y} (${width}x${height})`);
      }
    }
  }
});

test("R151 compositing only the region gives the same photo as compositing it all", () => {
  const random = rng(7);
  const width = 900;
  const height = 600;
  const size = previewSize(width, height, 300);
  const mask = rasterizeStrokes(randomStrokes(random, 4), size.width, size.height);
  const original = Uint8ClampedArray.from({ length: width * height * 4 }, () => Math.floor(random() * 256));
  const result = Uint8ClampedArray.from({ length: width * height * 4 }, () => Math.floor(random() * 256));
  const expected = compositeTouchUp(original, result, resizeMask(mask, size.width, size.height, width, height), width, height);
  const region = targetRegion(maskBounds(mask, size.width, size.height), size.width, size.height, width, height);
  const out = Uint8ClampedArray.from(result);
  const crop = (pixels) => {
    const part = new Uint8ClampedArray(region.width * region.height * 4);
    for (let y = 0; y < region.height; y++) {
      const start = ((region.y + y) * width + region.x) * 4;
      part.set(pixels.subarray(start, start + region.width * 4), y * region.width * 4);
    }
    return part;
  };
  const blended = compositeTouchUp(crop(original), crop(result),
    resizeMaskRegion(mask, size.width, size.height, width, height, region), region.width, region.height);
  for (let y = 0; y < region.height; y++) {
    out.set(blended.subarray(y * region.width * 4, (y + 1) * region.width * 4), ((region.y + y) * width + region.x) * 4);
  }
  assert.deepEqual(out, expected);
});

test("R151 an unpainted mask has no region, and the region stays inside the photo", () => {
  assert.equal(maskBounds(new Float32Array(16), 4, 4), null);
  assert.equal(targetRegion(null, 4, 4, 40, 40), null);
  const corner = new Float32Array(16);
  corner[15] = 0.5;
  assert.deepEqual(maskBounds(corner, 4, 4), { left: 3, top: 3, right: 3, bottom: 3 });
  const region = targetRegion(maskBounds(corner, 4, 4), 4, 4, 40, 40);
  assert.ok(region.x >= 0 && region.y >= 0 && region.x + region.width <= 40 && region.y + region.height <= 40);
  const same = targetRegion({ left: 0, top: 0, right: 3, bottom: 3 }, 4, 4, 4, 4);
  assert.deepEqual(same, { x: 0, y: 0, width: 4, height: 4 });
});

test("R151 saving reads only the painted box and draws the result once", () => {
  const app = readFileSync(new URL("../app.js", import.meta.url), "utf8");
  const save = app.slice(app.indexOf("async function saveTouchUp()"), app.indexOf("function touchUpPoint("));
  assert.match(save, /targetRegion\(maskBounds\(touchUp\.mask/);
  assert.match(save, /resizeMaskRegion\(/);
  assert.match(save, /touchUpRegionPixels\(original\.image, region\)/);
  assert.doesNotMatch(save, /resizeMask\(touchUp\.mask/);
  assert.doesNotMatch(save, /touchUpPixels\(/);
});
