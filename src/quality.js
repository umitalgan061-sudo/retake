// Reading the engine's ArcFace scores for display. ArcFace cosine similarity is
// shown as a 0–100 score; it is a resemblance measure, not proof of identity.

export function parseSimilarity(value) {
  if (value === null || value === undefined || String(value).trim() === "") return null;
  const number = Number(value);
  return Number.isFinite(number) && number >= -1 && number <= 1 ? number : null;
}

export function similarityScore(cosine) {
  return cosine === null || cosine === undefined ? null : Math.max(0, Math.min(100, Math.round(cosine * 100)));
}

// Thresholds follow common ArcFace (w600k) practice: same-person photos
// usually score above ~0.4; above ~0.55 is a strong match.
export function similarityVerdict(score) {
  if (score === null || score === undefined) return "";
  if (score >= 55) return "Çok güçlü";
  if (score >= 42) return "Güçlü";
  if (score >= 30) return "Orta";
  return "Zayıf";
}

// How the result compares with the person's own photos: their typical
// similarity to each other is the realistic ceiling for "looks like them".
export function referenceComparison(after, referenceMedian) {
  const score = similarityScore(after);
  const level = similarityScore(parseSimilarity(referenceMedian));
  if (score === null || level === null || level <= 0) return "";
  if (score >= level - 2) return `fotoğraflarınla aynı düzeyde (${level})`;
  return `fotoğraflarının düzeyi ${level}`;
}

/**
 * R41: identity relative to the person's own photos. 100 means "as close as
 * this person's own photographs are to their consensus" (the photo level),
 * the real ceiling: two different photos of one person never reach cosine
 * 0.99. A different person stays near 0 on this scale (cosine ≈ 0.06).
 */
export function relativeIdentity(after, photoLevel) {
  const value = parseSimilarity(after);
  const level = parseSimilarity(photoLevel);
  if (value === null || level === null || level < 0.4 || level > 0.99) return null;
  return Math.max(0, Math.min(100, Math.round((value / level) * 100)));
}

export function describeSimilarity(after, before, referenceMedian = null) {
  const score = similarityScore(after);
  if (score === null) return "";
  const rawBefore = parseSimilarity(before);
  const previous = rawBefore === null ? null : rawBefore <= 0.005 ? rawBefore.toFixed(4).replace(".", ",") + " (kosinüs)" : similarityScore(rawBefore);
  // Scores shown as integers hide genuine small changes: 0.825–0.834
  // all display as 83. Show one decimal, never claim a calibrated percent.
  const decimalScore = (Number(after) * 100).toFixed(1).replace(".", ",");
  const relative = relativeIdentity(after, referenceMedian);
  if (relative !== null) {
    const level = (parseSimilarity(referenceMedian) * 100).toFixed(1).replace(".", ",");
    return `Kimlik: kendi fotoğraflarına göre %${relative} (kosinüs ${decimalScore}; fotoğraflarının düzeyi ${level}) · ` +
      similarityVerdict(score) + (previous === null ? "" : ` · orijinal ${previous}`);
  }
  const comparison = referenceComparison(after, referenceMedian);
  return `Kimlik benzerliği ${decimalScore} · ${similarityVerdict(score)}` +
    (comparison ? ` · ${comparison}` : "") +
    (previous === null ? "" : ` · orijinal ${previous}`);
}

const NATURALNESS_WORDS = { border: "kenar", tone: "ten uyumu", grain: "gren", detail: "detay", light: "ışık" };

/** Engine's photographic naturalness (0–100) and its checks ("border=89,tone=100,…"). */
export function parseNaturalness(value, checksValue = "") {
  if (value === null || value === undefined || String(value).trim() === "") return null;
  const score = Number(value);
  if (!Number.isFinite(score) || score < 0 || score > 100) return null;
  const checks = {};
  String(checksValue || "").split(",").forEach((part) => {
    const [name, raw] = part.split("=");
    const number = Number(raw);
    if (name && Number.isFinite(number)) checks[name.trim()] = number;
  });
  return { score, checks };
}

/** "Gerçeklik 88/100" plus the weakest check when one clearly lags. */
export function describeNaturalness(naturalness) {
  if (!naturalness || !Number.isFinite(naturalness.score)) return "";
  const text = `Gerçeklik ${Math.round(naturalness.score)}/100`;
  const entries = Object.entries(naturalness.checks || {});
  if (!entries.length) return text;
  const [name, value] = entries.reduce((low, item) => (item[1] < low[1] ? item : low));
  return value < 70 ? `${text} · zayıf: ${NATURALNESS_WORDS[name] || name}` : text;
}

