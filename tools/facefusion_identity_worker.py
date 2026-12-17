from __future__ import annotations

import argparse
import json
import math
import sys
import traceback
from pathlib import Path
from typing import Any

try:
    from .identity_consistency import (
        analyze_identity_embeddings, identity_centroid, photo_level_similarities, photo_level_summary,
        similarity_to_centroid
    )
except ImportError:
    from identity_consistency import (
        analyze_identity_embeddings, identity_centroid, photo_level_similarities, photo_level_summary,
        similarity_to_centroid
    )

REPORT_PREFIX = "RETAKE_IDENTITY_REPORT="
READY_PREFIX = "RETAKE_IDENTITY_READY="


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Retake local ArcFace reference consistency worker.")
    parser.add_argument("--facefusion-dir", required=True, type=Path)
    parser.add_argument("--reference-paths", nargs="+", type=Path)
    # Probe mode: score images against a stored identity centroid.
    parser.add_argument("--centroid-file", type=Path)
    parser.add_argument("--probe-paths", nargs="+", type=Path)
    # Serve mode: load the models once, answer JSON lines on stdin (v25).
    parser.add_argument("--serve", action="store_true")
    args = parser.parse_args()
    if args.serve:
        return args
    if bool(args.centroid_file) != bool(args.probe_paths):
        parser.error("--centroid-file ve --probe-paths birlikte verilmeli.")
    if not args.reference_paths and not args.probe_paths:
        parser.error("--reference-paths veya --probe-paths gerekli.")
    return args


def _fail_reference(reference_path: Path, message: str) -> RuntimeError:
    return RuntimeError(f"{reference_path.name}: {message}")


def load_models(facefusion_dir: Path):
    sys.path.insert(0, str(facefusion_dir))
    from facefusion import choices, face_detector, face_recognizer, state_manager, vision

    # Keep the verifier isolated from the later high-resolution swap passes.
    # FaceFusion's resolve_download_url() iterates download_providers while
    # building detector/recognizer model metadata. CLI normally initializes
    # this value; a standalone worker must initialize it explicitly.
    state_manager.init_item("download_providers", list(choices.download_providers))
    state_manager.init_item("execution_device_ids", [0])
    state_manager.init_item("execution_providers", ["cuda", "cpu"])
    state_manager.init_item("face_detector_model", "yolo_face")
    state_manager.init_item("face_detector_size", "640x640")
    state_manager.init_item("face_detector_angles", [0])
    state_manager.init_item("face_detector_margin", [0, 0, 0, 0])
    state_manager.init_item("face_detector_score", 0.35)

    if not face_detector.pre_check():
        raise RuntimeError("FaceFusion YOLO yüz algılayıcı ağırlıkları hazırlanamadı.")
    if not face_recognizer.pre_check():
        raise RuntimeError("FaceFusion ArcFace ONNX ağırlığı hazırlanamadı.")
    return face_detector, face_recognizer, vision


