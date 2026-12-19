// R138: regional touch-up. The user paints where a result should go back to the
// original photo (or back to the result). Pure maths only: strokes, an undo/redo
// history, a soft-brush mask and the composite. Nothing here touches the network.
// A touch-up can only move pixels towards the original, so it never changes
// anything outside the engine's face mask (those pixels already are the original).

export const MIN_BRUSH = 0.01;
export const MAX_BRUSH = 0.2;
export const DEFAULT_BRUSH = 0.04;
export const MAX_STROKES = 200;
export const MAX_POINTS_PER_STROKE = 4000;
export const PREVIEW_LONG_SIDE = 1024;
const MODES = new Set(["restore", "keep"]);

const clamp = (value, low, high) => Math.min(high, Math.max(low, value));

export function clampBrush(value) {
  const number = Number(value);
  return Number.isFinite(number) ? clamp(number, MIN_BRUSH, MAX_BRUSH) : DEFAULT_BRUSH;
}

/** A stroke the brush made, or null when it is not one (never guessed). */
export function normalizeStroke(stroke) {
  if (!stroke || !MODES.has(stroke.mode) || !Array.isArray(stroke.points)) return null;
  const points = stroke.points
    .filter((point) => Number.isFinite(point?.x) && Number.isFinite(point?.y))
    .slice(0, MAX_POINTS_PER_STROKE)
    .map((point) => ({ x: clamp(point.x, 0, 1), y: clamp(point.y, 0, 1) }));
  if (points.length === 0) return null;
  return { mode: stroke.mode, radius: clampBrush(stroke.radius), points };
}

export function createTouchUpHistory() {
  return { strokes: [], redo: [] };
}

export function addStroke(history, stroke) {
  const normalized = normalizeStroke(stroke);
  if (!normalized) return history;
  const strokes = [...history.strokes, normalized];
  return { strokes: strokes.slice(-MAX_STROKES), redo: [] };
}

export const canUndo = (history) => history.strokes.length > 0;
export const canRedo = (history) => history.redo.length > 0;

export function undoStroke(history) {
  if (!canUndo(history)) return history;
  const strokes = history.strokes.slice(0, -1);
  return { strokes, redo: [...history.redo, history.strokes[history.strokes.length - 1]] };
}

export function redoStroke(history) {
  if (!canRedo(history)) return history;
  const redo = history.redo.slice(0, -1);
  return { strokes: [...history.strokes, history.redo[history.redo.length - 1]], redo };
}

/** Preview size for a photo: the long side at most PREVIEW_LONG_SIDE, aspect kept. */
export function previewSize(width, height, longSide = PREVIEW_LONG_SIDE) {
  const scale = Math.min(1, longSide / Math.max(width, height));
  return { width: Math.max(1, Math.round(width * scale)), height: Math.max(1, Math.round(height * scale)) };
}

// Soft disc: full inside 60 % of the radius, smooth fade to zero at the edge.
function brushWeight(distance, radius) {
  if (distance >= radius) return 0;
  const inner = radius * 0.6;
  if (distance <= inner) return 1;
  const t = (radius - distance) / (radius - inner);
  return t * t * (3 - 2 * t);
}

function stamp(mask, width, height, cx, cy, radius, mode) {
  const left = Math.max(0, Math.floor(cx - radius));
  const right = Math.min(width - 1, Math.ceil(cx + radius));
  const top = Math.max(0, Math.floor(cy - radius));
  const bottom = Math.min(height - 1, Math.ceil(cy + radius));
  for (let y = top; y <= bottom; y++) {
    for (let x = left; x <= right; x++) {
      const weight = brushWeight(Math.hypot(x + 0.5 - cx, y + 0.5 - cy), radius);
      if (weight <= 0) continue;
      const index = y * width + x;
      mask[index] = mode === "restore" ? Math.max(mask[index], weight) : mask[index] * (1 - weight);
    }
  }
}

/** Paint one stroke into a mask in place (0 = result, 1 = original). */
export function paintStroke(mask, width, height, stroke) {
  const normalized = normalizeStroke(stroke);
  if (!normalized) return mask;
  const radius = Math.max(0.75, normalized.radius * Math.max(width, height));
  const spacing = Math.max(0.5, radius / 3);
  const points = normalized.points.map((point) => ({ x: point.x * width, y: point.y * height }));
  stamp(mask, width, height, points[0].x, points[0].y, radius, normalized.mode);
  for (let i = 1; i < points.length; i++) {
    const from = points[i - 1];
    const to = points[i];
    const steps = Math.ceil(Math.hypot(to.x - from.x, to.y - from.y) / spacing);
    for (let step = 1; step <= steps; step++) {
      const t = step / steps;
      stamp(mask, width, height, from.x + (to.x - from.x) * t, from.y + (to.y - from.y) * t, radius, normalized.mode);
    }
  }
  return mask;
}

export function rasterizeStrokes(strokes, width, height) {
  const mask = new Float32Array(width * height);
  for (const stroke of strokes) paintStroke(mask, width, height, stroke);
  return mask;
}

/** Bilinear resize of a mask, so a preview-sized mask drives the full photo. */
export function resizeMask(mask, width, height, targetWidth, targetHeight) {
  if (width === targetWidth && height === targetHeight) return Float32Array.from(mask);
  return resizeMaskRegion(mask, width, height, targetWidth, targetHeight,
    { x: 0, y: 0, width: targetWidth, height: targetHeight });
}

