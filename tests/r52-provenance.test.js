import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { buildDiagnosticReport, describeRealismProvenance, EXPECTED_QUALITY_REVISION } from "../src/diagnostics.js";

test("R52 reports which model drew the merged realism pixels", () => {
  const report = buildDiagnosticReport({ headers: {
    "x-retake-realism-source": "generic",
    "x-retake-lora-generated": "12",
    "x-retake-generic-generated": "6",
    "x-retake-lora-visual-passed": "8",
    "x-retake-lora-ranked": "2",
    "x-retake-lora-best-cosine": "0.8431",
    "x-retake-generic-best-cosine": "0.8452"
  } });
  assert.match(report, /Seçilen gerçekçilik katkısı: genel model/);
  assert.match(report, /LoRA adayı 12 \(görsel kontrolden geçen 8, birleştirme sırasına giren 2\) · genel model adayı 6/);
  assert.match(report, /en iyi ArcFace kosinüsü \(yüzde değil\): LoRA 0,8431, genel 0,8452/);
});

test("R52 says plainly when a configured LoRA drew nothing, and ignores invalid values", () => {
  const line = describeRealismProvenance({
    "x-retake-realism-source": "none", "x-retake-lora-generated": "0", "x-retake-generic-generated": "3",
    "x-retake-lora-visual-passed": "0", "x-retake-lora-ranked": "0", "x-retake-lora-best-cosine": "1.7"
  });
  assert.match(line, /katkısı: yok/);
  assert.match(line, /bu işte kişisel LoRA görüntü üretmedi/);
  assert.doesNotMatch(line, /kosinüs/);
  assert.equal(describeRealismProvenance({ "x-retake-realism-source": "<script>" }), "");
  assert.equal(describeRealismProvenance({}), "");
});

test("R52 release revision and shell cache", async () => {
  assert.match(EXPECTED_QUALITY_REVISION, /^portrait-quality-\d{8}-r\d+$/);
  const sw = await readFile(new URL("../sw.js", import.meta.url), "utf8");
  assert.match(sw, /const SHELL_CACHE = "retake-shell-v\d+";/);
});
