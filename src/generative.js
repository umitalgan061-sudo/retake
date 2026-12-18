// R41: browser helpers for "Yeniden üret" (regenerate the person with a
// multi-reference image model; the engine measures every candidate against
// the 25 references and returns the closest). Pure functions, tested in Node.

export const SCENE_MAX_EDGE = 2048;
export const REFERENCE_MAX_EDGE = 1536;
export const MAX_GENERATIVE_REFERENCES = 8;
export const MIN_GENERATIVE_REFERENCES = 2;
// The local FLUX.2 klein sees at most four reference crops (one target + four).
export const MAX_LOCAL_REFERENCES = 4;
// R49: seeds the automatic (free, local) redraw draws; the engine allows six.
export const AUTO_REDRAW_CANDIDATES = 6;
export const PROVIDER_ORDER = Object.freeze(["local", "gemini", "openai"]);
export const PROVIDER_LABELS = Object.freeze({ local: "Bu bilgisayar (ücretsiz)", gemini: "Gemini", openai: "OpenAI" });

/**
 * Which full reference photos go to the image model: the poses closest to the
 * target first (a model copies what it sees), then the best-weighted rest, so
 * a frontal or a turned target both get matching views. The photo that is the
 * target itself is never sent as its own reference.
 */
export function chooseGenerativeReferences(poseDistances, weights, count = MAX_GENERATIVE_REFERENCES, exclude = -1, eligibleIndices = null) {
  const total = Math.max(Array.isArray(weights) ? weights.length : 0, Array.isArray(poseDistances) ? poseDistances.length : 0);
  const limit = Math.max(0, Math.min(MAX_GENERATIVE_REFERENCES, Math.floor(Number(count) || 0)));
  const distance = (index) => {
    const value = Array.isArray(poseDistances) ? poseDistances[index] : null;
    return Number.isFinite(value) && value >= 0 ? value : Infinity;
  };
  const weight = (index) => {
    const value = Array.isArray(weights) ? weights[index] : null;
    return Number.isFinite(value) ? value : 0;
  };
  // Filter availability BEFORE truncating the ranked list. Invalid entries
  // must not consume a scarce local FLUX reference slot.
  const pool = Array.isArray(eligibleIndices)
    ? [...new Set(eligibleIndices.filter(i => Number.isInteger(i) && i >= 0 && i < 256))]
    : Array.from({ length: total }, (_, index) => index);
  return pool.filter((index) => index !== exclude)
    .sort((a, b) => distance(a) - distance(b) || weight(b) - weight(a) || a - b)
    .slice(0, limit);
}

// R83: aggregate-only reference evidence and alternative pose/quality ranking.
// No indices, embeddings, photos, paths or identity values leave this report.
// The alternative is shadow-only; actual generation still uses pose-first.
export function referenceCoverage(poseDistances, weights, eligibleIndices, chosen, exclude = -1) {
  const pool = [...new Set((Array.isArray(eligibleIndices) ? eligibleIndices : [])
    .filter(i => Number.isInteger(i) && i >= 0 && i < 256 && i !== exclude))];
  const selected = [...new Set((Array.isArray(chosen) ? chosen : []).filter(i => pool.includes(i)))];
  const distance = i => Array.isArray(poseDistances) && Number.isFinite(poseDistances[i]) && poseDistances[i]>=0 ? poseDistances[i] : null;
  const weight = i => Array.isArray(weights) && Number.isFinite(weights[i]) && weights[i]>0 ? weights[i] : null;
  const poseKnown = pool.filter(i=>distance(i)!==null).length;
  const selectedPose = selected.filter(i=>distance(i)!==null).length;
  const qualityKnown = pool.filter(i=>weight(i)!==null).length;
  let overlap="na";
  if (pool.length>1 && selected.length && poseKnown===pool.length && qualityKnown===pool.length) {
    const byPose=[...pool].sort((a,b)=>distance(a)-distance(b)||a-b);
    const byQuality=[...pool].sort((a,b)=>weight(b)-weight(a)||a-b);
    const poseRank=new Map(byPose.map((i,r)=>[i,r]));
    const qualityRank=new Map(byQuality.map((i,r)=>[i,r]));
    const score=i=>poseRank.get(i)+qualityRank.get(i);
    const alternative=[...pool].sort((a,b)=>score(a)-score(b)||distance(a)-distance(b)||a-b).slice(0,selected.length);
    overlap=String(alternative.filter(i=>selected.includes(i)).length);
  }
  return `v1;available=${pool.length};selected=${selected.length};pose=${poseKnown};selected_pose=${selectedPose};quality=${qualityKnown};shadow_overlap=${overlap}`;
}

