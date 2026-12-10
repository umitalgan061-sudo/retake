import test from "node:test";
import assert from "node:assert/strict";
import {
  buildDiagnosticReport, collectDiagnosticHeaders, describeUltraTiming, parseUltraTiming, scrub
} from "../src/diagnostics.js";

test("paths, file names and secrets never reach the report", () => {
  assert.equal(scrub("C:\\Users\\Ümit\\.retake\\token.txt failed"), "[yol] failed");
  assert.equal(scrub("open /home/u/x/retake-fine-features.png now"), "open [yol] now");
  assert.equal(scrub("retake-fine-features.png"), "[dosya]");
  assert.equal(scrub("search=19x72;total=2210"), "search=19x72;total=2210");
  const headers = new Map([
    ["X-Retake-Similarity", "0.9123"],
    ["X-Retake-Pairing-Token", "abc"],
    ["X-Retake-Api-Key", "secret"],
    ["Content-Type", "image/png"],
    ["x-retake-ultra-timing", "search=3x72;total=300"],
  ]);
  const collected = collectDiagnosticHeaders(headers);
  assert.deepEqual(Object.keys(collected), ["x-retake-similarity", "x-retake-ultra-timing"]);
});

test("timing header is described in plain Turkish", () => {
  assert.deepEqual(parseUltraTiming("search=19x72;refine=4x31;judge=40;total=2210;bad=x"), {
    search: { count: 19, seconds: 72 }, refine: { count: 4, seconds: 31 },
    judge: { seconds: 40 }, total: { seconds: 2210 }
  });
  assert.equal(
    describeUltraTiming("search=19x72;refine=4x31;realism=2x210;judge=40;hold=0;total=2210"),
    "Süre: 19 tur × 72 sn · 4 ince ayar × 31 sn · 2 gerçekçilik × 4 dk · jüri 40 sn · toplam 37 dk"
  );
  assert.equal(describeUltraTiming(""), "");
  assert.equal(describeUltraTiming(null), "");
});

test("the report lists measurements and a whitelisted engine summary", () => {
  const report = buildDiagnosticReport({
    headers: { "x-retake-similarity": "0.9123", "x-retake-ultra-timing": "search=2x60;total=420" },
    health: {
      model: "retake_hybrid_25_reference_ultra_v22",
      identity_scorer: { enabled: true, calls: 12, last_error: "C:\\AI\\facefusion\\x.onnx missing" },
      facefusion_dir: "C:\\AI\\facefusion",
      pairing_token: "never"
    },
    depth: "deep", appVersion: "retake-shell-v36", createdAt: new Date("2026-11-26T04:00:00Z")
  });
  assert.match(report, /^Retake tanı raporu/);
  assert.match(report, /Seçilen derinlik: deep/);
  assert.match(report, /Süre: 2 tur × 60 sn · toplam 7 dk/);
  assert.match(report, /x-retake-similarity: 0\.9123/);
  assert.match(report, /model: retake_hybrid_25_reference_ultra_v22/);
  assert.match(report, /identity_scorer: \{"enabled":true,"calls":12,"last_error":"\[yol\] missing"\}/);
  assert.doesNotMatch(report, /facefusion_dir|never|AI\\\\facefusion/);
});


test("result revision is not silently replaced by a newer connected motor", async () => {
  const {EXPECTED_QUALITY_REVISION,describeQualityCompatibility}=await import("../src/diagnostics.js");
  const old="portrait-quality-20261125-r2";
  assert.equal(describeQualityCompatibility(EXPECTED_QUALITY_REVISION),"");
  assert.match(describeQualityCompatibility("portrait-quality-20261127-r12"),/eski kalite paketi/);
  assert.match(describeQualityCompatibility("portrait-quality-20261126-r11"),/eski kalite paketi/);
  assert.match(describeQualityCompatibility(old),/eski kalite paketi/);
  assert.match(describeQualityCompatibility(undefined),/doğrulanamadı/);
  const report=buildDiagnosticReport({headers:{"x-retake-quality-revision":old,"x-retake-token":"private"},
    health:{quality_revision:EXPECTED_QUALITY_REVISION,flux_texture_alternatives:true}});
  assert.match(report,/Sonucu üreten kalite sürümü: portrait-quality-20261125-r2/);
  assert.ok(report.includes(`Şu an bağlı motorun kalite sürümü: ${EXPECTED_QUALITY_REVISION}`));
  assert.match(report,/güncel motor durumu bu sonucun kanıtı değildir/);
  assert.match(report,/flux_texture_alternatives: true/);
  assert.doesNotMatch(report,/private|x-retake-token/);
  assert.match(buildDiagnosticReport({health:{quality_revision:EXPECTED_QUALITY_REVISION}}),/Sonucu üreten kalite sürümü: doğrulanamadı/);
});


