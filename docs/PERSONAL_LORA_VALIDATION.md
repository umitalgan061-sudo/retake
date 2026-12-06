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
