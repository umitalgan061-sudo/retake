import { test } from "node:test";
import assert from "node:assert/strict";
import { describeOrchestration, buildDiagnosticReport } from "../src/diagnostics.js";

const block = { paths: [
  { id: "swap", available: true }, { id: "redraw", available: true },
  { id: "paid_redraw", available: true, paid: true, external: true },
  { id: "external_judge", available: false, external: true }, { id: "evil<script>", available: true }
], paid_automatic: false, external_default: false };

test("R130 lists only known available paths with fixed labels", () => {
  const text = describeOrchestration(block);
  assert.match(text, /yüz değiştirme, yerel baştan çizim, ücretli API \(yalnız açık seçimle\)/);
  assert.match(text, /GPU ile kalibre edilmedi/);
  assert.doesNotMatch(text, /script|harici/);
  assert.equal(describeOrchestration(null), "");
});

test("R130 warns when a paid path looks automatic and appears in the report", () => {
  assert.match(describeOrchestration({ ...block, paid_automatic: true }), /UYARI/);
  const report = buildDiagnosticReport({ health: { orchestration: block } });
  assert.match(report, /Bu bilgisayardaki düzenleme yolları/);
});
