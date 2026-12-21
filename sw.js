const SHELL_CACHE = "retake-shell-v143";
const AI_CACHE = "retake-ai-assets-v2";
// Written by src/reference-cache.js; must survive service-worker updates.
const REFERENCE_CACHE = "retake-reference-photos-v1";
const APP_SHELL = ["./src/depth-scan-worker.js", "./src/depth-scan.js", "./src/depth-studio.js", "./head-studio.html", "./head-studio.css", "./src/head-bank.js", "./src/dense-head-bank.js", "./src/head-studio.js", "./", "./index.html", "./styles.css", "./app.js", "./src/core.js", "./src/reference-catalog.js", "./src/nvidia-pipeline.js", "./src/face-only.js", "./src/identity-profile.js", "./src/profile-storage.js", "./src/head-geometry.js", "./src/face-shape.js", "./src/forma-sculpture.js", "./src/engine.js", "./src/job-delivery.js", "./src/job-resume.js", "./src/rerun.js", "./src/reference-cache.js", "./src/quality.js", "./src/generative.js", "./src/real-face.js", "./src/benchmark.js", "./src/benchmark-catalog.js", "./src/depth.js", "./src/diagnostics.js", "./src/grain.js", "./src/studio.js", "./src/result-history.js", "./src/touch-up.js", "./src/engine-status.js", "./src/qc-centre.js", "./manifest.webmanifest", "./icons/retake.svg", "./icons/retake-180.png", "./icons/retake-192.png", "./icons/retake-512.png", "./icons/retake-maskable-512.png", "./assets/fonts/geist-latin.woff2", "./assets/fonts/geist-latin-ext.woff2", "./assets/fonts/instrument-serif-latin.woff2", "./assets/fonts/instrument-serif-latin-ext.woff2", "./assets/fonts/instrument-serif-italic-latin.woff2", "./assets/fonts/instrument-serif-italic-latin-ext.woff2"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(SHELL_CACHE).then((cache) => cache.addAll(APP_SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(
      keys.filter((key) => key.startsWith("retake-shell-") && key !== SHELL_CACHE || key.startsWith("retake-ai-assets-") && key !== AI_CACHE).map((key) => caches.delete(key))
    )).then(() => self.clients.claim())
  );
});

function isApprovedAIAsset(url) {
  if (url.origin === "https://cdn.jsdelivr.net") return url.pathname.startsWith("/npm/@mediapipe/tasks-vision@1.2.2/");
  return url.origin === "https://storage.googleapis.com" && [
    "/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
    "/mediapipe-models/face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite",
    "/mediapipe-models/face_detector/blaze_face_full_range/float16/1/blaze_face_full_range.tflite"
  ].includes(url.pathname);
}

// App code (HTML, JS, CSS, manifest, icons) is fetched from the network first,
// so a new deploy shows up on the next load without bumping SHELL_CACHE. The
// cached copy is used only offline or when hosting fails (e.g. 509 quota).
async function networkFirst(request, cacheName) {
  const cache = await caches.open(cacheName);
  try {
    const response = await fetch(request, { cache: "no-cache" });
    if (response.ok) {
      if (response.type === "basic" || response.type === "cors") { try { await cache.put(request, response.clone()); } catch { /* Storage quota must not discard a good network response. */ } }
      return response;
    }
    return (await cache.match(request)) || response;
  } catch (error) {
    const cached = await cache.match(request);
    if (cached) return cached;
    throw error;
  }
}

async function cacheFirst(request, cacheName) {
  const cache = await caches.open(cacheName);
  const cached = await cache.match(request);
  if (cached) return cached;
  const response = await fetch(request);
  if (response.ok && (response.type === "basic" || response.type === "cors")) { try { await cache.put(request, response.clone()); } catch { /* Network result remains usable. */ } }
  return response;
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);

  if (url.origin === self.location.origin) {
    if (url.pathname.startsWith("/api/images/")) {
      event.respondWith(fetch(request));
      return;
    }
    // Reference photos: the page keeps them in REFERENCE_CACHE; serve any
    // other request for them from there too, and only go to the network on a miss.
    if (url.pathname.startsWith("/reference-faces/") && !url.pathname.endsWith("/manifest.json")) {
      event.respondWith(
        caches.open(REFERENCE_CACHE).then(async (cache) => (await cache.match(request)) || fetch(request))
      );
      return;
    }
    if (url.pathname.startsWith("/reference-faces/")) {
      event.respondWith(fetch(request));
      return;
    }
    // Dense images are integrity-checked by the loader; avoid an unbounded shell cache.
    if (url.pathname.startsWith("/head-references/dense/") && !url.pathname.endsWith("/manifest.json")) {
      event.respondWith(fetch(request));
      return;
    }
    if (request.mode === "navigate" && url.pathname.endsWith("/head-studio.html")) {
      event.respondWith(networkFirst(request, SHELL_CACHE).catch(async () => (await caches.match("./head-studio.html")) || Response.error()));
      return;
    }
    if (request.mode === "navigate") {
      event.respondWith(
        fetch(request).then(async (response) => {
          if (response.ok) {
            try { const cache = await caches.open(SHELL_CACHE); await cache.put("./index.html", response.clone()); } catch { /* quota */ }
            return response;
          }
          // Hosting errors (e.g. 509 bandwidth quota) fall back to the installed app.
          return (await caches.match("./index.html")) || response;
        }).catch(async () => (await caches.match("./index.html")) || Response.error())
      );
    } else if (url.pathname.startsWith("/assets/")) {
      // Large, never-changing media (sculpture images): download once.
      event.respondWith(cacheFirst(request, SHELL_CACHE).catch(async () => (await caches.match(request)) || Response.error()));
    } else {
      event.respondWith(networkFirst(request, SHELL_CACHE).catch(async () => (await caches.match(request)) || Response.error()));
    }
    return;
  }

  if (isApprovedAIAsset(url)) {
    event.respondWith(cacheFirst(request, AI_CACHE).catch(async () => (await caches.match(request)) || Response.error()));
  }
});
