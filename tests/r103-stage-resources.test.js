import test from "node:test";
import assert from "node:assert/strict";
import { describeStageResources, buildDiagnosticReport } from "../src/diagnostics.js";

const HEADER = "v1;identity=n:40,gpu:12,gpu_max:60,idle:70,vram:9800,cpu:14,cpu_max:30,ram:21000,high:0,bound:wait;"
  + "realism=n:20,gpu:88,gpu_max:99,idle:5,vram:12000,cpu:20,cpu_max:40,ram:22000,high:0,bound:gpu;"
  + "between=n:2,gpu:0,idle:100,bound:few;gpu_idle=48;samples=62;interval=2";

test("R103 per-stage resources read as an estimate", () => {
  const text = describeStageResources(HEADER);
  assert.match(text, /^Aşamalara göre kaynak \(motor ölçümü; darboğaz bir tahmindir\): /);
  assert.match(text, /kimlik geçişi: GPU ort\. %12 \(örneklerin %70'inde boşta\), CPU %14 → GPU ve CPU düşük/);
  assert.match(text, /fotogerçekçilik: GPU ort\. %88 \(örneklerin %5'inde boşta\), CPU %20 → GPU yoğun/);
  assert.doesNotMatch(text, /aşama dışı/); // too few samples to say anything
  assert.match(text, /GPU örneklerinin %48'i %20 kullanımın altında/);
});

test("R103 unmeasured and malformed values", () => {
  assert.equal(describeStageResources("v1;status=unmeasured:no-sample"), "Aşama bazında kaynak kullanımı ölçülmedi.");
  assert.equal(describeStageResources("v1;identity=n:5,bound:fast"), "");
  assert.equal(describeStageResources("v1;identity=n:5<script>"), "");
  assert.equal(describeStageResources(undefined), "");
});

test("R103 line is part of the diagnostic report", () => {
  const report = buildDiagnosticReport({ headers: { "x-retake-stage-resources": HEADER } });
  assert.match(String(report.text ?? report), /Aşamalara göre kaynak/);
});