/** Pixel bounds of a detected face (normalized 0..1) in a scaled copy of the photo. */
export function generativeFaceBounds(face, naturalWidth, naturalHeight, scale = 1) {
  const values = [face?.x, face?.y, face?.width, face?.height, naturalWidth, naturalHeight, scale];
  if (!values.every(Number.isFinite) || !(scale > 0) || !(face.width > 0) || !(face.height > 0)) return null;
  const round = (value) => Math.round(value * 100) / 100;
  const width = naturalWidth * scale;
  const height = naturalHeight * scale;
  const x = Math.max(0, face.x * width);
  const y = Math.max(0, face.y * height);
  return {
    x: round(x), y: round(y),
    width: round(Math.min(face.width * width, width - x)),
    height: round(Math.min(face.height * height, height - y))
  };
}

/** Size of a copy whose longest edge is at most `maxEdge` (never enlarged). */
export function fitWithin(width, height, maxEdge) {
  const scale = Math.min(1, maxEdge / Math.max(width, height));
  return { width: Math.max(1, Math.round(width * scale)), height: Math.max(1, Math.round(height * scale)), scale };
}

/** Cost line for the panel and the consent dialog (list price, estimate only). */
export function describeGenerativeCost(provider, info, count, size) {
  const candidates = Math.max(1, Math.floor(Number(count) || 1));
  if (provider === "local") {
    return `Ücretsiz: bu bilgisayarın ekran kartında çalışır, fotoğraflar bilgisayardan çıkmaz. Model bir kez yüklenir; ${candidates} aday birkaç dakika sürebilir.`;
  }
  const price = provider === "gemini" ? Number(info?.price_usd?.[size]) : NaN;
  if (Number.isFinite(price) && price > 0) {
    const total = (price * candidates).toFixed(2).replace(".", ",");
    return `Tahmini ücret: ${candidates} × ${price.toFixed(3).replace(".", ",")} $ = ${total} $ (liste fiyatı; Gemini görüntü modellerinin ücretsiz API kotası yok). Her aday ayrı bir istektir.`;
  }
  if (provider === "openai") {
    return `${candidates} aday OpenAI hesabına ayrı ayrı faturalanır; motor bu sağlayıcı için ücret tahmini yapmaz.`;
  }
  return `${candidates} aday ayrı ayrı faturalanır.`;
}

// R71: opt-in accessory instructions. They request an edit; they are not
// segmentation evidence or a guarantee that the resulting pixels comply.
export const ACCESSORY_KEYS = Object.freeze(["eyewear", "hat", "earrings"]);
export function normalizeAccessoryPolicy(value = {}) {
  return Object.fromEntries(ACCESSORY_KEYS.map(key => [key, ["keep", "remove"].includes(value?.[key]) ? value[key] : "auto"]));
}
export function hasAccessoryPreference(value) {
  return Object.values(normalizeAccessoryPolicy(value)).some(choice => choice !== "auto");
}
const ACCESSORY_PROMPTS = Object.freeze({
  eyewear: {keep: "Keep the scene's eyewear unchanged.", remove: "Remove all eyewear: lenses, rims, arms, shadows and reflections. Reconstruct natural eyes."},
  hat: {keep: "Keep the scene's hat unchanged.", remove: "Remove the scene's hat; reconstruct natural hair."},
  earrings: {keep: "Keep the scene's earrings unchanged.", remove: "Remove the scene's earrings; reconstruct natural ears."}
});
export function buildAccessoryInstruction(value, extra = "") {
  const policy = normalizeAccessoryPolicy(value);
  const other = String(extra ?? "").replace(/[\x00-\x1f\x7f]+/g, " ").replace(/\s+/g, " ").trim();
  const required = ACCESSORY_KEYS.map(key => ACCESSORY_PROMPTS[key][policy[key]] || "").filter(Boolean).join(" ");
  // Reserve room for every explicit choice before any free-text request.
  return (required ? required + (other ? " Other compatible wishes: " + other : "") : other).slice(0, 300);
}
export function accessoryDiagnostic(value) {
  const policy = normalizeAccessoryPolicy(value);
  if (!hasAccessoryPreference(policy)) return "";
  return ACCESSORY_KEYS.map(key => key + "=" + policy[key]).join(";") + ";status=unmeasured";
}

