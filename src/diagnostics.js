// Diagnostics report (v26): one text the person can paste into a chat so the
// engine can be tuned for their PC. It holds measurements only — never an
// image, a file name, a folder path, a token or a pairing code.
import { describeSeamAndTone, describeInputIdentity, describeGenerative, relativeIdentity } from "./quality.js";
import { describeHeadScale } from "./generative.js";
import { describeRerun } from "./rerun.js";

const HEALTH_KEYS = Object.freeze([
  "engine", "version", "model", "ultra_rounds", "ultra_min_seconds", "quality_depths",
  "ultra_default_depth", "fine_features", "identity_scorer", "pass_cache", "nvidia_judge",
  "openai_portrait_configured", "nim_editors_configured", "pixel_boost", "face_enhancer_enabled", "face_enhancer_model",
  "realism", "personal_model", "personal_model_mode", "personal_model_independently_validated", "cuda", "ultra_learning", "self_test_benchmark",
  "neck_harmonization", "last_job_cleanup", "gpu", "last_job_telemetry", "last_redraw_evidence", "quality_revision", "regional_edit_evidence",
  "lower_face_texture_evidence", "native_input_recovery", "reference_appearance_tiebreak",
  "finishing_identity_guard", "cumulative_finishing_guard", "flux_texture_alternatives", "distinct_extra_search", "jury_local_quality_guard", "visible_identity_verification", "job_local_identity_score_cache", "head_view_route", "head_view_mask_guard", "busy", "async_jobs", "background_mode", "job_result_ttl_seconds", "local_result_recovery", "local_result_ttl_seconds", "max_peak_identity_guard", "max_peak_loss", "profile_references", "local_portrait_references", "managed_flux2", "managed_flux2_diagnostics", "multi_angle_identity_ensemble", "maximum_angular_candidates", "auto_update", "step_budget", "input_identity_awareness", "generative"
]);
const SECRET_NAME = /token|secret|key|pairing|auth|cookie|password/i;
const MAX_VALUE = 300;
export const EXPECTED_QUALITY_REVISION = "portrait-quality-20261216-r137";
export const WEB_QUALITY_REVISION = EXPECTED_QUALITY_REVISION;
// R82: the browser shell and engine model revision are independent.
export const WEB_SHELL_VERSION = "retake-shell-v143";

export function resultShellEvidence(headers = {}) {
  return { ...headers, "browser-result-shell": WEB_SHELL_VERSION };
}

// Proof for the redraw intermediate cannot describe the pixels after polish.
export function describeReferenceCoverage(value) {
  const m=/^v1;available=(\d{1,3});selected=(\d{1,2});pose=(\d{1,3});selected_pose=(\d{1,2});quality=(\d{1,3});shadow_overlap=(na|\d{1,2})$/.exec(String(value||""));
  if (!m) return "";
  const [available, selected, pose, selectedPose, quality]=m.slice(1,6).map(Number);
  const overlap=m[6]==="na"?null:Number(m[6]);
  if (available>256||selected>8||selected>available||pose>available||selectedPose>Math.min(selected,pose)||quality>available||
      (overlap!==null&&(overlap>selected||pose!==available||quality!==available))) return "";
  return `Referans kapsamı: ${selected}/${available} kullanılabilir referans seçildi; seçilen ${selectedPose}/${selected} poz ölçümü mevcut; kalite ağırlığı ${quality}/${available}. Alternatif sıralama (gölge, karar değiştirmez): ${overlap===null?"ölçülmedi":overlap+"/"+selected+" ortak referans"}.`;
}

export function redrawPolishEvidence(headers = {}) {
  const out = {};
  for (const [key, value] of Object.entries(headers || {})) {
    if (!/^browser-redraw-[a-z-]+$/.test(key) || typeof value !== "string") continue;
    if (key === "browser-redraw-final-geometry") continue; // belongs to the upstream blob only
    if (key === "browser-redraw-native-proof" || key === "browser-redraw-native-output") {
      out[key.replace("browser-redraw-native-", "browser-redraw-upstream-native-")] = value;
    } else out[key] = value;
  }
  return out;
}

