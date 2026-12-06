#!/usr/bin/env python3
"""Validate Retake's checked-in web/iOS structure and prevent stale demo regressions."""
from __future__ import annotations

import argparse
import hashlib
import re
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_FILES = (
    "index.html", "styles.css", "app.js", "src/core.js", "src/face-only.js", "src/reference-catalog.js", "src/nvidia-pipeline.js", "src/identity-profile.js", "src/profile-storage.js",
    "tests/core.test.js", "tests/face-only.test.js", "tests/no-camera.test.js", "tests/reference-catalog.test.js", "tests/nvidia-pipeline.test.js", "tests/nvidia-backend.test.js", "tests/identity-profile.test.js", "tests/profile-storage.test.js", "tests/test_facefusion_mask_args.py", "functions/index.js", "functions/lib/nvidia.js", "functions/package.json", "docs/FACE_ONLY_PIPELINE.md", "docs/NVIDIA_SETUP.md",
    "package.json", "manifest.webmanifest", "sw.js", "firebase.json", ".firebaserc", "functions/.env.example", "icons/retake.svg",
    "ios/Retake.xcodeproj/project.pbxproj",
)
FORBIDDEN_WEB_MARKERS = (
    "drawWarpedFace", "createMPImage", "lastSwappedImage",
    "REFERENCE_FACE_FILES", "face-swap-",
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Retake repository quality checks")
    parser.add_argument("--json", action="store_true", help="emit a JSON report")
    args = parser.parse_args()
    checks: list[dict[str, str | bool]] = []

    for name in REQUIRED_FILES:
        exists = (ROOT / name).is_file()
        checks.append({
            "check": "required-file", "file": name, "ok": exists,
            "detail": "bulundu" if exists else "dosya eksik",
        })

    index_path = ROOT / "index.html"
    app_path = ROOT / "app.js"

    firebase_path = ROOT / "firebase.json"
    firebaserc_path = ROOT / ".firebaserc"
    try:
        firebase_config = json.loads(firebase_path.read_text(encoding="utf-8"))
        hosting_config = firebase_config["hosting"]
        firebaserc = json.loads(firebaserc_path.read_text(encoding="utf-8"))
        target_site = firebaserc["targets"]["projelerim-8fecd"]["hosting"]["retake06"]
        ignored = hosting_config.get("ignore", [])
        safe_ignores = all(pattern in ignored for pattern in (
            "functions/**", "ios/**", "docs/**", "tests/**", "tools/**", "models/**", "worker/**"
        ))
        reference_assets_public = "reference-faces/**" not in ignored
        hosting_ok = (
            hosting_config.get("target") == "retake06"
            and hosting_config.get("public") == "."
            and target_site == ["retake06-ua"]
            and firebaserc.get("projects", {}).get("default") == "projelerim-8fecd"
            and safe_ignores
            and reference_assets_public
        )
        hosting_detail = "retake06 hedefi (retake06-ua) seçili; kaynak hariç, onaylı referans varlıkları public"
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as error:
        hosting_ok = False
        hosting_detail = "Firebase Hosting hedefi yapılandırması geçersiz: " + str(error)
    checks.append({
        "check": "firebase-retake06-target",
        "file": "firebase.json/.firebaserc",
        "ok": hosting_ok,
        "detail": hosting_detail,
    })
    if index_path.is_file():
        source = index_path.read_text(encoding="utf-8", errors="replace")
        markers = ('lang="tr"', 'id="targetInput"', 'id="referencesGrid"',
                   'id="reloadReferencesButton"', 'id="swapButton"', 'id="resultImage"',
                   'id="outputMessage"', "styles.css", "app.js", "manifest.webmanifest")
        missing = [marker for marker in markers if marker not in source]
        checks.append({
            "check": "web-entry", "file": "index.html", "ok": not missing,
            "detail": "temel erişilebilir arayüz işaretleri mevcut" if not missing
                      else "eksik işaretler: " + ", ".join(missing),
        })

    if app_path.is_file():
        source = app_path.read_text(encoding="utf-8", errors="replace")
        forbidden = [marker for marker in FORBIDDEN_WEB_MARKERS if marker in source]
        pinned = "@mediapipe/tasks-vision@1.2.2" in source
        passed = not forbidden and pinned
        checks.append({
            "check": "web-runtime", "file": "app.js", "ok": passed,
            "detail": "eski geometrik swap kodu yok; MediaPipe sürümü sabit" if passed
                      else "eski kod veya sabitlenmemiş bağımlılık: "
                           + ", ".join(forbidden or ["MediaPipe sürümü sabit değil"]),
        })



    reference_ui = index_path.read_text(encoding="utf-8", errors="replace") if index_path.is_file() else ""
    reference_app = app_path.read_text(encoding="utf-8", errors="replace") if app_path.is_file() else ""
    catalog_path = ROOT / "src" / "reference-catalog.js"
    catalog_source = catalog_path.read_text(encoding="utf-8", errors="replace") if catalog_path.is_file() else ""
    core_path = ROOT / "src" / "core.js"
    core_source = core_path.read_text(encoding="utf-8", errors="replace") if core_path.is_file() else ""
    reference_manifest_path = ROOT / "reference-faces" / "manifest.json"
    try:
        reference_manifest = json.loads(reference_manifest_path.read_text(encoding="utf-8"))
        reference_images = reference_manifest.get("images", [])
        manifest_ok = (
            isinstance(reference_images, list)
            and len(reference_images) == 25
            and len(set(reference_images)) == 25
            and all(isinstance(name, str) and name.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
                    and "/" not in name and "\\" not in name for name in reference_images)
        )
    except (OSError, TypeError, json.JSONDecodeError):
        manifest_ok = False
    forbidden_upload_markers = ("referenceInput", "addReferencesButton", "importReferencePhotos")
    upload_hits = [marker for marker in forbidden_upload_markers
                   if marker in reference_ui or marker in reference_app]
    has_local_loader = (
        "parseReferenceManifest" in reference_app
        and "REFERENCE_MANIFEST_URL" in reference_app
        and "reference-faces/manifest.json" in catalog_source
        and "MAX_REFERENCE_FACES = 25" in core_source
        and "/api/images/" not in catalog_source
        and manifest_ok
    )
    personal_loader = ""
    if "async function loadUserReferences" in reference_app:
        personal_loader = reference_app.split("async function loadUserReferences", 1)[1].split(
            "async function canvasToBlob", 1
        )[0]
    has_personal_reference_flow = (
        'id="referencesInput"' in reference_ui
        and "validateReferenceFiles" in personal_loader
        and "loadReferenceImage" in personal_loader
        and "fetch(" not in personal_loader
        and 'id="clearReferencesButton"' in reference_ui
        and "deleteCachedProfile" in reference_app
    )
    checks.append({
        "check": "local-reference-flow",
        "file": "index.html/app.js/src/reference-catalog.js/reference-faces/manifest.json",
        "ok": not upload_hits and has_local_loader and has_personal_reference_flow,
        "detail": "Varsayılan 25 referans manifestten yükleniyor; kişisel referanslar yalnızca tarayıcıda işleniyor"
                  if not upload_hits and has_local_loader and has_personal_reference_flow
              else "yerel manifest akışı veya Hosting fotoğraf yayını tutarsız: "
                       + ", ".join(upload_hits or ["25-image manifest/local loader/personal reference flow"]),
    })

    app_source = app_path.read_text(encoding="utf-8", errors="replace") if app_path.is_file() else ""
    if app_path.is_file():
        leaked = [marker for marker in ("NVIDIA_API_KEY", "nvapi-") if marker in app_source]
        checks.append({
            "check": "no-client-nvidia-key",
            "file": "app.js",
            "ok": not leaked,
            "detail": "NVIDIA API anahtarı istemci kodunda bulunmuyor" if not leaked
                      else "NVIDIA API anahtarı istemci koduna yazılmış: " + ", ".join(leaked),
        })

    source_files = [ROOT / "index.html", ROOT / "app.js"]
    source_files.extend((ROOT / "ios" / "RetakeApp").rglob("*.swift"))
    camera_markers = (
        "getUserMedia", "getDisplayMedia", "navigator.mediaDevices", "MediaStream",
        "AVCaptureSession", "AVCaptureDeviceInput", "AVCaptureVideoDataOutput",
        "AVCapturePhotoOutput", "UIImagePickerController", "cameraFlipBtn", "startCamera",
    )
    camera_hits: list[str] = []
    for path in source_files:
        if not path.is_file():
            continue
        source = path.read_text(encoding="utf-8", errors="replace")
        for marker in camera_markers:
            if marker in source:
                camera_hits.append(f"{path.relative_to(ROOT)}:{marker}")
    checks.append({
        "check": "no-camera",
        "file": "web/iOS source",
        "ok": not camera_hits,
        "detail": "kamera ve canlı video API'si yok" if not camera_hits
                  else "yasak kamera API'si bulundu: " + ", ".join(camera_hits),
    })

    workflow_path = ROOT / ".github/workflows/web-quality.yml"
    checks.append({
        "check": "web-ci", "file": ".github/workflows/web-quality.yml",
        "ok": workflow_path.is_file(),
        "detail": "web kalite iş akışı mevcut" if workflow_path.is_file() else "web CI eksik",
    })

    # A supplemental bank is optional, but publishing a partial or tampered
    # catalog is a release error. The original source video is not an asset.
    dense = ROOT / "head-references" / "dense"
    if dense.exists():
        try:
            payload = json.loads((dense / "manifest.json").read_text(encoding="utf-8"))
            entries = payload["entries"]
            if payload["version"] != 1 or not isinstance(entries, list) or not 1 <= len(entries) <= 128:
                raise ValueError("invalid catalog")
            names, hashes = set(), set()
            slots = {"front-1", "front-2", "front-3", "rear-1", "rear-2"}
            slots.update(f"{side}-{angle}" for side in ("left", "right") for angle in (15, 30, 45, 60, 75, 90))
            slots.update(f"rear-{side}-{angle}" for side in ("left", "right") for angle in (120, 150))
            slots.update(f"{side}-{angle}" for side in ("above", "below") for angle in (15, 30))
            for entry in entries:
                name, digest = entry["file"], entry["sha256"]
                if (not isinstance(name, str) or not re.fullmatch(r"frame-[0-9]{4}\.jpeg", name)
                    or name in names or digest in hashes or entry["slot"] not in slots):
                    raise ValueError("invalid or duplicate frame")
                image = dense / name
                if image.is_symlink() or not 4 <= entry["size"] <= 2 * 1024 * 1024 or image.stat().st_size != entry["size"]:
                    raise ValueError("frame size mismatch")
                data = image.read_bytes()
                if not data.startswith(bytes([255, 216, 255])) or not data.endswith(bytes([255, 217])) or hashlib.sha256(data).hexdigest() != digest:
                    raise ValueError("frame integrity mismatch")
                names.add(name)
                hashes.add(digest)
            if {p.name for p in dense.iterdir()} != names | {"manifest.json"}:
                raise ValueError("unlisted files in dense catalog")
            dense_ok, dense_detail = True, f"{len(entries)} supplemental JPEGs verified"
        except (OSError, ValueError, KeyError, TypeError) as error:
            dense_ok, dense_detail = False, str(error)
        checks.append({"check": "dense-reference-integrity", "file": "head-references/dense", "ok": dense_ok, "detail": dense_detail})

    failures = [item for item in checks if not item["ok"]]
    report = {"ok": not failures, "passed": len(checks) - len(failures),
              "failed": len(failures), "checks": checks}
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("RETAKE — REPOSITORY QUALITY CHECK")
        print("=" * 72)
        for item in checks:
            state = "PASS" if item["ok"] else "FAIL"
            print(f"[{state}] {item['file']}: {item['detail']}")
        print("=" * 72)
        print(f"Sonuç: {report['passed']} başarılı, {report['failed']} başarısız kontrol.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())