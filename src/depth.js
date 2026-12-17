// Quality depth (engine v23+): how long Ultra may work for one photo.
// Every depth keeps the same identity, detail and realism gates; a deeper
// level only measures more candidates (longer variant search, a refinement
// around the winner, more realism finalists).

/** Storage key used to persist the selected quality depth. */
export const QUALITY_DEPTH_STORAGE_KEY = "retake.qualityDepth";
/** Default depth when the user has not chosen one. */
export const DEFAULT_QUALITY_DEPTH = "max";
/** Engine's internal fallback when a client does not specify a depth. */
export const ENGINE_DEFAULT_DEPTH = "standard";

/** All supported quality depths.
 *  Each entry contains a label for UI, an approximate minute range, a timeout in seconds
 *  and a short description.
 */
export const QUALITY_DEPTHS = Object.freeze({
  standard: Object.freeze({
    label: "Standart",
    minutes: [8, 15],
    timeoutSeconds: 45 * 60,
    detail: "7 dakikalık arama, 1 gerçekçilik finalisti"
  }),
  deep: Object.freeze({
    label: "Derin",
    minutes: [25, 40],
    timeoutSeconds: 90 * 60,
    detail: "25 dakikalık arama, kazananın çevresinde ince ayar, 2 gerçekçilik finalisti"
  }),
  max: Object.freeze({
    label: "En yüksek",
    minutes: [60, 120],
    timeoutSeconds: 180 * 60,
    detail: "1 saatlik arama bütçesi, 8 ince ayar, en fazla 6 gerçekçilik finalisti"
  })
});

/**
 * Normalises a depth identifier.
 * Returns a valid depth name, falling back to the provided `fallback` (or the
 * library default) when `value` is not a recognised string.
 */
export function normalizeDepth(value, fallback = DEFAULT_QUALITY_DEPTH) {
  const isValid = (v) => typeof v === "string" && Object.hasOwn(QUALITY_DEPTHS, v);
  if (isValid(value)) return value;
  return isValid(fallback) ? fallback : DEFAULT_QUALITY_DEPTH;
}

/**
 * Determines which depth the browser should request.
 * If the engine does not support depth, or we are in benchmark mode, the engine's
 * own default (`ENGINE_DEFAULT_DEPTH`) is used.
 */
export function requestedDepth(preferred, { supported = false, benchmark = false } = {}) {
  if (!supported || benchmark) return ENGINE_DEFAULT_DEPTH;
  return normalizeDepth(preferred);
}

/** Returns the depth information from the health object, if present. */
function engineDepth(health, depth) {
  const entry = health && typeof health === "object" ? health[depth] : null;
  return entry && typeof entry === "object" ? entry : null;
}

/**
 * Returns a safe copy of the minute range for a given depth.
 * Prefer values reported by the engine health (if they look sane), otherwise fall
 * back to the static configuration.
 */
export function depthMinutes(depth, health = null) {
  const engine = engineDepth(health, depth);
  const minutes = engine?.expected_minutes;
  if (
    Array.isArray(minutes) &&
    minutes.length === 2 &&
    minutes.every((v) => Number.isInteger(v) && v > 0 && v < 600) &&
    minutes[0] <= minutes[1]
  ) {
    return [...minutes];
  }
  const normalized = normalizeDepth(depth, ENGINE_DEFAULT_DEPTH);
  return [...QUALITY_DEPTHS[normalized].minutes];
}

/**
 * Computes a timeout in milliseconds for a given depth.
 * Uses the engine‑reported timeout when it is present and within a reasonable
 * range (10 min – 6 h). Otherwise the static configuration is used.
 */
export function depthTimeoutMs(depth, health = null) {
  const fallbackSeconds = QUALITY_DEPTHS[normalizeDepth(depth, ENGINE_DEFAULT_DEPTH)].timeoutSeconds;
  const engineSeconds = Number(engineDepth(health, depth)?.client_timeout_seconds);
  const seconds =
    Number.isFinite(engineSeconds) && engineSeconds >= 10 * 60 && engineSeconds <= 6 * 60 * 60
      ? Math.max(engineSeconds, fallbackSeconds)
      : fallbackSeconds;
  return seconds * 1000;
}

/** Returns the UI label for a depth (always safe). */
export function depthLabel(depth) {
  return QUALITY_DEPTHS[normalizeDepth(depth, ENGINE_DEFAULT_DEPTH)].label;
}

/** Human‑readable description of the expected duration for a depth. */
export function describeDepthDuration(depth, health = null) {
  const [low, high] = depthMinutes(depth, health);
  return `${depthLabel(depth)} · yaklaşık ${low}–${high} dakika`;
}

// R114: opt-in "adaptive finishing" for Derin/En yüksek. It is a separate
// choice, off by default, and never changes what a depth means: only an engine
// that advertises it, a local engine and a deep/max depth may send it.
export function adaptiveProfileAllowed({ supported = false, remote = false, depth = "" } = {}) {
  return supported === true && remote !== true && (depth === "deep" || depth === "max");
}