/** Index of the most similar result, or -1 when none has a score. */
export function bestResultIndex(results) {
  let best = -1;
  (Array.isArray(results) ? results : []).forEach((item, index) => {
    if (typeof item?.similarity !== "number") return;
    if (best === -1 || item.similarity > results[best].similarity) best = index;
  });
  return best;
}

/** Profile health from the engine's ArcFace screen of the 25 references. */
export function describeProfileHealth(medianValue, outlierValue) {
  const median = parseSimilarity(medianValue);
  const outliers = String(outlierValue || "")
    .split(",")
    .map((value) => Number(value.trim()))
    .filter((value) => Number.isInteger(value) && value > 0);
  if (median === null && outliers.length === 0) return null;
  const parts = [];
  if (median !== null) {
    const score = similarityScore(median);
    parts.push(`Referans uyumu ${score} · ${similarityVerdict(score)}`);
  }
  parts.push(outliers.length
    ? `Diğerlerine benzemeyen: ${outliers.map((n) => "Referans " + String(n).padStart(2, "0")).join(", ")} (etkisi azaltıldı)`
    : "Aykırı fotoğraf yok");
  return { median, outliers, text: parts.join(" · "), warn: outliers.length > 0 || (median !== null && median < 0.3) };
}


// Native-resolution face-interior change diagnostic. Not a beauty or identity
// score. Ignore perimeter changes: a seam alone cannot certify face editing.
export function measureFaceEdit(source,output,width,height,bounds){
  if(source.length!==width*height*4||output.length!==source.length)throw new RangeError("Görüntü ölçüsü geçersiz.");
  const {x,y,width:w,height:h}=bounds;
  if(![x,y,w,h].every(Number.isFinite)||w<=0||h<=0)throw new RangeError("Yüz alanı geçersiz.");
  let count=0,changed=0,sum=0;
  for(let py=Math.max(0,Math.floor(y+h*.11));py<Math.min(height,Math.ceil(y+h*.89));py++){
    for(let px=Math.max(0,Math.floor(x+w*.14));px<Math.min(width,Math.ceil(x+w*.86));px++){
      if(((px+.5-x-w*.5)/(w*.36))**2+((py+.5-y-h*.5)/(h*.39))**2>1)continue;
      const i=(py*width+px)*4;
      const delta=Math.max(Math.abs(source[i]-output[i]),Math.abs(source[i+1]-output[i+1]),Math.abs(source[i+2]-output[i+2]));
      count++;sum+=delta;if(delta>=8)changed++;
    }
  }
  const changedRatio=count?changed/count:0,meanDelta=count?sum/count:0;
  return {changedRatio,meanDelta,meaningful:changedRatio>=.03&&meanDelta>=1.5};
}


// Distinguish configured from attempted and selected. The engine supplies
// these statuses from actual execution, never infer them from readiness.
export function describeFluxStatus(value) {
  return ({
    "accepted": "FLUX.2 · finalde kullanıldı",
    "quality-rejected": "FLUX.2 · doku kontrolünde elendi",
    "identity-or-detail-rejected": "FLUX.2 · kimlik veya detay kazanımı yetersiz",
    "identity-loss": "FLUX.2 · kimlik kaybı nedeniyle elendi",
    "identity-unmeasured": "FLUX.2 · kimlik ölçümü doğrulanamadı",
    "detail-gain-insufficient": "FLUX.2 · ek doku kazanımı yetersiz",
    "candidate-not-selected": "FLUX.2 · başka aday seçildi",
    "finalist-not-selected": "FLUX.2 · önceki doğrulanmış sonuç korundu",
    "worker-error": "FLUX.2 · yerel düzenleme hatası",
    "finalist-error": "FLUX.2 · finalist aşaması tamamlanamadı",
    "not-attempted": "FLUX.2 · bu işlemde denenmedi",
    "budget-stopped": "FLUX.2 · kazanım getirmediği için bu işte durduruldu",
    "redraw-polish": "FLUX.2 · hedef zaten FLUX ile çizildi; pekiştirmede yeniden çalıştırılmadı",
    "not-configured": "FLUX.2 · yapılandırılmadı"
  })[value] || "";
}

