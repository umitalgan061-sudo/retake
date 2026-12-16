# Personal LoRA candidate workflow

The 25 original identity references remain unchanged. The 93 new video frames are already in GitHub; they are **not** 93 independent captures. Use `python tools/personal_dataset_audit.py` to check original files and dense manifest hashes and report a bounded pool of visible-face candidates (at most 12, at most two per angle, temporal spacing at least 0.45 s). The audit does not validate identity or start training.

For independent validation take new photos in a separate session with different lighting and poses; keep them out of training. `python tools/personal_dataset_audit.py --validation <local-folder>` rejects exact duplicates, but cannot prove a new session from the file content. Have the operator confirm the session and review identity, face crop quality, occlusion and near duplicates. Do not add rear frames to face LoRA. No automatic inclusion of unverified video crops.

On the Windows machine with the existing realism environment:
```powershell
.\tools\train_personal_model.ps1 -Steps 1000
```
The trainer requires CUDA by default, rejects multiple detected faces, duplicate files and non-finite loss, and writes to a new candidate directory under the local models directory. CPU experiments require explicit opt-in. The current active `personal-lora` folder is not overwritten. A candidate is **not** promoted automatically.

Before any promotion, compare the current model and candidate on identical held-out images with fixed seeds and settings. Record ArcFace similarity (median and lower-tail), target mask preservation, seam/texture checks, peak allocated GPU memory and elapsed time. Visually inspect beard, hairline, skin, neck and illumination. Reject deterioration in identity or visible artifacts. A held-out set, GPU runtime, evaluation and manual activation are still required; the audit alone is not a trained model. Never upload private weights, validation photos or the source video.

Existing inference worker loads only the exact active personal-lora directory. No automatic deployment or GPU training is implied by merging this code.

## Paired numerical gate

Create a private local folder containing 8–32 independently captured identity references and matched target images, baseline and candidate PNG outputs, and binary masks of the permitted edit region. Add `cases.json` with this shape (repeat with unique held-out references):

```json
{"cases":[{"reference":"ref-01.png","target":"target-01.png","mask":"mask-01.png","baseline":"base-01.png","candidate":"new-01.png"}]}
```

Run inside the existing local FaceFusion environment, with the engine idle:

```powershell
python tools/paired_quality_gate.py --cases C:\RetakePrivate\evaluation --facefusion-dir C:\AI\facefusion --confirm-independent-session
```

The command checks all known original and dense-frame SHA-256 values against held-out references, compares each output's ArcFace embedding against its held-out photo, and measures pixel changes outside the allowed mask. It rejects missing measurements, individual and lower-tail identity regressions, insufficient median gain and outside-mask deterioration. Thresholds are conservative engineering defaults, not calibrated biometric guarantees. It prints aggregate results without names or embeddings. Same target, seeds and settings must be controlled by the operator; this script evaluates existing outputs and does not generate them or authenticate their provenance. Visual review, GPU memory/timing tests and explicit activation remain necessary. No new model is automatically promoted.

## Identity-screened supplemental training candidates (R28)

With FaceFusion's existing local models installed and the engine idle, run in the FaceFusion Python environment:

```powershell
python tools/prepare_personal_dataset.py --facefusion-dir C:\AI\facefusion --destination C:\RetakePrivate\training-r28
```

The destination must be a new folder outside the repository. The existing 25 identity references must pass consistency screening; at most 12 diverse visible-face video candidates are then measured against that reference centroid, with strict single-face detection. The tool copies only accepted files, verifies the copied bytes, and writes aggregate audit results. Review them manually for identity, quality, occlusion and near-duplicates. If approved, use ` .\tools\train_personal_model.ps1 -References C:\RetakePrivate\training-r28` in the existing realism environment. No source files or active LoRA are modified, no images are uploaded, and a real trained candidate still needs the independent paired evaluation. The screening threshold is heuristic, not biometric proof.


## R32 — local controlled candidate trial

The verified R31 candidate remains in its original directory. R32 can use a
candidate as an explicitly enabled, reversible trial without promoting it or
claiming independent validation. The worker first renders a generic baseline,
then up to two personal plans in a separate GPU lifecycle; all outputs still
compete under the same engine identity/visual guards. The existing generic
outputs survive a personal load/render failure. Additional model loading can
increase elapsed time; the number of diffusion plans remains three.

After updating the engine, with no job running:

```powershell
conda run --no-capture-output -n retake-realism python tools/personal_lora_policy.py --models-dir C:\AI\RetakeRealism\models --trial personal-lora-candidate-eb84yda9
```

This is an example using the owner's locally trained candidate; it does not
upload weights or alter the training data. Health reports `personal_model=true`,
`personal_model_mode=trial`, and `personal_model_independently_validated=false`.
These fields describe configuration, not proof that any particular result used
LoRA. To disable the trial, use the same command with `--off` instead of
`--trial ...`. A separately validated active folder takes precedence. Do not
manually set validation flags based on a synthetic or training-photo test.

R32 applies FaceFusion's native NMS before strict single-face screening, uses
local SD1.5 training config assets to avoid the Windows symlink problem,
balances latent sampling and rejects excessive skipped optimizer updates or
nonfinite weights. The existing 26-crop candidate need not be retrained to
participate. The separate 8–32 case independent validation gate is still required
before promoting any candidate. The changes do not train FLUX or generate a
whole-head model.


## R52 — did the LoRA take part in this result?

`personal_model=true` in `/health` only says a LoRA is configured. Since R52 each
result also says what actually happened: `X-Retake-Realism-Source` names the model
whose render was merged into the delivered face (`personal`, `generic`, or `none`),
and `X-Retake-LoRA-Generated / -Visual-Passed / -Ranked` count the LoRA renders at
each gate, next to the generic ones. The diagnostic report shows them on one line.
This is evidence of participation, not of quality: comparing a LoRA trial against
the generic model still needs the independent paired gate above.
