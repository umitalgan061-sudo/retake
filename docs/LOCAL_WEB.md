# Retake local web mode
Firebase hosting storage is independent from the engine. A committed local
snapshot can now serve the web UI without Firebase or a public tunnel.

    cd C:\AI\retake
    .\tools\start_retake_local_web.ps1 -Check
    .\tools\start_retake_local_web.ps1

Open http://127.0.0.1:4173/ and pair the existing local engine on 8765. Keep
the server window open. This is local only, not a verified cloud deployment.

The server pins HEAD's Git objects at startup, applies the same Hosting
allowlist/ignore and reference manifest rules, and serves no working-tree
edits, git internals, unlisted images, private vault or API proxy. It binds
IPv4 loopback, validates Host/Origin, rejects cross-site resource requests,
and disables camera/microphone/geolocation. Restart it after a verified
update. Existing local storage and reference caches are origin-specific;
the first local visit may require pairing and reference initialization.
The MediaPipe CDN/WASM and model downloads are still needed on first use
unless already cached for this origin. This is Firebase-independent, not
a promise of completely disconnected first-run use. External providers
are not needed for local generation; their separate consent rules remain.
No new dependencies. Real Windows/browser/GPU smoke test remains open.