// NVIDIA görsel jürisi (Hafize üzerinden) yalnız kimliği eşit finalistler arasında seçer.
// Bu bir fotoğraf gerçekliği oylamasıdır; kimlik veya gerçeklik yüzdesi değildir.
export function describeNvidiaJudge(outcome, votes = null, agreement = null, layout = "") {
  const count = Number.isInteger(votes) && votes > 0 ? votes : null;
  const share = Number.isFinite(agreement) && agreement > 0 && agreement <= 1 ? Math.round(agreement * 100) : null;
  const sheet = layout === "review-sheet" && (outcome === "switched" || outcome === "kept") ? ", göz ve ağız yakın planlarıyla" : "";
  const detail = count && share !== null ? ` (${count} oy, %${share} uzlaşı${sheet})` : sheet ? ` (${sheet.slice(2)})` : "";
  return ({
    "switched": "NVIDIA jürisi daha doğal görünen finalisti seçti" + detail,
    "kept": "NVIDIA jürisi yerel seçimi onayladı" + detail,
    "abstain": "NVIDIA jürisi kararsız kaldı; yerel seçim korundu",
    "local-guard": "NVIDIA önerisi yerel kalite kontrolünü geçemedi; doğrulanmış sonuç korundu",
    "error": "NVIDIA jürisine ulaşılamadı; yerel seçim korundu",
    "single-finalist": "NVIDIA jürisi: kimliği eşit ikinci aday çıkmadı",
    "learned-skip": "NVIDIA jürisi bu kişinin son 3 işinde hep kararsız kaldı; bu işte sorulmadı, yerel seçim korundu"
  })[outcome] || "";
}


function readFinite(value) {
  if (value === null || value === undefined || String(value).trim() === "") return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}
export function describeAdaptiveQuality(after, before, target, attempts) {
  const a = parseSimilarity(after), b = parseSimilarity(before), t = parseSimilarity(target);
  if (a === null || t === null) return "";
  const gain = b === null ? null : a-b;
  const format = n => (n*100).toFixed(1).replace(".", ",");
  return [
    a >= t-.001 ? "profil arama hedefi karşılandı" : "profil arama hedefi karşılanamadı",
    "hedef "+format(t),
    gain === null ? "" : "kimlik puanı farkı "+(gain>=0?"+":"")+format(gain),
    Number.isInteger(attempts) && attempts>0 ? attempts+" finalist denemesi" : ""
  ].filter(Boolean).join(" · ");
}
export function describeFluxMetrics(identityDelta, detailDelta, strength) {
  const i=readFinite(identityDelta), d=readFinite(detailDelta), s=readFinite(strength);
  const fmt=n=>(n>=0?"+":"")+(n*100).toFixed(1).replace(".",",");
  return [
    i!==null && Math.abs(i)<=2 ? "FLUX kimlik farkı "+fmt(i) : "",
    d!==null && Math.abs(d)<=1 ? "doku puanı farkı "+fmt(d) : "",
    s!==null && s>0 && s<=.5 ? "karışım %"+(s*100).toFixed(1).replace(/\.0$/,"").replace(".",",") : ""
  ].filter(Boolean).join(" · ");
}
export function describeJudgeError(code) {
  if (/^http-[45][0-9]{2}$/.test(code)) {
    const status=Number(code.slice(5));
    if (status===401 || status===403) return "jüri proje yetkilendirmesi reddedildi (HTTP "+status+")";
    if (status===429) return "jüri kota/hız sınırı (HTTP 429)";
    return "jüri sunucu yanıtı HTTP "+status;
  }
  return ({tls:"jüri TLS sertifika doğrulama sorunu",timeout:"jüri zaman aşımı",network:"jüri ağ bağlantısı sorunu","payload-too-large":"jüri kırpım boyutu sınırı"})[code] || "";
}

// Above the person's own photo level a higher ArcFace score is not "more
// like them"; the engine then picks the most photographic candidate.
export function describeIdentitySufficiency(value) {
  return value === "yes" ? "Kimlik fotoğraflarının düzeyinde; adaylar arasından en doğal görünen seçildi" : "";
}

// Self-test: when the target is one of the person's own reference photos,
// the original face is the right answer. SSIM 1 / ΔE 0 mean identical; for
// scale, re-saving the same photo as JPEG gives about 0.97 / 1.3.
export function describeSelfFidelity(value) {
  const match = /^ssim:(-?\d+(?:\.\d+)?),deltaE:(\d+(?:\.\d+)?)$/.exec(String(value || "").trim());
  if (!match) return "";
  const ssim = Number(match[1]);
  const deltaE = Number(match[2]);
  if (!Number.isFinite(ssim) || ssim < -1 || ssim > 1 || !Number.isFinite(deltaE) || deltaE < 0 || deltaE > 200) return "";
  const comma = (number, digits) => number.toFixed(digits).replace(".", ",");
  return `Öz-test (fotoğraf referanslarında da var): orijinale yapısal benzerlik ${comma(ssim, 2)} · renk farkı ΔE ${comma(deltaE, 1)} (aynı fotoğrafın JPEG yeniden kaydı ≈ 0,97 · 1,3)`;
}