// R85: the existing, explicit experimental preference also permits a shorter
// grid. Never apply it to manual swap, a remote or external job.
export function allowEarlyRecovery({enabled=false, method, local=false, remote=false,
  external=false, ask=false, accessories=null}={}) {
  return enabled===true && method==="auto" && local===true && !remote && !external && !ask && !hasAccessoryPreference(accessories);
}

// R75: one local-only recovery experiment, after a completed swap. No automatic
// winner selection or recursive fallback; keep the incumbent visible.
export function planLocalRecovery({enabled=false, method, local=false, remote=false,
  external=false, ask=false, accessories=null, outcome=null, maxCandidates=0}={}) {
  if (!enabled || method!=="auto" || !local || remote || external || ask ||
      hasAccessoryPreference(accessories) || !outcome || outcome.identitySufficient!=="no") return null;
  const m = /^v1;status=plateau;verified=(\d{1,3});peak=(-?\d\.\d{4});target=(-?\d\.\d{4});first=(\d{1,3})$/.exec(
    String(outcome.diagnostics?.["x-retake-ultra-plateau-shadow"]||""));
  if (!m || Number(m[1])<8 || Number(m[4])<8 || Number(m[4])>Number(m[1])) return null;
  const peak=Number(m[2]), target=Number(m[3]), score=outcome.similarity;
  if (Math.abs(peak)>1 || Math.abs(target)>1 || !Number.isFinite(score) || Math.abs(score)>1 ||
      target-peak<.079 || target-score<.079 || !Number.isInteger(maxCandidates) || maxCandidates<1) return null;
  return {candidates:Math.min(2,maxCandidates), reason:"low-identity-plateau"};
}

export const EDIT_METHODS = Object.freeze(["auto", "swap", "redraw"]);
const REDRAW_REASONS = new Set(["tiny-face", "small-face", "turned", "profile"]);
const UNCERTAIN_REASONS = new Set(["no-mesh", "pose-unmeasured"]);

/**
 * R44: which edit the main button (and the automatic start) runs.
 * "auto": a small or turned face goes to the free local head redraw, because
 * face swapping keeps the input's head and stops short there (R43 reports);
 * any other photo is face-swapped. "redraw" without a local model falls back
 * to the swap and says why.
 */
export function chooseEditRoute({ method = "auto", assessment = null, providers = null, accessories = null } = {}) {
  const chosen = EDIT_METHODS.includes(method) ? method : "auto";
  const local = Boolean(providers && typeof providers === "object" && Object.hasOwn(providers, "local"));
  if (hasAccessoryPreference(accessories)) {
    if (!local) return { route: "blocked", reason: "accessory-no-local-model" };
    if (chosen === "swap") return { route: "blocked", reason: "accessory-swap-conflict" };
    return { route: "redraw", reason: "accessory-request" };
  }
  if (chosen === "swap") return { route: "swap", reason: "chosen" };
  const reasons = Array.isArray(assessment?.reasons) ? assessment.reasons : [];
  const uncertain = !assessment || reasons.some((reason) => UNCERTAIN_REASONS.has(reason));
  if (!local) return { route: "swap", reason: chosen === "redraw" ? "no-local-model" : uncertain ? "no-local-model-uncertain" : "no-local-model-auto" };
  if (chosen === "redraw") return { route: "redraw", reason: "chosen" };
  if (uncertain) return { route: "redraw", reason: "uncertain-input", reasons: reasons.filter((reason) => UNCERTAIN_REASONS.has(reason)) };
  const hard = reasons.filter((reason) => REDRAW_REASONS.has(reason));
  return hard.length ? { route: "redraw", reason: "hard-input", reasons: hard } : { route: "swap", reason: "clear-input" };
}