test("diagnostic quality gaps use only verified numerical headers", async () => {
  const {summarizeQualityEvidence}=await import("../src/diagnostics.js");
  const report=summarizeQualityEvidence({"x-retake-similarity":".832","x-retake-ultra-peak-identity":".835","x-retake-identity-aspiration":".87","x-retake-detail-gate":"passed"});
  assert.match(report,/arama zirvesinin 0,30 puan altında/);
  assert.match(report,/arama hedefinin 3,80 puan altında/);
  // R40: the direction is spelled out, never a signed "difference".
  const above=summarizeQualityEvidence({"x-retake-similarity":".8865","x-retake-ultra-peak-identity":".8901","x-retake-identity-aspiration":".8809"});
  assert.match(above,/arama zirvesinin 0,36 puan altında/);
  assert.match(above,/arama hedefinin 0,56 puan üstünde/);
  assert.equal(summarizeQualityEvidence({"x-retake-similarity":"","x-retake-ultra-peak-identity":"nan"}),"");
});


test("local comparison distinguishes same input from different preparation and settings", async () => {
  const {createQualityBaseline,compareQualityBaseline,readQualityBaseline}=await import("../src/diagnostics.js");
  const context={input:"a".repeat(64),prepared:"b".repeat(64)};
  const headers={"x-retake-detail-gate":"passed","x-retake-similarity":".832",
    "x-retake-detail-score":".80","x-retake-ultra-timing":"total=1560",
    "x-retake-quality-revision":"portrait-quality-20261126-r11"};
  const baseline=createQualityBaseline(context,headers,1000);
  const current=createQualityBaseline({...context,prepared:"c".repeat(64)},{...headers,"x-retake-similarity":".85",
    "x-retake-detail-score":".82","x-retake-ultra-timing":"total=1200"},2000);
  const report=compareQualityBaseline(baseline,current);
  assert.match(report,/Hazırlanan motor girdileri farklı/);
  assert.match(report,/83,20 → 85,00 \(\+1,80\)/);
  assert.match(report,/süre 1560 → 1200 sn/);
  assert.doesNotMatch(report,/[a-f0-9]{64}/);
  assert.match(compareQualityBaseline(baseline,{...current,input:"d".repeat(64)}),/Kıyas yapılamadı/);
  assert.equal(createQualityBaseline(context,{...headers,"x-retake-detail-gate":"failed"}),null);
  assert.equal(createQualityBaseline(context,{...headers,"x-retake-similarity":""}),null);
  assert.deepEqual(readQualityBaseline({getItem:()=>JSON.stringify(baseline)}),baseline);
  assert.equal(readQualityBaseline({getItem:()=>"{invalid"}),null);
});

test("comparison context depends on bytes, source face and settings, not filenames", async () => {
  const {comparisonContext}=await import("../src/diagnostics.js");
  const {webcrypto}=await import("node:crypto");
  if(!globalThis.crypto) Object.defineProperty(globalThis,"crypto",{value:webcrypto,configurable:true});
  const args={target:new Blob(["same photo"]),referenceKey:"f".repeat(64),faceIndex:0,
    depth:"max",judge:true,full:false,benchmark:false,prepared:[new Blob(["crop"])],metadata:{mode:"both"}};
  const a=await comparisonContext(args);
  assert.ok(a);
  assert.deepEqual(await comparisonContext({...args,target:new Blob(["same photo"])}),a);
  assert.notEqual((await comparisonContext({...args,depth:"deep"})).input,a.input);
  assert.notEqual((await comparisonContext({...args,faceIndex:1})).input,a.input);
  const other=await comparisonContext({...args,prepared:[new Blob(["other crop"])]});
  assert.equal(other.input,a.input);
  assert.notEqual(other.prepared,a.prepared);
  assert.equal(await comparisonContext({...args,benchmark:true}),null);
});


test("identity pixel scope is distinguished from browser export", async () => {
  const {summarizeQualityEvidence}=await import("../src/diagnostics.js");
  assert.match(summarizeQualityEvidence({"x-retake-identity-pixel-scope":"visible-engine-crop"}), /tarayıcı ölçeklemesi öncesi/);
  assert.equal(summarizeQualityEvidence({"x-retake-identity-pixel-scope":"unverified"}),"");
});