// Learned Ultra order: which variants ran first, and on what evidence.
export function describeUltraSchedule(mode, samples) {
  const count = Number.isInteger(samples) && samples > 0 ? samples : null;
  if (mode === "learned-fidelity") {
    return "Öğrenilmiş sıra: öz-testlerde senin yüzünde en doğal ölçülen ayarlar önce denendi" + (count ? ` (${count} ölçüm)` : "");
  }
  if (mode === "learned-context-fidelity" || mode === "learned-context-balanced") {
    return "Öğrenilmiş sıra: benzer referans poz uyumundaki önceki ölçümler" + (count ? ` (${count} ölçüm)` : "");
  }
  if (mode === "learned-balanced") {
    return "Öğrenilmiş sıra: kimlik ve fotoğraf kalitesi birlikte değerlendirildi" + (count ? ` (${count} ölçüm)` : "");
  }
  if (mode === "learned-proxy") {
    return "Öğrenilmiş sıra: önceki işlemlerde fotoğraf ayrıntısını en iyi koruyan ayarlar önce denendi" + (count ? ` (${count} tur)` : "");
  }
  return "";
}

// Quality depth (engine v23+): what the longer search actually did.
export function describeUltraDepth(depth, refinements = "", realismFinalists = null) {
  const names = { deep: "Derin arama", max: "En yüksek kalite araması" };
  if (!Object.hasOwn(names, depth)) return "";
  const parts = [names[depth]];
  const match = /^(\d+)\/(\d+)$/.exec(typeof refinements === "string" ? refinements : "");
  if (match && Number(match[2]) > 0) {
    parts.push(Number(match[1]) > 0
      ? `ince ayar sonucu ${match[1]} adımda iyileştirdi (${match[2]} denendi)`
      : `${match[2]} ince ayar denendi, en iyi ızgara ayarı korundu`);
  }
  if (Number.isInteger(realismFinalists) && realismFinalists > 1) {
    parts.push(`${realismFinalists} gerçekçilik finalisti karşılaştırıldı`);
  }
  return parts.join(" · ");
}

// Finest features (engine v24+): eyes, brows, lips, nose tip, teeth and
// catchlights, each measured against the photo on the target mesh.
const FINE_FEATURE_LABELS = Object.freeze({
  eye_r: "sağ göz", eye_l: "sol göz", brow_r: "sağ kaş", brow_l: "sol kaş",
  lips: "dudak", nose_tip: "burun ucu", mouth_inner: "dişler"
});

export function parseFineDetail(value) {
  if (typeof value !== "string" || !value) return [];
  return value.split(",").map((part) => {
    const match = /^([a-z_]+):(\d+(?:\.\d+)?)>(\d+(?:\.\d+)?)$/.exec(part.trim());
    if (!match || !Object.hasOwn(FINE_FEATURE_LABELS, match[1])) return null;
    const before = Number(match[2]);
    const after = Number(match[3]);
    return Number.isFinite(before) && Number.isFinite(after) && before <= 10 && after <= 10
      ? { name: match[1], label: FINE_FEATURE_LABELS[match[1]], before, after }
      : null;
  }).filter(Boolean);
}

function decimal(value) {
  return value.toFixed(2).replace(".", ",");
}

export function describeFineFeatures(decision, detail = "", catchlights = "", sclera = "") {
  const lights = /^(\d+)\/(\d+)$/.exec(typeof catchlights === "string" ? catchlights : "");
  const restoredLights = lights ? Number(lights[1]) : 0;
  const whites = /^(\d+)\/(\d+)$/.exec(typeof sclera === "string" ? sclera : "");
  const correctedWhites = whites ? Number(whites[1]) : 0;
  if (decision === "applied") {
    const changed = parseFineDetail(detail)
      .filter((item) => Math.abs(item.after - item.before) >= 0.02)
      .slice(0, 4)
      .map((item) => `${item.label} ${decimal(item.before)}→${decimal(item.after)}`);
    const parts = ["İnce bölgeler iyileştirildi" + (changed.length ? ` (fotoğrafa göre ayrıntı: ${changed.join(", ")})` : "")];
    if (restoredLights > 0) parts.push(`göz ışığı ${restoredLights}/${lights[2]} gözde geri getirildi`);
    if (correctedWhites > 0) parts.push(`göz akı tonu ${correctedWhites}/${whites[2]} gözde fotoğrafın ışığına uyarlandı`);
    return parts.join(" · ");
  }
  if (decision === "unchanged") return "göz, kaş ve dudak ayrıntısı fotoğrafla uyumlu";
  if (decision === "identity-loss") return "ince bölge iyileştirmesi kimliği korumadığı için uygulanmadı";
  if (decision === "detail-gate") return "ince bölge adayı ayrıntı kontrolünü geçemedi";
  if (decision === "region-regression") return "göz/dudak ayrıntısı kaybı nedeniyle ince düzeltme uygulanmadı";
  if (decision === "no-gain") return "ince bölge düzeltmesi ölçülebilir kazanç sağlamadı; sonuç korundu";
  return "";
}