def embed_largest_face(models, image_path: Path, *, require_single: bool = False,
                       box_out: list | None = None, points_out: list | None = None) -> list[float]:
    """Normalized ArcFace embedding of the largest face in the image.

    R55: when ``box_out`` is a list, the selected face's detector box
    ``[x0, y0, x1, y1]`` (probe pixels) is appended to it, so the engine can
    measure a redrawn head's size with the same detector that scored it."""
    face_detector, face_recognizer, vision = models
    reference_path = image_path
    if not reference_path.is_file():
        raise _fail_reference(reference_path, "görsel dosyası bulunamadı.")

    image = vision.read_static_image(str(reference_path))
    if image is None:
        raise _fail_reference(reference_path, "FaceFusion görsel okuyucusu None döndürdü.")
    detections = face_detector.detect_faces(image)
    if not isinstance(detections, (tuple, list)) or len(detections) != 3:
        raise _fail_reference(
            reference_path,
            "FaceFusion detect_faces beklenen (boxes, scores, landmarks) üçlüsünü döndürmedi."
        )
    boxes, scores, landmarks = detections
    if boxes is None or scores is None or landmarks is None:
        raise _fail_reference(
            reference_path,
            "FaceFusion algılayıcısı boxes/scores/landmarks alanlarından birini None döndürdü."
        )
    if len(boxes) == 0:
        raise _fail_reference(reference_path, "ArcFace ön kontrolü yüz bulamadı.")
    if len(scores) != len(boxes) or len(landmarks) != len(boxes):
        raise _fail_reference(
            reference_path,
            f"Algılama alanlarının sayısı eşleşmiyor (boxes={len(boxes)}, "
            f"scores={len(scores)}, landmarks={len(landmarks)})."
        )

    if require_single:
        # YOLO emits several overlapping boxes per real face. Use the
        # installed FaceFusion's own NMS before enforcing a single face.
        from facefusion.face_helper import apply_nms, get_nms_threshold
        indices = [int(i) for i in apply_nms(boxes, scores, 0.35,
                                             get_nms_threshold("yolo_face", [0]))]
        if len(indices) != 1 or not 0 <= indices[0] < len(boxes):
            raise _fail_reference(reference_path, "Eğitim için tam bir yüz gerekli.")
    else:
        indices = range(len(boxes))

    def detection_rank(index: int) -> tuple[float, float]:
        box = boxes[index]
        if box is None or len(box) < 4:
            return 0.0, 0.0
        area = max(0.0, float(box[2] - box[0])) * max(0.0, float(box[3] - box[1]))
        score = float(scores[index]) if scores[index] is not None else 0.0
        return area, score

    selected = max(indices, key=detection_rank)
    if box_out is not None:
        box_out.append(_box(boxes[selected]))
    selected_landmarks = landmarks[selected]
    if points_out is not None:
        points_out.append(_points(selected_landmarks))
    if selected_landmarks is None:
        raise _fail_reference(reference_path, "Seçilen yüz için 5 noktalı landmark None döndü.")

    # FaceFusion 3.9.2 returns (raw_embedding, normalized_embedding).
    embedding_result: Any = face_recognizer.calculate_face_embedding(image, selected_landmarks)
    if not isinstance(embedding_result, (tuple, list)) or len(embedding_result) != 2:
        raise _fail_reference(
            reference_path,
            "ArcFace embedding çağrısı beklenen iki vektörlü sonucu döndürmedi."
        )
    raw_embedding, normalized_embedding = embedding_result
    if raw_embedding is None or normalized_embedding is None:
        raise _fail_reference(reference_path, "ArcFace ONNX modeli embedding vektörü döndürmedi.")

    vector = normalized_embedding.ravel()
    if getattr(vector, "size", 0) == 0:
        raise _fail_reference(reference_path, "ArcFace embedding boş.")
    return [float(value) for value in vector]


def _box(box: Any) -> list[float] | None:
    """A detector box as four finite numbers with positive size, else None."""
    try:
        values = [float(box[index]) for index in range(4)]
    except (TypeError, ValueError, IndexError):
        return None
    if not all(math.isfinite(value) for value in values) or values[2] <= values[0] or values[3] <= values[1]:
        return None
    return [round(value, 1) for value in values]


def _points(landmarks: Any) -> list[list[float]] | None:
    """R65: the detector's five landmarks (eyes, nose, mouth corners) as
    finite pixel pairs, else None."""
    try:
        values = [[float(landmarks[index][0]), float(landmarks[index][1])] for index in range(5)]
    except (TypeError, ValueError, IndexError):
        return None
    if not all(math.isfinite(value) for pair in values for value in pair):
        return None
    return [[round(x, 1), round(y, 1)] for x, y in values]


def run(facefusion_dir: Path, reference_paths: list[Path]) -> dict[str, object]:
    if len(reference_paths) != 25:
        raise ValueError(f"ArcFace doğrulaması için tam 25 referans gerekli; gelen: {len(reference_paths)}.")
    models = load_models(facefusion_dir)
    embeddings: list[list[float]] = []
    names: list[str] = []
    for number, reference_path in enumerate(reference_paths, start=1):
        embeddings.append(embed_largest_face(models, reference_path))
        names.append(reference_path.name)
        print(f"[ArcFace] Referans {number}/25 doğrulandı: {reference_path.name}", flush=True)

    report = analyze_identity_embeddings(embeddings, names)
    # The person's identity as one vector: mean of the consistent references.
    report["centroid"] = identity_centroid(embeddings, report["outlier_indices"])
    # Typical similarity of a genuine photo of this person to that centroid.
    report.update(photo_level_summary(photo_level_similarities(embeddings, report["outlier_indices"])))
    report["ok"] = True
    return report


def probe_with_models(models, centroid: list[float], probe_paths: list[Path],
                      faces: list | None = None, points: list | None = None) -> list[float | None]:
    """Similarity of each probe's largest face; with ``faces`` (a list), each
    probe's face box too (None where no face was found)."""
    similarities: list[float | None] = []
    for probe_path in probe_paths:
        box: list = []
        marks: list = []
        try:
            if faces is None:
                vector = embed_largest_face(models, probe_path)
            elif points is None:
                vector = embed_largest_face(models, probe_path, box_out=box)
            else:
                vector = embed_largest_face(models, probe_path, box_out=box, points_out=marks)
            similarities.append(round(similarity_to_centroid(vector, centroid), 6))
        except RuntimeError as error:
            print(f"[ArcFace] {error}", flush=True)
            similarities.append(None)
        if faces is not None:
            faces.append(box[0] if box else None)
        if points is not None:
            points.append(marks[0] if marks else None)
    return similarities


