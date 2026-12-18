"""Photographic-realism worker, run by the Retake engine in its own Python
environment (torch + diffusers; see tools/install_realism.ps1).

    python retake_realism_worker.py --models-dir DIR --swapped final.png
        --target target.png --bounds '{"x":..,"y":..,"width":..,"height":..}'
        --identity-file centroid.json --out-dir DIR

Writes one PNG per plan (realism-1.png, ...) and prints a single line
RETAKE_REALISM_REPORT={...} with the written paths, the device and timings.
"""
from __future__ import annotations

import argparse
import json
import gc
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from retake_realism import (  # noqa: E402
    PERSONAL_PLANS, PERSONAL_WEIGHTS, PLANS, Renderer, lower_face_hybrid, lower_face_texture_hybrid,
    refine_face, validated_identity, face_crop, face_mask, changed_mask, skin_texture_candidate
)

from personal_lora_policy import selection

CHECKPOINT = "Realistic_Vision_V6.0_NV_B1_inpainting_fp16.safetensors"
VAE_DIR = "sd-vae-ft-mse"
FACEID_DIR = "ip-adapter-faceid"
PERSONAL_DIR = "personal-lora"


def use_system_certificates() -> None:
    """Trust what Windows trusts. Behind a company proxy or antivirus that
    inspects HTTPS, Python's own certificate list rejects Hugging Face (model
    configs are fetched on first use); the system store has their root."""
    try:
        import truststore
        truststore.inject_into_ssl()
    except Exception:  # optional: plain networks work without it
        pass


def personal_model(models_dir: Path) -> Path | None:
    """The person's trained LoRA folder, if tools/train_personal_model.ps1 made one."""
    return selection(models_dir)[0]


def model_paths(models_dir: Path) -> dict[str, Path]:
    return {
        "checkpoint": models_dir / CHECKPOINT,
        "vae": models_dir / VAE_DIR,
        "faceid": models_dir / FACEID_DIR,
    }


def write_checkpoint(output_dir, outputs, renderer, load_seconds, render_seconds):
    """Publish only fully written candidates from completed work."""
    if not outputs:
        return
    checkpoint = output_dir / "checkpoint.json"
    temporary = checkpoint.with_suffix(".tmp")
    temporary.write_text(json.dumps({
        "ok": True, "device": renderer.device, "personal": any(row.get("personal") is True for row in outputs),
        "outputs": outputs, "load_seconds": load_seconds, "render_seconds": render_seconds,
    }), encoding="utf-8")
    temporary.replace(checkpoint)


READY_PREFIX = "RETAKE_REALISM_READY="
REPORT_PREFIX = "RETAKE_REALISM_REPORT="


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--models-dir", required=True, type=Path)
    parser.add_argument("--swapped", type=Path)
    parser.add_argument("--target", type=Path)
    parser.add_argument("--bounds")
    parser.add_argument("--identity-file", type=Path)
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--landmarks", type=Path, default=None, help="478-point mesh of the face (JSON, image px)")
    parser.add_argument("--seed-base", type=int, default=7, help="first diffusion seed (another finalist uses another base)")
    parser.add_argument("--check", action="store_true", help="only load the models")
    parser.add_argument("--serve", action="store_true",
                        help="R118: stay alive and render one JSON request per stdin line (opt-in engine flag)")
    args = parser.parse_args(argv)
    if not args.check and not args.serve:
        missing = [name for name in ("swapped", "target", "bounds", "identity_file", "out_dir") if getattr(args, name) is None]
        if missing:
            parser.error("eksik argüman: " + ", ".join("--" + name.replace("_", "-") for name in missing))
    return args


def memory_info() -> dict:
    """R118: device memory after a request (MB), only if torch is already loaded."""
    torch = sys.modules.get("torch")
    try:
        if torch is None or not torch.cuda.is_available():
            return {}
        free, total = torch.cuda.mem_get_info()
        return {"allocated_mb": round(torch.cuda.memory_allocated() / 2**20),
                "reserved_mb": round(torch.cuda.memory_reserved() / 2**20),
                "free_mb": round(free / 2**20), "total_mb": round(total / 2**20)}
    except Exception:
        return {}


def main(argv=None) -> int:
    args = parse_args(argv)
    use_system_certificates()
    if args.serve:
        return serve(args.models_dir)
    code, report = render_request(args)
    print(REPORT_PREFIX + json.dumps(report), flush=True)
    return code


REQUEST_FIELDS = ("swapped", "target", "bounds", "identity_file", "out_dir")