export function describePortraitEvidence(value, appearance) {
  const labels={moustache:"bıyık",chin:"çene",jaw_l:"sol çene",jaw_r:"sağ çene",lower_face:"alt yüz"};
  const seen=new Set();
  const rows=String(value || "").split(",").map(part=>{
    const match=/^([a-z_]+):(\d+(?:\.\d+)?)>(\d+(?:\.\d+)?)\/(\d+(?:\.\d+)?)>(\d+(?:\.\d+)?)$/.exec(part);
    if(!match || !Object.hasOwn(labels,match[1]) || seen.has(match[1])) return "";
    const [a,b,e1,e2]=match.slice(2).map(Number);
    if(![a,b,e1,e2].every(Number.isFinite)||a>255||b>255||e1>1||e2>1) return "";
    seen.add(match[1]);
    return labels[match[1]]+" "+a.toFixed(2).replace(".",",")+"→"+b.toFixed(2).replace(".",",");
  }).filter(Boolean);
  const score=readFinite(appearance);
  return [rows.length?"Alt yüz mutlak doku enerjisi (önce→sonra): "+rows.join(", "):"",
    score!==null && score>=0 && score<=1?"referans alt yüz görünüm uyumu "+score.toFixed(2).replace(".",",")+" / 1 (doku/kontrast)":""].filter(Boolean).join(" · ");
}


// Geometry is re-detected on the delivered photograph, never copied from
// the source mesh. Ratios describe expression/shape, not biometric identity.
export function portraitGeometry(mesh,width,height) {
  if (!Array.isArray(mesh)||mesh.length!==478||!Number.isFinite(width)||!Number.isFinite(height)||Math.min(width,height)<=0) return null;
  const points=mesh.map(p=>p&&Number.isFinite(p.x)&&Number.isFinite(p.y)?[p.x*width,p.y*height]:null);
  const distance=(a,b)=>points[a]&&points[b]?Math.hypot(points[a][0]-points[b][0],points[a][1]-points[b][1]):NaN;
  const faceWidth=distance(234,454),faceHeight=distance(10,152),eyeR=distance(33,133),eyeL=distance(362,263),mouth=distance(61,291);
  if (![faceWidth,faceHeight,eyeR,eyeL,mouth].every(Number.isFinite)||faceWidth<32||faceHeight<32||Math.min(eyeR,eyeL,mouth)<4) return null;
  const values={rightEye:distance(159,145)/eyeR,leftEye:distance(386,374)/eyeL,
    mouthOpen:distance(13,14)/mouth,mouthWidth:mouth/faceWidth,noseWidth:distance(98,327)/faceWidth,
    jawWidth:distance(172,397)/faceWidth,faceRatio:faceWidth/faceHeight};
  return Object.values(values).every(v=>Number.isFinite(v)&&v>=0&&v<3)?{width:Math.round(faceWidth),height:Math.round(faceHeight),values}:null;
}

export function describeExpressionChange(report) {
  const source = report?.source;
  const delivered = report?.delivered;
  if (!(source?.width >= 64 && delivered?.width >= 64)) return "";
  const parts = [];
  const before = source.values?.mouthOpen;
  const after = delivered.values?.mouthOpen;
  if ([before, after].every(value => Number.isFinite(value) && value >= 0 && value <= 1)) {
    const gap = Math.abs(before - after);
    if (!(gap < 0.065 || gap < 0.4 * Math.max(before, after))) {
      parts.push(after < before ? "Son PNG’de ağız açıklığı belirgin azaldı" : "Son PNG’de ağız açıklığı belirgin arttı");
    }
  }
  // R44: lowered lids (11 Dec: 0.30→0.19 and 0.23→0.13) read as a squint.
  const eyes = [["rightEye", "sağ"], ["leftEye", "sol"]].filter(([key]) => {
    const a = source.values?.[key];
    const b = delivered.values?.[key];
    return [a, b].every(value => Number.isFinite(value) && value >= 0 && value <= 1.5) && a >= 0.12 && a - b >= 0.06 && b <= 0.7 * a;
  }).map(([, side]) => side);
  if (eyes.length === 2) parts.push("Son PNG’de iki göz de belirgin daha kapalı");
  else if (eyes.length === 1) parts.push(`Son PNG’de ${eyes[0]} göz belirgin daha kapalı`);
  return parts.join(" · ");
}