test("local jury A/B compares equal prepared inputs and actual output bytes without exposing hashes", async () => {
  const {createQualityBaseline,compareQualityBaseline,readQualityBaseline}=await import("../src/diagnostics.js");
  const a={input:"a".repeat(64),prepared:"b".repeat(64),pair:"c".repeat(64),pairPrepared:"d".repeat(64),judge:false,output:"e".repeat(64)};
  const b={...a,input:"f".repeat(64),prepared:"1".repeat(64),judge:true};
  const h={"x-retake-detail-gate":"passed","x-retake-similarity":".845","x-retake-naturalness":"81","x-retake-quality-revision":"portrait-quality-20261127-r12"};
  const first=createQualityBaseline(a,h,1000);
  const restored=readQualityBaseline({getItem:()=>JSON.stringify(first)});
  const second=createQualityBaseline(b,h,2000);
  const report=compareQualityBaseline(restored,second);
  assert.match(report,/NVIDIA jüri A\/B: kapalı → açık/);
  assert.match(report,/Hazırlanan motor girdileri eşit/);
  assert.match(report,/bayt düzeyinde aynı/);
  assert.match(report,/gerçekçilik puanı 81,00 → 81,00/);
  assert.doesNotMatch(report,/[a-f0-9]{64}/);
  assert.match(compareQualityBaseline(restored,{...second,output:"2".repeat(64)}),/baytları farklı/);
  assert.match(compareQualityBaseline(restored,{...second,pairPrepared:"3".repeat(64)}),/girdileri farklı/);
  assert.match(compareQualityBaseline(restored,{...second,pair:"4".repeat(64)}),/Kıyas yapılamadı/);
});


test("ArcFace reuse diagnostics show actual counters and reject malformed values", async () => {
  const {describeIdentityScoreCache}=await import("../src/diagnostics.js");
  assert.match(describeIdentityScoreCache("hits:40,measured:70,failed:2"),/40 tekrar ölçümü önlendi/);
  assert.equal(describeIdentityScoreCache("hits:NaN,measured:70,failed:2"),"");
  assert.match(buildDiagnosticReport({headers:{"x-retake-identity-score-cache":"hits:40,measured:70,failed:2"}}),/70 benzersiz ölçüm isteği/);
});


test("finishing floor diagnostic is numeric and not a calibrated percentage", () => {
  assert.match(buildDiagnosticReport({headers:{"x-retake-finishing-floor":"0.7360"}}),/ortak kosinüs alt sınırı: 0,7360/);
  assert.doesNotMatch(buildDiagnosticReport({headers:{"x-retake-finishing-floor":"NaN"}}),/ortak kosinüs alt sınırı/);
});


test("web and local engine declare the same quality revision", async () => {
  const {readFileSync}=await import("node:fs");
  const {EXPECTED_QUALITY_REVISION,WEB_QUALITY_REVISION}=await import("../src/diagnostics.js");
  const motor=readFileSync(new URL("../tools/facefusion_local_server.py",import.meta.url),"utf8");
  const revision=motor.match(/^QUALITY_PIPELINE_REVISION = "([^"]+)"$/m)?.[1];
  assert.ok(revision,"engine must declare an independently readable quality revision");
  assert.equal(revision,EXPECTED_QUALITY_REVISION);
  assert.equal(WEB_QUALITY_REVISION,revision);
});


test("realism report distinguishes local winner and rejected diffusion without leaking arbitrary values", async () => {
  const {describeRealismDiagnostics}=await import("../src/diagnostics.js");
  const headers={"x-retake-realism-status":"local-winner","x-retake-realism-outputs":"7",
    "x-retake-realism-merge-attempts":"2","x-retake-realism-finalist-statuses":"identity-rejected,merge-rejected",
    "x-retake-ultra-search-stop":"verified-convergence"};
  const report=buildDiagnosticReport({headers});
  assert.match(report,/yerel aday kazandı/);
  assert.match(report,/7 üretilen aday/);
  assert.match(report,/2 birleştirme denemesi/);
  assert.match(report,/yakınsama ile durduruldu/);
  assert.equal(describeRealismDiagnostics({"x-retake-realism-status":"untrusted"}),"");
  assert.doesNotMatch(describeRealismDiagnostics({...headers,"x-retake-realism-outputs":"NaN"}),/NaN/);
});

test("portrait outcome distinguishes a delivered edit from rejected or unavailable proposals", async () => {
  const {describePortraitEdit} = await import("../src/diagnostics.js");
  assert.match(describePortraitEdit("accepted", "OpenAI", 4), /OpenAI.*sonuca uygulandı.*4 referans/);
  assert.match(describePortraitEdit("finalist-not-selected", "local", 2), /Yerel.*başka bir finalist/);
  assert.match(describePortraitEdit("editor-error", "OpenAI", 4), /yanıtı alınamadı/);
  assert.equal(describePortraitEdit("off", "", 0), "");
});