/**
 * R151: the same bilinear resize, computed only for one rectangle of the target.
 * Every value equals the matching value of resizeMask, so saving a touch-up on a
 * large photo no longer needs full-size mask and pixel copies.
 */
export function resizeMaskRegion(mask, width, height, targetWidth, targetHeight, region) {
  const out = new Float32Array(region.width * region.height);
  for (let ry = 0; ry < region.height; ry++) {
    const y = region.y + ry;
    const sy = clamp(((y + 0.5) * height) / targetHeight - 0.5, 0, height - 1);
    const y0 = Math.floor(sy);
    const y1 = Math.min(height - 1, y0 + 1);
    const fy = sy - y0;
    for (let rx = 0; rx < region.width; rx++) {
      const x = region.x + rx;
      const sx = clamp(((x + 0.5) * width) / targetWidth - 0.5, 0, width - 1);
      const x0 = Math.floor(sx);
      const x1 = Math.min(width - 1, x0 + 1);
      const fx = sx - x0;
      const top = mask[y0 * width + x0] * (1 - fx) + mask[y0 * width + x1] * fx;
      const bottom = mask[y1 * width + x0] * (1 - fx) + mask[y1 * width + x1] * fx;
      out[ry * region.width + rx] = top * (1 - fy) + bottom * fy;
    }
  }
  return out;
}

/** R151: the smallest box holding every painted (non-zero) mask pixel, or null. */
export function maskBounds(mask, width, height) {
  let left = width;
  let top = height;
  let right = -1;
  let bottom = -1;
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      if (!(mask[y * width + x] > 0)) continue;
      if (x < left) left = x;
      if (x > right) right = x;
      if (y < top) top = y;
      if (y > bottom) bottom = y;
    }
  }
  return right < 0 ? null : { left, top, right, bottom };
}

/**
 * R151: the target rectangle that can hold any non-zero resized mask value for a
 * painted box (one source pixel of margin for the bilinear neighbours). Outside
 * it every resized value is exactly zero, so those pixels stay the result's.
 */
export function targetRegion(bounds, width, height, targetWidth, targetHeight) {
  if (!bounds) return null;
  const sx = targetWidth / width;
  const sy = targetHeight / height;
  const x = Math.max(0, Math.floor((bounds.left - 1) * sx) - 1);
  const y = Math.max(0, Math.floor((bounds.top - 1) * sy) - 1);
  const right = Math.min(targetWidth, Math.ceil((bounds.right + 2) * sx) + 1);
  const bottom = Math.min(targetHeight, Math.ceil((bounds.bottom + 2) * sy) + 1);
  return { x, y, width: Math.max(0, right - x), height: Math.max(0, bottom - y) };
}

/** result × (1 − mask) + original × mask, per channel (alpha included). */
export function compositeTouchUp(original, result, mask, width, height) {
  const pixels = width * height;
  if (original.length !== pixels * 4 || result.length !== pixels * 4 || mask.length !== pixels) {
    throw new Error("Bölgesel düzeltme: görüntü ve maske boyutları uyuşmuyor.");
  }
  const out = new Uint8ClampedArray(pixels * 4);
  for (let i = 0; i < pixels; i++) {
    const weight = clamp(mask[i], 0, 1);
    for (let c = 0; c < 4; c++) {
      const k = i * 4 + c;
      out[k] = weight === 0 ? result[k] : weight === 1 ? original[k] : Math.round(result[k] * (1 - weight) + original[k] * weight);
    }
  }
  return out;
}

/**
 * How much of what the result changed the touch-up sent back to the original.
 * Measured on the pixels; null when the result changed nothing (not 0 or 100).
 */
export function restoredShare(original, result, mask, threshold = 8) {
  let changed = 0;
  let restored = 0;
  for (let i = 0; i < mask.length; i++) {
    const k = i * 4;
    const delta = Math.max(
      Math.abs(original[k] - result[k]), Math.abs(original[k + 1] - result[k + 1]),
      Math.abs(original[k + 2] - result[k + 2]), Math.abs(original[k + 3] - result[k + 3]));
    if (delta < threshold) continue;
    changed += 1;
    restored += clamp(mask[i], 0, 1);
  }
  return changed === 0 ? null : restored / changed;
}

export function describeTouchUp(touchUp) {
  if (!touchUp || typeof touchUp !== "object") return "";
  const share = Number.isFinite(touchUp.restoredShare)
    ? `değişen alanın yaklaşık %${Math.round(touchUp.restoredShare * 100)} kadarı orijinale döndürüldü`
    : "değişen alan ölçülemedi";
  return `bölgesel düzeltme (${touchUp.strokes} fırça darbesi): ${share}; kimlik benzerliği bu görünüm için yeniden ölçülmedi`;
}

const KEYS = { "[": "brush-down", "]": "brush-up" };

export function touchUpAction(event) {
  if (!event || event.altKey) return null;
  const key = String(event.key || "").toLowerCase();
  if (event.ctrlKey || event.metaKey) {
    if (key === "z") return event.shiftKey ? "redo" : "undo";
    if (key === "y") return "redo";
    return null;
  }
  return KEYS[event.key] || null;
}