def request_args(models_dir: Path, request: dict) -> argparse.Namespace:
    """One served request as the same arguments the one-shot run takes."""
    if not isinstance(request, dict) or any(not isinstance(request.get(name), str) for name in REQUEST_FIELDS):
        raise ValueError("invalid request")
    seed = request.get("seed_base", 7)
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise ValueError("invalid seed")
    landmarks = request.get("landmarks")
    return argparse.Namespace(
        models_dir=models_dir, swapped=Path(request["swapped"]), target=Path(request["target"]),
        bounds=request["bounds"], identity_file=Path(request["identity_file"]), out_dir=Path(request["out_dir"]),
        landmarks=Path(landmarks) if isinstance(landmarks, str) else None, seed_base=seed, check=False, serve=False)


def serve(models_dir: Path, stdin=None, stdout=None) -> int:
    """R118: persistent mode. The diffusion model stays loaded between the
    finalists of one job; the engine closes the worker at job end. Each request
    gets exactly one report line carrying its id; a failing request never ends
    the worker, but the engine may restart it (memory growth, timeout)."""
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    cache: dict = {}

    def emit(prefix, payload):
        stdout.write(prefix + json.dumps(payload) + "\n")
        stdout.flush()
    emit(READY_PREFIX, {"ok": True})
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            emit(REPORT_PREFIX, {"ok": False, "outputs": [], "reason": "bad-request", "id": None})
            continue
        request_id = request.get("id") if isinstance(request, dict) else None
        if isinstance(request, dict) and request.get("op") == "close":
            break
        try:
            code, report = render_request(request_args(models_dir, request), cache)
        except SystemExit as error:
            report = {"ok": False, "outputs": [], "reason": "refused", "message": str(error)[:300]}
        except Exception as error:
            report = {"ok": False, "outputs": [], "reason": type(error).__name__}
        report["id"] = request_id
        report["memory"] = memory_info()
        emit(REPORT_PREFIX, report)
    cache.clear()
    gc.collect()
    return 0