/** One line for the consent dialog / toast about why the route was taken. */
export function describeEditRoute(route) {
  if (route?.route === "redraw" && route.reason === "hard-input") {
    const words = { "tiny-face": "yüz çok küçük", "small-face": "yüz küçük", turned: "baş yana dönük", profile: "baş çok yana dönük" };
    return "Otomatik yöntem: " + route.reasons.map((reason) => words[reason]).join(", ") +
      "; yüz değiştirme bu fotoğrafta girişteki kafayla sınırlı kalır, bu yüzden kişi baştan çiziliyor.";
  }
  if (route?.reason === "accessory-request") return "Aksesuar tercihi için ücretsiz yerel yeniden çizim kullanılacak. Aksesuar sonucunun otomatik piksel doğrulaması henüz yok.";
  if (route?.reason === "accessory-no-local-model") return "Aksesuar tercihi için yerel FLUX.2 Klein gerekli; başka sağlayıcıya geçilmedi.";
  if (route?.reason === "accessory-swap-conflict") return "Aksesuar tercihi için Otomatik veya Baştan çiz yöntemini seç. Klasik yüz değiştirme bu tercihi doğrulayamaz.";
  if (route?.reason === "uncertain-input") return "Baş açısı veya yüz noktaları doğrulanamadı; giriş düz yüz olarak kabul edilmiyor. Ücretsiz yerel baştan çizim öneriliyor.";
  if (route?.reason === "no-local-model-uncertain") return "Baş açısı doğrulanamadı ve yerel FLUX yok; yüz değiştirme sonucu sınırlı kalabilir.";
  if (route?.reason === "no-local-model") return "Baştan çizim için yerel FLUX.2 Klein bulunamadı; yüz değiştirme ile devam ediliyor.";
  return "";
}

// R46: a redraw must keep the head's size. 14 Dec padel job: the local redraw
// drew the head about 1.4× taller on the same body (face 95×123 → 133×168 px)
// and the identity pass then kept that big head. The face height (forehead to
// chin) changes little when a turned head is drawn frontal, so it is the
// scale measure; ±15 % covers pose and pitch differences.
export const REDRAW_HEAD_SCALE = Object.freeze({ min: 0.85, max: 1.15 });

export function redrawHeadScale(source, delivered) {
  const a = Number(source?.height), b = Number(delivered?.height);
  if (!(a >= 32) || !(b >= 32)) return null;
  return Math.round((b / a) * 1000) / 1000;
}

/**
 * Which redraw candidate goes on to the identity pass. Candidates arrive best
 * identity first; the first whose head size was measured within the limits
 * wins. R54: an unmeasured head is never polished. 16 Dec selfie: candidate 1
 * was measured 2.31x, the other five could not be measured (the oversized
 * face fell outside the search region) and the unmeasured candidate 2 was
 * polished — a giant head. A face that cannot be found where the head was is
 * itself evidence that the head moved or grew.
 */
export function chooseRedrawCandidate(candidates = [], limits = REDRAW_HEAD_SCALE) {
  const scales = candidates.map((candidate) => (Number.isFinite(candidate?.scale) ? candidate.scale : null));
  const within = scales.findIndex((scale) => scale !== null && scale >= limits.min && scale <= limits.max);
  if (within >= 0) return { index: within, status: within === 0 ? "kept" : "next-candidate", scales };
  if (scales.length && scales.every((scale) => scale === null)) return { index: null, status: "unmeasured", scales };
  return { index: null, status: "head-size", scales };
}

// R78: only measured, size-compatible candidates enter normal history. The
// actual gate winner is inserted last, not the highest identity regardless of scale.
export function redrawDeliveryOrder(candidates, decision, limits = REDRAW_HEAD_SCALE) {
  if (!Array.isArray(candidates) || !Number.isInteger(decision?.index)) return [];
  const eligible = candidates.map((c,i) => Number.isFinite(c?.scale) &&
    c.scale >= limits.min && c.scale <= limits.max ? i : -1).filter(i=>i>=0);
  if (!eligible.includes(decision.index)) return [];
  return [...eligible.filter(i=>i!==decision.index).reverse(), decision.index];
}