test("head protection capability is reported only when advertised by the engine",()=>{
  assert.match(buildDiagnosticReport({health:{head_view_route:true,head_view_mask_guard:true}}),/head_view_mask_guard: true/);
  assert.match(buildDiagnosticReport({health:{head_view_route:true,head_view_mask_guard:false}}),/head_view_mask_guard: false/);
  assert.doesNotMatch(buildDiagnosticReport({health:{head_view_route:true}}),/head_view_mask_guard:/);
});


test("Max reports repeated work and a managed worker failure without hiding the identity gap", () => {
  const report = buildDiagnosticReport({ headers: {
    "x-retake-extra-search-reasons": "identity,identity,tone,identity,identity,identity",
    "x-retake-ultra-search-stop": "grid-complete",
    "x-retake-flux-failure": "worker-inference",
    "x-retake-identity-sufficient": "no"
  } });
  assert.match(report, /kimlik hedefi × 5 · renk tonu/);
  assert.match(report, /planlanan varyasyonlar tamamlandı/);
  assert.match(report, /görsel üretimi; bu işte yeniden denenmedi/);
  assert.match(report, /arama hedefinin altında kaldı/);
});


test("R39 explains seam channel, tone shift, neck and eye outcomes", () => {
  const report = buildDiagnosticReport({ headers: {
    "x-retake-border-channel": "red-green", "x-retake-tone-shift": "redder",
    "x-retake-neck-reason": "few-edited-skin-pixels",
    "x-retake-catchlight-detail": "eye_l:none-in-photo,eye_r:present"
  } });
  assert.match(report, /kenar geçişini en çok kırmızı-yeşil renk farkı belirliyor · yüz, çevresindeki tene göre daha kırmızı\/pembe kaldı/);
  assert.match(report, /Boyun dokunulmadı: çene altında düzenlenen ten yok/);
  assert.match(report, /Göz ışığı: sol göz: fotoğrafta yansıma yok · sağ göz: yansıma zaten var/);
  const hostile = buildDiagnosticReport({ headers: {
    "x-retake-border-channel": "<x>", "x-retake-neck-reason": "C:\\a", "x-retake-catchlight-detail": "eye_l:<b>"
  } });
  assert.doesNotMatch(hostile, /Kenar\/ten|Boyun dokunulmadı|Göz ışığı/);
});

test("R39 input assessment flags risks, never forecasts a score", async () => {
  const { assessInputDifficulty, estimateYawFromMesh } = await import("../src/quality.js");
  assert.deepEqual(assessInputDifficulty({ faceWidth: 300, faceHeight: 380, yaw: 5 }).level, "ok");
  const small = assessInputDifficulty({ faceWidth: 120, faceHeight: 150, yaw: 10 });
  assert.equal(small.level, "limited");
  const hard = assessInputDifficulty({ faceWidth: 104, faceHeight: 138, yaw: -32 });
  assert.equal(hard.level, "hard");
  assert.deepEqual(hard.reasons, ["small-face", "turned"]);
  assert.match(hard.text, /yüz küçük \(104 px\), baş yana dönük \(yaklaşık 32°\)/);
  assert.doesNotMatch(hard.text, /0[,.]\d/, "no score forecast");
  assert.equal(assessInputDifficulty({ faceWidth: 80, faceHeight: 90 }).level, "hard");
  assert.equal(assessInputDifficulty({ faceWidth: 400, faceHeight: 400, meshFound: false }).level, "hard");
  const mesh = Array.from({ length: 478 }, () => ({ x: 0.5, y: 0.5 }));
  mesh[234] = { x: 0.3, y: 0.5 }; mesh[454] = { x: 0.7, y: 0.5 }; mesh[1] = { x: 0.5, y: 0.52 };
  assert.equal(estimateYawFromMesh(mesh), 0);
  mesh[1] = { x: 0.6, y: 0.52 };
  // R40: tan, not sin (offset 0.5 is 27°, not 30°).
  assert.equal(estimateYawFromMesh(mesh), 27);
  assert.equal(estimateYawFromMesh(mesh.slice(0, 10)), null);
});


