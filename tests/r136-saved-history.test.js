import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { historyRecord, fitsHistoryBudget, isHistoryRecord, describeSavedHistory, MAX_HISTORY_BYTES } from "../src/result-history.js";

const blob = (size) => new Blob([new Uint8Array(size)], { type: "image/png" });
const target = { file: new File([new Uint8Array(10)], "hedef.png", { type: "image/png" }) };

test("R136 a record keeps the photo and looks without object URLs", () => {
  const a = { blob: blob(5), url: "blob:a", label: "A", favorite: true };
  const b = { blob: blob(7), url: "blob:b", label: "B" };
  const record = historyRecord({ results: [a, b], shown: a, target, faceIndex: 1, savedAt: Date.UTC(2026, 11, 18, 13, 5) });
  assert.equal(record.items.length, 2);
  assert.equal("url" in record.items[0], false);
  assert.equal(record.items[0].favorite, true);
  assert.equal(record.shownIndex, 0);
  assert.equal(record.faceIndex, 1);
  assert.equal(record.bytes, 22);
  assert.equal(record.fileName, "hedef.png");
  assert.ok(isHistoryRecord(record));
  assert.ok(fitsHistoryBudget(record));
  assert.match(describeSavedHistory(record), /^Kayıtlı oturum: 2 görünüm \(1 favori\), 18 Ara \d\d:05, yaklaşık 1 MB\.$/);
});

test("R136 nothing is stored without a photo or a result, and oversize sessions are refused", () => {
  assert.equal(historyRecord({ results: [], shown: null, target, faceIndex: 0 }), null);
  assert.equal(historyRecord({ results: [{ blob: blob(1) }], shown: null, target: null, faceIndex: 0 }), null);
  assert.equal(fitsHistoryBudget({ bytes: MAX_HISTORY_BYTES + 1 }), false);
  assert.equal(fitsHistoryBudget(null), false);
  const many = Array.from({ length: 9 }, (_, index) => ({ blob: blob(1), label: String(index) }));
  const record = historyRecord({ results: many, shown: many[8], target, faceIndex: null });
  assert.equal(record.items.length, 6);
  assert.equal(record.items[0].label, "3");
  assert.equal(record.shownIndex, 5);
});

test("R136 a damaged record is ignored, never guessed", () => {
  assert.equal(isHistoryRecord(null), false);
  assert.equal(isHistoryRecord({ version: 1, file: target.file, items: [], shownIndex: 0, savedAt: 1 }), false);
  assert.equal(isHistoryRecord({ version: 1, file: target.file, items: [{ blob: "x" }], shownIndex: 0, savedAt: 1 }), false);
  assert.equal(isHistoryRecord({ version: 2, file: target.file, items: [{ blob: blob(1) }], shownIndex: 0, savedAt: 1 }), false);
  assert.equal(isHistoryRecord({ version: 1, file: target.file, items: [{ blob: blob(1) }], shownIndex: 3, savedAt: 1 }), false);
  assert.equal(describeSavedHistory(null), "Kayıtlı oturum yok.");
});

test("R136 saving is opt-in, local and wired with restore and delete", () => {
  const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
  const app = readFileSync(new URL("../app.js", import.meta.url), "utf8");
  const sw = readFileSync(new URL("../sw.js", import.meta.url), "utf8");
  const module = readFileSync(new URL("../src/result-history.js", import.meta.url), "utf8");
  for (const id of ["historyKeepToggle", "historyKeepStatus", "historyRestoreButton", "historyDeleteButton"]) assert.match(html, new RegExp(`id="${id}"`));
  assert.doesNotMatch(html, /id="historyKeepToggle"[^>]*checked/);
  assert.match(app, /if \(!elements\.historyKeepToggle\?\.checked\) return;/);
  assert.match(app, /initializeHistoryKeeper\(\);/);
  assert.match(app, /danger: true/);
  assert.match(sw, /"\.\/src\/result-history\.js"/);
  // Local only: the module never talks to the network.
  assert.doesNotMatch(module, /fetch\(|XMLHttpRequest|sendBeacon|WebSocket/);
});
