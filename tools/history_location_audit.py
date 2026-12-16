#!/usr/bin/env python3
"""Read-only audit of location metadata in the Git history (R55, Package A).

Lists every image blob reachable from any ref that still carries GPS (same
detector as ``publish_guard``), with the paths and how many commits contain it.
It changes nothing: no checkout, no rewrite, no push. The rewrite itself is
irreversible and waits for the user's explicit approval
(RETAKE_SECURITY_AUDIT.md section 3); ``--plan`` only prints the steps.

Output lists blob ids and repository paths, never the coordinates.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from publish_guard import has_location  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp", ".heic", ".tif", ".tiff")


def _git(root: Path, *args: str, data: bytes | None = None) -> bytes:
    return subprocess.run(["git", "-C", str(root), *args], input=data, check=True,
                          capture_output=True).stdout


def image_blobs(root: Path) -> dict[str, set[str]]:
    """blob id -> repository paths it appeared under, across all refs."""
    found: dict[str, set[str]] = {}
    for line in _git(root, "rev-list", "--all", "--objects").decode("utf-8", "replace").splitlines():
        sha, _, path = line.partition(" ")
        if path.lower().endswith(IMAGE_SUFFIXES):
            found.setdefault(sha, set()).add(path)
    return found


def audit(root: Path = ROOT) -> dict:
    blobs = image_blobs(root)
    located = []
    for sha, paths in sorted(blobs.items(), key=lambda item: sorted(item[1])[0]):
        if has_location(_git(root, "cat-file", "blob", sha)):
            located.append({"blob": sha, "paths": sorted(paths)})
    head_paths = set(_git(root, "ls-files").decode("utf-8", "replace").splitlines())
    head_blobs = {
        line.split()[2] for line in _git(root, "ls-tree", "-r", "HEAD").decode("utf-8", "replace").splitlines()
        if line.split()[1] == "blob"
    }
    for item in located:
        item["in_head"] = item["blob"] in head_blobs
        item["path_in_head"] = any(path in head_paths for path in item["paths"])
    return {"image_blobs": len(blobs), "located_blobs": len(located),
            "located_in_head": sum(item["in_head"] for item in located), "items": located}


PLAN = """Geçmiş temizleme planı (YALNIZ METİN — bu araç hiçbir şeyi değiştirmez)

Onay gerektirir: geri döndürülemez, bütün commit kimliklerini değiştirir, force-push ister,
açık PR'ları (#153 dahil) ve PC'deki otomatik güncellemeyi etkiler.

1. Yedek: depo kopyasını ayna olarak al (git clone --mirror) ve güvenli yerde sakla.
2. Temizleme: git filter-repo ile yukarıdaki blob'ları publish_guard.strip_jpeg_location
   çıktısıyla değiştir (piksel baytları aynı; yalnız konum bloğu çıkar).
3. Doğrulama: bu araç yeniden çalıştırılır, located_blobs = 0 olmalı; publish_guard yeşil.
4. Yayın: force-push (main ve diğer dallar) — yalnız kullanıcının açık onayıyla.
5. GitHub önbelleği: eski commit'ler bağlantıyla erişilebilir kalabilir; GitHub desteğinden
   önbellek temizliği talebi kullanıcı tarafından yapılır.
6. PC motoru: otomatik güncelleme fast-forward beklediği için PC'deki depo yeniden
   klonlanmalı (adımlar ayrıca yazılacak).
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Git geçmişindeki konum verisi denetimi (salt okunur)")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--json", action="store_true", help="ayrıntıyı JSON olarak yaz")
    parser.add_argument("--plan", action="store_true", help="onay sonrası adımları yazdır (çalıştırmaz)")
    args = parser.parse_args(argv)
    result = audit(args.root)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(f"Geçmişteki görüntü blob'u: {result['image_blobs']} · konum taşıyan: {result['located_blobs']}"
              f" · bunlardan güncel HEAD'de: {result['located_in_head']}")
        for item in result["items"]:
            print(f"  {item['blob'][:12]} {', '.join(item['paths'])}")
    if args.plan:
        print()
        print(PLAN)
    return 0


if __name__ == "__main__":
    sys.exit(main())