def render_request(args: argparse.Namespace, cache: dict | None = None) -> tuple[int, dict]:
    """One render. With ``cache`` (persistent mode) the last loaded renderer is
    kept and reused when the next plan needs the same model; switching between
    the generic and the personal model still loads, exactly as before."""
    started = time.time()
    paths = model_paths(args.models_dir)
    missing = [name for name, path in paths.items() if not path.exists()]
    if missing:
        raise SystemExit(f"Gerçekçilik modelleri eksik: {', '.join(missing)} ({args.models_dir})")
    # Validate image geometry and identity before loading gigabytes of weights.
    # In check-only mode, loading the installed models is the sole purpose.
    if not args.check:
        swapped = cv2.imread(str(args.swapped), cv2.IMREAD_COLOR)
        target = cv2.imread(str(args.target), cv2.IMREAD_COLOR)
        if swapped is None or target is None:
            raise SystemExit("Gerçekçilik için sonuç veya hedef görseli okunamadı.")
        if swapped.shape != target.shape:
            raise SystemExit(f"Gerçekçilik boyut uyuşmazlığı: sonuç={swapped.shape}, hedef={target.shape}.")
        bounds = json.loads(args.bounds)
        identity = validated_identity(np.asarray(json.loads(args.identity_file.read_text(encoding="utf-8")), np.float32))
        crop = face_crop(swapped.shape[:2], bounds)
        if float(face_mask(swapped.shape[:2], changed_mask(swapped, target), bounds, crop).max()) < .5:
            return 1, {"ok": False, "outputs": [], "reason": "no-edit-region"}
    personal, personal_mode = selection(args.models_dir)
    counts = {"loads": 0, "reused": 0}

    def load_renderer(folder):
        key = str(folder) if folder else ""
        if cache is not None and cache.get("key") == key and cache.get("renderer") is not None:
            counts["reused"] += 1
            return cache["renderer"]
        if cache is not None and cache.get("renderer") is not None:
            cache.clear()
            release_gpu()
        renderer = Renderer(str(paths["checkpoint"]), vae=str(paths["vae"]),
                            faceid_dir=str(paths["faceid"]),
                            personal_dir=str(folder) if folder else None)
        counts["loads"] += 1
        if cache is not None:
            cache.update(key=key, renderer=renderer)
        return renderer

    def release_gpu():
        gc.collect()
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    if args.check:
        renderer = load_renderer(personal)
        return 0, {
            "ok": True, "device": renderer.device, "personal": renderer.personal,
            "personal_mode": personal_mode, "faceid_embeddings": renderer.identity
        }

    args.out_dir.mkdir(parents=True, exist_ok=True)
    points = None
    if args.landmarks is not None and args.landmarks.is_file():
        points = np.asarray(json.loads(args.landmarks.read_text(encoding="utf-8")), np.float32)
        if points.shape != (478, 2) or not np.isfinite(points).all():
            points = None
    outputs = []
    failures = []
    # Preserve a generic baseline before spending two of the three diffusion
    # slots on the optional LoRA. Both compete under the existing engine
    # identity and visual gates. No candidate is automatically selected.
    modes = [(None, PLANS)] if personal is None else [
        (None, (PLANS[1],)), (personal, PERSONAL_PLANS[:2])]
    index = 0
    personal_rendered = False
    device = "unknown"
    load_seconds = 0.
    render_seconds = 0.
    for folder, plans in modes:
        load_started = time.time()
        renderer = None
        try:
            renderer = load_renderer(folder)
        except Exception as error:
            failures.append({"plan": "load", "personal": bool(folder), "type": type(error).__name__})
            if cache is not None:
                cache.clear()
        load_seconds += time.time()-load_started
        if renderer is None:
            release_gpu()
            continue
        device = renderer.device
        loaded = time.time()
        previous_count = len(outputs)
        for identity_scale, strength in plans:
            index += 1
            try:
                rendered = refine_face(
                    renderer, swapped, target, bounds, strength,
                    seed=max(0, args.seed_base) + index, identity=identity, identity_scale=identity_scale
                )
                if rendered.shape != swapped.shape or rendered.dtype != np.uint8:
                    raise ValueError("Gerçekçilik adayı boyutu/türü geçersiz.")
                if np.array_equal(rendered, swapped):
                    continue
                path = args.out_dir / f"realism-{index}.png"
                if not cv2.imwrite(str(path), rendered):
                    raise OSError("Gerçekçilik sonucu yazılamadı.")
                outputs.append({"path": str(path), "identity_scale": identity_scale, "strength": strength, "personal": renderer.personal})
                # Reuse the same render: no additional diffusion runs. Conservative
                # blends also help the generic model when the full render drifts.
                if points is not None:
                    for blend in ((0.20, 0.35, 0.65) if renderer.personal else (0.20, 0.35, 0.50)):
                        hybrid = args.out_dir / f"realism-{index}-lower-{int(blend * 100)}.png"
                        candidate = lower_face_hybrid(swapped, rendered, points, strength=blend)
                        if np.array_equal(candidate, swapped):
                            continue
                        if not cv2.imwrite(str(hybrid), candidate):
                            raise OSError("Alt yüz gerçekçilik sonucu yazılamadı.")
                        outputs.append({"path": str(hybrid), "identity_scale": identity_scale,
                                        "strength": strength, "lower_face_only": True, "blend": blend, "personal": renderer.personal})
                    texture = lower_face_texture_hybrid(swapped, rendered, points)
                    if not np.array_equal(texture, swapped):
                        texture_path = args.out_dir / f"realism-{index}-lower-texture.png"
                        if cv2.imwrite(str(texture_path), texture):
                            outputs.append({"path": str(texture_path), "identity_scale": identity_scale,
                                            "strength": strength, "lower_face_only": True, "blend_mode": "texture", "personal": renderer.personal})
                    # Recover texture without replacing facial features, geometry,
                    # or broad colour. Reuse the diffusion output at no extra
                    # diffusion inference cost.
                    candidate = skin_texture_candidate(swapped, rendered, target, points)
                    if not np.array_equal(candidate, swapped):
                        skin_path = args.out_dir / f"realism-{index}-skin-texture.png"
                        if cv2.imwrite(str(skin_path), candidate):
                            outputs.append({"path": str(skin_path), "identity_scale": identity_scale,
                                            "strength": strength, "blend_mode": "skin-texture", "personal": renderer.personal})
            except Exception as error:
                failures.append({"plan": index, "type": type(error).__name__, "message": str(error)[:300]})
                print(f"[Gerçekçilik] Aday {index} atlandı: {error}", file=sys.stderr, flush=True)
            finally:
                if outputs:
                    try:
                        write_checkpoint(args.out_dir, outputs, renderer, round(load_seconds, 1),
                                         round(render_seconds + time.time() - loaded, 1))
                    except OSError:
                        print("[Gerçekçilik] Ara sonuç kaydı yazılamadı.", file=sys.stderr, flush=True)
        render_seconds += time.time()-loaded
        personal_rendered |= bool(folder) and len(outputs)>previous_count
        del renderer
        if cache is None:
            release_gpu()
    if not outputs:
        return 1, {"ok": False, "outputs": [], "failures": failures, **counts}
    return 0, {
        "ok": True,
        "device": device,
        "personal": personal_rendered,
        "personal_mode": personal_mode,
        "outputs": outputs,
        "failures": failures,
        "load_seconds": round(load_seconds, 1),
        "render_seconds": round(render_seconds, 1),
        **counts,
    }


if __name__ == "__main__":
    sys.exit(main())