// R81: a failed or unmeasured decoded native proof cannot be delivered as
// a successful full-resolution replacement. Keep the best eligible verified
// candidate; do not silently substitute the re-encoded engine copy.
export function nativeProofPassed(value) {
  const m = /^v1;checked=([1-9]\d{0,7});changed=0;max=0$/.exec(String(value || ""));
  return Boolean(m && Number(m[1]) <= 64_000_000);
}

export function verifiedNativeDelivery(candidates, decision, limits = REDRAW_HEAD_SCALE) {
  const eligible = redrawDeliveryOrder(candidates, decision, limits)
    .filter(index => nativeProofPassed(candidates[index]?.nativeProof));
  if (!eligible.length) return { order: [], decision: { ...decision, index: null, status: "native-proof" } };
  const index = eligible[eligible.length - 1];
  return { order: eligible, decision: { ...decision, index,
    status: index === decision.index ? decision.status : "native-next-candidate" } };
}

// Keep a comparison's incumbent even when result history reaches capacity.
export function historyEvictionIndex(items, protectedItem) {
  const index = items.findIndex(item=>item!==protectedItem);
  return index < 0 ? 0 : index;
}

/** R54: the wider searches used to find a redrawn head (2.2x is the usual region). */
export const REDRAW_SEARCH_FACTORS = Object.freeze([2.2, 4.5]);

/**
 * R50: which redraw of this photo this is. The local redraw used the same
 * seeds every time, so a rerun of the same photo returned the identical
 * picture (14 Dec padel, three runs). Each further run gets new seeds.
 * `saved` maps an anonymous photo key to the next attempt; only the most
 * recent REDRAW_ATTEMPT_PHOTOS photos are kept. No file name is stored.
 */
export const REDRAW_ATTEMPTS_KEY = "retake-redraw-attempts-v1";
export const REDRAW_ATTEMPT_PHOTOS = 40;
export const MAX_REDRAW_ATTEMPT = 999;

export function redrawPhotoKey(file) {
  const text = `${file?.name || ""}|${Number(file?.size) || 0}|${Number(file?.lastModified) || 0}`;
  let hash = 0x811c9dc5;                       // FNV-1a, 32 bit
  for (let i = 0; i < text.length; i += 1) {
    hash ^= text.charCodeAt(i);
    hash = Math.imul(hash, 0x01000193) >>> 0;
  }
  return "p" + hash.toString(16).padStart(8, "0");
}

export function advanceRedrawAttempt(saved, key) {
  const entries = saved && typeof saved === "object" && !Array.isArray(saved)
    ? Object.entries(saved).filter(([k, v]) => /^p[0-9a-f]{8}$/.test(k) && Number.isInteger(v) && v >= 1 && v <= MAX_REDRAW_ATTEMPT)
    : [];
  const map = new Map(entries);
  // The first counted run already uses fresh seeds (attempt 1): the fixed
  // attempt-0 seeds are what every earlier site version drew.
  const attempt = Math.max(1, map.get(key) ?? 1);
  map.delete(key);
  map.set(key, Math.min(attempt + 1, MAX_REDRAW_ATTEMPT));
  const kept = [...map].slice(-REDRAW_ATTEMPT_PHOTOS);
  return { attempt, next: Object.fromEntries(kept) };
}

/**
 * R48: what the polish report needs from the redraw stage — its wall time and
 * every candidate's head scale in rank order ("na" when not measured), so the
 * 0.85–1.15 limits can be tuned from real runs.
 */
