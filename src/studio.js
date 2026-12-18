// R134: result inspector maths (zoom, pan, history navigation, shortcuts).
// Pure functions; the DOM wiring lives in app.js. Nothing here changes a
// result's pixels: zoom and pan only move the view.

export const MIN_ZOOM = 1;
export const MAX_ZOOM = 8;
export const ZOOM_STEP = 1.25;

const finite = (value, fallback) => (Number.isFinite(value) ? value : fallback);

/** Keep the zoomed picture covering the frame: no empty margin when panned. */
export function clampView(view, frame) {
  const scale = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, finite(view?.scale, 1)));
  const width = Math.max(0, finite(frame?.width, 0));
  const height = Math.max(0, finite(frame?.height, 0));
  const maxX = (width * (scale - 1)) / 2;
  const maxY = (height * (scale - 1)) / 2;
  const clamp = (value, max) => Math.min(max, Math.max(-max, finite(value, 0))) + 0; // + 0 turns -0 into 0
  return { scale, x: clamp(view?.x, maxX), y: clamp(view?.y, maxY) };
}

/**
 * Zoom by `factor` keeping the point under the pointer still. `point` is
 * relative to the frame centre (pixels); the transform is
 * translate(x, y) scale(scale) with the origin at the centre.
 */
export function zoomAt(view, factor, point, frame) {
  const current = clampView(view, frame);
  const target = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, current.scale * finite(factor, 1)));
  const ratio = target / current.scale;
  const px = finite(point?.x, 0);
  const py = finite(point?.y, 0);
  return clampView({ scale: target, x: px - (px - current.x) * ratio, y: py - (py - current.y) * ratio }, frame);
}

export function panBy(view, dx, dy, frame) {
  const current = clampView(view, frame);
  return clampView({ scale: current.scale, x: current.x + finite(dx, 0), y: current.y + finite(dy, 0) }, frame);
}

export function resetView() {
  return { scale: 1, x: 0, y: 0 };
}

export function zoomLabel(view) {
  const scale = clampView(view, { width: 0, height: 0 }).scale;
  return "%" + Math.round(scale * 100);
}

/** Previous/next look in the history, without wrapping past either end. */
export function stepIndex(current, delta, length) {
  if (!Number.isInteger(length) || length <= 0) return -1;
  const start = Number.isInteger(current) && current >= 0 && current < length ? current : length - 1;
  return Math.min(length - 1, Math.max(0, start + Math.sign(finite(delta, 0))));
}

const KEYS = {
  ArrowLeft: "previous", ArrowRight: "next", "+": "zoom-in", "=": "zoom-in", "-": "zoom-out",
  "0": "reset", f: "fullscreen", F: "fullscreen", b: "before", B: "before", s: "favorite", S: "favorite",
  l: "layout", L: "layout"
};

/** Inspector shortcuts; typing in a field or holding a modifier never triggers one. */
export function inspectorAction(event) {
  if (!event || event.ctrlKey || event.metaKey || event.altKey) return null;
  const tag = String(event.target?.tagName || "").toLowerCase();
  if (tag === "input" || tag === "textarea" || tag === "select" || event.target?.isContentEditable) return null;
  return KEYS[event.key] || null;
}

/** Which result to drop when the history is full: never the protected or a
 * favourite one while an ordinary result can go; the oldest goes first. */
export function evictionIndex(items, protectedItem) {
  const list = Array.isArray(items) ? items : [];
  const ordinary = list.findIndex((item) => item !== protectedItem && !item?.favorite);
  if (ordinary >= 0) return ordinary;
  const any = list.findIndex((item) => item !== protectedItem);
  return any < 0 ? 0 : any;
}

// R135: compare the shown result with the original or with another candidate.

/** Choices for "Karşılaştır": the original, then every other result of the history. */
export function compareChoices(items, current) {
  const list = Array.isArray(items) ? items : [];
  const choices = [{ value: "original", label: "Orijinal" }];
  list.forEach((item, index) => {
    if (item && item !== current) choices.push({ value: String(index), label: `Görünüm ${index + 1}${item.favorite ? " ♥" : ""}` });
  });
  return choices;
}

/** The chosen candidate stays the base only while it is still in the history and is not the shown one. */
export function resolveCompareBase(items, current, base) {
  return base && base !== current && Array.isArray(items) && items.includes(base) ? base : null;
}

/**
 * How strongly the shown result covers the original in the inspector: the
 * same rule as the result view and the download (a regenerated photo is
 * always whole). Two candidates are compared as they came from the engine.
 */
export function inspectorStrength(item, base, strength) {
  if (base || item?.generative === true) return 1;
  return Math.min(1, Math.max(0, finite(strength, 1)));
}