// Windows/POSIX paths and file names never leave the device.
export function scrub(value) {
  return String(value)
    .replace(/[A-Za-z]:[\\\/][^\s,;\"']*/g, "[yol]")
    .replace(/(?:^|(?<=[\s,;\"'=(]))\/(?:[\w.-]+\/)+[\w.-]*/g, "[yol]")
    .replace(/[\w.-]+\.(?:png|jpe?g|webp|heic|bmp|tiff?|json|onnx|safetensors)\b/gi, "[dosya]")
    .replace(/([?&](?:token|secret|key|pairing|auth|cookie|password)=[^&\s]*)/gi, "[gizli]")
    .replace(/(?:^|[\s,;(])(?:token|secret|key|pairing|auth|cookie|password)\s*[:=]\s*[^\s,;)]+/gi, "[gizli]")
    .slice(0, MAX_VALUE);
}

export function collectDiagnosticHeaders(headers) {
  const collected = {};
  if (!headers) return collected;
  const add = (name, value) => {
    const key = String(name).toLowerCase();
    if (!key.startsWith("x-retake-") || SECRET_NAME.test(key)) return;
    collected[key] = scrub(value);
  };
  if (typeof headers.forEach === "function") headers.forEach((value, name) => add(name, value));
  else for (const [name, value] of Object.entries(headers)) add(name, value);
  return Object.fromEntries(Object.entries(collected).sort(([a], [b]) => a.localeCompare(b)));
}

export function parseUltraTiming(value) {
  const result = {};
  if (typeof value !== "string") return result;
  for (const part of value.split(";")) {
    const match = /^([a-z]+)=(\d{1,6})(?:x(\d{1,6}))?$/.exec(part.trim());
    if (!match) continue;
    result[match[1]] = match[3] === undefined
      ? { seconds: Number(match[2]) }
      : { count: Number(match[2]), seconds: Number(match[3]) };
  }
  return result;
}

function minutes(seconds) {
  return seconds >= 90 ? `${Math.round(seconds / 60)} dk` : `${seconds} sn`;
}

// R48: a redraw-polish result also names the redraw's own time (browser
// measured) and counts it in the total, which is what the person waited.
export function describeUltraTiming(value, redrawSeconds = null) {
  const timing = parseUltraTiming(value);
  const names = { search: "tur", refine: "ince ayar", realism: "gerçekçilik", extra: "ek finalist" };
  const parts = [];
  const redraw = /^\d{1,5}$/.test(String(redrawSeconds ?? "")) ? Number(redrawSeconds) : 0;
  if (redraw > 0) parts.push(`baştan çizim ${minutes(redraw)}`);
  for (const [key, label] of Object.entries(names)) {
    const item = timing[key];
    if (item?.count > 0) parts.push(`${item.count} ${label} × ${minutes(item.seconds)}`);
  }
  if (timing.judge?.seconds > 0) parts.push(`jüri ${minutes(timing.judge.seconds)}`);
  if (timing.total?.seconds > 0) parts.push(`toplam ${minutes(timing.total.seconds + redraw)}`);
  return parts.length ? `Süre: ${parts.join(" · ")}` : "";
}

function safeJson(value) {
  try {
    return JSON.stringify(value);
  } catch {
    return "";
  }
}

const RIM_STAGES = Object.freeze({
  "applied": "ince koyu kontur temizlendi",
  "broad-dark-region": "kenardaki koyu alan sakal/gölge gibi geniş bir bölge; kontur sayılmadı",
  "few-dark-pixels": "belirgin koyu kontur yok",
  "low-edge-fraction": "koyu kontur oranı düzeltme eşiğinin altında",
  "reduction-below-25-percent": "temizleme konturu yeterince azaltmadı; uygulanmadı",
  "identity-rejected": "temizleme kimlik korumasını geçemedi; uygulanmadı",
  "identity-unmeasured": "temizlenmiş aday ölçülemedi; uygulanmadı",
  "detail-rejected": "temizleme ayrıntı kapısını geçemedi; uygulanmadı",
  "visual-rejected": "temizleme görsel kontrolü geçemedi; uygulanmadı",
  "error": "kontur denetimi hata verdi"
});

const EYE_WORDS = Object.freeze({
  "none-in-photo": "fotoğrafta yansıma yok", "present": "yansıma zaten var", "restored": "yansıma geri getirildi",
  "closed": "göz kapalı", "small": "göz ölçmek için çok küçük", "not-specular": "parlak nokta bir ışık yansıması değil",
  "misaligned": "konum uyuşmadı", "unmeasured": "ölçülemedi", "matched": "göz akı zaten uyumlu", "corrected": "göz akı düzeltildi"
});
const NECK_REASONS = Object.freeze({
  "cheek-anchor-missing": "yanak ten örneği alınamadı", "cheeks-disagree": "iki yanağın rengi farklı (ışık/gölge)",
  "colourless-anchor": "ten rengi ayırt edilemedi", "few-edited-skin-pixels": "çene altında düzenlenen ten yok (sakal/gölge)",
  "no-connected-neck-skin": "boyunda yüze bağlı ten alanı bulunamadı"
});

function describeEyes(value, label) {
  const parts = [];
  for (const item of String(value || "").split(",").slice(0, 2)) {
    const match = /^(eye_[lr]):([a-z-]{1,16})$/.exec(item);
    if (match && EYE_WORDS[match[2]]) parts.push(`${match[1] === "eye_l" ? "sol" : "sağ"} göz: ${EYE_WORDS[match[2]]}`);
  }
  return parts.length ? `${label}: ${parts.join(" · ")}` : "";
}

/** R39: why the persistent weak spots stayed weak (fixed words only). */
export function describeWeakSpots(headers) {
  const lines = [];
  const seam = describeSeamAndTone(headers["x-retake-border-channel"], headers["x-retake-tone-shift"]);
  if (seam) lines.push("Kenar/ten teşhisi: " + seam + ".");
  const neck = NECK_REASONS[headers["x-retake-neck-reason"]];
  if (neck) lines.push("Boyun dokunulmadı: " + neck + ".");
  const eyes = describeEyes(headers["x-retake-catchlight-detail"], "Göz ışığı");
  if (eyes) lines.push(eyes);
  return lines;
}

const STEP_NAMES = Object.freeze({refine: "ince ayar", flux: "yerel FLUX", jury: "NVIDIA jürisi"});

/** R38: adaptive step budget lines (fixed words only; unknown values ignored). */
export function describeStepBudget(headers) {
  const lines = [];
  const probes = [];
  for (const item of String(headers["x-retake-step-budget"] || "").split(",").slice(0, 3)) {
    const match = /^(refine|flux|jury):(full|probe)$/.exec(item);
    if (match && match[2] === "probe") probes.push(STEP_NAMES[match[1]]);
  }
  if (probes.length) {
    lines.push(`Öğrenilmiş adım bütçesi: ${probes.join(", ")} bu kişinin son 3 işinde kazanım getirmedi; bu işte kısa denendi (her 4. işte yeniden tam denenir).`);
  }
  const refineStop = {
    "plateau": "İnce ayar: art arda kazanımsız adımlardan sonra erken durduruldu.",
    "exhausted": "İnce ayar: denenmemiş komşu ayar kalmadı.",
    "time": "İnce ayar: süre bütçesi doldu."
  }[headers["x-retake-ultra-refine-stop"]];
  if (refineStop) lines.push(refineStop);
  if (headers["x-retake-flux-stop"] === "no-gain") {
    lines.push("Yerel FLUX: art arda kazanımsız çalıştırmalardan sonra bu işte durduruldu.");
  }
  const edits = /^(\d{1,3})\/(\d{1,3})$/.exec(headers["x-retake-flux-edits"] || "");
  if (edits && Number(edits[2]) > 0) lines.push(`FLUX düzenlemesi: ${edits[2]} denemenin ${edits[1]} tanesi kalite kapılarını geçti.`);
  if (headers["x-retake-nvidia-judge-runoff"] === "skipped-deep-split") {
    lines.push("NVIDIA jürisi: oylar tamamen dağıldığı için ikili tekrar oylama yapılmadı.");
  }
  const eyes = {
    applied: "Göz açıklığı: yüz değiştirmenin indirdiği göz kapakları fotoğraftaki açıklığa döndürüldü (kimlik kapısından geçti).",
    "identity-rejected": "Göz açıklığı: kapaklar inmişti; düzeltme kimlik eşiğini geçemediği için uygulanmadı.",
    "visual-rejected": "Göz açıklığı: kapaklar inmişti; düzeltme görsel kontrolleri geçemedi.",
    "insufficient-evidence": "Göz açıklığı: kapaklar inmişti; düzeltme yeterli açıklık kazandırmadı.",
    "alignment-uncertain": "Göz açıklığı: göz konumu doğrulanamadığı için düzeltme denenmedi."
  }[headers["x-retake-eye-opening"]];
  if (eyes) lines.push(eyes);
  const eyeHeight = describeEyeHeight(headers["x-retake-eye-height"], headers["x-retake-eye-opening"]);
  if (eyeHeight) lines.push(eyeHeight);
  const gazeShift = describeGazeShift(headers["x-retake-gaze-shift"]);
  if (gazeShift) lines.push(gazeShift);
  const gazeRepair = describeGazeRepair(headers["x-retake-gaze-repair"]);
  if (gazeRepair) lines.push(gazeRepair);
  const lipRepair = describeLipRepair(headers["x-retake-lip-repair"]);
  if (lipRepair) lines.push(lipRepair);
  const beardRepair = describeBeardRepair(headers["x-retake-beard-repair"]);
  if (beardRepair) lines.push(beardRepair);
  const sceneTone = describeSceneTone(headers["x-retake-scene-tone"]);
  if (sceneTone) lines.push(sceneTone);
  const lipTone = describeLipTone(headers["x-retake-lip-tone"]);
  if (lipTone) lines.push(lipTone);
  const beardTone = describeBeardTone(headers["x-retake-beard-tone"]);
  if (beardTone) lines.push(beardTone);
  const toneDrift = describeToneDrift(headers["x-retake-tone-drift"]);
  if (toneDrift) lines.push(toneDrift);
  const sceneLight = describeSceneLight(headers["x-retake-scene-light"]);
  if (sceneLight) lines.push(sceneLight);
  const mouthAlignment = describeMouthAlignment(headers["x-retake-mouth-alignment"], headers["x-retake-mouth-preservation"]);
  if (mouthAlignment) lines.push(mouthAlignment);
  const eyewearRepair = describeEyewearRepair(headers["x-retake-redraw-eyewear-repair"] || headers["browser-redraw-eyewear-repair"]);
  if (eyewearRepair) lines.push(eyewearRepair);
  const semantic = describeSemanticCoverage(headers["x-retake-redraw-semantic"] || headers["browser-redraw-semantic"]);
  if (semantic) lines.push(semantic);
  const shadow = describeEyewearShadow(headers["x-retake-redraw-eyewear-shadow"] || headers["browser-redraw-eyewear-shadow"]);
  if (shadow) lines.push(shadow);
  const expressionLock = describeExpressionLock(headers["x-retake-redraw-expression-lock"] || headers["browser-redraw-expression-lock"]);
  if (expressionLock) lines.push(expressionLock);
  const accessory = describeAccessoryEvidence(headers["browser-redraw-accessories"]);
  if (accessory) lines.push(accessory);
  const residue = describeEyewearResidueDiagnostic(headers["browser-redraw-eyewear-residue"]);
  if (residue) lines.push(residue);
  const route = describeRoute(headers["browser-route"]);
  if (route) lines.push(route);
  const headScale = Number.parseFloat(headers["browser-redraw-head-scale"]);
  if (Number.isFinite(headScale)) {
    const choice = {
      kept: "en yakın aday kullanıldı",
      "next-candidate": "en yakın aday başı büyüttüğü için sonraki uygun aday kullanıldı",
      unmeasured: "hiçbir adayda baş ölçülemedi; yeniden çizim uygulanmadı",
      "head-size": "hiçbir adayda baş boyutu korunmadı; yeniden çizim uygulanmadı",
      "native-next-candidate": "önceki aday PNG koruma kapısından geçmedi; doğrulanmış diğer aday seçildi"
    }[headers["browser-redraw-choice"]] || "";
    const scales = String(headers["browser-redraw-scales"] || "").split(",")
      .filter((value) => /^(\d\.\d{2}|na)$/.test(value)).slice(0, 6)
      .map((value) => (value === "na" ? "ölçülemedi" : value.replace(".", ",")));
    lines.push(`Baş boyutu (yeniden çizim): ${describeHeadScale(headScale)} (oran ${headScale.toFixed(2).replace(".", ",")}; izin verilen 0,85–1,15)` +
      (choice ? ` · ${choice}` : "") + (scales.length > 1 ? ` · aday oranları sırayla ${scales.join(" · ")}` : "") +
      describeRedrawIdentities(headers) + ".");
  } else if (headers["browser-redraw-choice"] === "unmeasured" && headers["browser-chain"] === "redraw-polish") {
    // Before R54 an unmeasured redraw head was polished; say so in old reports.
    lines.push("Baş boyutu (yeniden çizim): kullanılan adayda baş ölçülemedi (R54 öncesi sürüm ölçülmeyen başı kabul ediyordu; " +
      "baş büyümüş olabilir, sonucu kontrol et).");
  }
  const attempt = describeRedrawAttempt(headers["browser-redraw-attempt"]);
  if (attempt) lines.push(attempt);
  lines.push(...describeFinishes(headers));
  const seam = {
    "applied-matte": "Yüz kenarı: değişiklik hafif olduğu için geçiş bölgesi yüz maskesinden bulundu; kenar düzeltmesi uygulandı.",
    "invalid-region": "Yüz kenarı: geçiş bölgesi bulunamadığı için kenar düzeltmesi denenmedi."
  }[headers["x-retake-upper-seam"]];
  if (seam) lines.push(seam);
  const jury = describeJuryError(headers);
  if (jury) lines.push(jury);
  return lines;
}

/** R50: which redraw of this photo produced the candidates. */
export function describeRedrawAttempt(value) {
  if (!/^\d{1,3}$/.test(String(value ?? ""))) return "";
  const attempt = Number(value);
  return attempt === 0
    ? "Deneme: sabit ilk tohumlar (eski site sürümünün çizdiği adaylar)."
    : `Deneme: bu fotoğrafın ${attempt}. baştan çizimi (R50'den beri); önceki denemelerden farklı, yeni tohumlarla çizildi.`;
}

/** R49: the redraw candidates' identity (cosine) in the same order as their head scales. */
function describeRedrawIdentities(headers) {
  const values = String(headers["browser-redraw-similarities"] || "").split(",").slice(0, 6)
    .map((value) => (/^-?\d\.\d{3}$/.test(value) ? value.replace(".", ",") : value === "na" ? "ölçülemedi" : null));
  if (values.length < 2 || values.includes(null)) return "";
  const chosen = Number.parseInt(headers["browser-redraw-chosen"] || "", 10);
  return ` · kimlik (kosinüs) sırayla ${values.join(" · ")}` +
    (Number.isInteger(chosen) && chosen >= 1 && chosen <= values.length ? ` · pekiştirilen ${chosen}. aday` : "");
}

const FINISH_WORDS = Object.freeze({
  accepted: "uygulandı (kimlik ve görsel kapılardan geçti)",
  applied: "uygulandı (kimlik ve görsel kapılardan geçti)",
  "identity-rejected": "denendi; kimlik korunamadığı için uygulanmadı",
  "quality-rejected": "denendi; gren veya görsel ölçüler iyileşmediği için uygulanmadı",
  "visual-rejected": "denendi; görsel kontrollerden geçemedi",
  "detail-rejected": "denendi; ayrıntı kapısından geçemedi",
  "gain-insufficient": "denendi; ölçülen kazanım eşiğin altında kaldı",
  "kept-texture": "yüz, baştan çizilen hedeften zaten daha dokulu; hedef üretilmiş bir çizim olduğu için yüz ona doğru pürüzsüzleştirilmedi",
  "insufficient-evidence": "fark ölçülemeyecek kadar küçüktü; dokunulmadı",
  error: "hata verdi; atlandı"
});

/** R49: "want=1.23;skin=1.58;best=+6.0" → " (istenen ×1,23 · ciltte ×1,58 · en iyi +6,0 puan)". */
export function describeGrainDetail(value) {
  const parts = [];
  for (const item of String(value || "").split(";").slice(0, 3)) {
    const match = /^(want|skin|best)=([+-]?\d{1,2}(?:\.\d{1,2})?)$/.exec(item);
    if (!match) continue;
    const number = match[2].replace(".", ",");
    if (match[1] === "want") parts.push(`istenen ×${number}`);
    else if (match[1] === "skin") parts.push(`ciltte ×${number}`);
    else parts.push(`en iyi ${number.startsWith("-") ? number : "+" + number.replace(/^\+/, "")} puan`);
  }
  return parts.length ? ` (${parts.join(" · ")})` : "";
}

/** R48: native skin/beard texture and tone finishes (now on every depth's finalist). */
export function describeFinishes(headers) {
  const lines = [];
  const grain = FINISH_WORDS[headers["x-retake-grain-match"]];
  if (grain) lines.push(`Cilt greni (yüzün kendi ince dokusu, fotoğrafın grenine göre): ${grain}${describeGrainDetail(headers["x-retake-grain-detail"])}.`);
  const skin = FINISH_WORDS[headers["x-retake-native-skin"]];
  if (skin) lines.push(`Cilt dokusu (alın/yanak greni fotoğrafa göre): ${skin}.`);
  const lower = FINISH_WORDS[headers["x-retake-native-lower-face"]];
  if (lower) lines.push(`Alt yüz/sakal dokusu: ${lower}.`);
  const tone = FINISH_WORDS[headers["x-retake-skin-tone"]];
  if (tone) lines.push(`Ten tonu düzeltmesi: ${tone}.`);
  if (headers["x-retake-flux-status"] === "redraw-polish") {
    lines.push("Yerel FLUX: hedef zaten yerel FLUX ile baştan çizildiği için kimlik pekiştirmesinde doku ve portre denemesi yapılmadı.");
  }
  return lines;
}

/** R47: which way the main button / automatic start took for this result. */
export function describeRedrawWorkerTiming(value) {
  if (value === "v1;status=unmeasured") return "Yerel yeniden çizim işçisi: model yükleme ve üretim ayrı ölçülmedi.";
  const m = /^v1;input=(\d{1,5}\.\d{3});load=(\d{1,5}\.\d{3});inference=(\d{1,5}\.\d{3});encode=(\d{1,5}\.\d{3})$/.exec(String(value||""));
  if (!m || m.slice(1).some(v=>Number(v)>86400)) return "";
  const n = v=>Number(v).toFixed(1);
  return "Yerel FLUX işçisi (başarılı çalıştırma, duvar saati): girdi "+n(m[1])+" sn · model yükleme "+n(m[2])+" sn · üretim "+n(m[3])+" sn · kodlama "+n(m[4])+" sn. Üretim süresi GPU-CPU aktarımını da içerebilir; başarısız deneme ve işçi başlangıcı dahil değil.";
}

export function describeEyewearRepair(value) {
  const m=/^v1;status=(off|accepted|unmeasured|pose|mask|protected|geometry|identity|semantic|dark-lines|error)$/.exec(String(value||""));
  if(!m||m[1]==="off")return "";
  return m[1]==="accepted"
    ? "Deneysel gözlük onarımı: aynı işteki ikinci adaydan sınırlı semantik piksel aktarımı kabul edildi; yeni kimlik, baş ölçeği ve iki kalıntı göstergesi ölçüldü. Tam temizlenme garantisi değildir."
    : "Deneysel gözlük onarımı kabul edilmedi ("+m[1]+"); önceki aday korundu.";
}
export function describeSemanticCoverage(value) {
  if (value==="v1;status=unmeasured") return "Yerel BiSeNet segmentasyonu ölçülemedi.";
  const m=/^v1;photo=(na|\d{1,6},\d{1,6},\d{1,6},\d{1,6})((?:;[1-6]:(?:na|\d{1,6},\d{1,6},\d{1,6},\d{1,6})){0,6})$/.exec(String(value||""));
  if (!m) return "";
  const rows=m[2].split(";").filter(Boolean).map(s=>s.split(":"));
  const valid=s=>{if(s==="na")return true; const [n,g,k,e]=s.split(",").map(Number);
    return n>0&&n<=262144&&g+k+e<=n;};
  if (!valid(m[1])||rows.some(([_,s])=>!valid(s))) return "";
  const fmt=s=>{if(s==="na")return "ölçülmedi";const [n,g]=s.split(",");return g+"/"+n+" gözlük etiketli piksel";};
  return "BiSeNet (yerel, hizalı yüz, deneysel): fotoğraf "+fmt(m[1])+
    (rows.length?" · adaylar "+rows.map(([i,s])=>i+": "+fmt(s)).join(" · "):"")+
    ". Sıfır gözlük etiketi kalıntı yokluğu kanıtı değildir; onarım yapılmadı.";
}

export function describeEyewearShadow(value) {
  const match = /^v1;mode=shadow;photo=(na|\d{1,3},\d{1,3},\d{1,3})((?:;[1-6]:(?:na|\d{1,3},\d{1,3},\d{1,3})){0,6})$/.exec(String(value||""));
  if (!match) return "";
  const valid = v => v === "na" || v.split(",").every(n=>Number(n)<=100);
  const rows = match[2].split(";").filter(Boolean).map(v=>v.split(":"));
  if (!valid(match[1]) || rows.some(([_,v])=>!valid(v))) return "";
  const fmt = v=>v==="na"?"ölçülmedi":v.replaceAll(",", "/");
  return "Göz çevresi koyu çizgi ölçümü (gölge, sol/köprü/sağ alan %): fotoğraf "+fmt(match[1])
    + (rows.length?" · adaylar "+rows.map(([i,v])=>i+": "+fmt(v)).join(" · "):"")
    + ". Gözlük kalıntısı kanıtı veya temizlendi onayı değildir; görsel kontrol gerekli.";
}

export function describePlateauShadow(value) {
  const m = /^v1;status=(plateau|no-plateau);verified=(\d{1,3});peak=(-?\d\.\d{4});target=(-?\d\.\d{4});first=(\d{1,3})$/.exec(String(value||""));
  if (!m || Math.abs(Number(m[3]))>1 || Math.abs(Number(m[4]))>1 || Number(m[5])>Number(m[2])) return "";
  return m[1]==="plateau"
    ? "Durgun arama (gölge): "+m[5]+". doğrulanmış turda kimlik hedefinin altında kazanım durdu; toplam "+m[2]+" tur, tepe "+m[3]+", hedef "+m[4]+". Yöntem değiştirme henüz uygulanmadı."
    : "Durgun arama (gölge): "+m[2]+" doğrulanmış turda düşük kimlik durgunluğu eşiği görülmedi.";
}

/** R102: adaptive round budget; shadow says what stopping would have saved and lost. */
export function describeAdaptiveRounds(value) {
  const text = String(value || "");
  const fmt = v => v === "x" ? null : Number(v).toFixed(4).replace(".", ",");
  const na = /^v1;mode=(shadow|active);status=(no-stop|unmeasured|not-applicable:[a-z]{1,12})(?:;verified=(\d{1,3});final=(-?\d\.\d{4}|x);peak=(-?\d\.\d{4}|x))?$/.exec(text);
  if (na) {
    if (na[2] === "no-stop") return `Uyarlamalı tur bütçesi (${na[1] === "active" ? "deneysel, açık" : "gölge, seçimi değiştirmez"}): ${na[3]} doğrulanmış turun hiçbirinde durma koşulu oluşmadı; kimlik veya doğallık kazanımı en çok birkaç tur arayla sürdü.`;
    if (na[2] === "unmeasured") return "Uyarlamalı tur bütçesi: doğrulanmış tur olmadığı için ölçülmedi.";
    return "";
  }
  const m = /^v1;mode=(shadow|active);status=(would-stop|stopped);at=(\d{1,3});verified=(\d{1,3});saved_rounds=(\d{1,3});saved_s=(\d{1,6});best_at_stop=(-?\d\.\d{4}|x);final=(-?\d\.\d{4}|x);loss=(-?\d\.\d{4}|x);peak_loss=(-?\d\.\d{4}|x);nat_loss=(-?\d{1,3}\.\d|x)$/.exec(text);
  if (!m || Number(m[3]) > Number(m[4])) return "";
  const minutes = Math.round(Number(m[6]) / 60);
  if (m[2] === "stopped") {
    return `Uyarlamalı tur bütçesi (deneysel, açık): ${m[3]}. doğrulanmış turdan sonra son turlar kimlikte ve doğallıkta anlamlı kazanım getirmediği için arama durdu; en iyi aday korundu.`;
  }
  const loss = fmt(m[9]), peakLoss = fmt(m[10]);
  const nat = m[11] === "x" ? null : Number(m[11]).toFixed(1).replace(".", ",");
  let line = `Uyarlamalı tur bütçesi (gölge, seçimi değiştirmez): ${m[3]}. doğrulanmış turda dururdu; ${m[5]} tur ve yaklaşık ${minutes} dk kazanılırdı.`;
  if (loss === null) line += " Durma anına göre kalite farkı ölçülmedi.";
  else line += ` Sonraki turların seçilen adaya katkısı: kimlik ${loss}${peakLoss !== null ? `, ham kimlik tepesi ${peakLoss}` : ""}${nat !== null ? `, doğallık ${nat} puan` : ""} (kosinüs, yüzde değil).`;
  return line;
}

// R127: the browser's second look at the delivered candidate after a removal request.
export function describeEyewearResidueDiagnostic(value) {
  const m = /^v1;status=(residue|partial|clear|uncertain|unmeasured)(?:;photo=(\d{1,3},\d{1,3},\d{1,3}))?(?:;candidate=(\d{1,3},\d{1,3},\d{1,3}))?(?:;reason=([a-z-]{1,24}))?$/.exec(String(value || ""));
  if (!m) return "";
  const pct = (v) => v ? v.replaceAll(",", "/") + " %" : "ölçülmedi";
  const words = { residue: "kalıntı olası", partial: "gözlük kısmen kalmış olabilir", clear: "belirgin çizgi ölçülmedi", uncertain: "belirsiz", unmeasured: "ölçülemedi" };
  return "Gözlük kalıntısı ikinci bakış: " + words[m[1]] + " · fotoğraf " + pct(m[2]) + ", aday " + pct(m[3]) +
    ". Saç, gölge ve kaş da koyu çizgi verir; temizlendi onayı değildir.";
}

export function describeAccessoryEvidence(value) {
  const match = /^eyewear=(auto|keep|remove);hat=(auto|keep|remove);earrings=(auto|keep|remove);status=unmeasured$/.exec(String(value || ""));
  if (!match) return "";
  const labels = ["gözlük", "şapka", "küpe"];
  const choices = {keep: "koru", remove: "kaldır"};
  const requests = match.slice(1).map((choice, index) => choices[choice] ? labels[index] + ": " + choices[choice] : "").filter(Boolean);
  return requests.length ? "Aksesuar tercihi: " + requests.join(" · ") + ". İstek yerel yeniden çizime iletildi; kalıntı/piksel kontrolü ölçülmedi, görsel doğrulama gerekiyor." : "";
}

export function describeRoute(value) {
  const route = String(value || "");
  if (!route) return "";
  const rejected = /^redraw-rejected:head-size:([0-9.,na]*)$/.exec(route);
  if (rejected) {
    const scales = rejected[1].split(",").filter(Boolean).map((v) => (v === "na" ? "ölçülemedi" : v.replace(".", ",")));
    return `Yol: kişi önce baştan çizildi; ${scales.length} adayın hiçbirinde baş boyutu korunmadı (oranlar ${scales.join(" · ")}; izin verilen 0,85–1,15), bu yüzden orijinal fotoğrafta yüz değiştirme yapıldı.`;
  }
  if (route === "redraw-failed") return "Yol: baştan çizim tamamlanamadı; orijinal fotoğrafta yüz değiştirme yapıldı.";
  const [method, , reason] = route.split(":");
  const methodText = { auto: "Otomatik", swap: "Yüz değiştir", redraw: "Baştan çiz" }[method] || method;
  const reasonText = {
    "clear-input": "yüz yeterince büyük ve düz olduğu için yüz değiştirme seçildi",
    chosen: "yüz değiştirme seçili",
    "no-local-model": "yerel FLUX.2 Klein bulunamadığı için yüz değiştirme yapıldı",
    "no-local-model-auto": "yerel FLUX.2 Klein bulunamadığı için yüz değiştirme yapıldı",
    "no-local-model-uncertain": "baş açısı doğrulanamadı ve yerel FLUX bulunamadı; yüz değiştirme sonucu sınırlı olabilir"
  }[reason] || reason;
  return `Yol: ${methodText} → ${reasonText}.`;
}

/** R44: why the NVIDIA jury gave no vote, and whether the one retry helped. */
export function describeJuryError(headers = {}) {
  const retry = headers["x-retake-nvidia-judge-transient-retry"];
  if (headers["x-retake-nvidia-judge"] !== "error") {
    return retry === "recovered" ? "NVIDIA jürisi: ilk istek geçici hata verdi; ikinci deneme oy getirdi." : "";
  }
  const code = /^http-\d{3}$|^(timeout|network|tls)$/.test(headers["x-retake-nvidia-judge-error"] || "")
    ? headers["x-retake-nvidia-judge-error"] : "bilinmeyen hata";
  const upstream = headers["x-retake-nvidia-judge-reason"] === "PROJECT_AI_UPSTREAM_FAILED" ? ", NVIDIA tarafı yanıt vermedi" : "";
  const tail = retry === "failed" ? "bir kez daha denendi, yine başarısız" : "yeniden denenmedi";
  return `NVIDIA jürisi: oy alınamadı (${code}${upstream}); ${tail}. Seçim yerel ölçümlerle yapıldı.`;
}

export function describeUnverifiedRounds(value) {
  const names = {
    "detail-failed": "ayrıntı kapısı", "unmeasured": "kimlik ölçülemedi", "error": "hata",
    // R40: which change gate rejected the round (older engines: NoOpSwapError).
    "small-change": "yüz değişimi anlamlı eşiğin altında (yüz zaten referans kişiye benziyor olabilir)",
    "unchanged": "yüz hiç değişmedi (yüz algılama veya model sorunu olabilir)",
    "NoOpSwapError": "anlamlı yüz değişimi oluşmadı"
  };
  const parts = [];
  for (const item of String(value || "").split(",").slice(0, 8)) {
    const match = /^([A-Za-z][A-Za-z-]{0,39}):(\d{1,3})$/.exec(item);
    if (match) parts.push(`${names[match[1]] || match[1]} × ${match[2]}`);
  }
  return parts.length ? "Doğrulanamayan arama turları: " + parts.join(" · ") : "";
}

function healthSummary(health) {
  const summary = {};
  if (!health || typeof health !== "object") return summary;
  for (const key of HEALTH_KEYS) {
    if (!Object.hasOwn(health, key)) continue;
    const value = health[key];
    summary[key] = value !== null && typeof value === "object" ? scrub(safeJson(value)) : scrub(value);
  }
  return summary;
}

export function buildDiagnosticReport({ headers = {}, health = null, depth = "", appVersion = "", createdAt = new Date() } = {}) {
  const lines = [
    "Retake tanı raporu (görsel, dosya adı veya klasör yolu içermez)",
    `Zaman: ${createdAt.toISOString()}`,
  ];
  if (appVersion) lines.push(`Site: ${scrub(appVersion)}`);
  if (depth) lines.push(`Seçilen derinlik: ${scrub(depth)}`);
  const timing = describeUltraTiming(headers["x-retake-ultra-timing"], headers["browser-redraw-seconds"]);
  if (timing) lines.push(timing);
  const reasons = String(headers["x-retake-extra-search-reasons"] || "").split(",").filter(Boolean);
  const names = {identity:"kimlik hedefi",border:"yüz kenarı",tone:"renk tonu",grain:"cilt dokusu",detail:"ayrıntı",light:"ışık","reference-appearance":"referans alt yüz uyumu"};
  const counts = new Map();
  for (const reason of reasons.slice(0, 12)) {
    if (Object.hasOwn(names, reason)) counts.set(reason, (counts.get(reason) || 0) + 1);
  }
  if (counts.size) {
    lines.push("Ek arama nedenleri: " + Array.from(counts, ([reason, count]) =>
      count > 1 ? `${names[reason]} × ${count}` : names[reason]).join(" · "));
  }
  if (headers["browser-redraw-recovery"] === "comparison-only:low-identity-plateau") lines.push("Deneysel alternatif: düşük kimlik durgunluğundan sonra ücretsiz yerel yeniden çizim. Yalnız karşılaştırma; önceki sonuç otomatik değiştirilmedi.");
  const plateau = describePlateauShadow(headers["x-retake-ultra-plateau-shadow"]);
  if (plateau) lines.push(plateau);
  const adaptiveRounds = describeAdaptiveRounds(headers["x-retake-adaptive-rounds"]);
  if (adaptiveRounds) lines.push(adaptiveRounds);
  const searchStop = headers["x-retake-ultra-search-stop"];
  if (searchStop === "verified-convergence") lines.push("Arama: kimlik ve görsel eşikler sağlandı; yakınsama ile durduruldu.");
  else if (searchStop === "input-already-matching") lines.push("Arama: giriş yüzü zaten referans düzeyindeydi ve hiçbir aday kimliği anlamlı değiştirmedi; kalan turlar atlandı.");
  else if (searchStop === "identity-level-reached") lines.push("Arama: kimlik kişinin kendi fotoğraflarının düzeyine ulaştı ve 4 turdur değişmedi; kalan turlar atlandı.");
  else if (searchStop === "experimental-low-plateau") lines.push("Arama: açık deneysel yerel alternatif tercihiyle en az 12 doğrulanmış turdan sonra düşük kimlikte kalan grid atlandı. İnce ayar ve finalist kontrolleri korunur; alternatif üretim ayrı değerlendirilir.");
  else if (searchStop === "adaptive-plateau") lines.push("Arama: deneysel uyarlamalı tur bütçesi açık; son turlar anlamlı kazanım getirmediği için kalan grid atlandı. İnce ayar, gerçekçilik ve finalist kontrolleri korunur.");
  else if (searchStop === "grid-complete") lines.push("Arama: planlanan varyasyonlar tamamlandı.");
  else if (searchStop === "search-budget") lines.push("Arama: yeni tur başlatma süresi doldu.");
  else if (searchStop === "grid-or-budget") lines.push("Arama: varyasyon listesi veya süre bütçesi tamamlandı.");
  const adaptiveProfile = describeAdaptiveProfile(headers["x-retake-adaptive-profile"]);
  if (adaptiveProfile) lines.push(adaptiveProfile);
  if (headers["x-retake-identity-sufficient"] === "no") lines.push("Kimlik: seçilen aday arama hedefinin altında kaldı.");
  const identityLimit = describeIdentityLimit(headers["x-retake-identity-limit"]);
  if (identityLimit) lines.push(identityLimit);
  const correction = describeSelfCorrection(headers["x-retake-self-correction"]);
  if (correction) lines.push(correction);
  const correctionRun = describeSelfCorrectionRun(headers["x-retake-self-correction-run"]);
  if (correctionRun) lines.push(correctionRun);
  const holdout = describeCalibrationHoldout(headers["x-retake-calibration-holdout"]);
  if (holdout) lines.push(holdout);
  const inputIdentity = describeInputIdentity(headers["x-retake-input-identity"], headers["x-retake-similarity-before"],
    headers["x-retake-identity-photo-level"]);
  if (inputIdentity) lines.push(inputIdentity);
  const nextStep = recommendNextStep(headers, health);
  if (nextStep) lines.push(nextStep);
  else {
    const caution = redrawCaution(headers, health);
    if (caution) lines.push(caution);
  }
  const engineGate = describeEngineHeadGate(headers);
  if (engineGate) lines.push(engineGate);
  if (headers["browser-redraw-measurement-scope"] === "engine-before-browser") lines.push("Yeniden çizim kalite ölçümleri motor adayına aittir; tarayıcı birleştirmesi veya kimlik pekiştirmesi sonrası nihai piksel ölçümü değildir.");
  if (headers["browser-chain"] === "redraw-polish" && (headers["browser-redraw-upstream-native-proof"] || headers["browser-redraw-native-proof"])) {
    lines.push("PNG koruma kanıtı yalnız ara yeniden çizime aittir; kimlik pekiştirmesi sonrası nihai piksel eşitliği bu kanıtla doğrulanmaz.");
  }
  const coverage = describeReferenceCoverage(headers["browser-redraw-reference-coverage"]);
  if (coverage) lines.push(coverage);
  const redrawCheck = describeRedrawCheck(headers);
  if (redrawCheck) lines.push(redrawCheck);
  const repair = describeToneRepair(headers["x-retake-redraw-tone-repair"]);
  if (repair) lines.push(repair);
  const redrawTone = describeRedrawTone(headers["x-retake-redraw-tone"]);
  if (redrawTone) lines.push(redrawTone);
  const protectedFaces = describeProtectedFaces(headers["x-retake-redraw-protected-faces"]);
  if (protectedFaces) lines.push(protectedFaces);
  const transitions = describeTransitions(headers["x-retake-redraw-transitions"]);
  if (transitions) lines.push(transitions);
  const pose = describePose(headers["x-retake-redraw-pose"]);
  if (pose) lines.push(pose);
  const gaze = describeGaze(headers["x-retake-redraw-gaze"]);
  if (gaze) lines.push(gaze);
  const light = describeLight(headers["x-retake-redraw-light"]);
  if (light) lines.push(light);
  const proportions = describeProportions(headers["x-retake-redraw-proportions"]);
  if (proportions) lines.push(proportions);
  const finalGeometry = describeFinalNativeGeometry(headers);
  if (finalGeometry) lines.push(finalGeometry);
  const outside = describeRedrawOutside(headers);
  if (outside) lines.push(outside);
  const multiMetric = describeMultiMetric(headers["x-retake-redraw-multi-metric"]);
  if (multiMetric) lines.push(multiMetric);
  const rescale = describeRescaleShadow(headers["x-retake-redraw-rescale-shadow"]);
  if (rescale) lines.push(rescale);
  else {
    // R58: a redraw that delivered nothing has no result headers; its evidence is in /health.
    const evidence = health && typeof health === "object" ? health.last_redraw_evidence : null;
    if (!headers["x-retake-edit-mode"] && evidence && typeof evidence === "object" && evidence.outcome === "head-size") {
      const late = describeRescaleShadow(evidence.rescale_shadow);
      lines.push("Son yeniden çizim hiçbir aday teslim etmedi (bütün başlar ölçek dışı)."
        + (late ? " " + late : ""));
    }
  }
  const workerTiming = describeRedrawWorkerTiming(headers["x-retake-redraw-worker-timing"] || headers["browser-redraw-worker-timing"]);
  if (workerTiming) lines.push(workerTiming);
  const stageTiming = describeStageTiming(headers["x-retake-stage-timing"]);
  if (stageTiming) lines.push(stageTiming);
  const compositeTiming = describeCompositeTiming(headers["x-retake-composite-timing"]);
  if (compositeTiming) lines.push(compositeTiming);
  const rerun = describeRerun(headers["x-retake-rerun"]);
  if (rerun) lines.push(rerun);
  const resources = describeResources(headers["x-retake-resources"]);
  if (resources) lines.push(resources);
  const stageResources = describeStageResources(headers["x-retake-stage-resources"]);
  if (stageResources) lines.push(stageResources);
  const memoryBudget = describeMemoryBudget(headers["x-retake-memory-budget"]);
  if (memoryBudget) lines.push(memoryBudget);
  const multiObjective = describeMultiObjective(headers["x-retake-multi-objective"]);
  if (multiObjective) lines.push(multiObjective);
  const anatomyFirst = describeAnatomyFirst(headers["x-retake-anatomy-first"]);
  if (anatomyFirst) lines.push(anatomyFirst);
  const identityMethod = describeIdentityMethod(headers["x-retake-identity-method"]);
  if (identityMethod) lines.push(identityMethod);
  const referenceQuality = describeReferenceQuality(headers["x-retake-reference-quality"]);
  if (referenceQuality) lines.push(referenceQuality);
  const hairMatch = describeHairMatch(headers["x-retake-hair-match"]);
  if (hairMatch) lines.push(hairMatch);
  const restoration = describeRestorationIdentity(headers["x-retake-restoration-identity"]);
  if (restoration) lines.push(restoration);
  const generativeLine = describeGenerative(headers);
  if (generativeLine) lines.push(generativeLine);
  const orchestration = describeOrchestration(health && typeof health === "object" ? health.orchestration : null);
  if (orchestration) lines.push(orchestration);
  const relative = relativeIdentity(headers["x-retake-similarity"], headers["x-retake-identity-photo-level"]);
  if (relative !== null) {
    lines.push(`${redrawIdentityScope(headers) ? "Motor adayının kimliği" : "Kimlik"} kendi fotoğraflarına göre: %${relative} (%100 = kişinin kendi fotoğraflarının ortak kimliğe tipik benzerliği; ` +
      "farklı fotoğraflar arasında kosinüs 0,99'a ulaşılmaz).");
  }
  const fluxFailure = {
    "gpu-memory": "yetersiz GPU belleği", "windows-native-crash": "Windows işlem çökmesi",
    "dependency": "eksik veya yüklenemeyen bağımlılık", "cuda-runtime": "CUDA çalışma hatası",
    "host-memory": "sistem belleği veya sanal bellek yetersiz", "gpu-capability": "GPU BF16/CUDA desteği yetersiz",
    "model-files": "model dosyaları eksik veya okunamıyor",
    "timeout": "zaman aşımı", "launch-failed": "işlem başlatılamadı", "invalid-result": "geçersiz çıktı",
    "worker-input": "girdi hazırlığı", "worker-load": "model yükleme",
    "worker-inference": "görsel üretimi", "worker-output": "çıktı kaydı",
    "worker-failed": "işlem hatası", "cooldown": "önceki hatadan sonra bekleme süresi"
  };
  const failure = headers["x-retake-flux-failure"];
  const fluxRetry = headers["x-retake-flux-retry"];
  const errorClass = /^[A-Za-z_][A-Za-z0-9_.]{0,79}$/.test(headers["x-retake-flux-error-class"] || "")
    ? ` (hata türü: ${headers["x-retake-flux-error-class"]})` : "";
  if (Object.hasOwn(fluxFailure, failure)) {
    const retried = fluxRetry === "failed" ? "bu işte bir kez daha denendi, yine başarısız"
      : fluxRetry === "attempted" ? "bu işte bir kez daha denendi"
      : "bu işte yeniden denenmedi";
    lines.push(`Yerel FLUX: ${fluxFailure[failure]}${errorClass}; ${retried}.`);
  } else if (fluxRetry === "recovered") {
    lines.push("Yerel FLUX: ilk deneme hata verdi; bu işteki ikinci deneme çalıştı.");
  }
  const fluxTime = /^launches:(\d{1,3}),seconds:(\d{1,5})$/.exec(headers["x-retake-flux-time"] || "");
  if (fluxTime && Number(fluxTime[1]) > 0) {
    lines.push(`Yerel FLUX süresi: ${fluxTime[1]} çalıştırma · ${fluxTime[2]} sn`);
  }
  const unverified = describeUnverifiedRounds(headers["x-retake-ultra-unverified"]);
  if (unverified) lines.push(unverified);
  const extraStop = {
    "no-gain": "Ek arama: aynı nedenle art arda iki denemede kazanım olmadı; kalan ek finalistler atlandı.",
    "time": "Ek arama: başlatma süresi doldu.",
    "no-plan": "Ek arama: denenmemiş uygun aday kalmadı."
  }[headers["x-retake-extra-search-stop"]];
  if (extraStop) lines.push(extraStop);
  lines.push(...describeWeakSpots(headers));
  const budget = describeStepBudget(headers);
  if (budget) lines.push(...budget);
  const rim = RIM_STAGES[headers["x-retake-rim-stage"]];
  if (rim) lines.push(`Yüz konturu: ${rim}.`);
  const worker = /^timeouts:(\d{1,2}),recovered:(\d{1,3}),duplicate-skips:(\d{1,2})$/.exec(
    headers["x-retake-realism-worker"] || "");
  if (worker && worker.slice(1).some(value => Number(value) > 0)) {
    const [, timeouts, recovered, skipped] = worker;
    lines.push(`Gerçekçilik süreci: ${timeouts} zaman aşımı · ${recovered} kurtarılan aday · ${skipped} tekrar atlandı.`);
  }
  const realismStop = headers["x-retake-ultra-realism-stop"];
  if (realismStop === "input-matched-convergence") {
    lines.push("Gerçekçilik: giriş yüzü zaten referans düzeyindeydi; ölçülen beş görsel kontrol yüksekti ve son finalistler kazanım getirmedi, kalanlar atlandı.");
  } else if (realismStop === "identity-level-convergence") {
    lines.push("Gerçekçilik: kimlik fotoğraf düzeyindeydi ve doğallık yüksekti; son finalistler kazanım getirmedi, kalanlar atlandı.");
  } else if (realismStop === "worker-launch-error") {
    lines.push("Yerel gerçekçilik süreci başlatılamadı. İş diğer adaylarla sürdü.");
  } else if (realismStop === "worker-crash") {
    lines.push("Yerel gerçekçilik süreci rapor üretemeden kapandı. İş diğer adaylarla sürdü.");
  }
  const realismCrash = describeRealismCrash(headers["x-retake-realism-crash"]);
  if (realismCrash) lines.push(realismCrash);
  const realismReload = describeRealismReload(headers["x-retake-realism-reload"]);
  if (realismReload) lines.push(realismReload);
  const realism = describeRealismDiagnostics(headers);
  if (realism) lines.push(realism);
  const provenance = describeRealismProvenance(headers);
  if (provenance) lines.push(provenance);
  for (const line of describePhotoProfile(headers)) lines.push(line);
  const evidence = summarizeQualityEvidence(headers);
  if (evidence) lines.push(evidence);
  const finishingFloor=headers["x-retake-finishing-floor"];
  if(typeof finishingFloor==="string" && /^-?\d(?:\.\d{1,4})?$/.test(finishingFloor)) {
    const floor=Number(finishingFloor);
    if(Number.isFinite(floor)&&floor>=-1.004&&floor<=1)
      lines.push("Son düzenleme ortak kosinüs alt sınırı: "+floor.toFixed(4).replace(".",",")+" (yüzde değil)");
  }
  const reuse=describeIdentityScoreCache(headers["x-retake-identity-score-cache"]);
  if(reuse)lines.push(reuse);
  const resultRevision = validQualityRevision(headers["x-retake-quality-revision"]);
  const currentRevision = validQualityRevision(health?.quality_revision);
  lines.push(`Sonucu üreten kalite sürümü: ${resultRevision || "doğrulanamadı (eski motor veya sonuç)"}`);
  if (currentRevision) lines.push(`Şu an bağlı motorun kalite sürümü: ${currentRevision}`);
  if (resultRevision && currentRevision && resultRevision !== currentRevision) {
    lines.push("Not: Sonuç farklı bir motor sürümünde üretildi; güncel motor durumu bu sonucun kanıtı değildir.");
    if (revisionOrder(resultRevision) < revisionOrder(currentRevision)) {
      lines.push("Bu sonuç eski sürümle üretildiği için yeni sürümün tanıları raporda yok; görmek için fotoğrafı güncel motorla yeniden işleyin.");
    }
  }
  const finished = describeResultAge(headers["x-retake-finished-at"], createdAt);
  if (finished) lines.push(finished);
  lines.push("", "Sonuç ölçümleri:");
  for (const [name, value] of Object.entries(headers)) {
    if (SECRET_NAME.test(name)) continue;
    lines.push(`${scrub(name)}: ${scrub(value)}`);
  }
  const summary = healthSummary(health);
  if (Object.keys(summary).length) {
    lines.push("", "Motor durumu:");
    for (const [key, value] of Object.entries(summary)) lines.push(`${key}: ${value}`);
  }
  return lines.join("\n");
}


const HARD_INPUT = /\b(small-face|turned|profile)\b/;

/**
 * R43: what to do next. Face swapping keeps the input's head, so on a small or
 * turned face it stops short of the person; redrawing the head (the free local
 * "Kişiyi baştan çiz" mode) is the next step. Returns "" when nothing applies.
 */
export function recommendNextStep(headers = {}, health = null) {
  if (headers["x-retake-edit-mode"] === "generative" || headers["browser-chain"] === "redraw-polish") return "";
  if (String(headers["browser-route"] || "").startsWith("redraw-")) return "";
  // R55: a close, frontal, large face is not limited by the input's head, and
  // redrawing it is where the giant head came from (16 Dec selfie).
  if (!HARD_INPUT.test(String(headers["browser-input-assessment"] || "")) && closeFrontalFace(headers)) return "";
  const providers = health?.generative?.providers;
  const local = providers && typeof providers === "object" && Object.hasOwn(providers, "local");
  const anyProvider = providers && typeof providers === "object" && Object.keys(providers).length > 0;
  if (!anyProvider) return "";
  const mode = local ? "“Kişiyi baştan çiz” → “Bu bilgisayar (ücretsiz)”, 4 aday, “Sonra Retake ile yüz kimliğini pekiştir” açık, derinlik Standart"
    : "“Kişiyi baştan çiz”";
  const relative = relativeIdentity(headers["x-retake-similarity"], headers["x-retake-identity-photo-level"]);
  const short = headers["x-retake-identity-sufficient"] === "no" || (relative !== null && relative < 97);
  const hard = HARD_INPUT.test(String(headers["browser-input-assessment"] || ""));
  const naturalness = Number(headers["x-retake-naturalness"]);
  const unnatural = Number.isFinite(naturalness) && naturalness < 85;
  if (!short && !unnatural) return "";
  const why = hard ? "giriş yüzü küçük veya dönük; yüz değiştirme girişteki kafayı koruduğu için burada sınırına ulaştı"
    : unnatural ? "yüz değiştirme görsel doğallıkta sınırına ulaştı"
    : "yüz değiştirme kimlik hedefine ulaşamadı";
  const score = relative !== null ? ` (%${relative})` : "";
  return `Önerilen sonraki adım: ${mode}. Neden: ${why}${score}; kafa bölgesini referanslardan yeniden çizmek bu sınırı aşar.`;
}

// R55: the 16 Dec close-up selfie (face about 360x403 px, frontal) was
// advised to redraw; the redraw drew the head 2.3x. A face this close is
// already at the person's scale, so the identity gap is not the input head.
export const CLOSE_FACE_PX = 300;

/**
 * {face, view, source} when the measurements say the chosen face is large and
 * frontal, else null. Evidence: the engine's photo profile (face edge px and
 * pose view) or the browser's own input assessment ("ok" = no small, turned
 * or profile reason). Unmeasured is not evidence either way.
 */
export function closeFrontalFace(headers = {}) {
  const profile = profileFields(headers["x-retake-photo-profile"]);
  if (profile && profile.status === "ok" && profile.pose && profile.pose !== "unmeasured") {
    const view = profile.pose.split(":")[0];
    const face = Number(profile.face);
    if (view === "frontal" && Number.isFinite(face) && face >= CLOSE_FACE_PX) return { face, view, source: "profile" };
    if (view !== "frontal" || (Number.isFinite(face) && face < CLOSE_FACE_PX)) return null;
  }
  if (/^ok\b/.test(String(headers["browser-input-assessment"] || ""))) return { face: null, view: "frontal", source: "browser" };
  return null;
}

/** R55: why redraw is not suggested for this result (report and redraw note). */
export function redrawCaution(headers = {}, health = null) {
  if (headers["x-retake-edit-mode"] === "generative" || headers["browser-chain"] === "redraw-polish") return "";
  const providers = health?.generative?.providers;
  if (!providers || typeof providers !== "object" || !Object.keys(providers).length) return "";
  if (HARD_INPUT.test(String(headers["browser-input-assessment"] || ""))) return "";
  const close = closeFrontalFace(headers);
  if (!close) return "";
  const relative = relativeIdentity(headers["x-retake-similarity"], headers["x-retake-identity-photo-level"]);
  const short = headers["x-retake-identity-sufficient"] === "no" || (relative !== null && relative < 97);
  const naturalness = Number(headers["x-retake-naturalness"]);
  if (!short && !(Number.isFinite(naturalness) && naturalness < 85)) return "";
  const size = close.face ? ` (yüz ${close.face} px)` : "";
  return `Yeniden çizim önerilmiyor: yüz yakın ve önden${size}; yüz değiştirme kafayı zaten fotoğraf ölçeğinde tutuyor, `
    + "baştan çizim bu fotoğrafta kafa ölçeğini bozabilir. Kimlik için hedefe poz ve ışıkça yakın referanslar denenebilir.";
}

/** R55: the engine's own head-size check of a local redraw. */
export function describeEngineHeadGate(headers = {}) {
  const gate = String(headers["x-retake-redraw-engine-gate"] || "");
  const match = /^(measured|unmeasured:[a-z-]{1,24});((?:[a-z]+:\d{1,2},?){1,3})$/.exec(gate);
  if (!match) return "";
  const counts = Object.fromEntries(match[2].split(",").filter(Boolean).map(part => part.split(":")).map(([k, v]) => [k, Number(v)]));
  const scales = String(headers["x-retake-redraw-engine-scales"] || "");
  const shown = /^(na|\d\.\d{2})(,(na|\d\.\d{2})){0,5}$/.test(scales) ? ` (ölçekler ${scales.replaceAll("na", "ölçülmedi")})` : "";
  if (match[1] !== "measured") return `Motorun baş ölçeği kontrolü: fotoğraftaki yüz ölçülemedi, karar tarayıcı kontrolüne bırakıldı${shown}.`;
  return `Motorun baş ölçeği kontrolü: ${counts.passed ?? 0} aday geçti, ${counts.rejected ?? 0} aday ölçek dışı, `
    + `${counts.unmeasured ?? 0} aday ölçülemedi${shown}.`;
}

const TONE_WORDS = { redder: "kırmızıya", greener: "yeşile", yellower: "sarıya", bluer: "maviye" };

/** R60 (Package H): skin tone drift of the redrawn face against the photo's own
 * face skin (Lab a: + red, b: + yellow); the correction is an experimental flag. */
export function describeToneRepair(value) {
  const reasons = {off:"deneysel düzeltme kapalı", "not-needed":"düzeltme gerekmiyor", "out-of-range":"ölçüm güvenli düzeltme aralığı dışında",
    accepted:"yeni motor pikselleri yeniden kimlik ve baş ölçeği kontrolünden geçti",
    unmeasured:"kanıt yetersiz; önceki aday korundu", tone:"ton iyileşmedi; önceki aday korundu",
    protected:"korunan piksel farkı; önceki aday korundu", geometry:"baş ölçeği doğrulanmadı; önceki aday korundu",
    identity:"kimlik skoru düştü; önceki aday korundu", error:"doğrulama hatası; önceki aday korundu"};
  const m = /^v1;status=([a-z-]+)$/.exec(String(value||""));
  return m && Object.hasOwn(reasons,m[1]) ? "Ten rengi onarımı (motor): "+reasons[m[1]]+". Tarayıcı sonrası nihai ölçüm değildir." : "";
}

export function describeRedrawTone(value) {
  const text = String(value || "");
  const status = /^v1;status=([a-z:-]{1,40}|error:[A-Za-z]{1,40})$/.exec(text);
  if (status) return `Yeniden çizilen yüzün ten rengi: ölçülemedi (${status[1]}).`;
  const match = /^v1;da=([+-]\d{1,3}\.\d);db=([+-]\d{1,3}\.\d);shift=(none|redder|greener|yellower|bluer);applied=([01])(?:;after=([+-]\d{1,3}\.\d)\/([+-]\d{1,3}\.\d))?$/.exec(text);
  if (!match) return "";
  const drift = match[3] === "none" ? "belirgin kayma yok" : `${TONE_WORDS[match[3]]} kaymış`;
  const fix = match[4] === "1"
    ? `düzeltildi (deneysel bayrak), düzeltme sonrası a ${match[5]}, b ${match[6]}`
    : "düzeltme uygulanmadı (deneysel bayrak kapalı)";
  return `Yeniden çizilen yüzün ten rengi (fotoğraftaki yüzün cildine göre, Lab): a ${match[1]}, b ${match[2]}, ${drift}; ${fix}.`;
}

const ZONE_WORDS = { top: "saç çizgisi", left: "sol yan (kulak/yanak)", right: "sağ yan (kulak/yanak)", bottom: "çene-boyun" };

/** R64 (report only): colour step at the redrawn head's edge per zone, and grain, against the photo. */
export function describeTransitions(value) {
  const text = String(value || "");
  const status = /^v1;status=([a-z:-]{1,40}|error:[A-Za-z]{1,40})$/.exec(text);
  if (status) return `Baş kenarındaki geçişler: ölçülemedi (${status[1]}).`;
  const match = /^v1;top=(na|\d{1,3}\.\d);left=(na|\d{1,3}\.\d);right=(na|\d{1,3}\.\d);bottom=(na|\d{1,3}\.\d);worst=(top|left|right|bottom);texture=(na|\d\.\d{2})$/.exec(text);
  if (!match) return "";
  const zones = ["top", "left", "right", "bottom"].map((zone, index) => {
    const seam = match[index + 1];
    return `${ZONE_WORDS[zone]} ${seam === "na" ? "ölçülmedi" : seam}`;
  }).join(", ");
  let grain = "doku ölçülmedi";
  if (match[6] !== "na") {
    const ratio = Number(match[6]);
    const word = ratio < 0.8 ? "fotoğraftan pürüzsüz (yapay görünebilir)" : ratio > 1.25 ? "fotoğraftan pürüzlü" : "fotoğrafla benzer";
    grain = `kenardaki cilt dokusu ${match[6]} kat, ${word}`;
  }
  return `Baş kenarındaki geçişler (fotoğrafa göre renk sıçraması, Lab; 0 = fark yok; yalnız rapor): ${zones}; en belirgin: ${ZONE_WORDS[match[5]]}; ${grain}.`;
}

/**
 * R69: whether the pixels outside the redrawn head stayed the photo's own.
 * The engine proves its copy (`x-retake-redraw-outside`); the browser says
 * whether it pasted the head into the photo at its own resolution.
 */
/** Final decoded native PNG, not the motor's candidate. Geometry is advisory. */
export function finalNativeGeometryEvidence(width,height,scale) {
  if (!Number.isInteger(width)||!Number.isInteger(height)||width<=0||height<=0||width*height>64_000_000)
    return "v1;status=unmeasured";
  return `v1;size=${width}x${height};scale=${Number.isFinite(scale)&&scale>0&&scale<100?scale.toFixed(3):"na"}`;
}

export function describeFinalNativeGeometry(headers={}) {
  if (headers["browser-redraw-native-output"]!=="verified-native" || headers["browser-chain"]==="redraw-polish") return "";
  const value=headers["browser-redraw-final-geometry"];
  const m=/^v1;size=(\d{1,8})x(\d{1,8});scale=(na|\d{1,2}\.\d{3})$/.exec(String(value||""));
  if (!m || Number(m[1])*Number(m[2])>64_000_000 || Number(m[1])<=0 || Number(m[2])<=0)
    return "Nihai PNG geometrisi: ölçülemedi; ArcFace nihai PNG'de ölçülmedi.";
  const scale=Number(m[3]);
  return `Nihai PNG geometrisi: ${m[1]}×${m[2]} px; baş ölçeği ${Number.isFinite(scale)&&scale>0?scale.toFixed(3)+"×":"ölçülemedi"} (tarayıcıda yeniden ölçüldü). ArcFace nihai PNG'de ölçülmedi.`;
}

export function redrawIdentityScope(headers={}) {
  return headers["browser-redraw-measurement-scope"]==="engine-before-browser"
    ? "kimlik skoru: motor adayı (nihai PNG doğrulanmadı)" : "";
}

export function describeRedrawOutside(headers = {}) {
  if (headers["x-retake-edit-mode"] !== "generative" || headers["x-retake-generative-provider"] !== "local") return "";
  const parts = [];
  const outside = String(headers["x-retake-redraw-outside"] || "");
  const measured = /^v1;candidates=(\d{1,2});changed=(\d{1,9});max=(\d{1,3})$/.exec(outside);
  const status = /^v1;status=([a-z:-]{1,40}|error:[A-Za-z]{1,40})$/.exec(outside);
  if (measured) {
    parts.push(measured[2] === "0"
      ? `motorun kopyasında baş kutusu dışında hiçbir piksel değişmedi (${measured[1]} aday)`
      : `motorun kopyasında baş kutusu dışında ${measured[2]} piksel değişti (en büyük fark ${measured[3]}/255); bu kural ihlali`);
  } else if (status) {
    parts.push(`motor kutu dışını ölçemedi (${status[1]})`);
  } else {
    parts.push("motor kutu dışını ölçmedi (motor r69'dan eski olabilir)");
  }
  const native = String(headers["browser-redraw-native"] || "");
  const plan = /^(replace|compare|error);factor=(\d\.\d{3});faces=(\d)$/.exec(native);
  const off = /^off:([a-z-]{1,20})$/.exec(native);
  if (plan?.[1] === "replace") {
    parts.push("sonuç fotoğrafın kendi çözünürlüğünde; yalnız yeniden çizilen baş yerleştirildi");
  } else if (plan?.[1] === "compare") {
    parts.push(`fotoğraf motora ${plan[2]} kat küçültülerek gönderildi; varsayılan sonuç bu küçük kopya (dışı yeniden kodlandı), tam çözünürlüklü karşılaştırma görünümü eklendi, varsayılan olması karşılaştırmanı bekliyor`);
  } else if (plan?.[1] === "error") {
    parts.push("tam çözünürlüklü yerleştirme denendi ama oluşturulamadı; sonuç motorun kopyası");
  } else if (off) {
    parts.push(off[1] === "no-box" ? "tam çözünürlüklü yerleştirme yapılmadı (motor baş kutusunu bildirmedi)"
      : `tam çözünürlüklü yerleştirme yapılmadı (${off[1]}); sonuç motorun kopyası`);
  }
  const proof = /^v1;checked=(\d{1,9});changed=(\d{1,9});max=(\d{1,3})$/.exec(String(headers["browser-redraw-native-proof"]||""));
  const output = headers["browser-redraw-native-output"];
  const valid = proof && Number(proof[1])>0 && Number(proof[1])<=64_000_000 &&
    Number(proof[2])<=Number(proof[1]) && Number(proof[3])<=255 &&
    ((Number(proof[2])===0)===(Number(proof[3])===0));
  if (valid && Number(proof[2])===0 && output!=="engine-copy") {
    parts.push(`nihai PNG'nin ${proof[1]} korunan pikseli çözümlenerek doğrulandı; fark 0`);
  } else if (valid && Number(proof[2])>0) {
    parts.push(`nihai PNG koruma kontrolü başarısız (${proof[2]} piksel); bu yerleştirme teslim edilmedi`);
  } else if (headers["browser-redraw-native-proof"] || plan?.[1]==="replace" || output==="verified-native") {
    parts.push("nihai PNG piksel eşitliği doğrulanmadı");
  }
  if (output==="engine-copy") parts.push("seçili çıktı motor kopyası; orijinal çözünürlükte piksel eşitliği kanıtı değildir");
  if (output==="verified-native" && plan?.[1]==="compare") parts.push("seçili çıktı doğrulanmış tam çözünürlük karşılaştırması");
  return `Maske dışı koruma: ${parts.join("; ")}.`;
}

/** R68 (report only): face width/height and eye span of each delivered candidate against the photo. */
export function describeProportions(value) {
  const text = String(value || "");
  const status = /^v1;status=([a-z:-]{1,40}|error:[A-Za-z]{1,40})$/.exec(text);
  if (status) return `Yüz oranları (fotoğrafa göre): ölçülemedi (${status[1]}).`;
  const match = /^v1;photo=\d\.\d{2},(?:na|\d\.\d{2})((?:;\d:(?:na|\d{1,2}\.\d{2},(?:na|[+-]\d\.\d{2}))){0,6})$/.exec(text);
  if (!match) return "";
  const rows = match[1] ? match[1].slice(1).split(";").map(row => {
    const [number, rest] = row.split(":");
    if (rest === "na") return `${number}. aday ölçülmedi`;
    const [aspect, eyes] = rest.split(",");
    const notes = [];
    if (Number(aspect) >= 1.08) notes.push(`yüz ${aspect} kat daha geniş/kısa`);
    if (Number(aspect) <= 0.92) notes.push(`yüz ${aspect} kat daha dar/uzun`);
    if (eyes !== "na" && Math.abs(Number(eyes)) >= 0.04) notes.push(`gözler ${Number(eyes) > 0 ? "daha aralıklı" : "daha yakın"} (${eyes})`);
    return `${number}. aday ${notes.length ? notes.join(", ") : "fotoğrafa yakın"}`;
  }) : [];
  return `Yüz oranları (genişlik/yükseklik ve göz aralığı, fotoğrafa göre; yalnız rapor, baş ölçeği kapısı yalnız yüksekliğe bakar): ${rows.length ? rows.join("; ") : "aday ölçülmedi"}.`;
}

const CHECK_NAMES = { tone: "ten rengi", transitions: "baş kenarı", pose: "baş açısı/ifade", light: "ışık", proportions: "yüz oranları" };

/** R67: one line that gathers the delivered redraw's report-only checks (R60, R64,
 * R65, R66), so the reader sees which dimensions differ from the photo and
 * which were not measured. Decides nothing. */
// R78: tone, transition and light are measured only on the first engine
// candidate. Do not reuse them for a different candidate's visible pixels.
export function redrawCandidateEvidence(headers, rank) {
  const out = {...headers};
  if (rank !== 1) {
    for (const key of ["tone","tone-repair","eyewear-repair","transitions","light"]) delete out["x-retake-redraw-"+key];
  }
  return out;
}

function rankEvidence(value, rank) {
  if (rank===1) return String(value||"");
  const s=String(value||"");
  const parts=s.split(";");
  const found=parts.find(part=>part.startsWith(rank+":"));
  return found && parts[1]?.startsWith("photo=") ? parts.slice(0,2).join(";")+";1:"+found.slice(found.indexOf(":")+1) : "";
}

export function describeRedrawCheck(headers = {}) {
  if (headers["x-retake-edit-mode"] !== "generative" || headers["x-retake-generative-provider"] !== "local") return "";
  const rank = /^[1-6]$/.test(String(headers["browser-redraw-rank"]||"")) ? Number(headers["browser-redraw-rank"]) : 1;
  const values = {
    tone: String(headers["x-retake-redraw-tone"] || ""),
    transitions: String(headers["x-retake-redraw-transitions"] || ""),
    pose: rankEvidence(headers["x-retake-redraw-pose"],rank),
    light: String(headers["x-retake-redraw-light"] || ""),
    proportions: rankEvidence(headers["x-retake-redraw-proportions"],rank)
  };
  const flags = [];
  const unmeasured = [];
  const tone = /^v1;da=[+-]\d{1,3}\.\d;db=[+-]\d{1,3}\.\d;shift=(none|redder|greener|yellower|bluer);applied=([01])/.exec(values.tone);
  if (!tone) unmeasured.push(CHECK_NAMES.tone);
  else if (tone[1] !== "none" && tone[2] === "0") flags.push(`ten rengi ${TONE_WORDS[tone[1]]} kaymış`);
  const seam = /^v1;top=(na|\d{1,3}\.\d);left=(na|\d{1,3}\.\d);right=(na|\d{1,3}\.\d);bottom=(na|\d{1,3}\.\d);worst=(top|left|right|bottom);texture=(na|\d\.\d{2})$/.exec(values.transitions);
  if (!seam) unmeasured.push(CHECK_NAMES.transitions);
  else {
    const worst = seam[["top", "left", "right", "bottom"].indexOf(seam[5]) + 1];
    if (worst !== "na" && Number(worst) >= 4) flags.push(`${ZONE_WORDS[seam[5]]} kenarında renk sıçraması (${worst})`);
    if (seam[6] !== "na" && Number(seam[6]) < 0.8) flags.push("kenarda cilt fotoğraftan pürüzsüz");
    if (seam[6] !== "na" && Number(seam[6]) > 1.25) flags.push("kenarda cilt fotoğraftan pürüzlü");
  }
  const pose = /^v1;photo=[^;]+;1:(na|[+-]\d\.\d{2},[+-]\d{1,3}\.\d,[+-]\d\.\d{2},[+-]\d\.\d{2})(?:;|$)/.exec(values.pose);
  if (!pose || pose[1] === "na") unmeasured.push(CHECK_NAMES.pose);
  else {
    const [yaw, roll, mouth, height] = pose[1].split(",").map(Number);
    if (Math.abs(yaw) >= 0.05) flags.push(`baş fotoğraftan farklı yöne dönük (${pose[1].split(",")[0]})`);
    if (Math.abs(roll) >= 5) flags.push(`baş ${Math.abs(roll).toFixed(0)}° farklı eğik`);
    if (Math.abs(mouth) >= 0.05 || Math.abs(height) >= 0.04) flags.push("ifade (ağız) değişmiş");
  }
  const light = /^v1;side=([+-]\d{1,3}\.\d);dL=([+-]\d{1,3}\.\d);dside=([+-]\d{1,3}\.\d);dvert=[+-]\d{1,3}\.\d;dcontrast=([+-]\d{1,3}\.\d)$/.exec(values.light);
  if (!light) unmeasured.push(CHECK_NAMES.light);
  else {
    if (Math.abs(Number(light[2])) >= 6) flags.push(`yüz ${Number(light[2]) > 0 ? "daha aydınlık" : "daha karanlık"}`);
    if (Math.abs(Number(light[3])) >= 6) flags.push("yan ışık fotoğraftan farklı");
    if (Math.abs(Number(light[4])) >= 8) flags.push(Number(light[4]) > 0 ? "gölgeler daha derin" : "ışık daha düz");
  }
  const shape = /^v1;photo=[^;]+;1:(na|\d{1,2}\.\d{2},(?:na|[+-]\d\.\d{2}))(?:;|$)/.exec(values.proportions);
  if (!shape || shape[1] === "na") unmeasured.push(CHECK_NAMES.proportions);
  else {
    const [aspect, eyes] = shape[1].split(",");
    if (Number(aspect) >= 1.08 || Number(aspect) <= 0.92) flags.push(`yüz oranı değişmiş (${aspect} kat)`);
    if (eyes !== "na" && Math.abs(Number(eyes)) >= 0.04) flags.push("göz aralığı değişmiş");
  }
  // R76: gaze is an estimate; it adds a finding when measured but is not counted as a dimension.
  const gaze = /^v1;photo=([+-]\d\.\d{2});1:([+-]\d\.\d{2})(?:;|$)/.exec(rankEvidence(headers["x-retake-redraw-gaze"],rank));
  if (gaze && Math.abs(Number(gaze[2]) - Number(gaze[1])) >= 0.35) flags.push("bakış yönü fotoğraftan farklı (tahmin)");
  const measuredCount = Object.keys(CHECK_NAMES).length - unmeasured.length;
  if (!measuredCount) return `Otomatik kalite özeti (yeniden çizim): ölçülemedi (${unmeasured.join(", ")}); motor r66'dan eski olabilir.`;
  const found = flags.length ? `fotoğraftan farklı: ${flags.join(", ")}` : "ölçülen boyutlarda fotoğrafa yakın";
  const missing = unmeasured.length ? `; ölçülemeyen: ${unmeasured.join(", ")}` : "";
  return `Otomatik kalite özeti (teslim edilen yeniden çizim, yalnız rapor; kimlik puanı bunları içermez): ${found}${missing}.`;
}

/** R66 (report only): brightness, side light and shadow depth on the redrawn face against the photo. */
export function describeLight(value) {
  const text = String(value || "");
  const status = /^v1;status=([a-z:-]{1,40}|error:[A-Za-z]{1,40})$/.exec(text);
  if (status) return `Yüzdeki ışık (fotoğrafa göre): ölçülemedi (${status[1]}).`;
  const match = /^v1;side=([+-]\d{1,3}\.\d);dL=([+-]\d{1,3}\.\d);dside=([+-]\d{1,3}\.\d);dvert=([+-]\d{1,3}\.\d);dcontrast=([+-]\d{1,3}\.\d)$/.exec(text);
  if (!match) return "";
  const [side, dL, dside, dvert, dcontrast] = match.slice(1).map(Number);
  const from = Math.abs(side) < 6 ? "önden" : side > 0 ? "sağdan" : "soldan";
  const notes = [];
  if (Math.abs(dL) >= 6) notes.push(`yüz ${dL > 0 ? "daha aydınlık" : "daha karanlık"} (${match[2]})`);
  if (Math.abs(dside) >= 6) {
    notes.push(Math.sign(dside) === -Math.sign(side) && Math.abs(side) >= 6 && Math.abs(dside) < 2 * Math.abs(side)
      ? `yan ışık zayıf (${match[3]})` : `ışık yönü farklı (${match[3]})`);
  }
  if (Math.abs(dvert) >= 6) notes.push(`üst-alt ışık dengesi farklı (${match[4]})`);
  if (Math.abs(dcontrast) >= 8) notes.push(dcontrast > 0 ? `gölgeler daha derin (${match[5]})` : `ışık daha düz, gölgeler silik (${match[5]})`);
  return `Yüzdeki ışık (fotoğrafa göre, Lab L; yalnız rapor): fotoğrafta ışık ${from}; ${notes.length ? notes.join(", ") : "parlaklık, yön ve gölge fotoğrafa yakın"}.`;
}

/** R65 (report only): head turn, tilt and expression of each delivered candidate against the photo. */
export function describePose(value) {
  const text = String(value || "");
  const status = /^v1;status=([a-z:-]{1,40}|error:[A-Za-z]{1,40})$/.exec(text);
  if (status) return `Baş açısı ve ifade (fotoğrafa göre): ölçülemedi (${status[1]}).`;
  const match = /^v1;photo=([+-]\d\.\d{2}),([+-]\d{1,3}\.\d),(\d\.\d{2}),(-?\d\.\d{2})((?:;\d:(?:na|[+-]\d\.\d{2},[+-]\d{1,3}\.\d,[+-]\d\.\d{2},[+-]\d\.\d{2})){0,6})$/.exec(text);
  if (!match) return "";
  const rows = match[5] ? match[5].slice(1).split(";").map(row => {
    const [number, rest] = row.split(":");
    if (rest === "na") return `${number}. aday ölçülmedi`;
    const [yaw, roll, mouth, height] = rest.split(",").map(Number);
    const notes = [];
    if (Math.abs(yaw) >= 0.05) notes.push(`baş ${yaw > 0 ? "sağa" : "sola"} daha dönük`);
    if (Math.abs(roll) >= 5) notes.push(`${Math.abs(roll).toFixed(0)}° farklı eğik`);
    if (Math.abs(mouth) >= 0.05) notes.push(`ağız ${mouth > 0 ? "daha geniş" : "daha dar"}`);
    if (Math.abs(height) >= 0.04) notes.push(`göz-ağız mesafesi ${height > 0 ? "uzun" : "kısa"}`);
    return `${number}. aday ${notes.length ? notes.join(", ") : "fotoğrafa yakın"}`;
  }) : [];
  return `Baş açısı ve ifade (fotoğrafa göre, 5 yüz noktasından; yalnız rapor, seçimi değiştirmez): ${rows.length ? rows.join("; ") : "aday ölçülmedi"}.`;
}

/** R76: where the eyes look, estimated from the white around the iris (report only). */
export function describeGaze(value) {
  const text = String(value || "");
  const status = /^v1;status=([a-z:-]{1,40}|error:[A-Za-z]{1,40})$/.exec(text);
  if (status) return `Bakış yönü (fotoğrafa göre): ölçülemedi (${status[1]}).`;
  const match = /^v1;photo=([+-]\d\.\d{2})((?:;\d:(?:na|[+-]\d\.\d{2})){0,6})$/.exec(text);
  if (!match) return "";
  const where = value => value <= -0.25 ? "görüntünün sağına" : value >= 0.25 ? "görüntünün soluna" : "ileri (kameraya)";
  const photo = Number(match[1]);
  const rows = match[2] ? match[2].slice(1).split(";").map(row => {
    const [number, rest] = row.split(":");
    if (rest === "na") return `${number}. aday ölçülemedi`;
    const found = Number(rest);
    return Math.abs(found - photo) >= 0.35
      ? `${number}. aday ${where(found)} bakıyor, fotoğraftan farklı`
      : `${number}. aday fotoğrafa yakın`;
  }) : [];
  return `Bakış yönü (göz beyazının iris çevresindeki dağılımından tahmin; yalnız rapor, seçimi değiştirmez): fotoğrafta ${where(photo)}; ${rows.length ? rows.join("; ") : "aday ölçülmedi"}.`;
}

/** R62: other people's faces kept as the photo's own pixels in every candidate. */
export function describeProtectedFaces(value) {
  const text = String(value || "");
  const status = /^v1;status=(error:[A-Za-z]{1,40})$/.exec(text);
  if (status) return `Diğer kişilerin yüzleri: koruma çalışmadı (${status[1]}); adaylar üretildiği gibi.`;
  if (/^v1;faces=0;listed=\d{1,2}$/.test(text)) return "";
  const match = /^v1;faces=(\d{1,2});changed=(\d{1,3}\.\d(?:,\d{1,3}\.\d){0,7});restored=(\d{1,2})$/.exec(text);
  if (!match) return "";
  const changed = match[2].split(",").map(Number);
  const largest = Math.max(...changed).toFixed(1);
  const touched = Number(match[3]) > 0
    ? `yeniden çizim ${match[3]} adayda bu yüzlere dokunmuştu (en çok ortalama ${largest}/255 fark); fotoğrafın kendi pikselleri geri kondu`
    : "hiçbir aday bu yüzlere dokunmadı";
  return `Diğer kişilerin yüzleri (${match[1]} kişi) korundu: ${touched}.`;
}

const METRIC_NAMES = { identity: "kimlik", scale: "baş ölçeği", naturalness: "doğallık" };

/** R59 (shadow, changes no choice): which delivered candidate a choice on
 * identity, head scale and naturalness together would take. */
export function describeMultiMetric(value) {
  const text = String(value || "");
  const status = /^v1;status=([a-z:-]{1,40}|error:[A-Za-z]{1,40})$/.exec(text);
  if (status) return `Çok ölçütlü seçim (gölge, seçimi değiştirmez): ölçülemedi (${status[1]}).`;
  const head = /^v1;used=1;pick=(\d);agree=([01]);metrics=((?:identity|scale|naturalness)(?:,(?:identity|scale|naturalness)){0,2})((?:;\d:(?:na|\d\.\d{3}),(?:na|\d\.\d{2}),(?:na|\d{1,3}\.\d)){1,6})$/.exec(text);
  if (!head) return "";
  const metrics = head[3].split(",").map(name => METRIC_NAMES[name]).join(", ");
  const rows = head[4].slice(1).split(";").map(row => {
    const [index, rest] = row.split(":");
    const [identity, scale, natural] = rest.split(",").map(item => (item === "na" ? "ölçülmedi" : item));
    return { index: Number(index), identity, scale, natural };
  });
  const pick = rows.find(row => row.index === Number(head[1]));
  if (!pick) return "";
  const describe = row => `aday ${row.index} (kimlik ${row.identity}, baş ${row.scale}, doğallık ${row.natural})`;
  const verdict = head[2] === "1" ? "bugünkü seçimle aynı" : `bugünkü seçim ${describe(rows[0])}`;
  return `Çok ölçütlü seçim (gölge, seçimi değiştirmez; ölçütler: ${metrics}): ${describe(pick)} — ${verdict}.`;
}

/** R58 (shadow, changes no choice): oversized redrawn heads shrunk back to the
 * photo's scale, with head scale, identity and naturalness before > after. */
export function describeRescaleShadow(value) {
  const text = String(value || "");
  const status = /^v1;status=([a-z:-]{1,40}|error:[A-Za-z]{1,40})$/.exec(text);
  if (status) return `Küçültme deneyi (gölge, seçimi değiştirmez): ölçülemedi (${status[1]}).`;
  const num = "(na|\\d\\.\\d{1,3})";
  const item = new RegExp(`^(\\d):${num}>${num}@${num}>${num}(?:~(na|\\d{1,3}\\.\\d)>(na|\\d{1,3}\\.\\d))?$`);
  const parts = text.split(";");
  if (parts[0] !== "v1" || parts.length < 3 || parts.length > 12) return "";
  const shown = [];
  let better = null;
  let natural = null;
  for (const part of parts.slice(1)) {
    let match;
    if ((match = /^better=(\d{1,2})$/.exec(part))) better = Number(match[1]);
    else if ((match = /^natural=(\d{1,2})$/.exec(part))) natural = Number(match[1]);
    else if (/^\d:skip$/.test(part)) continue;
    else if ((match = item.exec(part))) {
      const na = value => (value === undefined || value === "na" ? "ölçülmedi" : value);
      shown.push(`aday ${match[1]} baş ${na(match[2])}→${na(match[3])}, kimlik ${na(match[4])}→${na(match[5])}`
        + (match[6] === undefined ? "" : `, doğallık ${na(match[6])}→${na(match[7])}`));
    } else return "";
  }
  if (better === null) return "";
  if (!shown.length) return "Küçültme deneyi (gölge, seçimi değiştirmez): ölçek dışı büyük baş yoktu.";
  return `Küçültme deneyi (gölge, seçimi değiştirmez): ${shown.join(" · ")}. `
    + `Ölçek sınırına dönüp kimliği seçilen adaydan yüksek kalan ve doğallığı düşmeyen: ${better}`
    + (natural === null ? "." : `; doğallığı düşmeyen: ${natural}.`);
}

const STAGE_NAMES = {
  references: "referanslar", identity: "kimlik geçişi", reinforce: "pekiştirme", appearance: "görünüm",
  composite: "birleştirme", realism: "fotogerçekçilik", measure: "ölçüm", refine: "ince ayar",
  "realism-final": "son fotogerçekçilik", extra: "ek finalist", judge: "NVIDIA jürisi",
  hold: "en az süre beklemesi", analysis: "fotoğraf analizi", generate: "aday üretimi"
};

const COMPOSITE_PART_NAMES = {
  blends: "ton ve referans karışımları", choose: "karışım seçimi (kimlik ölçümü)",
  geometry: "baş ve çene uyarlaması", rescue: "yedek kimlik adayları"
};

/**
 * R153 (report only): where the composite stage's time went, summed over every
 * round of the job (extra finalists included). Item counts are files built.
 */
export function describeCompositeTiming(value) {
  const text = String(value || "");
  if (!/^v1(;[a-z][a-z-]{0,23}=\d{1,6}\.\d(x\d{1,4})?(\/\d{1,6})?){1,12}$/.test(text)) return "";
  const parts = text.split(";").slice(1).map(part => {
    const match = /^([a-z][a-z-]*)=(\d+\.\d)(?:x(\d+))?(?:\/(\d+))?$/.exec(part);
    return match ? { key: match[1], seconds: Number(match[2]), rounds: match[3] ? Number(match[3]) : null,
      items: match[4] ? Number(match[4]) : null } : null;
  }).filter(part => part && COMPOSITE_PART_NAMES[part.key]);
  if (!parts.length) return "";
  const shown = parts.map(part => `${COMPOSITE_PART_NAMES[part.key]} ${Math.round(part.seconds)} sn`
    + (part.rounds ? ` ×${part.rounds}` : "") + (part.items !== null ? ` (${part.items} dosya)` : ""));
  return `Birleştirme adımının içi (motor ölçümü, tüm turların toplamı): ${shown.join(" · ")}.`;
}

/** R56 (Package B, report only): engine wall-clock seconds per stage. */
export function describeStageTiming(value) {
  const text = String(value || "");
  if (!/^v1(;[a-z][a-z-]{0,23}=\d{1,6}\.\d(x\d{1,4})?){1,20}$/.test(text)) return "";
  const fields = text.split(";").slice(1).map(part => {
    const [key, rest] = part.split("=");
    const [seconds, count] = rest.split("x");
    return { key, seconds: Number(seconds), count: count === undefined ? null : Number(count) };
  });
  const total = fields.find(field => field.key === "total");
  const queue = fields.find(field => field.key === "queue");
  const stages = fields.filter(field => STAGE_NAMES[field.key] && field.seconds >= 0.5);
  if (!total || stages.length === 0) return "";
  const shown = stages.slice(0, 8).map(field =>
    `${STAGE_NAMES[field.key]} ${Math.round(field.seconds)} sn${field.count > 1 ? ` ×${field.count}` : ""}`);
  return `Aşama süreleri (motor ölçümü): ${shown.join(" · ")} · toplam ${Math.round(total.seconds)} sn`
    + (queue ? `, işe başlama beklemesi ${queue.seconds.toFixed(1)} sn` : "")
    + ". Model yükleme ayrıca ölçülmedi (aşama süresinin içinde).";
}

const STAGE_BOUND = {
  gpu: "GPU yoğun", cpu: "CPU yoğun", memory: "sistem RAM dolu",
  wait: "GPU ve CPU düşük (model yükleme, disk, süreç başlatma veya tek çekirdek)",
  mixed: "karışık", few: "örnek az"
};

/** R103 (report only): resources filed per stage, with an estimated bottleneck. */
export function describeStageResources(value) {
  const text = String(value || "");
  if (/^v1;status=unmeasured/.test(text)) return "Aşama bazında kaynak kullanımı ölçülmedi.";
  if (!/^v1(;[a-z][a-z_-]{0,23}=[a-z0-9_:,.]{1,160}){1,20}$/.test(text)) return "";
  const shown = [];
  let idle = null;
  for (const part of text.split(";").slice(1)) {
    const [key, rest] = part.split("=");
    if (key === "gpu_idle") { idle = /^\d{1,3}$/.test(rest) ? Number(rest) : null; continue; }
    if (key === "samples" || key === "interval") continue;
    const fields = Object.fromEntries(rest.split(",").map(item => item.split(":")));
    const number = name => (/^\d{1,6}$/.test(fields[name] || "") ? Number(fields[name]) : null);
    const name = key === "between" ? "aşama dışı" : STAGE_NAMES[key];
    if (!name || !STAGE_BOUND[fields.bound] || fields.bound === "few") continue;
    const bits = [];
    const gpu = number("gpu"), gpuIdle = number("idle"), cpu = number("cpu");
    if (gpu !== null && gpu <= 100) bits.push(`GPU ort. %${gpu}` + (gpuIdle !== null && gpuIdle <= 100 ? ` (örneklerin %${gpuIdle}'inde boşta)` : ""));
    else bits.push("GPU ölçülmedi");
    if (cpu !== null && cpu <= 100) bits.push(`CPU %${cpu}`);
    shown.push(`${name}: ${bits.join(", ")} → ${STAGE_BOUND[fields.bound]}`);
    if (shown.length >= 6) break;
  }
  if (shown.length === 0) return "";
  return `Aşamalara göre kaynak (motor ölçümü; darboğaz bir tahmindir): ${shown.join(" · ")}.`
    + (idle !== null && idle <= 100 ? ` İş boyunca GPU örneklerinin %${idle}'i %20 kullanımın altında.` : "")
    + " CPU bütün çekirdeklerin ortalamasıdır; tek çekirdeğe bağlı bir yavaşlık düşük görünebilir.";
}

const MEMORY_STEP_NAMES = { facefusion: "FaceFusion", enhancer: "yüz iyileştirme", realism: "fotogerçekçilik", step: "diğer" };

/** R104: memory checkpoints before heavy steps (shadow unless the guard flag is on). */
export function describeMemoryBudget(value) {
  const text = String(value || "");
  if (!/^v1(;[a-z_]{1,24}=[a-z0-9_:,.-]{1,200}){1,20}$/.test(text)) return "";
  const fields = Object.fromEntries(text.split(";").slice(1).map(part => part.split("=")));
  const number = key => (/^\d{1,7}$/.test(fields[key] || "") ? Number(fields[key]) : null);
  if (fields.status === "no-heavy-step") return "";
  if (fields.status === "unmeasured") return "Bellek bütçesi ölçülmedi.";
  const checks = number("checks"), low = number("low"), threshold = number("threshold_ram");
  if (checks === null || low === null || low > checks || checks === 0) return "";
  const minRam = number("min_free_ram"), minCommit = number("min_free_commit");
  const lowest = [minRam !== null ? `en düşük boş RAM ${minRam} MB` : "boş RAM ölçülmedi",
    ...(minCommit !== null ? [`en düşük boş taahhüt (RAM + sayfa dosyası) ${minCommit} MB`] : [])].join(", ");
  const steps = String(fields.low_steps || "").split(",").map(item => item.split(":"))
    .filter(([key, count]) => MEMORY_STEP_NAMES[key] && /^\d{1,4}$/.test(count || ""))
    .map(([key, count]) => `${MEMORY_STEP_NAMES[key]} ×${count}`);
  if (low === 0) return `Bellek bütçesi: ${checks} ağır adımın hiçbirinde bellek eşiğin altına inmedi (${lowest}).`;
  const head = `${checks} ağır adımın ${low} tanesinde boş bellek eşiğin altındaydı`
    + (threshold !== null ? ` (RAM eşiği ${threshold} MB)` : "") + `; ${lowest}`;
  if (fields.mode === "guard") {
    const recovered = number("recovered") ?? 0, kept = number("continued_low") ?? 0, waited = number("waited_s");
    return `Bellek koruması açık (deneysel): ${head}. Bu adımlardan önce`
      + (waited !== null ? ` toplam ${waited} sn` : "") + ` beklendi; ${recovered} adımda bellek düzeldi, ${kept} adımda düşük kaldı ve devam edildi.`
      + " Hiçbir uygulama kapatılmadı.";
  }
  return `Bellek bütçesi (gölge, karar değişmedi): ${head}.`
    + (steps.length ? ` Koruma açık olsaydı şu adımlardan önce beklerdi: ${steps.join(", ")}.` : "");
}

const OBJECTIVE_NAMES = { identity: "kimlik", naturalness: "doğallık", regions: "en zayıf fotoğraf bölgesi",
  eyes: "göz açıklığı", gaze: "bakış yönü", lips: "dudak/diş tonu", beard: "sakal tonu", mouth: "ağız açıklığı", tone: "ten rengi" };
const OBJECTIVE_VETOES = { "eyes-lowered": "göz kapakları düşmüş",
  "gaze-shifted": "bakış yönü kaymış", "gaze-diverged": "gözler farklı yönlere bakıyor",
  "lips-pale": "dudak solmuş", "lips-flushed": "dudak fazla kızarmış", "lips-lighter": "dudak açılmış",
  "lips-darker": "dudak koyulaşmış", "teeth-brighter": "dişler fazla parlak", "teeth-duller": "dişler matlaşmış/kaybolmuş",
  "beard-lighter": "sakal kişinin kendisinden açık", "beard-smoothed": "sakal dokusu yumuşamış", "mouth-opening": "ağız açıklığı kaybolmuş",
  "tone-drift": "ten rengi belirgin kaymış", "region-border": "kenar geçişi zayıf", "region-tone": "ton bölgesi zayıf",
  "region-grain": "gren zayıf", "region-detail": "ayrıntı zayıf", "region-light": "ışık zayıf" };

/** R106 (shadow): the chosen candidate against all measured candidates on several objectives. */
export function describeMultiObjective(value) {
  const text = String(value || "");
  if (!/^v1(;[a-z_]{1,16}=[A-Za-z0-9_:,.+?-]{1,200}){2,12}$/.test(text)) return "";
  const fields = Object.fromEntries(text.split(";").slice(1).map(part => part.split("=")));
  const count = /^\d{1,4}$/.test(fields.candidates || "") ? Number(fields.candidates) : null;
  if (/^unmeasured/.test(fields.status || "") || count === null) return "Çok ölçütlü kalite karşılaştırması ölçülmedi.";
  const measured = String(fields.measured || "").split(",").map(key => OBJECTIVE_NAMES[key]).filter(Boolean);
  const vetoes = String(fields.vetoes || "").split(",").map(key => OBJECTIVE_VETOES[key]).filter(Boolean);
  const parts = [`Çok ölçütlü kalite (gölge, seçim değişmedi): ${count} aday`
    + (measured.length ? ` ${measured.join(", ")} ile birlikte karşılaştırıldı` : " karşılaştırıldı")];
  if (vetoes.length) parts.push(`seçilen adayda uyarı: ${vetoes.join(", ")}`);
  if (fields.dominated_by) parts.push("başka bir aday ölçülen her ölçütte en az onun kadar iyi ve birinde açıkça daha iyiydi");
  if (fields.status === "agree") parts.push("dengeli seçim de aynı adayı alırdı");
  else if (fields.status === "differs") {
    const cost = /^[+-]\d\.\d{4}$/.test(fields.identity_cost || "") ? Number(fields.identity_cost) : null;
    const gains = String(fields.gains || "").split(",").map(item => item.split(":"))
      .filter(([key, raw]) => OBJECTIVE_NAMES[key] && /^[+-]\d\.\d{2}$/.test(raw || ""))
      .map(([key, raw]) => `${OBJECTIVE_NAMES[key]} ${raw.startsWith("-") ? "−" : "+"}${Math.round(Math.abs(Number(raw)) * 100)} puan`);
    parts.push("dengeli seçim başka bir adayı alırdı"
      + (gains.length ? ` (${gains.join(", ")}` + (cost !== null ? `; kimlik kosinüsü ${cost.toFixed(4).replace(".", ",")})` : ")") : ""));
  } else if (fields.status === "no-eligible") parts.push("uyarısız ve kimliği yakın bir aday yoktu");
  return parts.join("; ") + ".";
}

/** R56: device-wide VRAM and system RAM while the job ran; "ölçülmedi" when absent. */
export function describeResources(value) {
  const text = String(value || "");
  if (!/^v1;[A-Za-z0-9 ._:=;-]{1,560}$/.test(text)) return "";
  const fields = Object.fromEntries(text.split(";").slice(1).map(part => {
    const at = part.indexOf("=");
    return at > 0 ? [part.slice(0, at), part.slice(at + 1)] : [part, ""];
  }));
  const number = key => (/^\d{1,7}$/.test(fields[key] || "") ? Number(fields[key]) : null);
  const parts = [];
  const peak = number("vram_peak"), total = number("vram_total"), mean = number("vram_mean");
  if (peak !== null && total !== null && peak <= total) {
    const name = /^[A-Za-z0-9 ._-]{1,40}$/.test(fields.gpu || "") ? fields.gpu : "GPU";
    parts.push(`${name} VRAM tepe ${peak}/${total} MB` + (mean !== null ? `, ortalama ${mean} MB` : "")
      + (number("util_mean") !== null ? `, GPU kullanımı ort. %${number("util_mean")}` : ""));
  } else {
    parts.push("VRAM ölçülmedi");
  }
  const ramPeak = number("ram_peak"), ramTotal = number("ram_total");
  const ramValid = ramPeak !== null && ramTotal !== null && ramPeak <= ramTotal;
  if (ramValid) {
    const ramMean = number("ram_mean"), ramHigh = number("ram_high");
    parts.push(`sistem RAM tepe ${ramPeak}/${ramTotal} MB`
      + (ramMean !== null && ramMean <= ramPeak ? `, ortalama ${ramMean} MB` : "")
      + (ramHigh !== null && ramHigh <= 100 ? `, örneklerin %${ramHigh}'inde %95 ve üstü dolu` : ""));
  } else {
    parts.push("sistem RAM ölçülmedi");
  }
  // R101: this engine's own processes (engine, realism worker, FaceFusion runs) beside the system figure.
  if (fields.retake !== undefined || fields.retake_peak !== undefined) {
    const own = number("retake_peak"), ownMean = number("retake_mean"), procs = number("retake_procs");
    const atPeak = number("retake_at_ram_peak");
    if (own !== null && (ramTotal === null || own <= ramTotal)) {
      let line = `Retake süreçleri RAM tepe ${own} MB`
        + (ownMean !== null && ownMean <= own ? `, ortalama ${ownMean} MB` : "")
        + (procs !== null && procs > 0 ? ` (${procs} süreç)` : "");
      if (atPeak !== null && ramValid && atPeak <= ramPeak) {
        line += `; sistem RAM tepesindeyken Retake ${atPeak} MB, diğer programlar ${ramPeak - atPeak} MB`;
      }
      parts.push(line);
    } else {
      parts.push("Retake süreçlerinin RAM'i ölçülmedi");
    }
  }
  const commitPeak = number("commit_peak"), commitTotal = number("commit_total");
  if (commitPeak !== null && commitTotal !== null && commitPeak <= commitTotal) {
    parts.push(`Windows bellek taahhüdü (RAM + sayfa dosyası) tepe ${commitPeak}/${commitTotal} MB`);
  }
  // R72: device CPU, not the Retake process alone. Old reports stay compatible.
  if (fields.cpu || fields.cpu_mean || fields.cpu_peak || fields.cpu_samples) {
    const cpuMean = number("cpu_mean"), cpuPeak = number("cpu_peak"), cpuSamples = number("cpu_samples");
    parts.push(cpuMean !== null && cpuPeak !== null && cpuMean <= cpuPeak && cpuPeak <= 100 && cpuSamples > 0
      ? `CPU kullanımı ort. %${cpuMean}, tepe %${cpuPeak} (${cpuSamples} aralık)` : "CPU ölçülmedi");
  }
  const samples = number("samples");
  return `Kaynaklar (cihaz geneli, iş süresince${samples !== null ? `, ${samples} örnek` : ""}): ${parts.join(" · ")}.`;
}

function revisionOrder(revision) {
  const match = /(\d{8})-r(\d+)$/.exec(revision || "");
  return match ? Number(match[1]) * 10000 + Number(match[2]) : -1;
}

/** R40: when the engine finished the result, and how long before the report. */
export function describeResultAge(value, createdAt = new Date()) {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(value)) return "";
  const finished = Date.parse(value);
  const reported = createdAt instanceof Date ? createdAt.getTime() : NaN;
  if (!Number.isFinite(finished)) return "";
  let age = "";
  if (Number.isFinite(reported) && reported - finished >= 30 * 60 * 1000) {
    const hours = (reported - finished) / 3600000;
    age = hours >= 24 ? ` (rapordan ${Math.floor(hours / 24)} gün önce)` : ` (rapordan ${hours >= 1 ? Math.round(hours) + " saat" : Math.round(hours * 60) + " dk"} önce)`;
  }
  return `Sonucun üretildiği zaman: ${value}${age}`;
}

export function validQualityRevision(value) {
  return typeof value === "string" && /^portrait-quality-\d{8}-r\d{1,4}$/.test(value) ? value : null;
}

export function describeQualityCompatibility(value) {
  const revision=validQualityRevision(value);
  if (revision === EXPECTED_QUALITY_REVISION) return "";
  if (!revision) return "Motorun yeni kalite paketi doğrulanamadı; yerel motoru güncelle ve yeniden başlat.";
  const parse=v=>v.match(/(\d{8})-r(\d+)$/).slice(1).map(Number);
  const [date,number]=parse(revision), [expectedDate,expectedNumber]=parse(EXPECTED_QUALITY_REVISION);
  if (date>expectedDate || (date===expectedDate && number>=expectedNumber)) return "";
  return "Yerel motor eski kalite paketini kullanıyor ("+revision+"); güncelle ve yeniden başlat.";
}


export function summarizeQualityEvidence(headers) {
  const read=(key,min,max)=>{
    const raw=headers[key];
    if(raw===undefined||raw===null||String(raw).trim()==="")return null;
    const n=Number(raw);
    return Number.isFinite(n)&&n>=min&&n<=max?n:null;
  };
  const final=read("x-retake-similarity",-1,1);
  const peak=read("x-retake-ultra-peak-identity",-1,1);
  const goal=read("x-retake-identity-aspiration",-1,1);
  const points=value=>(100*value).toFixed(2).replace(".",",");
  const rows=[];
  if(final!==null&&peak!==null&&peak>=final-.0001)
    rows.push(peak-final<.00005?"arama zirvesiyle aynı":"arama zirvesinin "+points(peak-final)+" puan altında");
  if(final!==null&&goal!==null)
    rows.push(Math.abs(final-goal)<.00005?"arama hedefinde":"arama hedefinin "+points(Math.abs(final-goal))+" puan "+(final>goal?"üstünde":"altında"));
  if(headers["x-retake-detail-gate"]==="passed")rows.push("motor ayrıntı kontrolü geçti");
  if(headers["x-retake-identity-pixel-scope"]==="visible-engine-crop")rows.push("kimlik doğrulaması görünür motor kırpımında yapıldı (tarayıcı ölçeklemesi öncesi)");
  if(headers["x-retake-nim-editor"]==="retake-local/flux2-klein-4b"&&headers["x-retake-flux-status"]==="accepted")
    rows.push("seçilen adayda FLUX kullanıldı");
  const labels = {border:"kenar",tone:"ten tonu",grain:"doku",detail:"ayrıntı",light:"ışık"};
  const measured = new Map(), invalid = new Set();
  for (const part of String(headers["x-retake-naturalness-checks"] || "").split(",")) {
    const m = /^(border|tone|grain|detail|light)=(\d+(?:\.\d+)?)$/.exec(part);
    if (!m) continue;
    const value = Number(m[2]);
    if (value > 100 || (measured.has(m[1]) && measured.get(m[1]) !== value)) invalid.add(m[1]);
    else measured.set(m[1], value);
  }
  // R50: in a redraw's polish the grain is compared with the generated
  // drawing; a face grainier than that drawing was kept on purpose.
  const keptTexture = headers["x-retake-grain-match"] === "kept-texture";
  const weak = [...measured].filter(([key,value]) => !invalid.has(key) && value < 80)
    .sort((a,b)=>a[1]-b[1]).map(([key,value])=>labels[key]+" "+value+"/100" +
      (key === "grain" && keptTexture ? " (baştan çizime göre; yüz çizimden daha dokulu, bilerek korundu)" : ""));
  if (weak.length) rows.push("zayıf görsel ölçümler: "+weak.join(", "));
  if (Object.hasOwn(headers,"x-retake-reference-appearance") &&
      read("x-retake-reference-appearance",0,1)===null)
    rows.push("referans görünüm uyumu ölçülemedi; başarı varsayılmadı");
  return rows.length?"Kalite özeti (kosinüs ölçeği, benzerlik yüzdesi değil): "+rows.join(" · "):"";
}


// Explicit, single local comparison baseline. No image, filename, embedding,
// token or fingerprint is copied to diagnostics or sent to the engine.
export const QUALITY_BASELINE_KEY = "retake-quality-baseline-v1";
const HEX=/^[a-f0-9]{64}$/;
const COMPARISON_FIELDS = Object.freeze({
  similarity:["x-retake-similarity",-1,1,100,"kimlik kosinüs puanı"],
  peak:["x-retake-ultra-peak-identity",-1,1,100,"arama zirvesi"],
  detail:["x-retake-detail-score",0,1,100,"ayrıntı uyumu"],
  fine:["x-retake-fine-quality",0,1,100,"ince ayrıntı uyumu"],
  appearance:["x-retake-reference-appearance",0,1,100,"alt yüz doku uyumu"],
  naturalness:["x-retake-naturalness",0,100,1,"gerçekçilik puanı"],
  rim:["x-retake-rim-fraction",0,1,100,"kontur farkı"],
});
const toHex=bytes=>Array.from(new Uint8Array(bytes),v=>v.toString(16).padStart(2,"0")).join("");
async function hashBuffer(buffer) { return toHex(await globalThis.crypto.subtle.digest("SHA-256",buffer)); }

export async function comparisonContext({target,referenceKey,faceIndex,depth,judge,full,benchmark,prepared,metadata}) {
  if(!globalThis.crypto?.subtle || !target?.arrayBuffer || !HEX.test(referenceKey||"") ||
     !Number.isInteger(faceIndex)||faceIndex<0 || benchmark) return null;
  try {
    const targetHash=await hashBuffer(await target.arrayBuffer());
    const input=await hashBuffer(new TextEncoder().encode(JSON.stringify([targetHash,referenceKey,faceIndex,depth,Boolean(judge),Boolean(full)])));
    const pair=await hashBuffer(new TextEncoder().encode(JSON.stringify([targetHash,referenceKey,faceIndex,depth,Boolean(full)])));
    const digests=[];
    for(const blob of prepared||[]) {
      if(!blob?.arrayBuffer) return null;
      digests.push(await hashBuffer(await blob.arrayBuffer()));
    }
    const preparedHash=await hashBuffer(new TextEncoder().encode(JSON.stringify([digests,metadata])));
    const comparableMetadata={...metadata};
    delete comparableMetadata.nvidiaJudge;
    const pairPrepared=await hashBuffer(new TextEncoder().encode(JSON.stringify([digests,comparableMetadata])));
    return {input,prepared:preparedHash,pair,pairPrepared,judge:Boolean(judge)};
  } catch { return null; }
}

// Hash the actual delivered export, locally only. No image is persisted.
export async function withComparisonOutput(context,blob) {
  if(!context||!blob?.arrayBuffer||!globalThis.crypto?.subtle)return context;
  try { return {...context,output:await hashBuffer(await blob.arrayBuffer())}; }
  catch { return context; }
}

function comparisonExtras(record) {
  const extra={};
  if(HEX.test(record?.pair||"")&&HEX.test(record?.pairPrepared||"")&&typeof record?.judge==="boolean") {
    extra.pair=record.pair; extra.pairPrepared=record.pairPrepared; extra.judge=record.judge;
  }
  if(HEX.test(record?.output||""))extra.output=record.output;
  return extra;
}

function measuredNumber(value,min,max) {
  if(value===null||value===undefined||String(value).trim()==="")return null;
  const n=Number(value);
  return Number.isFinite(n)&&n>=min&&n<=max?n:null;
}

export function createQualityBaseline(context,headers,now=Date.now()) {
  if(!HEX.test(context?.input||"")||!HEX.test(context?.prepared||"")||headers?.["x-retake-detail-gate"]!=="passed")return null;
  const metrics={};
  for(const [name,[key,min,max]] of Object.entries(COMPARISON_FIELDS)) {
    const value=measuredNumber(headers[key],min,max);
    if(value!==null)metrics[name]=value;
  }
  if(metrics.similarity===undefined)return null;
  const seconds=parseUltraTiming(headers["x-retake-ultra-timing"]).total?.seconds;
  if(Number.isFinite(seconds)&&seconds>=0&&seconds<=86400)metrics.seconds=seconds;
  return {version:1,input:context.input,prepared:context.prepared,...comparisonExtras(context),
    revision:validQualityRevision(headers["x-retake-quality-revision"]),metrics,
    createdAt:Number.isFinite(now)?now:Date.now()};
}

export function readQualityBaseline(storage) {
  try {
    const raw=storage?.getItem(QUALITY_BASELINE_KEY);
    if(!raw||raw.length>4096)return null;
    const record=JSON.parse(raw);
    if(record?.version!==1||!HEX.test(record.input||"")||!HEX.test(record.prepared||"")||!Number.isFinite(record.createdAt))return null;
    const metrics={};
    for(const [name,[,min,max]] of Object.entries(COMPARISON_FIELDS)){
      const n=record.metrics?.[name];
      if(typeof n==="number"&&measuredNumber(n,min,max)!==null)metrics[name]=n;
    }
    if(metrics.similarity===undefined)return null;
    const seconds=record.metrics?.seconds;
    if(typeof seconds==="number"&&measuredNumber(seconds,0,86400)!==null)metrics.seconds=seconds;
    return {version:1,input:record.input,prepared:record.prepared,...comparisonExtras(record),revision:validQualityRevision(record.revision),
      metrics,createdAt:record.createdAt};
  } catch { return null; }
}

export function compareQualityBaseline(baseline,current) {
  if(!baseline||!current)return "";
  const paired=Boolean(baseline.pair&&baseline.pair===current.pair&&typeof baseline.judge==="boolean"&&typeof current.judge==="boolean");
  if(baseline.input!==current.input&&!paired)return "Kıyas yapılamadı: giriş, referans seti, seçilen yüz veya Ultra ayarı farklı.";
  const lines=[];
  if(paired&&baseline.judge!==current.judge)lines.push("NVIDIA jüri A/B: "+(baseline.judge?"açık":"kapalı")+" → "+(current.judge?"açık":"kapalı"));
  const preparationMatches=paired?baseline.pairPrepared===current.pairPrepared:baseline.prepared===current.prepared;
  if(!preparationMatches)lines.push("Hazırlanan motor girdileri farklı; değişiklik tüm işlem hattına ait olabilir.");
  else if(paired&&baseline.judge!==current.judge)lines.push("Hazırlanan motor girdileri eşit (jüri tercihi dışında); öğrenilmiş sıra ve model rastlantısallığı değişebilir.");
  if(baseline.output&&current.output)lines.push(baseline.output===current.output?"Çıktı dosyaları bayt düzeyinde aynı.":"Çıktı dosyalarının baytları farklı (tek başına görsel kazanım kanıtı değil).");
  if(baseline.revision!==current.revision)lines.push("Kalite sürümü değişti; ölçümler aynı ölçekteyse yorumlanmalı.");
  if(!baseline.revision||!current.revision)lines.push("En az bir kalite sürümü doğrulanamadı.");
  for(const [name,[,,,scale,label]] of Object.entries(COMPARISON_FIELDS)) {
    const a=baseline.metrics[name],b=current.metrics[name];
    if(!Number.isFinite(a)||!Number.isFinite(b))continue;
    const delta=(b-a)*scale;
    lines.push(label+" "+(a*scale).toFixed(2).replace(".",",")+" → "+(b*scale).toFixed(2).replace(".",",")+
      " ("+(delta>0?"+":"")+delta.toFixed(2).replace(".",",")+")");
  }
  if(Number.isFinite(baseline.metrics.seconds)&&Number.isFinite(current.metrics.seconds))
    lines.push("süre "+baseline.metrics.seconds+" → "+current.metrics.seconds+" sn");
  return "Yerel ölçüm kıyası (görsel kalite veya kimlik garantisi değil): "+lines.join(" · ");
}


export function describeIdentityScoreCache(value) {
  if(typeof value!=="string")return "";
  const match=/^hits:(\d{1,6}),measured:(\d{1,6}),failed:(\d{1,6})$/.exec(value);
  if(!match)return "";
  const [hits,measured,failed]=match.slice(1).map(Number);
  return "ArcFace ölçüm önbelleği: "+hits+" tekrar ölçümü önlendi · "+
    measured+" benzersiz ölçüm isteği · "+failed+" geçersiz/başarısız sonuç";
}


// R52 (from PR #153): which diffusion model drew the merged realism pixels,
// and how many personal-LoRA renders existed, passed the visual gate and were
// ranked. Counts come from the worker's own per-output flag, not from config.
const REALISM_SOURCE_LABELS = Object.freeze({
  personal: "kişisel LoRA", generic: "genel model", none: "yok", unknown: "bilinmiyor"
});
export function describeRealismProvenance(headers = {}) {
  const source = headers["x-retake-realism-source"];
  if (!Object.hasOwn(REALISM_SOURCE_LABELS, source)) return "";
  const keys = ["x-retake-lora-generated", "x-retake-generic-generated", "x-retake-lora-visual-passed", "x-retake-lora-ranked"];
  const counts = keys.map(key => headers[key]);
  let line = "Seçilen gerçekçilik katkısı: " + REALISM_SOURCE_LABELS[source];
  if (counts.every(value => typeof value === "string" && /^\d{1,5}$/.test(value))) {
    const [lora, generic, visual, ranked] = counts.map(Number);
    line += ` · LoRA adayı ${lora} (görsel kontrolden geçen ${visual}, birleştirme sırasına giren ${ranked}) · genel model adayı ${generic}`;
    if (lora === 0 && generic > 0) line += " · bu işte kişisel LoRA görüntü üretmedi";
  }
  const cosine = (key) => {
    const value = headers[key];
    if (typeof value !== "string" || !/^-?\d(?:\.\d{1,4})?$/.test(value)) return "";
    const number = Number(value);
    return Number.isFinite(number) && number >= -1 && number <= 1 ? number.toFixed(4).replace(".", ",") : "";
  };
  const best = [["LoRA", cosine("x-retake-lora-best-cosine")], ["genel", cosine("x-retake-generic-best-cosine")]]
    .filter(([, value]) => value).map(([name, value]) => `${name} ${value}`);
  if (best.length) line += " · en iyi ArcFace kosinüsü (yüzde değil): " + best.join(", ");
  return line + ".";
}

// R53 shadow mode: the engine's photo profile of the target crop and the plan
// it would choose. Only fixed words and numbers are accepted; the plan is
// labelled advisory because it does not change any decision yet.
const PROFILE_TOKEN = /^[a-z0-9;=:./,_-]{1,400}$/;
const PLAN_ROUTES = Object.freeze({
  "no-change": "değişiklik yok", "minimal-fix": "yalnız küçük düzeltme", "standard-swap": "standart yüz değiştirme",
  "high-quality-swap": "yüksek kaliteli yüz değiştirme", "pose-aware-hybrid": "poza duyarlı hibrit",
  "regional-texture-fix": "bölgesel doku düzeltmesi"
});
function profileFields(value) {
  if (typeof value !== "string" || !PROFILE_TOKEN.test(value)) return null;
  return Object.fromEntries(value.split(";").map(part => part.split("=")).filter(pair => pair.length === 2));
}
export function describePhotoProfile(headers = {}) {
  const lines = [];
  const profile = profileFields(headers["x-retake-photo-profile"]);
  if (profile && profile.status === "ok") {
    const parts = [`yüz ${profile.face} px`];
    if (profile.pose && profile.pose !== "unmeasured") {
      const [view, angles] = profile.pose.split(":");
      parts.push(`poz ${view} (yaw/pitch/roll ≈ ${angles} °, yaklaşık)`);
    } else parts.push("poz ölçülmedi");
    if (profile.light) parts.push(`ışık ${profile.light.replace(":", " · kontrast ")}`);
    if (profile.cct && profile.cct !== "unmeasured") parts.push(`renk sıcaklığı ≈ ${profile.cct} K (yaklaşık)`);
    if (profile.noise) parts.push(`gürültü σ ${profile.noise}`);
    if (profile.block) parts.push(`JPEG blok ${profile.block}`);
    if (profile.dof) parts.push(`alan derinliği ${profile.dof}`);
    if (profile.eyes) parts.push(`gözler ${profile.eyes === "unmeasured" ? "ölçülmedi" : profile.eyes}`);
    lines.push("Fotoğraf analizi: " + parts.join(" · ") + ". Bakış, ifade, gözlük, örtülme, sakal/saç: ölçülmedi.");
  } else if (profile && profile.status) {
    lines.push("Fotoğraf analizi yapılamadı (" + profile.status + ").");
  }
  const plan = profileFields(headers["x-retake-plan"]);
  if (plan && Object.hasOwn(PLAN_ROUTES, plan.route)) {
    lines.push(`Önerilen plan (gölge mod, kararları henüz değiştirmez): ${PLAN_ROUTES[plan.route]} · aday bütçesi ${plan.budget} · zorluk ${plan.difficulty}`
      + (plan.factors && plan.factors !== "none" ? ` (${plan.factors})` : "") + ".");
  }
  return lines;
}

export function describeRealismDiagnostics(headers) {
  const labels = {"accepted":"seçildi", "local-winner":"yerel aday kazandı",
    "not-attempted":"denenmedi", "not-configured":"kurulu değil","duplicate-input":"tekrar atlandı", "no-output":"çıktı yok",
    "quality-rejected":"görsel kalite kontrolünde elendi", "identity-rejected":"kimlik kontrolünde elendi",
    "merge-rejected":"birleştirme kontrolünde elendi", "finalist-error":"finalist hatası", "unknown":"bilinmiyor"};
  const status = headers["x-retake-realism-status"];
  if (!Object.hasOwn(labels,status)) return "";
  const rows = ["Gerçekçilik motoru: "+labels[status]];
  const count = (key,label) => {
    const raw = headers[key];
    if (typeof raw === "string" && /^\d{1,5}$/.test(raw)) rows.push(Number(raw)+" "+label);
  };
  count("x-retake-realism-outputs","üretilen aday");
  count("x-retake-realism-merge-attempts","birleştirme denemesi");
  const statuses = String(headers["x-retake-realism-finalist-statuses"]||"").split(",").filter(Boolean);
  if (statuses.length && statuses.length <= 24 && statuses.every(v=>Object.hasOwn(labels,v)))
    rows.push("finalistler: "+statuses.map(v=>v === "accepted" ? "birleştirme kontrolünü geçti" : labels[v]).join(", "));
  return rows.join(" · ");
}


export function describePortraitEdit(status, provider, count) {
  const labels = {
    accepted: "sonuca uygulandı",
    "quality-rejected": "kalite kontrolünde elendi",
    "finalist-not-selected": "başka bir finalist seçildi",
    "editor-error": "düzenleyici yanıtı alınamadı",
    "worker-skipped": "yerel süreç hatasından sonra atlandı",
    unavailable: "yeterli referans bulunamadı",
    "no-mesh": "hedef yüz noktaları ölçülemedi",
    "not-attempted": "denenmedi"
  };
  if (!Object.hasOwn(labels, status)) return "";
  const source = provider === "OpenAI" ? "OpenAI" : "Yerel";
  const refs = Number.isInteger(count) && count > 0 && count <= 4 ? ` · ${count} referans` : "";
  return `${source} portre adayı · ${labels[status]}${refs}`;
}


// R100: Lab a/b the face still needs to regain the photo's face-to-skin
// relation, before and after the R31 tone step, and whether its partial cap
// (×0.75, ±5) bit. Positive a: the face reads greener; positive b: bluer.
export function describeToneDrift(value) {
  const text = String(value || "");
  if (!text.startsWith("v1;")) return "";
  if (/status=not-attempted/.test(text)) return "";
  const status = /status=([a-z-]+)/.exec(text);
  if (status) return "Ten ilişkisi farkı (motor ölçümü): ölçülemedi.";
  const pair = key => {
    const match = new RegExp("(?:^|;)" + key + "=([+-]\\d{1,3}\\.\\d),([+-]\\d{1,3}\\.\\d)(?:;|$)").exec(text);
    return match ? [Number(match[1]), Number(match[2])] : null;
  };
  const before = pair("before");
  if (!before) return "";
  const after = pair("after");
  const fmt = number => Math.abs(number).toFixed(1).replace(".", ",");
  const axis = (index, positive, negative) => {
    const value = before[index];
    if (Math.abs(value) < 0.5 && (!after || Math.abs(after[index]) < 0.5)) return "";
    const label = value >= 0 ? positive : negative;
    const flipped = after && Math.abs(after[index]) >= 0.5 && Math.sign(after[index]) !== Math.sign(value);
    return label + " " + fmt(value) + (after ? " → " + (flipped ? "ters yöne " : "") + fmt(after[index]) : "");
  };
  const parts = [axis(0, "yüz daha yeşil", "yüz daha kırmızı"), axis(1, "yüz daha mavi", "yüz daha sarı")].filter(Boolean);
  if (!parts.length) return "Ten ilişkisi farkı (Lab, düzeltme öncesi → sonrası): belirgin fark yok.";
  const cap = /(?:^|;)cap=hit(?:;|$)/.test(text) && /(?:^|;)mode=partial(?:;|$)/.test(text)
    ? " Kısmi düzeltme sınırı (×0,75, en çok 5) farkın tamamını kapatmaya yetmedi."
    : "";
  return "Ten ilişkisi farkı (Lab, düzeltme öncesi → sonrası; yalnız ölçüm): " + parts.join("; ") + "." + cap;
}


// R99: why the local realism worker ended without a report (class from the
// exit code and stderr only) and how full system RAM was at that moment.
const REALISM_CRASH_CLASSES = {
  "cuda-oom": "GPU belleği yetmedi",
  "ram-oom": "sistem belleği (RAM) yetmedi",
  "cuda-error": "GPU sürücüsü/CUDA hatası",
  "import-error": "Python paketi yüklenemedi",
  "model-missing": "model dosyası bulunamadı",
  "access-violation": "süreç bellek erişim hatasıyla kapandı",
  "stack-overflow": "süreç yığın taşmasıyla kapandı",
  "fast-fail": "süreç Windows tarafından acil kapatıldı",
  "killed": "süreç dışarıdan sonlandırıldı",
  exception: "Python hatası",
  "no-report": "süreç hatasız bitti ama rapor yazmadı",
  unknown: "neden belirlenemedi"
};
export function describeRealismCrash(value) {
  const text = String(value || "");
  if (!text.startsWith("v1;")) return "";
  const fields = Object.fromEntries(text.slice(3).split(";").map(part => part.split("=")));
  const count = Number(fields.crashes);
  if (!Number.isInteger(count) || count <= 0 || count > 99) return "";
  const label = REALISM_CRASH_CLASSES[fields.class] || REALISM_CRASH_CLASSES.unknown;
  const code = /^(?:0x[0-9A-F]{8}|\d{1,3}|none)$/.test(fields.rc || "") && fields.rc !== "none" ? " (çıkış kodu " + fields.rc + ")" : "";
  const ram = Number(fields.ram);
  const memory = Number.isInteger(ram) && ram >= 0 && ram <= 100
    ? " O anda sistem RAM doluluğu: %" + ram + (ram >= 90 ? ", bellek baskısı olası neden." : ".")
    : "";
  const retry = fields.retry === "on" ? " Tek çökmeden sonra sonraki finalist yine denendi (deneysel ayar açık)." : "";
  return "Gerçekçilik süreci çökmesi: " + count + " kez, son neden: " + label + code + "." + memory + retry;
}


// R113: defects still measured after the finishing chain, what the existing
// repair step did, and whether one more bounded pass would be planned. Shadow.
const CORRECTION_DEFECTS = {
  "eyes-lowered": "göz kapakları alçalmış", "gaze-shifted": "bakış kaymış", "gaze-diverged": "gözler ters yönlere bakıyor",
  "mouth-opening": "ağız açıklığı kaybolmuş", "tone-drift": "ten rengi kaymış",
  "lips-pale": "dudak solmuş", "lips-flushed": "dudak kızarmış", "lips-lighter": "dudak açılmış", "lips-darker": "dudak koyulaşmış",
  "teeth-brighter": "dişler fazla parlak", "teeth-duller": "dişler matlaşmış",
  "beard-lighter": "sakal açık kalmış", "beard-smoothed": "sakal yumuşamış",
  "region-border": "yüz kenarı zayıf", "region-tone": "ten bölgesi zayıf", "region-grain": "gren uyumsuz",
  "region-detail": "doku zayıf", "region-light": "ışık uyumsuz"
};
const CORRECTION_OUTCOMES = {
  "repaired-still-flagged": "onarıldı ama ölçüm hâlâ uyarıyor", "tried-rejected": "onarım denendi, doğrulanamadığı için uygulanmadı",
  "not-tried": "onarım adımı çalışmadı", "trigger-missed": "onarım adımı kusuru görmedi",
  "cannot-measure": "onarım adımı ölçemedi", "no-method": "henüz onarım yöntemi yok", unknown: "onarım durumu bilinmiyor"
};
const CORRECTION_STEPS = { eyes: "göz", mouth: "ağız", tone: "ten tonu", grain: "gren", texture: "doku", gaze: "bakış", lips: "dudak/diş tonu", beard: "sakal tonu" };
export function describeSelfCorrection(value) {
  const text = String(value || "");
  if (!text.startsWith("v1;mode=shadow;")) return "";
  const fields = text.slice(3).split(";").map(part => part.split("="));
  const count = Number((fields.find(([key]) => key === "defects") || [])[1]);
  if (!Number.isInteger(count) || count < 0 || count > 30) return "";
  if (count === 0) return "Öz düzeltme (gölge): teslim edilen sonuçta ölçülen kusur kalmadı.";
  const rows = [];
  for (const [key, raw] of fields) {
    if (!CORRECTION_DEFECTS[key]) continue;
    const outcome = String(raw || "").split(":")[1];
    rows.push(CORRECTION_DEFECTS[key] + " (" + (CORRECTION_OUTCOMES[outcome] || CORRECTION_OUTCOMES.unknown) + ")");
  }
  if (!rows.length) return "";
  const retry = ((fields.find(([key]) => key === "would_retry") || [])[1] || "").split(",").filter(name => CORRECTION_STEPS[name]);
  return "Öz düzeltme (gölge): kalan kusurlar: " + rows.join("; ") + "."
    + (retry.length ? " Plan: " + retry.map(name => CORRECTION_STEPS[name]).join(", ") + " adımı bir kez daha denenirdi; şimdilik uygulanmadı." : " Ek onarım planlanmadı.");
}

// R119: the opt-in extra pass that actually ran. "off" says nothing.
const RUN_RESULTS = {
  applied: "doğrulandı ve uygulandı", "identity-rejected": "kimlik tabanını korumadığı için uygulanmadı",
  "gain-insufficient": "yeterli iyileşme ölçülmediği için uygulanmadı", "visual-rejected": "görsel kontrolden geçmediği için uygulanmadı",
  "detail-rejected": "ayrıntı kontrolünden geçmediği için uygulanmadı", "no-candidate": "öneri üretilemedi, görüntü değişmedi"
};
// R129: per-region results; a neighbour that got worse keeps the old pixels.
const REGION_RESULTS = {
  "side-regressed-gaze": "bakış yönünü bozacağı ölçüldüğü için uygulanmadı",
  "side-regressed-lips": "dudak/diş tonunu bozacağı ölçüldüğü için uygulanmadı",
  "budget-skipped": "süre bütçesi dolduğu için denenmedi"
};
export function describeSelfCorrectionRun(value) {
  const text = String(value || "");
  if (text === "v1;step=none") return "Öz düzeltme ek turu (deneysel): çalıştırılacak ek onarım yoktu.";
  const match = /^v1;step=(eyes|mouth);result=([a-z-]+)$/.exec(text);
  if (match) return "Öz düzeltme ek turu (deneysel): " + CORRECTION_STEPS[match[1]] + " adımı bir kez daha denendi, "
    + (RUN_RESULTS[match[2]] || "sonuç bilinmiyor, görüntü değişmedi") + ".";
  if (!/^v1;(eyes|mouth)=/.test(text)) return "";
  const fields = Object.fromEntries(text.slice(3).split(";").map((part) => {
    const at = part.indexOf("=");
    return at < 0 ? [part, ""] : [part.slice(0, at), part.slice(at + 1)];
  }));
  const rows = ["eyes", "mouth"].filter((step) => fields[step]).map((step) => CORRECTION_STEPS[step] + ": "
    + (RUN_RESULTS[fields[step]] || REGION_RESULTS[fields[step]] || "sonuç bilinmiyor, görüntü değişmedi"));
  const ms = Number(fields.ms);
  const time = Number.isFinite(ms) ? ` (ek tur süresi ${(ms / 1000).toFixed(1)} sn, bütçe ${fields.budget || "?"} sn)` : "";
  return "Öz düzeltme ek turu (deneysel, bölge bazlı): " + rows.join("; ") + "." + time;
}

// R133: the learned Ultra order is tested on held-out jobs it never learned from.
const HOLDOUT_STATUS = {
  insufficient: "henüz yeterli bağımsız test yok",
  supported: "bağımsız testler öğrenilen sırayı destekliyor",
  unproven: "bağımsız testler öğrenilen sırayı desteklemiyor (rastgele düzeye yakın)"
};
export function describeCalibrationHoldout(value) {
  const match = /^v1;jobs=(\d{1,7});pairs=(\d{1,7});agreement=(none|\d\.\d{3});status=(insufficient|supported|unproven)$/
    .exec(String(value || ""));
  if (!match) return "";
  const agreement = match[3] === "none" ? "ölçülmedi" : Number(match[3]).toFixed(2).replace(".", ",");
  return `Öğrenilmiş Ultra sırası: ${HOLDOUT_STATUS[match[4]]} (${match[1]} bağımsız iş, ${match[2]} karşılaştırma, uyum ${agreement}; 0,50 rastgele düzeydir). Seçim kuralları değişmedi.`;
}

// R120: the opt-in gaze repair. "off" and nothing-to-do say nothing.
export function describeGazeRepair(value) {
  const text = String(value || "");
  if (text === "applied") return "Bakış onarımı (deneysel): fotoğrafın kendi göz içi geri verildi, bakış yönü orijinalden geldi.";
  if (["identity-rejected", "gain-insufficient", "visual-rejected", "detail-rejected"].includes(text))
    return "Bakış onarımı (deneysel): " + RUN_RESULTS[text] + ".";
  if (text === "alignment-uncertain") return "Bakış onarımı (deneysel): göz hizası doğrulanamadı, dokunulmadı.";
  return "";
}

// R121: the opt-in lip/teeth tone repair. "off" and nothing-to-do say nothing.
export function describeLipRepair(value) {
  const text = String(value || "");
  if (text === "applied") return "Dudak/diş tonu onarımı (deneysel): dudakların tene göre rengi fotoğraftaki hâline yaklaştırıldı; ağız açıklığı değişmedi.";
  if (["identity-rejected", "gain-insufficient", "visual-rejected", "detail-rejected"].includes(text))
    return "Dudak/diş tonu onarımı (deneysel): " + RUN_RESULTS[text] + ".";
  return "";
}

// R122: the opt-in beard repair. "off" and nothing-to-do say nothing.
export function describeBeardRepair(value) {
  const text = String(value || "");
  if (text === "applied") return "Sakal onarımı (deneysel): yalnız kıl benzeri pikseller senin sakal tonuna doğru koyulaştırıldı; çıplak ten ve renk değişmedi.";
  if (text === "texture-lost") return "Sakal onarımı (deneysel): sakal dokusu kaybolduğu için koyulaştırılmadı; düz koyu bir yama oluşurdu.";
  if (text === "flat-risk") return "Sakal onarımı (deneysel): öneri alt yüzü düzleştireceği için uygulanmadı.";
  if (["identity-rejected", "gain-insufficient", "visual-rejected", "detail-rejected"].includes(text))
    return "Sakal onarımı (deneysel): " + RUN_RESULTS[text] + ".";
  return "";
}

// R123: the opt-in adaptive scene tone. "off" and not-attempted say nothing.
const SCENE_TONE_REASON = {
  "colour-near-face": "yüzün yanındaki güçlü renk (saç, giysi) ten halkasını boyadığı için",
  "low-light": "loş ışıkta ten halkası gürültülü olduğu için",
  "high-key": "parlak/patlamış ışıkta ten rengi okunamadığı için",
  "colour-cast": "fotoğrafın renk tonu sahneye ait olduğu için",
  "normal": "sahne olağan olduğu için",
  "unmeasured": "sahne ölçülemediği için"
};
export function describeSceneTone(value) {
  const match = /^v1;mode=(full|partial|skip);reason=([a-z-]+);status=([a-z-]+)/.exec(String(value || ""));
  if (!match) return "";
  const [, mode, reason, status] = match;
  const why = SCENE_TONE_REASON[reason] || "sahne profili nedeniyle";
  if (mode === "skip") return "Sahneye uyarlanmış ten tonu (deneysel): " + why + " yüz tonu adımı atlandı; fotoğrafın rengine dokunulmadı.";
  const label = mode === "full" ? "tam eşleme" : "küçük adım";
  if (status === "applied") return "Sahneye uyarlanmış ten tonu (deneysel): " + why + " " + label + " seçildi ve yalnız yüz teninde uygulandı.";
  if (RUN_RESULTS[status]) return "Sahneye uyarlanmış ten tonu (deneysel): " + why + " " + label + " seçildi; " + RUN_RESULTS[status] + ".";
  return "";
}

// R124: opt-in anatomy-first selection. "off" says nothing.
export function describeAnatomyFirst(value) {
  const match = /^v1;on;switched=(\d+);kept_clean=(\d+)$/.exec(String(value || ""));
  if (!match) return "";
  const switched = Number(match[1]), kept = Number(match[2]);
  if (!switched && !kept) return "Önce anatomi seçimi (deneysel): adaylar arasında anatomi farkı seçimi değiştirmedi.";
  const parts = [];
  if (switched) parts.push(switched + " kez daha az anatomi kusuru olan, kimliği yakın aday seçildi");
  if (kept) parts.push(kept + " kez kimlik puanı daha yüksek ama anatomisi bozuk aday reddedildi");
  return "Önce anatomi seçimi (deneysel): " + parts.join("; ") + ".";
}

// R125: per-target reference photo quality (sharpness, exposure, light).
export function describeReferenceQuality(value) {
  const text = String(value || "");
  if (/^v1;status=unmeasured/.test(text)) return "Referans fotoğraf kalitesi: ölçülmedi.";
  if (!/^v1;mode=(on|shadow);/.test(text)) return "";
  const field = (name) => { const m = new RegExp("(?:^|;)" + name + "=([^;]+)").exec(text); return m ? m[1] : null; };
  const n = Number(field("measured")) || 0;
  const issues = [];
  const add = (key, label) => { const v = Number(field(key)); if (v > 0) issues.push(v + " " + label); };
  add("blurry", "bulanık");
  add("dark", "karanlık");
  add("bright", "aşırı aydınlık");
  add("clipped", "pozlaması kaybolmuş");
  add("light_far", "bu fotoğraftan çok farklı ışıkta");
  const close = Number(field("close_sharp")) || 0;
  const changed = Number(field("changed")) || 0;
  const on = field("mode") === "on";
  let line = "Referans fotoğraf kalitesi (" + n + " ölçüldü): " + (issues.length ? issues.join(", ") : "belirgin sorun yok");
  if (close) line += "; " + close + " net ve poza yakın fotoğraf";
  if (changed) line += on ? "; bu fotoğraf için " + changed + " referansın ağırlığı değiştirildi (deneysel)." : "; uyarlanmış ağırlıklar " + changed + " referansı değiştirirdi (yalnız rapor).";
  else line += ".";
  return line;
}

// R126: report-only. A face swap keeps the input's hair; the engine compares
// that hair band (relative to the same photo's skin) with the 25 references.
export function parseHairMatch(value) {
  const text = String(value || "");
  const m = /^v1;status=(differs|similar|unmeasured);refs=(\d{1,2})(?:;|$)/.exec(text);
  if (!m) return null;
  const field = (name) => { const f = new RegExp("(?:^|;)" + name + "=([^;]+)").exec(text); return f ? f[1] : null; };
  const reasons = (field("reasons") || "").split("+").filter((r) => ["tone", "colour", "coverage"].includes(r));
  return { status: m[1], refs: Number(m[2]), reasons };
}

export function describeHairMatch(value) {
  const parsed = parseHairMatch(value);
  if (!parsed) return "";
  if (parsed.status === "unmeasured") return "Saç uyumu: ölçülmedi.";
  if (parsed.status === "similar") return "Saç uyumu (" + parsed.refs + " referans): girişteki saç referanslarına benziyor.";
  const words = { tone: "açıklık", colour: "renk", coverage: "saç çizgisi/yoğunluk" };
  return "Saç uyumu (" + parsed.refs + " referans): girişteki saç " + parsed.reasons.map((r) => words[r]).join(", ") +
    " bakımından farklı ölçüldü. Yüz değiştirme saçı girişten bırakır; tam baş için Baştan çiz yöntemi öneriliyor (yalnız öneri).";
}

/** R126: one toast after a face swap whose kept hair measured different. */
export function hairRedrawAdvice(value, route) {
  const parsed = parseHairMatch(value);
  if (!parsed || parsed.status !== "differs") return "";
  if (!/(^|:)swap(:|$)/.test(String(route || ""))) return "";
  return "Saç girişteki fotoğraftan kaldı ve referanslarından farklı ölçüldü. Saçın da değişmesi için Baştan çiz yöntemini seçebilirsin.";
}

// R130: the engine's map of editing paths on this PC. Labels are fixed here,
// never taken from the payload, so the report cannot carry other text.
const ORCHESTRATION_LABELS = { swap: "yüz değiştirme", redraw: "yerel baştan çizim", realism: "gerçekçilik işçisi",
  personal_lora: "kişisel LoRA", nim_editor: "yerel NIM", external_judge: "harici değerlendirme", paid_redraw: "ücretli API" };
const WORKFLOW_LABELS = Object.freeze({
  identity_swap: "yerel kimlik aktarımı",
  local_head_redraw: "yerel kafa yeniden çizimi",
  local_nim_refinement: "yerel NIM ayrıntı düzenleme",
  external_visual_review: "NVIDIA görsel jüri (işe özel onay)",
  video_generation: "video üretimi bağlı değil",
  lip_sync: "lip-sync bağlı değil"
});
export function describeOrchestration(value) {
  const rows = Array.isArray(value?.paths) ? value.paths : null;
  if (!rows) return "";
  const available = rows.filter((row) => row?.available === true && Object.hasOwn(ORCHESTRATION_LABELS, row.id));
  const names = available.map((row) => ORCHESTRATION_LABELS[row.id] + (row.paid ? " (yalnız açık seçimle)" : row.external ? " (yalnız onayla)" : ""));
  const workflowRows = Array.isArray(value?.workflows) ? value.workflows : [];
  const workflowNames = workflowRows.filter((row) => row && Object.hasOwn(WORKFLOW_LABELS, row.id))
    .map((row) => row.available === true ? WORKFLOW_LABELS[row.id] : WORKFLOW_LABELS[row.id] + " (yapılandırılmadı)");
  if (!available.length && !workflowNames.length) return "";
  const pathText = available.length ? "Bu bilgisayardaki düzenleme yolları: " + names.join(", ") + ". Hiçbiri GPU ile kalibre edilmedi." : "";
  const workflowText = workflowNames.length ? " İş akışları: " + workflowNames.join(", ") + "." : "";
  const warn = value.paid_automatic === true || value.external_default === true || value.workflow_external_automatic === true
    ? " UYARI: ücretli veya dışarı gönderen bir yol varsayılan görünüyor." : "";
  return pathText + workflowText + warn;
}

// R128: identity change of each accepted restoration from the photo's own
// pixels. A negative total means the photo's own face came back a little.
const RESTORATION_NAMES = { mouth: "ağız içi", eyes: "göz açıklığı", gaze: "bakış", lips: "dudak/diş tonu", beard: "sakal tonu", self: "öz düzeltme" };
export function describeRestorationIdentity(value) {
  const text = String(value || "");
  if (text === "v1;applied=0") return "Göz/ağız onarımları: hiçbiri uygulanmadı.";
  const m = /^v1;applied=(\d);total=([+-]\d\.\d{4})((?:;[a-z]{4,5}=[+-]\d\.\d{4}){1,9})$/.exec(text);
  if (!m) return "";
  const rows = m[3].split(";").filter(Boolean).map(part => part.split("=")).filter(([key]) => RESTORATION_NAMES[key]);
  if (!rows.length) return "";
  const fmt = v => v.replace(".", ",");
  return "Göz/ağız onarımlarının kimlik etkisi (ArcFace kosinüs farkı, yüzde değil): " +
    rows.map(([key, v]) => RESTORATION_NAMES[key] + " " + fmt(v)).join(", ") + " · toplam " + fmt(m[2]) +
    ". Ortak kimlik tabanı toplam kaybı sınırlar; fotoğrafın kendi yüzü geri gelirse bu değer düşer.";
}

// R128: the local redraw prompt's expression lock (flag) or what it would ask.
export function describeExpressionLock(value) {
  const m = /^v1;mode=(on|shadow);mouth=(open|closed|unknown)$/.exec(String(value || ""));
  if (!m) return "";
  const mouth = { open: "açık ağız korunur, fotoğrafta görünmeyen diş eklenmez", closed: "kapalı dudak korunur, diş gösterilmez", unknown: "ağız durumu ölçülemedi; genel 'diş ekleme' isteği" }[m[2]];
  return m[1] === "on"
    ? "İfade kilidi (deneysel, açık): " + mouth + "; bakış yönü korunması istendi. Modelin uyduğu ayrıca ölçülmedi."
    : "İfade kilidi kapalı (yalnız rapor): açık olsaydı " + mouth + " ve bakış yönünün korunması istenecekti.";
}

// R124: report-only, which identity swap model made the candidates.
const IDENTITY_MODEL_NAMES = { hyperswap_1b_256: "HyperSwap", alphaface_256: "AlphaFace", inswapper_128: "InSwapper" };
export function describeIdentityMethod(value) {
  const text = String(value || "");
  if (!text.startsWith("v1;winner=")) return "";
  const fields = text.split(";").slice(1);
  const name = (model) => IDENTITY_MODEL_NAMES[model] || model;
  const rows = [];
  let winner = "", would = "";
  for (const field of fields) {
    const [key, raw] = field.split("=");
    if (key === "winner") winner = raw;
    else if (key === "anatomy_first_would") would = raw;
    else {
      const parts = /^(\d+)\/(\d\.\d{3}|-?\d\.\d{3})\/(\d+)$/.exec(raw || "");
      if (parts) rows.push(name(key) + " " + parts[1] + " aday (" + parts[3] + " anatomisi temiz)");
    }
  }
  if (!rows.length) return "";
  let line = "Kimlik yöntemi (yalnız rapor): " + rows.join(", ") + ".";
  if (winner && winner !== "unknown") line += " Seçilen sonuç " + name(winner) + " ile üretildi.";
  if (would && would !== "none" && would !== winner) line += " Anatomisi temiz adaylar arasında en iyi kimlik " + name(would) + " ile geldi.";
  return line;
}

// R114: the user's opt-in adaptive finishing. "off" says nothing.
export function describeAdaptiveProfile(value) {
  const text = String(value || "");
  if (text === "on;stopped=yes") return "Adaptif bitirme (deneysel, senin seçimin): son turlar anlamlı kazanım getirmedi; en iyi doğrulanmış aday korunarak kalan turlar atlandı.";
  if (text === "on;stopped=no") return "Adaptif bitirme (deneysel, senin seçimin): turlar kazanım getirmeye devam etti; erken durdurma olmadı.";
  return "";
}

// R112: which measurable conditions limit the identity score of the result.
// Each is an engine estimate from numbers it already has; nothing changes.
const IDENTITY_LIMIT_TEXT = {
  "original-higher": "orijinal fotoğraftaki yüz sonuçtan daha yüksek puan alıyor; takas kimlik kaybettiriyor",
  "pose-gap": "referans fotoğraflarından hiçbiri bu baş açısına yakın değil",
  "small-face": "yüz kırpımda küçük, takas modeli yüzü büyüterek işliyor",
  "pool-flat": "farklı referans grupları aynı sonucu verdi, referans seçimi burada fark yaratmıyor",
  "at-reference-level": "sonuç zaten kendi fotoğraflarının birbirine benzediği düzeyde"
};
export function describeIdentityLimit(value) {
  const text = String(value || "");
  if (!text.startsWith("v1;")) return "";
  if (text === "v1;status=unmeasured") return "Kimliği sınırlayan etkenler: ölçülemedi.";
  const fields = Object.fromEntries(text.slice(3).split(";").map(part => part.split("=")));
  const cos = key => /^-?[01]\.\d{4}$/.test(fields[key] || "") ? Number(fields[key]) : null;
  const achieved = cos("achieved");
  if (achieved === null) return "";
  const limits = String(fields.limits || "").split(",").filter(name => IDENTITY_LIMIT_TEXT[name]);
  const fmt = v => v.toFixed(3).replace(".", ",");
  let line = "Kimliği sınırlayan etkenler (motor tahmini): ";
  line += limits.length ? limits.map(name => IDENTITY_LIMIT_TEXT[name]).join("; ") : "ölçülen etkenlerde belirgin bir sınır görülmedi";
  const facts = [];
  const before = cos("before");
  if (before !== null) facts.push("orijinal " + fmt(before) + ", sonuç " + fmt(achieved));
  if (fields.pose === "unmeasured") facts.push("baş açısı karşılaştırması ölçülmedi");
  else if (/^\d+$/.test(fields.pose_close || "")) facts.push("yakın açılı referans " + fields.pose_close);
  if (/^\d+$/.test(fields.pools || "") && Number(fields.pools) >= 2 && /^\d\.\d{3}$/.test(fields.pool_spread || ""))
    facts.push(fields.pools + " referans grubu arasında fark " + fields.pool_spread.replace(".", ","));
  return line + (facts.length ? " (" + facts.join(", ") + ")" : "") + ". ArcFace kosinüsü yüzde benzerlik değildir.";
}

// R111: each realism finalist starts a fresh worker that loads the diffusion
// models again. The engine reports the worker's own load and render seconds;
// the saving of a worker that stays loaded is an estimate, not a measurement.
export function describeRealismReload(value) {
  const text = String(value || "");
  if (!text.startsWith("v1;")) return "";
  const fields = Object.fromEntries(text.slice(3).split(";").map(part => part.split("=")));
  const launches = Number(fields.launches);
  if (!Number.isInteger(launches) || launches <= 0 || launches > 99) return "";
  const seconds = key => {
    const raw = fields[key];
    if (!/^\d{1,5}(?:\.\d)?$/.test(raw || "")) return null;
    return Number(raw);
  };
  const fmt = v => v.toFixed(1).replace(".", ",");
  const load = seconds("load_s"), first = seconds("first_load_s"), render = seconds("render_s");
  let line = "Gerçekçilik süreci: " + launches + " kez başlatıldı";
  if (load === null || first === null) return line + "; model yükleme süresi raporlanmadı (ölçülmedi).";
  line += ", model yükleme toplam " + fmt(load) + " sn (ilki " + fmt(first) + " sn)";
  if (render !== null) line += ", işleme toplam " + fmt(render) + " sn";
  const save = seconds("would_save_s");
  if (save !== null && fields.est === "1")
    line += ". Süreç açık kalsaydı yaklaşık " + fmt(save) + " sn kazanılabilirdi (tahmin, ölçülmedi)";
  return line + ".";
}

// R98: the R27 mouth gate correlates the mouth patch, opening included, so a
// swap that closed the mouth reads as misplaced. The engine also measures the
// upper lip band (which does not move with the jaw) and the share of the
// photo's inner-mouth contrast the result keeps. Report only by default.
export function describeMouthAlignment(value, preservation) {
  const text = String(value || "");
  if (!text.startsWith("v1;")) return "";
  if (text.includes("status=closed-in-photo")) return "";
  const status = /status=([a-z-]+)(?::([A-Za-z-]+))?/.exec(text);
  if (status) return "Ağız açıklığı (motor ölçümü): ölçülemedi" + (status[2] ? " (" + status[2] + ")" : "") + ".";
  const read = (key) => {
    const match = new RegExp("(?:^|;)" + key + "=([a-z]+|[0-9.]+)(?:;|$)").exec(text);
    return match ? match[1] : null;
  };
  const full = Number(read("full"));
  const anchorText = read("anchor");
  const anchor = Number(anchorText);
  const keepText = read("keep");
  const keep = Number(keepText);
  const parts = [];
  if (keepText && /^[0-9.]+$/.test(keepText)) {
    parts.push("fotoğraftaki ağız içi kontrastının %" + Math.round(keep * 100) + "'i korundu" + (keep <= 0.6 ? " (ağız kapanmış görünüyor)" : ""));
  } else parts.push("korunan ağız içi ölçülemedi");
  const offset = [];
  if (Number.isFinite(full)) offset.push("ağız bölgesi kayması " + full.toFixed(1) + " px");
  if (anchorText && /^[0-9.]+$/.test(anchorText)) offset.push("üst dudak bandı kayması " + anchor.toFixed(1) + " px");
  else if (anchorText === "weak") offset.push("üst dudak bandı zayıf eşleşti");
  if (offset.length) parts.push(offset.join(", "));
  let note = "";
  if (preservation === "alignment-uncertain" && anchorText && /^[0-9.]+$/.test(anchorText) && anchor <= 2.5) {
    note = " Onarım \"konum doğrulanamadı\" diye atlandı, ama üst dudak bandı hizalı; kayma büyük olasılıkla ağzın kapanmasından geliyor.";
  }
  return "Ağız açıklığı (yalnız rapor, seçimi değiştirmez): " + parts.join("; ") + "." + note;
}


// R97: opening height inside the photo's own eye outline (row count), shown
// beside the R44 contrast status. Report only; the engine decides with it
// only when its operator flag is on.
export function describeEyeHeight(value, contrastStatus) {
  const text = String(value || "");
  if (!text.startsWith("v1;")) return "";
  const status = /status=([a-z-]+)(?::([a-z-]+))?/.exec(text);
  if (status) return "Göz açıklığı yüksekliği (motor ölçümü): ölçülemedi" + (status[2] ? " (" + status[2] + ")" : "") + ".";
  const labels = { eye_r: "sağ göz", eye_l: "sol göz" };
  const states = { "closed-in-photo": "fotoğrafta kapalı/dar", "too-small": "ölçülemeyecek kadar küçük" };
  const parts = [];
  let lowered = 0;
  for (const [eye, label] of Object.entries(labels)) {
    const match = new RegExp("(?:^|;)" + eye + "=([a-z-]+|[0-9.]+)(?:;|$)").exec(text);
    if (!match) continue;
    const number = Number(match[1]);
    if (Number.isFinite(number) && /^[0-9.]+$/.test(match[1])) {
      if (number <= 0.7) lowered += 1;
      parts.push(label + " %" + Math.round(number * 100) + (number <= 0.7 ? " (kapak inmiş görünüyor)" : ""));
    } else if (states[match[1]]) parts.push(label + " " + states[match[1]]);
  }
  if (!parts.length) return "";
  const contrast = contrastStatus === "matched" && lowered
    ? " Kontrast kontrolü \"eşleşti\" dedi; iki ölçüm ayrışıyor, düzeltme bu yüzden denenmedi."
    : "";
  return "Göz açıklığı yüksekliği (fotoğrafın göz çizgisi içinde açık kalan satır payı; yalnız rapor, seçimi değiştirmez): " + parts.join(", ") + "." + contrast;
}

// R107: where each eye's dark iris/pupil sits in the delivered pixels against
// the photo, in eye widths. Report only; never changes the selection.
export function describeGazeShift(value) {
  const text = String(value || "");
  if (!text.startsWith("v1;")) return "";
  const status = /status=([a-z-]+)(?::([a-z-]+))?/.exec(text);
  const labels = { eye_r: "sağ göz", eye_l: "sol göz" };
  const states = { closed: "fotoğrafta kapalı/dar", "too-small": "ölçülemeyecek kadar küçük" };
  const parts = [];
  for (const [eye, label] of Object.entries(labels)) {
    const match = new RegExp("(?:^|;)" + eye + "=([a-z-]+|[+-][0-9.]+,[+-][0-9.]+)(?:;|$)").exec(text);
    if (!match) continue;
    if (states[match[1]]) { parts.push(label + " " + states[match[1]]); continue; }
    const [dx, dy] = match[1].split(",").map(Number);
    if (!Number.isFinite(dx) || !Number.isFinite(dy)) continue;
    const moved = Math.hypot(dx, dy);
    parts.push(label + " göz genişliğinin %" + Math.round(moved * 100) + "'i kadar" + (moved >= 0.12 ? " (bakış kaymış görünüyor)" : ""));
  }
  if (status && !parts.length) return "Bakış yönü (motor ölçümü): ölçülemedi" + (status[2] ? " (" + status[2] + ")" : "") + ".";
  if (!parts.length) return "";
  const diverged = /(?:^|;)diverged=1(?:;|$)/.test(text) ? " İki göz ters yönlere kaymış görünüyor." : "";
  return "Bakış yönü (koyu iris/göz bebeği merkezinin fotoğrafa göre kayması; tahmini ölçüm, yalnız rapor, seçimi değiştirmez): " + parts.join(", ") + "." + diverged;
}

// R108: lip colour/brightness and visible teeth brightness against the skin
// around the mouth, photo vs delivered pixels. Report only.
const LIP_FLAG_TEXT = { "lips-pale": "dudak solmuş görünüyor", "lips-flushed": "dudak fazla kızarmış görünüyor",
  "lips-lighter": "dudak cilde göre açılmış", "lips-darker": "dudak cilde göre koyulaşmış",
  "teeth-brighter": "dişler fotoğrafa göre fazla parlak", "teeth-duller": "dişler matlaşmış veya kaybolmuş" };
export function describeLipTone(value) {
  const text = String(value || "");
  if (!text.startsWith("v1;")) return "";
  const status = /(?:^|;)status=([a-z-]+)(?::([a-z-]+))?/.exec(text);
  if (status) return "Dudak ve diş tonu (motor ölçümü): ölçülemedi" + (status[2] ? " (" + status[2] + ")" : "") + ".";
  const lips = /(?:^|;)lips=([+-]\d{1,3}\.\d),([+-]\d{1,3}\.\d),([+-]\d{1,3}\.\d)(?:;|$)/.exec(text);
  if (!lips) return "";
  const parts = [`dudak parlaklığı cilde göre ${lips[1].startsWith("-") ? "−" : "+"}%${Math.abs(Number(lips[1])).toFixed(0)}`,
    `kırmızılık ${lips[2].startsWith("-") ? "−" : "+"}${Math.abs(Number(lips[2])).toFixed(1).replace(".", ",")}`];
  const teeth = /(?:^|;)teeth=([+-]\d{1,3}\.\d|closed|hidden)(?:;|$)/.exec(text);
  if (teeth) parts.push(teeth[1] === "closed" ? "ağız kapalı" : teeth[1] === "hidden" ? "diş görünmüyor"
    : `diş parlaklığı ${teeth[1].startsWith("-") ? "−" : "+"}%${Math.abs(Number(teeth[1])).toFixed(0)}`);
  const flags = (/(?:^|;)flags=([a-z,-]+)(?:;|$)/.exec(text)?.[1] || "").split(",").map(f => LIP_FLAG_TEXT[f]).filter(Boolean);
  return "Dudak ve diş tonu (çevredeki cilde göre fotoğraf–sonuç farkı; tahmini ölçüm, yalnız rapor, seçimi değiştirmez): "
    + parts.join(", ") + "." + (flags.length ? " Uyarı: " + flags.join(", ") + "." : "");
}

// R109: lower face against the cheeks in the delivered pixels, beside the
// person's own relation from the 25-photo profile. Report only.
export function describeBeardTone(value) {
  const text = String(value || "");
  if (!text.startsWith("v1;")) return "";
  const status = /(?:^|;)status=([a-z-]+)(?::([a-z-]+))?/.exec(text);
  if (status) return "Sakal tonu (motor ölçümü): ölçülemedi" + (status[2] ? " (" + status[2] + ")" : "") + ".";
  const num = "([+-]\\d{1,3}\\.\\d)";
  const delivered = new RegExp("(?:^|;)delivered=" + num + "," + num + "," + num + "(?:;|$)").exec(text);
  if (!delivered) return "";
  const signed = raw => { const n = Math.round(Math.abs(Number(raw))); return n === 0 ? "0" : (raw.startsWith("-") ? "−" : "+") + n; };
  const parts = [`sonuçta alt yüz yanaktan ${signed(delivered[1])} L`];
  const person = new RegExp("(?:^|;)person=" + num + "," + num + "," + num + "(?:;|$)").exec(text);
  const gap = /(?:^|;)gap=([+-]\d{1,3}\.\d)(?:;|$)/.exec(text);
  if (person) parts.push(`kişinin kendi fotoğraflarında ${signed(person[1])} L` + (gap ? ` (fark ${signed(gap[1])})` : ""));
  else parts.push("kişinin profili ölçülmedi");
  const texture = /(?:^|;)texture=(\d{1,2}\.\d{2})(?:;|$)/.exec(text);
  if (texture) parts.push(`ince doku yanağın ${texture[1].replace(".", ",")} katı`);
  const flagText = { "beard-lighter": "sakal kişinin kendisinden belirgin açık", "beard-smoothed": "sakal dokusu yumuşamış görünüyor" };
  const flags = (/(?:^|;)flags=([a-z,-]+)(?:;|$)/.exec(text)?.[1] || "").split(",").map(f => flagText[f]).filter(Boolean);
  return "Sakal tonu (alt yüzün yanağa göre farkı, Lab L; tahmini ölçüm, yalnız rapor, seçimi değiştirmez): "
    + parts.join(", ") + "." + (flags.length ? " Uyarı: " + flags.join(", ") + "." : "");
}

// R110: the photo's own light profile and the tone mode an adaptive step would
// pick. Shadow: the engine keeps its current tone setting.
const SCENE_PROFILE_TEXT = { "low-light": "loş/gece ışığı", "high-key": "çok parlak/kar gibi",
  "colour-cast": "renkli ışık", "colour-near-face": "yüzün yanında güçlü renk (saç/kıyafet)", normal: "olağan ışık" };
const TONE_MODE_TEXT = { partial: "kısmi ton düzeltmesi", full: "tam ton düzeltmesi", skip: "ton düzeltmesi yok" };
const TONE_WOULD_TEXT = { partial: "kısmi ton düzeltmesini", full: "tam ton düzeltmesini", skip: "ton düzeltmesini atlamayı" };
export function describeSceneLight(value) {
  const text = String(value || "");
  if (!text.startsWith("v1;")) return "";
  if (/(?:^|;)status=/.test(text)) return "Sahne ışığı (motor ölçümü): ölçülemedi.";
  const field = key => new RegExp("(?:^|;)" + key + "=([a-z,-]+)(?:;|$)").exec(text)?.[1];
  const profiles = (field("profile") || "").split(",").map(p => SCENE_PROFILE_TEXT[p]).filter(Boolean);
  const now = TONE_MODE_TEXT[field("tone_now")];
  const would = TONE_WOULD_TEXT[field("tone_would")];
  if (!profiles.length || !would) return "";
  const same = field("tone_now") === field("tone_would");
  return "Sahne ışığı (fotoğrafın kendisinden, gölge): " + profiles.join(", ") + ". "
    + (same ? `Uyarlamalı ton seçimi de bugünkü ayarı (${now}) seçerdi.`
      : `Uyarlamalı ton seçimi ${would} seçerdi; motor bugünkü ayarda kaldı${now ? " (" + now + ")" : ""}.`);
}
