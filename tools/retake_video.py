from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def run(command: list[str], *, cwd: Path | None = None) -> None:
    print("\n> " + subprocess.list2cmdline(command), flush=True)
    result = subprocess.run(command, cwd=str(cwd) if cwd else None)
    if result.returncode:
        raise SystemExit(result.returncode)


def probe_duration(ffprobe: str, source: Path) -> float:
    result = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(source)],
        capture_output=True, text=True, check=True
    )
    return float(result.stdout.strip())


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Retake: local video face replacement using the repository's 25 face references."
    )
    parser.add_argument("--input", required=True, type=Path, help="Input MP4/MOV file")
    parser.add_argument("--output", type=Path, help="Final MP4 path")
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--facefusion", type=Path, default=Path(r"C:\AI\FaceFusion"))
    parser.add_argument("--python", type=Path, help="Python executable in the facefusion Conda environment")
    parser.add_argument("--preview-seconds", type=float, default=5.0,
                        help="Render only the first N seconds first; set 0 for the full video")
    parser.add_argument("--pixel-boost", choices=["512x512", "768x768", "1024x1024"],
                        default="768x768")
    parser.add_argument("--model", choices=["hyperswap_1b_256", "alphaface_256"],
                        default="hyperswap_1b_256")
    parser.add_argument("--keep-temp", action="store_true")
    args = parser.parse_args()

    source = args.input.expanduser().resolve()
    repo = args.repo.expanduser().resolve()
    facefusion = args.facefusion.expanduser().resolve()
    if not source.is_file():
        raise SystemExit(f"Girdi videosu bulunamadı: {source}")
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise SystemExit("FFmpeg ve ffprobe PATH üzerinde bulunmalı.")
    facefusion_script = facefusion / "facefusion.py"
    if not facefusion_script.is_file():
        raise SystemExit(f"FaceFusion bulunamadı: {facefusion_script}")

    manifest_path = repo / "reference-faces" / "manifest.json"
    if not manifest_path.is_file():
        raise SystemExit(f"Yüz referans manifesti bulunamadı: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    references = [repo / "reference-faces" / name for name in manifest.get("images", [])]
    missing = [str(path) for path in references if not path.is_file()]
    if len(references) != 25 or missing:
        raise SystemExit(
            f"25 referans gerekli. Manifestte {len(references)} kayıt var; "
            f"eksik dosya sayısı: {len(missing)}. Depoyu güncelleyin."
        )

    py = str(args.python) if args.python else "python"
    output = (args.output or source.with_name(source.stem + "_umit_retake.mp4")).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    duration = probe_duration(ffprobe, source)
    limit = min(args.preview_seconds, duration) if args.preview_seconds > 0 else duration
    preview = args.preview_seconds > 0
    label = "ÖNİZLEME" if preview else "TAM VİDEO"
    print(f"Retake {label}: {limit:.1f} saniye / kaynak {duration:.1f} saniye", flush=True)
    print(f"25 yüz referansı bulundu. GPU modeli: {args.model} / {args.pixel_boost}", flush=True)

    temp_root = Path(tempfile.mkdtemp(prefix="retake_video_"))
    try:
        clean_video = temp_root / "cleaned.mp4"
        swapped_video = temp_root / "face_swapped.mp4"
        final_temp = temp_root / "final.mp4"

        # Delogo regions are tuned for the supplied 720x1280 clip:
        # Instagram mark/handle at upper-right and caption near the bottom.
        # FFmpeg's delogo filter reconstructs each patch from its surroundings.
        vf = (
            "delogo=x=558:y=282:w=158:h=92:show=0,"
            "delogo=x=108:y=925:w=505:h=92:show=0"
        )
        preprocess = [
            ffmpeg, "-y", "-i", str(source), "-t", f"{limit:.3f}",
            "-map", "0:v:0", "-map", "0:a?", "-vf", vf,
            "-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
            str(clean_video)
        ]
        run(preprocess)

        command = [
            py, str(facefusion_script), "headless-run",
            "--source-paths", *[str(path) for path in references],
            "--target-path", str(clean_video),
            "--output-path", str(swapped_video),
            "--processors", "face_swapper",
            "--face-swapper-model", args.model,
            "--face-swapper-pixel-boost", args.pixel_boost,
            "--face-swapper-weight", "1.00",
            "--face-selector-mode", "one",
            "--face-mask-types", "box", "occlusion", "region",
            "--execution-providers", "cuda",
            "--execution-device-ids", "0",
            "--output-video-encoder", "libx264",
            "--output-video-preset", "fast",
            "--output-video-quality", "90",
            "--output-video-fps", "30",
            "--log-level", "info"
        ]
        run(command, cwd=facefusion)
        if not swapped_video.is_file() or swapped_video.stat().st_size == 0:
            raise SystemExit("FaceFusion çıktı videosu üretmedi.")

        # Always take audio from the original clip to preserve the original soundtrack.
        mux = [
            ffmpeg, "-y", "-i", str(swapped_video), "-i", str(source),
            "-map", "0:v:0", "-map", "1:a:0?",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-t", f"{limit:.3f}", "-movflags", "+faststart", str(final_temp)
        ]
        run(mux)
        shutil.copy2(final_temp, output)
        print(f"\nTAMAMLANDI: {output}", flush=True)
        if preview:
            print("Bu yalnızca ilk önizlemedir. Kaliteyi onayladıktan sonra --preview-seconds 0 ile tam videoyu üretin.",
                  flush=True)
        else:
            print("Tam video üretildi; ses orijinal videodan korundu.", flush=True)
    finally:
        if args.keep_temp:
            print(f"Geçici dosyalar: {temp_root}", flush=True)
        else:
            shutil.rmtree(temp_root, ignore_errors=True)


if __name__ == "__main__":
    main()