export function describePortraitGeometry(report) {
  if (!report?.source) return "";
  const s=report.source, d=report.delivered;
  const size=Number.isFinite(s.width)&&Number.isFinite(s.height)?"giriş yüz alanı "+s.width+"×"+s.height+" px":"";
  if (!d) return [size,"son geometri ölçülemedi"].filter(Boolean).join(" · ");
  const labels={rightEye:"sağ göz açıklığı",leftEye:"sol göz açıklığı",mouthOpen:"ağız açıklığı",mouthWidth:"ağız genişliği",noseWidth:"burun genişliği",jawWidth:"çene genişliği",faceRatio:"yüz oranı"};
  const rows=Object.entries(labels).map(([key,label])=>{
    const a=s.values?.[key],b=d.values?.[key];
    if(!Number.isFinite(a)||!Number.isFinite(b))return "";
    return label+" "+a.toFixed(2).replace(".",",")+"→"+b.toFixed(2).replace(".",",");
  }).filter(Boolean);
  return [size,rows.length?"Giriş→çıktı geometri oranları: "+rows.join(", "):""].filter(Boolean).join(" · ");
}


// Native input evidence: no synthetic upscale is counted as real detail.
export function sourcePortraitQuality(rgba,width,height,bounds) {
  if (!rgba||rgba.length!==width*height*4||!Number.isInteger(width)||!Number.isInteger(height)||
      !bounds||![bounds.x,bounds.y,bounds.width,bounds.height].every(Number.isFinite)||Math.min(bounds.width,bounds.height)<16) return null;
  const x0=Math.max(1,Math.ceil(bounds.x+bounds.width*.15)),x1=Math.min(width-1,Math.floor(bounds.x+bounds.width*.85));
  const y0=Math.max(1,Math.ceil(bounds.y+bounds.height*.15)),y1=Math.min(height-1,Math.floor(bounds.y+bounds.height*.90));
  if(x1-x0<8||y1-y0<8)return null;
  const stride=Math.max(1,Math.floor(Math.max(x1-x0,y1-y0)/300));
  const luma=i=>.2126*rgba[i]+.7152*rgba[i+1]+.0722*rgba[i+2];
  let count=0,squared=0,dark=0,bright=0;
  for(let y=y0;y<y1;y+=stride)for(let x=x0;x<x1;x+=stride){
    const i=(y*width+x)*4, v=luma(i);
    const high=4*v-luma(i-4)-luma(i+4)-luma(i-width*4)-luma(i+width*4);
    squared+=high*high; dark+=v<20?1:0;bright+=v>245?1:0;count++;
  }
  return count?{width:Math.round(bounds.width),height:Math.round(bounds.height),edgeEnergy:Math.sqrt(squared/count),clippedFraction:(dark+bright)/count}:null;
}

export function describeSourcePortraitQuality(value) {
  if(!value||![value.width,value.height,value.edgeEnergy,value.clippedFraction].every(Number.isFinite))return "";
  return ["yerel giriş yüzü "+value.width+"×"+value.height+" px",
    "giriş kenar enerjisi "+value.edgeEnergy.toFixed(1).replace(".",","),
    "çok koyu/açık piksel %"+(100*value.clippedFraction).toFixed(1).replace(".",","),
    Math.min(value.width,value.height)<96?"küçük yüz: gerçek giriş ayrıntısı sınırlı":""].filter(Boolean).join(" · ");
}


export function describeNeckEvidence(value) {
  const match=/^lab:(\d+(?:\.\d+)?),luma:(-?\d+(?:\.\d+)?)$/.exec(String(value || ""));
  if(!match)return "";
  const [lab,luma]=match.slice(1).map(Number);
  if(!Number.isFinite(lab)||!Number.isFinite(luma)||lab>50||Math.abs(luma)>30)return "";
  return "boyun renk düzeltmesi (Lab kanal birimi) "+lab.toFixed(2).replace(".",",")+
    " · boyun açıklık farkı "+luma.toFixed(2).replace(".",",");
}

// Compare decoded PNG pixels. Transparent hidden RGB has no visible meaning.
export function sameVisiblePixels(expected, actual) {
  if (!expected || !actual || expected.length !== actual.length || expected.length % 4) return false;
  for (let i=0;i<expected.length;i+=4) {
    if(expected[i+3]!==actual[i+3]) return false;
    if(expected[i+3]!==0 && (expected[i]!==actual[i] || expected[i+1]!==actual[i+1] || expected[i+2]!==actual[i+2])) return false;
  }
  return true;
}

// R39: input assessment before a job starts. Observed in production Max
// reports: a 104×138 px face turned -32° stayed at ArcFace 0.84 in three
// revisions, while a frontal-enough 79×104 px face reached the reference
// level (0.8925). So size and angle are RISKS, not predictions: the text says
// what may be limited and never promises or forecasts a score.
export const INPUT_SMALL_FACE_PX = 150;
export const INPUT_TINY_FACE_PX = 96;
export const INPUT_TURNED_DEGREES = 25;
export const INPUT_PROFILE_DEGREES = 40;