export function redrawRunDiagnostics(candidates = [], seconds = null, chosen = null) {
  // Preserve the actual rank slots when an extra candidate failed to download.
  // Old callers without explicit ranks keep their positional representation.
  const source = candidates.slice(0, 6);
  const ranked = source.length > 0 && source.every(c => Number.isInteger(c?.rank) && c.rank>=1 && c.rank<=6)
    && new Set(source.map(c=>c.rank)).size===source.length;
  const shown = ranked ? Array.from({length:Math.max(...source.map(c=>c.rank))}, (_,i)=>source.find(c=>c.rank===i+1) || null) : source;
  const scales = shown.map((candidate) =>
    (Number.isFinite(candidate?.scale) ? candidate.scale.toFixed(2) : "na"));
  const diagnostics = { "browser-redraw-scales": scales.join(",") };
  // R49: each candidate's identity next to its head scale, and which one went on.
  const similarities = shown.map((candidate) =>
    (Number.isFinite(candidate?.similarity) && candidate.similarity >= -1 && candidate.similarity <= 1
      ? candidate.similarity.toFixed(3) : "na"));
  if (similarities.some((value) => value !== "na")) diagnostics["browser-redraw-similarities"] = similarities.join(",");
  if (Number.isInteger(chosen) && chosen >= 0 && chosen < source.length) {
    diagnostics["browser-redraw-chosen"] = String(ranked ? source[chosen].rank : chosen + 1);
  }
  if (Number.isInteger(seconds) && seconds >= 0 && seconds < 86400) diagnostics["browser-redraw-seconds"] = String(seconds);
  return diagnostics;
}

export function describeHeadScale(scale) {
  if (!Number.isFinite(scale)) return "";
  const percent = Math.round((scale - 1) * 100);
  if (Math.abs(percent) < 3) return "baş boyutu korundu";
  return percent > 0 ? `baş %${percent} büyük` : `baş %${-percent} küçük`;
}

// R55: the identity pass after a redraw replaces the target photo, which clears
// the history. If that pass fails, the person gets back exactly what was there.
export function snapshotShownResults(results, shown, target, selectedFaceIndex) {
  if (!target?.file || !Array.isArray(results)) return null;
  const items = results.filter((item) => item?.blob).map(({ url, ...item }) => item);
  if (items.length === 0) return null;
  const shownIndex = items.findIndex((item) => item.blob === shown?.blob);
  return {
    file: target.file,
    faceIndex: Number.isInteger(selectedFaceIndex) ? selectedFaceIndex : null,
    items,
    shownIndex: shownIndex >= 0 ? shownIndex : items.length - 1
  };
}

// Restore unless the chain delivered a new, shown result.
export function needsChainRestore(snapshot, outcome, currentResult) {
  return Boolean(snapshot?.items?.length) && !(outcome && currentResult);
}

// R69: product rule "pixels outside the selected face's mask stay exactly as
// they were". The engine redraws a copy of at most SCENE_MAX_EDGE (sent as
// JPEG), so its whole-photo result is resized and re-encoded. The browser
// pastes only the redrawn head box, through the engine's own soft ellipse,
// into the photo at its own resolution.
// Without a size change it is only lossless (default); with an enlargement
// the head is softer than the photo around it, so it is an extra comparison
// view until the person's A/B says it looks right.
export const NATIVE_COMPOSITE_DEFAULT_FACTOR = 1.05;
export const NATIVE_COMPOSITE_MAX_FACTOR = 4;

export function parseRedrawBox(value) {
  const match = /^v1;scene=(\d{2,5})x(\d{2,5});box=(-?\d{1,5}),(-?\d{1,5}),(-?\d{1,5}),(-?\d{1,5});mask=ellipse$/.exec(String(value || ""));
  if (!match) return null;
  const [sceneWidth, sceneHeight, left, top, right, bottom] = match.slice(1).map(Number);
  if (!(left >= 0 && top >= 0 && right <= sceneWidth && bottom <= sceneHeight && right - left >= 16 && bottom - top >= 16)) return null;
  return { sceneWidth, sceneHeight, left, top, right, bottom };
}

/**
 * How to paste a redraw candidate into the photo at its own size:
 * `{ mode, factor, source, patch, protect }` (source in the candidate's pixels,
 * patch and protected faces in the photo's) or `{ mode: "off", reason }`.
 * mode "replace" (no enlargement: lossless) or "compare" (enlarged head).
 */
