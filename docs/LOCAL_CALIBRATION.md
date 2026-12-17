# Local calibration (R89)
Default read-only preflight:
    .\tools\run_retake_calibration.ps1

Actual paired FLUX redraw experiment: explicitly start the existing paired local engine with RETAKE_LOCAL_CALIBRATION=1 in its environment (do not interrupt an active job). No setting is persisted by this script. Use the existing start script and enable pairing. Verify the preflight reports ready=true. Local engine, not Firebase, is used.

    .\tools\run_retake_calibration.ps1 -Profile eyewear -PrivateDir C:\RetakePrivate\calibration -Case paris.json -Run

Manifest example (replace placeholders with 25 distinct aligned face files and 2–8 generation references; all paths relative to private directory, no repo or git worktree):
    {"case":"paris","target":"scene.jpg","references":["r01.png","..."],"generative_references":["head01.jpg","head02.jpg"],"faceBounds":{"x":100,"y":100,"width":150,"height":180},"protectFaces":[],"instruction":"Remove glasses and reconstruct natural eyes."}

List every other detected face in protectFaces (same coordinate structure as faceBounds). This is a manual annotation requirement, not verified ground truth. Use consenting subject references, not the target itself. EXIF orientation must be normalized. No image or raw token in the numeric JSONL output. The engine holds results in memory only for calibration; ordinary private job behavior is unchanged. Reports remain in the specified private directory. Do not commit these reports.

Profiles: quick = 1 matched tone pair, standard = 3 tone pairs, eyewear = 3 repair pairs, semantic = 3 parser pairs. Fixed seeds derived from attempt, alternated order; does not guarantee deterministic GPU output. Actual results are motor scope, not browser final PNG. No automatic threshold activation. Full head, adaptive grid, final delivery and other profiles still need real experiment implementations. Preflight checks CRC against local FaceFusion sidecars (not publisher authenticity); FLUX readiness comes from existing managed proof, not a new SHA-256 audit. Existing local engine identity workers use FaceFusion prechecks; no installation or downloader is invoked by the lab itself. Do not run if model assets are missing. No automatic retries on ambiguous job failure. Ctrl+C stops polling, not the engine's active job.

Physical RTX A4000 and real model validation pending. CI fake HTTP tests exercise transport and provenance, not actual photo quality.

To explicitly arm a manually started paired engine, only while no other
engine is running:
    $env:RETAKE_LOCAL_CALIBRATION="1"
    .\tools\start_facefusion_retake.ps1 -EnablePairing

Stop that engine and remove the environment variable after calibration;
do not interrupt an active job. JSONL includes a private input fingerprint
(not printed to console) and measured semantic fraction when available.
An unavailable identity score is not a successful measured run.

### R91 — decoded motor evidence and pair records
The runner now requires a complete decodable single-frame PNG matching the
motor scene dimensions and valid redraw rectangle, plus local provider,
model and attempt receipts. An invalid result aborts the experiment. Each
completed matched pair adds a JSONL record with cosine, elapsed-time and
optional semantic-fraction deltas (variant minus baseline). Mismatched
model, revision, attempt, seed schedule or dimensions abort comparison.
Outside-box status is explicitly engine-reported aggregate evidence, not
an independent check of the original or browser output. No automatic winner,
new thresholds, image archive or native PNG claim. Real GPU validation pending.

### R95 experimental redraw grain repair
Opt-in `RETAKE_REDRAW_GRAIN_REPAIR=1` or matched local `-Profile grain` (3 pairs). Existing residual-based grain adjustment, restricted to the full-strength ellipse interior and excluding other faces. Fixed original change mask for before/after naturalness, all measured checks must not decline and grain must improve; exact proposed PNG is rescored for full and selected crop identity, head gate and <=1 px landmark/box drift. Missing evidence rejects. No default change, no GPU claim. This is classical residual processing, not generative inpainting. Motor r95 and web v94 are the candidate revisions. Physical A/B pending.