/**
 * Approximate head turn from the 2D FaceLandmarker mesh (normalized points).
 *
 * The cheek points 234/454 sit near ±90° on the head, so the nose tip's
 * offset along the cheek-to-cheek line grows like tan(yaw), not sin(yaw).
 * R40: the R39 asin version read a head the engine's 3D fit measured at -30°
 * as a "profile" (≥40°) in a production report. Prefer
 * estimateYawFromShape3d, which uses the mesh depth; this is the fallback.
 */
export function estimateYawFromMesh(mesh, width = 1, height = 1) {
  if (!Array.isArray(mesh) || mesh.length < 468) return null;
  const pick = (index) => {
    const point = mesh[index];
    return point && Number.isFinite(point.x) && Number.isFinite(point.y) ? { x: point.x * width, y: point.y * height } : null;
  };
  const left = pick(234), right = pick(454), nose = pick(1);
  if (!left || !right || !nose) return null;
  const span = Math.hypot(right.x - left.x, right.y - left.y);
  if (!(span > 1e-6)) return null;
  // Position of the nose tip along the cheek-to-cheek line (0 = frontal).
  const along = ((nose.x - left.x) * (right.x - left.x) + (nose.y - left.y) * (right.y - left.y)) / (span * span);
  const offset = Math.max(-3, Math.min(3, 2 * along - 1));
  return Math.round(Math.atan(offset) * 180 / Math.PI);
}

/**
 * Head turn from the pose-free 3D sample (face-shape.js shapeSampleFromMesh:
 * pixel x/y, depth z on the x scale). The outer and inner eye-corner pairs
 * (rigid points 33/263 and 133/362) give the face's left-right axis in 3D;
 * its depth component is the turn. Null without real depth, so the caller
 * can fall back to the 2D estimate instead of reading a flat mesh as frontal.
 */
export function estimateYawFromShape3d(sample) {
  const rigid = sample?.rigid;
  if (!Array.isArray(rigid) || rigid.length < 4) return null;
  const [outerRight, innerRight, outerLeft, innerLeft] = rigid;
  const points = [outerRight, innerRight, outerLeft, innerLeft];
  if (points.some((point) => !Array.isArray(point) || point.length < 3 || point.some((value) => !Number.isFinite(value)))) return null;
  if (rigid.every((point) => !Array.isArray(point) || point[2] === 0)) return null;
  const axis = [0, 1, 2].map((k) => (outerLeft[k] - outerRight[k]) + (innerLeft[k] - innerRight[k]));
  const planar = Math.hypot(axis[0], axis[1]);
  if (!(Math.hypot(planar, axis[2]) > 1e-6)) return null;
  // Roll lives in the image plane (x/y); only the depth split is the turn.
  return Math.round(Math.atan2(axis[2], planar) * 180 / Math.PI);
}

/** {level: "ok"|"limited"|"hard", reasons: [...], text} for a selected face. */
export function assessInputDifficulty({ faceWidth, faceHeight, yaw = null, meshFound = true } = {}) {
  const reasons = [];
  const side = Math.min(Number(faceWidth), Number(faceHeight));
  if (Number.isFinite(side)) {
    if (side < INPUT_TINY_FACE_PX) reasons.push("tiny-face");
    else if (side < INPUT_SMALL_FACE_PX) reasons.push("small-face");
  }
  const turn = Number.isFinite(yaw) ? Math.abs(yaw) : null;
  if (turn !== null) {
    if (turn >= INPUT_PROFILE_DEGREES) reasons.push("profile");
    else if (turn >= INPUT_TURNED_DEGREES) reasons.push("turned");
  }
  if (!meshFound) reasons.push("no-mesh");
  else if (turn === null) reasons.push("pose-unmeasured");
  const hard = reasons.some((reason) => ["tiny-face", "profile", "no-mesh", "pose-unmeasured"].includes(reason)) || reasons.length >= 2;
  const level = reasons.length === 0 ? "ok" : hard ? "hard" : "limited";
  const words = {
    "tiny-face": `yüz çok küçük (${Math.round(side)} px)`,
    "small-face": `yüz küçük (${Math.round(side)} px)`,
    "profile": `baş çok yana dönük (yaklaşık ${turn}°)`,
    "turned": `baş yana dönük (yaklaşık ${turn}°)`,
    "no-mesh": "yüz noktaları doğrulanamadı",
    "pose-unmeasured": "baş açısı doğrulanamadı"
  };
  const text = level === "ok" ? "" :
    "Giriş değerlendirmesi: " + reasons.map((reason) => words[reason]).join(", ") + ". " +
    (level === "hard"
      ? "Kimlik benzerliği ve ince ayrıntı bu fotoğrafta sınırlı kalabilir; daha uzun derinlik bu sınırı aşmayabilir. Daha yakın ve daha önden çekilmiş bir fotoğraf genellikle daha iyi sonuç verir."
      : "Sonuç iyi olabilir, ama ince ayrıntı sınırlı kalabilir.");
  return { level, reasons, text };
}