export function nativeCompositePlan(box, candidateSize, naturalSize, protectFaces = []) {
  if (!box) return { mode: "off", reason: "no-box" };
  const sizes = [candidateSize?.width, candidateSize?.height, naturalSize?.width, naturalSize?.height];
  if (!sizes.every((value) => Number.isFinite(value) && value > 0)) return { mode: "off", reason: "no-size" };
  if (candidateSize.width !== box.sceneWidth || candidateSize.height !== box.sceneHeight) return { mode: "off", reason: "size-mismatch" };
  const factorX = naturalSize.width / box.sceneWidth;
  const factorY = naturalSize.height / box.sceneHeight;
  if (Math.abs(factorX - factorY) > 0.01 * Math.max(factorX, factorY)) return { mode: "off", reason: "aspect" };
  const factor = (factorX + factorY) / 2;
  if (factor < 0.99 || factor > NATIVE_COMPOSITE_MAX_FACTOR) return { mode: "off", reason: "scale" };
  const clampX = (value) => Math.max(0, Math.min(naturalSize.width, Math.round(value)));
  const clampY = (value) => Math.max(0, Math.min(naturalSize.height, Math.round(value)));
  const x = clampX(box.left * factorX), y = clampY(box.top * factorY);
  const patch = { x, y, width: clampX(box.right * factorX) - x, height: clampY(box.bottom * factorY) - y };
  if (patch.width < 16 || patch.height < 16) return { mode: "off", reason: "small" };
  // Other people's faces (sent in the candidate's pixels): the photo's own pixels go back.
  const protect = (Array.isArray(protectFaces) ? protectFaces : []).map((face) => {
    if (![face?.x, face?.y, face?.width, face?.height].every(Number.isFinite)) return null;
    const left = clampX(face.x * factorX), top = clampY(face.y * factorY);
    const right = clampX((face.x + face.width) * factorX), bottom = clampY((face.y + face.height) * factorY);
    const overlaps = right > patch.x && left < patch.x + patch.width && bottom > patch.y && top < patch.y + patch.height;
    return overlaps && right > left && bottom > top ? { x: left, y: top, width: right - left, height: bottom - top } : null;
  }).filter(Boolean).slice(0, 8);
  return {
    mode: factor <= NATIVE_COMPOSITE_DEFAULT_FACTOR ? "replace" : "compare",
    factor: Math.round(factor * 1000) / 1000,
    source: { x: box.left, y: box.top, width: box.right - box.left, height: box.bottom - box.top },
    patch,
    protect
  };
}

// R79: compare decoded RGBA, not encoded bytes. Every pixel outside the
// authorized rectangle and every protected face pixel must be equal.
export function compareProtectedTile(before, after, width, height, x0, y0, plan) {
  if (!Number.isInteger(width)||!Number.isInteger(height)||width<=0||height<=0||
      before?.length!==width*height*4||after?.length!==before.length||!plan?.patch) return null;
  const inside=(x,y,b)=>x>=b.x&&y>=b.y&&x<b.x+b.width&&y<b.y+b.height;
  let checked=0,changed=0,max=0;
  for(let y=0;y<height;y++) for(let x=0;x<width;x++){
    const gx=x+x0, gy=y+y0;
    if(inside(gx,gy,plan.patch)&&!(plan.protect||[]).some(b=>inside(gx,gy,b))) continue;
    checked++;
    const i=(y*width+x)*4;
    const d=Math.max(Math.abs(before[i]-after[i]),Math.abs(before[i+1]-after[i+1]),
      Math.abs(before[i+2]-after[i+2]),Math.abs(before[i+3]-after[i+3]));
    if(d){changed++;max=Math.max(max,d)}
  }
  return {checked,changed,max};
}

/** Report value: `replace;factor=1.000;faces=0` or `off:size-mismatch`. */
export function nativeCompositeDiagnostic(plan, done = true) {
  if (!plan || plan.mode === "off") return `off:${plan?.reason || "no-plan"}`;
  return `${done ? plan.mode : "error"};factor=${plan.factor.toFixed(3)};faces=${plan.protect.length}`;
}

// R127: second look after an eyewear removal request. The engine measures
// dark linear structures in three eye-aligned strips (left temple, bridge,
// right temple; % of strip) on the photo and on each candidate (R73). Here
// that measurement becomes a per-candidate verdict, only when removal was
// asked. Hair, shadows and brows also make dark lines, so "residue" means
// "likely residue, look", and "clear" never means "removed".
export const EYEWEAR_RESIDUE = Object.freeze({ photoMin: 12, keepShare: .5, absolute: 10, clearMax: 4, clearShare: .25 });

