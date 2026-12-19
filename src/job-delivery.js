// GET-only retry policy: never resubmit an ambiguous POST or duplicate GPU work.
export const JOB_POLL_INTERVAL_MS = 1500;
export const MAX_RECONNECT_MS = 20 * 60_000;
export function isRetryableJobStatus(status) {
  return status === 408 || status === 425 || status === 429 || status >= 500;
}
export function jobError(message, status) {
  return Object.assign(new Error(message), { fatal: true, status });
}
export async function readJobWithRetry(request, consume, {
  sleep = ms => new Promise(resolve => setTimeout(resolve, ms)),
  now = Date.now, onReconnect = () => {}, reconnectMs = MAX_RECONNECT_MS,
  timeoutMs = 30_000
} = {}) {
  const started = now();
  let failures = 0;
  while (true) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const response = await request(controller.signal);
      if (!response.ok) {
        if (isRetryableJobStatus(response.status)) throw new Error("HTTP " + response.status);
        const payload = await response.json().catch(() => ({}));
        throw jobError(payload.error || "Motor isteği başarısız (HTTP " + response.status + ").", response.status);
      }
      return await consume(response);
    } catch (error) {
      if (error?.fatal) throw error;
      failures += 1;
      if (now() - started >= reconnectMs) {
        throw new Error("Motorla bağlantı uzun süre kurulamadı. İşlem sunucuda devam ediyor olabilir; tekrar başlatmadan önce motoru kontrol et.");
      }
      onReconnect(failures);
    } finally {
      clearTimeout(timer);
    }
    await sleep(Math.min(15000, JOB_POLL_INTERVAL_MS * 2 ** Math.min(failures - 1, 4)));
  }
}
export async function readJobStatus(response) {
  const job = await response.json();
  if (!job || !["queued", "running", "done", "error"].includes(job.status)) throw new Error("Geçersiz iş durumu");
  if (job.status === "error") {
    const error = jobError(job.error || "FaceFusion işlemi başarısız.", job.http_status);
    // R137: a cancelled job is the person's choice, not a failure.
    if (job.cancelled === true) error.cancelled = true;
    throw error;
  }
  return job;
}
// R137: a running job can be cancelled at its next safe point. Engines older
// than R137 send no cancel_requested field, so the button stays hidden there.
export function cancelState(job) {
  if (!job || typeof job.cancel_requested !== "boolean") return "hidden";
  if (job.status !== "running" && job.status !== "queued") return "hidden";
  return job.cancel_requested ? "requested" : "available";
}
// R117: a running Ultra search can be finished early; the engine keeps its best
// verified candidate and still runs the delivery checks. Engines older than
// R117 send no finish_requested field, so the button stays hidden there.
export function earlyFinishState(job) {
  if (!job || job.ultra !== true || job.generative === true || typeof job.finish_requested !== "boolean") return "hidden";
  if (job.status !== "running" && job.status !== "queued") return "hidden";
  return job.finish_requested ? "requested" : "available";
}
export async function readJobResult(response) {
  const blob = await response.blob();
  if (!blob.size || !blob.type.startsWith("image/")) throw new Error("Geçersiz sonuç görseli");
  return { response, blob };
}

// R142: a page refresh in the middle of a job used to forget the engine job,
// which kept the GPU busy with nobody waiting for it. Only the job id, its
// kind and the start time are kept, in this tab's sessionStorage (no photo).
export const PENDING_JOB_KEY = "retake-pending-job-v1";
export const PENDING_JOB_MAX_AGE_MS = 2 * 60 * 60 * 1000;
const JOB_ID = /^[A-Za-z0-9_-]{8,128}$/;

export function pendingJobRecord(jobId, kind, startedAt) {
  if (!JOB_ID.test(String(jobId || "")) || !["swap", "redraw"].includes(kind) || !Number.isFinite(startedAt)) return null;
  return JSON.stringify({ v: 1, jobId, kind, startedAt: Math.round(startedAt) });
}

export function parsePendingJob(text, nowMs) {
  try {
    const record = JSON.parse(String(text || ""));
    if (!record || record.v !== 1 || !JOB_ID.test(String(record.jobId || "")) || !["swap", "redraw"].includes(record.kind)) return null;
    if (!Number.isFinite(record.startedAt) || !Number.isFinite(nowMs)) return null;
    const age = nowMs - record.startedAt;
    return age >= 0 && age <= PENDING_JOB_MAX_AGE_MS ? { jobId: record.jobId, kind: record.kind, startedAt: record.startedAt } : null;
  } catch {
    return null;
  }
}

/** What an orphaned job is now: still "running", "finished" (done/error), or "gone". */
export function orphanJobState(status, job) {
  if (status === 404) return "gone";
  if (!job || typeof job !== "object") return "unknown";
  if (job.status === "queued" || job.status === "running") return "running";
  if (job.status === "done" || job.status === "error") return "finished";
  return "unknown";
}