test("R38 reports the adaptive step budget with fixed words only", () => {
  const report = buildDiagnosticReport({ headers: {
    "x-retake-step-budget": "refine:probe,flux:full,jury:probe",
    "x-retake-ultra-refine-stop": "plateau",
    "x-retake-flux-stop": "no-gain",
    "x-retake-flux-edits": "0/2",
    "x-retake-nvidia-judge-runoff": "skipped-deep-split"
  }, health: { step_budget: { enabled: true, banks: 1, probing: 2 } } });
  assert.match(report, /Öğrenilmiş adım bütçesi: ince ayar, NVIDIA jürisi bu kişinin son 3 işinde/);
  assert.match(report, /İnce ayar: art arda kazanımsız adımlardan sonra erken durduruldu/);
  assert.match(report, /Yerel FLUX: art arda kazanımsız çalıştırmalardan sonra bu işte durduruldu/);
  assert.match(report, /FLUX düzenlemesi: 2 denemenin 0 tanesi/);
  assert.match(report, /ikili tekrar oylama yapılmadı/);
  assert.match(report, /step_budget: .*"probing":2/);
  const hostile = buildDiagnosticReport({ headers: {
    "x-retake-step-budget": "refine:<b>,x:probe", "x-retake-ultra-refine-stop": "C:\\x", "x-retake-flux-edits": "9999/1"
  } });
  assert.doesNotMatch(hostile, /Öğrenilmiş adım|İnce ayar:|FLUX düzenlemesi/);
});


test("R34 reports contour decision, fruitless extra search, unverified rounds and FLUX time", () => {
  const report = buildDiagnosticReport({ headers: {
    "x-retake-rim-stage": "broad-dark-region",
    "x-retake-extra-search-stop": "no-gain",
    "x-retake-ultra-unverified": "IdentityVerificationError:5,detail-failed:2",
    "x-retake-flux-time": "launches:2,seconds:143"
  }, health: { auto_update: { enabled: true, last_result: "updated", checked_at: 1, installed: "abcdef123456", rolled_back: 0 } } });
  assert.match(report, /Yüz konturu: kenardaki koyu alan sakal\/gölge/);
  assert.match(report, /art arda iki denemede kazanım olmadı/);
  assert.match(report, /IdentityVerificationError × 5 · ayrıntı kapısı × 2/);
  assert.match(report, /Yerel FLUX süresi: 2 çalıştırma · 143 sn/);
  assert.match(report, /auto_update: .*"last_result":"updated"/);
  const hostile = buildDiagnosticReport({ headers: {
    "x-retake-rim-stage": "<script>", "x-retake-ultra-unverified": "C:\\Users\\x:3", "x-retake-flux-time": "launches:0,seconds:0"
  } });
  assert.doesNotMatch(hostile, /Yüz konturu|Doğrulanamayan|Yerel FLUX süresi/);
});


test("R33 reports the FLUX error class and the single in-job retry", () => {
  const failed = buildDiagnosticReport({ headers: {
    "x-retake-flux-failure": "worker-load", "x-retake-flux-error-class": "RuntimeError", "x-retake-flux-retry": "failed"
  } });
  assert.match(failed, /model yükleme \(hata türü: RuntimeError\); bu işte bir kez daha denendi, yine başarısız/);
  const recovered = buildDiagnosticReport({ headers: { "x-retake-flux-failure": "", "x-retake-flux-retry": "recovered" } });
  assert.match(recovered, /ikinci deneme çalıştı/);
  const unsafe = buildDiagnosticReport({ headers: {
    "x-retake-flux-failure": "worker-load", "x-retake-flux-error-class": "C:\\Users\\x <b>"
  } });
  assert.match(unsafe, /Yerel FLUX: model yükleme; bu işte yeniden denenmedi/);
});


test("a finalist blend pass and the delivered realism edit are reported distinctly", () => {
  const report = buildDiagnosticReport({headers: {
    "x-retake-realism-status": "local-winner",
    "x-retake-realism-finalist-statuses": "accepted,duplicate-input",
    "x-retake-realism-worker": "timeouts:1,recovered:2,duplicate-skips:1"
  }});
  assert.match(report, /yerel aday kazandı/);
  assert.match(report, /birleştirme kontrolünü geçti, tekrar atlandı/);
  assert.match(report, /1 zaman aşımı · 2 kurtarılan aday · 1 tekrar atlandı/);
});


test("R30 reports weak components and does not invent reference appearance", async () => {
  const {summarizeQualityEvidence}=await import("../src/diagnostics.js");
  const report=summarizeQualityEvidence({
    "x-retake-naturalness-checks":"border=70,tone=68,grain=79,detail=100,light=94",
    "x-retake-reference-appearance":""
  });
  assert.match(report,/ten tonu 68\/100, kenar 70\/100, doku 79\/100/);
  assert.match(report,/referans görünüm uyumu ölçülemedi/);
  assert.doesNotMatch(summarizeQualityEvidence({"x-retake-naturalness-checks":"tone=40,tone=90"}),/ten tonu/);
});