def probe_single_faces(models, centroid, probe_paths):
    """Explicit one-face-only measurement, no largest-face fallback."""
    values, boxes = [], []
    for path in probe_paths:
        found = []
        try:
            vector = embed_largest_face(models,path,require_single=True,box_out=found)
            values.append(round(similarity_to_centroid(vector,centroid),6))
            boxes.append(found[0] if found else None)
        except (RuntimeError,ValueError,TypeError):
            values.append(None)
            boxes.append(None)
    return values,boxes


def probe(facefusion_dir: Path, centroid_file: Path, probe_paths: list[Path]) -> dict[str, object]:
    """Similarity of each probe image's largest face to the stored centroid."""
    centroid = json.loads(centroid_file.read_text(encoding="utf-8"))
    models = load_models(facefusion_dir)
    return {"ok": True, "similarities": probe_with_models(models, centroid, probe_paths)}


def _valid_request(request: Any) -> tuple[list[float], list[Path]]:
    if not isinstance(request, dict):
        raise ValueError("istek bir nesne olmalı")
    centroid, probes = request.get("centroid"), request.get("probes")
    if not isinstance(centroid, list) or not 64 <= len(centroid) <= 4096 or not all(
            type(value) in (int, float) for value in centroid):
        raise ValueError("centroid geçersiz")
    if not isinstance(probes, list) or not 1 <= len(probes) <= 64 or not all(isinstance(path, str) for path in probes):
        raise ValueError("probes geçersiz")
    return [float(value) for value in centroid], [Path(path) for path in probes]


def serve(facefusion_dir: Path, models=None, stdin=None, stdout=None) -> int:
    """Answer one JSON request per line with the models loaded once.

    Only the engine that started this process writes to its stdin; paths are
    the engine's own temporary files.
    """
    if stdin is None and stdout is None:
        # The engine reads and writes UTF-8 whatever the Windows code page.
        for stream in (sys.stdin, sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout

    def emit(prefix: str, payload: dict[str, object]) -> None:
        stdout.write(prefix + json.dumps(payload, ensure_ascii=True) + "\n")
        stdout.flush()

    try:
        models = models or load_models(facefusion_dir)
    except Exception as error:
        emit(READY_PREFIX, {"ok": False, "error": f"{type(error).__name__}: {error}"})
        return 2
    emit(READY_PREFIX, {"ok": True})
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        request_id = None
        try:
            request = json.loads(line)
            if isinstance(request, dict) and request.get("op") == "quit":
                break
            request_id = request.get("id") if isinstance(request, dict) else None
            centroid, probes = _valid_request(request)
            if request.get("single_face") is True:
                values,boxes=probe_single_faces(models,centroid,probes)
                emit(REPORT_PREFIX,{"id":request_id,"ok":True,"single_face":True,"similarities":values,"faces":boxes})
            elif request.get("faces") is True:
                boxes: list = []
                marks: list = []
                values = probe_with_models(models, centroid, probes, faces=boxes, points=marks)
                emit(REPORT_PREFIX, {"id": request_id, "ok": True, "similarities": values, "faces": boxes,
                                     "points": marks})
            else:
                emit(REPORT_PREFIX, {"id": request_id, "ok": True, "similarities": probe_with_models(models, centroid, probes)})
        except Exception as error:
            emit(REPORT_PREFIX, {"id": request_id, "ok": False, "error": f"{type(error).__name__}: {error}"})
    return 0


def main() -> int:
    args = parse_args()
    if args.serve:
        facefusion_dir = args.facefusion_dir.expanduser().resolve()
        return serve(facefusion_dir)
    stage = "FaceFusion ArcFace worker başlatılıyor"
    try:
        stage = "FaceFusion dizini doğrulanıyor"
        facefusion_dir = args.facefusion_dir.expanduser().resolve()
        if not (facefusion_dir / "facefusion.py").is_file():
            raise FileNotFoundError(f"FaceFusion facefusion.py bulunamadı: {facefusion_dir}")

        stage = "FaceFusion yüz algılayıcı ve ArcFace modülleri yükleniyor"
        # run() logs each successful reference. The traceback below preserves
        # the exact failing FaceFusion call instead of returning only its text.
        report = (
            probe(facefusion_dir, args.centroid_file, args.probe_paths)
            if args.probe_paths else run(facefusion_dir, args.reference_paths)
        )
        print(REPORT_PREFIX + json.dumps(report, ensure_ascii=True), flush=True)
        return 0
    except Exception as error:
        detail = (
            f"{type(error).__name__}: {error}\n"
            f"Traceback (son çağrı en altta):\n{traceback.format_exc()}"
        )
        print(REPORT_PREFIX + json.dumps({
            "ok": False,
            "stage": stage,
            "error": detail
        }, ensure_ascii=True), flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
