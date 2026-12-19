// R152: bring an Ultra face-edit result back after the page was refreshed.
// The engine already keeps a finished result and its headers on the PC for 24
// hours (local result recovery); what the page lost is the compositing context.
// This tab's sessionStorage keeps only that context: the job id, the face crop
// rectangle with the face box inside it, the engine's render size, which face
// was chosen and a SHA-256 fingerprint plus pixel size
// of the photo. No photo, file name, path or EXIF is stored, and nothing here
// touches the network. The result is put back only onto the same photo.

export const RESUME_KEY = "retake-resume-swap-v1";
export const RESUME_MAX_AGE_MS = 24 * 60 * 60 * 1000;
const JOB_ID = /^[A-Za-z0-9_-]{8,128}$/;
const HEX = /^[a-f0-9]{64}$/;
const MAX_SIDE = 20000;

const whole = (value, min = 0) => Number.isInteger(value) && value >= min && value <= MAX_SIDE;

function cleanRect(rect, withOrigin) {
  if (!rect || typeof rect !== "object") return null;
  const out = { width: rect.width, height: rect.height };
  if (!whole(out.width, 1) || !whole(out.height, 1)) return null;
  if (withOrigin) {
    out.x = rect.x;
    out.y = rect.y;
    if (!whole(out.x) || !whole(out.y)) return null;
  }
  return out;
}

function cleanFace(face) {
  if (!face || typeof face !== "object") return null;
  const out = { x: face.x, y: face.y, width: face.width, height: face.height };
  if (![out.x, out.y, out.width, out.height].every((value) => Number.isFinite(value) && Math.abs(value) <= MAX_SIDE)) return null;
  return out.width > 0 && out.height > 0 ? out : null;
}

function cleanPhoto(photo) {
  if (!photo || !HEX.test(String(photo.sha256 || ""))) return null;
  if (!whole(photo.width, 1) || !whole(photo.height, 1)) return null;
  return { sha256: photo.sha256, width: photo.width, height: photo.height };
}

/** The stored context for a swap job, or null when any part is not valid. */
export function resumeRecord({ jobId, crop, render, photo, faceIndex, startedAt }) {
  const cleanCrop = cleanRect(crop, true);
  const face = cleanFace(crop?.face);
  if (!face || !Number.isInteger(faceIndex) || faceIndex < 0 || faceIndex > 50) return null;
  if (cleanCrop) cleanCrop.face = face;
  const cleanRender = cleanRect(render, false);
  const cleanPhotoInfo = cleanPhoto(photo);
  if (!JOB_ID.test(String(jobId || "")) || !cleanCrop || !cleanRender || !cleanPhotoInfo || !Number.isFinite(startedAt)) return null;
  if (cleanCrop.x + cleanCrop.width > cleanPhotoInfo.width || cleanCrop.y + cleanCrop.height > cleanPhotoInfo.height) return null;
  return JSON.stringify({ v: 1, jobId, crop: cleanCrop, render: cleanRender, photo: cleanPhotoInfo, faceIndex, startedAt: Math.round(startedAt) });
}

export function parseResume(text, nowMs) {
  try {
    const record = JSON.parse(String(text || ""));
    if (!record || record.v !== 1 || !Number.isFinite(nowMs)) return null;
    const again = resumeRecord(record);
    if (!again) return null;
    const age = nowMs - record.startedAt;
    if (!(age >= 0 && age <= RESUME_MAX_AGE_MS)) return null;
    return JSON.parse(again);
  } catch {
    return null;
  }
}

/** True only for the same photo: same fingerprint and the same pixel size. */
export function photoMatches(record, photo) {
  const clean = cleanPhoto(photo);
  return Boolean(record && clean && record.photo.sha256 === clean.sha256 &&
    record.photo.width === clean.width && record.photo.height === clean.height);
}

/** What the engine says about the stored job: "running", "done", "failed" or "gone". */
export function resumeJobState(status, job) {
  if (status === 404) return "gone";
  if (!job || typeof job !== "object") return "unknown";
  if (job.status === "queued" || job.status === "running") return "running";
  if (job.status === "done") return "done";
  if (job.status === "error") return "failed";
  return "unknown";
}

/**
 * Only an Ultra face edit is put back: a portrait job, a regeneration or a
 * result without lossless transport takes another path and is not guessed at.
 */
export function resumableResult(get) {
  if (typeof get !== "function") return false;
  return get("X-Retake-Ultra") === "on" && get("X-Retake-Edit-Mode") !== "portrait" &&
    get("X-Retake-Alpha-Transport") === "binary";
}

export function resumeNotice(view, matched) {
  if (view === "running") {
    return matched
      ? "Sayfa yenilenmeden önceki iş motorda sürüyor. Bittiğinde sonuç bu fotoğrafa geri gelecek."
      : "Sayfa yenilenmeden önceki iş motorda sürüyor. Aynı fotoğrafı yeniden seçersen bittiğinde sonucu geri getiririm; istersen durdurabilirsin.";
  }
  if (view === "done") {
    return matched
      ? "Sayfa yenilenmeden önceki işin sonucu geri getiriliyor…"
      : "Sayfa yenilenmeden önceki iş motorda bitti. Aynı fotoğrafı yeniden seçersen sonucu geri getiririm.";
  }
  return "";
}
