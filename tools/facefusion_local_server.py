from __future__ import annotations

import argparse
import gc
import os
import hmac
import json
import math
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from email.parser import BytesParser
from email import policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

try:
    from .identity_limits import identity_limit_header
    from .reference_quality import reference_weights_enabled, measure_paths, measure_face_luma, dynamic_weights, reference_quality_header
    from .hair_match import measure_hair_match
    from .self_correction import correction_header, executor_enabled as self_correction_enabled, executable_retry, run_header as self_correction_run_header, executable_retries, regions_enabled as self_correction_regions_enabled, budget_seconds as self_correction_budget, side_regressed, regions_run_header, SIDE_CHECK
    from .fine_features import open_mouth_candidate, open_eye_candidate, eye_open_ratio, EYE_MIN_GAIN, eye_height_header, mouth_alignment_header, gaze_shift_header, lip_tone_header, gaze_restore_candidate, gaze_shift_amount, GAZE_MIN_GAIN, lip_tone_candidate, lip_tone_deviation, LIP_MIN_GAIN
    from .finishing_search import finishing_variants, select_measured_finish
    from .photo_naturalness import face_tone_candidate, face_tone_drift, tone_drift_header, TONE_FACTOR, TONE_CAP, TONE_FULL_FACTOR, TONE_FULL_CAP, grain_match_candidate, scene_light_header, scene_tone_enabled, scene_tone_settings, scene_tone_header
    from .native_texture_finish import native_texture_candidate
    from .managed_flux2 import MODEL as MANAGED_FLUX, ManagedFluxError, managed_diagnostics, flux_job_blocked, claim_flux_attempt, note_flux_success, note_flux_failure
    from .job_result_store import LocalResultStore, TTL_SECONDS as DISK_RESULT_TTL_SECONDS
    from .model_integrity import BackgroundModelCheck
    from .retake_auto_update import public_summary as auto_update_public, read_state as read_auto_update_state, state_path as auto_update_state_path
    from .ultra_step_budget import InJobPatience, StepHistory, StepPlan, REFINE_NEAR_MISS
    from . import generative_portrait as generative
    from .head_view import generate_head_view, angular_identity_ok, MAX_BODY as MAX_HEAD_REQUEST
    from .portrait_edit import PortraitEdit, openai_available, portrait_indices, local_portrait_candidates, select_portrait_candidate
    from .nim_photo_edit import configured_editors, candidate_from_editor, interior_texture_gain, editor_quality_rank, select_editor_candidate
    from .ultra_calibration import CalibrationStore, bank_key, schedule_signature, pose_learning_context, holdout_header
    from .nvidia_judge import (
        MAX_CANDIDATES as JUDGE_MAX_CANDIDATES, build_judge, face_crop_jpeg, judge_headers,
        judge_status, judge_transport, judged_winner
    )
    from .facefusion_quality import PIXEL_BOOST_FALLBACKS, is_near_noop, measure_final_face_edit, edit_acceptable
    from .retake_cache import IdentityReportCache, PassCache, StageTimings, references_digest, IdentityScoreCache
    from .identity_scorer import PersistentIdentityScorer
    from .realism_service import PersistentRealismWorker, persistent_realism_enabled
    from .identity_selection import plan_identity_source_sets, select_texture_reference, choose_identity_pool, strict_self_test_pools
    from .photo_realism_gate import check_render_file
    from .ultra_quality import fuse_reinforcement_detail, check_photo_detail, self_fidelity, regional_edit_statistics, choose_detail_safe_tie, select_verified_regional_candidate, check_detail_gate, balance_with_original, check_reinforcement_detail, select_sufficient_realism, reinforcement_wanted
    from .retake_output_transport import prepare_inference_target, encode_preblended_result, prepare_small_face_inference, prepare_visible_identity_probe, verify_visible_checkpoint
    from .image_intelligence import analyze_target
    from .job_telemetry import StageClock, ResourceSampler, PartTimer, gpu_snapshot
    from .memory_budget import MemoryBudget, activate as activate_memory_budget, checkpoint as memory_checkpoint
    from .realism_crash import record_crash, crash_header, record_launch, reload_header
    from .job_telemetry import system_memory
    from .quality_objectives import evaluate as objectives_evaluate, header as objectives_header, candidate_label as objectives_label
    from .identity_method import with_anatomy_first, anatomy_first_header, identity_method_header
    from .model_orchestrator import summary as orchestration_summary
    from .adaptive_rounds import Round as AdaptiveRound, should_stop as adaptive_rounds_stop, trace_header as adaptive_trace_header, decision_header as adaptive_decision_header
    from .benchmark_catalog import valid_case as benchmark_case, save_case as save_benchmark_case, list_cases as benchmark_cases, REPLAY_HEADER as BENCHMARK_REPLAY_HEADER
    from .retake_rim_cleanup import inspect_dark_rim_file, repair_dark_rim_file, upper_seam_candidate_file, upper_seam_quality_guard
    from .neck_harmonization import neck_candidate_file, neck_delivery_evidence
    from .portrait_evidence import reference_evidence_file, format_evidence, regional_tie_indices, choose_regional_evidence, reference_appearance_keeps
    from .fine_features import refine_fine_features_file, accept_fine_refinement, delivered_fine_report, describe_report as describe_fine_report
    from .ultra_mode import (
        ULTRA_VARIATIONS, ULTRA_MIN_SECONDS, ULTRA_SEARCH_BUDGET_SECONDS, ULTRA_REALISM_TIE_LOSS,
        prefer_ultra_candidate, score_from_headers, should_continue_ultra, with_variation,
        identity_acceptable, jury_identity_acceptable, max_peak_acceptable, MAX_PEAK_LOSS, identity_sufficiency, is_identity_sufficient, realism_order, sufficiency_from_level, finishing_identity_floor, advance_finishing_floor,
        identity_aspiration, identity_gain, needs_extra_finalist, extra_search_reason, visual_refinement_base, choose_extra_variations, defer_flux_retry, plan_extra_spec, judge_quality_guard, verified_candidate_score, adaptive_search_stop, low_identity_plateau_header, experimental_low_identity_stop, max_realism_converged, naturalness_from_headers, finishing_visual_guard,
        ULTRA_EXTRA_START_BUDGET_SECONDS, ULTRA_DEPTHS, ULTRA_DEFAULT_DEPTH, ultra_depth, depth_summary,
        RefinePlanner, with_refinement, normalize_refinement, finalist_specs, ExtraSearchBudget, REALISM_SEED_BASE,
        REALISM_SEED_STRIDE, MAX_RERUN_ATTEMPT, realism_finalist_seed, format_ultra_timing, reference_appearance_from_headers, fine_quality_from_headers,
        input_identity_status, input_matched_mode, input_matched_search_stop, input_matched_realism_converged,
        level_reached_search_stop, level_reached_realism_converged,
        input_matched_identity_met
    )
except ImportError:
    from identity_limits import identity_limit_header
    from reference_quality import reference_weights_enabled, measure_paths, measure_face_luma, dynamic_weights, reference_quality_header
    from hair_match import measure_hair_match
    from self_correction import correction_header, executor_enabled as self_correction_enabled, executable_retry, run_header as self_correction_run_header, executable_retries, regions_enabled as self_correction_regions_enabled, budget_seconds as self_correction_budget, side_regressed, regions_run_header, SIDE_CHECK
    from fine_features import open_mouth_candidate, open_eye_candidate, eye_open_ratio, EYE_MIN_GAIN, eye_height_header, mouth_alignment_header, gaze_shift_header, lip_tone_header, gaze_restore_candidate, gaze_shift_amount, GAZE_MIN_GAIN, lip_tone_candidate, lip_tone_deviation, LIP_MIN_GAIN
    from finishing_search import finishing_variants, select_measured_finish
    from photo_naturalness import face_tone_candidate, face_tone_drift, tone_drift_header, TONE_FACTOR, TONE_CAP, TONE_FULL_FACTOR, TONE_FULL_CAP, grain_match_candidate, scene_light_header, scene_tone_enabled, scene_tone_settings, scene_tone_header
    from native_texture_finish import native_texture_candidate
    from managed_flux2 import MODEL as MANAGED_FLUX, ManagedFluxError, managed_diagnostics, flux_job_blocked, claim_flux_attempt, note_flux_success, note_flux_failure
    from job_result_store import LocalResultStore, TTL_SECONDS as DISK_RESULT_TTL_SECONDS
    from model_integrity import BackgroundModelCheck
    from retake_auto_update import public_summary as auto_update_public, read_state as read_auto_update_state, state_path as auto_update_state_path
    from ultra_step_budget import InJobPatience, StepHistory, StepPlan, REFINE_NEAR_MISS
    import generative_portrait as generative
    from head_view import generate_head_view, angular_identity_ok, MAX_BODY as MAX_HEAD_REQUEST
    from portrait_edit import PortraitEdit, openai_available, portrait_indices, local_portrait_candidates, select_portrait_candidate
    from nim_photo_edit import configured_editors, candidate_from_editor, interior_texture_gain, editor_quality_rank, select_editor_candidate
    from ultra_calibration import CalibrationStore, bank_key, schedule_signature, pose_learning_context, holdout_header
    from nvidia_judge import (
        MAX_CANDIDATES as JUDGE_MAX_CANDIDATES, build_judge, face_crop_jpeg, judge_headers,
        judge_status, judge_transport, judged_winner
    )
    from facefusion_quality import PIXEL_BOOST_FALLBACKS, is_near_noop, measure_final_face_edit, edit_acceptable
    from retake_cache import IdentityReportCache, PassCache, StageTimings, references_digest, IdentityScoreCache
    from identity_scorer import PersistentIdentityScorer
    from realism_service import PersistentRealismWorker, persistent_realism_enabled
    from identity_selection import plan_identity_source_sets, select_texture_reference, choose_identity_pool, strict_self_test_pools
    from photo_realism_gate import check_render_file
    from ultra_quality import fuse_reinforcement_detail, check_photo_detail, self_fidelity, regional_edit_statistics, choose_detail_safe_tie, select_verified_regional_candidate, check_detail_gate, balance_with_original, check_reinforcement_detail, select_sufficient_realism, reinforcement_wanted
    from retake_output_transport import prepare_inference_target, encode_preblended_result, prepare_small_face_inference, prepare_visible_identity_probe, verify_visible_checkpoint
    from image_intelligence import analyze_target
    from job_telemetry import StageClock, ResourceSampler, PartTimer, gpu_snapshot
    from memory_budget import MemoryBudget, activate as activate_memory_budget, checkpoint as memory_checkpoint
    from realism_crash import record_crash, crash_header, record_launch, reload_header
    from job_telemetry import system_memory
    from quality_objectives import evaluate as objectives_evaluate, header as objectives_header, candidate_label as objectives_label
    from identity_method import with_anatomy_first, anatomy_first_header, identity_method_header
    from model_orchestrator import summary as orchestration_summary
    from adaptive_rounds import Round as AdaptiveRound, should_stop as adaptive_rounds_stop, trace_header as adaptive_trace_header, decision_header as adaptive_decision_header
    from benchmark_catalog import valid_case as benchmark_case, save_case as save_benchmark_case, list_cases as benchmark_cases, REPLAY_HEADER as BENCHMARK_REPLAY_HEADER
    from retake_rim_cleanup import inspect_dark_rim_file, repair_dark_rim_file, upper_seam_candidate_file, upper_seam_quality_guard
    from neck_harmonization import neck_candidate_file, neck_delivery_evidence
    from portrait_evidence import reference_evidence_file, format_evidence, regional_tie_indices, choose_regional_evidence, reference_appearance_keeps
    from fine_features import refine_fine_features_file, accept_fine_refinement, delivered_fine_report, describe_report as describe_fine_report
    from ultra_mode import (
        ULTRA_VARIATIONS, ULTRA_MIN_SECONDS, ULTRA_SEARCH_BUDGET_SECONDS, ULTRA_REALISM_TIE_LOSS,
        prefer_ultra_candidate, score_from_headers, should_continue_ultra, with_variation,
        identity_acceptable, jury_identity_acceptable, max_peak_acceptable, MAX_PEAK_LOSS, identity_sufficiency, is_identity_sufficient, realism_order, sufficiency_from_level, finishing_identity_floor, advance_finishing_floor,
        identity_aspiration, identity_gain, needs_extra_finalist, extra_search_reason, visual_refinement_base, choose_extra_variations, defer_flux_retry, plan_extra_spec, judge_quality_guard, verified_candidate_score, adaptive_search_stop, low_identity_plateau_header, experimental_low_identity_stop, max_realism_converged, naturalness_from_headers, finishing_visual_guard,
        ULTRA_EXTRA_START_BUDGET_SECONDS, ULTRA_DEPTHS, ULTRA_DEFAULT_DEPTH, ultra_depth, depth_summary,
        RefinePlanner, with_refinement, normalize_refinement, finalist_specs, ExtraSearchBudget, REALISM_SEED_BASE,
        REALISM_SEED_STRIDE, MAX_RERUN_ATTEMPT, realism_finalist_seed, format_ultra_timing, reference_appearance_from_headers, fine_quality_from_headers,
        input_identity_status, input_matched_mode, input_matched_search_stop, input_matched_realism_converged,
        level_reached_search_stop, level_reached_realism_converged,
        input_matched_identity_met
    )

MAX_REFERENCES = 25
MIN_REFERENCES = MAX_REFERENCES
MAX_FILE_BYTES = 25 * 1024 * 1024
MAX_REQUEST_BYTES = 180 * 1024 * 1024
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
INFERENCE_LOCK = threading.Lock()
JOBS_LOCK = threading.Lock()
JOBS: dict[str, dict[str, Any]] = {}
MAX_KEPT_JOBS = 3
JOB_RESULT_TTL_SECONDS = 30 * 60


def subprocess_options() -> dict[str, Any]:
    # A Pythonw-hosted Windows bridge must not flash console windows for
    # each of the FaceFusion/ArcFace/diffusion child processes.
    if sys.platform == 'win32' and os.environ.get('RETAKE_BACKGROUND') == '1':
        return {'creationflags': subprocess.CREATE_NO_WINDOW}
    return {}
JOB_STAGES = (
    "25 referans ArcFace ile karşılaştırılıyor",
    "Kimlik geçişi (AlphaFace)",
    "Kimlik pekiştirme (InSwapper)",
    "Görünüm ve sakal geçişi (UniFace)",
    "Dikişsiz birleştirme ve kafa oranı",
    "Fotoğraf gerçekçiliği (difüzyon)",
    "Kimlik benzerliği ölçülüyor",
)
REINFORCE_STAGE = 2
REALISM_STAGE = 5
SCORING_STAGE = 6
# A realism render may cost at most this much ArcFace similarity to be used.
REALISM_MAX_IDENTITY_LOSS = 0.004
# (tone harmonization, shading cap) per compositing variant; the first is the
# most seamless. Measured on the user's photos (ArcFace to the references):
# 0.9 -> 0.743, 0.6 -> 0.765, 0.35 -> 0.782, borders invisible in all three.
COMPOSITE_VARIANTS = ((0.9, None), (0.6, 0.25), (0.35, 0.15))
DEFAULT_SHADING_STRENGTH = 0.35
# A variant may show at most this much more border than the most seamless
# one (per 100 px of face width), and always this much.
BORDER_STEP_RATIO = 2.0
BORDER_STEP_FLOOR = 0.6
# A blend may be at most this many naturalness points (0-100) behind the most
# natural one to compete on identity.
NATURALNESS_TOLERANCE = 8.0
# Bumped when the cached ArcFace report gains fields (centroid for scoring).
IDENTITY_REPORT_VERSION = "centroid-v2"
PAIRING_HEADER = "X-Retake-Token"
# Identity swappers, measured on real photos with the same 25 references
# (CPU, full pipeline, HyperSwap 1b vs AlphaFace, ArcFace / naturalness):
#   512 px  garden 0.798/81 vs 0.795/78   night 0.845/84 vs 0.839/82
#   1024 px garden 0.801/79 vs 0.801/73   night 0.847/86 vs 0.840/86
#           studio 0.878/80 vs 0.865/87 (HyperSwap warmer, smoother skin)
# Neither wins every photo, so Ultra alternates them across variants (even:
# HyperSwap 1b, odd: AlphaFace) and the identity/naturalness rules decide per
# photo; a failed HyperSwap pass
# (e.g. the model cannot be downloaded) falls back to AlphaFace.
# Licenses (FaceFusion catalogue): hyperswap_1b_256 ResearchRAIL,
# alphaface_256 Non-Commercial — personal use only, see docs.
IDENTITY_MODEL = "hyperswap_1b_256"
IDENTITY_FALLBACK_MODEL = "alphaface_256"
IDENTITY_MODELS = (IDENTITY_MODEL, IDENTITY_FALLBACK_MODEL)


def identity_model_for(variation: int) -> str:
    """Even variants (incl. the default 0) use HyperSwap 1b, odd ones AlphaFace."""
    return IDENTITY_MODELS[int(variation) % len(IDENTITY_MODELS)]
# A second identity pass over the first one's result. On the user's photos
# ArcFace similarity to the references went 0.803 (AlphaFace) -> 0.832
# (AlphaFace + InSwapper); AlphaFace twice gave 0.816. It is kept only when
# the measurement confirms it for the photo at hand.
REINFORCE_MODEL = "inswapper_128"
APPEARANCE_MODEL = "uniface_256"
HYBRID_PROFILE_VERSION = "retake_hybrid_25_reference_ultra_v22"
# Keep the transport model identifier stable for older web clients. Track
# quality-pipeline changes separately for deployment and calibration checks.
# r10: on top of main's r9 — HyperSwap 1b identity model (alternating with
# AlphaFace), naturalness guard on regional transfers, detail-fused
# reinforcement; resets the learned variant order of the AlphaFace era.
QUALITY_PIPELINE_REVISION = "portrait-quality-20261216-r137"
# R38: Ultra learning (variant order) is keyed to this epoch, not to every
# quality revision. Bump it only when the meaning of a variant or of the
# scheduling proxy (identity, detail, naturalness, rim fraction, appearance)
# changes. r34 changed the rim metric; r35-r38 did not.
CALIBRATION_EPOCH = "portrait-quality-20261209-r34"
# A split jury vote whose best option drew at most this share is not sent to
# a two-way runoff (it abstained in every observed Max job).
JURY_RUNOFF_MIN_AGREEMENT = 0.25
IDENTITY_VERIFIER_MODEL = "arcface_w600k_r50"
FACE_ENHANCER_MODEL = "gfpgan_1.4"
# FaceFusion renders a full-strength enhancer output; Retake applies the
# conservative 25% blend once after inference, preserving the existing alpha.
FACE_ENHANCER_BLEND = 25
FACE_ENHANCER_INTERNAL_BLEND = 100
FACE_ENHANCER_WEIGHT = 0.25
DETAIL_TRANSFER_STRENGTH = 0.20
DEFAULT_TARGET_WIDTH = 784
DEFAULT_TARGET_HEIGHT = 1024
MIN_TARGET_EDGE = 256
MAX_TARGET_WIDTH = 1600
MAX_TARGET_HEIGHT = 2048
HEAD_FIT_MIN = 0.85
HEAD_FIT_MAX = 1.18
# (swapper weight, lower-face detail strength, head-fit strength).
# Head-fit strength scales the head reshape measured by the browser from the
# 25 references: 1 = measured fit, 0 = keep the photo's own head proportions.
# The first three keep the swapper weight, so "regenerate" reuses both cached
# FaceFusion passes and only redoes blending and head fitting (seconds, not
# minutes). The fourth is a genuinely different, softer identity pass.
FACE_SWAP_VARIATIONS = (
    # v20: CLI supports exact 0.05 steps, not 0.94/0.96/0.99.
    # Cover 1.00 / 0.95 / 0.90 early with varied texture/shape settings.
    (1.00, 0.20, 1.00),
    (1.00, 0.24, 0.00),
    (1.00, 0.12, 1.50),
    (0.95, 0.30, 0.50),
    (1.00, 0.08, 0.00),
    (1.00, 0.32, 0.00),
    (0.90, 0.14, 0.65),
    (1.00, 0.28, 1.20),
    (0.95, 0.10, 0.00),
    (0.95, 0.28, 0.85),
    (0.95, 0.36, 0.00),
    (0.95, 0.10, 1.10),
    (0.95, 0.18, 0.00),
    (0.95, 0.30, 0.65),
    (0.95, 0.08, 0.00),
    (0.95, 0.24, 1.20),
    (0.90, 0.14, 0.70),
    (0.90, 0.32, 0.00),
    (0.95, 0.14, 0.00),
    (0.95, 0.24, 0.90),
    (0.90, 0.08, 0.00),
    (0.90, 0.24, 1.00),
    (0.90, 0.18, 0.00),
    (0.90, 0.30, 0.70),
)


class IdentityVerificationError(RuntimeError):
    pass


class IdentityConflictError(IdentityVerificationError):
    pass


class NoOpSwapError(RuntimeError):
    """A candidate whose face did not change enough to be delivered.

    R40: `reason` is a fixed word for the diagnostics header, never a message:
    "unchanged" (the swap altered nothing: detection or model problem) or
    "small-change" (a real swap below the meaningful-change gate, typical
    when the input already looks like the person).
    """
    REASONS = ("unchanged", "small-change")

    def __init__(self, message: str = "", reason: str = "unchanged"):
        super().__init__(message)
        self.reason = reason if reason in self.REASONS else "unchanged"


FACE_OCCLUDER_MODEL = "xseg_1"
FACE_PARSER_MODEL = "bisenet_resnet_34"
FACE_MASK_TYPES = ("box", "occlusion", "region")
# Deliberately exclude "glasses" so target eyewear is preserved by the parser mask.
FACE_MASK_REGIONS = (
    "skin",
    "left-eyebrow",
    "right-eyebrow",
    "left-eye",
    "right-eye",
    "nose",
    "mouth",
    "upper-lip",
    "lower-lip"
)


def face_mask_cli_arguments() -> list[str]:
    """Return FaceFusion 3.9.2 parser/occlusion mask arguments."""
    return [
        "--face-occluder-model", FACE_OCCLUDER_MODEL,
        "--face-parser-model", FACE_PARSER_MODEL,
        "--face-mask-types", *FACE_MASK_TYPES,
        "--face-mask-regions", *FACE_MASK_REGIONS,
        "--face-mask-blur", "0.30"
    ]


def image_extension(content_type: str, payload: bytes) -> str:
    normalized = (content_type or "").split(";", 1)[0].strip().lower()
    if normalized == "image/png" and payload.startswith(PNG_SIGNATURE):
        return ".png"
    if normalized == "image/jpeg" and payload.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if normalized == "image/webp" and len(payload) >= 12 and payload[:4] == b"RIFF" and payload[8:12] == b"WEBP":
        return ".webp"
    raise ValueError("Yalnızca geçerli PNG, JPEG veya WebP görselleri kabul edilir.")


MAX_JAW_CONTROLS = 32
JAW_EXACT_MAX_SCALE = 1.0
MAX_JAW_ANCHORS = 16


def _point(value: Any, size: dict[str, int], margin: float) -> list[float]:
    if (
        not isinstance(value, list) or len(value) != 2
        or any(isinstance(item, bool) or not isinstance(item, (int, float)) or not math.isfinite(item) for item in value)
        or not -margin <= value[0] <= size["width"] + margin
        or not -margin <= value[1] <= size["height"] + margin
    ):
        raise ValueError("Çene hattı noktaları hedef kırpımın içinde sayı çiftleri olmalı.")
    return [float(value[0]), float(value[1])]


def _validate_jaw_warp(value: Any, size: dict[str, int], bounds: dict[str, float]) -> dict[str, Any] | None:
    """Optional jawline controls from the browser (target-crop pixel space)."""
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError("Çene hattı verisi nesne olmalı.")
    controls, anchors = value.get("controls"), value.get("anchors", [])
    if not isinstance(controls, list) or not 1 <= len(controls) <= MAX_JAW_CONTROLS:
        raise ValueError(f"Çene hattı 1 ile {MAX_JAW_CONTROLS} arasında kontrol noktası içermeli.")
    if not isinstance(anchors, list) or len(anchors) > MAX_JAW_ANCHORS:
        raise ValueError(f"Çene hattı en fazla {MAX_JAW_ANCHORS} sabit nokta içerebilir.")
    margin = 0.25 * max(size["width"], size["height"])
    limit = bounds["width"] * 0.2
    checked = []
    for control in controls:
        if not isinstance(control, dict):
            raise ValueError("Çene hattı kontrol noktası geçersiz.")
        start, end = _point(control.get("from"), size, margin), _point(control.get("to"), size, margin)
        if math.hypot(end[0] - start[0], end[1] - start[1]) > limit:
            raise ValueError("Çene hattı kaydırması izin verilen sınırı aşıyor.")
        checked.append({"from": start, "to": end})
    exact = value.get("exact", False)
    if not isinstance(exact, bool):
        raise ValueError("Çene hattı 'exact' alanı doğru/yanlış olmalı.")
    # exact: the browser's pose-free 3D plan already targets the person's own
    # contour, so the engine must not exaggerate it (see JAW_EXACT_MAX_SCALE).
    return {"controls": checked, "anchors": [_point(anchor, size, margin) for anchor in anchors], "exact": exact}


MAX_REAL_FACE_CANDIDATES = 6


def _validate_real_face(value: Any, size: dict[str, int]) -> dict[str, Any] | None:
    """Optional real-photo face: the target crop's 478-point mesh and, for each
    candidate reference photo (best pose match first), its mesh."""
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError("Gerçek fotoğraf verisi nesne olmalı.")
    try:
        from .retake_detail import validate_mesh
    except ImportError:
        from retake_detail import validate_mesh
    margin = 0.25 * max(size["width"], size["height"])
    try:
        target_points = validate_mesh(value.get("targetLandmarks"), size["width"], size["height"], margin)
        references = value.get("references")
        if references is None and "referenceLandmarks" in value:  # single-candidate form
            references = [{"landmarks": value.get("referenceLandmarks")}]
        if not isinstance(references, list) or not 1 <= len(references) <= MAX_REAL_FACE_CANDIDATES:
            raise ValueError(f"1–{MAX_REAL_FACE_CANDIDATES} aday olmalı.")
        meshes = [
            validate_mesh(item.get("landmarks") if isinstance(item, dict) else None, 4096, 4096, 0).tolist()
            for item in references
        ]
    except (ValueError, TypeError) as error:
        raise ValueError(f"Gerçek fotoğraf yüz ağı geçersiz: {error}") from error
    mode = value.get("mode", "full")
    if mode not in ("full", "lower", "both"):
        raise ValueError("Gerçek fotoğraf aktarım modu full, lower veya both olmalı.")
    if any(type(item.get("angular", False)) is not bool for item in references):
        raise ValueError("Ek açı işareti true/false olmalı.")
    return {"mode": mode, "targetLandmarks": target_points.tolist(), "references": [
        {"landmarks": mesh, **({"angular": True} if item.get("angular") is True else {})}
        for mesh, item in zip(meshes, references)]}


def _validate_target_landmarks(value: Any, size: dict[str, int]) -> list[list[float]] | None:
    """Optional 478-point mesh of the face in the target crop (crop pixels)."""
    if value is None:
        return None
    try:
        from .retake_detail import validate_mesh
    except ImportError:
        from retake_detail import validate_mesh
    try:
        points = validate_mesh(value, size["width"], size["height"], 0.25 * max(size["width"], size["height"]))
    except (ValueError, TypeError) as error:
        raise ValueError(f"Hedef yüz ağı geçersiz: {error}") from error
    return points.tolist()


def _validate_metadata(metadata: Any, reference_count: int) -> dict[str, Any]:
    if not isinstance(metadata, dict):
        raise ValueError("Profil metadata alanı geçerli JSON nesnesi olmalı.")
    weights = metadata.get("referenceWeights")
    if not isinstance(weights, list) or len(weights) != reference_count:
        raise ValueError("Referans kalite ağırlıkları, gönderilen referans sayısıyla eşleşmiyor.")
    normalized_weights: list[int] = []
    for weight in weights:
        if isinstance(weight, bool) or not isinstance(weight, (int, float)) or int(weight) != weight or not 1 <= int(weight) <= 3:
            raise ValueError("Her referans ağırlığı 1 ile 3 arasında tam sayı olmalı.")
        normalized_weights.append(int(weight))

    face_bounds = metadata.get("faceBounds")
    if not isinstance(face_bounds, dict):
        raise ValueError("Hedef yüz sınırları eksik.")
    required = ("x", "y", "width", "height")
    if any(isinstance(face_bounds.get(key), bool) or not isinstance(face_bounds.get(key), (int, float)) for key in required):
        raise ValueError("Hedef yüz sınırları sayısal olmalı.")
    bounds = {key: float(face_bounds[key]) for key in required}
    if bounds["width"] <= 0 or bounds["height"] <= 0:
        raise ValueError("Hedef yüz sınırları pozitif genişlik ve yüksekliğe sahip olmalı.")
    target_size = metadata.get("targetSize", {"width": DEFAULT_TARGET_WIDTH, "height": DEFAULT_TARGET_HEIGHT})
    if (
        not isinstance(target_size, dict)
        or any(
            isinstance(target_size.get(key), bool) or not isinstance(target_size.get(key), int)
            for key in ("width", "height")
        )
        or not MIN_TARGET_EDGE <= target_size["width"] <= MAX_TARGET_WIDTH
        or not MIN_TARGET_EDGE <= target_size["height"] <= MAX_TARGET_HEIGHT
    ):
        raise ValueError(
            f"Hedef kırpım boyutu {MIN_TARGET_EDGE} px ile "
            f"{MAX_TARGET_WIDTH}×{MAX_TARGET_HEIGHT} px arasında tam sayı olmalı."
        )
    if (
        bounds["x"] < 0 or bounds["y"] < 0
        or bounds["x"] + bounds["width"] > target_size["width"]
        or bounds["y"] + bounds["height"] > target_size["height"]
    ):
        raise ValueError("Hedef yüz sınırları, gönderilen portre kırpımının dışında.")
    head_fit = metadata.get("headFit", {"scaleX": 1.0, "scaleY": 1.0})
    if (
        not isinstance(head_fit, dict)
        or any(
            isinstance(head_fit.get(key), bool)
            or not isinstance(head_fit.get(key), (int, float))
            or not math.isfinite(head_fit[key])
            or not HEAD_FIT_MIN <= head_fit[key] <= HEAD_FIT_MAX
            for key in ("scaleX", "scaleY")
        )
    ):
        raise ValueError(f"Kafa oranı ölçekleri {HEAD_FIT_MIN} ile {HEAD_FIT_MAX} arasında sayı olmalı.")
    variation = metadata.get("variation", 0)
    if isinstance(variation, bool) or not isinstance(variation, int) or not 0 <= variation < len(FACE_SWAP_VARIATIONS):
        raise ValueError(f"Görünüm alternatifi 0 ile {len(FACE_SWAP_VARIATIONS) - 1} arasında tam sayı olmalı.")
    jaw_warp = _validate_jaw_warp(metadata.get("jawWarp"), target_size, bounds)
    real_face = _validate_real_face(metadata.get("realFace"), target_size)
    target_landmarks = _validate_target_landmarks(metadata.get("targetLandmarks"), target_size)
    pose_distances = metadata.get("poseDistances")
    if pose_distances is not None:
        if (
            not isinstance(pose_distances, list) or len(pose_distances) != reference_count
            or any(
                value is not None and (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(value)
                    or not 0 <= value <= 10
                )
                for value in pose_distances
            )
        ):
            raise ValueError("Referans poz mesafeleri 25 adet geçerli sayı veya null içermeli.")
    exact_index = metadata.get('exactReferenceIndex')
    if exact_index is not None and (type(exact_index) is not int or not 0 <= exact_index < reference_count):
        raise ValueError('Birebir referans indeksi geçersiz.')
    # Benchmark self-test: strict leave-one-out (needs the exact reference).
    self_test = metadata.get('selfTest', False)
    if type(self_test) is not bool or (self_test and exact_index is None):
        raise ValueError('Öz-test yalnız referans bankasındaki bir hedefle ve true/false olarak istenebilir.')
    # Per-job opt-in: finalist face crops may go to NVIDIA only via Hafize.
    nvidia_judge = metadata.get('nvidiaJudge', False)
    if type(nvidia_judge) is not bool:
        raise ValueError('NVIDIA jüri onayı true/false olmalı.')
    openai_portrait = metadata.get("openaiPortrait", False)
    if type(openai_portrait) is not bool or (openai_portrait and self_test):
        raise ValueError("OpenAI portresi tek fotoğraf için açık işlem onayı gerektirir.")
    direct = metadata.get("directPortrait", False)
    if type(direct) is not bool or (direct and (self_test or nvidia_judge or target_landmarks is None)):
        raise ValueError("Doğrudan portre için seçili yüzün noktaları gereklidir; öz-test ve jüri ayrı çalışır.")
    native_scale = metadata.get("portraitNativeScale", 1.0)
    if type(native_scale) not in (int, float) or not 0 < native_scale <= 1:
        raise ValueError("Özgün portre ölçeği geçersiz.")
    neck_harmonize = metadata.get('neckHarmonize', False)
    if type(neck_harmonize) is not bool:
        raise ValueError('Boyun uyumu seçeneği true/false olmalı.')
    # R48: the target is a local FLUX redraw (browser chain "redraw-polish").
    redraw_polish = metadata.get("redrawPolish", False)
    if type(redraw_polish) is not bool or (redraw_polish and (self_test or direct)):
        raise ValueError("Yeniden çizim pekiştirmesi true/false olmalı; öz-test ve doğrudan portreyle birlikte istenemez.")
    # R85: optional shortening only for an explicitly selected local alternative.
    adaptive_recovery = metadata.get("adaptiveRecovery", False)
    if type(adaptive_recovery) is not bool:
        raise ValueError("Deneysel alternatif üretim onayı true/false olmalı.")
    adaptive_recovery = adaptive_recovery and not (self_test or direct or redraw_polish or nvidia_judge or openai_portrait)
    # How long Ultra may search. Old browsers send none: seven minutes.
    quality_depth = metadata.get('qualityDepth', ULTRA_DEFAULT_DEPTH)
    if not isinstance(quality_depth, str) or quality_depth not in ULTRA_DEPTHS:
        raise ValueError('Kalite derinliği standard, deep veya max olmalı.')
    # R114: opt-in adaptive finishing for Derin/En yüksek. Off by default; it
    # never changes what a selected depth means, only lets the R102 plateau
    # rule end the grid early with the best verified candidate kept.
    adaptive_profile = metadata.get("adaptiveProfile", False)
    if type(adaptive_profile) is not bool:
        raise ValueError("Adaptif bitirme seçeneği true/false olmalı.")
    adaptive_profile = adaptive_profile and quality_depth in ("deep", "max") and not (
        self_test or direct or redraw_polish or nvidia_judge or openai_portrait)
    # R154: the browser counts earlier runs of the same photo and settings; a
    # re-run gets new realism seeds instead of repeating the same result.
    rerun_attempt = metadata.get("rerunAttempt", 0)
    if type(rerun_attempt) is not int or not 0 <= rerun_attempt <= MAX_RERUN_ATTEMPT:
        raise ValueError("Yeniden çalıştırma sayısı 0 ile 999 arasında bir tam sayı olmalı.")
    if self_test or direct or redraw_polish:
        rerun_attempt = 0
    return {
        "rerunAttempt": rerun_attempt,
        'qualityDepth': quality_depth,
        'adaptiveRecovery': adaptive_recovery,
        "adaptiveProfile": adaptive_profile,
        'selfTest': self_test,
        'neckHarmonize': neck_harmonize,
        "redrawPolish": redraw_polish,
        'nvidiaJudge': nvidia_judge,
        "openaiPortrait": openai_portrait,
        "directPortrait": direct,
        "portraitNativeScale": native_scale,
        'exactReferenceIndex': exact_index,
        "poseDistances": pose_distances,
        "targetLandmarks": target_landmarks,
        "jawWarp": jaw_warp,
        "realFace": real_face,
        "referenceWeights": normalized_weights,
        "faceBounds": bounds,
        "variation": variation,
        "targetSize": {"width": target_size["width"], "height": target_size["height"]},
        "headFit": {"scaleX": float(head_fit["scaleX"]), "scaleY": float(head_fit["scaleY"])}
    }


def validate_reference_count(reference_count: int) -> None:
    if reference_count != MAX_REFERENCES:
        raise ValueError(f"Retake hibrit profil işlemi için tam olarak {MAX_REFERENCES} referans fotoğrafı gerekli.")


# v25: one ArcFace worker with loaded models per job (see identity_scorer).
# None (tests, RETAKE_PERSISTENT_ARCFACE=off) means a process per measurement.
IDENTITY_SCORER: "PersistentIdentityScorer | None" = None


FLUX_USEFUL_STATUSES = frozenset({"accepted", "candidate-not-selected"})


EYE_OUTCOMES = frozenset({"closed", "small", "none-in-photo", "not-specular", "present", "misaligned",
                          "restored", "matched", "corrected", "unmeasured"})


def format_eye_outcomes(value: Any) -> str:
    """R39: per-eye fine-feature outcome ("0/2" alone hid why nothing changed)."""
    if not isinstance(value, dict):
        return ""
    return ",".join(f"{eye}:{outcome}" for eye, outcome in sorted(value.items())
                    if isinstance(eye, str) and re.fullmatch(r"[a-z_]{1,16}", eye) and outcome in EYE_OUTCOMES)


FLUX_IDLE_STATUSES = ("worker-error", "not-attempted", "not-configured", "budget-stopped", "redraw-polish")


def format_grain_detail(report: Any, seen: Any) -> str:
    """R49: fixed-format grain finish evidence: wanted face/surround noise
    ratio, the skin gain used, and the best measured grain-score change."""
    parts = []
    if isinstance(report, dict):
        for key in ("want", "skin"):
            value = report.get(key)
            if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and 0 < value < 10:
                parts.append(f"{key}={value:.2f}")
    values = [float(v) for v in (seen or []) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)]
    if values:
        parts.append(f"best={max(values):+.1f}")
    return ";".join(parts)


def without_managed_flux(editors: Any) -> dict[str, int]:
    """R48: the configured editors minus the managed local FLUX worker."""
    if not isinstance(editors, dict):
        return {}
    return {model: port for model, port in editors.items() if not (model == MANAGED_FLUX and port == 0)}


def redraw_flux_skipped(editors: Any) -> bool:
    """R48: True when a redraw-polish job would otherwise launch the local FLUX."""
    return isinstance(editors, dict) and len(without_managed_flux(editors)) != len(editors)


def withheld_flux_status(available: bool, withheld: bool, budget_spent: bool) -> str:
    """Initial FLUX status of one candidate before any edit is tried (R40)."""
    if available:
        return "not-attempted"
    if withheld:
        return "budget-stopped" if budget_spent else "not-attempted"
    return "not-configured"


def final_flux_status(outcome: str, flux_job: dict) -> str:
    """Job-level FLUX status: never "not-configured" for a FLUX that ran."""
    status = "worker-error" if flux_job.get("failure") and outcome != "accepted" else outcome
    if status in ("not-configured", "not-attempted"):
        if flux_job.get("stop") == "no-gain":
            return "budget-stopped"
        if int(flux_job.get("edits", 0) or 0) > 0:
            return "finalist-not-selected"
    return status


def note_flux_outcome(flux_job: dict | None, status: str) -> None:
    """R38: count FLUX edits that passed the gates; worker errors are the
    retry mechanism's business, not evidence about usefulness."""
    if not isinstance(flux_job, dict) or status in FLUX_IDLE_STATUSES:
        return
    flux_job["edits"] = int(flux_job.get("edits", 0)) + 1
    if status in FLUX_USEFUL_STATUSES:
        flux_job["useful"] = int(flux_job.get("useful", 0)) + 1
        flux_job["fruitless"] = 0
    else:
        flux_job["fruitless"] = int(flux_job.get("fruitless", 0)) + 1


def note_flux_time(flux_job: dict | None, launched: bool, started: float) -> None:
    """R34: FLUX wall time per job (it was invisible in the Ultra timing)."""
    if launched and isinstance(flux_job, dict):
        flux_job["launches"] = int(flux_job.get("launches", 0)) + 1
        flux_job["seconds"] = float(flux_job.get("seconds", 0.0)) + max(0.0, time.monotonic() - started)


def step_budget_summary(history: Any) -> dict[str, Any]:
    """R38: adaptive step budget state for /health (counts only)."""
    try:
        return history.summary() if history is not None else {"enabled": False, "banks": 0, "probing": 0}
    except Exception:
        return {"enabled": False, "banks": 0, "probing": 0}


def auto_update_summary() -> dict[str, Any]:
    """R34: verified auto-update state for /health (no paths, tokens or logs)."""
    try:
        return auto_update_public(read_auto_update_state(auto_update_state_path()))
    except Exception:
        return {"enabled": False, "last_result": "", "checked_at": None, "installed": "", "rolled_back": 0}


def release_identity_scorer() -> None:
    """Free the persistent scorer's GPU memory (job end, before diffusion)."""
    scorer = IDENTITY_SCORER
    if scorer is not None:
        try:
            scorer.close()
        except Exception as error:
            print(f"[ArcFace] Kalıcı ölçüm sunucusu kapatılamadı: {error}", flush=True)


def score_identity(
    facefusion_dir: Path,
    centroid: list[float] | None,
    probe_paths: list[Path]
) -> list[float | None]:
    """ArcFace similarity of each probe image to the reference identity.

    Scoring is informative only: any failure returns Nones instead of failing
    the swap the user is waiting for.
    """
    empty: list[float | None] = [None] * len(probe_paths)
    worker_path = Path(__file__).with_name("facefusion_identity_worker.py")
    if not centroid or not worker_path.is_file():
        return empty
    scorer = IDENTITY_SCORER
    if scorer is not None and probe_paths and Path(scorer.facefusion_dir) == Path(facefusion_dir):
        values = scorer.score(centroid, probe_paths)
        if values is not None:
            return values
        # Any persistent-path problem: measure this once the original way.
    centroid_file = probe_paths[0].with_name("retake-identity-centroid.json")
    centroid_file.write_text(json.dumps(centroid), encoding="utf-8")
    command = [
        sys.executable, str(worker_path),
        "--facefusion-dir", str(facefusion_dir),
        "--centroid-file", str(centroid_file),
        "--probe-paths", *[str(path) for path in probe_paths]
    ]
    try:
        completed = subprocess.run(
            command, cwd=str(facefusion_dir), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=600, check=False, **subprocess_options()
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        print(f"[ArcFace] Benzerlik ölçülemedi: {error}", flush=True)
        return empty
    marker = "RETAKE_IDENTITY_REPORT="
    lines = [line[len(marker):] for line in completed.stdout.splitlines() if line.startswith(marker)]
    try:
        report = json.loads(lines[-1]) if lines else {}
    except json.JSONDecodeError:
        report = {}
    values = report.get("similarities") if report.get("ok") else None
    if not isinstance(values, list) or len(values) != len(probe_paths):
        print("[ArcFace] Benzerlik ölçülemedi: " + tail(completed.stderr + "\n" + completed.stdout, 600), flush=True)
        return empty
    return [float(value) if type(value) in (int, float) and math.isfinite(value) and -1 <= value <= 1 else None for value in values]


def verify_reference_identity(facefusion_dir: Path, reference_paths: list[Path]) -> dict[str, object]:
    worker_path = Path(__file__).with_name("facefusion_identity_worker.py")
    if not worker_path.is_file():
        raise IdentityVerificationError("ArcFace doğrulama worker dosyası bulunamadı.")
    command = [
        sys.executable, str(worker_path),
        "--facefusion-dir", str(facefusion_dir),
        "--reference-paths", *[str(path) for path in reference_paths]
    ]
    print(
        f"ArcFace ön kontrolü başlıyor: {len(reference_paths)} referans; "
        "yüz algılama ve ArcFace ONNX ağırlıkları kontrol edilecek.",
        flush=True
    )
    try:
        completed = subprocess.run(
            command, cwd=str(facefusion_dir), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=None, check=False, **subprocess_options()
        )
    except subprocess.TimeoutExpired as error:
        def decode_output(value: object) -> str:
            if isinstance(value, bytes):
                return value.decode("utf-8", errors="replace")
            return str(value or "")

        detail = tail(
            decode_output(error.stdout) + "\n" + decode_output(error.stderr)
        )
        raise IdentityVerificationError(
            "ArcFace referans ön kontrolü tamamlanamadı. " + detail
        ) from error

    marker = "RETAKE_IDENTITY_REPORT="
    report_lines = [
        line[len(marker):]
        for line in completed.stdout.splitlines()
        if line.startswith(marker)
    ]
    if not report_lines:
        detail = tail(completed.stderr + "\n" + completed.stdout)
        raise IdentityVerificationError(
            f"ArcFace worker rapor üretemedi (çıkış kodu {completed.returncode}). {detail}"
        )
    try:
        report = json.loads(report_lines[-1])
    except json.JSONDecodeError as error:
        raise IdentityVerificationError("ArcFace doğrulama raporu geçerli JSON değil.") from error

    if completed.returncode != 0 or not report.get("ok"):
        detail = str(report.get("error") or "ArcFace worker başarısız sonuç döndürdü.")
        logs = tail(completed.stderr + "\n" + completed.stdout)
        raise IdentityVerificationError(
            f"{detail} (worker çıkış kodu {completed.returncode}). {logs}"
        )
    if report.get("hard_conflict"):
        raise IdentityConflictError(
            "ArcFace, 25 referans arasında ortak bir kimlik profili bulamadı "
            f"(medyan cosine benzerliği: {report.get('median_similarity')}). "
            "Farklı kişiye ait veya ağır bozulmuş fotoğrafları kontrol edip tekrar deneyin."
        )
    return report


def parse_multipart(
    content_type: str,
    body: bytes
) -> tuple[bytes, list[bytes], str, list[str], bytes, str, dict[str, Any]]:
    headers = (
        f"Content-Type: {content_type}\r\n"
        "MIME-Version: 1.0\r\n\r\n"
    ).encode("utf-8")
    message = BytesParser(policy=policy.default).parsebytes(headers + body)
    if not message.is_multipart():
        raise ValueError("İstek multipart/form-data biçiminde olmalı.")

    target_files: list[tuple[str, bytes]] = []
    reference_files: list[tuple[str, bytes]] = []
    appearance_files: list[tuple[str, bytes]] = []
    real_reference_files: list[tuple[str, bytes]] = []
    metadata_value: Any = None

    for part in message.iter_parts():
        if part.get_content_disposition() != "form-data":
            continue
        field_name = part.get_param("name", header="content-disposition")
        payload = part.get_payload(decode=True) or b""
        if field_name == "metadata":
            try:
                metadata_value = json.loads(payload.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                raise ValueError("Profil metadata JSON olarak okunamadı.") from error
            continue
        if field_name not in {"target", "reference", "appearance_profile", "real_reference"}:
            continue

        extension = image_extension(part.get_content_type(), payload)
        if not payload or len(payload) > MAX_FILE_BYTES:
            raise ValueError("Her görsel boş olmamalı ve 25 MB sınırını aşmamalı.")
        item = (extension, payload)
        if field_name == "real_reference":
            real_reference_files.append(item)
        elif field_name == "target":
            target_files.append(item)
        elif field_name == "reference":
            reference_files.append(item)
        else:
            appearance_files.append(item)

    if len(target_files) != 1:
        raise ValueError("Tam olarak bir hedef fotoğraf gönderilmelidir.")
    if len(appearance_files) != 1:
        raise ValueError("25 referanstan üretilen tek bir görünüm profili gönderilmelidir.")
    validate_reference_count(len(reference_files))

    metadata = _validate_metadata(metadata_value, len(reference_files))
    if len(real_reference_files) > MAX_REAL_FACE_CANDIDATES:
        raise ValueError(f"En fazla {MAX_REAL_FACE_CANDIDATES} gerçek fotoğraf adayı gönderilebilir.")
    real_face = metadata.get("realFace")
    if real_face and len(real_reference_files) < len(real_face["references"]):
        raise ValueError("Gerçek fotoğraf yüz ağı gönderildi ama fotoğrafı eksik.")
    if real_face and len(real_reference_files) != len(real_face["references"]):
        raise ValueError("Gerçek fotoğraf sayısı ile yüz ağı sayısı eşleşmiyor.")
    # Kept with the metadata so the parsed tuple keeps its shape.
    metadata["realReferenceBytes"] = [payload for _, payload in real_reference_files] if real_face else None
    return (
        target_files[0][1],
        [payload for _, payload in reference_files],
        target_files[0][0],
        [ext for ext, _ in reference_files],
        appearance_files[0][1],
        appearance_files[0][0],
        metadata
    )


def parse_generative_multipart(content_type: str, body: bytes) -> dict[str, Any]:
    """R41 /api/generate: the scene photo, the 25 reference crops (identity
    verifier) and 2-8 full reference photos (identity source for the model)."""
    headers = (f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n").encode("utf-8")
    message = BytesParser(policy=policy.default).parsebytes(headers + body)
    if not message.is_multipart():
        raise ValueError("İstek multipart/form-data biçiminde olmalı.")
    targets: list[bytes] = []
    references: list[bytes] = []
    sources: list[bytes] = []
    metadata: Any = None
    for part in message.iter_parts():
        if part.get_content_disposition() != "form-data":
            continue
        name = part.get_param("name", header="content-disposition")
        payload = part.get_payload(decode=True) or b""
        if name == "metadata":
            try:
                metadata = json.loads(payload.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                raise ValueError("Üretim metadata JSON olarak okunamadı.") from error
            continue
        if name not in {"target", "reference", "generative_reference"}:
            continue
        image_extension(part.get_content_type(), payload)
        if not payload or len(payload) > MAX_FILE_BYTES:
            raise ValueError("Her görsel boş olmamalı ve 25 MB sınırını aşmamalı.")
        {"target": targets, "reference": references, "generative_reference": sources}[name].append(payload)
    if len(targets) != 1:
        raise ValueError("Tam olarak bir sahne fotoğrafı gönderilmelidir.")
    validate_reference_count(len(references))
    if not generative.MIN_REFERENCES <= len(sources) <= generative.MAX_REFERENCES:
        raise ValueError(f"{generative.MIN_REFERENCES}–{generative.MAX_REFERENCES} tam referans fotoğrafı gerekli.")
    if not isinstance(metadata, dict):
        raise ValueError("Üretim metadata alanı eksik.")
    if metadata.get("consent") is not True:
        raise ValueError("Fotoğrafların sağlayıcıya gönderilmesi için bu işe özel onay gerekli.")
    provider = metadata.get("provider")
    if provider not in generative.PROVIDERS:
        raise ValueError("Üretim sağlayıcısı geçersiz.")
    candidates = metadata.get("candidates", generative.DEFAULT_CANDIDATES)
    if type(candidates) is not int or not 1 <= candidates <= generative.MAX_CANDIDATES:
        raise ValueError(f"Aday sayısı 1–{generative.MAX_CANDIDATES} olmalı.")
    size = metadata.get("imageSize", generative.DEFAULT_IMAGE_SIZE)
    if size not in generative.IMAGE_SIZES:
        raise ValueError("Görsel boyutu geçersiz.")
    instruction = metadata.get("instruction", "")
    if not isinstance(instruction, str) or len(instruction) > 2 * generative.MAX_INSTRUCTION:
        raise ValueError("Ek istek metni geçersiz.")
    calibration_variant = metadata.get("calibrationVariant")
    if calibration_variant is not None:
        try:
            from .calibration_lab import valid_variant
        except ImportError:
            from calibration_lab import valid_variant
        if provider != "local" or not valid_variant(calibration_variant):
            raise ValueError("Yerel kalibrasyon varyantı geçersiz.")
    eyewear_remove = metadata.get("eyewearRemove", False)
    if type(eyewear_remove) is not bool or (eyewear_remove and provider != "local"):
        raise ValueError("Gözlük onarımı tercihi yalnızca yerel sağlayıcıda true/false olabilir.")
    # R128: the photo's measured mouth state (browser mesh); anything else is unknown.
    mouth_state = metadata.get("mouthState")
    if mouth_state not in ("open", "closed") or provider != "local":
        mouth_state = "unknown"
    # R50: the how-many-th redraw of this photo (new seeds each time).
    attempt = metadata.get("attempt", 0)
    if type(attempt) is not int or not 0 <= attempt <= 999:
        raise ValueError("Deneme sırası 0–999 arasında tam sayı olmalı.")

    def number(value: Any, minimum: float) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < minimum:
            raise ValueError("Yüz konumu veya fotoğraf boyutu geçersiz.")
        return float(value)
    size_info = metadata.get("targetSize")
    bounds = metadata.get("faceBounds")
    if not isinstance(size_info, dict) or not isinstance(bounds, dict):
        raise ValueError("Yüz konumu veya fotoğraf boyutu eksik.")
    target_size = {"width": number(size_info.get("width"), 64), "height": number(size_info.get("height"), 64)}
    face = {key: number(bounds.get(key), 0 if key in ("x", "y") else 4) for key in ("x", "y", "width", "height")}
    if face["x"] + face["width"] > target_size["width"] + 1 or face["y"] + face["height"] > target_size["height"] + 1:
        raise ValueError("Yüz konumu fotoğrafın dışında.")
    return {"target": targets[0], "references": references, "generative_references": sources,
            "provider": provider, "candidates": candidates, "imageSize": size,
            "instruction": generative.clean_instruction(instruction), "faceBounds": face, "targetSize": target_size,
            "attempt": attempt, "eyewearRemove": eyewear_remove, "calibrationVariant": calibration_variant,
            "mouthState": mouth_state,
            # R62: other people's faces (browser detections); invalid entries are dropped, never raised.
            "protectFaces": generative.clean_face_boxes(metadata.get("protectFaces"), target_size["width"],
                                                        target_size["height"]),
            # R115: test catalog scenario, only for a local FLUX redraw (a cloud
            # provider's request is never kept, so a replay never sends photos out).
            "benchmarkCase": (benchmark_case(metadata.get("benchmarkCase"))
                              if provider == "local" and calibration_variant is None else None)}


def tail(text: str, limit: int = 4500) -> str:
    value = (text or "").strip()
    return value[-limit:] if value else "FaceFusion ayrıntılı hata kaydı üretmedi."


def supported_facefusion_weight(value: float) -> float:
    """Normalize to FaceFusion's exact 0.05 CLI steps and share cache key."""
    try:
        amount = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError("FaceFusion ağırlığı sayı olmalı.") from error
    if not math.isfinite(amount) or not 0.0 <= amount <= 1.0:
        raise ValueError("FaceFusion ağırlığı 0 ile 1 arasında olmalı.")
    steps = min(20, max(0, int(math.floor(amount * 20.0 + 0.5))))
    return steps / 20.0


def run_facefusion(
    facefusion_dir: Path,
    target_path: Path,
    source_paths: list[Path],
    output_path: Path,
    model: str,
    pixel_boost: str,
    face_swapper_weight: float = 1.0
) -> tuple[bool, str]:
    face_swapper_weight = supported_facefusion_weight(face_swapper_weight)
    command = [
        sys.executable,
        str(facefusion_dir / "facefusion.py"),
        "headless-run",
        "--source-paths", *[str(path) for path in source_paths],
        "--target-path", str(target_path),
        "--output-path", str(output_path),
        "--processors", "face_swapper",
        "--face-swapper-model", model,
        "--face-swapper-pixel-boost", pixel_boost,
        "--face-swapper-weight", f"{face_swapper_weight:.2f}",
        "--face-selector-mode", "one",
        *face_mask_cli_arguments(),
        "--execution-providers", "cuda",
        "--execution-device-ids", "0",
        "--output-image-quality", "100",
        "--log-level", "info"
    ]
    memory_checkpoint("facefusion")  # R104: shadow unless RETAKE_MEMORY_GUARD=1
    completed = subprocess.run(
        command,
        cwd=str(facefusion_dir),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        # Face rendering may legitimately take longer than 15 minutes.
        # Do not terminate it solely because of elapsed time.
        timeout=None,
        check=False, **subprocess_options()
    )
    if completed.returncode == 0 and output_path.is_file() and output_path.stat().st_size > 0:
        return True, completed.stdout[-1500:]
    return False, tail(completed.stderr + "\n" + completed.stdout)


def run_with_memory_fallback(
    facefusion_dir: Path,
    target_path: Path,
    source_paths: list[Path],
    output_path: Path,
    model: str,
    preferred_pixel_boost: str,
    face_swapper_weight: float = 1.0
) -> str:
    attempts = (preferred_pixel_boost, *PIXEL_BOOST_FALLBACKS.get(preferred_pixel_boost, ()))
    last_detail = ""
    released_scorer = False
    index = 0
    while index < len(attempts):
        pixel_boost = attempts[index]
        try:
            ok, detail = run_facefusion(
                facefusion_dir, target_path, source_paths, output_path, model, pixel_boost,
                face_swapper_weight
            )
        except subprocess.TimeoutExpired as error:
            detail = tail(str(error))
            ok = False
        if ok:
            return pixel_boost

        last_detail = detail
        lower_detail = detail.lower()
        is_memory_error = any(marker in lower_detail for marker in (
            "out of memory", "cuda error: out of memory", "failed to allocate",
            "cudnn_status_alloc_failed", "cublas_status_alloc_failed"
        ))
        scorer = IDENTITY_SCORER
        if is_memory_error and not released_scorer and scorer is not None and scorer.describe().get("running"):
            # Free the ArcFace server's GPU memory before giving up quality.
            released_scorer = True
            release_identity_scorer()
            print(f"{model}: {pixel_boost} bellek hatası; ArcFace sunucusu kapatılıp aynı ayarla yeniden deneniyor.", flush=True)
            continue
        has_fallback = index + 1 < len(attempts)
        if not is_memory_error or not has_fallback:
            raise RuntimeError(f"{model} işlemi başarısız ({pixel_boost}). {detail}")
        next_boost = attempts[index + 1]
        print(f"{model}: {pixel_boost} bellek hatası; {next_boost} ayarına düşülüyor.", flush=True)
        index += 1

    raise RuntimeError(f"{model} işlemi tamamlanamadı. {last_detail}")


def run_face_enhancer(
    facefusion_dir: Path,
    target_path: Path,
    source_paths: list[Path],
    output_path: Path
) -> None:
    command = [
        sys.executable, str(facefusion_dir / "facefusion.py"), "headless-run",
        "--source-paths", *[str(path) for path in source_paths],
        "--target-path", str(target_path),
        "--output-path", str(output_path),
        "--processors", "face_enhancer",
        "--face-enhancer-model", FACE_ENHANCER_MODEL,
        "--face-enhancer-blend", str(FACE_ENHANCER_INTERNAL_BLEND),
        "--face-enhancer-weight", str(FACE_ENHANCER_WEIGHT),
        "--face-selector-mode", "one",
        *face_mask_cli_arguments(),
        "--execution-providers", "cuda",
        "--execution-device-ids", "0",
        "--output-image-quality", "100",
        "--log-level", "info"
    ]
    memory_checkpoint("enhancer")
    completed = subprocess.run(
        command, cwd=str(facefusion_dir), capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=None, check=False, **subprocess_options()
    )
    if completed.returncode != 0 or not output_path.is_file() or output_path.stat().st_size <= 0:
        raise RuntimeError(
            "GFPGAN isteğe bağlı yüz iyileştirme aşaması başarısız. "
            + tail(completed.stderr + "\n" + completed.stdout)
        )


def blend_enhanced_hybrid_output(hybrid_path: Path, enhanced_path: Path, output_path: Path) -> None:
    try:
        import cv2
        import numpy as np
    except Exception as error:
        raise RuntimeError(f"GFPGAN harmanlaması için OpenCV/NumPy yüklenemedi: {error}") from error
    hybrid = cv2.imread(str(hybrid_path), cv2.IMREAD_UNCHANGED)
    enhanced = cv2.imread(str(enhanced_path), cv2.IMREAD_COLOR)
    if hybrid is None or enhanced is None or hybrid.ndim != 3 or hybrid.shape[2] != 4:
        raise RuntimeError("GFPGAN çıktısı ve alfa maskeli hibrit görüntü okunamadı.")
    enhanced = crop_to_size(enhanced, {"width": hybrid.shape[1], "height": hybrid.shape[0]})
    if hybrid.shape[:2] != enhanced.shape[:2]:
        raise RuntimeError("GFPGAN ve hibrit yüz çıktı boyutları eşleşmiyor.")
    blend = FACE_ENHANCER_BLEND / 100.0
    mixed = (
        hybrid[:, :, :3].astype(np.float32) * (1.0 - blend)
        + enhanced.astype(np.float32) * blend
    )
    hybrid[:, :, :3] = np.clip(np.rint(mixed), 0, 255).astype(np.uint8)
    # Retain the exact pre-existing semantic/change matte.
    if not cv2.imwrite(str(output_path), hybrid):
        raise RuntimeError("GFPGAN sonrası alfa maskeli hibrit sonuç yazılamadı.")


def pad_image_to_even(path: Path) -> tuple[int, int]:
    """FaceFusion rounds every output to even width/height (vision.normalize_resolution),
    rescaling odd-sized targets by a pixel. Pad odd targets by one replicated
    edge pixel instead, so outputs line up 1:1 with the target, and return the
    original size to crop back to."""
    import cv2

    image = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if image is None:
        raise RuntimeError("Hedef kırpım okunamadı.")
    height, width = image.shape[:2]
    pad_right, pad_bottom = width % 2, height % 2
    if pad_right or pad_bottom:
        padded = cv2.copyMakeBorder(image, 0, pad_bottom, 0, pad_right, cv2.BORDER_REPLICATE)
        if not cv2.imwrite(str(path), padded):
            raise RuntimeError("Hedef kırpım çift boyuta tamamlanamadı.")
    return width, height


def crop_to_size(image, size: dict[str, int] | None):
    """Undo pad_image_to_even: trim at most one padded row/column."""
    if size is None or image is None:
        return image
    height, width = image.shape[:2]
    if 0 <= width - size["width"] <= 1 and 0 <= height - size["height"] <= 1:
        return image[: size["height"], : size["width"]]
    return image


def reshape_jawline(path: Path, jaw_warp: dict[str, Any], face_width: float, scale: float) -> None:
    """Move the jaw/chin contour towards the reference person's (see retake_compositing.warp_jawline)."""
    import cv2
    try:
        from .retake_compositing import warp_jawline
    except ImportError:
        from retake_compositing import warp_jawline
    image = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if image is None or image.ndim != 3 or image.shape[2] != 4:
        raise RuntimeError("Çene hattı düzeltmesi için alfa maskeli PNG okunamadı.")
    color, alpha = warp_jawline(
        image[:, :, :3].copy(), image[:, :, 3].copy(),
        jaw_warp["controls"], jaw_warp["anchors"], face_width, scale
    )
    if not cv2.imwrite(str(path), cv2.merge((*cv2.split(color), alpha))):
        raise RuntimeError("Çene hattı düzeltmesi uygulanmış PNG yazılamadı.")


def fit_head_to_face(
    input_path: Path,
    output_path: Path,
    face_bounds: dict[str, float],
    scale_x: float,
    scale_y: float
) -> None:
    """Smoothly lengthen/shorten/widen/narrow the head around the new face."""
    try:
        import cv2
        try:
            from .retake_compositing import fit_head_geometry
        except ImportError:
            from retake_compositing import fit_head_geometry
    except Exception as error:
        raise RuntimeError(f"Kafa oranı düzeltmesi için OpenCV/NumPy yüklenemedi: {error}") from error

    image = cv2.imread(str(input_path), cv2.IMREAD_UNCHANGED)
    if image is None or image.ndim != 3 or image.shape[2] != 4:
        raise RuntimeError("Kafa oranı düzeltmesi için alfa maskeli hibrit PNG okunamadı.")
    color, alpha = fit_head_geometry(
        image[:, :, :3].copy(), image[:, :, 3].copy(), face_bounds, scale_x, scale_y
    )
    adjusted = cv2.merge((*cv2.split(color), alpha))
    if not cv2.imwrite(str(output_path), adjusted):
        raise RuntimeError("Kafa oranı düzeltmesi uygulanmış PNG yazılamadı.")


def person_beard(profile_path: Path, target_landmarks: list[list[float]] | None) -> dict[str, Any] | None:
    """The person's beard/stubble tone relation from the 25-photo profile, if usable."""
    if not target_landmarks:
        return None
    try:
        import cv2
        try:
            from .retake_appearance import profile_beard_offset
        except ImportError:
            from retake_appearance import profile_beard_offset
        profile = cv2.imread(str(profile_path), cv2.IMREAD_COLOR)
        if profile is None:
            return None
        offset = profile_beard_offset(profile)
    except Exception as error:  # informative only
        print(f"Sakal profili ölçülemedi: {error}", flush=True)
        return None
    print(f"Kişinin sakal/yanak ton farkı (Lab): {', '.join(f'{v:.1f}' for v in offset)}.", flush=True)
    return {"points": target_landmarks, "offset": offset.tolist()}


def _face_box(bounds: dict[str, float]) -> tuple[float, float, float, float]:
    return (float(bounds["x"]), float(bounds["y"]), float(bounds["width"]), float(bounds["height"]))


def photo_naturalness_score(composite, target, face_bounds: dict[str, float]) -> float | None:
    """0..100 photographic naturalness of a composite (tools/photo_naturalness.py).

    Measured where the edit really changed the photo (near the face), not on
    the matte: a wide matte would put the border check on untouched pixels.
    """
    try:
        try:
            from .photo_naturalness import naturalness
        except ImportError:
            from photo_naturalness import naturalness
        return naturalness(composite, target, region=_face_box(face_bounds))["score"]
    except Exception as error:  # informative only
        print(f"Gerçeklik ölçümü atlandı: {error}", flush=True)
        return None


# A reshaped (head/jaw geometry) twin is preferred unless it clearly costs
# likeness or realism: the user wants the person's face shape, not only
# their features on the photo's own face outline.
SHAPE_TWIN_IDENTITY_SLACK = 0.004
SHAPE_TWIN_NATURALNESS_SLACK = 2.0


def has_face_geometry(jaw_warp, jaw_scale: float) -> bool:
    return bool(jaw_warp and jaw_warp.get("controls") and jaw_scale > 0)


def prefer_shape_twin(score: float | None, twin_score: float | None,
                      naturalness: float | None, twin_naturalness: float | None) -> bool:
    if score is None or twin_score is None or twin_score < score - SHAPE_TWIN_IDENTITY_SLACK:
        return False
    if naturalness is not None and twin_naturalness is not None:
        return twin_naturalness >= naturalness - SHAPE_TWIN_NATURALNESS_SLACK
    return twin_score >= score


def naturalness_keeps(candidate: float | None, current: float | None, slack: float = 1.5) -> bool:
    """A candidate does not look more edited than the current one (unknown: no)."""
    if candidate is None or current is None:
        return False
    return candidate >= current - slack


def final_naturalness(target_path: Path, final_path: Path, face_bounds: dict[str, float]) -> dict[str, Any]:
    """Measure the exact visible preblended RGB, not a second alpha blend."""
    try:
        try:
            from .photo_naturalness import naturalness
            from .ultra_quality import read_delivered_pair
        except ImportError:
            from photo_naturalness import naturalness
            from ultra_quality import read_delivered_pair
        target, color = read_delivered_pair(target_path, final_path)
        if target is None or color is None or target.shape != color.shape:
            return {"score": None, "checks": {}}
        return naturalness(color, target, region=_face_box(face_bounds))
    except Exception as error:
        print(f"Gerçeklik ölçümü atlandı: {error}", flush=True)
        return {"score": None, "checks": {}}


def choose_composite(
    facefusion_dir: Path,
    centroid: list[float] | None,
    blends: list[tuple],
    labels: list[str] | None = None,
    measure=None
) -> Path:
    """The blend closest to the person among those that look like a photograph.

    `blends` is (path, border step[, naturalness 0..100]) with the most
    seamless one first; it is the fallback when nothing can be measured.
    Two guards come before identity: an invisible border, and a photographic
    naturalness within NATURALNESS_TOLERANCE of the most natural blend, so a
    blend never wins on ArcFace while clearly looking pasted.
    """
    if len(blends) == 1 or not centroid:
        return blends[0][0]
    naturalness = {item[0]: (item[2] if len(item) > 2 else None) for item in blends}
    blends = [(item[0], item[1]) for item in blends]
    limit = max(BORDER_STEP_FLOOR, BORDER_STEP_RATIO * min(border for _, border in blends))
    names = {path: (labels[index] if labels and index < len(labels) else str(index + 1))
             for index, (path, _) in enumerate(blends)}
    allowed = [(path, border) for path, border in blends if border <= limit]
    measured = [naturalness[path] for path, _ in allowed if isinstance(naturalness[path], (int, float))]
    if measured:
        floor = max(measured) - NATURALNESS_TOLERANCE
        natural = [(path, border) for path, border in allowed
                   if not isinstance(naturalness[path], (int, float)) or naturalness[path] >= floor]
        if natural:
            allowed = natural
    probes = [path for path, _ in allowed]
    scores = measure(probes) if measure is not None else score_identity(facefusion_dir, centroid, probes)
    scored = [(value, path, border) for (path, border), value in zip(allowed, scores) if value is not None]
    if not scored:
        return blends[0][0]
    value, path, border = max(scored, key=lambda item: item[0])
    # The global ArcFace embedding can barely notice beard and chin texture.
    # When a verified, seamless reference lower-face candidate is within
    # 0.002 cosine of the best globally-scored option, prefer genuine
    # reference details instead of a synthetic smoothed beard. Full-face
    # transplants do NOT receive this preference.
    matched_lower = [
        item for item in scored
        if names[item[1]].find("referans alt yüz") >= 0
        and item[0] >= value - 0.002
    ]
    # User-requested complete reconstruction: a true reference image may
    # win only after the same border threshold and within a strict ArcFace
    # near-tie. Full-face isn't forced on incompatible pose/light/expression.
    matched_full = [
        item for item in scored
        if "tam referans yüzü" in names[item[1]]
        and item[0] >= max(score for score, _, _ in scored) - 0.002
    ]
    if matched_full:
        value, path, border = max(matched_full, key=lambda item: item[0])
    elif matched_lower:
        value, path, border = max(matched_lower, key=lambda item: item[0])
    listed = ", ".join(
        f"{names[item[0]]}: {'—' if score is None else f'{score:.3f}'} (kenar {item[1]:.2f}"
        + (f", gerçeklik {naturalness[item[0]]:.0f}" if isinstance(naturalness[item[0]], (int, float)) else "")
        + ")"
        for item, score in zip(allowed, scores)
    )
    print(f"Kimlik öncelikli birleştirme: {listed}; seçilen benzerlik {value:.3f}.", flush=True)
    return path


REALISM_WORKER_TIMEOUT_SECONDS = 15 * 60


def realism_checkpoint(output_dir, provenance=None):
    checkpoint = output_dir / "checkpoint.json"
    try:
        if not checkpoint.is_file() or checkpoint.stat().st_size > 64 * 1024:
            return []
        report = json.loads(checkpoint.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(report, dict) or report.get("ok") is not True:
        return []
    return validated_realism_outputs(report, output_dir, provenance)


def realism_input_key(probe, bounds, centroid, landmarks):
    """Identity of the exact realism input (pixels + geometry + identity)."""
    import hashlib

    context = json.dumps([bounds, centroid, landmarks], separators=(",", ":")).encode("utf-8")
    return (hashlib.sha256(probe.read_bytes()).digest(), hashlib.sha256(context).digest())


def realism_input_digest(probe, bounds, centroid, landmarks):
    """Short, non-reversible label of realism_input_key for Ultra headers."""
    import hashlib

    pixels, context = realism_input_key(probe, bounds, centroid, landmarks)
    return hashlib.sha256(pixels + context).hexdigest()[:16]


def reserve_realism_input(state, probe, bounds, centroid, landmarks, seed):
    """Allow independent seeds on identical inputs while bounding repeated work."""
    key = realism_input_key(probe, bounds, centroid, landmarks)
    seeds = state["seeds"].setdefault(key, set())
    effective_seed = REALISM_SEED_BASE if seed is None else seed
    if effective_seed in seeds or len(seeds) >= 2:
        state["duplicate_skips"] += 1
        return False
    seeds.add(effective_seed)
    return True


# R118: persistent realism workers still open (normally none outside a job).
REALISM_SERVICES: set = set()
REALISM_SERVICES_LOCK = threading.Lock()


def close_all_realism_services() -> int:
    with REALISM_SERVICES_LOCK:
        services = list(REALISM_SERVICES)
        REALISM_SERVICES.clear()
    for service in services:
        try:
            service.close()
        except Exception:
            pass
    return len(services)


def realism_service_for(job_state: dict | None, realism: dict[str, Any], worker: Path):
    """R118: the job's persistent realism worker, started lazily on the first
    finalist when RETAKE_PERSISTENT_REALISM=1; None otherwise (one-shot path)."""
    if not isinstance(job_state, dict) or not job_state.get("persistent"):
        return None
    service = job_state.get("service")
    if service is None:
        try:
            service = PersistentRealismWorker(realism["python"], worker, realism["models"],
                                              call_timeout=REALISM_WORKER_TIMEOUT_SECONDS,
                                              popen_options=subprocess_options())
        except Exception:
            job_state["persistent"] = False
            return None
        job_state["service"] = service
        with REALISM_SERVICES_LOCK:
            REALISM_SERVICES.add(service)
    return service


def close_realism_service(job_state: dict | None) -> str:
    """Close the job's persistent worker; returns its header value ("off" if none)."""
    service = job_state.get("service") if isinstance(job_state, dict) else None
    if service is None:
        return "off"
    with REALISM_SERVICES_LOCK:
        REALISM_SERVICES.discard(service)
    try:
        service.close()
    except Exception:
        pass
    try:
        return service.header()
    except Exception:
        return "on"


def run_realism(
    realism: dict[str, Any],
    final_output: Path,
    target_path: Path,
    face_bounds: dict[str, float],
    centroid: list[float],
    temp_dir: Path,
    landmarks: list[list[float]] | None = None,
    seed_base: int | None = None,
    job_state: dict | None = None,
    provenance: dict | None = None
) -> list[Path]:
    """Render photographic versions of the face in the realism environment.

    Informative only: any failure returns [] and the FaceFusion result stays.
    R52: when ``provenance`` is a dict it receives path -> "personal" /
    "generic" for every validated output, as the worker reported it.
    """
    worker = Path(__file__).with_name("retake_realism_worker.py")
    identity_file = temp_dir / "retake-realism-identity.json"
    identity_file.write_text(json.dumps(centroid), encoding="utf-8")
    command = [
        str(realism["python"]), str(worker),
        "--models-dir", str(realism["models"]),
        "--swapped", str(final_output),
        "--target", str(target_path),
        "--bounds", json.dumps(face_bounds),
        "--identity-file", str(identity_file),
        "--out-dir", str(temp_dir / "realism"),
    ]
    if landmarks:
        landmarks_file = temp_dir / "retake-realism-landmarks.json"
        landmarks_file.write_text(json.dumps(landmarks), encoding="utf-8")
        command += ["--landmarks", str(landmarks_file)]
    if isinstance(seed_base, int) and not isinstance(seed_base, bool) and seed_base != REALISM_SEED_BASE:
        # Another finalist: different diffusion seeds, same plans and gates.
        command += ["--seed-base", str(seed_base)]
    output_dir = temp_dir / "realism"
    # Diffusion needs the GPU memory the ArcFace server holds.
    release_identity_scorer()
    memory_checkpoint("realism")
    completed = None
    # R118 (opt-in): the job's persistent worker keeps the model loaded between
    # finalists. Same plans, seeds and gates; any problem falls back below.
    service = realism_service_for(job_state, realism, worker)
    try:
        if service is not None:
            outcome, served = service.render({
                "swapped": str(final_output), "target": str(target_path), "bounds": json.dumps(face_bounds),
                "identity_file": str(identity_file), "out_dir": str(output_dir),
                "landmarks": str(temp_dir / "retake-realism-landmarks.json") if landmarks else None,
                "seed_base": seed_base if isinstance(seed_base, int) and not isinstance(seed_base, bool) else REALISM_SEED_BASE,
            })
            if outcome == "timeout":
                raise subprocess.TimeoutExpired(command, REALISM_WORKER_TIMEOUT_SECONDS)
            if outcome == "ok":
                completed = subprocess.CompletedProcess(
                    command, 0 if served.get("ok") is True else 1, "RETAKE_REALISM_REPORT=" + json.dumps(served), "")
        if completed is None:
            completed = subprocess.run(
                command, cwd=str(worker.parent), capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=REALISM_WORKER_TIMEOUT_SECONDS,
                check=False, **subprocess_options()
            )
    except subprocess.TimeoutExpired:
        outputs = realism_checkpoint(output_dir, provenance)
        record_launch(job_state, None)
        if job_state is not None:
            job_state["timeouts"] += 1
            job_state["recovered"] += len(outputs)
            job_state["disabled"] = "timeout"
        print(f"[Gerçekçilik] Süre sınırı doldu; {len(outputs)} ara aday kalite kontrolüne alınacak.", flush=True)
        return outputs
    except OSError:
        if job_state is not None:
            job_state["disabled"] = "launch-error"
        print("[Gerçekçilik] Yerel süreç başlatılamadı.", flush=True)
        return []
    marker = "RETAKE_REALISM_REPORT="
    report = None
    for line in reversed(completed.stdout.splitlines()):
        if line.startswith(marker):
            try:
                report = json.loads(line[len(marker):])
            except json.JSONDecodeError:
                report = None
            break
    # R111: launch count and the worker's own load/render seconds (report only).
    record_launch(job_state, report)
    if not isinstance(report, dict) or completed.returncode != 0 or report.get("ok") is not True:
        outputs = realism_checkpoint(output_dir, provenance)
        if job_state is not None and not isinstance(report, dict):
            # R99: class from exit code and stderr only; nothing of it is stored.
            kind = record_crash(job_state, completed.returncode, completed.stderr, system_memory())
            # One crash may be transient (memory pressure); with the operator
            # flag the next finalist still gets the worker, a second crash stops it.
            if not job_state.get("retry") or job_state.get("crashes", 0) >= 2:
                job_state["disabled"] = "crash"
            job_state["recovered"] += len(outputs)
            print(f"[Gerçekçilik] Süreç rapor vermeden kapandı ({kind}); ayrıntı yalnız sınıf olarak raporlanır.", flush=True)
        print(f"[Gerçekçilik] Süreç sonuç veremedi (kod {completed.returncode}); {len(outputs)} ara aday.", flush=True)
        return outputs
    outputs = validated_realism_outputs(report, output_dir, provenance)
    print(
        f"[Gerçekçilik] {len(outputs)} sürüm üretildi ({report.get('device')}, "
        f"{'kişisel model' if report.get('personal') else 'genel model + kimlik'}, "
        f"yükleme {report.get('load_seconds')} sn, işleme {report.get('render_seconds')} sn).",
        flush=True
    )
    return outputs


def validated_realism_outputs(report, output_dir, provenance=None):
    """Accept only distinct PNG paths inside this job's own output folder.

    R52 (from PR #153): the worker marks each output ``personal`` (rendered
    with the person's LoRA) or not. Only a strict boolean is recorded, and
    only for an accepted path; anything else stays unknown.
    """
    root = output_dir.resolve()
    rows = report.get("outputs") if isinstance(report, dict) else None
    if not isinstance(rows, list):
        return []
    output = []
    for item in rows[:32]:
        try:
            raw = item.get("path") if isinstance(item, dict) else None
            if not isinstance(raw, str) or not raw:
                continue
            path = Path(raw).resolve()
            if path.parent != root or path.suffix.lower() != ".png" or not path.is_file() or path in output:
                continue
            output.append(path)
            if provenance is not None and type(item.get("personal")) is bool:
                provenance[path] = "personal" if item["personal"] else "generic"
        except (OSError, ValueError, RuntimeError):
            continue
    return output


REALISM_SOURCES = ("personal", "generic", "none", "unknown")


def realism_provenance_headers(renders, acceptable, acceptable_scores, ranked, provenance, source):
    """R52: measurable evidence of whether the personal LoRA took part.

    Counts are per finalist; summarize_realism_attempts adds them up across an
    Ultra search. ``source`` is the provenance of the render whose pixels were
    actually merged into the delivered face ("none" if none was).
    """
    provenance = provenance if isinstance(provenance, dict) else {}

    def best(kind):
        values = [float(value) for path, value in zip(acceptable, acceptable_scores)
                  if provenance.get(path) == kind and isinstance(value, (int, float))
                  and not isinstance(value, bool) and math.isfinite(value) and -1 <= value <= 1]
        return f"{max(values):.4f}" if values else ""

    return {
        "X-Retake-Realism-Source": source if source in REALISM_SOURCES else "unknown",
        "X-Retake-LoRA-Generated": str(sum(provenance.get(path) == "personal" for path in renders)),
        "X-Retake-Generic-Generated": str(sum(provenance.get(path) == "generic" for path in renders)),
        "X-Retake-LoRA-Visual-Passed": str(sum(provenance.get(path) == "personal" for path in acceptable)),
        "X-Retake-LoRA-Ranked": str(sum(provenance.get(path) == "personal" for path, _ in ranked)),
        "X-Retake-LoRA-Best-Cosine": best("personal"),
        "X-Retake-Generic-Best-Cosine": best("generic"),
    }


def head_fitted_landmarks(
    landmarks: list[list[float]] | None,
    face_bounds: dict[str, float],
    scale_x: float,
    scale_y: float
) -> list[list[float]] | None:
    """The face mesh after the head fit (a scale about the face centre there)."""
    if not landmarks:
        return None
    cx = face_bounds["x"] + face_bounds["width"] / 2.0
    cy = face_bounds["y"] + face_bounds["height"] / 2.0
    return [[cx + (x - cx) * scale_x, cy + (y - cy) * scale_y] for x, y in landmarks]


def ranked_realism_renders(base_similarity, renders, similarities, limit=3):
    """Bound retry work to distinct, finite, identity-eligible render paths."""
    if (not isinstance(base_similarity, (int, float)) or isinstance(base_similarity, bool)
            or not math.isfinite(base_similarity) or not -1 <= base_similarity <= 1):
        return []
    ranked = sorted(((path, float(value)) for path, value in zip(renders, similarities)
                     if isinstance(value, (int, float)) and not isinstance(value, bool)
                     and math.isfinite(value) and -1 <= value <= 1
                     and value >= base_similarity - REALISM_MAX_IDENTITY_LOSS),
                    key=lambda row: row[1], reverse=True)
    distinct = []
    for row in ranked:
        if not any(row[0] == previous[0] for previous in distinct):
            distinct.append(row)
    return distinct[:max(0, limit)]


def choose_realism_render(
    base_similarity: float | None,
    renders: list[Path],
    similarities: list[float | None]
) -> tuple[Path, float] | None:
    """The render closest to the person, if it keeps (or improves) the identity.

    Without a score for the FaceFusion result nothing can be verified, so no
    render is used.
    """
    ranked = ranked_realism_renders(base_similarity, renders, similarities, limit=1)
    return ranked[0] if ranked else None


def apply_realism_render(final_output: Path, render_path: Path) -> None:
    """Use the verified edit extent; diffusion cannot expand into untouched pixels."""
    import cv2
    import numpy as np
    final = cv2.imread(str(final_output), cv2.IMREAD_UNCHANGED)
    render = cv2.imread(str(render_path), cv2.IMREAD_COLOR)
    if final is None or render is None or final.shape[:2] != render.shape[:2] or final.ndim != 3 or final.shape[2] != 4:
        raise RuntimeError("Gerçekçilik sonucu hibrit PNG ile birleştirilemedi.")
    merged = final.copy()
    extent = final[:, :, 3] > 0
    merged[extent, :3] = render[extent]
    # Keep the original alpha contract and hidden RGB exactly. In particular
    # no diffusion-generated hair, background or neck pixels can expand it.
    if not cv2.imwrite(str(final_output), merged):
        raise RuntimeError("Gerçekçilik sonucu yazılamadı.")


def find_realism(python: Path | None, models: Path | None) -> dict[str, Any] | None:
    """The realism environment, if it is installed (tools/install_realism.ps1)."""
    if python is None or models is None:
        return None
    python, models = python.expanduser(), models.expanduser()
    if not python.is_file() or not models.is_dir():
        return None
    try:
        from .retake_realism_worker import model_paths
    except ImportError:
        try:
            from retake_realism_worker import model_paths
        except ImportError:  # its imports need numpy/cv2, which the engine has
            return None
    if not all(path.exists() for path in model_paths(models).values()):
        return None
    return {"python": python, "models": models}


def apply_real_face(result, target, real_face: dict[str, Any], face_width: float):
    """Replace the swap's face with the person's own photo, warped onto the target.

    Every candidate photo is warped and the one that fits the face best is
    used. Never fails the job: if no photo can be read or warped, the AI swap
    is kept. Returns (image, used).
    """
    import cv2
    import numpy as np
    try:
        from .retake_detail import choose_and_transplant
        from .lower_face_transfer import choose_and_transfer_lower_face
    except ImportError:
        from retake_detail import choose_and_transplant
        from lower_face_transfer import choose_and_transfer_lower_face
    try:
        candidates = []
        for payload, reference in zip(real_face["images"], real_face["references"]):
            image = cv2.imdecode(np.frombuffer(payload, np.uint8), cv2.IMREAD_COLOR)
            points = np.asarray(reference["landmarks"], np.float32)
            if image is None:
                continue
            height, width = image.shape[:2]
            if (points[:, 0] > width + 2).any() or (points[:, 1] > height + 2).any():
                continue
            candidates.append((image, points))
        if not candidates:
            raise ValueError("gerçek fotoğraf okunamadı")
        if real_face.get("mode") == "lower":
            transplanted, chosen, fits = choose_and_transfer_lower_face(
                result, target, candidates,
                np.asarray(real_face["targetLandmarks"], np.float32), face_width,
                # The rescue path can try a gentle real-beard transfer
                # over the stronger identity-only base, rather than losing
                # global facial identity to an all-or-nothing transplant.
                strength=0.94 * min(1.0, max(0.05, float(real_face.get("strength", 1.0)))),
                moustache_scale=real_face.get("moustacheScale",1.),
                jaw_scale=real_face.get("jawScale",1.),
                alternate=real_face.get("alternateLower",False)
            )
        else:
            transplanted, chosen, fits = choose_and_transplant(
                result, target, candidates,
                np.asarray(real_face["targetLandmarks"], np.float32), face_width,
                complete_face=real_face.get("mode") == "full",
                strength=float(real_face.get("strength", 1.0))
            )
        scores = ", ".join(f"{fit['score']:.2f}" for fit in fits)
        print(
            f"Gerçek fotoğraf yüzü uygulandı: {len(candidates)} aday bükülüp karşılaştırıldı "
            f"(uyum {scores}), {chosen + 1}. aday seçildi.",
            flush=True
        )
        return transplanted, True
    except Exception as error:  # informative only; keep the AI swap
        print(f"Gerçek fotoğraf yüzü uygulanamadı, yapay zekâ sonucu kullanılıyor: {error}", flush=True)
        return result, False


def blend_lower_face(
    target_path: Path,
    identity_path: Path,
    appearance_path: Path,
    output_path: Path,
    face_bounds: dict[str, float],
    detail_transfer_strength: float = DETAIL_TRANSFER_STRENGTH,
    expected_size: dict[str, int] | None = None,
    shading_strength: float | None = None,
    real_face: dict[str, Any] | None = None,
    harmonize_strength: float | None = None,
    report: dict[str, Any] | None = None,
    beard: dict[str, Any] | None = None
) -> bool:
    try:
        import cv2
        import numpy as np
        try:
            from .retake_compositing import HARMONIZE_STRENGTH, matte_border_step, seamless_face_composite
        except ImportError:
            from retake_compositing import HARMONIZE_STRENGTH, matte_border_step, seamless_face_composite
    except Exception as error:
        raise RuntimeError(f"Alt yüz harmanlama için OpenCV/NumPy yüklenemedi: {error}") from error

    target = crop_to_size(cv2.imread(str(target_path), cv2.IMREAD_COLOR), expected_size)
    identity = crop_to_size(cv2.imread(str(identity_path), cv2.IMREAD_COLOR), expected_size)
    appearance = crop_to_size(cv2.imread(str(appearance_path), cv2.IMREAD_COLOR), expected_size)
    if (
        target is None or identity is None or appearance is None
        or target.shape != identity.shape or target.shape != appearance.shape
    ):
        sizes = ", ".join(
            "yok" if image is None else f"{image.shape[1]}x{image.shape[0]}"
            for image in (target, identity, appearance)
        )
        raise RuntimeError(f"Hedef, kimlik ve görünüm geçişlerinin çıktı ölçüleri eşleşmiyor ({sizes}).")

    height, width = identity.shape[:2]
    if expected_size is not None and (width, height) != (expected_size["width"], expected_size["height"]):
        raise ValueError("Hedef kırpımın gerçek boyutu bildirilen boyutla eşleşmiyor.")
    x = face_bounds["x"]
    y = face_bounds["y"]
    face_width = face_bounds["width"]
    face_height = face_bounds["height"]
    center = (
        int(round(x + face_width * 0.50)),
        int(round(y + face_height * 0.88))
    )
    axes = (
        max(1, int(round(face_width * 0.78))),
        max(1, int(round(face_height * 0.36)))
    )

    mask = np.zeros((height, width), dtype=np.uint8)
    cv2.ellipse(mask, center, axes, 0, 0, 360, 255, -1)
    blur_sigma = max(5.0, face_width * 0.055)
    mask = cv2.GaussianBlur(mask, (0, 0), blur_sigma).astype(np.float32) / 255.0
    # Keep AlphaFace's identity geometry; add only restrained high-frequency
    # UniFace details to the lower face instead of the previous 82% pixel blend.
    detail_sigma = max(1.0, face_width * 0.012)
    appearance_low = cv2.GaussianBlur(appearance, (0, 0), detail_sigma).astype(np.float32)
    appearance_detail = appearance.astype(np.float32) - appearance_low
    # Apply detail only where FaceFusion's identity pass already changed pixels.
    # This carries its parser/occlusion protection into the detail layer too.
    identity_changed = np.max(cv2.absdiff(identity, target), axis=2)
    identity_gate = (identity_changed >= 2).astype(np.float32)[:, :, None]
    detail_alpha = np.clip(mask * detail_transfer_strength, 0.0, detail_transfer_strength)[:, :, None]
    detail_alpha *= identity_gate
    blended = identity.astype(np.float32) + appearance_detail * detail_alpha
    result = np.clip(np.rint(blended), 0, 255).astype(np.uint8)

    # Reject only practically unchanged results rather than reporting a no-op as success.
    x0 = max(0, min(width - 1, int(face_bounds["x"])))
    y0 = max(0, min(height - 1, int(face_bounds["y"])))
    x1 = max(x0 + 1, min(width, int(face_bounds["x"] + face_width + 0.999)))
    y1 = max(y0 + 1, min(height, int(face_bounds["y"] + face_height + 0.999)))
    face_delta = np.max(cv2.absdiff(result, target), axis=2)[y0:y1, x0:x1]
    changed_ratio = float(np.count_nonzero(face_delta >= 3) / face_delta.size)
    mean_delta = float(np.mean(face_delta))
    p95_delta = float(np.percentile(face_delta, 95))
    if real_face is None and is_near_noop(changed_ratio, mean_delta, p95_delta):
        raise NoOpSwapError(
            "FaceFusion iki geçişte de hedef yüze anlamlı bir değişiklik uygulamadı "
            f"(değişen piksel oranı %{changed_ratio * 100:.3f}, ortalama fark {mean_delta:.3f}). "
            "İşlem başarılı gibi gösterilmedi; kaynak/hedef yüz algılamasını kontrol edin."
        )

    # FaceFusion has already applied its parser + occlusion masks while pasting
    # each pass back into the target crop. Re-blend that result into the photo
    # without a visible border: rim tone matching (gradient domain), multi-band
    # blending and sharpness/grain matching. The returned matte lets the
    # browser keep every other source pixel byte-for-byte.
    used_real_face = False
    if real_face is not None:
        # All compositing variants in one identity round start from the same
        # unprocessed BGR image. Real-photo triangulation is expensive:
        # compute each lower/full transfer once, then try the different
        # harmonisation strengths on that identical candidate.
        cached = real_face.get("_precomposite_cache")
        if cached is not None and cached.shape == result.shape:
            result = cached.copy()
            used_real_face = True
        else:
            result, used_real_face = apply_real_face(result, target, real_face, face_width)
            if used_real_face:
                real_face["_precomposite_cache"] = result.copy()
    options: dict[str, float] = {}
    if shading_strength is not None:
        options["shading_strength"] = shading_strength
    options["harmonize_strength"] = HARMONIZE_STRENGTH if harmonize_strength is None else harmonize_strength
    composite, alpha = seamless_face_composite(target, result, face_bounds, **options)
    # The global texture match can soften a correctly transplanted real beard
    # when the old target had less facial hair. Recover only measured reference
    # microcontrast in the inner lower face, before the candidate is scored.
    if used_real_face and real_face is not None and real_face.get("mode") == "lower":
        try:
            try:
                from .lower_face_transfer import lower_face_mask, restore_reference_microtexture
            except ImportError:
                from lower_face_transfer import lower_face_mask, restore_reference_microtexture
            points = np.asarray(real_face["targetLandmarks"], np.float32)
            region = lower_face_mask(points, points, target.shape[:2], face_width)
            composite = restore_reference_microtexture(composite, result, region, alpha, face_width)
        except (ValueError, TypeError, KeyError, cv2.error) as error:
            print(f"[Retake] Alt yüz mikro doku geri kazanımı atlandı: {type(error).__name__}.", flush=True)
    if beard is not None:
        try:
            from .retake_appearance import match_beard
        except ImportError:
            from retake_appearance import match_beard
        composite = match_beard(
            composite, alpha, np.asarray(beard["points"], np.float32), np.asarray(beard["offset"], np.float32), face_width
        )
    if report is not None:
        report["border"] = matte_border_step(composite, target, alpha, face_width)
        report["naturalness"] = photo_naturalness_score(composite, target, face_bounds)
    rgba = cv2.cvtColor(composite, cv2.COLOR_BGR2BGRA)
    rgba[:, :, 3] = alpha

    if not cv2.imwrite(str(output_path), rgba):
        raise RuntimeError("Hibrit yüz sonucu ve semantik alfa maskesi diske yazılamadı.")
    return used_real_face


def rerun_header(parsed: Any) -> dict[str, str]:
    """R154 (report): ``v1;attempt=2;realism_seed_base=20007`` on a re-run, nothing on a first run."""
    try:
        attempt = parsed[6].get("rerunAttempt", 0) if isinstance(parsed, tuple) and len(parsed) == 7 else 0
    except (AttributeError, TypeError):
        return {}
    if type(attempt) is not int or not 0 < attempt <= MAX_RERUN_ATTEMPT:
        return {}
    return {"X-Retake-Rerun": f"v1;attempt={attempt};realism_seed_base={realism_finalist_seed(0, attempt)}"}


def restoration_identity_header(audit) -> str:
    """R128: ``v1;applied=n;total=-0.0012;mouth=-0.0008;eyes=+0.0001`` or ``v1;applied=0``."""
    parts, total = [], 0.0
    for label, before, after in audit:
        if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in (before, after)):
            continue
        delta = float(after) - float(before)
        total += delta
        parts.append(f"{label}={delta:+.4f}")
    if not parts:
        return "v1;applied=0"
    return ";".join([f"v1;applied={len(parts)}", f"total={total:+.4f}", *parts])


def process_swap(
    facefusion_dir: Path,
    pixel_boost: str,
    enhancer_enabled: bool,
    parsed: tuple,
    progress,
    caches: dict[str, Any] | None = None
) -> tuple[bytes, dict[str, str]]:
    """Run the full hybrid pipeline for one parsed request."""
    import cv2
    import hashlib
    import numpy as np

    caches = caches or {}
    identity_cache: IdentityReportCache | None = caches.get("identity")
    pass_cache: PassCache | None = caches.get("passes")
    (
        target_bytes, reference_bytes, target_ext, reference_exts,
        appearance_bytes, appearance_ext, metadata
    ) = parsed
    with tempfile.TemporaryDirectory(prefix="retake-hybrid-profile-") as temp_name:
        temp_dir = Path(temp_name)
        target_path = temp_dir / ("target" + target_ext)
        target_path.write_bytes(target_bytes)
        # Only the model input is padded. Every quality gate and final RGB
        # composite must use the native-size, untouched target.
        inference_target = prepare_inference_target(target_path, metadata["targetSize"], temp_dir)
        appearance_path = temp_dir / ("appearance-profile" + appearance_ext)
        appearance_path.write_bytes(appearance_bytes)

        reference_paths: list[Path] = []
        for index, (payload, extension) in enumerate(zip(reference_bytes, reference_exts), start=1):
            source_path = temp_dir / f"reference-{index:02d}{extension}"
            source_path.write_bytes(payload)
            reference_paths.append(source_path)

        identity_key = references_digest(reference_bytes, f"{IDENTITY_VERIFIER_MODEL}:{IDENTITY_REPORT_VERSION}")
        identity_report = identity_cache.get(identity_key) if identity_cache else None
        progress(0, cached=identity_report is not None)
        if identity_report is None:
            identity_report = verify_reference_identity(facefusion_dir, reference_paths)
            if identity_cache:
                identity_cache.put(identity_key, identity_report)
        else:
            print("ArcFace raporu önbellekten alındı (referanslar değişmedi).", flush=True)
        outlier_indices = [int(index) for index in identity_report.get("outlier_indices", [])]
        weights: list[int] = list(metadata["referenceWeights"])
        for outlier_index in outlier_indices:
            if 0 <= outlier_index < len(weights):
                weights[outlier_index] = 1
        outlier_names = identity_report.get("outlier_files", [])
        print(
            "ArcFace 25 referans kontrolü: "
            f"medyan cosine={identity_report.get('median_similarity')}; "
            f"inceleme gerektiren fotoğraf={outlier_names or 'yok'}. "
            "Aykırı referanslar çıkarılmadı; kimlik ağırlıkları 1 oya indirildi.",
            flush=True
        )
        # R125: per-target reference quality (sharpness, exposure, light).
        # Report-only unless RETAKE_REFERENCE_WEIGHTS=1; pools stay judged by
        # the measured ArcFace score of the generated results either way.
        reference_quality = "v1;status=unmeasured;measured=0"
        try:
            ref_quality = measure_paths(reference_paths)
            target_luma = measure_face_luma(cv2.imread(str(target_path), cv2.IMREAD_COLOR), metadata["faceBounds"])
            weights_enabled = reference_weights_enabled()
            proposed, ref_labels = dynamic_weights(
                weights, ref_quality, outliers=outlier_indices,
                medians=identity_report.get("reference_median_similarities"),
                pose_distances=metadata.get("poseDistances"), target_luma=target_luma)
            reference_quality = reference_quality_header(
                ref_quality, ref_labels, weights, proposed, enabled=weights_enabled, target_luma=target_luma)
            if weights_enabled and len(proposed) == len(weights):
                weights = proposed
        except Exception as error:  # a measurement failure never blocks the job
            print(f"Referans kalite ölçümü atlandı: {type(error).__name__}", flush=True)
        # R126: the swap keeps the input's hair. Measure whether that hair looks
        # like the person's own (report-only; the browser may recommend a redraw).
        hair_match = "v1;status=unmeasured;refs=0"
        try:
            hair_match = measure_hair_match(
                cv2.imread(str(target_path), cv2.IMREAD_COLOR), metadata["faceBounds"],
                reference_paths, identity_report.get("reference_boxes"))
            print(f"Saç uyumu (rapor): {hair_match}", flush=True)
        except Exception as error:  # a measurement failure never blocks the job
            print(f"Saç uyumu ölçümü atlandı: {type(error).__name__}", flush=True)
        # All 25 photographs must be checked, but averaging all of their
        # embeddings can wash out distinctive facial traits. Create bounded
        # alternative pools: full / most self-consistent / closest target pose.
        # Actual generated output is ArcFace-scored before selecting a pool.
        source_plans = plan_identity_source_sets(
            weights, identity_report, metadata.get("poseDistances")
        )
        exact_index = metadata.get('exactReferenceIndex')
        distances = metadata.get("poseDistances")
        ranked = portrait_indices(weights, identity_report, distances, exact_index)
        portrait_refs = [reference_paths[i] for i in ranked]
        # An alternative using four distinct, trusted, measured close poses.
        # All 25 still define the shared identity verifier.
        nearest = ranked[:4]
        if (len(nearest) == 4 and distances
                and all(distances[i] is not None and distances[i] <= .18 for i in nearest)):
            source_plans.append(("portrait-4", tuple(i for i in nearest for _ in range(weights[i]))))

        if type(exact_index) is int and 0 <= exact_index < len(reference_paths):
            # All 25 still build the verifier. Add an independent 24-photo
            # alternative so a duplicate target does not dominate the search.
            independent = tuple(i for i in source_plans[0][1] if i != exact_index)
            source_plans.insert(1, ('independent-24', independent))
            if metadata.get('selfTest') is True:
                # Benchmark: the answer must not be among the sources.
                source_plans = strict_self_test_pools(source_plans, exact_index)
        weighted_identity_paths = [reference_paths[i] for i in source_plans[0][1]]
        identity_output = temp_dir / "retake-identity-alpha.png"
        appearance_output = temp_dir / "retake-appearance-uniface.png"
        hybrid_output = temp_dir / "retake-hybrid-profile.png"
        enhanced_output = temp_dir / "retake-gfpgan.png"
        final_output = temp_dir / "retake-final.png"
        preferred_boost = pixel_boost
        variation = metadata["variation"]
        inference_target, input_preparation = prepare_small_face_inference(inference_target,metadata["faceBounds"],variation,temp_dir)
        # Ultra refinement may step the winner's continuous settings; only
        # the engine sets this key (client metadata is whitelisted).
        refined_params = normalize_refinement(metadata.get("variationParams"))
        face_swapper_weight, detail_transfer_strength, head_fit_strength = (
            refined_params or FACE_SWAP_VARIATIONS[variation]
        )
        applied_params = (face_swapper_weight, detail_transfer_strength, head_fit_strength)
        face_swapper_weight = supported_facefusion_weight(face_swapper_weight)
        head_fit = metadata["headFit"]
        jaw_warp = metadata.get("jawWarp")
        # Dedicated aggressive-jaw variants extend the *measured reference*
        # jaw transformation, never invent a generic chin shape. A hard cap
        # in retake_compositing prevents excessive pixel displacement.
        jaw_focused = variation in (2, 7, 11, 15, 19, 21, 23)
        jaw_scale = (
            min(1.75, max(0.0, head_fit_strength) * (1.40 if jaw_focused else 1.0))
            if jaw_warp else 0.0
        )
        # The larger factors compensated the pose-sensitive 2D plan. A 3D plan
        # (jawWarp.exact) already reaches the person's own contour at 1.0;
        # beyond it the jaw would become an exaggeration, not the person.
        if jaw_warp and jaw_warp.get("exact"):
            jaw_scale = min(jaw_scale, JAW_EXACT_MAX_SCALE)
        # The jaw warp already reshapes the lower face; the global head fit then
        # adds three quarters of its proportion change, so length is not counted twice.
        if jaw_scale > 0:
            head_fit_strength *= 0.75
        face_width_scale = min(HEAD_FIT_MAX, max(
            HEAD_FIT_MIN, 1.0 + (head_fit["scaleX"] - 1.0) * head_fit_strength
        ))
        face_height_scale = min(HEAD_FIT_MAX, max(
            HEAD_FIT_MIN, 1.0 + (head_fit["scaleY"] - 1.0) * head_fit_strength
        ))

        print(
            f"Profil hazır: {len(reference_paths)} referans, ağırlıklı kimlik oyu={len(weighted_identity_paths)}, "
            f"görünüm profili={len(reference_paths)} hizalanmış fotoğraf.",
            flush=True
        )
        identity_model = identity_model_for(variation)
        print(
            f"1/2 kimlik geçişi: {identity_model}; 2/2 görünüm geçişi: {APPEARANCE_MODEL}; "
            f"hedef=1 fotoğraf; tercih edilen pixel boost={preferred_boost}.",
            flush=True
        )

        target_key_bytes = inference_target.read_bytes()

        def cached_pass(step: int, sources: list[Path], output: Path, model: str, source_image: Path | None = None) -> str:
            image = source_image or inference_target
            key = None
            if pass_cache is not None:
                key = PassCache.key(
                    target_key_bytes if source_image is None else image.read_bytes(),
                    [path.read_bytes() for path in sources], model,
                    face_swapper_weight, preferred_boost
                )
                hit = pass_cache.get(key)
                if hit is not None:
                    progress(step, cached=True)
                    output.write_bytes(hit[0])
                    print(f"{model}: aynı hedef için önceki geçiş yeniden kullanıldı.", flush=True)
                    return hit[1]
            progress(step)
            used = run_with_memory_fallback(
                facefusion_dir, image, sources, output, model, preferred_boost, face_swapper_weight
            )
            if pass_cache is not None and key is not None:
                pass_cache.put(key, output.read_bytes(), used)
            return used

        try:
            identity_boost = cached_pass(1, weighted_identity_paths, identity_output, identity_model)
        except Exception as error:
            if identity_model == IDENTITY_FALLBACK_MODEL:
                raise
            # A missing/undownloadable HyperSwap model must not cost the job.
            print(f"{identity_model} kullanılamadı ({error}); {IDENTITY_FALLBACK_MODEL} ile devam ediliyor.", flush=True)
            identity_model = IDENTITY_FALLBACK_MODEL
            identity_boost = cached_pass(1, weighted_identity_paths, identity_output, identity_model)
        print(f"Kimlik profili geçişi tamamlandı ({identity_boost}).", flush=True)

        centroid = identity_report.get("centroid")
        score_cache = caches.get("identity_scores")

        def measure_identity(paths):
            measure = lambda probes: score_identity(facefusion_dir, centroid, probes)
            return score_cache.score(centroid, paths, measure) if score_cache is not None else measure(paths)

        # R40: does the untouched input already look like the person? Measured
        # once per job (all phases share the dict) on the same visible crop as
        # the later "before" score, so the job-local score cache reuses it.
        input_state = caches.get("input_identity")
        if not isinstance(input_state, dict):
            input_state = {}
        if "status" not in input_state:
            early_before = None
            if centroid:
                try:
                    early_before = measure_identity([prepare_visible_identity_probe(target_path, target_path, temp_dir)])[0]
                except (ValueError, OSError, cv2.error) as error:
                    print(f"[Retake] Giriş kimliği önceden ölçülemedi: {type(error).__name__}", flush=True)
            input_state["before"] = early_before
            input_state["status"] = input_identity_status(early_before, identity_report.get("photo_level_similarity"))
            if input_state["status"] == "already-matching":
                print(
                    f"[Retake] Giriş yüzü referans kişiye zaten fotoğraf düzeyinde benziyor (ArcFace {early_before:.3f}); "
                    "küçük ama gerçek düzenlemeler kabul edilecek.",
                    flush=True
                )
        input_matched = input_matched_mode(input_state, metadata)
        small_change_rejections = 0

        def noop_text(text: str) -> str:
            if not input_matched:
                return text
            return text + " Giriş yüzü referans kişiye zaten fotoğraf düzeyinde benziyor; değiştirilecek kimlik farkı kalmamış olabilir."

        def edit_ok(path) -> bool:
            # Strict "meaningful change" gate, or a visible small edit when the
            # input already shows the person. Rejections are counted so a
            # resulting NoOpSwapError says which gate fired.
            nonlocal small_change_rejections
            accepted = edit_acceptable(measure_final_face_edit(target_path, path, metadata["faceBounds"]), input_matched)
            if not accepted:
                small_change_rejections += 1
            return accepted

        identity_source_paths = weighted_identity_paths
        identity_source = identity_output
        identity_pool = "all-25"
        identity_pool_scores: dict[str, float | None] = {}
        if centroid and len(source_plans) > 1:
            candidates: list[tuple[str, Path, list[Path], str]] = [
                ("all-25", identity_output, weighted_identity_paths, identity_boost)
            ]
            for name, pool in source_plans[1:]:
                source_subset = [reference_paths[i] for i in pool]
                alternative_output = temp_dir / f"retake-identity-{name}.png"
                try:
                    boost = cached_pass(1, source_subset, alternative_output, identity_model)
                    candidates.append((name, alternative_output, source_subset, boost))
                except Exception as error:
                    # The original full-25 pass remains usable if an optional
                    # candidate runs out of VRAM or fails face detection.
                    print(f"Ek {name} kimlik adayı atlandı: {error}", flush=True)
            if len(candidates) > 1:
                candidate_scores = measure_identity([path for _, path, _, _ in candidates])
                best_index = choose_identity_pool(candidate_scores, variation)
                identity_pool_scores = {entry[0]: value for entry, value in zip(candidates, candidate_scores)}
                identity_pool, identity_source, identity_source_paths, identity_boost = candidates[best_index]
                print(
                    "Kaynak havuzu karşılaştırması: "
                    + ", ".join(
                        f"{entry[0]}={'—' if value is None else f'{value:.3f}'}"
                        for entry, value in zip(candidates, candidate_scores)
                    )
                    + f"; seçilen {identity_pool}.",
                    flush=True
                )

        # Identity reinforcement: a second swapper over the selected output.
        reinforced = False
        reinforce_guard = "not-attempted"
        if centroid and face_swapper_weight >= 1.0:
            reinforced_output = temp_dir / "retake-identity-reinforced.png"
            try:
                cached_pass(REINFORCE_STAGE, identity_source_paths, reinforced_output, REINFORCE_MODEL, identity_source)
                single, double = measure_identity([identity_source, reinforced_output])
                wanted, why = reinforcement_wanted(
                    single, double, sufficiency_from_level(identity_report.get("photo_level_similarity"))
                )
                if wanted:
                    # A higher ArcFace from the 128 px swapper is not worth
                    # blurred, ghosted eyes or lips on a large face.
                    keeps_detail, reinforce_guard, reinforce_ratios = check_reinforcement_detail(
                        identity_source, reinforced_output, metadata["faceBounds"]
                    )
                    if keeps_detail:
                        identity_source = reinforced_output
                        reinforced = True
                    else:
                        print(
                            f"Kimlik pekiştirme reddedildi: 128 px sonuç ayrıntı kaybettiriyor ({reinforce_guard}; oranlar={reinforce_ratios}).",
                            flush=True
                        )
                        # Keep the identity, not the blur: 128 px coarse
                        # structure + the 256 px pass's own fine detail,
                        # verified like the plain reinforcement.
                        fused_output = temp_dir / "retake-identity-reinforced-detail.png"
                        sigma = fuse_reinforcement_detail(identity_source, reinforced_output, fused_output, metadata["faceBounds"])
                        fused_score = measure_identity([fused_output])[0]
                        fused_wanted, _ = reinforcement_wanted(
                            single, fused_score, sufficiency_from_level(identity_report.get("photo_level_similarity"))
                        )
                        fused_keeps, fused_guard, fused_ratios = check_reinforcement_detail(
                            identity_source, fused_output, metadata["faceBounds"]
                        )
                        print(
                            f"Kimlik pekiştirme ayrıntı birleşimi (sigma {sigma:.1f}): benzerlik "
                            + ("—" if fused_score is None else f"{fused_score:.3f}")
                            + f", ayrıntı {fused_guard} {fused_ratios}.",
                            flush=True
                        )
                        if fused_wanted and fused_keeps:
                            identity_source = fused_output
                            reinforced = True
                            double = fused_score
                            reinforce_guard = "detail-fused"
                else:
                    # Already at the person's photo level, or no real gain.
                    reinforce_guard = why
                print(
                    "Kimlik pekiştirme: "
                    + ("uygulandı" if reinforced else "kullanılmadı")
                    + (f" (benzerlik {single:.3f} → {double:.3f})" if single is not None and double is not None else ""),
                    flush=True
                )
            except Exception as error:  # informative only; the first pass stays
                reinforce_guard = "error"
                print(f"Kimlik pekiştirme atlandı: {error}", flush=True)

        appearance_boost = cached_pass(3, [appearance_path], appearance_output, APPEARANCE_MODEL)
        print(f"25 fotoğraflı görünüm profili geçişi tamamlandı ({appearance_boost}).", flush=True)

        # The 25-image pixel mean can look waxy: aligned eyes and facial hair
        # rarely land on identical pixels. Try a crisp real reference as an
        # optional UniFace *detail* source, not as a replacement for identity.
        texture_reference_index = select_texture_reference(
            weights, identity_report, metadata.get('poseDistances'), excluded_index=exact_index, variation=variation
        )
        texture_output: Path | None = None
        if texture_reference_index is not None:
            alternative = temp_dir / "retake-appearance-single.png"
            try:
                cached_pass(3, [reference_paths[texture_reference_index]], alternative, APPEARANCE_MODEL)
                texture_output = alternative
            except Exception as error:
                print(f"Tek fotoğraftan doku adayı atlandı: {error}", flush=True)

        progress(4)
        # R153 (report only): where the composite stage's time goes, summed over rounds.
        composite_parts = caches.get("composite_parts")
        part_lap = composite_parts.lap() if composite_parts is not None else (lambda key, items=None: None)
        # Identity-first compositing: a few blends from seamless (photo's skin
        # tone pulled in) to faithful (the swap's own skin kept). Those whose
        # border stays invisible are scored with ArcFace; the one closest to
        # the person is used.
        real_face = (
            {**metadata["realFace"], "images": metadata["realReferenceBytes"]}
            if metadata.get("realFace") and metadata.get("realReferenceBytes") else None
        )
        if real_face and any(ref.get("angular") is True for ref in real_face["references"]):
            keep = []
            for index, (ref, payload) in enumerate(zip(real_face["references"], real_face["images"])):
                if ref.get("angular") is not True:
                    keep.append((ref, payload))
                    continue
                try:
                    if metadata.get("selfTest") or not centroid:
                        continue
                    source = temp_dir / f"retake-angular-source-{index}.png"
                    source.write_bytes(payload)
                    score = measure_identity([source])[0]
                    if angular_identity_ok(score, identity_report.get("photo_level_similarity")):
                        keep.append((ref, payload))
                        print("[Retake] Ek açı kaynağı 25 referans kimliğiyle doğrulandı.", flush=True)
                except Exception:
                    pass
            if keep:
                real_face["references"] = [ref for ref, _ in keep]
                real_face["images"] = [payload for _, payload in keep]
            else:
                real_face = None
        if real_face:
            # Different lower-face hypotheses across existing rounds, not
            # extra expensive full-face model calls.
            if variation in (3,11,19):
                real_face.update(moustacheScale=1.25,jawScale=.8,alternateLower=True)
            elif variation in (7,15,21,23):
                real_face.update(moustacheScale=.8,jawScale=1.25,alternateLower=True)
        user_shading = caches.get("shading")
        beard = person_beard(appearance_path, metadata.get("targetLandmarks"))
        blends: list[tuple[Path, float]] = []
        labels: list[str] = []
        transplanted: dict[Path, str] = {}
        # In selected rounds compare the complete reference face, its
        # beard/jaw-only detail, and model-only identity. Every option starts
        # from the original target; only ArcFace-verified, seamless results
        # are eligible to win. Restrict extra warps to budgeted rounds.
        lower_reference_rounds = (0, 2, 3, 6, 7, 11, 15, 19, 21, 23)
        full_reference_rounds = (0, 4, 11, 19)
        transplant_options: list[dict[str, Any] | None] = [None]
        if real_face:
            mode = real_face.get("mode", "full")
            if mode in ("lower", "both") and variation in lower_reference_rounds:
                transplant_options.append({**real_face, "mode": "lower"})
            if mode in ("full", "both") and (mode == "full" or variation in full_reference_rounds):
                transplant_options.append({**real_face, "mode": "full"})
        for index, (harmonize, shading_cap) in enumerate(COMPOSITE_VARIANTS):
            shading = user_shading if user_shading is not None else None
            if index > 0:
                base_shading = user_shading if user_shading is not None else DEFAULT_SHADING_STRENGTH
                shading = min(base_shading, shading_cap)
            for transplant in transplant_options:
                report: dict[str, Any] = {}
                number = len(blends)
                path = hybrid_output if number == 0 else temp_dir / f"retake-hybrid-{number}.png"
                try:
                    used = blend_lower_face(
                        target_path, identity_source, appearance_output, path, metadata["faceBounds"],
                        detail_transfer_strength, metadata["targetSize"], shading, transplant, harmonize, report, beard
                    )
                    if not edit_ok(path):
                        continue
                except NoOpSwapError:
                    # An unchanged neural pass must not prevent the independent
                    # real-reference transplant from being attempted.
                    continue
                if used:
                    transplanted[path] = transplant.get("mode", "full") if transplant else "full"
                blends.append((path, float(report.get("border", 0.0)), report.get("naturalness")))
                label = f"ton {harmonize:g}"
                if path in transplanted:
                    label += " + referans alt yüz" if transplanted[path] == "lower" else " + tam referans yüzü"
                labels.append(label)
        texture_blends: set[Path] = set()
        if texture_output is not None:
            for harmonize in (0.60, 0.35):
                report = {}
                path = temp_dir / f"retake-texture-{len(texture_blends)}.png"
                try:
                    blend_lower_face(
                        target_path, identity_source, texture_output, path,
                        metadata["faceBounds"], detail_transfer_strength,
                        metadata["targetSize"], min(DEFAULT_SHADING_STRENGTH, 0.20),
                        None, harmonize, report, beard
                    )
                except Exception as error:
                    print(f"Gerçek referans dokusu adayı atlandı: {error}", flush=True)
                    continue
                if not edit_ok(path):
                    continue
                texture_blends.add(path)
                blends.append((path, float(report.get("border", 0.0)), report.get("naturalness")))
                labels.append(f"gerçek referans dokusu {harmonize:g}")
        if not blends:
            raise NoOpSwapError(noop_text('Yapay zekâ ve gerçek referans adaylarının hiçbirinde yeterli yüz içi değişim oluşmadı.'),
                                reason="small-change" if small_change_rejections else "unchanged")
        part_lap("blends", len(blends))
        chosen_blend = choose_composite(facefusion_dir, centroid, blends, labels, measure=measure_identity)
        part_lap("choose")
        used_real_face = chosen_blend in transplanted
        used_lower_face = transplanted.get(chosen_blend) == "lower"
        used_full_face = transplanted.get(chosen_blend) == "full"
        chosen_texture = (
            f"reference-{texture_reference_index + 1:02d}"
            if chosen_blend in texture_blends and texture_reference_index is not None
            else "average"
        )
        if chosen_blend != hybrid_output:
            shutil.copyfile(chosen_blend, hybrid_output)
        used_enhancer = bool(enhancer_enabled)
        if used_enhancer:
            print(
                f"İsteğe bağlı son aşama: {FACE_ENHANCER_MODEL}, blend={FACE_ENHANCER_BLEND}%.",
                flush=True
            )
            run_face_enhancer(facefusion_dir, hybrid_output, reference_paths, enhanced_output)
            blend_enhanced_hybrid_output(hybrid_output, enhanced_output, final_output)
        else:
            final_output = hybrid_output

        # Preserve the unwarped face. Head/jaw geometry adjustment is meant
        # to improve resemblance, but must not silently erase a good identity.
        pre_geometry_output = temp_dir / "retake-pre-geometry.png"
        shutil.copyfile(final_output, pre_geometry_output)
        if jaw_scale > 0:
            reshape_jawline(final_output, jaw_warp, metadata["faceBounds"]["width"], jaw_scale)
            print(f"Çene hattı referans kişiye göre düzeltildi (güç {jaw_scale:.2f}).", flush=True)
        fit_head_to_face(
            final_output,
            final_output,
            metadata["faceBounds"],
            face_width_scale,
            face_height_scale
        )
        # An identity-first fallback without the appearance/beard layer or
        # head reshaping. This is a separately masked, harmonized PNG, never
        # an unmasked raw FaceFusion output. It can rescue cases where
        # beautifying and geometric edits have pulled the person off-identity.
        part_lap("geometry")
        identity_fallback = temp_dir / "retake-identity-only.png"
        identity_border_report: dict[str, Any] = {}
        try:
            blend_lower_face(
                target_path, identity_source, appearance_output, identity_fallback,
                metadata["faceBounds"], 0.0, metadata["targetSize"],
                shading_strength=0.0, harmonize_strength=0.35,
                report=identity_border_report
            )
        except Exception as error:
            print(f"Yedek saf kimlik bileşimi oluşturulamadı: {error}", flush=True)
            identity_fallback = None

        # v19's biggest practical failure: the pure-identity fallback won
        # ArcFace in every real round (0.833), deleting the reference beard
        # and all jaw changes. Give that strong ID base its OWN local,
        # feathered beard and chin geometry alternatives. These are rescue
        # candidates, not blind pasted faces. The next ArcFace check must
        # approve them, and a significantly worse matte border disqualifies
        # them before candidate selection.
        identity_regional_candidates: list[tuple[str, Path]] = []
        shape_twins: dict[Path, Path] = {}
        jaw_candidate_path: Path | None = None
        shape_twin_status = "none"
        if identity_fallback is not None:
            original_border = float(identity_border_report.get("border", 0.0))
            max_regional_border = max(BORDER_STEP_FLOOR, original_border * 1.15)
            if real_face and real_face.get("mode") in ("lower", "both") and variation in lower_reference_rounds:
                for transfer_strength in (0.12, 0.22, 0.35, 0.65):
                    path = temp_dir / f"retake-identity-beard-{int(transfer_strength * 100)}.png"
                    report: dict[str, Any] = {}
                    try:
                        used = blend_lower_face(
                            target_path, identity_source, appearance_output, path,
                            metadata["faceBounds"], 0.0, metadata["targetSize"],
                            shading_strength=0.0,
                            real_face={**real_face, "mode": "lower", "strength": transfer_strength},
                            harmonize_strength=0.35, report=report
                        )
                        border = float(report.get("border", float("inf")))
                        if used and math.isfinite(border) and border <= max_regional_border:
                            identity_regional_candidates.append(("identity-beard", path))
                        else:
                            print(
                                f"[Retake] Güvenli sakal adayı atlandı "
                                f"(kenar {border:.2f}, sınır {max_regional_border:.2f}).", flush=True
                            )
                    except Exception as error:
                        print(f"[Retake] Kimlik üstü sakal nakli atlandı: {error}", flush=True)
            if real_face and real_face.get("mode") in ("full", "both") and variation in full_reference_rounds:
                for transfer_strength in (0.20, 0.40):
                    path = temp_dir / f"retake-identity-full-{int(transfer_strength * 100)}.png"
                    report: dict[str, Any] = {}
                    try:
                        used = blend_lower_face(
                            target_path, identity_source, appearance_output, path,
                            metadata["faceBounds"], 0.0, metadata["targetSize"],
                            shading_strength=0.0,
                            real_face={**real_face, "mode": "full", "strength": transfer_strength},
                            harmonize_strength=0.35, report=report
                        )
                        border = float(report.get("border", float("inf")))
                        if used and math.isfinite(border) and border <= max_regional_border:
                            identity_regional_candidates.append(("identity-full", path))
                        else:
                            print(
                                f"[Retake] Güvenli tam yüz adayı atlandı "
                                f"(kenar {border:.2f}, sınır {max_regional_border:.2f}).", flush=True
                            )
                    except Exception as error:
                        print(f"[Retake] Kimlik üstü tam referans dokusu atlandı: {error}", flush=True)
            if jaw_warp and jaw_scale > 0:
                jaw_candidate = temp_dir / "retake-identity-jaw.png"
                try:
                    shutil.copyfile(identity_fallback, jaw_candidate)
                    reshape_jawline(
                        jaw_candidate, jaw_warp, metadata["faceBounds"]["width"],
                        min(1.25, jaw_scale)
                    )
                    identity_regional_candidates.append(("identity-jaw", jaw_candidate))
                    jaw_candidate_path = jaw_candidate
                except Exception as error:
                    print(f"[Retake] Kimlik üstü çene uyarlaması atlandı: {error}", flush=True)
            # Face-shape twins: the identity-first candidates are built
            # without the head/jaw geometry, so a winner among them kept the
            # photo's own chin and face outline (real GPU job: chin width
            # 0.79 -> 0.81). Give each its reshaped twin: the jaw/chin
            # contour moves to the person's, eyes/nose/mouth stay pinned (the
            # swapper already draws them in the person's proportions). The
            # whole-head scale is NOT used here: it also stretched those
            # features and cost ~0.008 ArcFace on a real photo.
            if has_face_geometry(jaw_warp, jaw_scale):
                if jaw_candidate_path is not None:
                    shape_twins[identity_fallback] = jaw_candidate_path
                for label, source in [item for item in identity_regional_candidates
                                      if item[0] in ("identity-beard", "identity-full")]:
                    twin = temp_dir / f"{source.stem}-shaped.png"
                    try:
                        shutil.copyfile(source, twin)
                        reshape_jawline(twin, jaw_warp, metadata["faceBounds"]["width"], jaw_scale)
                        identity_regional_candidates.append((label, twin))
                        shape_twins[source] = twin
                    except Exception as error:
                        print(f"[Retake] Yüz şekli ikizi atlandı ({label}): {error}", flush=True)

        part_lap("rescue", len(identity_regional_candidates) + (1 if identity_fallback is not None else 0))
        # Select the best verified local identity BEFORE loading diffusion.
        # Rendering head-fit before selecting identity-beard or a shape twin
        # caused the editor to refine a different face than the eventual winner.
        realism = caches.get("realism")
        renders: list[Path] = []
        if not realism or not centroid:
            progress(SCORING_STAGE)
        rescue_candidates = [("head-fit", final_output), ("no-head-warp", pre_geometry_output)]
        if identity_fallback is not None:
            rescue_candidates.append(("identity-only", identity_fallback))
        rescue_candidates.extend(identity_regional_candidates)
        # No "photo-balance" recovery: mixing 35-60% of the original face
        # back into a swapped one ghosts the old brows/expression over the new
        # face and fades a new beard (measured on real photos), which works
        # against identity. The detail gate below ranks instead.
        visible_probes = {}

        def score_visible(paths):
            # Preserve positional correspondence even if an optional candidate
            # cannot be decoded. Invalid image data is never a verified score.
            prepared,indices=[],[]
            values=[None]*len(paths)
            for idx,path in enumerate(paths):
                try:
                    probe = prepare_visible_identity_probe(target_path,path,temp_dir)
                    prepared.append(probe)
                    indices.append(idx)
                    visible_probes[path] = probe
                except (ValueError,OSError,cv2.error):
                    continue
            if prepared:
                for idx,value in zip(indices,measure_identity(prepared)):
                    values[idx]=value
            return values

        probes = [path for _, path in rescue_candidates] + [target_path]
        scores = score_visible(probes)
        # Filter unchanged interiors before selection, not only before blending.
        # This prevents a high ArcFace score on an almost original face winning.
        had_verified_identity = any(value is not None for value in scores[:len(rescue_candidates)])
        if not had_verified_identity:
            raise IdentityVerificationError('Üretilen yüz ArcFace ile doğrulanamadı.')
        gate_failures: dict[int, str] = {}
        for idx, (_, candidate_path) in enumerate(rescue_candidates):
            try:
                if not edit_ok(candidate_path):
                    scores[idx] = None
                    continue
                accepted_detail, detail_reason = check_detail_gate(target_path, candidate_path, metadata["faceBounds"])[:2]
                if not accepted_detail:
                    gate_failures[idx] = detail_reason
            except (ValueError, OSError, cv2.error):
                scores[idx] = None
        # Regional detail is a preference, not a reason to deliver nothing:
        # blurred / over-sharpened candidates are dropped when a verified one
        # passes the gate; otherwise the best identity is kept and labelled.
        if any(scores[idx] is not None and idx not in gate_failures for idx in range(len(rescue_candidates))):
            for idx in gate_failures:
                scores[idx] = None
        elif gate_failures:
            print("Bölgesel ayrıntı kontrolünü geçen aday yok ("
                  + ", ".join(sorted(set(gate_failures.values()))) + "); en iyi kimlik adayı uyarıyla korunuyor.", flush=True)
        before_similarity = scores[-1]
        candidate_scores = scores[:len(rescue_candidates)]
        final_score = candidate_scores[0]
        # A rescue must improve ArcFace similarity meaningfully, not merely
        # win on measurement noise. Keep the smoother main result on ties.
        chosen_index = 0
        best_score = final_score if final_score is not None else -1.0
        for index, value in enumerate(candidate_scores[1:], start=1):
            if value is not None and value > best_score + 0.006:
                chosen_index, best_score = index, value
        # Only an ArcFace near-tie can be settled by regional photographic
        # detail. Measure the actual delivered pixels, not a metadata flag.
        candidate_detail_scores: list[float | None] = []
        for _, candidate_path in rescue_candidates:
            try:
                detail, _ = check_photo_detail(target_path, candidate_path, metadata["faceBounds"])
            except (ValueError, OSError, cv2.error):
                detail = None
            candidate_detail_scores.append(detail)
        # Photographic naturalness of each verified candidate: a regional
        # reference transfer may not win an identity tie by looking edited.
        candidate_naturalness: list[float | None] = []
        for index, (_, candidate_path) in enumerate(rescue_candidates):
            value = None
            if candidate_scores[index] is not None:
                value = final_naturalness(target_path, candidate_path, metadata["faceBounds"]).get("score")
            candidate_naturalness.append(value)
        # Preserve the actual highest verified score, not a chain of near-ties.
        previous = chosen_index
        # Existing full/lower reference composites already carry real texture.
        # Do not replace one with a weaker regional rescue merely for its label.
        effective_labels = [
            ("identity-full" if used_full_face else "identity-beard" if used_lower_face else label)
            if label in ("head-fit", "no-head-warp") else label
            for label, _ in rescue_candidates
        ]
        chosen_index = select_verified_regional_candidate(
            candidate_scores, candidate_detail_scores, effective_labels, chosen_index, candidate_naturalness
        )
        # At the person's photo level, keep the candidate with the most real
        # photographic detail rather than the highest cosine.
        chosen_index = select_sufficient_realism(
            candidate_scores, candidate_detail_scores, chosen_index,
            sufficiency_from_level(identity_report.get("photo_level_similarity")),
            naturalness_scores=candidate_naturalness
        )
        # Compare regional appearance for only a few already measured close
        # candidates. No extra GPU passes and no preference for missing data.
        if real_face:
            level = sufficiency_from_level(identity_report.get('photo_level_similarity'))
            indices = regional_tie_indices(candidate_scores,candidate_detail_scores,chosen_index,level)
            # Reference evidence may not bring back a transfer that looks edited.
            indices = [index for index in indices if index == chosen_index or naturalness_keeps(
                candidate_naturalness[index], candidate_naturalness[chosen_index])]
            if len(indices)>1:
                evidence_scores = {}
                for index in indices:
                    try:
                        _, value = reference_evidence_file(target_path,rescue_candidates[index][1],metadata['faceBounds'],metadata.get('targetLandmarks'),real_face)
                        evidence_scores[index] = value
                    except (ValueError,TypeError,OSError,cv2.error):
                        continue
                chosen_index = choose_regional_evidence(candidate_scores,candidate_detail_scores,chosen_index,evidence_scores,level)
        print("Aday gerçekliği: " + ", ".join(
            f"{label}={'—' if score is None else f'{score:.3f}'}/{'—' if nat is None else f'{nat:.0f}'}"
            for (label, _), score, nat in zip(rescue_candidates, candidate_scores, candidate_naturalness)
        ) + " (ArcFace/gerçeklik).", flush=True)
        twin = shape_twins.get(rescue_candidates[chosen_index][1])
        if twin is not None:
            twin_index = next((i for i, item in enumerate(rescue_candidates) if item[1] == twin), None)
            if twin_index is not None and prefer_shape_twin(
                candidate_scores[chosen_index], candidate_scores[twin_index],
                candidate_naturalness[chosen_index], candidate_naturalness[twin_index]
            ):
                print(f"Yüz şekli referans kişiye uyarlandı: {rescue_candidates[chosen_index][0]} şekilli ikizi seçildi "
                      f"(ArcFace {candidate_scores[chosen_index]:.3f} → {candidate_scores[twin_index]:.3f}).", flush=True)
                chosen_index = twin_index
                shape_twin_status = "applied"
            else:
                shape_twin_status = "kept-unshaped"
        elif rescue_candidates[chosen_index][1] in shape_twins.values():
            shape_twin_status = "applied"
        if candidate_scores[chosen_index] is not None:
            best_score = candidate_scores[chosen_index]
        selected_identity = rescue_candidates[chosen_index][0]
        if chosen_index != previous:
            print(f"[Retake] Verified regional/identity finalist: {selected_identity} (ArcFace={best_score:.4f}).", flush=True)
        if selected_identity not in ('head-fit','no-head-warp'):
            chosen_texture = 'average'
        if selected_identity in ("identity-only", "identity-jaw", "photo-balance"):
            used_lower_face = False
            used_full_face = False
            used_real_face = False
        elif selected_identity == "identity-beard":
            used_lower_face = True
            used_full_face = False
            used_real_face = True
        elif selected_identity == "identity-full":
            used_lower_face = False
            used_full_face = True
            used_real_face = True
        if all(value is None for value in candidate_scores):
            raise NoOpSwapError(noop_text('Hiçbir aday kimlik, anlamlı değişim ve bölgesel fotoğraf ayrıntısı kontrollerinin tamamını geçemedi.'),
                                reason="small-change" if small_change_rejections else "unchanged")
        if final_score is None and best_score < -0.99:
            raise IdentityVerificationError(
                "Üretilen yüz ArcFace ile doğrulanamadı. Kimlik kontrolü olmadan güvenilir sonuç gösterilmiyor."
            )
        if chosen_index > 0:
            print(
                f"Kimlik koruma: {selected_identity} seçildi "
                f"({final_score if final_score is not None else '—'} → {best_score:.3f}).",
                flush=True
            )
            shutil.copyfile(rescue_candidates[chosen_index][1], final_output)
        verified_probe = visible_probes.get(rescue_candidates[chosen_index][1])
        result_similarity = best_score
        reference_level=identity_report.get("photo_level_similarity")
        finish_floor=advance_finishing_floor(None,result_similarity,reference_level,before_similarity)
        used_realism = False
        # Establish a cumulative visual anchor. Optional finishing cannot
        # spend a fresh seam/grain regression allowance at every stage.
        visual_anchor = final_naturalness(target_path, final_output, metadata["faceBounds"])
        visual_current = visual_anchor
        def finishing_reference_fit(path):
            if not real_face:
                return None
            try:
                _, fit = reference_evidence_file(target_path, path, metadata["faceBounds"],
                                                 metadata.get("targetLandmarks"), real_face)
                return fit
            except Exception as error:
                print(f"[Retake] Son düzenleme referans ölçümü atlandı: {type(error).__name__}.", flush=True)
                return None
        appearance_anchor = finishing_reference_fit(final_output)
        appearance_current = appearance_anchor
        finishing_measurements = {}
        def finishing_visual_ok(candidate_path):
            proposed = final_naturalness(target_path, candidate_path, metadata["faceBounds"])
            for baseline in (visual_anchor, visual_current):
                ok, reason = finishing_visual_guard(baseline, proposed)
                if not ok:
                    print(f"[Retake] Son düzenleme görsel kontrolü: {reason}; önceki görüntü korundu.", flush=True)
                    return False
            fit = finishing_reference_fit(candidate_path)
            if not all(reference_appearance_keeps(base, fit) for base in (appearance_anchor, appearance_current)):
                print("[Retake] Son düzenleme sakal/çene referans uyumunu düşürdü; önceki görüntü korundu.", flush=True)
                return False
            finishing_measurements[candidate_path] = (proposed, fit)
            return True
        def advance_visual(candidate_path):
            # Only called after copying a previously verified immutable
            # candidate. Reuse measurements of those exact bytes.
            nonlocal visual_current, appearance_current
            visual_current, appearance_current = finishing_measurements[candidate_path]
            finishing_measurements.clear()
        allow_render = True
        realism_digest = ""
        render_landmarks = None
        render_provenance: dict[Path, str] = {}
        realism_source = "none"
        if centroid and verified_probe is not None:
            # Score-visible probe is immutable opaque RGB including untouched
            # original pixels. The editor must never see hidden matte RGB.
            render_landmarks = metadata.get("targetLandmarks")
            if selected_identity == "head-fit":
                render_landmarks = head_fitted_landmarks(
                    render_landmarks, metadata["faceBounds"], face_width_scale, face_height_scale)
            # R33: search rounds report the same input label the realism
            # finalist would reserve, so Ultra never spends a finalist slot
            # on an input whose seeds are already exhausted.
            try:
                realism_digest = realism_input_digest(verified_probe, metadata["faceBounds"], centroid, render_landmarks)
            except OSError:
                realism_digest = ""
        if realism and centroid and verified_probe is not None:
            progress(REALISM_STAGE)
            seed = metadata.get("realismSeedBase")
            realism_job = caches.get("realism_job")
            if realism_job is not None:
                allow_render = reserve_realism_input(realism_job, verified_probe, metadata["faceBounds"],
                                                     centroid, render_landmarks, seed)
            if allow_render:
                options = {}
                if seed is not None:
                    options["seed_base"] = seed
                if realism_job is not None:
                    options["job_state"] = realism_job
                options["provenance"] = render_provenance
                renders = run_realism(
                    realism, verified_probe, target_path, metadata["faceBounds"], centroid,
                    temp_dir, render_landmarks, **options
                )
            progress(SCORING_STAGE)

        # ArcFace alone can reward an uncanny, waxy, over-sharpened or clipped
        # diffusion face. Retain only candidates that preserve natural cheek
        # microtexture relative to the original FaceFusion composite.
        acceptable_renders: list[Path] = []
        for render_path in renders:
            try:
                accepted, reason = check_render_file(
                    final_output, render_path, metadata["faceBounds"]
                )
            except Exception as error:
                accepted, reason = False, f"kontrol hatası: {error}"
            if accepted:
                accepted, reason, _, _ = check_detail_gate(target_path, render_path, metadata["faceBounds"])
            if accepted:
                acceptable_renders.append(render_path)
            else:
                print(f"Gerçekçilik adayı elendi ({render_path.name}): {reason}.", flush=True)
        acceptable_scores = score_visible(acceptable_renders) if acceptable_renders else []
        realism_ranked = ranked_realism_renders(result_similarity, acceptable_renders, acceptable_scores)
        realism_merge_attempts = 0
        realism_status = ("not-configured" if not realism else "duplicate-input" if not allow_render
                          else "no-output" if not renders
                          else "quality-rejected" if not acceptable_renders
                          else "identity-rejected" if not realism_ranked else "merge-rejected")
        for render_path, render_similarity in realism_ranked:
            realism_merge_attempts += 1
            merged_render = temp_dir / ("retake-verified-realism.png" if realism_merge_attempts == 1
                                        else f"retake-verified-realism-{realism_merge_attempts}.png")
            try:
                shutil.copyfile(final_output,merged_render)
                apply_realism_render(merged_render,render_path)
                merged_score=score_visible([merged_render])[0]
                if (merged_score is not None
                        and merged_score>=finish_floor
                        and check_detail_gate(target_path,merged_render,metadata["faceBounds"])[0]
                        and edit_acceptable(measure_final_face_edit(target_path,merged_render,metadata["faceBounds"]),input_matched)
                        and finishing_visual_ok(merged_render)):
                    shutil.copyfile(merged_render,final_output)
                    print(f"Fotoğraf gerçekçiliği doğrulandı: {result_similarity:.3f} → {merged_score:.3f}.",flush=True)
                    result_similarity=merged_score
                    finish_floor=advance_finishing_floor(finish_floor,result_similarity,reference_level,before_similarity)
                    verified_probe=visible_probes.get(merged_render)
                    used_realism=True
                    realism_status = "accepted"
                    realism_source = render_provenance.get(render_path, "unknown")
                    advance_visual(merged_render)
                    break
                else:
                    print("[Retake] Birleştirilmiş gerçekçilik adayı doğrulanamadı; önceki sonuç korundu.",flush=True)
            except (ValueError,OSError,RuntimeError,cv2.error) as error:
                print(f"[Retake] Gerçekçilik birleştirmesi atlandı: {type(error).__name__}",flush=True)
        if renders and not used_realism:
            listed = ", ".join("—" if value is None else f"{value:.3f}" for value in acceptable_scores)
            print(
                "Fotoğraf gerçekçiliği kullanılmadı: " + realism_status + " "
                f"({listed}; FaceFusion {result_similarity:.3f}).",
                flush=True
            )
        # Optional local NIM finalist candidates. Actual selected pixels, never
        # a model's own claims, must pass identity, texture and edit checks.
        nim_used = ""
        nim_editors = caches.get("nim_editors") or {}
        flux_model = MANAGED_FLUX
        flux_job = caches.get("managed_flux_job")
        flux_budget_spent = (flux_job is not None and flux_job.get("patience", 0) > 0
                             and flux_job.get("fruitless", 0) >= flux_job["patience"])
        flux_withheld = False
        if flux_job is not None and nim_editors.get(flux_model) == 0 and (flux_budget_spent or not claim_flux_attempt(flux_job)):
            if flux_budget_spent and not flux_job.get("stop"):
                flux_job["stop"] = "no-gain"
                print(f"[NIM] FLUX: {flux_job['fruitless']} çalıştırma üst üste kazanım yok; bu işte durduruldu.", flush=True)
            nim_editors = {model: port for model, port in nim_editors.items() if model != flux_model}
            flux_withheld = True
        flux_launched_here = flux_job is not None and nim_editors.get(flux_model) == 0
        # R40: a configured FLUX that this job stopped is not "not-configured"
        # (a production report said so after 3 launches in the same job).
        flux_status = withheld_flux_status(flux_model in nim_editors, flux_withheld, flux_budget_spent)
        flux_delta = None
        flux_detail_delta = None
        flux_strength = None
        flux_blend_mode = ''
        flux_skin_gain = None
        flux_diagnostic_rank = None
        if nim_editors and centroid:
            nim_candidates = []
            try:
                base_detail, _ = check_photo_detail(target_path, final_output, metadata['faceBounds'])
            except Exception:
                base_detail = None
            base_appearance = None
            if real_face:
                try:
                    _, base_appearance = reference_evidence_file(target_path, final_output, metadata["faceBounds"], metadata.get("targetLandmarks"), real_face)
                except Exception as error:
                    print(f"[NIM] Alt yüz referans ölçümü kullanılamadı: {type(error).__name__}", flush=True)
            for index, (model, port) in enumerate(nim_editors.items()):
                try:
                    # The managed editor shares the GPU with ArcFace. Free
                    # the scorer before model load; scoring restarts lazily.
                    if model == MANAGED_FLUX and port == 0:
                        release_identity_scorer()
                    editor_started = time.monotonic()
                    try:
                        path = candidate_from_editor(model, port, final_output, portrait_refs, metadata["faceBounds"], temp_dir / f"nim-{index}.png",
                                                 **({"extra_strengths": (.025, .05, .10, .20, .50), "texture_strengths": (.25,.50)} if model == flux_model else {}))
                    finally:
                        note_flux_time(flux_job, model == flux_model and port == 0, editor_started)
                    if model == flux_model and port == 0 and flux_job is not None:
                        note_flux_success(flux_job)
                    alternatives = [(path, .35, "rgb")]
                    if model == flux_model:
                        alternatives.extend((path.with_name(f"{path.stem}-{round(strength*100)}{path.suffix}"), strength, "rgb") for strength in (.025, .05, .10, .20, .50))
                        alternatives.extend((path.with_name(f"{path.stem}-texture-{round(strength*100)}{path.suffix}"), strength, "texture") for strength in (.25,.50))
                        flux_status = "quality-rejected"
                    measured = []
                    base_pixels = cv2.imread(str(final_output),cv2.IMREAD_UNCHANGED)
                    seen_payloads = set()
                    for candidate, strength, blend_mode in alternatives:
                        if not candidate.is_file():
                            continue
                        candidate_pixels = cv2.imread(str(candidate),cv2.IMREAD_UNCHANGED)
                        if candidate_pixels is None or (base_pixels is not None and np.array_equal(candidate_pixels,base_pixels)):
                            continue
                        fingerprint = hashlib.sha256(candidate_pixels.tobytes()).digest()
                        if fingerprint in seen_payloads:
                            continue
                        seen_payloads.add(fingerprint)
                        acceptable, reason = check_render_file(final_output, candidate, metadata["faceBounds"])
                        if not acceptable or not check_detail_gate(target_path, candidate, metadata["faceBounds"])[0] or not edit_acceptable(measure_final_face_edit(target_path, candidate, metadata["faceBounds"]), input_matched):
                            continue
                        if base_appearance is not None:
                            try:
                                _, candidate_appearance = reference_evidence_file(target_path, candidate, metadata["faceBounds"], metadata.get("targetLandmarks"), real_face)
                            except Exception:
                                candidate_appearance = None
                            if not reference_appearance_keeps(base_appearance, candidate_appearance):
                                print(f"[NIM] {model}: referans alt yüz uyumu korunamadı; aday elendi.", flush=True)
                                continue
                        detail, _ = check_photo_detail(target_path, candidate, metadata["faceBounds"])
                        skin_gain = interior_texture_gain(target_path,final_output,candidate,metadata["faceBounds"]) if blend_mode == "texture" else None
                        measured.append((candidate, strength, detail, blend_mode, skin_gain))
                    if not measured:
                        print(f"[NIM] {model}: kalite kontrolünden geçmedi.", flush=True)
                        continue
                    values = score_visible([row[0] for row in measured])
                    for (candidate, strength, detail, blend_mode, skin_gain), value in zip(measured, values):
                        if value is None:
                            continue
                        delta = value - result_similarity
                        detail_delta = detail - base_detail if detail is not None and base_detail is not None else None
                        identity_ok = (value >= finish_floor
                                       and delta >= -ULTRA_REALISM_TIE_LOSS)
                        diagnostic_rank = (identity_ok, editor_quality_rank(delta, detail_delta, skin_gain))
                        if model == flux_model and (flux_diagnostic_rank is None or diagnostic_rank > flux_diagnostic_rank):
                            flux_diagnostic_rank = diagnostic_rank
                            flux_delta, flux_detail_delta, flux_strength = delta, detail_delta, strength
                            flux_blend_mode = blend_mode
                            flux_skin_gain = skin_gain
                            flux_status = "identity-loss" if delta < -ULTRA_REALISM_TIE_LOSS or value < finish_floor else "detail-gain-insufficient"
                        if identity_ok and (
                            delta > .001 or (detail_delta is not None and detail_delta > .06)
                            or (skin_gain is not None and skin_gain > .05 and detail_delta is not None and detail_delta >= -.01)
                        ):
                            if finishing_visual_ok(candidate):
                                nim_candidates.append((value, detail or 0., model, candidate, strength, delta, detail_delta, blend_mode, skin_gain))
                    if model == flux_model and flux_delta is None:
                        flux_status = "identity-unmeasured"
                except ManagedFluxError as error:
                    flux_status = "worker-error"
                    if flux_job is not None:
                        note_flux_failure(flux_job, error)
                except Exception as error:
                    if model == flux_model:
                        flux_status = "worker-error"
                    print(f"[NIM] {model}: yerel aday kullanılamadı ({type(error).__name__}).", flush=True)
            if nim_candidates:
                result_similarity, _, nim_used, path, strength, delta, detail_delta, blend_mode, skin_gain = select_editor_candidate(nim_candidates, ULTRA_REALISM_TIE_LOSS)
                shutil.copyfile(path, final_output)
                verified_probe=visible_probes.get(path)
                finish_floor=advance_finishing_floor(finish_floor,result_similarity,reference_level,before_similarity)
                if nim_used == flux_model:
                    flux_status = "accepted"
                    flux_delta, flux_detail_delta, flux_strength = delta, detail_delta, strength
                    flux_blend_mode = blend_mode
                    flux_skin_gain = skin_gain
                elif any(row[2] == flux_model for row in nim_candidates):
                    flux_status = "candidate-not-selected"
                advance_visual(path)
                print(f"[NIM] Ölçümlerle kabul edilen yerel aday: {nim_used}", flush=True)
        if flux_launched_here and centroid:
            note_flux_outcome(flux_job, flux_status)
        portrait = caches.get("portrait_edit")
        portrait_used = False
        if (portrait is not None and flux_job is not None and flux_job["failure"]
                and (caches.get("nim_editors") or {}).get(MANAGED_FLUX) == 0
                and portrait.provider == MANAGED_FLUX and portrait.status == "not-attempted"
                and not claim_flux_attempt(flux_job)):
            portrait.status = "worker-skipped"
        if portrait is not None and centroid and metadata.get("targetLandmarks"):
            try:
                portrait_original = cv2.imread(str(target_path))
                flux_launch = portrait.provider == MANAGED_FLUX and portrait.status == "not-attempted"
                if flux_launch:
                    release_identity_scorer()
                portrait_started = time.monotonic()
                try:
                    portrait.prepare(portrait_original, portrait_refs, metadata["faceBounds"])
                finally:
                    note_flux_time(flux_job, flux_launch, portrait_started)
                if flux_launch and portrait.proposal is not None and flux_job is not None:
                    note_flux_success(flux_job)
                if portrait.proposal is not None:
                    baseline = cv2.imread(str(final_output), cv2.IMREAD_UNCHANGED)
                    pixels = portrait.composite(baseline, metadata["targetLandmarks"],
                                                portrait_original, metadata.get("portraitNativeScale", 1.0))
                    bounds = metadata["faceBounds"]
                    candidates = []
                    for strength, proposal in local_portrait_candidates(
                            baseline, pixels, local=portrait.provider != "OpenAI"):
                        candidate = temp_dir / f"portrait-guided-{round(strength*100)}.png"
                        if not cv2.imwrite(str(candidate), proposal):
                            raise OSError("Portre adayı kaydedilemedi.")
                        if (check_render_file(final_output, candidate, bounds)[0]
                                and check_detail_gate(target_path, candidate, bounds)[0]
                                and edit_acceptable(measure_final_face_edit(target_path, candidate, bounds), input_matched)
                                and finishing_visual_ok(candidate)):
                            candidates.append((candidate, strength))
                    # Batch ArcFace on immutable alternatives, all made from
                    # the same baseline. No extra model generation or GPU pass.
                    accepted = []
                    if candidates:
                        values = score_visible([path for path, _ in candidates])
                        previous = visual_current.get("score")
                        for (candidate, strength), value in zip(candidates, values):
                            natural = finishing_measurements[candidate][0].get("score")
                            improved = (value is not None and (value > result_similarity + .001
                                        or (previous is not None and natural is not None and natural > previous + 1)))
                            if improved and value >= max(finish_floor, result_similarity - ULTRA_REALISM_TIE_LOSS):
                                accepted.append((candidate, value, natural, strength))
                    selected = select_portrait_candidate(accepted)
                    if selected:
                        candidate, value, _, strength = selected
                        shutil.copyfile(candidate, final_output)
                        verified_probe = visible_probes.get(candidate)
                        result_similarity = value
                        finish_floor = advance_finishing_floor(finish_floor, value, reference_level, before_similarity)
                        advance_visual(candidate)
                        portrait_used = True
                        portrait.status = "finalist-not-selected"
                        print(f"[Retake] Portre adayının doğrulanmış aktarım gücü: {strength:.2f}", flush=True)
            except ManagedFluxError as error:
                if flux_job is not None:
                    note_flux_failure(flux_job, error)
            except Exception as error:
                print(f"[Retake] Portre adayı atlandı ({type(error).__name__}).", flush=True)
        # R26: regional native texture corrections are attempted only on
        # expensive finalists (not every grid pass). Both skin and lower face
        # proposals retain original geometry and existing matte pixels.
        texture_status = {"skin": "not-attempted", "lower": "not-attempted"}
        # R48: these finishes cost no model generation (a measured luminance
        # gain and one ArcFace probe). They were Max-only, so the Standard
        # identity pass of a redraw kept its smoothed skin (14 Dec padel:
        # grain 73, native skin "not-attempted"). Run them on every depth's
        # finalist pass; search rounds still skip them.
        finalist_pass = bool(realism or nim_editors or portrait is not None or caches.get("visual_refinement"))
        if centroid and finalist_pass:
            for region in ("skin", "lower"):
                try:
                    baseline_grain=visual_current.get("checks",{}).get("grain")
                    if region=="skin" and (baseline_grain is None or baseline_grain>=90):
                        texture_status[region]="not-needed"
                        continue
                    base_pixels=cv2.imread(str(final_output),cv2.IMREAD_UNCHANGED)
                    original_pixels=cv2.imread(str(target_path),cv2.IMREAD_COLOR)
                    pixels=native_texture_candidate(original_pixels,base_pixels,metadata["faceBounds"],region)
                    if pixels is None:
                        texture_status[region]="insufficient-evidence"
                        continue
                    texture_path=temp_dir/f"r26-native-{region}.png"
                    if not cv2.imwrite(str(texture_path),pixels):
                        raise OSError("texture candidate write failed")
                    texture_status[region]="quality-rejected"
                    if not check_detail_gate(target_path,texture_path,metadata["faceBounds"])[0] or not finishing_visual_ok(texture_path):
                        continue
                    proposal, fit=finishing_measurements[texture_path]
                    grain=proposal.get("checks",{}).get("grain")
                    improved=(grain is not None and baseline_grain is not None and grain>=baseline_grain+1)
                    if region=="lower" and fit is not None and appearance_current is not None:
                        improved=fit>=appearance_current+.003 or (improved and fit>=appearance_current-.001)
                    elif region=="lower":
                        improved=False
                    if not improved:
                        continue
                    texture_score=score_visible([texture_path])[0]
                    if texture_score is None or texture_score<max(finish_floor,result_similarity-.002):
                        texture_status[region]="identity-rejected"
                        continue
                    shutil.copyfile(texture_path,final_output)
                    verified_probe=visible_probes.get(texture_path)
                    result_similarity=texture_score
                    finish_floor=advance_finishing_floor(finish_floor,texture_score,reference_level,before_similarity)
                    advance_visual(texture_path)
                    texture_status[region]="accepted"
                except Exception as error:
                    texture_status[region]="error"
                    print(f"[Retake] Native texture skipped: {type(error).__name__}",flush=True)

        # Shared local proposal tournament: compare immutable strengths on
        # the actual delivered pixels, then batch the surviving ArcFace probes.
        def measured_finish(base, proposal, label, gain, minimum_gain):
            candidates = []
            # R49: say which gate stopped the proposal (r48 reported every
            # rejection as "visual-rejected", gain too small included).
            reasons = set()
            for strength, pixels in finishing_variants(base, proposal):
                path = temp_dir / f"r31-{label}-{round(strength*100)}.png"
                if not cv2.imwrite(str(path), pixels):
                    raise OSError("finishing candidate write failed")
                if not check_detail_gate(target_path,path,metadata["faceBounds"])[0]:
                    reasons.add("detail-rejected")
                    continue
                if not finishing_visual_ok(path):
                    reasons.add("visual-rejected")
                    continue
                improvement = gain(path,strength)
                if improvement is not None and improvement >= minimum_gain:
                    candidates.append((path,strength,improvement))
                else:
                    reasons.add("gain-insufficient")
            if not candidates:
                status = next((reason for reason in ("gain-insufficient", "visual-rejected", "detail-rejected")
                               if reason in reasons), "insufficient-evidence")
                return None,status
            values = score_visible([row[0] for row in candidates])
            winner = select_measured_finish([(*row,value) for row,value in zip(candidates,values)],
                                            finish_floor,result_similarity,minimum_gain=minimum_gain)
            return winner, "applied" if winner else "identity-rejected"

        # R48: the face's own fine grain, scaled back to the photo's
        # face/surround relation (the swap smooths it; padel: grain 73).
        # Same tournament as tone: three strengths, visual and identity gates.
        grain_status = "not-attempted"
        grain_report: dict[str, float] = {}
        grain_seen: list[float] = []
        grain_before = visual_current.get("checks", {}).get("grain")
        if centroid and finalist_pass and grain_before is not None:
            if grain_before >= 90:
                grain_status = "not-needed"
            else:
                try:
                    base = cv2.imread(str(final_output), cv2.IMREAD_UNCHANGED)
                    # R49: a redraw target is a generated face: never smooth toward it.
                    keep_texture = metadata.get("redrawPolish") is True
                    pixels = grain_match_candidate(cv2.imread(str(target_path)), base, metadata["faceBounds"],
                                                   allow_smoothing=not keep_texture, report=grain_report)
                    def grain_gain(path, _strength):
                        after = finishing_measurements[path][0].get("checks", {}).get("grain")
                        if after is None:
                            return None
                        grain_seen.append(after - grain_before)
                        return after - grain_before
                    winner, grain_status = measured_finish(base, pixels, "grain", grain_gain, 2.)
                    # R50: padel r49 (want 0.82): the swapped face was grainier
                    # than the FLUX drawing, not smoother. That is kept, and
                    # said so, instead of "difference too small".
                    if pixels is None and keep_texture and isinstance(grain_report.get("want"), float) and grain_report["want"] < 1:
                        grain_status = "kept-texture"
                    if winner:
                        path, strength, _, value = winner
                        shutil.copyfile(path, final_output)
                        advance_visual(path)
                        result_similarity = value
                        verified_probe = visible_probes.get(path)
                        finish_floor = advance_finishing_floor(finish_floor, value, reference_level, before_similarity)
                        print(f"[Retake] Cilt greni doğrulanmış güç: {strength:.2f}", flush=True)
                except Exception as error:
                    grain_status = "error"
                    print(f"[Retake] Cilt greni adayı atlandı: {type(error).__name__}", flush=True)

        tone_status = "not-attempted"
        tone_drift = "v1;status=not-attempted"
        tone_before = visual_current.get("checks", {}).get("tone")
        # R100: operator flag for the full measured drift; default partial (×0.75, ±5).
        tone_full = os.environ.get("RETAKE_TONE_FULL_MATCH") == "1"
        tone_mode_used = "full" if tone_full else "partial"
        scene_tone_on = scene_tone_enabled()
        scene_tone_mode = scene_tone_reason = None
        scene_tone = scene_tone_header(scene_tone_on)
        tone_eligible = bool(centroid and (metadata.get("qualityDepth") == "max" or finalist_pass)
                             and tone_before is not None and tone_before < 82)
        if scene_tone_on and tone_eligible:
            # R123 (opt-in, RETAKE_SCENE_TONE=1): the photo's scene profile picks
            # the face-only tone step's setting, or skips it.
            try:
                scene_tone_mode, scene_tone_reason, scene_factor, scene_cap = scene_tone_settings(
                    cv2.imread(str(target_path), cv2.IMREAD_COLOR), metadata["faceBounds"],
                    tone_mode_used == "full")
            except Exception as error:
                scene_tone_mode = None
                scene_tone = scene_tone_header(True, status=f"error:{type(error).__name__}")[:60]
            if scene_tone_mode == "skip":
                tone_eligible = False
                tone_status = "scene-skip"
                tone_mode_used = "skip"
            elif scene_tone_mode is not None:
                tone_mode_used = scene_tone_mode
        elif scene_tone_on:
            scene_tone = scene_tone_header(True, status="not-eligible")
        if tone_eligible:
            # R123 may have changed the mode; otherwise this is the operator's setting.
            tone_full = tone_mode_used == "full"
            tone_factor, tone_cap = (TONE_FULL_FACTOR, TONE_FULL_CAP) if tone_full else (TONE_FACTOR, TONE_CAP)
            drift_before = None
            try:
                base = cv2.imread(str(final_output), cv2.IMREAD_UNCHANGED)
                tone_photo = cv2.imread(str(target_path))
                try:
                    drift_before = face_tone_drift(tone_photo, base, metadata["faceBounds"])
                except Exception:
                    drift_before = None
                pixels = face_tone_candidate(tone_photo, base, metadata["faceBounds"], tone_factor, tone_cap)
                def tone_gain(path, _strength):
                    after = finishing_measurements[path][0].get("checks",{}).get("tone")
                    return None if after is None else after-tone_before
                winner,tone_status = measured_finish(base,pixels,"tone",tone_gain,2.)
                if winner:
                    path,strength,_,value = winner
                    shutil.copyfile(path,final_output)
                    advance_visual(path)
                    result_similarity = value
                    verified_probe = visible_probes.get(path)
                    finish_floor = advance_finishing_floor(finish_floor,value,reference_level,before_similarity)
                    print(f"[Retake] Ten tonu doğrulanmış güç: {strength:.2f}",flush=True)
            except Exception as error:
                tone_status = "error"
                print(f"[Retake] Ten tonu adayı atlandı: {type(error).__name__}", flush=True)
            try:
                drift_after = face_tone_drift(cv2.imread(str(target_path)),
                                              cv2.imread(str(final_output), cv2.IMREAD_UNCHANGED),
                                              metadata["faceBounds"])
                tone_drift = tone_drift_header(drift_before, drift_after, tone_factor, tone_cap)
            except Exception as error:
                tone_drift = f"v1;status=error:{type(error).__name__}"
        if scene_tone_mode is not None:
            scene_tone = scene_tone_header(True, scene_tone_mode, scene_tone_reason, tone_status)

        # R128: identity change of every accepted restoration from the photo's
        # own pixels (eyes, mouth, gaze, lips, beard, self-correction). The
        # shared floor already bounds the loss; this makes it visible.
        restoration_audit: list = []
        mouth_status = "not-attempted"
        mouth_alignment = "v1;status=unmeasured:no-landmarks"
        if centroid and metadata.get("targetLandmarks"):
            try:
                source = cv2.imread(str(target_path), cv2.IMREAD_COLOR)
                baseline = cv2.imread(str(final_output), cv2.IMREAD_UNCHANGED)
                try:
                    # R98: report only, measured on the pixels R27 judges.
                    mouth_alignment = mouth_alignment_header(
                        source, baseline, metadata["targetLandmarks"], float(metadata["faceBounds"]["width"]))
                except Exception as error:
                    mouth_alignment = f"v1;status=error:{type(error).__name__}"
                pixels, mouth_status = open_mouth_candidate(
                    source, baseline, metadata["targetLandmarks"], metadata["faceBounds"]["width"],
                    anchor_align=os.environ.get("RETAKE_MOUTH_ANCHOR_ALIGN") == "1")
                if pixels is not None:
                    # Each proposal is a bounded fraction of the verified
                    # source-interior restoration, not a new face or mesh.
                    winner,mouth_status = measured_finish(baseline,pixels,"mouth",
                                                         lambda _path,strength:strength,.35)
                    if winner:
                        path,strength,_,value = winner
                        shutil.copyfile(path,final_output)
                        advance_visual(path)
                        restoration_audit.append(("mouth", result_similarity, value))
                        result_similarity = value
                        verified_probe = visible_probes.get(path)
                        finish_floor = advance_finishing_floor(finish_floor,value,reference_level,before_similarity)
                        print(f"[Retake] Ağız içi doğrulanmış güç: {strength:.2f}",flush=True)
            except Exception as error:
                mouth_status = "error"
                print(f"[Retake] Ağız açıklığı adayı atlandı: {type(error).__name__}", flush=True)

        # R44: lids the swap lowered get the photo's own eye opening back,
        # verified like the mouth (identity floor, detail and visual gates).
        eye_status = "not-attempted"
        eye_height = "v1;status=unmeasured:no-landmarks"
        if centroid and metadata.get("targetLandmarks"):
            try:
                source = cv2.imread(str(target_path), cv2.IMREAD_COLOR)
                baseline = cv2.imread(str(final_output), cv2.IMREAD_UNCHANGED)
                # R97: report-only opening height (row count) beside the R44
                # contrast check; it decides only with RETAKE_EYE_HEIGHT_TRIGGER=1.
                try:
                    eye_height = eye_height_header(
                        source, baseline, metadata["targetLandmarks"], float(metadata["faceBounds"]["width"]))
                except Exception as error:
                    eye_height = f"v1;status=error:{type(error).__name__}"[:60]
                pixels, eye_status, lowered = open_eye_candidate(
                    source, baseline, metadata["targetLandmarks"], metadata["faceBounds"]["width"],
                    height_trigger=os.environ.get("RETAKE_EYE_HEIGHT_TRIGGER") == "1")
                if pixels is not None:
                    eye_before = eye_open_ratio(source, baseline, metadata["targetLandmarks"], lowered)
                    def eye_gain(path, _strength):
                        after = eye_open_ratio(source, cv2.imread(str(path), cv2.IMREAD_UNCHANGED),
                                               metadata["targetLandmarks"], lowered)
                        return None if after is None or eye_before is None else after - eye_before
                    winner, eye_status = measured_finish(baseline, pixels, "eyes", eye_gain, EYE_MIN_GAIN)
                    if winner:
                        path,strength,_,value = winner
                        shutil.copyfile(path,final_output)
                        advance_visual(path)
                        restoration_audit.append(("eyes", result_similarity, value))
                        result_similarity = value
                        verified_probe = visible_probes.get(path)
                        finish_floor = advance_finishing_floor(finish_floor,value,reference_level,before_similarity)
                        print(f"[Retake] Göz açıklığı doğrulanmış güç: {strength:.2f}", flush=True)
            except Exception as error:
                eye_status = "error"
                print(f"[Retake] Göz açıklığı adayı atlandı: {type(error).__name__}", flush=True)

        # R120 (opt-in, RETAKE_GAZE_REPAIR=1): where the iris/pupil moved
        # (R107), the photo's own eye interior is proposed back; the gaze
        # direction comes from the photo, nothing is drawn. Same tournament.
        gaze_repair = "off"
        if centroid and metadata.get("targetLandmarks") and os.environ.get("RETAKE_GAZE_REPAIR") == "1":
            try:
                source = cv2.imread(str(target_path), cv2.IMREAD_COLOR)
                baseline = cv2.imread(str(final_output), cv2.IMREAD_UNCHANGED)
                marks = metadata["targetLandmarks"]
                pixels, gaze_repair, moved = gaze_restore_candidate(
                    source, baseline, marks, metadata["faceBounds"]["width"])
                if pixels is not None:
                    gaze_before = gaze_shift_amount(source, baseline, marks, moved)

                    def gaze_gain(path, _strength):
                        after = gaze_shift_amount(source, cv2.imread(str(path), cv2.IMREAD_UNCHANGED), marks, moved)
                        return None if after is None or gaze_before is None else gaze_before - after
                    winner, gaze_repair = measured_finish(baseline, pixels, "gaze", gaze_gain, GAZE_MIN_GAIN)
                    if winner:
                        path, strength, _, value = winner
                        shutil.copyfile(path, final_output)
                        advance_visual(path)
                        restoration_audit.append(("gaze", result_similarity, value))
                        result_similarity = value
                        verified_probe = visible_probes.get(path)
                        finish_floor = advance_finishing_floor(finish_floor, value, reference_level, before_similarity)
                        print(f"[Retake] Bakış doğrulanmış güç: {strength:.2f}", flush=True)
            except Exception as error:
                gaze_repair = "error"
                print(f"[Retake] Bakış onarımı atlandı: {type(error).__name__}", flush=True)

        # R121 (opt-in, RETAKE_LIP_REPAIR=1): lips (and teeth the photo shows)
        # get the photo's own tone relation to the skin back; the opening is
        # never moved or filled, hidden teeth are never made. Same tournament.
        lip_repair = "off"
        if centroid and metadata.get("targetLandmarks") and os.environ.get("RETAKE_LIP_REPAIR") == "1":
            try:
                source = cv2.imread(str(target_path), cv2.IMREAD_COLOR)
                baseline = cv2.imread(str(final_output), cv2.IMREAD_UNCHANGED)
                marks = metadata["targetLandmarks"]
                pixels, lip_repair = lip_tone_candidate(source, baseline, marks, metadata["faceBounds"]["width"])
                if pixels is not None:
                    lip_before = lip_tone_deviation(source, baseline, marks)

                    def lip_gain(path, _strength):
                        after = lip_tone_deviation(source, cv2.imread(str(path), cv2.IMREAD_UNCHANGED), marks)
                        return None if after is None or lip_before is None else lip_before - after
                    winner, lip_repair = measured_finish(baseline, pixels, "lips", lip_gain, LIP_MIN_GAIN)
                    if winner:
                        path, strength, _, value = winner
                        shutil.copyfile(path, final_output)
                        advance_visual(path)
                        restoration_audit.append(("lips", result_similarity, value))
                        result_similarity = value
                        verified_probe = visible_probes.get(path)
                        finish_floor = advance_finishing_floor(finish_floor, value, reference_level, before_similarity)
                        print(f"[Retake] Dudak/diş tonu doğrulanmış güç: {strength:.2f}", flush=True)
            except Exception as error:
                lip_repair = "error"
                print(f"[Retake] Dudak tonu onarımı atlandı: {type(error).__name__}", flush=True)

        # R122 (opt-in, RETAKE_BEARD_REPAIR=1): a beard clearly lighter than
        # the person's own gets its hair-like pixels darkened; bare skin and
        # colour stay, a smoothed beard or a flattening proposal is refused
        # (no dark flat patch). Same tournament.
        beard_repair = "off"
        if centroid and metadata.get("targetLandmarks") and os.environ.get("RETAKE_BEARD_REPAIR") == "1":
            try:
                try:
                    from .retake_appearance import beard_repair_candidate, beard_gap, BEARD_MIN_GAIN
                except ImportError:
                    from retake_appearance import beard_repair_candidate, beard_gap, BEARD_MIN_GAIN
                source = cv2.imread(str(target_path), cv2.IMREAD_COLOR)
                baseline = cv2.imread(str(final_output), cv2.IMREAD_UNCHANGED)
                marks, width = metadata["targetLandmarks"], float(metadata["faceBounds"]["width"])
                person = beard["offset"] if beard else None
                pixels, beard_repair = beard_repair_candidate(source, baseline, marks, width, person)
                if pixels is not None:
                    gap_before = beard_gap(source, baseline, marks, width, person)

                    def beard_gain(path, _strength):
                        after = beard_gap(source, cv2.imread(str(path), cv2.IMREAD_UNCHANGED), marks, width, person)
                        return None if after is None or gap_before is None else gap_before - after
                    winner, beard_repair = measured_finish(baseline, pixels, "beard", beard_gain, BEARD_MIN_GAIN)
                    if winner:
                        path, strength, _, value = winner
                        shutil.copyfile(path, final_output)
                        advance_visual(path)
                        restoration_audit.append(("beard", result_similarity, value))
                        result_similarity = value
                        verified_probe = visible_probes.get(path)
                        finish_floor = advance_finishing_floor(finish_floor, value, reference_level, before_similarity)
                        print(f"[Retake] Sakal tonu doğrulanmış güç: {strength:.2f}", flush=True)
            except Exception as error:
                beard_repair = "error"
                print(f"[Retake] Sakal onarımı atlandı: {type(error).__name__}", flush=True)

        # R119 (opt-in, RETAKE_SELF_CORRECTION=1): one extra pass for a defect a
        # newer measurement still sees but the step's own trigger missed. Only
        # the eye (R97 height trigger) and mouth (R98 alignment) steps can run;
        # same tournament, gates and identity floor. At most one pass.
        # R129: with RETAKE_SELF_CORRECTION_REGIONS=1 one pass per region;
        # a winner that worsens its neighbour (eyes -> gaze, mouth -> lips) is
        # not applied; no new pass starts past the time budget.
        self_correction_run = "off"
        if centroid and metadata.get("targetLandmarks") and self_correction_enabled():
            try:
                retry = executable_retries({
                    "X-Retake-Eye-Height": eye_height, "X-Retake-Eye-Opening": eye_status,
                    "X-Retake-Mouth-Alignment": mouth_alignment, "X-Retake-Mouth-Preservation": mouth_status},
                    self_correction_regions_enabled())
                correction_budget = self_correction_budget()
                correction_started = time.monotonic()
                correction_results: list = []
                for step in retry:
                    if time.monotonic() - correction_started > correction_budget:
                        correction_results.append((step, "budget-skipped"))
                        continue
                    result = "no-candidate"
                    source = cv2.imread(str(target_path), cv2.IMREAD_COLOR)
                    baseline = cv2.imread(str(final_output), cv2.IMREAD_UNCHANGED)
                    marks, width = metadata["targetLandmarks"], metadata["faceBounds"]["width"]
                    winner = None
                    if step == "eyes":
                        pixels, _status, lowered = open_eye_candidate(source, baseline, marks, width, height_trigger=True)
                        if pixels is not None:
                            before = eye_open_ratio(source, baseline, marks, lowered)

                            def retry_gain(path, _strength):
                                after = eye_open_ratio(source, cv2.imread(str(path), cv2.IMREAD_UNCHANGED), marks, lowered)
                                return None if after is None or before is None else after - before
                            winner, result = measured_finish(baseline, pixels, "sc-eyes", retry_gain, EYE_MIN_GAIN)
                    else:
                        pixels, _status = open_mouth_candidate(source, baseline, marks, width, anchor_align=True)
                        if pixels is not None:
                            winner, result = measured_finish(baseline, pixels, "sc-mouth",
                                                             lambda _path, strength: strength, .35)
                    if winner:
                        # R129 cross-region guard, measured on the winning pixels.
                        proposal = cv2.imread(str(winner[0]), cv2.IMREAD_UNCHANGED)
                        if step == "eyes":
                            both = ("eye_r", "eye_l")
                            regressed = side_regressed(gaze_shift_amount(source, baseline, marks, both),
                                                       gaze_shift_amount(source, proposal, marks, both), GAZE_MIN_GAIN)
                        else:
                            regressed = side_regressed(lip_tone_deviation(source, baseline, marks),
                                                       lip_tone_deviation(source, proposal, marks), LIP_MIN_GAIN)
                        if regressed:
                            result = "side-regressed-" + SIDE_CHECK[step]
                            winner = None
                    if winner:
                        path, strength, _, value = winner
                        shutil.copyfile(path, final_output)
                        advance_visual(path)
                        restoration_audit.append(("self", result_similarity, value))
                        result_similarity = value
                        verified_probe = visible_probes.get(path)
                        finish_floor = advance_finishing_floor(finish_floor, value, reference_level, before_similarity)
                        print(f"[Retake] Öz düzeltme ek turu ({step}) doğrulandı: güç {strength:.2f}", flush=True)
                    correction_results.append((step, result))
                self_correction_run = regions_run_header(
                    correction_results, round((time.monotonic() - correction_started) * 1000), correction_budget)
            except Exception as error:
                self_correction_run = f"v1;status=error:{type(error).__name__}"[:60]

        # Finest features (v24): eyes and lashes, brows, lips, nose tip and
        # teeth are measured one by one on the target mesh against the photo.
        # A soft feature gets its own detail back, a ringing one is softened
        # and a lost catchlight returns from the photo's light. Kept only if
        # ArcFace and the regional detail gate verify the delivered pixels.
        # Do not allow a chain of optional finishing steps to each spend an
        # independent identity loss allowance.
        fine_report: dict[str, Any] = {"status": "no-mesh"}
        fine_decision = "no-mesh"
        if metadata.get("targetLandmarks") and centroid:
            fine_path = temp_dir / "retake-fine-features.png"
            try:
                fine_report = refine_fine_features_file(
                    target_path, final_output, fine_path, metadata["faceBounds"], metadata["targetLandmarks"]
                )
                fine_score = None
                gate_passed = False
                if fine_report.get("status") == "applied":
                    gate_passed = check_detail_gate(target_path, fine_path, metadata["faceBounds"])[0]
                    if gate_passed:
                        fine_score = score_visible([fine_path])[0]
                accepted_fine, fine_decision = accept_fine_refinement(
                    fine_report, fine_score, result_similarity, gate_passed
                )
                if accepted_fine and fine_score < finish_floor:
                    accepted_fine, fine_decision = False, "identity-loss"
                if accepted_fine and not finishing_visual_ok(fine_path):
                    accepted_fine, fine_decision = False, "visual-regression"
                if accepted_fine:
                    shutil.copyfile(fine_path, final_output)
                    advance_visual(fine_path)
                    result_similarity = fine_score
                    finish_floor=advance_finishing_floor(finish_floor,result_similarity,reference_level,before_similarity)
                    verified_probe=visible_probes.get(fine_path)
                    fine_report["delivered_quality"] = fine_report.get("quality_after")
                elif fine_report.get("quality_before") is not None:
                    fine_report["delivered_quality"] = fine_report.get("quality_before")
                fine_report = delivered_fine_report(fine_report, accepted_fine)
                print(
                    f"[Retake] İnce bölgeler: karar={fine_decision}; "
                    f"oranlar={describe_fine_report(fine_report) or '—'}; "
                    f"göz ışığı={fine_report.get('catchlights', {})}; "
                    f"göz akı={fine_report.get('sclera', {})}; "
                    f"kalite {fine_report.get('quality_before', '—')} → {fine_report.get('quality_after', '—')}"
                    + (f"; ArcFace={fine_score:.3f}" if fine_score is not None else "") + ".",
                    flush=True
                )
            except Exception as error:  # finishing is optional: keep the verified result
                fine_report, fine_decision = {"status": "error"}, "error"
                print(f"[Retake] İnce bölge iyileştirmesi atlandı: {error}", flush=True)

        # An ink-like one-pixel face outline can survive the global ArcFace
        # gate. Attempt a narrow, local cleanup on the existing face matte,
        # then keep it only if ArcFace still verifies the same identity.
        rim_cleaned = False
        rim_decision = "not-examined"
        rim_stats: dict[str, Any] | None = None
        rim_candidate = temp_dir / "retake-rim-clean.png"
        try:
            rim_stats = repair_dark_rim_file(
                target_path, final_output, rim_candidate, metadata["faceBounds"]
            )
            # Production v21 returned the old visible outline with no
            # explanation. Always report detected ink pixels and the actual
            # decision (even when the conservative repair does not activate).
            print(
                "[Retake] Kontur taraması: "
                f"koyu piksel={rim_stats.get('dark_line_pixels', 0):.0f}; "
                f"kenar payı=%{rim_stats.get('dark_line_fraction', 0) * 100:.2f}; "
                f"karar={rim_stats.get('stage', 'unknown')}; "
                f"azalma=%{rim_stats.get('dark_line_reduction', 0) * 100:.1f}.",
                flush=True
            )
            rim_decision = str(rim_stats.get("stage") or "not_examined").replace("_", "-")
            if rim_stats.get("corrected_pixels", 0) > 0 and centroid:
                corrected_score = score_visible([rim_candidate])[0]
                # R34: report which guard declined the repair, not just "off".
                if corrected_score is None:
                    rim_decision = "identity-unmeasured"
                elif corrected_score < max(result_similarity - 0.004, finish_floor):
                    rim_decision = "identity-rejected"
                elif not check_detail_gate(target_path, rim_candidate, metadata["faceBounds"])[0]:
                    rim_decision = "detail-rejected"
                elif not finishing_visual_ok(rim_candidate):
                    rim_decision = "visual-rejected"
                else:
                    rim_decision = "applied"
                if rim_decision == "applied":
                    shutil.copyfile(rim_candidate, final_output)
                    result_similarity = corrected_score
                    finish_floor=advance_finishing_floor(finish_floor,result_similarity,reference_level,before_similarity)
                    verified_probe=visible_probes.get(rim_candidate)
                    rim_cleaned = True
                    advance_visual(rim_candidate)
                    print(
                        f"[Retake] Koyu yüz konturu temizlendi "
                        f"({rim_stats['corrected_pixels']:.0f} piksel; "
                        f"koyu sınır %{rim_stats.get('dark_line_reduction', 0.0) * 100:.1f} azaldı; "
                        f"ArcFace={corrected_score:.3f}).", flush=True
                    )
                else:
                    print("[Retake] Kontur adayı kimliği koruyamadı; atlandı.", flush=True)
        except Exception as error:
            rim_decision = "error"
            print(f"[Retake] Kontur düzeltmesi atlandı: {error}", flush=True)

        # A dark rim repair does not address every low-frequency colour step.
        # Only attempt the separate upper-face proposal when border quality
        # is actually weak; reject any loss of verified detail or identity.
        upper_seam_status = "not-needed"
        upper_seam_gain = None
        try:
            before_seam = final_naturalness(target_path, final_output, metadata["faceBounds"])
            border = before_seam.get("checks", {}).get("border")
            if centroid and isinstance(border, (float, int)) and border < 80:
                seam_path = temp_dir / "retake-upper-seam.png"
                seam_report = upper_seam_candidate_file(target_path, final_output, seam_path, metadata["faceBounds"])
                upper_seam_status = seam_report.get("stage", "not-examined")
                if upper_seam_status == "candidate":
                    after_seam = final_naturalness(target_path, seam_path, metadata["faceBounds"])
                    upper_seam_status = "quality-rejected"
                    if upper_seam_quality_guard(before_seam, after_seam):
                        seam_score = score_visible([seam_path])[0]
                        if (seam_score is not None and seam_score >= max(result_similarity - .002, finish_floor)
                                and check_detail_gate(target_path, seam_path, metadata["faceBounds"])[0]
                                and finishing_visual_ok(seam_path)):
                            shutil.copyfile(seam_path, final_output)
                            result_similarity = seam_score
                            finish_floor=advance_finishing_floor(finish_floor,result_similarity,reference_level,before_similarity)
                            verified_probe = visible_probes.get(seam_path)
                            # R45: say when the matte outlined the edit
                            # (an input that already resembled the person).
                            upper_seam_status = "applied-matte" if seam_report.get("region") == "matte" else "applied"
                            advance_visual(seam_path)
                            upper_seam_gain = float(after_seam["checks"]["border"]) - float(border)
                print(f"[Retake] Üst yüz geçişi: {upper_seam_status}; kenar kazanımı={upper_seam_gain}.", flush=True)
        except Exception as error:
            upper_seam_status = "error"
            print(f"[Retake] Üst yüz geçişi atlandı: {type(error).__name__}", flush=True)

        # Neck is a separate optional native-pixel candidate. Require a mesh,
        # connected skin evidence, and a fresh identity/detail verification.
        neck_status, neck_pixels = 'off', 0
        neck_evidence = ''
        neck_report: dict[str, str] = {}
        if metadata.get('neckHarmonize') is True and centroid:
            neck_path = temp_dir / 'retake-neck-harmonized.png'
            try:
                neck_status, neck_pixels = neck_candidate_file(target_path, final_output, neck_path, metadata['faceBounds'], metadata.get('targetLandmarks'), neck_report)
                if neck_status == 'applied':
                    neck_score = score_visible([neck_path])[0]
                    if neck_score is not None and neck_score >= max(result_similarity - .001,finish_floor) and check_detail_gate(target_path, neck_path, metadata['faceBounds'])[0] and finishing_visual_ok(neck_path):
                        neck_evidence = neck_delivery_evidence(target_path,final_output,neck_path,metadata["faceBounds"])
                        shutil.copyfile(neck_path, final_output)
                        result_similarity = neck_score
                        finish_floor=advance_finishing_floor(finish_floor,result_similarity,reference_level,before_similarity)
                        verified_probe=visible_probes.get(neck_path)
                        advance_visual(neck_path)
                    else:
                        neck_status, neck_pixels = 'quality-rejected', 0
            except Exception as error:
                neck_status, neck_pixels = 'error', 0
                neck_evidence = ''
                print(f'[Retake] Neck candidate skipped: {type(error).__name__}', flush=True)

        # Measure the FINAL delivered pixels, not the pre-repair proposal.
        # The ArcFace guard may reject a successful-looking cleanup; never
        # reward a candidate for a repair that wasn't actually committed.
        rim_fraction: float | None = None
        try:
            residual = (
                inspect_dark_rim_file(target_path, final_output, metadata["faceBounds"])
                if rim_cleaned or upper_seam_status == 'applied' or neck_status == 'applied' else rim_stats
            )
            if isinstance(residual, dict) and residual.get("stage") != "not_examined":
                measure = float(residual["dark_line_fraction"])
                if math.isfinite(measure) and 0 <= measure <= 1:
                    rim_fraction = measure
                    print(f"[Ultra] Sonuç yüz konturu kararma payı: %{measure * 100:.2f}.", flush=True)
        except (TypeError, ValueError, KeyError, OSError) as error:
            print(f"[Ultra] Yüz konturu ölçümü doğrulanamadı: {error}", flush=True)

        # Match the exact visible bytes to the last scored and accepted
        # candidate. Repeated inference on identical pixels adds latency
        # without new evidence; any unexpected mutation fails closed.
        try:
            checkpoint_ok=verify_visible_checkpoint(target_path,final_output,verified_probe,temp_dir)
        except (ValueError,OSError,cv2.error):
            checkpoint_ok=False
        if not checkpoint_ok or result_similarity < finish_floor - .0001:
            raise IdentityVerificationError("Son teslim piksellerinin kimlik ölçümü doğrulanamadı.")

        # An unverifiable or measurably worse identity is a failed edit, not
        # a successful-looking photo. This relative guard avoids claiming a
        # universal fixed cosine threshold for every angle and lighting.
        if before_similarity is not None and result_similarity + 0.02 < before_similarity:
            raise IdentityConflictError(
                "Çıktının referans kimlik benzerliği orijinal fotoğraftan düşük "
                f"({before_similarity:.3f} → {result_similarity:.3f}). "
                "Başka bir hedef fotoğraf/poz veya daha net referans deneyin."
            )
        print(
            f"Kimlik benzerliği: sonuç {result_similarity:.3f}"
            + (f", orijinal {before_similarity:.3f}" if before_similarity is not None else ""),
            flush=True
        )
        # The RGB has already been feathered and blended. Soft alpha is an
        # internal matte, not display opacity: browser canvas premultiplication
        # loses RGB precision at tiny alpha, causing colored contour lines.
        edit = measure_final_face_edit(target_path, final_output, metadata['faceBounds'])
        if not edit_acceptable(edit, input_matched):
            raise NoOpSwapError(noop_text('Son kompozisyonda anlamlı yüz içi değişim kalmadı; sonuç reddedildi.'),
                                reason="small-change" if edit.get("changed") else "unchanged")
        region_edits = regional_edit_statistics(target_path, final_output, metadata["faceBounds"])
        try:
            portrait_evidence, reference_appearance = reference_evidence_file(target_path, final_output, metadata['faceBounds'], metadata.get('targetLandmarks'), real_face)
        except (ValueError, TypeError, OSError, cv2.error):
            portrait_evidence, reference_appearance = {}, None
        accepted, reason, detail_score, detail_regions = check_detail_gate(target_path, final_output, metadata["faceBounds"])
        detail_gate_status = reason if accepted else "failed:" + reason
        if detail_score is not None:
            print(f"[Ultra] Göz/burun/ağız/alt yüz detay korunumu: {detail_score:.3f}; bölgesel oranlar={detail_regions}.", flush=True)
        if not accepted:
            print("Uyarı: son fotoğraf bölgesel ayrıntı kontrolünü geçemedi (" + reason
                  + "); daha iyi bir aday yoktu, sonuç etiketlenerek teslim ediliyor.", flush=True)
        natural = final_naturalness(target_path, final_output, metadata["faceBounds"])
        if natural.get("score") is not None:
            print(
                f"Gerçeklik puanı: {natural['score']:.0f}/100 ("
                + ", ".join(f"{name} {value:.0f}" for name, value in natural["checks"].items()) + ").",
                flush=True
            )
        # Self-test: the target is one of the person's own references, so the
        # original face is ground truth. Measured, never used for selection.
        self_test: dict[str, float] = {}
        if type(exact_index) is int:
            try:
                self_test = self_fidelity(target_path, final_output, metadata["faceBounds"])
            except (ValueError, OSError, cv2.error):
                self_test = {}
            if self_test:
                print(f"[Öz-test] Orijinale yapısal benzerlik {self_test['ssim']:.3f}, renk farkı ΔE {self_test['delta_e']:.2f}.", flush=True)
        # R107: report-only gaze check on the delivered pixels; never decides.
        gaze_shift = "v1;status=unmeasured:no-landmarks"
        if metadata.get("targetLandmarks"):
            try:
                gaze_shift = gaze_shift_header(
                    cv2.imread(str(target_path), cv2.IMREAD_COLOR),
                    cv2.imread(str(final_output), cv2.IMREAD_UNCHANGED),
                    metadata["targetLandmarks"], float(metadata["faceBounds"]["width"]))
            except Exception as error:
                gaze_shift = f"v1;status=error:{type(error).__name__}"[:60]
        # R108: report-only lip and teeth tone against the mouth's own skin.
        lip_tone = "v1;status=unmeasured:no-landmarks"
        if metadata.get("targetLandmarks"):
            try:
                lip_tone = lip_tone_header(
                    cv2.imread(str(target_path), cv2.IMREAD_COLOR),
                    cv2.imread(str(final_output), cv2.IMREAD_UNCHANGED),
                    metadata["targetLandmarks"], float(metadata["faceBounds"]["width"]))
            except Exception as error:
                lip_tone = f"v1;status=error:{type(error).__name__}"[:60]
        # R110: report-only scene light profile and the tone mode an adaptive step would pick.
        try:
            scene_light = scene_light_header(
                cv2.imread(str(target_path), cv2.IMREAD_COLOR), metadata["faceBounds"],
                tone_mode_used)
        except Exception as error:
            scene_light = f"v1;status=error:{type(error).__name__}"[:60]
        # R109: report-only beard tone/texture against the person's own profile.
        beard_tone = "v1;status=unmeasured:no-landmarks"
        if metadata.get("targetLandmarks"):
            try:
                try:
                    from .retake_appearance import beard_tone_header
                except ImportError:
                    from retake_appearance import beard_tone_header
                beard_tone = beard_tone_header(
                    cv2.imread(str(target_path), cv2.IMREAD_COLOR),
                    cv2.imread(str(final_output), cv2.IMREAD_UNCHANGED),
                    metadata["targetLandmarks"], float(metadata["faceBounds"]["width"]),
                    beard["offset"] if beard else None)
            except Exception as error:
                beard_tone = f"v1;status=error:{type(error).__name__}"[:60]
        result = encode_preblended_result(target_path, final_output)
        headers = {
            "X-Retake-Naturalness": "" if natural.get("score") is None else f"{natural['score']:.1f}",
            "X-Retake-Naturalness-Checks": ",".join(f"{name}={value:.0f}" for name, value in natural.get("checks", {}).items()),
            "X-Retake-Portrait-Edit": "accepted" if portrait_used else "off",
            "X-Retake-Quality-Revision": QUALITY_PIPELINE_REVISION,
            "X-Retake-Identity-Pixel-Scope": "visible-engine-crop",
            "X-Retake-PNG-Verification": "lossless-engine-roundtrip",
            "X-Retake-Mouth-Preservation": mouth_status,
            "X-Retake-Mouth-Alignment": mouth_alignment[:120],
            "X-Retake-Eye-Opening": eye_status,
            "X-Retake-Eye-Height": eye_height[:120],
            "X-Retake-Gaze-Shift": gaze_shift[:120],
            "X-Retake-Gaze-Repair": gaze_repair[:40],
            "X-Retake-Lip-Repair": lip_repair[:40],
            "X-Retake-Beard-Repair": beard_repair[:40],
            "X-Retake-Scene-Tone": scene_tone[:80],
            "X-Retake-Lip-Tone": lip_tone[:120],
            "X-Retake-Beard-Tone": beard_tone[:160],
            "X-Retake-Skin-Tone": tone_status,
            "X-Retake-Tone-Drift": tone_drift[:120],
            "X-Retake-Scene-Light": scene_light[:160],
            "X-Retake-Grain-Match": grain_status,
            "X-Retake-Grain-Detail": format_grain_detail(grain_report, grain_seen),
            "X-Retake-Native-Skin": texture_status["skin"],
            "X-Retake-Native-Lower-Face": texture_status["lower"],
            "X-Retake-Finishing-Floor": f"{finish_floor:.4f}",
            'X-Retake-Self-Fidelity': (f"ssim:{self_test['ssim']:.4f},deltaE:{self_test['delta_e']:.3f}" if self_test else ""),
            'X-Retake-Neck-Status': neck_status,
            'X-Retake-Neck-Reason': neck_report.get("reason", "") if neck_status == "skin-uncertain" else "",
            'X-Retake-Border-Channel': str((natural.get("details") or {}).get("border_channel", "")),
            'X-Retake-Tone-Shift': str((natural.get("details") or {}).get("tone_shift", "")),
            'X-Retake-Catchlight-Detail': format_eye_outcomes(fine_report.get("catchlights")),
            'X-Retake-Sclera-Detail': format_eye_outcomes(fine_report.get("sclera")),
            'X-Retake-Shape-Twin': shape_twin_status,
            'X-Retake-Neck-Pixels': str(neck_pixels),
            'X-Retake-Neck-Evidence': neck_evidence,
            'X-Retake-NIM-Editor': nim_used,
            'X-Retake-FLUX-Status': flux_status,
            'X-Retake-FLUX-Identity-Delta': '' if flux_delta is None else f"{flux_delta:.5f}",
            'X-Retake-FLUX-Detail-Delta': '' if flux_detail_delta is None else f"{flux_detail_delta:.5f}",
            'X-Retake-FLUX-Strength': '' if flux_strength is None else f"{flux_strength:.3f}",
            'X-Retake-FLUX-Blend-Mode': flux_blend_mode,
            'X-Retake-FLUX-Skin-Gain': '' if flux_skin_gain is None else f'{flux_skin_gain:.4f}',
            'X-Retake-Photo-Balance': 'on' if selected_identity == 'photo-balance' else 'off',
            'X-Retake-Detail-Gate': detail_gate_status,
            'X-Retake-Face-Changed-Ratio': f"{edit['changed_ratio']:.5f}",
            'X-Retake-Face-Mean-Delta': f"{edit['mean_delta']:.4f}",
            "X-Retake-Detail-Score": "" if detail_score is None else f"{detail_score:.4f}",
            "X-Retake-Detail-Regions": ",".join(f"{name}:{detail_regions[name]:.4f}" for name in ("eyes","nose","mouth","lower_face") if name in detail_regions),
            "X-Retake-Regional-Edit": ",".join(f"{name}:{value:.3f}" for name,value in region_edits.items()),
            "X-Retake-Input-Preparation": input_preparation,
            "X-Retake-Lower-Texture": format_evidence(portrait_evidence),
            "X-Retake-Reference-Appearance": "" if reference_appearance is None else f"{reference_appearance:.4f}",
            "X-Retake-Rim-Cleanup": "on" if rim_cleaned else "off",
            "X-Retake-Rim-Stage": rim_decision,
            "X-Retake-Fine-Features": fine_decision,
            # The delivered pixels' finest-feature naturalness (0..1), for Ultra ties.
            "X-Retake-Fine-Quality": (
                f"{fine_report['delivered_quality']:.4f}"
                if isinstance(fine_report.get("delivered_quality"), (int, float)) else ""
            ),
            "X-Retake-Fine-Detail": describe_fine_report(fine_report),
            "X-Retake-Catchlights": (
                f"{fine_report.get('catchlights_restored', 0)}/{len(fine_report.get('catchlights') or {})}"
                if isinstance(fine_report.get("catchlights"), dict) else ""
            ),
            "X-Retake-Sclera": (
                f"{fine_report.get('sclera_corrected', 0)}/{len(fine_report.get('sclera') or {})}"
                if isinstance(fine_report.get("sclera"), dict) else ""
            ),
            "X-Retake-Rim-Fraction": "" if rim_fraction is None else f"{rim_fraction:.5f}",
            "X-Retake-Upper-Seam": upper_seam_status,
            "X-Retake-Upper-Seam-Border-Gain": "" if upper_seam_gain is None else f"{upper_seam_gain:.2f}",
            "X-Retake-Similarity": "" if result_similarity is None else f"{result_similarity:.4f}",
            "X-Retake-Similarity-Before": "" if before_similarity is None else f"{before_similarity:.4f}",
            # R40: the input's own identity state, for the report and the UI.
            "X-Retake-Input-Identity": ("reference-photo" if input_state.get("status") == "already-matching" and not input_matched
                                        else str(input_state.get("status") or "unmeasured")),
            "X-Retake-Identity-Median-Similarity": str(identity_report.get("median_similarity", "")),
            "X-Retake-Identity-Photo-Level": str(identity_report.get("photo_level_similarity", "")),
            "X-Retake-Identity-Outliers": ",".join(str(index + 1) for index in outlier_indices),
            "X-Retake-Pixel-Boost": f"{identity_boost},{appearance_boost}",
            "X-Retake-Face-Enhancer": FACE_ENHANCER_MODEL if used_enhancer else "off",
            "X-Retake-Identity-Weighted-Votes": str(len(weighted_identity_paths)),
            "X-Retake-Variation": str(variation),
            "X-Retake-Variation-Params": ",".join(f"{value:.3f}" for value in applied_params),
            "X-Retake-Variation-Refined": "on" if refined_params else "off",
            "X-Retake-Real-Face": "on" if used_full_face else "off",
            "X-Retake-Lower-Face-Transfer": "on" if used_lower_face else "off",
            "X-Retake-Jaw-Focused": "on" if jaw_focused and jaw_scale > 0 and selected_identity in ("head-fit", "identity-jaw") else "off",
            "X-Retake-Complete-Identity": "on" if used_full_face else "off",
            "X-Retake-Identity-Reinforced": "on" if reinforced else "off",
            "X-Retake-Reinforce-Guard": reinforce_guard,
            "X-Retake-Identity-Selection": selected_identity,
            "X-Retake-Identity-Source": identity_pool,
            # R112: what limits this score (report only, estimate).
            "X-Retake-Identity-Limit": identity_limit_header(
                result_similarity, before_similarity,
                sufficiency_from_level(identity_report.get("photo_level_similarity")),
                identity_pool_scores, metadata.get("poseDistances"), outlier_indices,
                metadata["faceBounds"]["width"])[:200],
            "X-Retake-Reference-Quality": reference_quality[:160],
            "X-Retake-Hair-Match": hair_match[:160],
            "X-Retake-Restoration-Identity": restoration_identity_header(restoration_audit)[:160],
            "X-Retake-Identity-Model": identity_model,
            "X-Retake-Texture-Source": chosen_texture,
            "X-Retake-Compositing": "preblended",
            "X-Retake-Alpha-Transport": "binary",
            "X-Retake-Realism": "on" if used_realism else ("off" if realism else "unavailable"),
            "X-Retake-Realism-Status": realism_status,
            "X-Retake-Realism-Outputs": str(len(renders)),
            "X-Retake-Realism-Merge-Attempts": str(realism_merge_attempts),
            "X-Retake-Realism-Input": realism_digest,
            **realism_provenance_headers(renders, acceptable_renders, acceptable_scores,
                                         realism_ranked, render_provenance,
                                         realism_source if used_realism else "none"),
        }
        # R113: defects still measured after the finishing chain and the
        # shadow repair plan (nothing is repaired here).
        try:
            headers["X-Retake-Self-Correction"] = correction_header(headers)[:300]
        except Exception as error:
            headers["X-Retake-Self-Correction"] = f"v1;status=error:{type(error).__name__}"[:60]
        headers["X-Retake-Self-Correction-Run"] = self_correction_run[:80]
        print(
            "İşlem tamamlandı: AlphaFace kimlik geçişi + UniFace yüksek frekanslı alt yüz detay "
            f"katmanı; dikişsiz ton/çok bantlı birleştirme; "
            f"kafa oranı x{face_width_scale:.3f}/y{face_height_scale:.3f}; "
            f"pixel boost={identity_boost}/{appearance_boost}; "
            f"GFPGAN={'açık' if used_enhancer else 'kapalı'}; tek alfa maskeli PNG döndürüldü.",
            flush=True
        )
        return result, headers


def _swap_error(error: Exception) -> tuple[int, str]:
    if isinstance(error, IdentityConflictError):
        print(f"[Retake ArcFace] Referans kimlik tutarsızlığı: {error}", flush=True)
        return 422, str(error)
    if isinstance(error, IdentityVerificationError):
        print(f"[Retake ArcFace] Ön kontrol başarısız: {error}", flush=True)
        return 503, f"ArcFace kimlik kontrolü yapılamadı: {error}"
    if isinstance(error, NoOpSwapError):
        return 422, str(error)
    if isinstance(error, ValueError):
        return 400, str(error)
    return 500, f"Yerel Retake hibrit profil işlemi başarısız: {error}"


# Near-ties kept in memory for the optional jury (PNG bytes, bounded).
JUDGE_FINALIST_BUFFER = 6


# Detail-gate outcomes that count as verified photographic detail; a soft
# original has nothing to compare and is not a failure (see ultra_quality).
DETAIL_GATE_OK = ("passed", "soft-original")


def diverse_finalists(rows, limit):
    """Keep the top local candidate plus verified appearance/fine-detail peaks.

    Only measured, already-eligible candidates reach this function. Missing
    metrics never create a winner and duplicate image bytes never take a slot.
    """
    selected = []
    if limit <= 0:
        return selected
    def add(row):
        if len(selected) < limit and not any(row[0] == prev[0] for prev in selected):
            selected.append(row)
    if rows:
        add(rows[0])
    for measure in (reference_appearance_from_headers, fine_quality_from_headers, naturalness_from_headers, score_from_headers):
        measured = [(measure(row[1]), row) for row in rows]
        measured = [(value,row) for value,row in measured if value is not None]
        if len(measured) >= 2 and max(value for value,_ in measured)-min(value for value,_ in measured) > .001:
            add(max(measured, key=lambda item:item[0])[1])
    for row in rows:
        add(row)
    return selected


def retain_judge_finalists(
    finalists: list[tuple[bytes, dict[str, str], int]],
    candidate: tuple[bytes, dict[str, str], int],
    peak_identity: float,
) -> list[tuple[bytes, dict[str, str], int]]:
    """Keep only verified candidates inside the current ArcFace tie band."""
    kept = [
        item for item in [*finalists, candidate]
        if jury_identity_acceptable(item[1], peak_identity)
        and item[1].get("X-Retake-Detail-Gate") in DETAIL_GATE_OK
    ]
    def rank(item):
        sufficient = is_identity_sufficient(item[1])
        return (sufficient, realism_order(item[1]) if sufficient else (score_from_headers(item[1]) or -1.0,), item[2] == candidate[2])
    kept.sort(key=rank, reverse=True)
    return diverse_finalists(kept, JUDGE_FINALIST_BUFFER)


def judge_pool(
    best_result: bytes, best_headers: dict[str, str], best_round: int,
    finalists: list[tuple[bytes, dict[str, str], int]], peak_identity: float,
) -> list[tuple[bytes, dict[str, str], int]]:
    """Local winner first, then the strongest distinct near-ties (max 4)."""
    pool = [(best_result, best_headers, best_round)]
    eligible = [item for item in finalists if item[0] != best_result
                and jury_identity_acceptable(item[1], peak_identity)
                and (not is_identity_sufficient(best_headers) or is_identity_sufficient(item[1]))
                and judge_quality_guard(item[1],best_headers)[0]]
    return diverse_finalists(pool + eligible, JUDGE_MAX_CANDIDATES)


def engine_stats(pass_cache: Any, cache_start: dict[str, Any] | None,
                 scorer_start: dict[str, Any] | None) -> str:
    """This job's pass-cache reuse and ArcFace measurements, e.g.
    ``cache=84/31;arcface=96x0.42;arcface_starts=2;arcface_failures=0``."""
    parts = []
    try:
        if cache_start is not None and hasattr(pass_cache, "describe"):
            now = pass_cache.describe()
            parts.append(f"cache={now['hits'] - cache_start['hits']}/{now['misses'] - cache_start['misses']}")
    except Exception:
        pass
    scorer = IDENTITY_SCORER
    try:
        if scorer is not None and scorer_start is not None:
            calls = scorer.stats["calls"] - scorer_start["calls"]
            seconds = scorer.stats["seconds"] - scorer_start["seconds"]
            parts.append(f"arcface={calls}x{(seconds / calls if calls else 0.0):.2f}")
            parts.append(f"arcface_starts={scorer.stats['starts'] - scorer_start['starts']}")
            parts.append(f"arcface_failures={scorer.stats['failures'] - scorer_start['failures']}")
        elif scorer is None:
            parts.append("arcface=one-shot")
    except Exception:
        pass
    return ";".join(parts)


def summarize_realism_attempts(winner, configured, reports):
    """Do not confuse a local winner with an uninstalled diffusion engine."""
    if not configured:
        return {}
    allowed = {"accepted", "no-output", "quality-rejected", "identity-rejected",
               "merge-rejected", "finalist-error", "not-configured", "duplicate-input"}
    statuses = [row.get("X-Retake-Realism-Status", "unknown") for row in reports]
    statuses = [value if value in allowed else "unknown" for value in statuses]
    def total(key):
        result = 0
        for row in reports:
            try:
                result += max(0, min(1000, int(row.get(key, "0"))))
            except (TypeError, ValueError):
                continue
        return str(result)
    used = winner.get("X-Retake-Realism") == "on"

    def peak(key):
        values = []
        for row in reports:
            try:
                value = float(row.get(key, ""))
            except (TypeError, ValueError):
                continue
            if math.isfinite(value) and -1 <= value <= 1:
                values.append(value)
        return f"{max(values):.4f}" if values else ""

    source = winner.get("X-Retake-Realism-Source", "unknown")
    return {
        "X-Retake-Realism": "on" if used else "off",
        "X-Retake-Realism-Source": (source if source in REALISM_SOURCES else "unknown") if used else "none",
        **{key: total(key) for key in ("X-Retake-LoRA-Generated", "X-Retake-Generic-Generated",
                                       "X-Retake-LoRA-Visual-Passed", "X-Retake-LoRA-Ranked")},
        "X-Retake-LoRA-Best-Cosine": peak("X-Retake-LoRA-Best-Cosine"),
        "X-Retake-Generic-Best-Cosine": peak("X-Retake-Generic-Best-Cosine"),
        "X-Retake-Realism-Status": "accepted" if used else ("local-winner" if reports else "not-attempted"),
        "X-Retake-Realism-Finalist-Statuses": ",".join(statuses),
        "X-Retake-Realism-Outputs": total("X-Retake-Realism-Outputs"),
        "X-Retake-Realism-Merge-Attempts": total("X-Retake-Realism-Merge-Attempts"),
    }


def identity_method_shadow(records: list, best_headers: dict[str, str]) -> str:
    """R124 (report only): per identity swap model, its candidates and anatomy-clean count."""
    try:
        return identity_method_header(records, best_headers)[:200]
    except Exception as error:
        return f"v1;status=error:{type(error).__name__}"[:80]


def multi_objective_shadow(records: list, best_spec: Any, best_headers: dict[str, str]) -> str:
    """R106 (report only): the chosen candidate against every measured one on several
    objectives at once. Never changes the choice and never fails the job."""
    try:
        winner = objectives_label(best_spec)
        pairs = [(objectives_label(spec), headers) for spec, headers in records if spec != best_spec]
        pairs.append((winner, best_headers))  # the delivered version of the winner
        return objectives_header(objectives_evaluate(pairs, winner))[:400]
    except Exception as error:
        return f"v1;status=error:{type(error).__name__}"[:80]


def run_ultra_search(
    facefusion_dir: Path, pixel_boost: str, enhancer_enabled: bool,
    parsed: tuple, progress, caches: dict[str, Any] | None = None,
    clock=None, sleeper=None, on_hold=None, on_finalist=None,
    min_duration_seconds: float | None = None, on_judge=None, on_phase=None, should_finish=None
) -> tuple[bytes, dict[str, str]]:
    """Quality-first iterations, each on the *original* photo and 25 references.

    Intermediate results never reach the browser. Failed later candidates do
    not destroy an already verified image. No blind recursive re-swapping.
    The requested quality depth only buys more measured candidates: a longer
    variant search, a compass-search refinement around the winner and more
    realism finalists. Gates and selection rules are identical at every depth.
    """
    clock = clock or time.monotonic
    sleeper = sleeper or time.sleep
    # R124 (opt-in, RETAKE_ANATOMY_FIRST=1): a candidate that adds an anatomy
    # defect never replaces one without it; flag off, the selector is unchanged.
    prefer_candidate = with_anatomy_first(prefer_ultra_candidate)
    # R117: the user (or the benchmark lab) asked to finish now. The search
    # stages (grid, refinement, extra finalists) stop at the next safe point;
    # the best verified candidate is kept and the normal finishing and delivery
    # checks still run. Never asked: identical to before.
    finish_seen: list[str] = []

    def finish_now(stage: str) -> bool:
        try:
            wanted = should_finish is not None and should_finish() is True
        except Exception:
            wanted = False
        if wanted and not finish_seen:
            finish_seen.append(stage)
            print(f"[Ultra] Erken bitirme istendi ({stage}); en iyi doğrulanmış aday korunuyor, kalan arama atlanıyor.",
                  flush=True)
        return wanted
    minimum = ULTRA_MIN_SECONDS if min_duration_seconds is None else max(0.0, min_duration_seconds)
    started = clock()
    # Where the time goes (v26): per-phase durations for the timing header.
    timing: dict[str, list[float]] = {"search": [], "refine": [], "realism": [], "extra": []}
    judge_seconds = 0.0
    hold_seconds = 0.0
    score_cache = IdentityScoreCache()
    flux_job = {"failure": "", "error_class": "", "retry": "", "launches": 0, "seconds": 0.0,
                # R38: in-job FLUX budget (patience set once the step plan is known).
                "patience": 0, "fruitless": 0, "edits": 0, "useful": 0, "stop": ""}
    realism_job = {"timeouts": 0, "recovered": 0, "disabled": "", "seeds": {}, "duplicate_skips": 0,
                   "retry": os.environ.get("RETAKE_REALISM_CRASH_RETRY") == "1",
                   # R118: opt-in persistent realism worker for this job (default off).
                   "persistent": persistent_realism_enabled(), "service": None}
    # R40: the untouched input's identity state, measured once in the first
    # process_swap and shared by every phase (search, refine, finalists).
    input_state: dict[str, Any] = {}
    caches = {**(caches or {}), "identity_scores": score_cache,
              "managed_flux_job": flux_job, "realism_job": realism_job,
              "input_identity": input_state}
    pass_cache = caches.get("passes")
    cache_start = pass_cache.describe() if hasattr(pass_cache, "describe") else None
    scorer_start = dict(IDENTITY_SCORER.stats) if IDENTITY_SCORER is not None else None
    best_result: bytes | None = None
    best_headers: dict[str, str] | None = None
    best_round = 0
    # A candidate is identified by its spec: (grid variant, refined settings or None).
    best_spec: tuple[int, Any] = (ULTRA_VARIATIONS[0], None)
    strongest: tuple[bytes, dict[str, str], int, tuple[int, Any]] | None = None
    peak_identity = -math.inf
    attempted = 0
    completed = 0
    errors: list[Exception] = []
    records: list[tuple[tuple[int, Any], dict[str, str]]] = []
    # Diffusion is expensive and stochastic. Running 2–3 diffusion renders
    # in every one of 24 variants exhausted the seven-minute search window
    # before Retake could actually compare different identities. Compare
    # all feasible identity candidates first, then invest the heavy GPU
    # realism pass in the best validated finalists.
    metadata = parsed[6] if isinstance(parsed, tuple) and len(parsed) == 7 and isinstance(parsed[6], dict) else {}
    # R48: the redraw-polish chain's target was just drawn by the local FLUX.
    # Asking the same model for texture alternatives or a guided portrait of
    # its own output measured nothing (14 Dec padel: 2 launches, 155 s,
    # identity delta 0.00003, portrait quality-rejected). Other editors stay.
    redraw_polish = metadata.get("redrawPolish") is True
    flux_skipped = redraw_polish and redraw_flux_skipped(caches.get("nim_editors"))
    if flux_skipped:
        caches["nim_editors"] = without_managed_flux(caches.get("nim_editors")) or None
        print("[Ultra] Hedef yerel FLUX ile baştan çizildi; pekiştirmede FLUX doku/portre denemesi atlanıyor.", flush=True)
    portrait = PortraitEdit.for_job(metadata, caches.get("nim_editors"))
    if portrait is not None and not metadata.get("targetLandmarks"):
        portrait.status = "no-mesh"
    caches["portrait_edit"] = portrait
    if metadata.get("directPortrait"):
        if portrait is None or portrait.status == "no-mesh":
            raise ValueError("Referans portresi için çok görselli bir düzenleyici ve ölçülmüş bir yüz gerekli.")
        if metadata.get("openaiPortrait") and portrait.provider != "OpenAI":
            raise ValueError("Seçilen OpenAI portre düzenleyicisi artık yapılandırılmış değil.")
        # One verified FaceFusion baseline plus one independent portrait edit
        # from the original. No grid, separate texture editor or waiting period.
        direct_caches = {**caches, "realism": None, "nim_editors": None}
        image, headers = process_swap(facefusion_dir, pixel_boost, enhancer_enabled,
                                      with_variation(parsed, 0), progress, direct_caches)
        if verified_candidate_score(headers) is None:
            raise IdentityVerificationError("Portre sonucu kimlik ve bölgesel ayrıntı kontrolünü geçemedi.")
        return image, {
            **headers, "X-Retake-Edit-Mode": "portrait",
            "X-Retake-Portrait-Edit": ("accepted" if headers.get("X-Retake-Portrait-Edit") == "accepted"
                                      else portrait.status),
            "X-Retake-Portrait-Provider": portrait.provider,
            "X-Retake-Portrait-References": str(portrait.count),
            "X-Retake-FLUX-Failure": flux_job["failure"],
            "X-Retake-FLUX-Error-Class": flux_job["error_class"],
            "X-Retake-FLUX-Retry": flux_job["retry"],
        }
    has_realism = bool(caches and caches.get("realism"))
    configured_nim = caches.get("nim_editors") or {}
    has_nim = bool(configured_nim)

    def extra_editor_available():
        return any(model != MANAGED_FLUX or port != 0 or not flux_job_blocked(flux_job)
                   for model, port in configured_nim.items())
    search_caches = {**caches, 'realism': None, 'nim_editors': None, 'portrait_edit': None}
    # Optional NVIDIA jury (via Hafize): only with a configured judge AND the
    # user's per-job consent. It may only choose among identity near-ties.
    judge = (caches or {}).get("nvidia_judge")
    judge_consent = bool(isinstance(parsed, tuple) and len(parsed) == 7 and isinstance(parsed[6], dict) and parsed[6].get("nvidiaJudge") is True)
    collect_finalists = judge is not None and judge_consent
    finalists: list[tuple[bytes, dict[str, str], int]] = []
    round_scores: dict[int, float] = {}

    # Learned Ultra: only a few GPU rounds fit in the window, so run the
    # variants that measured most natural for this person first (UCB keeps
    # exploring untried ones). Gates and selection rules are unchanged.
    calibration = (caches or {}).get("calibration")
    depth = ultra_depth(metadata.get("qualityDepth"))
    bank = ""
    learning_context=pose_learning_context(metadata)
    schedule, schedule_mode, schedule_samples = list(ULTRA_VARIATIONS), "default", 0
    if calibration is not None:
        try:
            bank = bank_key(parsed[1], metadata.get("referenceWeights"))
            if learning_context is None:
                schedule, schedule_mode, schedule_samples = calibration.schedule(bank, ULTRA_VARIATIONS)
            else:
                schedule, schedule_mode, schedule_samples = calibration.schedule(bank, ULTRA_VARIATIONS, context=learning_context)
        except Exception as error:  # learning is advisory
            schedule, schedule_mode, schedule_samples = list(ULTRA_VARIATIONS), "default", 0
            print(f"[Ultra] Öğrenilmiş sıra kullanılamadı: {error}", flush=True)
    holdout_text = "v1;status=off"
    if calibration is not None and bank:
        try:  # R133: shadow report of the independent test; decisions unchanged
            holdout_text = holdout_header(calibration.holdout(bank))
        except Exception:
            holdout_text = "v1;status=error"
    if schedule_mode != "default":
        print(f"[Ultra] Öğrenilmiş sıra ({schedule_mode}, {schedule_samples} ölçüm): {schedule[:6]}…", flush=True)
    # R38: steps that measured no gain in this person's recent jobs run in a
    # small "probe" budget; every fourth job explores them in full again.
    step_history = (caches or {}).get("step_history")
    step_bank = bank
    if step_history is not None and not step_bank:
        try:
            step_bank = bank_key(parsed[1], metadata.get("referenceWeights"))
        except Exception:
            step_bank = ""
    try:
        step_plan = step_history.plan(step_bank) if step_history is not None else StepPlan()
    except Exception as error:  # the budget is advisory
        step_plan = StepPlan()
        print(f"[Ultra] Adım bütçesi okunamadı: {type(error).__name__}", flush=True)
    flux_job["patience"] = step_plan.patience("flux")
    if any(step_plan.mode(step) == "probe" for step in ("refine", "flux", "jury")):
        print(f"[Ultra] Öğrenilmiş adım bütçesi: {step_plan.header()}", flush=True)
    if depth.name != ULTRA_DEFAULT_DEPTH:
        print(
            f"[Ultra] Kalite derinliği: {depth.name} — arama {int(depth.search_seconds)} sn, "
            f"{depth.refinements} ince ayar, {depth.realism_finalists} gerçekçilik finalisti.",
            flush=True
        )
    observations: list[tuple[int, dict[str, str]]] = []

    def learn() -> None:
        if calibration is None or not bank or not observations:
            return
        try:
            options={"self_test":type(metadata.get("exactReferenceIndex")) is int}
            if learning_context is not None: options["context"]=learning_context
            calibration.record(bank, observations, **options)
        except Exception as error:
            print(f"[Ultra] Öğrenme kaydı atlandı: {error}", flush=True)

    def phase(kind: str, index: int, total: int) -> None:
        if on_phase is not None:
            try:
                on_phase(kind, index, total)
            except Exception:  # progress text must never fail a job
                pass

    def round_of(spec: tuple[int, Any]) -> int:
        return ULTRA_VARIATIONS.index(spec[0]) + 1

    peak_restores = 0

    def candidate_allowed(headers):
        return identity_acceptable(headers, peak_identity) and (
            depth.name != "max" or max_peak_acceptable(headers, peak_identity))

    def keep_identity_anchor() -> None:
        # Maximum mode never allows a sufficient result to drift arbitrarily
        # far below the strongest already verified candidate.
        nonlocal best_result, best_headers, best_round, best_spec, peak_restores
        if strongest is None or best_headers is None:
            return
        if depth.name == "max":
            restore = not max_peak_acceptable(best_headers, peak_identity)
        else:
            restore = (not is_identity_sufficient(best_headers)
                       and score_from_headers(best_headers) < peak_identity - ULTRA_REALISM_TIE_LOSS)
        if restore:
            best_result, best_headers, best_round, best_spec = strongest
            peak_restores += 1

    local_attempted = set()
    stale_rounds = 0
    search_stop = "grid-complete"
    # R102: per-round trace for the adaptive round budget (shadow unless the
    # user's RETAKE_ADAPTIVE_ROUNDS=1 opts in). Best candidate always kept.
    round_trace: list[AdaptiveRound] = []
    # R114: or the user's per-job opt-in (validated to deep/max only).
    adaptive_profile = metadata.get("adaptiveProfile") is True and depth.name in ("deep", "max")
    adaptive_active = os.environ.get("RETAKE_ADAPTIVE_ROUNDS") == "1" or adaptive_profile

    def trace_round(variation: int, seconds: float, identity: float | None) -> None:
        if len(round_trace) >= 64:
            return
        try:
            best_id = verified_candidate_score(best_headers) if best_headers is not None else None
            best_nat = naturalness_from_headers(best_headers) if best_headers is not None else None
        except Exception:
            best_id, best_nat = None, None
        round_trace.append(AdaptiveRound(variation, float(seconds), identity, best_id, best_nat,
                                         peak_identity if round_scores else None))
    unverified: dict[str, int] = {}

    def count_unverified(reason: str) -> None:
        # Class names and fixed words only: never an exception message.
        key = reason if re.fullmatch(r"[A-Za-z][A-Za-z-]{0,39}", reason or "") else "error"
        unverified[key] = unverified.get(key, 0) + 1

    input_announced = False

    def announce_input_match() -> None:
        # Tell the waiting person once, as soon as the first round measured it.
        nonlocal input_announced
        if not input_announced and input_matched_mode(input_state, metadata):
            input_announced = True
            phase("input-matched", 0, 0)
    for index, variation in enumerate(schedule):
        if best_result is not None and finish_now("search"):
            search_stop = "user-finish"
            break
        if not should_continue_ultra(completed, clock() - started, budget_seconds=depth.search_seconds):
            search_stop = "search-budget"
            break
        # A round is identified by its variant (variant + 1), whatever the order.
        round_number = ULTRA_VARIATIONS.index(variation) + 1
        attempted += 1
        local_attempted.add((variation, None))
        print(
            f"[Ultra] Tur {index + 1}/{len(schedule)}: "
            f"orijinal hedef + 25 referans; varyasyon {variation}.",
            flush=True
        )

        def report(step: int, cached: bool = False) -> None:
            progress(step + index * len(JOB_STAGES), cached=cached)

        round_started = clock()
        try:
            image, headers = process_swap(
                facefusion_dir, pixel_boost, enhancer_enabled,
                with_variation(parsed, variation), report, search_caches
            )
        except Exception as error:
            timing["search"].append(clock() - round_started)
            trace_round(variation, timing["search"][-1], None)
            errors.append(error)
            count_unverified(getattr(error, "reason", "") if isinstance(error, NoOpSwapError) else type(error).__name__)
            print(f"[Ultra] Aday atlandı: {error}", flush=True)
            announce_input_match()
            # The best already verified result remains usable.
            continue
        timing["search"].append(clock() - round_started)
        announce_input_match()
        identity = verified_candidate_score(headers)
        if identity is None:
            trace_round(variation, timing["search"][-1], None)
            count_unverified("detail-failed" if headers.get("X-Retake-Detail-Gate") not in (None, *DETAIL_GATE_OK)
                             else "unmeasured")
            print('[Ultra] Adayın kimlik ölçümü geçersiz; doğrulanmış tur sayılmadı.', flush=True)
            continue
        completed += 1
        previous_spec, previous_peak = best_spec, peak_identity
        round_scores[variation] = identity
        observations.append((variation, headers))
        records.append(((variation, None), headers))
        if identity > peak_identity:
            peak_identity = identity
            strongest = (image, headers, round_number, (variation, None))
        # Keep a global identity anchor. Retain only two full images in memory.
        keep_identity_anchor()
        if candidate_allowed(headers) and prefer_candidate(headers, best_headers):
            best_result, best_headers, best_round, best_spec = image, headers, round_number, (variation, None)
            print(
                f"[Ultra] En iyi aday güncellendi: tur {round_number}, "
                f"ArcFace={score_from_headers(headers)}.",
                flush=True
            )
        if collect_finalists:
            finalists = retain_judge_finalists(finalists, (image, headers, round_number), peak_identity)
        stale_rounds = stale_rounds + 1 if best_spec == previous_spec and peak_identity <= previous_peak + .001 else 0
        trace_round(variation, timing["search"][-1], identity)
        if adaptive_active and best_headers is not None and adaptive_rounds_stop(round_trace, depth.name):
            search_stop = "adaptive-plateau"
            print("[Ultra] Uyarlamalı tur bütçesi (deneysel): son turlar kimlik ve doğallıkta anlamlı kazanım "
                  "getirmedi; en iyi aday korunarak kalan grid turları atlandı.", flush=True)
            break
        if best_headers is not None and experimental_low_identity_stop(
                round_scores.values(), best_headers, depth.name, stale_rounds,
                consent=metadata.get("adaptiveRecovery") is True and not any(metadata.get(k) for k in
                    ("selfTest", "directPortrait", "redrawPolish", "nvidiaJudge", "openaiPortrait")),
                local_available=MANAGED_FLUX in configured_nim and not flux_job_blocked(flux_job)):
            search_stop = "experimental-low-plateau"
            print("[Ultra] Deneysel yerel alternatif seçili: düşük kimlikte güncel durgunluk; kalan grid turları atlandı.", flush=True)
            break
        if best_headers is not None and adaptive_search_stop(best_headers, depth.name, completed, stale_rounds):
            search_stop = 'verified-convergence'
            print('[Ultra] Kimlik ve tüm görsel ölçümler yeterli; ek grid turu durduruldu.', flush=True)
            break
        if (best_headers is not None and input_matched_mode(input_state, metadata)
                and input_matched_search_stop(best_headers, depth.name, completed, stale_rounds)):
            # R40: the input already is the person and no verified variant
            # moves identity measurably; more grid rounds measure nothing new.
            search_stop = 'input-already-matching'
            print('[Ultra] Giriş yüzü zaten referans düzeyinde ve hiçbir aday kimliği anlamlı değiştirmedi; '
                  'kalan grid turları atlandı.', flush=True)
            break
        if best_headers is not None and level_reached_search_stop(best_headers, depth.name, completed, stale_rounds):
            # R45: identity is at the person's own photo level and stopped
            # moving; the weak visual checks have their own later stages.
            search_stop = 'identity-level-reached'
            print('[Ultra] Kimlik kişinin kendi fotoğraflarının düzeyine ulaştı ve 4 turdur değişmedi; '
                  'kalan grid turları atlandı.', flush=True)
            break

    if best_result is None or best_headers is None:
        learn()
        if errors:
            # Preserve the actionable HTTP status and diagnosis: no-op,
            # invalid parameters and identity-conflict errors are distinct.
            raise errors[0]
        raise IdentityVerificationError("Ultra Mod hiçbir adayın kimliğini doğrulayamadı.")

    # Refinement (deep/max): the 24 variants are a coarse grid. Step the
    # winner's continuous settings with the same swapper weight, so cached
    # FaceFusion passes are reused; keep a step only when the normal rules
    # prefer it. Always from the original photo, never a generated face.
    refine_attempts = 0
    refine_wins = 0
    refine_stop = "not-run"
    if depth.refinements > 0:
        base_variation = best_spec[0]
        refine_budget = depth.refinements if step_plan.mode("refine") == "full" else min(depth.refinements, 2)
        refine_patience = InJobPatience(step_plan.patience("refine"))
        planner = RefinePlanner(
            best_spec[1] or FACE_SWAP_VARIATIONS[base_variation],
            tried=[FACE_SWAP_VARIATIONS[variation] for variation in round_scores],
            budget=refine_budget, diagonal=depth.name == "max"
        )
        refine_started = clock()
        refine_stop = "budget"
        while True:
            if finish_now("refine"):
                refine_stop = "user-finish"
                break
            if clock() - refine_started >= depth.refine_seconds:
                refine_stop = "time"
                break
            if refine_patience.exhausted:
                # R38: consecutive steps without a gain or a near miss; the
                # incumbent is a local optimum for this photo.
                refine_stop = "plateau"
                print(f"[Ultra] İnce ayar: {refine_patience.attempts} adımda kazanım yok (verimsiz {refine_patience.fruitless}); durduruldu.", flush=True)
                break
            params = planner.next()
            if params is None:
                refine_stop = "budget" if refine_attempts >= refine_budget else "exhausted"
                break
            refine_attempts += 1
            phase("refine", refine_attempts, depth.refinements)
            spec = (base_variation, params)
            local_attempted.add(spec)
            step_started = clock()
            try:
                image, headers = process_swap(
                    facefusion_dir, pixel_boost, enhancer_enabled,
                    with_refinement(parsed, base_variation, params),
                    lambda *_args, **_kwargs: None, search_caches
                )
            except Exception as error:
                timing["refine"].append(clock() - step_started)
                planner.feedback(params, False)
                refine_patience.record(False)
                print(f"[Ultra] İnce ayar atlandı: {error}", flush=True)
                continue
            timing["refine"].append(clock() - step_started)
            identity = verified_candidate_score(headers)
            if identity is None:
                planner.feedback(params, False)
                refine_patience.record(False)
                continue
            incumbent_identity = verified_candidate_score(best_headers)
            records.append((spec, headers))
            if identity > peak_identity:
                peak_identity = identity
                strongest = (image, headers, round_of(spec), spec)
            keep_identity_anchor()
            if candidate_allowed(headers) and prefer_candidate(headers, best_headers):
                best_result, best_headers, best_round, best_spec = image, headers, round_of(spec), spec
            # A step wins when it is now the selected result (also via the
            # identity anchor when it clearly raised the peak).
            improved = best_spec == spec
            if improved:
                refine_wins += 1
                print(
                    f"[Ultra] İnce ayar kazandı: {params} (varyasyon {base_variation}), "
                    f"ArcFace={score_from_headers(headers)}.",
                    flush=True
                )
            planner.feedback(params, improved)
            refine_patience.record(improved, near_miss=(incumbent_identity is not None
                                                        and identity >= incumbent_identity - REFINE_NEAR_MISS))
            if collect_finalists:
                finalists = retain_judge_finalists(finalists, (image, headers, round_of(spec)), peak_identity)

    # The GPU realism investment goes to the best identities only, not to
    # every round. It always uses the untouched original target and reference
    # sources; it never feeds a generated face back as identity input.
    flux_outcome = "not-attempted" if ((caches or {}).get("nim_editors") or {}).get("retake-local/flux2-klein-4b") is not None else "not-configured"
    flux_diagnostics = {}
    finalist_attempts = 0
    realism_finalists = 0
    realism_reports = []
    editor_attempted = set()
    realism_stop = 'not-attempted'
    if has_realism or has_nim or (portrait is not None and portrait.status == "not-attempted"):
        specs = finalist_specs(records, best_spec, peak_identity, max(1, depth.realism_finalists), protect_peak=depth.name == "max")
        realism_stop = 'budget-or-finalists'
        realism_stale = 0
        for position, spec in enumerate(specs):
            if realism_job["disabled"]:
                realism_stop = "worker-" + realism_job["disabled"]
            active_editors = extra_editor_available()
            has_portrait = portrait is not None and (portrait.proposal is not None
                                                     or portrait.status == "not-attempted")
            if (realism_job["disabled"] or not has_realism) and not active_editors and not has_portrait:
                break
            finalist_caches = {**caches, "realism": None} if realism_job["disabled"] else caches
            previous_result, previous_peak = best_result, peak_identity
            finalist_attempts += 1
            realism_finalists += 1
            if has_nim:
                editor_attempted.add(spec)
            # Another finalist also gets other diffusion seeds.
            # R154: a re-run of the same photo and settings moves all of them to new seeds.
            seed = realism_finalist_seed(position, metadata.get("rerunAttempt", 0))
            step_started = clock()
            try:
                if on_finalist is not None:
                    on_finalist()
                phase("realism", position + 1, len(specs))
                try:
                    upgraded_image, upgraded_headers = process_swap(
                        facefusion_dir, pixel_boost, enhancer_enabled,
                        with_refinement(parsed, spec[0], spec[1], realism_seed=seed),
                        lambda *_args, **_kwargs: None, finalist_caches
                    )
                finally:
                    timing["realism"].append(clock() - step_started)
                if has_realism:
                    realism_reports.append(upgraded_headers)
                outcome = upgraded_headers.get("X-Retake-FLUX-Status", flux_outcome)
                diagnostics = {key: value for key, value in upgraded_headers.items() if key.startswith("X-Retake-FLUX-") and key != "X-Retake-FLUX-Status"}
                upgraded_identity = verified_candidate_score(upgraded_headers)
                if upgraded_identity is not None and upgraded_identity > peak_identity:
                    peak_identity = upgraded_identity
                    strongest = (upgraded_image, upgraded_headers, round_of(spec), spec)
                if collect_finalists and upgraded_identity is not None:
                    finalists = retain_judge_finalists(finalists, (upgraded_image, upgraded_headers, round_of(spec)), max(peak_identity, upgraded_identity))
                if (upgraded_identity is not None
                        and candidate_allowed(upgraded_headers)
                        and prefer_candidate(upgraded_headers, best_headers)):
                    best_result, best_headers, best_round, best_spec = upgraded_image, upgraded_headers, round_of(spec), spec
                    peak_identity = max(peak_identity, upgraded_identity)
                    flux_outcome, flux_diagnostics = outcome, diagnostics
                    print(f"[Ultra] Finalist {position + 1} gerçekçilik adayı kimlik ve doku testlerini geçti.", flush=True)
                else:
                    if position == 0:
                        flux_outcome = "finalist-not-selected" if outcome == "accepted" else outcome
                        flux_diagnostics = diagnostics
                    print(f"[Ultra] Finalist {position + 1} difüzyon adayı elendi; güçlü kimlik sonucu korundu.", flush=True)
                keep_identity_anchor()
                # Stop only after measured stagnation, not merely a high
                # aggregate or a fabricated stale counter.
                realism_stale = realism_stale + 1 if best_result == previous_result and peak_identity <= previous_peak+.001 else 0
                if depth.name == 'max' and max_realism_converged(best_headers,peak_identity,position+1,realism_stale):
                    realism_stop = 'verified-quality-convergence'
                    break
                if (depth.name == 'max' and input_matched_mode(input_state, metadata)
                        and input_matched_realism_converged(best_headers, peak_identity, position + 1, realism_stale)):
                    # R40: an input that already is the person; all measured
                    # naturalness checks are high and finalists stopped helping.
                    realism_stop = 'input-matched-convergence'
                    print('[Ultra] Giriş yüzü zaten referans düzeyinde; gerçekçilik finalistleri kazanım getirmedi, kalanlar atlandı.', flush=True)
                    break
                if depth.name == 'max' and level_reached_realism_converged(best_headers, peak_identity, position + 1, realism_stale):
                    realism_stop = 'identity-level-convergence'
                    print('[Ultra] Kimlik fotoğraf düzeyinde ve doğallık yüksek; gerçekçilik finalistleri kazanım getirmedi, kalanlar atlandı.', flush=True)
                    break
            except Exception as error:
                # Realism is optional: preserve a previously verified result.
                if flux_outcome == "not-attempted":
                    flux_outcome = "finalist-error"
                if has_realism:
                    realism_reports.append({"X-Retake-Realism-Status": "finalist-error"})
                print(f"[Ultra] Finalist gerçekçilik atlandı: {error}", flush=True)

    # An under-target result deserves a bounded second search, not lower
    # quality gates. Only local editors are used on extra finalists; avoid
    # repeating the expensive multi-render diffusion pipeline.
    extra_started = clock()
    skip_flux_once = defer_flux_retry(flux_outcome, flux_diagnostics)
    if skip_flux_once:
        print('[Ultra] FLUX ölçülen kazanım yetersiz; sıradaki ek finalist yerel aramaya ayrıldı.', flush=True)
    extra_attempts = 0
    extra_specs = set()
    extra_reasons = []
    extra_budget = ExtraSearchBudget()
    extra_stop = "not-needed"

    def identity_noise() -> frozenset:
        # R40: an input that already is the person owes no extra identity
        # finalist for a gap to its own original within measurement noise.
        if input_matched_mode(input_state, metadata) and input_matched_identity_met(best_headers):
            return frozenset({"identity"})
        return frozenset()
    if extra_search_reason(best_headers, depth.name, exclude=identity_noise()):
        extra_stop = "complete"
        for _ in range(depth.extra_finalists):
            if finish_now("extra"):
                extra_stop = "user-finish"
                break
            visual_turn = depth.name == "max" and extra_reasons[-2:] == ["identity", "identity"]
            exhausted = extra_budget.exhausted()
            reason = extra_search_reason(best_headers, depth.name, visual_first=visual_turn,
                                         exclude=frozenset(exhausted) | identity_noise())
            if not reason:
                if exhausted and extra_search_reason(best_headers, depth.name, visual_first=visual_turn,
                                                     exclude=identity_noise()):
                    extra_stop = "no-gain"
                    print("[Ultra] Ek arama: aynı nedenle art arda kazanım yok; kalan ek finalistler atlandı.", flush=True)
                break
            if clock() - extra_started >= depth.extra_start_seconds:
                extra_stop = "time"
                break
            preferred_base = (visual_refinement_base(records, best_headers, peak_identity, best_spec[0], reason)
                              if visual_turn and reason != "identity" else None)
            plan = plan_extra_spec(round_scores, best_spec, FACE_SWAP_VARIATIONS, records, extra_specs,
                                   editor_attempted, schedule, skip_flux_once or reason != "identity",
                                   extra_editor_available(), local_attempted, preferred_base=preferred_base)
            if plan is None:
                extra_stop = "no-plan"
                break
            spec,local_only=plan
            variation,params=spec
            extra_specs.add(spec)
            if not local_only:
                editor_attempted.add(spec)
            else:
                local_attempted.add(spec)
            finalist_attempts += 1
            extra_attempts += 1
            extra_reasons.append(reason)
            print(f'[Ultra] Ek arama nedeni: {reason}.', flush=True)
            skip_flux_once = False
            extra_caches = {**(caches or {}), "realism": None, "portrait_edit": None,
                            "visual_refinement": reason != "identity"}
            before_extra = (best_spec, peak_identity)
            if local_only:
                extra_caches["nim_editors"] = None
                print("[Ultra] New local grid/refinement candidate; editor skipped.", flush=True)
            try:
                if on_finalist is not None:
                    on_finalist()
                phase("extra", extra_attempts, depth.extra_finalists)
                step_started = clock()
                try:
                    candidate_image, candidate_headers = process_swap(
                        facefusion_dir, pixel_boost, enhancer_enabled,
                        with_refinement(parsed, variation, params), lambda *_a, **_k: None,
                        extra_caches
                    )
                finally:
                    timing["extra"].append(clock() - step_started)
                candidate_score = verified_candidate_score(candidate_headers)
                if candidate_score is None or candidate_headers.get("X-Retake-Detail-Gate") not in DETAIL_GATE_OK:
                    continue
                # Only original grid results teach the next job the grid order.
                # An editor/refinement score does not describe its base variant.
                records.append((spec,candidate_headers))
                if candidate_score > peak_identity:
                    peak_identity = candidate_score
                    strongest = (candidate_image, candidate_headers, round_of(spec), spec)
                if candidate_allowed(candidate_headers) and prefer_candidate(candidate_headers, best_headers):
                    best_result, best_headers = candidate_image, candidate_headers
                    best_round = ULTRA_VARIATIONS.index(variation) + 1
                    best_spec = spec
                    peak_identity = max(peak_identity, candidate_score)
                    if not local_only:
                        flux_outcome = candidate_headers.get("X-Retake-FLUX-Status", flux_outcome)
                        flux_diagnostics = {key: value for key, value in candidate_headers.items() if key.startswith("X-Retake-FLUX-") and key != "X-Retake-FLUX-Status"}
                elif flux_outcome != "accepted" and not local_only:
                    flux_outcome = candidate_headers.get("X-Retake-FLUX-Status", flux_outcome)
                    if flux_outcome == "accepted":
                        flux_outcome = "finalist-not-selected"
                    flux_diagnostics = {key: value for key, value in candidate_headers.items() if key.startswith("X-Retake-FLUX-") and key != "X-Retake-FLUX-Status"}
                if not local_only:
                    skip_flux_once = defer_flux_retry(
                        candidate_headers.get("X-Retake-FLUX-Status", ""),
                        candidate_headers
                    )
                keep_identity_anchor()
                if collect_finalists:
                    finalists = retain_judge_finalists(finalists, (candidate_image, candidate_headers, ULTRA_VARIATIONS.index(variation) + 1), peak_identity)
            except Exception as error:
                print(f"[Ultra] Ek finalist atlandı: {type(error).__name__}", flush=True)
            finally:
                extra_budget.record(reason, best_spec != before_extra[0] or peak_identity > before_extra[1] + .001)
    judge_result = judge_headers("off" if judge is None else "not-consented")
    jury_retry_attempts = 0
    jury_runoff = 'not-attempted'
    jury_asked = 0
    jury_decided = 0
    if collect_finalists and step_plan.mode("jury") == "probe":
        # R38: the jury abstained in each of this person's last three jobs;
        # keep the verified local selection and skip the remote call.
        judge_result = judge_headers("learned-skip")
        print("[NVIDIA jüri] Son işlerde hep çekimser kaldı; bu işte atlandı, yerel seçim korundu.", flush=True)
    elif collect_finalists:
        def eligible_jury_rows():
            return [row for row in finalists if depth.name != "max" or max_peak_acceptable(row[1], peak_identity)]
        pool = judge_pool(best_result, best_headers, best_round, eligible_jury_rows(), peak_identity)
        # Deep/max may spend a small additional budget on unseen local settings
        # when the jury has no meaningful alternative. Never widen the identity
        # band, repeat an exact spec, send a weak candidate, or require a switch.
        jury_retry_limit = {"deep": 1, "max": 2}.get(depth.name, 0)
        jury_retry_started = clock()
        jury_seen = {spec for spec, _ in records} | extra_specs | editor_attempted | local_attempted | {best_spec}
        while (len(pool) < 2 and jury_retry_attempts < jury_retry_limit
               and clock() - jury_retry_started < 240
               and clock() - started < depth.client_timeout_seconds - 300):
            plan = plan_extra_spec(round_scores, best_spec, FACE_SWAP_VARIATIONS, records,
                                   jury_seen, editor_attempted, schedule, True, False, local_attempted)
            if plan is None:
                break
            spec, _ = plan
            if spec in jury_seen:
                break
            jury_seen.add(spec)
            local_attempted.add(spec)
            jury_retry_attempts += 1
            finalist_attempts += 1
            step_started = clock()
            try:
                if on_finalist is not None:
                    on_finalist()
                phase("extra", jury_retry_attempts, jury_retry_limit)
                retry_image, retry_headers = process_swap(
                    facefusion_dir, pixel_boost, enhancer_enabled,
                    with_refinement(parsed, spec[0], spec[1]), lambda *_a, **_k: None,
                    {**(caches or {}), "realism": None, "nim_editors": None}
                )
                retry_score = verified_candidate_score(retry_headers)
                if retry_score is None or retry_headers.get("X-Retake-Detail-Gate") not in DETAIL_GATE_OK:
                    continue
                records.append((spec, retry_headers))
                if retry_score > peak_identity:
                    peak_identity = retry_score
                    strongest = (retry_image, retry_headers, round_of(spec), spec)
                if candidate_allowed(retry_headers) and prefer_candidate(retry_headers, best_headers):
                    best_result, best_headers, best_round, best_spec = retry_image, retry_headers, round_of(spec), spec
                keep_identity_anchor()
                finalists = retain_judge_finalists(finalists, (retry_image, retry_headers, round_of(spec)), peak_identity)
                pool = judge_pool(best_result, best_headers, best_round, eligible_jury_rows(), peak_identity)
            except Exception as error:
                print(f"[Ultra] Jüri alternatif araması atlandı: {type(error).__name__}", flush=True)
            finally:
                timing["extra"].append(clock() - step_started)
        print(f"[NVIDIA jüri] Yerel ek arama: {jury_retry_attempts}; uygun farklı aday: {len(pool)}.", flush=True)
        if len(pool) < 2:
            judge_result = judge_headers("single-finalist", len(pool))
        else:
            if on_judge is not None:
                on_judge()
            judge_started = clock()
            try:
                bounds = parsed[6]["faceBounds"]
                if getattr(judge, "accepts_images", False):
                    # v28: review sheets (face + eye/mouth close-ups) from the delivered pixels.
                    verdict = judge([item[0] for item in pool], bounds, metadata.get("targetLandmarks"))
                else:
                    verdict = judge([face_crop_jpeg(item[0], bounds) for item in pool])
                pick = judged_winner(verdict, len(pool))
                # A split four-way vote is not a winner. In Max, permit
                # exactly one two-way comparison of already-consented
                # finalists, chosen locally; never relax consensus.
                jury_asked = 1
                first_agreement = verdict.get("agreement")
                deep_split = (type(first_agreement) in (int, float) and first_agreement <= JURY_RUNOFF_MIN_AGREEMENT)
                if (pick is None and depth.name == "max" and len(pool)>2
                        and verdict.get("reason")=="SPLIT_VOTE" and deep_split):
                    # R38: no option drew more than one vote; a two-way runoff
                    # of the same finalists abstained in every observed job.
                    jury_runoff = "skipped-deep-split"
                elif (pick is None and depth.name == "max" and len(pool)>2
                        and verdict.get("reason")=="SPLIT_VOTE"
                        and clock()-started < depth.client_timeout_seconds-300):
                    runoff = [pool[0], max(pool[1:],key=lambda row: verified_candidate_score(row[1]))]
                    jury_runoff = "attempted"
                    try:
                        if getattr(judge,"accepts_images",False):
                            second = judge([row[0] for row in runoff],bounds,metadata.get("targetLandmarks"))
                        else:
                            second = judge([face_crop_jpeg(row[0],bounds) for row in runoff])
                        second_pick = judged_winner(second,2)
                        if second_pick is not None:
                            pool,verdict,pick=runoff,second,second_pick
                            jury_runoff="consensus"
                        else:
                            jury_runoff="abstain"
                    except Exception:
                        jury_runoff="error"
                judge_seconds = clock() - judge_started
                jury_decided = 0 if pick is None else 1
                if pick is None:
                    outcome = "abstain"
                elif pick == 0:
                    outcome = "kept"
                elif (not candidate_allowed(pool[pick][1]) or not judge_quality_guard(pool[pick][1],best_headers)[0]):
                    outcome = "local-guard"
                else:
                    outcome = "switched"
                    best_result, best_headers, best_round = pool[pick]
                    if best_headers.get("X-Retake-NIM-Editor") == "retake-local/flux2-klein-4b":
                        flux_outcome = "accepted"
                        flux_diagnostics = {key: value for key, value in best_headers.items() if key.startswith("X-Retake-FLUX-") and key != "X-Retake-FLUX-Status"}
                    elif flux_outcome == "accepted":
                        flux_outcome = "finalist-not-selected"
                judge_result = judge_headers(outcome, len(pool), verdict)
                print(
                    f"[NVIDIA jüri] {len(pool)} finalist; karar={verdict.get('decision')}, "
                    f"oy={verdict.get('votes')}, uzlaşı={verdict.get('agreement')}; sonuç={outcome}.",
                    flush=True
                )
            except Exception as error:
                # The jury is advisory: never lose a verified local result.
                # An error is no evidence about usefulness: not recorded.
                jury_asked = 0
                judge_seconds = clock() - judge_started
                judge_result = judge_headers("error", len(pool), error=error)
                print(f"[NVIDIA jüri] Atlandı, yerel seçim korundu: {error}", flush=True)
    finalists = []

    # Spend the available interval trying distinct variants; when the GPU
    # finishes them faster, honor the explicit seven-minute minimum without
    # pointlessly running the identical model again. Failed jobs return early.
    remaining = minimum - (clock() - started)
    hold_started = clock()
    while remaining > 0:
        # R117: a finish request also ends the minimum-duration wait.
        if finish_now("hold"):
            break
        if on_hold is not None:
            on_hold(remaining)
        sleeper(min(5.0, remaining))
        remaining = minimum - (clock() - started)
    hold_seconds = clock() - hold_started
    if on_hold is not None:
        on_hold(0.0)

    # Recheck the job-wide maximum identity bound after advisory jury selection.
    keep_identity_anchor()
    # Final bytes, not the most recent editor attempt, determine acceptance.
    if best_headers.get("X-Retake-NIM-Editor") == "retake-local/flux2-klein-4b":
        flux_outcome = "accepted"
        flux_diagnostics = {k:v for k,v in best_headers.items() if k.startswith("X-Retake-FLUX-") and k != "X-Retake-FLUX-Status"}
    elif flux_outcome == "accepted" and best_headers.get("X-Retake-FLUX-Status") != "accepted":
        flux_outcome = "finalist-not-selected"
    realism_persistent = close_realism_service(realism_job)
    realism_summary = summarize_realism_attempts(best_headers, has_realism, realism_reports)
    target = identity_aspiration(best_headers)
    gain = identity_gain(best_headers)
    final = {
        **best_headers,
        "X-Retake-Portrait-Edit": ("accepted" if best_headers.get("X-Retake-Portrait-Edit") == "accepted"
                                  else portrait.status if portrait else "off"),
        "X-Retake-Portrait-Provider": portrait.provider if portrait else "",
        "X-Retake-Portrait-References": str(portrait.count if portrait else 0),
        **flux_diagnostics,
        **realism_summary,
        "X-Retake-Edit-Mode": "ultra",
        "X-Retake-Finalist-Attempts": str(finalist_attempts),
        "X-Retake-Extra-Search-Reasons": ",".join(extra_reasons),
        "X-Retake-Identity-Aspiration": "" if target is None else f"{target:.4f}",
        "X-Retake-Identity-Gain": "" if gain is None else f"{gain:.4f}",
        "X-Retake-Identity-Sufficient": (
            "unknown" if identity_sufficiency(best_headers) is None
            else "yes" if is_identity_sufficient(best_headers) else "no"
        ),
        **judge_result,
        "X-Retake-NVIDIA-Judge-Retry-Attempts": str(jury_retry_attempts),
        "X-Retake-NVIDIA-Judge-Runoff": jury_runoff,
        "X-Retake-FLUX-Status": "redraw-polish" if flux_skipped else final_flux_status(flux_outcome, flux_job),
        "X-Retake-Redraw-Polish": "on" if redraw_polish else "off",
        "X-Retake-FLUX-Failure": flux_job["failure"],
        "X-Retake-FLUX-Error-Class": flux_job["error_class"],
        "X-Retake-FLUX-Retry": flux_job["retry"],
        "X-Retake-FLUX-Time": f"launches:{flux_job['launches']},seconds:{round(flux_job['seconds'])}",
        "X-Retake-Ultra-Unverified": ",".join(f"{name}:{count}" for name, count in sorted(unverified.items())),
        "X-Retake-Extra-Search-Stop": extra_stop,
        "X-Retake-Ultra": "on",
        "X-Retake-Ultra-Rounds": str(completed),
        "X-Retake-Ultra-Attempted": str(attempted),
        "X-Retake-Ultra-Search-Stop": search_stop,
        "X-Retake-Early-Finish": ("v1;at=" + finish_seen[0]) if finish_seen else "off",
        "X-Retake-Ultra-Plateau-Shadow": low_identity_plateau_header(round_scores.values(), best_headers),
        "X-Retake-Ultra-Round-Trace": adaptive_trace_header(round_trace)[:1400],
        "X-Retake-Adaptive-Profile": ("on;stopped=" + ("yes" if search_stop == "adaptive-plateau" else "no"))
                                     if adaptive_profile else "off",
        "X-Retake-Adaptive-Rounds": adaptive_decision_header(round_trace, depth.name,
                                                             active=search_stop == "adaptive-plateau")[:240],
        "X-Retake-Multi-Objective": multi_objective_shadow(records, best_spec, best_headers),
        "X-Retake-Anatomy-First": anatomy_first_header(prefer_candidate),
        "X-Retake-Identity-Method": identity_method_shadow(records, best_headers),
        "X-Retake-Ultra-Peak-Identity": str(max(peak_identity, score_from_headers(best_headers))),
        "X-Retake-Ultra-Peak-Loss": f"{max(0.0, peak_identity-score_from_headers(best_headers)):.4f}",
        "X-Retake-Ultra-Peak-Guard": "max-bounded" if depth.name == "max" else "legacy",
        "X-Retake-Ultra-Peak-Restores": str(peak_restores),
        "X-Retake-Ultra-Winner": str(best_round),
        "X-Retake-Ultra-Elapsed": str(round(clock() - started, 1)),
        "X-Retake-Ultra-Realism-Policy": "finalist-only" if has_realism else "not-installed",
        "X-Retake-Ultra-Schedule": schedule_mode,
        "X-Retake-Ultra-Order": ",".join(str(v) for v in schedule[:8]),
        "X-Retake-Calibration-Samples": str(schedule_samples),
        "X-Retake-Calibration-Holdout": holdout_text,
        "X-Retake-Ultra-Depth": depth.name,
        "X-Retake-Ultra-Search-Budget": str(int(depth.search_seconds)),
        "X-Retake-Ultra-Refinements": f"{refine_wins}/{refine_attempts}",
        "X-Retake-Ultra-Refine-Stop": refine_stop,
        "X-Retake-Step-Budget": step_plan.header(),
        "X-Retake-FLUX-Stop": flux_job["stop"],
        "X-Retake-FLUX-Edits": f"{flux_job['useful']}/{flux_job['edits']}",
        "X-Retake-Ultra-Realism-Finalists": str(realism_finalists),
        "X-Retake-Ultra-Realism-Stop": ("worker-" + realism_job["disabled"] if realism_job["disabled"] else realism_stop),
        "X-Retake-Realism-Worker": (f"timeouts:{realism_job['timeouts']},recovered:{realism_job['recovered']},"
                                  f"duplicate-skips:{realism_job['duplicate_skips']}"),
        "X-Retake-Realism-Crash": crash_header(realism_job)[:120],
        "X-Retake-Realism-Reload": reload_header(realism_job)[:120],
        "X-Retake-Realism-Persistent": realism_persistent[:200],
        "X-Retake-Ultra-Timing": format_ultra_timing(timing, judge_seconds, hold_seconds, clock() - started),
        "X-Retake-Engine-Stats": engine_stats(pass_cache, cache_start, scorer_start),
        "X-Retake-Identity-Score-Cache": f"hits:{score_cache.hits},measured:{score_cache.measured},failed:{score_cache.failed}",
    }
    learn()
    if step_history is not None and step_bank:
        try:
            step_history.record(step_bank, {
                "refine": (refine_attempts, refine_wins),
                "flux": (flux_job["edits"], flux_job["useful"]),
                "jury": (jury_asked, jury_decided),
            })
        except Exception as error:  # advisory, never fails a job
            print(f"[Ultra] Adım bütçesi kaydı atlandı: {type(error).__name__}", flush=True)
    print(
        f"[Ultra] Sonuç: {completed} doğrulanmış tur, kazanan {best_round}. tur; "
        f"benzerlik={score_from_headers(best_headers)}; süre {final['X-Retake-Ultra-Elapsed']} sn.",
        flush=True
    )
    return best_result, final


def prune_jobs(now: float | None = None) -> int:
    """Retain a bounded result delivery window; never evict active jobs."""
    current = time.time() if now is None else now
    with JOBS_LOCK:
        terminal = sorted((item for item in JOBS.values()
                           if item.get("status") in {"done", "error"} and item.get("finished") is not None),
                          key=lambda item: item["finished"], reverse=True)
        expired = [item for index, item in enumerate(terminal)
                   if index >= MAX_KEPT_JOBS or current - item["finished"] >= JOB_RESULT_TTL_SECONDS]
        for item in expired:
            JOBS.pop(item["id"], None)
        return len(expired)


def cleanup_after_job(server: Any) -> dict[str, Any]:
    """Run while inference lock is held. Never touch other processes or files."""
    stats = {"pass_entries_cleared": 0, "objects_collected": 0, "ok": True}
    try:
        cache = getattr(server, "pass_cache", None)
        if cache is not None:
            stats["pass_entries_cleared"] = cache.clear()
    except Exception:
        stats["ok"] = False
    try:
        release_identity_scorer()
    except Exception:
        stats["ok"] = False
    try:
        # R118: a job that ended early must not leave a diffusion worker holding the GPU.
        stats["realism_workers_closed"] = close_all_realism_services()
    except Exception:
        stats["ok"] = False
    try:
        stats["objects_collected"] = gc.collect()
    except Exception:
        stats["ok"] = False
    stats["completed_at"] = time.time()
    server.last_job_cleanup = stats
    return stats


GENERATIVE_ERROR_TEXT = {
    "auth": "Sağlayıcı API anahtarı geçersiz veya yetkisiz. Kurulum betiğiyle anahtarı yeniden kaydet.",
    "quota": "Sağlayıcı kotası veya hız sınırı doldu (ücretli faturalandırma açık mı?). Biraz sonra yeniden dene.",
    "bad-request": "Sağlayıcı isteği kabul etmedi; model adı veya görseller uygun olmayabilir.",
    "server": "Sağlayıcı geçici bir hata verdi. Biraz sonra yeniden dene.",
    "timeout": "Sağlayıcı zamanında yanıt vermedi.",
    "network": "Sağlayıcıya bağlanılamadı; internet bağlantısını kontrol et.",
    "safety": "Sağlayıcı bu isteği güvenlik filtresi nedeniyle reddetti.",
    "no-image": "Sağlayıcı görsel döndürmedi.",
    "invalid-image": "Sağlayıcının döndürdüğü görsel okunamadı.",
    "too-large": "Gönderilen veya dönen görsel çok büyük.",
    "error": "Yeniden üretim başarısız oldu.",
}


LOCAL_GENERATIVE_ERROR_TEXT = {
    "server": "Yerel FLUX için ekran kartı veya sistem belleği yetmedi. Diğer programları kapatıp daha az adayla yeniden dene.",
    "timeout": "Yerel FLUX zamanında bitmedi. Daha az adayla yeniden dene.",
    "quota": "Yerel FLUX az önce hata verdi ve kısa bir bekleme süresinde. İki dakika sonra yeniden dene.",
    "error": "Yerel FLUX çalıştırılamadı; kurulumu tools\\setup_retake_flux2.ps1 ile kontrol et.",
    "no-image": "Yerel FLUX görsel döndürmedi.",
    "invalid-image": "Yerel FLUX çıktısı okunamadı.",
    "head-size": "Yeniden çizilen adayların hiçbirinde baş fotoğraf ölçeğinde değildi; ekrandaki sonuç korundu. "
                 "Yakın ve önden çekilmiş fotoğraflarda yüz değiştirme (Max) genellikle daha güvenlidir.",
}


def measure_redraw_faces(centroid: list[float], paths: list[Path]) -> Any:
    """R55: face boxes of the redraw head regions, from the same YOLO detector
    that scores identity. None when the persistent worker is not available:
    the head-size gate then reports unmeasured and leaves the browser's check."""
    scorer = IDENTITY_SCORER
    if scorer is not None and hasattr(scorer, "score_with_points"):
        return scorer.score_with_points(centroid, paths)   # R65: landmarks for the pose/expression report
    if scorer is None or not hasattr(scorer, "score_with_faces"):
        return None
    return scorer.score_with_faces(centroid, paths)


def job_telemetry_headers(clock: Any, sampler: Any, server: Any = None, budget: Any = None) -> dict[str, str]:
    """R56: report-only stage timing and device resources. Never fails a job.
    R57: the last finished job's values are kept for /health (no personal data).
    R104: the memory budget's checkpoints (shadow unless the guard flag is on)."""
    headers: dict[str, str] = {}
    if budget is not None:
        try:
            headers["X-Retake-Memory-Budget"] = budget.header()[:400]
        except Exception as error:
            headers["X-Retake-Memory-Budget"] = f"v1;status=error:{type(error).__name__}"[:80]
    try:
        sampler.stop()
        headers["X-Retake-Resources"] = sampler.header()[:560]
    except Exception as error:
        headers["X-Retake-Resources"] = f"v1;status=error:{type(error).__name__}"[:80]
    try:
        # R103 (report only): the same samples filed per stage, with an estimated bottleneck.
        headers["X-Retake-Stage-Resources"] = sampler.stage_header()[:900]
    except Exception as error:
        headers["X-Retake-Stage-Resources"] = f"v1;status=error:{type(error).__name__}"[:80]
    try:
        headers["X-Retake-Stage-Timing"] = clock.header()[:400]
    except Exception as error:
        headers["X-Retake-Stage-Timing"] = f"v1;status=error:{type(error).__name__}"[:80]
    if server is not None:
        try:
            total = re.search(r";total=(\d+(?:\.\d)?)$", headers["X-Retake-Stage-Timing"])
            server.last_job_telemetry = {"resources": headers["X-Retake-Resources"][:200],
                                         "total_seconds": float(total.group(1)) if total else None,
                                         "finished_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        except Exception:
            pass
    return headers


def run_generative_job(job: dict[str, Any], server: Any, request: dict[str, Any]) -> None:
    """R41: worker thread for /api/generate (owns INFERENCE_LOCK)."""
    clock = StageClock(queued=time.time() - float(job.get("created") or time.time()))
    sampler = ResourceSampler(stage=lambda: clock.current).start()
    budget = MemoryBudget()  # R104: shadow by default
    activate_memory_budget(budget)

    def progress(step: int, text: str) -> None:
        raise_if_cancelled(job)
        job["step"] = min(step, job["total"] - 1)
        job["stage"] = "Yeniden üretim · " + text
        job["stage_started"] = None
        clock.phase("references" if step == 0 else "measure" if "ölçülüyor" in text else "generate")

    terminal_status = "error"
    try:
        job["status"] = "running"
        config = generative.provider_config(request["provider"])
        if config is None:
            raise generative.GenerativeError("auth" if request["provider"] != "local" else "error",
                                             "Sağlayıcı bu bilgisayarda hazır değil.")
        identity_cache = getattr(server, "identity_cache", None)
        facefusion_dir = server.facefusion_dir

        def verify(paths: list[Path]) -> dict[str, Any]:
            key = references_digest(request["references"], f"{IDENTITY_VERIFIER_MODEL}:{IDENTITY_REPORT_VERSION}")
            report = identity_cache.get(key) if identity_cache else None
            if report is None:
                report = verify_reference_identity(facefusion_dir, paths)
                if identity_cache:
                    identity_cache.put(key, report)
            return report

        def measure(centroid: list[float], paths: list[Path]) -> list[float | None]:
            return score_identity(facefusion_dir, centroid, paths)

        semantic_options = {}
        variant = request.get("calibrationVariant")
        repair_eyewear = (config.provider == "local" and request.get("eyewearRemove") is True
                          and (variant == "eyewear" if variant is not None else os.environ.get("RETAKE_REDRAW_EYEWEAR_REPAIR") == "1"))
        semantic_enabled = variant in ("semantic", "eyewear") if variant is not None else os.environ.get("RETAKE_REDRAW_SEMANTIC_PARSE") == "1"
        if config.provider == "local" and (repair_eyewear or semantic_enabled):
            # Lazy: load only after FLUX releases its worker and face geometry exists.
            try:
                from .semantic_head_parser import make_parser, coverage
            except ImportError:
                from semantic_head_parser import make_parser, coverage
            parser_state = []
            def parse_semantic(image, points):
                if not parser_state:
                    parser_state.append(make_parser(facefusion_dir, masks=True))
                return parser_state[0](image,points) if parser_state[0] is not None else None
            semantic_options["semantic_parser"] = lambda image,points: coverage(parse_semantic(image,points))
            if repair_eyewear:
                semantic_options["repair_parser"] = parse_semantic
        with tempfile.TemporaryDirectory(prefix="retake-generative-") as temp_name:
            outcome = generative.generate_and_verify(
                request, config=config, temp_dir=Path(temp_name), verify_references=verify,
                score=measure, progress=progress, release_gpu=release_identity_scorer,
                measure_faces=measure_redraw_faces, **semantic_options)
        headers = dict(outcome.headers)
        if variant is not None:
            headers["X-Retake-Calibration-Variant"] = variant
        headers["X-Retake-Identity-Sufficient"] = (
            "unknown" if identity_sufficiency(headers) is None else "yes" if is_identity_sufficient(headers) else "no")
        headers["X-Retake-Quality-Revision"] = QUALITY_PIPELINE_REVISION
        headers["X-Retake-Identity-Model"] = IDENTITY_VERIFIER_MODEL
        headers["X-Retake-Finished-At"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        headers.update(job_telemetry_headers(clock, sampler, server, budget))
        remember_redraw_evidence(server, "delivered", headers)
        job["result"] = outcome.image
        job["headers"] = headers
        job["candidates"] = outcome.candidates
        job["step"] = job["total"]
        job["stage"] = "Yeniden üretim · en yakın aday seçildi"
        terminal_status = "done"
        store = getattr(server, "result_store", None)
        if variant is None and store is not None and not store.save(job):
            print("[Retake] Yeniden üretim sonucu yerel olarak saklanamadı; bellek sonucu korunuyor.", flush=True)
    except JobCancelled:
        remember_redraw_evidence(server, "cancelled", {})
        mark_cancelled(job)
    except generative.GenerativeError as error:
        remember_redraw_evidence(server, error.kind, getattr(error, "headers", None) or {})
        text = (LOCAL_GENERATIVE_ERROR_TEXT.get(error.kind) if request and request.get("provider") == "local" else None)
        job["http_status"], job["error"] = 502, text or GENERATIVE_ERROR_TEXT.get(error.kind, GENERATIVE_ERROR_TEXT["error"])
        print(f"[Retake] Yeniden üretim başarısız: {error.kind}", flush=True)
    except Exception as error:  # reported to the client through the job
        job["http_status"], job["error"] = _swap_error(error)
    finally:
        request = None
        sampler.stop()
        activate_memory_budget(None)
        try:
            job["stage"] = "Yeniden üretim · kaynaklar temizleniyor" if terminal_status != "done" else job["stage"]
            cleanup_after_job(server)
        finally:
            job["finished"] = time.time()
            job["status"] = terminal_status
            INFERENCE_LOCK.release()
        prune_jobs()


REDRAW_EVIDENCE_HEADERS = {
    "X-Retake-Redraw-Engine-Scales": "scales",
    "X-Retake-Redraw-Engine-Gate": "gate",
    "X-Retake-Redraw-Rescale-Shadow": "rescale_shadow",
    "X-Retake-Redraw-Multi-Metric": "multi_metric",
    "X-Retake-Redraw-Tone": "tone",
    "X-Retake-Redraw-Protected-Faces": "protected_faces",
    "X-Retake-Redraw-Transitions": "transitions",
    "X-Retake-Redraw-Pose": "pose",
    "X-Retake-Redraw-Gaze": "gaze",
    "X-Retake-Redraw-Light": "light",
    "X-Retake-Redraw-Proportions": "proportions",
    "X-Retake-Redraw-Outside": "outside",
}


def remember_redraw_evidence(server: Any, outcome: str, headers: dict[str, str]) -> None:
    """R58: the last local redraw's head measurements in /health, so a redraw that
    delivered nothing (every head too large) still reaches the diagnostic report."""
    evidence = {"outcome": re.sub(r"[^a-z-]", "", str(outcome))[:24] or "error"}
    for name, key in REDRAW_EVIDENCE_HEADERS.items():
        value = str(headers.get(name) or "")
        if value:
            evidence[key] = value[:240]
    evidence["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if server is not None and len(evidence) > 2:
        server.last_redraw_evidence = evidence


class JobCancelled(BaseException):
    """R137: the person cancelled the job. A BaseException on purpose: the
    pipeline's per-candidate `except Exception` handlers must never swallow it.
    It is raised only at safe points (stage callbacks between steps), never in
    the middle of a running GPU step, so every `finally` cleanup still runs."""


JOB_CANCELLED_TEXT = "İş isteğinle iptal edildi; sonuç üretilmedi. Aynı ayarlarla yeniden başlatabilirsin."

# R141: a job writes candidates, caches and the recovered result; starting one on a
# nearly full disk fails half-way. Refuse up front instead (less applying, safe).
DEFAULT_MIN_FREE_DISK_MB = 2048


def min_free_disk_mb() -> int:
    raw = os.environ.get("RETAKE_MIN_FREE_DISK_MB", "").strip()
    try:
        value = int(raw) if raw else DEFAULT_MIN_FREE_DISK_MB
    except ValueError:
        value = DEFAULT_MIN_FREE_DISK_MB
    return min(51200, max(512, value))


def free_disk_mb(folder: str | None = None, usage: Any = shutil.disk_usage) -> float | None:
    """Free space where jobs write temporary files; None when it cannot be read."""
    try:
        return float(usage(folder or tempfile.gettempdir()).free) / (1024 * 1024)
    except (OSError, ValueError, TypeError, AttributeError):
        return None


MODEL_CHECK_DELAY_SECONDS = 120
MODEL_CHECK_RETRY_SECONDS = 60


def model_integrity_summary(server: Any) -> dict[str, Any]:
    """R143: the background model check's result for /health (names and counts only)."""
    check = getattr(server, "model_check", None)
    if check is None:
        return {"status": "off"}
    try:
        return check.summary()
    except Exception:
        return {"status": "unmeasured"}


def start_model_integrity_check(server: Any, *, sleep: Any = time.sleep) -> threading.Thread | None:
    """R143: one CRC pass over the FaceFusion models, after start-up and only while
    no job runs, so it never slows a job. It reports; it never deletes or downloads."""
    if os.environ.get("RETAKE_MODEL_INTEGRITY", "").strip().lower() in {"0", "off", "false", "no"}:
        server.model_check = None
        return None
    server.model_check = BackgroundModelCheck(Path(server.facefusion_dir) / ".assets" / "models")

    def wait_then_check() -> None:
        sleep(MODEL_CHECK_DELAY_SECONDS)
        while INFERENCE_LOCK.locked():
            sleep(MODEL_CHECK_RETRY_SECONDS)
        server.model_check.run()

    thread = threading.Thread(target=wait_then_check, name="retake-model-integrity", daemon=True)
    thread.start()
    return thread


def low_disk_refusal(usage: Any = shutil.disk_usage, folders: tuple[str, ...] | None = None) -> str | None:
    """A Turkish refusal when a job folder has less than the minimum free; None otherwise.
    An unreadable disk never blocks a job (the job's own errors still apply)."""
    minimum = min_free_disk_mb()
    for folder in folders or (tempfile.gettempdir(), str(Path.home())):
        free = free_disk_mb(folder, usage)
        if free is not None and free < minimum:
            return (f"Diskte yer az: iş için en az {minimum} MB boş alan gerekiyor, {round(free)} MB var. "
                    "Geçici dosyaları temizleyip yeniden dene; fotoğrafların ve modellerin silinmedi.")
    return None


def raise_if_cancelled(job: dict[str, Any]) -> None:
    if job.get("cancel_requested") is True:
        raise JobCancelled()


def mark_cancelled(job: dict[str, Any]) -> None:
    job["cancelled"] = True
    job["http_status"], job["error"] = 409, JOB_CANCELLED_TEXT
    print("[Retake] İş kullanıcı isteğiyle iptal edildi; kaynaklar temizleniyor.", flush=True)


def run_job(job: dict[str, Any], server: Any, parsed: tuple) -> None:
    """Worker thread: long swaps must not depend on one open HTTP response
    (HTTPS tunnels cut responses that take longer than ~100 seconds)."""
    timings: StageTimings | None = getattr(server, "stage_timings", None)
    direct = job.get("direct_portrait", False)
    # R56 (Package B, report only): where the time went and the device memory peak.
    clock = StageClock(queued=time.time() - float(job.get("created") or time.time()))
    composite_parts = PartTimer()  # R153 (report only)
    sampler = ResourceSampler(stage=lambda: clock.current).start()
    budget = MemoryBudget()  # R104: shadow by default
    activate_memory_budget(budget)
    done_stage = "Referans portresi · işlem tamamlandı" if direct else "Ultra · en iyi sonuç seçildi"

    def hold(remaining: float) -> None:
        raise_if_cancelled(job)
        job["stage"] = with_note("Ultra · kalite taraması tamamlandı, 7 dakika süresi doluyor")
        job["minimum_remaining_seconds"] = round(remaining, 1)
        clock.phase("hold")
        # Actual inference has finished; mark 99% until requested minimum.
        job["step"] = job["total"] - 1
        job["stage_started"] = None  # do not log final waiting as GPU inference

    def finalist() -> None:
        # No false ETA: the diffusion worker's duration is GPU-dependent
        # and not covered by the bounded 420-second candidate search.
        raise_if_cancelled(job)
        job["stage"] = with_note("Ultra · en iyi yüz için son fotogerçekçilik geçişi")
        clock.phase("realism")
        job["step"] = job["total"] - 1
        job["stage_started"] = None

    def judging() -> None:
        raise_if_cancelled(job)
        route = "doğrudan NVIDIA" if judge_transport()[0] == "direct" else "Hafize"
        job["stage"] = with_note(f"Ultra · NVIDIA görsel jürisi finalistleri karşılaştırıyor ({route})")
        clock.phase("judge")
        job["step"] = job["total"] - 1
        job["stage_started"] = None

    def with_note(text: str) -> str:
        return f"{text} · {job['note']}" if job.get("note") else text

    def phase(kind: str, index: int, total: int) -> None:
        raise_if_cancelled(job)
        if kind == "input-matched":
            # R40: a fact about the input, not a step: keep the current stage
            # and add the note to every later progress line.
            job["note"] = "giriş yüzü zaten referans kişisine benziyor, değişiklik küçük tutulacak"
            job["stage"] = with_note(str(job.get("stage") or "Ultra"))
            return
        # Long depths: say which finishing step runs, without a false ETA.
        labels = {
            "refine": "ince ayar — kazanan ayarın çevresi ölçülüyor",
            "realism": "fotogerçekçilik finalisti",
            "extra": "ek kimlik finalisti",
        }
        job["stage"] = with_note(f"Ultra · {labels.get(kind, kind)} {index}/{max(index, total)}")
        clock.phase(kind)
        job["phase"] = kind
        job["step"] = job["total"] - 1
        job["stage_started"] = None

    def close_stage(now: float) -> None:
        current = job.get("step", 0)
        if timings is not None and current not in job["skipped"] and job.get("stage_started"):
            timings.record(JOB_STAGES[current % len(JOB_STAGES)], now - job["stage_started"])

    def progress(step: int, cached: bool = False) -> None:
        raise_if_cancelled(job)
        now = time.time()
        if step != job.get("step") and job.get("stage_started"):
            close_stage(now)
        # Stages jumped over (e.g. realism when it is not installed) were skipped.
        for skipped in range(int(job.get("step") or 0) + 1, step):
            job["skipped"].add(skipped)
        if cached:
            job["skipped"].add(step)
        job["step"] = step
        job["round"] = step // len(JOB_STAGES) + 1
        job["stage"] = with_note(
            ("Referans portresi · " if direct else f"Ultra {job['round']}/{len(ULTRA_VARIATIONS)} · ")
            + JOB_STAGES[step % len(JOB_STAGES)]
            + (" (önbellekten)" if cached else "")
        )
        job["stage_started"] = now
        clock.stage(step)

    terminal_status = "error"
    clock.phase("analysis")
    # R53 shadow mode: profile the target crop and record the advisory plan.
    # Pure CPU (~0.1 s), never fails the job, changes no decision.
    photo_headers: dict[str, str] = {}
    try:
        if not (isinstance(parsed, tuple) and len(parsed) == 7 and isinstance(parsed[6], dict)):
            raise LookupError("no parsed request")
        metadata_for_profile = parsed[6]
        editors = (configured_editors() if getattr(server, "dynamic_editors", False)
                   else getattr(server, "nim_editors", None)) or {}
        photo_headers = analyze_target(
            parsed[0], metadata_for_profile.get("faceBounds") or {}, metadata_for_profile.get("targetLandmarks"),
            {"realism": bool(getattr(server, "realism", None)),
             "flux": editors.get("retake-local/flux2-klein-4b") == 0},
            str(metadata_for_profile.get("qualityDepth") or "standard"))
    except Exception as error:  # analysis is advisory
        photo_headers = {"X-Retake-Photo-Profile": f"v1;status=error:{type(error).__name__}"[:80]}
    try:
        job["status"] = "running"
        raise_if_cancelled(job)
        result, headers = run_ultra_search(
            server.facefusion_dir, server.face_swapper_pixel_boost,
            server.face_enhancer_enabled, parsed, progress,
            {
                "identity": getattr(server, "identity_cache", None),
                "passes": getattr(server, "pass_cache", None),
                "shading": getattr(server, "shading_strength", None),
                "realism": getattr(server, "realism", None),
                "nim_editors": configured_editors() if getattr(server, "dynamic_editors", False) else getattr(server, "nim_editors", None),
                "nvidia_judge": getattr(server, "judge_factory", build_judge)(),
                "calibration": getattr(server, "calibration", None),
                "step_history": getattr(server, "step_history", None),
                "composite_parts": composite_parts
            },
            on_hold=hold, on_finalist=finalist, on_judge=judging, on_phase=phase,
            should_finish=lambda: job.get("finish_requested") is True
        )
        close_stage(time.time())
        job["result"] = result
        # R40: when the result was produced, so a report generated later (a
        # recovered result after an engine update) can say how old it is.
        try:
            composite_timing = composite_parts.header()[:300]
        except Exception as error:  # report only
            composite_timing = f"v1;status=error:{type(error).__name__}"[:80]
        job["headers"] = {**headers, **photo_headers, **job_telemetry_headers(clock, sampler, server, budget),
                          "X-Retake-Composite-Timing": composite_timing,
                          **rerun_header(parsed),
                          "X-Retake-Finished-At": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        job["step"] = job["total"]
        job["minimum_remaining_seconds"] = 0.0
        job["stage"] = done_stage
        terminal_status = "done"
        store = getattr(server, "result_store", None)
        if store is not None and not store.save(job):
            print("[Retake] Yerel sonuç saklama başarısız; bellek sonucu korunuyor.", flush=True)
    except JobCancelled:
        mark_cancelled(job)
    except Exception as error:  # reported to the client through the job
        job["http_status"], job["error"] = _swap_error(error)
    finally:
        # Drop uploaded crop buffers before collection. Child GPU processes
        # are already terminated by subprocess.run; their CUDA contexts exit.
        parsed = None
        sampler.stop()
        activate_memory_budget(None)
        try:
            job["stage"] = "Ultra · işlem sonrası kaynaklar temizleniyor"
            cleanup_after_job(server)
        finally:
            job["finished"] = time.time()
            job["status"] = terminal_status
            if terminal_status == "done":
                job["stage"] = done_stage
            INFERENCE_LOCK.release()
        prune_jobs()


def estimate_remaining(job: dict[str, Any], timings: StageTimings | None) -> float | None:
    if job.get("direct_portrait") or job["status"] not in {"queued", "running"}:
        return None
    minimum_remaining = (
        max(0.0, ULTRA_MIN_SECONDS - (time.time() - job["created"]))
        if "minimum_remaining_seconds" in job and "created" in job else 0.0
    )
    if timings is None or not isinstance(job.get("stage_started"), (int, float)) and "created" in job:
        return minimum_remaining if minimum_remaining > 0 else None
    total = job.get("total", len(JOB_STAGES))
    step = min(job.get("step", 0), total - 1)
    pending = [
        JOB_STAGES[index % len(JOB_STAGES)]
        for index in range(step, total) if index not in job["skipped"]
    ]
    if not pending:
        return minimum_remaining
    started = job.get("stage_started")
    in_current = max(0.0, time.time() - started) if step not in job["skipped"] and isinstance(started, (int, float)) else 0.0
    estimate = timings.remaining(pending, 0, in_current)
    if estimate is None:
        return minimum_remaining if minimum_remaining > 0 else None
    if "created" in job:
        # The v16 ETA projected ALL 24 potential rounds and claimed 73min
        # even though new rounds are forbidden after 420 seconds. Count only
        # the remaining search window plus the currently running CUDA stage.
        elapsed = max(0.0, time.time() - job["created"])
        remaining_window = max(0.0, float(job.get("search_budget_seconds", ULTRA_SEARCH_BUDGET_SECONDS)) - elapsed)
        current_stage = JOB_STAGES[step % len(JOB_STAGES)]
        current_eta = timings.remaining([current_stage], 0, in_current)
        estimate = min(estimate, remaining_window + max(0.0, current_eta or 0.0))
    return max(minimum_remaining, estimate)


def create_job(realism: bool = False, depth: str = ULTRA_DEFAULT_DEPTH, direct: bool = False,
               generative_candidates: int = 0) -> dict[str, Any]:
    if generative_candidates:
        # R41: identity check, one step per candidate, then measuring.
        job: dict[str, Any] = {
            "id": secrets.token_urlsafe(16), "status": "queued", "step": 0, "depth": "generative",
            "search_budget_seconds": 0, "stage": "Yeniden üretim · hazırlanıyor", "created": time.time(),
            "direct_portrait": True, "generative": True, "minimum_remaining_seconds": 0,
            "total": generative_candidates + 3, "round": 1, "skipped": set()
        }
        with JOBS_LOCK:
            JOBS[job["id"]] = job
        prune_jobs()
        return job
    settings = ultra_depth(depth)
    rounds = 1 if direct else len(ULTRA_VARIATIONS)
    job: dict[str, Any] = {
        "id": secrets.token_urlsafe(16), "status": "queued", "step": 0,
        "depth": settings.name, "search_budget_seconds": settings.search_seconds,
        "stage": ("Referans portresi · " if direct else f"Ultra 1/{rounds} · ") + JOB_STAGES[0], "created": time.time(),
        "direct_portrait": direct,
        "minimum_remaining_seconds": 0 if direct else ULTRA_MIN_SECONDS,
        "total": len(JOB_STAGES) * rounds,
        "round": 1,
        # Without realism, each round skips that step. It must never appear
        # in the ETA nor stall the progress display.
        "skipped": set() if realism else {
            REALISM_STAGE + index * len(JOB_STAGES)
            for index in range(rounds)
        }
    }
    with JOBS_LOCK:
        JOBS[job["id"]] = job
    prune_jobs()
    return job


class RetakeFaceFusionHandler(BaseHTTPRequestHandler):
    server_version = "RetakeFaceFusion/2.0"

    def log_message(self, fmt: str, *args: object) -> None:
        print("[Retake FaceFusion] " + (fmt % args), flush=True)

    @property
    def allowed_origins(self) -> set[str]:
        return self.server.allowed_origins  # type: ignore[attr-defined]

    @property
    def facefusion_dir(self) -> Path:
        return self.server.facefusion_dir  # type: ignore[attr-defined]

    def _is_loopback_host(self) -> bool:
        host = (self.headers.get("Host") or "").lower()
        port = self.server.server_port
        return host in {f"127.0.0.1:{port}", f"localhost:{port}"}

    def _host_allowed(self) -> bool:
        # Without pairing the service only answers requests addressed to
        # loopback. With pairing (phone / PWA through an HTTPS tunnel that
        # connects to loopback) any Host is accepted, but every request must
        # then carry the pairing code — see _paired().
        return self._is_loopback_host() or bool(self.server.pairing_token)  # type: ignore[attr-defined]

    def _paired(self) -> bool:
        token = self.server.pairing_token  # type: ignore[attr-defined]
        if not token:
            return True
        supplied = self.headers.get(PAIRING_HEADER) or ""
        if hmac.compare_digest(supplied.encode("utf-8"), token.encode("utf-8")):
            return True
        time.sleep(0.5)  # slow down guessing
        return False

    def _origin_allowed(self, required: bool = False) -> bool:
        origin = self.headers.get("Origin")
        if not origin:
            return not required
        return origin in self.allowed_origins

    def _cors_headers(self) -> None:
        origin = self.headers.get("Origin")
        if origin and origin in self.allowed_origins:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", f"Content-Type, {PAIRING_HEADER}")
        self.send_header("Access-Control-Max-Age", "600")
        self.send_header(
            "Access-Control-Expose-Headers",
            "X-Retake-Identity-Median-Similarity, X-Retake-Identity-Outliers, "
            "X-Retake-Identity-Photo-Level, X-Retake-Identity-Sufficient, X-Retake-Self-Fidelity, "
            "X-Retake-Ultra-Schedule, X-Retake-Ultra-Order, X-Retake-Calibration-Samples, X-Retake-Calibration-Holdout, "
            "X-Retake-Pixel-Boost, X-Retake-Face-Enhancer, X-Retake-Identity-Weighted-Votes, "
            "X-Retake-Variation, X-Retake-Similarity, X-Retake-Similarity-Before, X-Retake-Real-Face, "
            "X-Retake-Edit-Mode, X-Retake-Portrait-Edit, X-Retake-Portrait-Provider, X-Retake-Portrait-References, "
            "X-Retake-Realism, X-Retake-Realism-Status, X-Retake-Realism-Finalist-Statuses, X-Retake-Realism-Outputs, X-Retake-Realism-Merge-Attempts, X-Retake-Photo-Profile, X-Retake-Plan, X-Retake-Realism-Source, X-Retake-LoRA-Generated, X-Retake-Generic-Generated, X-Retake-LoRA-Visual-Passed, X-Retake-LoRA-Ranked, X-Retake-LoRA-Best-Cosine, X-Retake-Generic-Best-Cosine, X-Retake-Compositing, X-Retake-Alpha-Transport, X-Retake-Identity-Selection, "
            "X-Retake-Identity-Source, X-Retake-Texture-Source, "
            "X-Retake-Quality-Revision, X-Retake-Identity-Pixel-Scope, X-Retake-Finishing-Floor, X-Retake-Ultra, X-Retake-Ultra-Rounds, X-Retake-Ultra-Attempted, X-Retake-Ultra-Peak-Identity, X-Retake-Ultra-Winner, X-Retake-Ultra-Elapsed, "
            "X-Retake-Detail-Score, X-Retake-Detail-Regions, X-Retake-Regional-Edit, X-Retake-Input-Preparation, X-Retake-Lower-Texture, X-Retake-Reference-Appearance, X-Retake-Neck-Status, X-Retake-Neck-Pixels, X-Retake-Neck-Evidence, X-Retake-Rim-Cleanup, X-Retake-Rim-Stage, X-Retake-Rim-Fraction, X-Retake-Upper-Seam, X-Retake-Upper-Seam-Border-Gain, "
            "X-Retake-Lower-Face-Transfer, X-Retake-Jaw-Focused, X-Retake-Complete-Identity, "
            "X-Retake-Ultra-Realism-Policy, X-Retake-Face-Changed-Ratio, X-Retake-Face-Mean-Delta, X-Retake-NIM-Editor, "
            "X-Retake-Naturalness, X-Retake-Naturalness-Checks, X-Retake-Identity-Model, X-Retake-Shape-Twin, "
            "X-Retake-FLUX-Status, X-Retake-FLUX-Identity-Delta, X-Retake-FLUX-Detail-Delta, X-Retake-FLUX-Strength, X-Retake-FLUX-Blend-Mode, X-Retake-FLUX-Skin-Gain, "
            "X-Retake-Finalist-Attempts, X-Retake-Extra-Search-Reasons, X-Retake-Identity-Aspiration, X-Retake-Identity-Gain, X-Retake-Photo-Balance, X-Retake-Detail-Gate, "
            "X-Retake-NVIDIA-Judge, X-Retake-NVIDIA-Judge-Finalists, X-Retake-NVIDIA-Judge-Retry-Attempts, X-Retake-NVIDIA-Judge-Votes, "
            "X-Retake-NVIDIA-Judge-Agreement, X-Retake-NVIDIA-Judge-Models, X-Retake-NVIDIA-Judge-Error, X-Retake-NVIDIA-Judge-Reason, "
            "X-Retake-Identity-Reinforced, X-Retake-Reinforce-Guard, "
            "X-Retake-Ultra-Depth, X-Retake-Ultra-Search-Budget, X-Retake-Ultra-Refinements, X-Retake-Ultra-Refine-Stop, X-Retake-Step-Budget, X-Retake-FLUX-Stop, X-Retake-FLUX-Edits, "
            "X-Retake-Ultra-Realism-Finalists, X-Retake-Ultra-Search-Stop, X-Retake-Ultra-Plateau-Shadow, X-Retake-Ultra-Round-Trace, X-Retake-Adaptive-Rounds, X-Retake-Multi-Objective, X-Retake-Adaptive-Profile, X-Retake-Early-Finish, X-Retake-Realism-Persistent, X-Retake-Gaze-Repair, X-Retake-Lip-Repair, X-Retake-Beard-Repair, X-Retake-Scene-Tone, X-Retake-Anatomy-First, X-Retake-Identity-Method, X-Retake-Reference-Quality, X-Retake-Hair-Match, X-Retake-Restoration-Identity, X-Retake-Variation-Params, X-Retake-Variation-Refined, "
            "X-Retake-Fine-Features, X-Retake-Fine-Detail, X-Retake-Catchlights, X-Retake-Sclera, X-Retake-Catchlight-Detail, X-Retake-Sclera-Detail, X-Retake-Neck-Reason, X-Retake-Border-Channel, X-Retake-Tone-Shift, "
            "X-Retake-Fine-Quality, X-Retake-Mouth-Preservation, X-Retake-Mouth-Alignment, X-Retake-Eye-Opening, X-Retake-Eye-Height, X-Retake-Gaze-Shift, X-Retake-Lip-Tone, X-Retake-Beard-Tone, X-Retake-Skin-Tone, X-Retake-Tone-Drift, X-Retake-Scene-Light, X-Retake-Native-Skin, X-Retake-Native-Lower-Face, X-Retake-Redraw-Polish, X-Retake-Grain-Match, X-Retake-Grain-Detail, X-Retake-FLUX-Failure, X-Retake-FLUX-Error-Class, X-Retake-FLUX-Retry, X-Retake-FLUX-Time, X-Retake-Ultra-Unverified, X-Retake-Extra-Search-Stop, X-Retake-Ultra-Realism-Stop, X-Retake-Realism-Worker, X-Retake-Realism-Crash, X-Retake-Realism-Reload, X-Retake-Identity-Limit, X-Retake-Self-Correction, X-Retake-Self-Correction-Run, X-Retake-NVIDIA-Judge-Runoff, X-Retake-NVIDIA-Judge-Transient-Retry, X-Retake-Ultra-Timing, X-Retake-Engine-Stats, X-Retake-Identity-Score-Cache, X-Retake-NVIDIA-Judge-Layout, "
            "X-Retake-Input-Identity, X-Retake-Finished-At, "
            "X-Retake-Generative-Provider, X-Retake-Generative-Model, X-Retake-Generative-Requested, X-Retake-Generative-Delivered, "
            "X-Retake-Generative-Scores, X-Retake-Generative-Errors, X-Retake-Generative-References, X-Retake-Generative-Size, "
            "X-Retake-Generative-Aspect, X-Retake-Generative-Instruction, X-Retake-Generative-Cost, X-Retake-Generative-Rank, "
            "X-Retake-Generative-Region, X-Retake-Generative-Attempt, "
            "X-Retake-Redraw-Engine-Scales, X-Retake-Redraw-Engine-Gate, X-Retake-Redraw-Output-Aspect, "
            "X-Retake-Stage-Timing, X-Retake-Resources, X-Retake-Stage-Resources, X-Retake-Memory-Budget, X-Retake-Redraw-Rescale-Shadow, X-Retake-Redraw-Multi-Metric, X-Retake-Redraw-Tone, X-Retake-Redraw-Tone-Repair, X-Retake-Redraw-Protected-Faces, X-Retake-Redraw-Transitions, X-Retake-Redraw-Pose, X-Retake-Redraw-Gaze, X-Retake-Redraw-Light, X-Retake-Redraw-Proportions, X-Retake-Redraw-Box, X-Retake-Redraw-Outside, X-Retake-Redraw-Eyewear-Shadow, X-Retake-Redraw-Expression-Lock, X-Retake-Redraw-Eyewear-Repair, X-Retake-Redraw-Semantic, X-Retake-Redraw-Worker-Timing, X-Retake-Composite-Timing, X-Retake-Rerun"
        )
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")

    def _send_json(self, status: int, payload: dict[str, object]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._cors_headers()
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        if not self._host_allowed() or not self._origin_allowed(required=True):
            self._send_json(403, {"ok": False, "error": "Origin veya Host izinli değil."})
            return
        self.send_response(204)
        self._cors_headers()
        self.end_headers()

    def do_GET(self) -> None:
        if not self._host_allowed() or not self._origin_allowed():
            self._send_json(403, {"ok": False, "error": "Origin veya Host izinli değil."})
            return
        if not self._paired():
            self._send_json(401, {
                "ok": False, "pairing_required": True,
                "error": "Eşleştirme kodu gerekli veya hatalı."
            })
            return
        if self.path.startswith("/api/jobs/"):
            self._send_job(self.path[len("/api/jobs/"):])
            return
        if self.path == "/api/calibration":
            store = getattr(self.server, "calibration", None)
            # Numbers only: per-variant counts and means, no images.
            self._send_json(200, {"ok": True, **(store.summary() if store else {"enabled": False, "banks": {}})})
            return
        if self.path != "/health":
            self._send_json(404, {"ok": False, "error": "Uç nokta bulunamadı."})
            return

        script = self.facefusion_dir / "facefusion.py"
        providers: list[str] = []
        provider_error = None
        try:
            import onnxruntime as ort  # type: ignore
            providers = list(ort.get_available_providers())
        except Exception as error:
            provider_error = str(error)

        editors = configured_editors() if getattr(self.server, "dynamic_editors", False) else getattr(self.server, "nim_editors", {}) or {}
        local_portrait = PortraitEdit.for_job({}, editors)
        try:
            from .personal_lora_policy import selection
        except ImportError:
            from personal_lora_policy import selection
        personal_path, personal_mode = selection(self.server.realism["models"]) if getattr(self.server,"realism",None) else (None,"off")
        payload = {
            "ok": script.is_file(),
            "direct_portrait": True,
            "local_portrait_references": local_portrait.limit if local_portrait else 0,
            "engine": "facefusion",
            "version": "3.9.2",
            "model": HYBRID_PROFILE_VERSION,
            "openai_portrait_configured": openai_available(),
            "quality_revision": QUALITY_PIPELINE_REVISION,
            "max_peak_identity_guard": True,
            "max_peak_loss": MAX_PEAK_LOSS,
            "visible_identity_verification": True,
            "job_local_identity_score_cache": True,
            "finishing_identity_guard": True,
            "cumulative_finishing_guard": True,
            "flux_texture_alternatives": True,
            "distinct_extra_search": True,
            "jury_local_quality_guard": True,
            "lossless_preblended_transport": True,
            "final_face_edit_proof": True,
            "regional_detail_gate": True,
            "ultra_learning": bool(getattr(getattr(self.server, "calibration", None), "enabled", False)),
            "self_test_benchmark": True,
            "neck_harmonization": True,
            "regional_edit_evidence": True,
            "lower_face_texture_evidence": True,
            "native_input_recovery": True,
            "reference_appearance_tiebreak": True,
            "adaptive_finalists": True,
            "angular_reference_sources": True,
            "multi_angle_identity_ensemble": True,
            "maximum_angular_candidates": 3,
            "head_view_route": True,
            "head_view_mask_guard": True,
            "nvidia_judge": getattr(self.server, "judge_status", judge_status)(),
            "nvidia_judge_transport": judge_transport()[0],
            "nim_editors_configured": list(editors),
            "managed_flux2": editors.get("retake-local/flux2-klein-4b") == 0,
            "managed_flux2_diagnostics": managed_diagnostics(),
            "auto_update": auto_update_summary(),
            "step_budget": step_budget_summary(getattr(self.server, "step_history", None)),
            # R40: inputs that already show the person keep small edits and
            # end the search early instead of failing the change gate.
            "input_identity_awareness": True,
            # R41: regeneration providers usable on this computer (no secrets).
            "generative": generative.summary(),
            "identity_model": IDENTITY_MODEL,
            "identity_models": list(IDENTITY_MODELS),
            "identity_verifier": IDENTITY_VERIFIER_MODEL,
            "identity_verification": "local-arcface-medoid-screen",
            "appearance_model": APPEARANCE_MODEL,
            "pixel_boost": self.server.face_swapper_pixel_boost,  # type: ignore[attr-defined]
            "face_enhancer_enabled": self.server.face_enhancer_enabled,  # type: ignore[attr-defined]
            "face_enhancer_model": FACE_ENHANCER_MODEL if self.server.face_enhancer_enabled else None,  # type: ignore[attr-defined]
            "face_enhancer_blend": FACE_ENHANCER_BLEND if self.server.face_enhancer_enabled else 0,
            "face_mask_types": list(FACE_MASK_TYPES),
            "face_parser_model": FACE_PARSER_MODEL,
            "face_occluder_model": FACE_OCCLUDER_MODEL,
            "face_mask_regions": list(FACE_MASK_REGIONS),
            "profile_references": MAX_REFERENCES,
            "ultra_mode": True,
            "ultra_rounds": len(ULTRA_VARIATIONS),
            "ultra_min_seconds": ULTRA_MIN_SECONDS,
            "ultra_search_budget_seconds": ULTRA_SEARCH_BUDGET_SECONDS,
            # v23: selectable quality depth (longer search, refinement,
            # several realism finalists) and a job-sized pass cache.
            "quality_depths": True,
            # R114: opt-in adaptive finishing (metadata.adaptiveProfile).
            "adaptive_profile": True,
            # v24: mesh-guided finishing of eyes, brows, lips, nose tip,
            # teeth, catchlights and eye whites (verified per candidate).
            "fine_features": True,
            # v25: models loaded once per job for ArcFace measurements.
            "identity_scorer": IDENTITY_SCORER.describe() if IDENTITY_SCORER is not None else {"enabled": False},
            "ultra_depths": depth_summary(),
            "ultra_default_depth": ULTRA_DEFAULT_DEPTH,
            "pass_cache": (
                self.server.pass_cache.describe()  # type: ignore[attr-defined]
                if hasattr(getattr(self.server, "pass_cache", None), "describe") else None
            ),
            "async_jobs": True,
            "caches": True,
            "background_mode": os.environ.get('RETAKE_BACKGROUND') == '1',
            "busy": INFERENCE_LOCK.locked(),
            "local_calibration": os.environ.get("RETAKE_LOCAL_CALIBRATION") == "1",
            # R105: local test catalog (scenario names only; the photos stay on this computer).
            "benchmark_catalog": True,
            "benchmark_cases": [row["slug"] for row in benchmark_cases()],
            # R117: a running Ultra search can be finished early with its best verified candidate.
            "early_finish": True,
            "job_cancel": True,
            # R141: free space where jobs write; a job is refused below the minimum.
            "disk_free_mb": (lambda free: round(free) if free is not None else None)(free_disk_mb()),
            "disk_min_mb": min_free_disk_mb(),
            # R143: FaceFusion model CRC check, once after start-up while idle.
            "model_integrity": model_integrity_summary(self.server),
            # R118: opt-in persistent realism worker (RETAKE_PERSISTENT_REALISM=1), default off.
            "persistent_realism": persistent_realism_enabled(),
            # R119: opt-in self-correction executor (RETAKE_SELF_CORRECTION=1), default off.
            "self_correction_executor": self_correction_enabled(),
            # R129: one pass per region (opt-in) and the extra-pass time budget.
            "self_correction_regions": self_correction_regions_enabled(),
            "self_correction_budget_s": self_correction_budget(),
            # R120: opt-in gaze repair (RETAKE_GAZE_REPAIR=1), default off.
            "gaze_repair": os.environ.get("RETAKE_GAZE_REPAIR") == "1",
            # R121: opt-in lip/teeth tone repair (RETAKE_LIP_REPAIR=1), default off.
            "lip_repair": os.environ.get("RETAKE_LIP_REPAIR") == "1",
            # R122: opt-in beard tone repair (RETAKE_BEARD_REPAIR=1), default off.
            "beard_repair": os.environ.get("RETAKE_BEARD_REPAIR") == "1",
            # R128: opt-in expression lock for the local redraw prompt, default off.
            "expression_lock": os.environ.get("RETAKE_REDRAW_EXPRESSION_LOCK") == "1",
            "scene_tone": os.environ.get("RETAKE_SCENE_TONE") == "1",
            "anatomy_first": os.environ.get("RETAKE_ANATOMY_FIRST") == "1",
            "reference_weights": os.environ.get("RETAKE_REFERENCE_WEIGHTS") == "1",
            # R115: local FLUX redraw requests can be captured and replayed too.
            "benchmark_redraw": True,
            "benchmark_redraw_cases": [row["slug"] for row in benchmark_cases(kind="redraw")],
            "cleanup_after_job": True,
            "last_job_cleanup": getattr(self.server, 'last_job_cleanup', None),
            "job_result_ttl_seconds": JOB_RESULT_TTL_SECONDS,
            "local_result_recovery": getattr(self.server, "result_store", None) is not None,
            # R154: a re-run of the same photo and settings gets new realism seeds.
            "rerun_seeds": True,
            "local_result_ttl_seconds": DISK_RESULT_TTL_SECONDS if getattr(self.server, "result_store", None) is not None else 0,
            "paired": bool(self.server.pairing_token),  # type: ignore[attr-defined]
            "providers": providers,
            "cuda": "CUDAExecutionProvider" in providers,
            # R57: device VRAM now (cached 15 s, device-wide) and the last job's R56 telemetry.
            "gpu": gpu_snapshot(),
            "last_job_telemetry": getattr(self.server, "last_job_telemetry", None),
            # R58: last local redraw's head scales, gate and shrink shadow (also when nothing was delivered).
            "last_redraw_evidence": getattr(self.server, "last_redraw_evidence", None),
            "realism": bool(getattr(self.server, "realism", None)),
            "personal_model": personal_path is not None,
            "personal_model_mode": personal_mode,
            "personal_model_independently_validated": personal_mode == "validated",
            "provider_error": provider_error,
            "error": None if script.is_file() else f"FaceFusion dosyası bulunamadı: {script}"
        }
        # R130: one honest map of the editing paths this PC can use (report only).
        try:
            payload["orchestration"] = orchestration_summary(payload)
        except Exception as error:
            payload["orchestration"] = {"error": type(error).__name__}
        self._send_json(200, payload)

    def _send_job(self, tail_path: str) -> None:
        job_id, _, action = tail_path.partition("/")
        with JOBS_LOCK:
            job = JOBS.get(job_id)
        if job is None and action in {"", "result"}:
            store = getattr(self.server, "result_store", None)
            if store is not None:
                job = store.load(job_id)
        candidate = re.fullmatch(r"candidate/([1-9])", action)
        if candidate is not None:
            # R41: the other verified candidates of a regeneration job (memory only).
            rows = job.get("candidates") if job is not None and job.get("status") == "done" else None
            index = int(candidate.group(1)) - 1
            if not rows or index >= len(rows):
                self._send_json(404, {"ok": False, "error": "Aday bulunamadı veya süresi doldu."})
                return
            image, value = rows[index]
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(image)))
            self.send_header("X-Retake-Similarity", "" if value is None else f"{value:.4f}")
            self.send_header("X-Retake-Generative-Rank", str(index + 1))
            self._cors_headers()
            self.end_headers()
            self.wfile.write(image)
            return
        if job is None or action not in {"", "result"}:
            self._send_json(404, {"ok": False, "error": "İş bulunamadı veya süresi doldu."})
            return
        if action == "":
            self._send_json(200, {
                "ok": job["status"] != "error",
                "status": job["status"],
                "step": job["step"],
                "total": job.get("total", len(JOB_STAGES)),
                "round": job.get("round", 1),
                "ultra": not job.get("direct_portrait"),
                "generative": bool(job.get("generative")),
                "depth": job.get("depth", ULTRA_DEFAULT_DEPTH),
                "phase": job.get("phase", "search"),
                "finish_requested": job.get("finish_requested") is True,
                # R137: a job can be cancelled at its next safe point.
                "cancel_requested": job.get("cancel_requested") is True,
                "cancelled": job.get("cancelled") is True,
                "minimum_remaining_seconds": (
                    max(0.0, round(ULTRA_MIN_SECONDS - (time.time() - job["created"]), 1))
                    if not job.get("direct_portrait") and job["status"] in {"running", "queued"}
                    else 0.0
                ),
                "stage": job["stage"],
                "elapsed": round((job.get("finished") or time.time()) - job["created"], 1),
                "error": job.get("error"),
                "http_status": job.get("http_status"),
                "eta_seconds": (
                    None if (eta := estimate_remaining(job, getattr(self.server, "stage_timings", None))) is None
                    else round(eta)
                )
            })
            return
        if job["status"] != "done":
            self._send_json(409, {"ok": False, "error": "Sonuç henüz hazır değil."})
            return
        result = job["result"]
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(result)))
        for name, value in job["headers"].items():
            self.send_header(name, value)
        self._cors_headers()
        self.end_headers()
        self.wfile.write(result)

    def _head_view(self) -> None:
        # Called only after the same origin/host/pairing checks as face-swap.
        if not self._is_loopback_host():
            self._send_json(403, {"ok": False, "error": "Kafa motoru yalnız doğrudan yerel bağlantıda çalışır."})
            return
        length = self.headers.get("Content-Length", "")
        if not length.isdigit() or not 0 < int(length) <= MAX_HEAD_REQUEST:
            self._send_json(413, {"ok": False, "error": "Kafa isteği boyutu geçersiz."})
            return
        if self.headers.get("Content-Type","").split(";")[0].strip().lower() != "application/json":
            self._send_json(415, {"ok": False, "error": "JSON gerekli."})
            return
        if not INFERENCE_LOCK.acquire(blocking=False):
            self._send_json(409, {"ok": False, "error": "Retake başka bir fotoğrafı işliyor."})
            return
        try:
            editors = configured_editors() if getattr(self.server, "dynamic_editors", False) else getattr(self.server, "nim_editors", {})
            payload = json.loads(self.rfile.read(int(length)))
            if not isinstance(payload, dict) or "mask" not in payload:
                raise ValueError("Koruma maskesi gerekli.")
            result = generate_head_view(payload, editors)
            self.send_response(200)
            self.send_header("Content-Type","image/png")
            self.send_header("Content-Length",str(len(result)))
            self._cors_headers()
            self.end_headers()
            self.wfile.write(result)
        except (ValueError, OSError) as error:
            self._send_json(400, {"ok": False, "error": "Kafa kırpımı, koruma maskesi veya aday geçersiz; değişiklik yoksa başka referans dene."})
        except Exception:
            self._send_json(503, {"ok": False, "error": "Yerel FLUX çalıştırılamadı; kurulumu ve motor durumunu kontrol et."})
        finally:
            INFERENCE_LOCK.release()

    def _finish_job(self, job_id: str) -> None:
        """R117: ask a running Ultra search to stop searching and deliver its best
        verified candidate. Only sets a flag; the job finishes on its own thread."""
        length = self.headers.get("Content-Length")
        if length and length.isdigit() and 0 < int(length) <= 4096:
            self.rfile.read(int(length))
        with JOBS_LOCK:
            job = JOBS.get(job_id)
            if job is None:
                self._send_json(404, {"ok": False, "error": "İş bulunamadı veya süresi doldu."})
                return
            if job.get("generative") or job.get("direct_portrait"):
                self._send_json(409, {"ok": False, "error": "Bu iş erken bitirilemez; kendi süresinde tamamlanır."})
                return
            if job.get("status") not in ("queued", "running"):
                self._send_json(409, {"ok": False, "error": "İş zaten tamamlandı."})
                return
            job["finish_requested"] = True
        print("Erken bitirme istendi: arama en iyi doğrulanmış adayla sonlanacak.", flush=True)
        self._send_json(202, {"ok": True, "finish": "requested"})

    def _cancel_job(self, job_id: str) -> None:
        """R137: ask a running job to stop at its next safe point and deliver
        nothing. Only sets a flag; the job's own thread cleans up and releases
        the GPU. Results already delivered and saved results are untouched."""
        length = self.headers.get("Content-Length")
        if length and length.isdigit() and 0 < int(length) <= 4096:
            self.rfile.read(int(length))
        with JOBS_LOCK:
            job = JOBS.get(job_id)
            if job is None:
                self._send_json(404, {"ok": False, "error": "İş bulunamadı veya süresi doldu."})
                return
            if job.get("status") not in ("queued", "running"):
                self._send_json(409, {"ok": False, "error": "İş zaten tamamlandı."})
                return
            job["cancel_requested"] = True
        print("İptal istendi: iş bir sonraki güvenli noktada durdurulacak.", flush=True)
        self._send_json(202, {"ok": True, "cancel": "requested"})

    def _generate(self) -> None:
        """R41: start a regeneration job (same origin, host and pairing checks as face-swap)."""
        disk = low_disk_refusal()
        if disk:
            self._send_json(507, {"ok": False, "low_disk": True, "error": disk})
            return
        if not INFERENCE_LOCK.acquire(blocking=False):
            self._send_json(409, {"ok": False, "error": "Retake şu anda başka bir fotoğrafı işliyor."})
            return
        started = False
        try:
            length_header = self.headers.get("Content-Length")
            if not length_header or not length_header.isdigit():
                self._send_json(411, {"ok": False, "error": "Content-Length gerekli."})
                return
            content_length = int(length_header)
            if content_length <= 0 or content_length > MAX_REQUEST_BYTES:
                self._send_json(413, {"ok": False, "error": "İstek boyutu izin verilen sınırı aşıyor."})
                return
            content_type = self.headers.get("Content-Type", "")
            if not content_type.lower().startswith("multipart/form-data;"):
                self._send_json(415, {"ok": False, "error": "multipart/form-data gerekli."})
                return
            body = self.rfile.read(content_length)
            request = parse_generative_multipart(content_type, body)
            variant = request.get("calibrationVariant")
            if variant is not None:
                # Explicit local-only lab, not a remotely accessible experimental switch.
                if (os.environ.get("RETAKE_LOCAL_CALIBRATION") != "1" or not self._is_loopback_host()
                        or self.headers.get("Origin") not in ("http://127.0.0.1:4173","http://localhost:4173")
                        or not self.server.pairing_token or self.client_address[0] not in ("127.0.0.1","::1")):
                    self._send_json(403, {"ok":False,"error":"Yerel kalibrasyon etkin değil."})
                    return
                try:
                    from .calibration_lab import model_integrity
                except ImportError:
                    from calibration_lab import model_integrity
                if not all(v == "verified" for v in model_integrity(self.facefusion_dir,variant in ("semantic","eyewear")).values()):
                    self._send_json(409, {"ok":False,"error":"Yerel model bütünlüğü doğrulanmadı."})
                    return
            if generative.provider_config(request["provider"]) is None:
                self._send_json(503, {"ok": False, "error": (
                    "Bu bilgisayarda yerel FLUX.2 Klein kurulu değil (tools\\setup_retake_flux2.ps1)."
                    if request["provider"] == "local" else
                    "Bu sağlayıcının API anahtarı motor bilgisayarında kayıtlı değil.")})
                return
            if not (self.facefusion_dir / "facefusion.py").is_file():
                self._send_json(503, {"ok": False, "error": "FaceFusion kurulumu bulunamadı. Kurulum betiğini çalıştır."})
                return
            # R115: keep this exact local FLUX redraw request on this computer for
            # benchmark replays (never a replay itself, never a cloud provider).
            capture = None
            scenario = request.get("benchmarkCase")
            if scenario and not self.headers.get(BENCHMARK_REPLAY_HEADER):
                try:
                    capture = save_benchmark_case(scenario, body, content_type, revision=QUALITY_PIPELINE_REVISION,
                                                  depth=None, kind="redraw")
                except Exception as error:  # a capture failure never blocks the job
                    capture = f"refused:{type(error).__name__}"
                print(f"Test kataloğu (yeniden çizim): {scenario} senaryosu "
                      f"{'kaydedildi' if capture == 'saved' else 'kaydedilemedi (' + str(capture) + ')'}.", flush=True)
            del body
            job = create_job(generative_candidates=request["candidates"])
            threading.Thread(target=run_generative_job, args=(job, self.server, request), daemon=True,
                             name=f"retake-generate-{job['id'][:6]}").start()
            started = True  # the worker thread now owns INFERENCE_LOCK
            receipt = {"ok": True, "job_id": job["id"], "total": job["total"], "ultra": False, "generative": True}
            if capture is not None:
                receipt["benchmark_capture"] = capture if capture == "saved" else str(capture)[:40]
            self._send_json(202, receipt)
        except ValueError as error:
            self._send_json(400, {"ok": False, "error": str(error)})
        except (BrokenPipeError, ConnectionResetError):
            print("İstemci bağlantıyı kapattı.", flush=True)
        except Exception as error:
            self._send_json(500, {"ok": False, "error": f"Yeniden üretim isteği işlenemedi: {error}"})
        finally:
            if not started:
                INFERENCE_LOCK.release()

    def _reset_calibration(self) -> None:
        """R133: the user starts the learned Ultra order again. The old store
        is kept as a dated backup; never while a photo is being processed."""
        store = getattr(self.server, "calibration", None)
        if store is None:
            self._send_json(200, {"ok": True, "result": "disabled"})
            return
        if not INFERENCE_LOCK.acquire(blocking=False):
            self._send_json(409, {"ok": False, "error": "Retake şu anda bir fotoğrafı işliyor; kalibrasyon sıfırlanmadı."})
            return
        try:
            result = store.reset()
        except OSError as error:
            self._send_json(500, {"ok": False, "error": f"Kalibrasyon sıfırlanamadı ({type(error).__name__})."})
            return
        finally:
            INFERENCE_LOCK.release()
        self._send_json(200, {"ok": True, "result": result})

    def do_POST(self) -> None:
        if not self._host_allowed() or not self._origin_allowed(required=True):
            self._send_json(403, {"ok": False, "error": "Bu web kaynağından gelen isteğe izin verilmiyor."})
            return
        if not self._paired():
            self._send_json(401, {
                "ok": False, "pairing_required": True,
                "error": "Eşleştirme kodu gerekli veya hatalı."
            })
            return
        if self.path == "/api/head-view":
            self._head_view()
            return
        if self.path == "/api/generate":
            self._generate()
            return
        finish = re.fullmatch(r"/api/jobs/([A-Za-z0-9_-]{8,128})/finish", self.path)
        if finish is not None:
            self._finish_job(finish.group(1))
            return
        cancel = re.fullmatch(r"/api/jobs/([A-Za-z0-9_-]{8,128})/cancel", self.path)
        if cancel is not None:
            self._cancel_job(cancel.group(1))
            return
        if self.path == "/api/calibration/reset":
            self._reset_calibration()
            return
        if self.path != "/api/face-swap":
            self._send_json(404, {"ok": False, "error": "Uç nokta bulunamadı."})
            return
        disk = low_disk_refusal()
        if disk:
            self._send_json(507, {"ok": False, "low_disk": True, "error": disk})
            return
        if not INFERENCE_LOCK.acquire(blocking=False):
            self._send_json(409, {"ok": False, "error": "Retake şu anda başka bir fotoğrafı işliyor."})
            return

        started = False
        try:
            length_header = self.headers.get("Content-Length")
            if not length_header or not length_header.isdigit():
                self._send_json(411, {"ok": False, "error": "Content-Length gerekli."})
                return
            content_length = int(length_header)
            if content_length <= 0 or content_length > MAX_REQUEST_BYTES:
                self._send_json(413, {"ok": False, "error": "İstek boyutu izin verilen sınırı aşıyor."})
                return
            content_type = self.headers.get("Content-Type", "")
            if not content_type.lower().startswith("multipart/form-data;"):
                self._send_json(415, {"ok": False, "error": "multipart/form-data gerekli."})
                return

            body = self.rfile.read(content_length)
            parsed = parse_multipart(content_type, body)
            if not (self.facefusion_dir / "facefusion.py").is_file():
                self._send_json(503, {"ok": False, "error": "FaceFusion kurulumu bulunamadı. Kurulum betiğini çalıştır."})
                return

            job_metadata = parsed[6] if isinstance(parsed, tuple) and len(parsed) == 7 and isinstance(parsed[6], dict) else {}
            depth = job_metadata.get("qualityDepth", ULTRA_DEFAULT_DEPTH)
            direct = bool(job_metadata.get("directPortrait"))
            # R105: the user picked a test scenario; keep this exact request on this
            # computer for local benchmark replays (never for a replay itself).
            capture = None
            scenario = benchmark_case(job_metadata.get("benchmarkCase"))
            if scenario and not self.headers.get(BENCHMARK_REPLAY_HEADER):
                try:
                    capture = save_benchmark_case(scenario, body, content_type,
                                                  revision=QUALITY_PIPELINE_REVISION, depth=depth)
                except Exception as error:  # a capture failure never blocks the job
                    capture = f"refused:{type(error).__name__}"
                print(f"Test kataloğu: {scenario} senaryosu {'kaydedildi' if capture == 'saved' else 'kaydedilemedi (' + str(capture) + ')'}.", flush=True)
            del body
            job = create_job(bool(getattr(self.server, "realism", None)) and not direct, depth, direct)
            threading.Thread(
                target=run_job, args=(job, self.server, parsed), daemon=True,
                name=f"retake-job-{job['id'][:6]}"
            ).start()
            started = True  # the worker thread now owns INFERENCE_LOCK
            receipt = {"ok": True, "job_id": job["id"], "total": job["total"], "ultra": not direct}
            if capture is not None:
                receipt["benchmark_capture"] = capture if capture == "saved" else str(capture)[:40]
            self._send_json(202, receipt)
        except ValueError as error:
            self._send_json(400, {"ok": False, "error": str(error)})
        except (BrokenPipeError, ConnectionResetError):
            print("İstemci bağlantıyı kapattı.", flush=True)
        except Exception as error:
            self._send_json(500, {"ok": False, "error": f"Yerel Retake isteği işlenemedi: {error}"})
        finally:
            if not started:
                INFERENCE_LOCK.release()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Retake için yerel 25 referanslı yüz profili köprüsü.")
    parser.add_argument("--facefusion-dir", required=True, type=Path, help="FaceFusion kaynak klasörü")
    parser.add_argument("--host", default="127.0.0.1", choices=["127.0.0.1", "localhost"])
    parser.add_argument("--port", default=8765, type=int)
    parser.add_argument(
        "--face-swapper-pixel-boost",
        choices=("512x512", "768x768", "1024x1024"),
        default="1024x1024",
        help="İlk deneme 1024x1024; CUDA bellek hatasında sırasıyla 768x768 ve 512x512 denenir."
    )
    parser.add_argument(
        "--shading-strength", type=float, default=None,
        help="Asıl fotoğrafın ışık-gölge kabartmasının yeni yüze aktarılma gücü (0 kapalı, varsayılan 0.35, en çok 1.2)."
    )
    parser.add_argument(
        "--enable-face-enhancer",
        action="store_true",
        help="İsteğe bağlı GFPGAN 1.4 son aşamasını %25 karışımla etkinleştir."
    )
    parser.add_argument(
        "--enable-pairing",
        action="store_true",
        help="Telefon/PWA erişimi için eşleştirme kodunu zorunlu kıl (HTTPS tünel ile kullanılır)."
    )
    parser.add_argument(
        "--pairing-token-file", type=Path, default=Path.home() / ".retake" / "pairing-token",
        help="Eşleştirme kodunun saklandığı dosya; yoksa oluşturulur."
    )
    parser.add_argument("--origin", action="append", default=[], help="İzin verilen web origin'i; birden çok kez verilebilir.")
    parser.add_argument(
        "--realism-python", type=Path, default=None,
        help="Fotoğraf gerçekçiliği ortamının Python'u (tools/install_realism.ps1 kurar)."
    )
    parser.add_argument(
        "--realism-models", type=Path, default=None,
        help="Fotoğraf gerçekçiliği modellerinin klasörü (tools/install_realism.ps1 indirir)."
    )
    return parser.parse_args()


def load_pairing_token(path: Path) -> str:
    """Read the pairing code, creating a random one on first use."""
    path = path.expanduser()
    if path.is_file():
        token = path.read_text(encoding="utf-8").strip()
        if len(token) >= 16:
            return token
    token = secrets.token_urlsafe(18)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(token + "\n", encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return token


class RetakeHTTPServer(ThreadingHTTPServer):
    def service_actions(self) -> None:
        prune_jobs()
        store = getattr(self, "result_store", None)
        now = time.monotonic()
        if store is not None and now - getattr(self, "_last_result_prune", -60) >= 60:
            self._last_result_prune = now
            store.prune()


def main() -> int:
    args = parse_args()
    facefusion_dir = args.facefusion_dir.expanduser().resolve()
    if not (facefusion_dir / "facefusion.py").is_file():
        print(f"FaceFusion kurulumu bulunamadı: {facefusion_dir / 'facefusion.py'}", file=sys.stderr)
        return 2
    if args.host not in {"127.0.0.1", "localhost"}:
        print("Güvenlik nedeniyle servis yalnızca loopback adresinde çalışabilir.", file=sys.stderr)
        return 2

    origins = set(args.origin) | {
        "https://retake06-ua.web.app",
        "https://retake06-ua.firebaseapp.com",
        "https://retake06.web.app",
        "http://localhost:4173",
        "http://127.0.0.1:4173"
    }
    server = RetakeHTTPServer((args.host, args.port), RetakeFaceFusionHandler)
    server.allowed_origins = origins  # type: ignore[attr-defined]
    server.facefusion_dir = facefusion_dir  # type: ignore[attr-defined]
    server.face_swapper_pixel_boost = args.face_swapper_pixel_boost  # type: ignore[attr-defined]
    server.face_enhancer_enabled = args.enable_face_enhancer  # type: ignore[attr-defined]
    server.pairing_token = load_pairing_token(args.pairing_token_file) if args.enable_pairing else ""  # type: ignore[attr-defined]
    # Retain only completed engine PNGs locally, with a bounded expiry.
    server.result_store = None if os.environ.get("RETAKE_LOCAL_RESULT_RECOVERY", "").strip().lower() in {"0", "off", "false", "no"} else LocalResultStore()
    start_model_integrity_check(server)
    if server.result_store is not None:
        server.result_store.prune()
    server.identity_cache = IdentityReportCache()  # type: ignore[attr-defined]
    server.pass_cache = PassCache.from_environment()  # type: ignore[attr-defined]
    global IDENTITY_SCORER
    if os.environ.get("RETAKE_PERSISTENT_ARCFACE", "").strip().lower() not in {"0", "off", "false", "no"}:
        IDENTITY_SCORER = PersistentIdentityScorer(facefusion_dir, popen_options=subprocess_options())
    server.stage_timings = StageTimings()  # type: ignore[attr-defined]
    server.calibration = CalibrationStore(  # type: ignore[attr-defined]
        signature=schedule_signature(HYBRID_PROFILE_VERSION + ":" + CALIBRATION_EPOCH, ULTRA_VARIATIONS),
        enabled=os.environ.get("RETAKE_ULTRA_LEARNING", "").strip().lower() not in {"0", "off", "false", "no"},
    )
    server.step_history = StepHistory(  # type: ignore[attr-defined]
        enabled=os.environ.get("RETAKE_STEP_BUDGET", "").strip().lower() not in {"0", "off", "false", "no"},
    )
    if args.shading_strength is not None and not 0.0 <= args.shading_strength <= 1.2:
        print("--shading-strength 0 ile 1.2 arasında olmalı.", file=sys.stderr)
        return 2
    server.shading_strength = args.shading_strength  # type: ignore[attr-defined]
    try:
        server.nim_editors = configured_editors()
        server.dynamic_editors = True
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 2
    server.realism = find_realism(args.realism_python, args.realism_models)  # type: ignore[attr-defined]
    if server.realism:  # type: ignore[attr-defined]
        print(f"Fotoğraf gerçekçiliği AÇIK (difüzyon + kimlik yönlendirmesi): {args.realism_models}", flush=True)
    elif args.realism_python or args.realism_models:
        print(
            "Fotoğraf gerçekçiliği kullanılamıyor: ortam veya modeller eksik. "
            "Kurmak için: .\\tools\\install_realism.ps1",
            flush=True
        )
    print(
        f"Retake kişisel yüz profili servisi: http://{args.host}:{args.port} "
        f"(profile={HYBRID_PROFILE_VERSION}, pixel boost={args.face_swapper_pixel_boost}, "
        f"GFPGAN={'on' if args.enable_face_enhancer else 'off'})",
        flush=True
    )
    print("Servis yalnızca loopback adresini dinler.", flush=True)
    transport, detail = judge_transport()
    if transport == "direct":
        print(f"NVIDIA görsel jürisi hazır: doğrudan NVIDIA (anahtar kaynağı: {detail}). "
              "Yalnız arayüzde kutu işaretli işlerde, kimliği eşit finalistlerin yüz kırpımları gönderilir.", flush=True)
    elif transport == "hafize":
        print("NVIDIA görsel jürisi hazır: Hafize üzerinden.", flush=True)
    elif transport == "invalid":
        print(f"NVIDIA görsel jürisi devre dışı: {detail}", flush=True)
    else:
        print("NVIDIA görsel jürisi kapalı: NVIDIA_API_KEY (ortam ya da Retake klasöründeki .env) "
              "veya Hafize jetonu yok.", flush=True)
    if server.pairing_token:  # type: ignore[attr-defined]
        print(
            "Telefon/PWA eşleştirmesi AÇIK. Bu bilgisayara bir HTTPS tünel aç "
            f"(ör. cloudflared tunnel --url http://127.0.0.1:{args.port}) ve Retake'te "
            "'Motor bağlantısı' bölümüne tünel adresi ile şu kodu gir:",
            flush=True
        )
        print(f"    EŞLEŞTİRME KODU: {server.pairing_token}", flush=True)  # type: ignore[attr-defined]
        print("Kodu bilen herkes bu motoru kullanabilir; paylaşma.", flush=True)
    print("İzinli web origin'leri: " + ", ".join(sorted(origins)), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nRetake yerel yüz profili servisi kapatılıyor.", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