/**
 * R40: the untouched input's identity state (engine X-Retake-Input-Identity).
 * "already-matching": the original already reached the person's photo level
 * (the same threshold a result needs), so a small edit was the right answer.
 */
export function describeInputIdentity(status, before = null, photoLevel = null) {
  if (status === "reference-photo") {
    return "Giriş fotoğrafı referans bankasında da var; küçük değişim istisnası uygulanmadı.";
  }
  if (status !== "already-matching") return "";
  const value = parseSimilarity(before);
  const level = parseSimilarity(photoLevel);
  const threshold = level !== null && level >= 0.4 && level <= 0.99 ? Math.min(0.92, level - 0.02) : null;
  const cosine = (number) => number.toFixed(4).replace(".", ",");
  const numbers = value !== null && threshold !== null ? ` (orijinal ${cosine(value)} ≥ eşik ${cosine(threshold)}, kosinüs)` : "";
  return `Giriş yüzü referans kişiye zaten kendi fotoğrafları düzeyinde benziyordu${numbers}; yüzdeki değişiklik bu yüzden bilerek küçük tutuldu.`;
}

const GENERATIVE_ERRORS = Object.freeze({
  auth: "anahtar reddedildi", quota: "kota/hız sınırı", "bad-request": "istek reddedildi", server: "sağlayıcı hatası",
  timeout: "zaman aşımı", network: "bağlantı yok", safety: "güvenlik filtresi", "no-image": "görsel dönmedi",
  "invalid-image": "okunamayan görsel", "too-large": "çok büyük", error: "hata"
});

/** R41: one line about a regeneration job, from its diagnostic headers (fixed words only). */
export function describeGenerative(headers) {
  if (!headers || headers["x-retake-edit-mode"] !== "generative") return "";
  const provider = { local: "bu bilgisayar", gemini: "Gemini", openai: "OpenAI" }[headers["x-retake-generative-provider"]];
  const local = headers["x-retake-generative-provider"] === "local";
  if (!provider) return "";
  const model = /^[a-z0-9][a-z0-9.-]{2,63}$/.test(headers["x-retake-generative-model"] || "") ? headers["x-retake-generative-model"] : "";
  const requested = Number.parseInt(headers["x-retake-generative-requested"] || "", 10);
  const delivered = Number.parseInt(headers["x-retake-generative-delivered"] || "", 10);
  const scores = String(headers["x-retake-generative-scores"] || "").split(",")
    .map((value) => parseSimilarity(value)).filter((value) => value !== null)
    .map((value) => value.toFixed(4).replace(".", ","));
  const errors = String(headers["x-retake-generative-errors"] || "").split(",").map((item) => {
    const match = /^([a-z-]{2,20}):(\d{1,2})$/.exec(item);
    return match && GENERATIVE_ERRORS[match[1]] ? `${match[2]} × ${GENERATIVE_ERRORS[match[1]]}` : "";
  }).filter(Boolean);
  const cost = /^\d{1,3}\.\d{3}$/.test(headers["x-retake-generative-cost"] || "")
    ? Number(headers["x-retake-generative-cost"]).toFixed(2).replace(".", ",") + " $ (tahmini)" : "";
  return [
    `Yeniden üretim: ${provider}${model ? " (" + model + ")" : ""}`,
    Number.isInteger(requested) && Number.isInteger(delivered) ? `${requested} adaydan ${delivered} tanesi üretildi` : "",
    scores.length ? "adayların kosinüsü " + scores.join(" · ") + " (en yüksek seçildi)" : "",
    errors.length ? "üretilemeyen: " + errors.join(", ") : "",
    local ? "kafa bölgesi yeniden çizildi · ücretsiz" : cost ? "ücret " + cost : ""
  ].filter(Boolean).join(" · ");
}

/** R39 engine diagnostics: which seam channel and which tone shift. */
export function describeSeamAndTone(borderChannel, toneShift) {
  const channel = { brightness: "parlaklık", "red-green": "kırmızı-yeşil renk", "yellow-blue": "sarı-mavi renk" }[borderChannel];
  const shift = { redder: "daha kırmızı/pembe", greener: "daha yeşil", yellower: "daha sarı", bluer: "daha soğuk/mavi" }[toneShift];
  return [
    channel ? `kenar geçişini en çok ${channel} farkı belirliyor` : "",
    shift ? `yüz, çevresindeki tene göre ${shift} kaldı` : ""
  ].filter(Boolean).join(" · ");
}