function eyewearStrips(text) {
  if (text === "na") return null;
  const values = String(text).split(",").map(Number);
  return values.length === 3 && values.every(v => Number.isInteger(v) && v >= 0 && v <= 100) ? values : null;
}

export function eyewearResidue(header, rank, accessories = null, limits = EYEWEAR_RESIDUE) {
  const remove = normalizeAccessoryPolicy(accessories).eyewear === "remove";
  const m = /^v1;mode=shadow;photo=([^;]+)((?:;[1-6]:[^;]+){0,6})$/.exec(String(header || ""));
  if (!m) return remove ? { status: "unmeasured", reason: "no-measurement" } : null;
  const photo = eyewearStrips(m[1]);
  const row = m[2].split(";").filter(Boolean).map(v => v.split(":")).find(([i]) => Number(i) === rank);
  const candidate = row ? eyewearStrips(row[1]) : null;
  if (!remove) {
    // Keep/auto: glasses may stay or go, but a half-drawn frame (some strips
    // kept, others gone) is the Paris-type residue worth a look.
    if (!photo || !candidate || Math.max(...photo) < limits.photoMin) return null;
    const lined = photo.map(v => v >= limits.photoMin);
    const kept = candidate.filter((v, i) => lined[i] && (v >= limits.keepShare * photo[i] || v >= limits.absolute)).length;
    const gone = candidate.filter((v, i) => lined[i] && v <= Math.max(limits.clearMax, limits.clearShare * photo[i])).length;
    return kept >= 1 && gone >= 1 ? { status: "partial", photo, candidate, strips: kept } : null;
  }
  if (!photo || !candidate) return { status: "unmeasured", reason: "no-measurement" };
  // Without dark lines on the photo there is nothing to compare against.
  if (Math.max(...photo) < limits.photoMin) return { status: "unmeasured", reason: "photo-without-lines", photo, candidate };
  const kept = candidate.filter((v, i) => photo[i] >= limits.photoMin && (v >= limits.keepShare * photo[i] || v >= limits.absolute)).length;
  if (kept >= 2) return { status: "residue", photo, candidate, strips: kept };
  if (candidate.every((v, i) => v <= Math.max(limits.clearMax, limits.clearShare * photo[i]))) return { status: "clear", photo, candidate };
  return { status: "uncertain", photo, candidate };
}

export function describeEyewearResidue(verdict) {
  if (!verdict) return "";
  if (verdict.status === "residue") return "gözlük kalıntısı olası (" + verdict.strips + "/3 alan)";
  if (verdict.status === "clear") return "belirgin gözlük çizgisi ölçülmedi";
  if (verdict.status === "uncertain") return "gözlük kalıntısı belirsiz";
  if (verdict.status === "partial") return "gözlük kısmen kalmış olabilir";
  return "gözlük kalıntısı ölçülemedi";
}

/** Short value for the diagnostic report: v1;status=…;photo=a,b,c;candidate=a,b,c */
export function eyewearResidueDiagnostic(verdict) {
  if (!verdict) return "";
  return "v1;status=" + verdict.status + (verdict.photo ? ";photo=" + verdict.photo.join(",") : "") +
    (verdict.candidate ? ";candidate=" + verdict.candidate.join(",") : "") + (verdict.reason ? ";reason=" + verdict.reason : "");
}

// R128: the photo's own mouth state for the local redraw prompt. The ratio is
// the inner-lip gap over the mouth width on the browser's 478-point mesh
// (quality.portraitGeometry). Between the two limits the state is unknown and
// nothing is asked of the model. The engine uses it only with its
// expression-lock flag; otherwise it reports what it would have asked.
export const MOUTH_STATE_LIMITS = Object.freeze({ closed: .06, open: .18 });
export function mouthStateFromRatio(ratio, limits = MOUTH_STATE_LIMITS) {
  if (!Number.isFinite(ratio) || ratio < 0 || ratio > 1.5) return "unknown";
  if (ratio < limits.closed) return "closed";
  if (ratio > limits.open) return "open";
  return "unknown";
}
