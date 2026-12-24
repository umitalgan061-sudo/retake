import { FaceDetector, FaceLandmarker, FilesetResolver } from "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.2.2/vision_bundle.mjs";
import {
  formatBytes,
  findExactReferenceFile,
  getLandmarkBounds,
  settleWithLimit,
  transparentFraction,
  TRANSPARENT_TARGET_FRACTION,
  MAX_IMAGE_BYTES,
  MAX_REFERENCE_FACES,
  validateImageDimensions,
  validateImageFile,
  validateReferenceFiles
} from "./src/core.js";
import {
  getReferenceImageUrl,
  parseReferenceManifest,
  REFERENCE_MANIFEST_URL
} from "./src/reference-catalog.js";
import {
  getFaceCropRect,
  createFaceAlphaMask
} from "./src/nvidia-pipeline.js";
import {
  clampView, zoomAt, panBy, resetView, zoomLabel, stepIndex, inspectorAction, evictionIndex, ZOOM_STEP,
  compareChoices, resolveCompareBase, inspectorStrength
} from "./src/studio.js";
import {
  HISTORY_PREFERENCE_KEY, historyRecord, fitsHistoryBudget, describeSavedHistory, saveHistory, loadHistory, clearHistory
} from "./src/result-history.js";
import {
  DEFAULT_BRUSH, MAX_POINTS_PER_STROKE, MAX_STROKES, addStroke, canRedo, canUndo, clampBrush, compositeTouchUp,
  createTouchUpHistory, describeTouchUp, paintStroke, previewSize, rasterizeStrokes, redoStroke, resizeMaskRegion, maskBounds, targetRegion,
  restoredShare, touchUpAction, undoStroke
} from "./src/touch-up.js";
import { engineStatusRows } from "./src/engine-status.js";
import { QC_STATUS_TEXT, qcChecks, qcSummary } from "./src/qc-centre.js";
import { alphaMaskFromRGBA, binaryExtentFromRGBA, compositeMaskedRGBA, compositePreblendedRGBA, inspectOutsideMaskIntegrity } from "./src/face-only.js";
import { calculateReferenceWeight, getSimilarityTransform, weightedAverageRGBA, summarizeReferenceCoverage, describeReferenceBankCoverage } from "./src/identity-profile.js";
import {
  canonicalJaw,
  estimateHeadFit,
  jawPointsFromMesh,
  meshFrontalness,
  planJawWarp,
  summarizeReferenceJaw,
  getTargetRenderSize,
  mapLandmarksFromRegion,
  measureFaceShapeRatio,
  rectIoU,
  orderDetectedFaces,
  rectOverlap,
  summarizeReferenceShape
} from "./src/head-geometry.js";
import { mountSculpture, placeWideSculpture } from "./src/forma-sculpture.js";
import { benchmarkCase, benchmarkOptions, describeBenchmarkCapture, redrawBenchmarkCase } from "./src/benchmark-catalog.js";
import { buildBenchmarkReport, pickBenchmarkReferences, runBenchmark, summarizeBenchmark, fidelityScore } from "./src/benchmark.js";
import { descriptorDistance, meshToPixels, poseDescriptor, rankRealReferences, referenceCrop, MAX_POSE_DISTANCE } from "./src/real-face.js";
import { readHeadBank, visibleFaceSlots } from "./src/head-bank.js";
import { readDenseCandidates } from "./src/dense-head-bank.js";
import { FACE_SHAPE_VERSION, describeShapePlan, mapShapeSample, planShapeWarp, shapeSampleFromMesh, summarizeFaceShape3d } from "./src/face-shape.js";
import {
  DEFAULT_QUALITY_DEPTH, QUALITY_DEPTHS, QUALITY_DEPTH_STORAGE_KEY,
  adaptiveProfileAllowed, depthLabel, depthMinutes, describeDepthDuration, normalizeDepth, requestedDepth
} from "./src/depth.js";
import {
  chooseGenerativeReferences, referenceCoverage, describeGenerativeCost, fitWithin, generativeFaceBounds, MAX_LOCAL_REFERENCES,
  MAX_GENERATIVE_REFERENCES, MIN_GENERATIVE_REFERENCES, PROVIDER_LABELS, PROVIDER_ORDER, REFERENCE_MAX_EDGE, SCENE_MAX_EDGE,
  eyewearResidue, describeEyewearResidue, eyewearResidueDiagnostic, mouthStateFromRatio,
  EDIT_METHODS, chooseEditRoute, describeEditRoute, normalizeAccessoryPolicy, hasAccessoryPreference, buildAccessoryInstruction, accessoryDiagnostic, planLocalRecovery, allowEarlyRecovery,
  REDRAW_HEAD_SCALE, REDRAW_SEARCH_FACTORS, chooseRedrawCandidate, redrawDeliveryOrder, snapshotShownResults, needsChainRestore, describeHeadScale, redrawHeadScale, redrawRunDiagnostics, AUTO_REDRAW_CANDIDATES,
  REDRAW_ATTEMPTS_KEY, redrawPhotoKey, advanceRedrawAttempt,
  parseRedrawBox, nativeCompositePlan, nativeCompositeDiagnostic, compareProtectedTile, nativeProofPassed, verifiedNativeDelivery
} from "./src/generative.js";
import { hairRedrawAdvice, describePortraitEdit, buildDiagnosticReport, recommendNextStep, redrawCaution, collectDiagnosticHeaders, redrawCandidateEvidence, resultShellEvidence, redrawPolishEvidence, finalNativeGeometryEvidence, describeFinalNativeGeometry, redrawIdentityScope, describeUltraTiming, describeQualityCompatibility, WEB_QUALITY_REVISION, validQualityRevision, comparisonContext, withComparisonOutput, createQualityBaseline, readQualityBaseline, compareQualityBaseline, QUALITY_BASELINE_KEY, EXPECTED_QUALITY_REVISION, describeResources } from "./src/diagnostics.js";
import { MIN_UPSCALE, describeNativeFinish, finishUpscaledFace } from "./src/grain.js";
import {
  bestResultIndex,
  measureFaceEdit,
  describeProfileHealth,
  describeFluxStatus,
  describeAdaptiveQuality,
  describeFluxMetrics,
  describeJudgeError,
  describeNvidiaJudge,
  describeIdentitySufficiency,
  describeSelfFidelity,
  describeUltraSchedule,
  describeUltraDepth,
  describeFineFeatures,
  describeNeckEvidence,
  describePortraitEvidence,
  portraitGeometry,
  describePortraitGeometry,
  describeExpressionChange,
  sourcePortraitQuality,
  sameVisiblePixels,
  describeSourcePortraitQuality,
  describeSimilarity,
  describeNaturalness,
  parseNaturalness,
  parseSimilarity,
  similarityScore,
  assessInputDifficulty,
  estimateYawFromMesh,
  estimateYawFromShape3d,
  describeInputIdentity,
  describeGenerative,
  relativeIdentity,
} from "./src/quality.js";
import {
  fetchCachedReference,
  fetchReferenceManifest,
  pruneReferenceCache,
  requestPersistentStorage
} from "./src/reference-cache.js";
import {
  DEFAULT_ENGINE_ORIGIN,
  engineHeaders,
  formatElapsed,
  formatRemaining,
  loadEngineSettings,
  resolveEngineSettings,
  saveEngineSettings
} from "./src/engine.js";
import {
  createReferenceSetKey,
  deleteCachedProfile,
  getCachedProfile,
  saveCachedProfile
} from "./src/profile-storage.js";

import { RERUN_STORAGE_KEY, rerunInputKey, readRuns, previousRuns, recordRun, serializeRuns, rerunPlan, rerunDialog } from "./src/rerun.js";
import { RESUME_KEY, resumeRecord, parseResume, photoMatches, resumeJobState, resumableResult, resumeNotice } from "./src/job-resume.js";
import { JOB_POLL_INTERVAL_MS, readJobWithRetry, readJobStatus, readJobResult, earlyFinishState, cancelState, PENDING_JOB_KEY, pendingJobRecord, parsePendingJob, orphanJobState } from "./src/job-delivery.js";

const MAX_PREVIEW_EDGE = 2048;
const MAX_REFERENCE_EDGE = 2048;
const FACE_VARIATION_LABELS = [
  "Otomatik oturtma",
  "Fotoğraftaki kafa oranı",
  "Güçlü oturtma",
  "Hafif oturtma"
];
const MODEL_URL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task";
const FACE_DETECTOR_MODEL_URLS = {
  short: "https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite",
  full: "https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_full_range/float16/1/blaze_face_full_range.tflite"
};

const $ = (selector) => document.querySelector(selector);
const elements = {
  targetInput: $("#targetInput"),
  targetDropzone: $("#targetDropzone"),
  targetEmpty: $("#targetEmpty"),
  targetPreview: $("#targetPreview"),
  targetCanvas: $("#targetCanvas"),
  targetMeta: $("#targetMeta"),
  clearTarget: $("#clearTargetButton"),
  faceSelection: $("#faceSelection"),
  faceCount: $("#faceCount"),
  faceChips: $("#faceChips"),
  inputAssessment: $("#inputAssessment"),
  referencesInput: $("#referencesInput"),
  chooseReferences: $("#chooseReferencesButton"),
  reloadReferences: $("#reloadReferencesButton"),
  clearReferences: $("#clearReferencesButton"),
  referenceProgress: $("#referenceProgress"),
  swapButton: $("#swapButton"),
  realFaceToggle: $("#realFaceToggle"),
  directPortraitRow: $("#directPortraitRow"),
  generativeRow: $("#generativeRow"),
  editMethodRow: $("#editMethodRow"),
  generativeProvider: $("#generativeProvider"),
  generativeCandidates: $("#generativeCandidates"),
  generativeSize: $("#generativeSize"),
  generativeInstruction: $("#generativeInstruction"),
  generativeEyewear: $("#generativeEyewear"),
  generativeHat: $("#generativeHat"),
  generativeEarrings: $("#generativeEarrings"),
  generativeCost: $("#generativeCost"),
  generativePolish: $("#generativePolish"),
  generativeButton: $("#generativeButton"),
  generativeNote: $("#generativeNote"),
  useResultAsTargetButton: $("#useResultAsTargetButton"),
  inspectButton: $("#inspectButton"),
  favoriteButton: $("#favoriteButton"),
  touchUpButton: $("#touchUpButton"),
  touchUpDialog: $("#touchUpDialog"),
  touchUpCanvas: $("#touchUpCanvas"),
  touchUpRestore: $("#touchUpRestore"),
  touchUpKeep: $("#touchUpKeep"),
  touchUpBrush: $("#touchUpBrush"),
  touchUpUndo: $("#touchUpUndo"),
  touchUpRedo: $("#touchUpRedo"),
  touchUpShowMask: $("#touchUpShowMask"),
  touchUpCancel: $("#touchUpCancel"),
  touchUpSave: $("#touchUpSave"),
  touchUpNote: $("#touchUpNote"),
  inspectorDialog: $("#inspectorDialog"),
  inspectorFrame: $("#inspectorFrame"),
  inspectorLayer: $("#inspectorLayer"),
  inspectorOriginal: $("#inspectorOriginal"),
  inspectorResult: $("#inspectorResult"),
  inspectorSplit: $("#inspectorSplit"),
  inspectorBase: $("#inspectorBase"),
  inspectorLayout: $("#inspectorLayout"),
  inspectorSide: $("#inspectorSide"),
  inspectorSideBase: $("#inspectorSideBase"),
  inspectorSideResult: $("#inspectorSideResult"),
  inspectorSideBaseLabel: $("#inspectorSideBaseLabel"),
  inspectorSideResultLabel: $("#inspectorSideResultLabel"),
  inspectorNote: $("#inspectorNote"),
  historyKeepDetails: $("#historyKeepDetails"),
  historyKeepToggle: $("#historyKeepToggle"),
  historyKeepStatus: $("#historyKeepStatus"),
  historyRestoreButton: $("#historyRestoreButton"),
  historyDeleteButton: $("#historyDeleteButton"),
  inspectorPosition: $("#inspectorPosition"),
  inspectorZoom: $("#inspectorZoom"),
  inspectorPrev: $("#inspectorPrev"),
  inspectorNext: $("#inspectorNext"),
  inspectorZoomIn: $("#inspectorZoomIn"),
  inspectorZoomOut: $("#inspectorZoomOut"),
  inspectorReset: $("#inspectorReset"),
  inspectorBefore: $("#inspectorBefore"),
  inspectorFavorite: $("#inspectorFavorite"),
  inspectorFullscreen: $("#inspectorFullscreen"),
  inspectorClose: $("#inspectorClose"),
  directPortraitButton: $("#directPortraitButton"),
  directPortraitNote: $("#directPortraitNote"),
  openaiPortraitRow: $("#openaiPortraitRow"),
  openaiPortraitToggle: $("#openaiPortraitToggle"),
  nvidiaJudgeRow: $("#nvidiaJudgeRow"),
  qualityDepthRow: $("#qualityDepthRow"),
  qualityDepthNote: $("#qualityDepthNote"),
  benchmarkCount: $("#benchmarkCount"),
  benchmarkStart: $("#benchmarkStart"),
  benchmarkStop: $("#benchmarkStop"),
  benchmarkStatus: $("#benchmarkStatus"),
  benchmarkResults: $("#benchmarkResults"),
  benchmarkRows: $("#benchmarkRows"),
  benchmarkSummary: $("#benchmarkSummary"),
  benchmarkDownload: $("#benchmarkDownload"),
  benchmarkSummaryNote: $("#benchmarkSummaryNote"),
  nvidiaJudgeToggle: $("#nvidiaJudgeToggle"),
  askBeforeRunToggle: $("#askBeforeRunToggle"),
  adaptiveRecoveryRow: $("#adaptiveRecoveryRow"),
  adaptiveRecoveryToggle: $("#adaptiveRecoveryToggle"),
  adaptiveProfileRow: $("#adaptiveProfileRow"),
  adaptiveProfileToggle: $("#adaptiveProfileToggle"),
  downloadButton: $("#downloadButton"),
  diagnosticsButton: $("#diagnosticsButton"),
  baselineSave: $("#baselineSave"),
  baselineClear: $("#baselineClear"),
  baselineStatus: $("#baselineStatus"),
  resultImage: $("#resultImage"),
  resultView: $("#resultView"),
  originalImage: $("#originalImage"),
  resultTools: $("#resultTools"),
  qualityBadge: $("#qualityBadge"),
  qcCentre: $("#qcCentre"),
  qcSummary: $("#qcSummary"),
  qcList: $("#qcList"),
  profileHealth: $("#profileHealth"),
  compareRange: $("#compareRange"),
  strengthRange: $("#strengthRange"),
  strengthValue: $("#strengthValue"),
  historyStrip: $("#historyStrip"),
  historyCount: $("#historyCount"),
  exportFormat: $("#exportFormat"),
  shareButton: $("#shareButton"),
  waitProgress: $("#waitProgress"),
  waitStep: $("#waitStep"),
  engineDetails: $("#engineDetails"),
  engineSummary: $("#engineSummary"),
  engineForm: $("#engineForm"),
  engineAddress: $("#engineAddress"),
  engineToken: $("#engineToken"),
  engineReset: $("#engineResetButton"),
  engineFormStatus: $("#engineFormStatus"),
  outputPlaceholder: $("#outputPlaceholder"),
  outputMessage: $("#outputMessage"),
  outputStage: $(".output-stage"),
  waitStage: $("#waitStage"),
  waitTitle: $("#waitTitle"),
  waitTimer: $("#waitTimer"),
  earlyFinishButton: $("#earlyFinishButton"),
  cancelJobButton: $("#cancelJobButton"),
  outputSymbol: $(".output-symbol"),
  outputTitle: $("#outputTitle"),
  outputStatus: $("#outputStatus"),
  engineTitle: $("#engineTitle"),
  engineDescription: $("#engineDescription"),
  orphanJobNote: $("#orphanJobNote"),
  orphanJobText: $("#orphanJobText"),
  orphanJobCancel: $("#orphanJobCancel"),
  engineCentre: $("#engineCentre"),
  engineCentreList: $("#engineCentreList"),
  engineCentreTime: $("#engineCentreTime"),
  engineCentreRefresh: $("#engineCentreRefresh"),
  disabledNote: $("#disabledNote"),
  referencesEmpty: $("#referencesEmpty"),
  referencesGrid: $("#referencesGrid"),
  referenceCount: $("#referenceCount"),
  runtimeStatus: $("#runtimeStatus"),
  engineTitle: $("#engineTitle"),
  engineDescription: $("#engineDescription"),
  themeButton: $("#themeButton"),
  installButton: $("#installButton"),
  toast: $("#toast"),
  appDialog: $("#appDialog"),
  dialogTitle: $("#dialogTitle"),
  dialogMessage: $("#dialogMessage"),
  dialogCancel: $("#dialogCancel"),
  dialogConfirm: $("#dialogConfirm")
};

const state = {
  detector: null,
  vision: null,
  referenceDetector: null,
  referenceDetectorPromise: null,
  referenceDetectorFull: null,
  referenceDetectorFullPromise: null,
  target: null,
  references: [],
  identityProfile: null,
  referenceSetKey: null,
  profileIsBuilding: false,
  referencesLoading: false,
  referenceLoadProgress: null,
  profilePreparationProgress: null,
  referenceFaceCropCount: null,
  selectedReferenceCount: 0,
  referenceLoadError: null,
  referenceLoadToken: 0,
  targetLoadToken: 0,
  targetLoading: false,
  selectedFaceIndex: null,
  faceFusionStatus: { checked: false, configured: false },
  isSwapping: false,
  nextVariation: 0,
  result: null,
  results: [],
  engine: { origin: DEFAULT_ENGINE_ORIGIN, remote: false, token: "" },
  toastTimer: null,
  dialogResolve: null,
  installPrompt: null,
  autoRunScheduled: false,
  autoRunTargetToken: null,
  // R46: a redraw → identity-pass chain owns the next target; the automatic
  // start must not race it (14 Dec: it ran a Max job instead of Standard).
  chainPending: false
};

function scheduleAutomaticRetake() {
  const readyReferences = state.references.filter((item) => item.status === "ready").length;
  const ready = state.faceFusionStatus.configured && state.detector && state.target &&
    Number.isInteger(state.selectedFaceIndex) && state.target.faces[state.selectedFaceIndex] &&
    readyReferences === MAX_REFERENCE_FACES && !state.targetLoading && !state.referencesLoading &&
    !state.isSwapping && !state.result && !state.benchmark?.running;
  if (!ready || state.chainPending || state.autoRunScheduled || state.autoRunTargetToken === state.targetLoadToken) return;
  state.autoRunScheduled = true;
  window.setTimeout(() => {
    state.autoRunScheduled = false;
    if (state.autoRunTargetToken === state.targetLoadToken) return;
    state.autoRunTargetToken = state.targetLoadToken;
    runPrimaryEdit({ automatic: true });
  }, 250);
}

function showToast(message) {
  elements.toast.textContent = message;
  elements.toast.classList.add("show");
  window.clearTimeout(state.toastTimer);
  state.toastTimer = window.setTimeout(() => elements.toast.classList.remove("show"), 3200);
}

function showAppDialog({ title, message, confirmLabel, cancelLabel = "Vazgeç", danger = false }) {
  elements.dialogTitle.textContent = title;
  elements.dialogMessage.textContent = message;
  elements.dialogConfirm.textContent = confirmLabel;
  elements.dialogCancel.textContent = cancelLabel;
  elements.dialogConfirm.classList.toggle("danger-action", danger);
  elements.appDialog.returnValue = "";
  return new Promise((resolve) => {
    state.dialogResolve = resolve;
    elements.appDialog.showModal();
  });
}

function setRuntimeStatus(message) {
  elements.runtimeStatus.textContent = message;
}

function updateProfileIndicator({ title, detail, progress, status = "loading" } = {}) {
  const titleElement = $("#profileStatusText");
  const detailElement = $("#profileStatusDetail");
  const progressElement = $("#profileProgressBar");
  const dotElement = $("#profileStateDot");
  if (titleElement && title) titleElement.textContent = title;
  if (detailElement && detail) detailElement.textContent = detail;
  if (progressElement && Number.isFinite(progress)) {
    const roundedProgress = Math.round(Math.max(0, Math.min(100, progress)) / 10) * 10;
    for (let value = 0; value <= 100; value += 10) progressElement.classList.toggle("progress-" + value, value === roundedProgress);
  }
  if (dotElement) {
    dotElement.classList.toggle("is-ready", status === "ready");
    dotElement.classList.toggle("is-error", status === "error");
  }
}

function localFaceFusionBase() {
  return state.engine.origin;
}

function engineFetch(path, options = {}) {
  return fetch(state.engine.origin + path, {
    cache: "no-store",
    ...options,
    headers: engineHeaders(state.engine, options.headers || {})
  });
}

// R41: regenerate panel (provider list, cost estimate, availability).
function updateGenerativeAvailability(enabled, hasTarget) {
  const info = state.faceFusionStatus.configured ? state.faceFusionStatus.generative : null;
  elements.generativeRow.hidden = !info;
  if (elements.adaptiveRecoveryRow) elements.adaptiveRecoveryRow.hidden = !info?.providers?.local || state.engine.remote === true;
  if (elements.adaptiveRecoveryToggle) elements.adaptiveRecoveryToggle.disabled = state.isSwapping;
  updateAdaptiveProfileRow();
  if (elements.editMethodRow && !info?.providers?.local) elements.editMethodRow.hidden = true;
  if (!info) return;
  const providers = PROVIDER_ORDER.filter((name) => Object.hasOwn(info.providers, name));
  const labels = PROVIDER_LABELS;
  const current = elements.generativeProvider.value;
  if (elements.generativeProvider.options.length !== providers.length
      || providers.some((name, index) => elements.generativeProvider.options[index]?.value !== name)) {
    elements.generativeProvider.replaceChildren(...providers.map((name) => {
      const option = document.createElement("option");
      option.value = name;
      option.textContent = labels[name] + (info.providers[name]?.model ? " · " + info.providers[name].model : "");
      return option;
    }));
    if (providers.includes(current)) elements.generativeProvider.value = current;
  }
  const provider = elements.generativeProvider.value;
  const count = Number(elements.generativeCandidates.value);
  elements.generativeCost.textContent = provider
    ? describeGenerativeCost(provider, info.providers[provider], count, elements.generativeSize.value)
    : "";
  elements.generativeSize.disabled = provider !== "gemini";
  for (const control of [elements.generativeEyewear, elements.generativeHat, elements.generativeEarrings].filter(Boolean)) control.disabled = state.isSwapping;
  if (elements.editMethodRow) {
    elements.editMethodRow.hidden = !providers.includes("local");
    editMethodInputs().forEach((input) => { input.disabled = state.isSwapping; });
  }
  elements.generativeButton.disabled = !enabled || !provider;
  // R43: when the current face-swap result hit the swapper's limit, say so here.
  const advice = state.result && !state.result.generative
    ? recommendNextStep(state.result.diagnostics || {}, { generative: info }) : "";
  // R55: on a close, frontal face say why redraw is not the next step.
  const caution = !advice && state.result && !state.result.generative
    ? redrawCaution(state.result.diagnostics || {}, { generative: info }) : "";
  elements.generativeRow.classList.toggle("is-recommended", Boolean(advice) && providers.length > 0);
  elements.generativeNote.textContent = !providers.length
    ? "Ücretsiz yeniden çizim için bu bilgisayarda yerel FLUX.2 Klein gerekli (tools\\setup_retake_flux2.ps1). İstersen ücretli Gemini de eklenebilir (tools\\setup_retake_gemini.ps1)."
    : !hasTarget ? "Önce hedef fotoğrafı ve yüzü seç."
    : advice ? advice.replace(/^Önerilen sonraki adım: /, "Önerilen: ") : caution;
}

function updateSwapAvailability() {
  const referenceCount = state.references.filter((item) => item.status === "ready").length;
  const hasTarget = Boolean(state.target && Number.isInteger(state.selectedFaceIndex) &&
    state.target.faces[state.selectedFaceIndex]);
  const enabled = state.faceFusionStatus.configured && state.detector &&
    referenceCount === MAX_REFERENCE_FACES && hasTarget &&
    !state.targetLoading && !state.referencesLoading && !state.isSwapping && !state.benchmark?.running;
  elements.swapButton.disabled = !enabled;
  const status = state.faceFusionStatus;
  const directAvailable = status.configured && status.directPortrait;
  const useOpenAI = status.openaiPortrait && elements.openaiPortraitToggle.checked;
  const sourceCount = useOpenAI ? 4 : status.localPortraitReferences;
  elements.directPortraitRow.hidden = !directAvailable;
  elements.directPortraitButton.disabled = !enabled || !sourceCount || !state.target?.faces[state.selectedFaceIndex]?.mesh;
  if (directAvailable) {
    elements.directPortraitNote.textContent = !sourceCount
      ? (status.openaiPortrait ? "Bu portre için OpenAI seçeneğini aç veya motoruna yerel FLUX.2 Klein kur." : "Bu portre için motoruna yerel FLUX.2 Klein kur veya motorda OpenAI portresini yapılandır.")
      : hasTarget && !state.target.faces[state.selectedFaceIndex].mesh
        ? "Bu yüzde göz ve çene noktaları ölçülemedi. Daha net bir yüz seç."
        : `25 fotoğraftan poza uygun en fazla ${sourceCount} referansla tek düzenleme yapar. Sonucu yüz benzerliği ve doku açısından kontrol eder.`;
  }
  updateGenerativeAvailability(enabled, hasTarget);
  updateBenchmarkAvailability(referenceCount);
  elements.downloadButton.disabled = !state.result || state.isSwapping;
  elements.shareButton.disabled = !state.result || state.isSwapping;
  if (elements.diagnosticsButton) {
    const hasReport = Boolean(state.result?.diagnostics && Object.keys(state.result.diagnostics).length);
    elements.diagnosticsButton.hidden = !hasReport;
    elements.diagnosticsButton.disabled = !hasReport || state.isSwapping;
  }
  updateQualityBaseline();
  const copy = elements.swapButton.querySelector(".button-copy");
  if (copy) {
    const info = state.faceFusionStatus.configured ? state.faceFusionStatus.generative : null;
    const redraw = chooseEditRoute({ method: selectedEditMethod(), assessment: currentInputAssessment(), providers: info?.providers, accessories: selectedAccessories() }).route === "redraw";
    copy.textContent = redraw ? (state.result ? "Yeniden baştan çiz" : "Kişiyi baştan çiz") : state.result ? "Yeniden oluştur" : "Yüzümü uygula";
  }
  const tag = elements.swapButton.querySelector(".button-state");
  if (tag) tag.textContent = state.isSwapping ? "İşleniyor" :
    (enabled ? "HAZIR" : !state.faceFusionStatus.configured ? "MOTOR BEKLENİYOR" :
      referenceCount !== MAX_REFERENCE_FACES ? "PROFİL GEREKLİ" :
      state.target && !state.target.faces.length ? "YÜZ BULUNAMADI" :
      state.target && !hasTarget ? "YÜZ SEÇ" : "FOTOĞRAF EKLE");
  if (!state.isSwapping) {
    elements.disabledNote.textContent = state.referencesLoading
      ? "Yüz referansları hazırlanıyor…"
      : referenceCount !== MAX_REFERENCE_FACES
        ? "Varsayılan profil yüklenemedi. Yüz profili ayarlarından 25 fotoğraf seçebilir veya havuzu yeniden yükleyebilirsin."
        : !state.faceFusionStatus.configured
          ? (isLikelyMobile()
            ? "Telefondan kullanmak için Motor bağlantısı bölümünden bilgisayarını eşleştir."
            : "Düzenleme için bilgisayarında FaceFusion motorunu başlat.")
          : !hasTarget
            ? "Başlamak için bir fotoğraf yükle ve değiştirilecek yüzü seç."
            : "Yeniden oluştur, farklı bir kafa oranı ve sakal dengesi dener.";
  }
  qualityDepthInputs().forEach((input) => { input.disabled = state.isSwapping || Boolean(state.benchmark?.running); });
  const angularToggle = document.getElementById('angularReferenceToggle');
  if (angularToggle) angularToggle.disabled = !state.faceFusionStatus.configured || !state.faceFusionStatus.angularReferences || state.isSwapping || Boolean(state.benchmark?.running);
  elements.chooseReferences.disabled = state.referencesLoading || state.isSwapping;
  elements.reloadReferences.disabled = state.referencesLoading || state.isSwapping;
  elements.clearReferences.disabled = state.referencesLoading || state.isSwapping;
  elements.targetInput.disabled = state.targetLoading || state.isSwapping;
  elements.clearTarget.disabled = state.targetLoading || state.isSwapping;
  elements.targetDropzone.setAttribute("aria-disabled", String(state.targetLoading || state.isSwapping));
  scheduleAutomaticRetake();
}

async function checkFaceFusionStatus() {
  const base = localFaceFusionBase();
  state.engineHealth = null;
  if (!base) {
    state.faceFusionStatus = { checked: true, configured: false, message: "Yerel FaceFusion adresi geçersiz." };
  } else {
    try {
      const response = await engineFetch("/health", { headers: { Accept: "application/json" } });
      const health = await response.json().catch(() => ({}));
      // R139: the status centre shows what the engine reported, even when it is not usable.
      state.engineHealth = response.ok && health && typeof health === "object" ? health : null;
      if (response.status === 401) {
        throw new Error("Eşleştirme kodu gerekli veya hatalı. Motor bağlantısı bölümünden kodu gir.");
      }
      if (!response.ok || !health.ok) throw new Error(health.error || "Yerel FaceFusion servisi hazır değil.");
      if (!health.cuda) throw new Error("FaceFusion çalışıyor ancak CUDAExecutionProvider bulunamadı. CUDA kurulumunu kontrol et.");
      if (!health.ultra_mode || health.ultra_min_seconds < 420 ||
          health.model !== "retake_hybrid_25_reference_ultra_v22" ||
          health.lossless_preblended_transport !== true) {
        throw new Error(
          "Kayıpsız kontur düzeltmeli Retake motoru gerekli: GitHub’dan güncelleyip FaceFusion servisini yeniden başlat."
        );
      }
      state.faceFusionStatus = {
        checked: true,
        configured: true,
        model: health.model || "uniface_256",
        qualityRevision: validQualityRevision(health.quality_revision),
        pixelBoost: health.pixel_boost || "768x768",
        realism: Boolean(health.realism),
        nimEditors: Array.isArray(health.nim_editors_configured) ? health.nim_editors_configured : [],
        // Only an engine with a Hafize project token or a local NVIDIA key may offer the jury.
        openaiPortrait: health.openai_portrait_configured === true,
        // R41: regeneration providers with a key on the engine computer (no secrets).
        generative: health.generative && typeof health.generative === "object" && health.generative.providers
          && typeof health.generative.providers === "object" ? health.generative : null,
        directPortrait: health.direct_portrait === true,
        localPortraitReferences: [2, 3, 4].includes(health.local_portrait_references) ? health.local_portrait_references : 0,
        angularReferences: health.angular_reference_sources === true,
        nvidiaJudge: health.nvidia_judge === "configured",
        nvidiaJudgeDirect: health.nvidia_judge_transport === "direct",
        // Strict leave-one-out self-tests and learned variant order (v22.3+).
        selfTestBenchmark: health.self_test_benchmark === true,
        ultraLearning: health.ultra_learning === true,
        // Selectable quality depth and job-sized pass cache (v23+).
        qualityDepths: health.quality_depths === true,
        // R114: opt-in adaptive finishing for deep/max.
        adaptiveProfile: health.adaptive_profile === true,
        // R105: local test catalog (scenario names only).
        benchmarkCatalog: health.benchmark_catalog === true,
        benchmarkCases: Array.isArray(health.benchmark_cases) ? health.benchmark_cases.filter(v => benchmarkCase(v)) : [],
        // R115: local FLUX redraw requests can be captured too.
        benchmarkRedraw: health.benchmark_redraw === true,
        benchmarkRedrawCases: Array.isArray(health.benchmark_redraw_cases) ? health.benchmark_redraw_cases.filter(v => benchmarkCase(v)) : [],
        ultraDepths: health.ultra_depths && typeof health.ultra_depths === "object" ? health.ultra_depths : null,
        // R154: a re-run of the same photo and settings gets new realism seeds.
        rerunSeeds: health.rerun_seeds === true,
        finalFaceEditProof: health.final_face_edit_proof === true,
        personalModel: Boolean(health.personal_model),
        message: describeQualityCompatibility(health.quality_revision) || (health.final_face_edit_proof !== true
          ? 'Eski motor: son yüz değişimi denetimi için yerel Retake motorunu güncelle. Tarayıcı son görüntüyü yine kontrol eder.'
          : health.personal_model
          ? "Ultra-420 v22 · tam referans yüzü, sakal/çene ve kişisel model adayları hazır."
          : health.realism
            ? "Ultra-420 v22 · tam yüz ve sakal/çene adayları, finalde gerçekçilik açık."
            : "Ultra-420 v22 · 24 aday, tam yüz ve sakal/çene aktarımı. Gerçekçilik: tools\\install_realism.ps1")
      };
    } catch (error) {
      const detail = error?.message || "Yerel FaceFusion bağlantısı kurulamadı.";
      state.faceFusionStatus = {
        checked: true,
        configured: false,
        message: (detail.includes("Failed to fetch") || detail.includes("NetworkError") || detail.includes("Load failed")) && state.engine.remote
          ? "Eşleştirilen motora ulaşılamadı. Bilgisayardaki motorun ve tünelin açık olduğunu, adresin güncel olduğunu kontrol et."
          : (detail.includes("Failed to fetch") || detail.includes("NetworkError") || detail.includes("Load failed")) && isLikelyMobile()
          ? "Bu cihazda motor yok. Telefondan kullanmak için aşağıdaki Motor bağlantısı bölümünden bilgisayarındaki motoru eşleştir."
          : detail.includes("Failed to fetch") || detail.includes("NetworkError")
          ? "127.0.0.1:8765 bağlantısı kurulamadı. tools\\start_facefusion_retake.ps1 dosyasını çalıştır; tarayıcı yerel ağ izni sorarsa izin ver."
          : detail
      };
    }
  }

  const connectionLabel = $("#topConnectionText");
  if (connectionLabel) {
    connectionLabel.textContent = state.faceFusionStatus.configured ? "Motor hazır" : "Motor çevrimdışı";
    connectionLabel.closest(".connection-chip")?.classList.toggle("is-ready", Boolean(state.faceFusionStatus.configured));
  }
  elements.engineSummary.textContent = state.engine.remote
    ? (state.faceFusionStatus.configured ? "Eşleşti" : "Bağlanamadı")
    : "Bu bilgisayar";
  const angularToggle = document.getElementById('angularReferenceToggle');
  if (angularToggle) angularToggle.disabled = !state.faceFusionStatus.configured || !state.faceFusionStatus.angularReferences || state.isSwapping;
  const portraitReady = state.faceFusionStatus.openaiPortrait === true;
  elements.openaiPortraitRow.hidden = !portraitReady;
  elements.openaiPortraitToggle.disabled = !portraitReady;
  if (!portraitReady) elements.openaiPortraitToggle.checked = false;
  if (elements.nvidiaJudgeRow) {
    const judgeReady = Boolean(state.faceFusionStatus.configured && state.faceFusionStatus.nvidiaJudge);
    elements.nvidiaJudgeRow.hidden = !judgeReady;
    const judgeTitle = elements.nvidiaJudgeRow.querySelector("strong");
    if (judgeTitle) {
      judgeTitle.textContent = "NVIDIA görsel jürisi (" +
        (state.faceFusionStatus.nvidiaJudgeDirect ? "doğrudan NVIDIA" : "Hafize üzerinden") + ")";
    }
    if (elements.nvidiaJudgeToggle) elements.nvidiaJudgeToggle.disabled = !judgeReady;
  }
  updateQualityDepthAvailability();
  if (state.faceFusionStatus.configured) {
    elements.engineTitle.textContent = "Yerel düzenleme hazır";
    elements.engineDescription.textContent = state.engine.remote
      ? "Yüz dönüşümü, şifreli tünelle eşleştirdiğin bilgisayarındaki FaceFusion motorunda çalışır."
      : "Yüz dönüşümü bu cihazdaki FaceFusion motorunda çalışır.";
  } else {
    elements.engineTitle.textContent = "Yerel düzenleme motoru çevrimdışı";
    elements.engineDescription.textContent = state.faceFusionStatus.message;
  }
  state.engineHealthAt = Date.now();
  renderEngineCentre();
  updateSwapAvailability();
}

// R139: engine and GPU status centre, read from /health only (no extra requests).
function renderEngineCentre() {
  if (!elements.engineCentreList) return;
  const rows = engineStatusRows(state.engineHealth, {
    expectedRevision: EXPECTED_QUALITY_REVISION,
    nowMs: Date.now(),
    error: state.faceFusionStatus?.message || "",
    remote: Boolean(state.engine?.remote),
    describeResources
  });
  elements.engineCentreList.replaceChildren(...rows.flatMap((row) => {
    const term = document.createElement("dt");
    term.textContent = row.label;
    const value = document.createElement("dd");
    value.textContent = row.value;
    value.dataset.tone = row.tone;
    return [term, value];
  }));
  if (elements.engineCentreTime && state.engineHealthAt) {
    elements.engineCentreTime.textContent = "Son okuma " + new Date(state.engineHealthAt).toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
  }
}

function initializeEngineCentre() {
  if (!elements.engineCentre) return;
  const refresh = async () => {
    if (elements.engineCentreRefresh.disabled) return;
    elements.engineCentreRefresh.disabled = true;
    try {
      await checkFaceFusionStatus();
    } finally {
      elements.engineCentreRefresh.disabled = false;
    }
  };
  elements.engineCentreRefresh.addEventListener("click", refresh);
  elements.engineCentre.addEventListener("toggle", () => {
    if (elements.engineCentre.open && !state.isSwapping) refresh();
  });
}
function createObjectURL(blob) {
  return URL.createObjectURL(blob);
}

function loadImage(fileOrBlob) {
  return new Promise((resolve, reject) => {
    const url = createObjectURL(fileOrBlob);
    const image = new Image();
    image.decoding = "async";
    image.onload = () => resolve({ image, url });
    image.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("Görsel açılamadı. Başka bir JPEG, PNG veya WebP dosyası deneyin."));
    };
    image.src = url;
  });
}

async function loadReferenceImage(blob) {
  const loaded = await loadImage(blob);
  const width = loaded.image.naturalWidth || loaded.image.width;
  const height = loaded.image.naturalHeight || loaded.image.height;
  const validation = validateImageDimensions(width, height);
  if (!validation.valid) {
    URL.revokeObjectURL(loaded.url);
    throw new Error(validation.reason);
  }
  if (Math.max(width, height) <= MAX_REFERENCE_EDGE) return loaded;

  const scale = MAX_REFERENCE_EDGE / Math.max(width, height);
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(width * scale));
  canvas.height = Math.max(1, Math.round(height * scale));
  const context = canvas.getContext("2d");
  if (!context) {
    URL.revokeObjectURL(loaded.url);
    throw new Error("Referans fotoğrafını güvenli boyuta küçültmek için görsel alanı oluşturulamadı.");
  }
  try {
    context.drawImage(loaded.image, 0, 0, canvas.width, canvas.height);
    const resizedBlob = await canvasToBlob(canvas, blob.type);
    return await loadImage(resizedBlob);
  } finally {
    URL.revokeObjectURL(loaded.url);
  }
}

function faceFromLandmarks(landmarks, sourceWidth, sourceHeight) {
  const bounds = getLandmarkBounds(landmarks);
  if (!bounds) return null;
  return {
    ...bounds,
    shapeRatio: measureFaceShapeRatio(landmarks, sourceWidth, sourceHeight),
    // Jaw contour and fixed points in full-image pixels, for the jawline warp.
    jaw: jawPointsFromMesh(landmarks, sourceWidth, sourceHeight),
    // Rigid, jaw and lip points with depth, for the pose-free 3D shape plan.
    shape3d: shapeSampleFromMesh(landmarks, sourceWidth, sourceHeight),
    // Full mesh (normalized) and pose signature, for the real-photo face.
    mesh: landmarks.map((point) => ({ x: point.x, y: point.y })),
    pose: poseDescriptor(landmarks, sourceWidth, sourceHeight)
  };
}

// FaceLandmarker's built-in detector is tuned for faces that fill the frame.
// For a face the first pass missed, zoom into the region BlazeFace found and
// run the 478-point mesh there, then map the mesh back to the full photo.
function refineFaceInRegion(image, box, sourceWidth, sourceHeight, factor = 2.2) {
  const centerX = (box.x + box.width / 2) * sourceWidth;
  const centerY = (box.y + box.height / 2) * sourceHeight;
  const side = Math.max(box.width * sourceWidth, box.height * sourceHeight) * factor;
  const left = clamp(Math.round(centerX - side / 2), 0, sourceWidth - 1);
  const top = clamp(Math.round(centerY - side / 2), 0, sourceHeight - 1);
  const regionWidth = Math.min(sourceWidth - left, Math.round(side));
  const regionHeight = Math.min(sourceHeight - top, Math.round(side));
  if (regionWidth < 8 || regionHeight < 8) return null;

  const zoom = clamp(640 / Math.max(regionWidth, regionHeight), 1, 4);
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(regionWidth * zoom);
  canvas.height = Math.round(regionHeight * zoom);
  const context = canvas.getContext("2d");
  if (!context) return null;
  context.imageSmoothingQuality = "high";
  context.drawImage(image, left, top, regionWidth, regionHeight, 0, 0, canvas.width, canvas.height);

  const meshes = state.detector.detect(canvas).faceLandmarks || [];
  const region = {
    x: left / sourceWidth,
    y: top / sourceHeight,
    width: regionWidth / sourceWidth,
    height: regionHeight / sourceHeight
  };
  return meshes
    .map((landmarks) => faceFromLandmarks(mapLandmarksFromRegion(landmarks, region), sourceWidth, sourceHeight))
    // BlazeFace boxes can be much larger or smaller than the face itself, so
    // match by containment rather than IoU.
    .filter((face) => face && rectOverlap(face, box) > 0.4)
    .sort((a, b) => rectIoU(b, box) - rectIoU(a, box))[0] || null;
}

// Two detections of one face: they overlap well, or one sits inside the other
// (BlazeFace's box around a distant face can be three times the face).
function isSameFace(a, b) {
  return rectIoU(a, b) > 0.25 || rectOverlap(a, b) > 0.5;
}

async function detectFaces(image) {
  if (!state.detector) throw new Error("Yüz algılama motoru henüz hazır değil.");
  const sourceWidth = image.naturalWidth || image.width;
  const sourceHeight = image.naturalHeight || image.height;
  const faces = (state.detector.detect(image).faceLandmarks || [])
    .map((landmarks) => faceFromLandmarks(landmarks, sourceWidth, sourceHeight))
    .filter(Boolean);

  // Second pass: small, distant, turned or partly covered faces. It also
  // confirms the mesh faces: the mesh model sometimes "sees" a face in rust,
  // foliage or a pattern, which a second detector rarely agrees with.
  let confirmationRan = false;
  for (const range of ["full", "short"]) {
    try {
      const detector = await getReferenceFaceDetector(range);
      const candidates = (detector.detect(image).detections || [])
        .map((item) => normalizeFallbackFace(item, sourceWidth, sourceHeight))
        .filter((item) => item && item.confidence >= 0.5);
      confirmationRan = true;
      for (const candidate of candidates) {
        const known = faces.filter((face) => isSameFace(face, candidate.bounds));
        known.forEach((face) => { face.confirmed = true; });
        if (known.length) continue;
        const refined = refineFaceInRegion(image, candidate.bounds, sourceWidth, sourceHeight);
        const same = refined ? faces.filter((face) => isSameFace(face, refined)) : [];
        same.forEach((face) => { face.confirmed = true; });
        if (same.length) continue;
        faces.push({
          ...(refined || { ...candidate.bounds, shapeRatio: null, jaw: null, shape3d: null, mesh: null, pose: null }),
          confirmed: true
        });
      }
    } catch (error) {
      console.info(`Ek yüz taraması (${range}) kullanılamadı.`, error);
    }
  }
  if (!confirmationRan) faces.forEach((face) => { face.confirmed = true; });
  // Refine even previously detected small faces once at a tighter crop.
  // Retain the original mesh unless the new detection overlaps strongly.
  for (let i=0;i<faces.length;i++) {
    const face=faces[i];
    if (!face.confirmed || Math.min(face.width*sourceWidth,face.height*sourceHeight)>=160) continue;
    try {
      const improved=refineFaceInRegion(image,face,sourceWidth,sourceHeight);
      if (improved?.mesh?.length===478 && rectIoU(face,improved)>.55 && portraitGeometry(improved.mesh,sourceWidth,sourceHeight)) {
        faces[i]={...improved,confirmed:true};
      }
    } catch (error) { console.info("Küçük yüz için ikinci mesh taraması atlandı.",error); }
  }
  return orderDetectedFaces(faces);
}

function drawTargetPreview() {
  if (!state.target) return;
  const image = state.target.image;
  const scale = Math.min(1, MAX_PREVIEW_EDGE / Math.max(image.naturalWidth, image.naturalHeight));
  const width = Math.max(1, Math.round(image.naturalWidth * scale));
  const height = Math.max(1, Math.round(image.naturalHeight * scale));
  const canvas = elements.targetCanvas;
  const context = canvas.getContext("2d", { alpha: false });
  canvas.width = width;
  canvas.height = height;
  context.drawImage(image, 0, 0, width, height);

  state.target.faces.forEach((face, index) => {
    const x = face.x * width;
    const y = face.y * height;
    const boxWidth = face.width * width;
    const boxHeight = face.height * height;
    const selected = index === state.selectedFaceIndex;
    context.save();
    context.lineWidth = Math.max(3, width / 750);
    context.strokeStyle = selected ? "#79e9c5" : "rgba(246, 250, 255, .92)";
    context.fillStyle = selected ? "rgba(65, 211, 164, .12)" : "rgba(255,255,255,.025)";
    context.fillRect(x, y, boxWidth, boxHeight);
    context.strokeRect(x, y, boxWidth, boxHeight);
    const label = "YÜZ " + (index + 1);
    const fontSize = Math.max(12, Math.min(24, width / 65));
    context.font = "700 " + fontSize + "px system-ui";
    const labelWidth = context.measureText(label).width + 18;
    const labelHeight = fontSize + 12;
    const labelY = Math.max(0, y - labelHeight - 5);
    context.fillStyle = selected ? "#79e9c5" : "rgba(245,248,252,.95)";
    context.fillRect(x, labelY, labelWidth, labelHeight);
    context.fillStyle = "#0b1713";
    context.fillText(label, x + 9, labelY + fontSize + 2);
    context.restore();
  });
}

function renderFaceChips() {
  elements.faceChips.replaceChildren();
  const faces = state.target?.faces || [];
  elements.faceSelection.hidden = !state.target || faces.length === 0;
  elements.faceCount.textContent = faces.length + " yüz";

  faces.forEach((face, index) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "face-chip";
    button.textContent = "Yüz " + (index + 1);
    if (!face.mesh) {
      button.title = "Yalnız yüz kutusu bulundu; yüz noktaları doğrulanmadı. Seçmeden önce kontrol edin.";
      button.setAttribute("aria-label", `Yüz ${index + 1} — yüz noktaları doğrulanmadı`);
    }
    button.setAttribute("aria-pressed", String(index === state.selectedFaceIndex));
    button.addEventListener("click", () => selectTargetFace(index));
    elements.faceChips.append(button);
  });
  renderInputAssessment();
}

// R39: say before a long job when the selected face limits what any depth can
// reach (small or turned face). A risk, never a forecast; it blocks nothing.
function currentInputAssessment() {
  const face = state.target?.faces?.[state.selectedFaceIndex];
  const image = state.target?.image;
  if (!face || !image?.naturalWidth) return null;
  const width = face.width * image.naturalWidth;
  const height = face.height * image.naturalHeight;
  // R40: the 3D eye axis (mesh depth) first, as the engine's 3D shape fit
  // does; the 2D nose estimate only when the sample carries no depth.
  const yaw = estimateYawFromShape3d(face.shape3d)
    ?? (face.mesh ? estimateYawFromMesh(face.mesh, image.naturalWidth, image.naturalHeight) : null);
  return assessInputDifficulty({ faceWidth: width, faceHeight: height, yaw, meshFound: Boolean(face.mesh) });
}

function renderInputAssessment() {
  if (!elements.inputAssessment) return;
  const assessment = currentInputAssessment();
  const show = Boolean(assessment && assessment.level !== "ok");
  elements.inputAssessment.hidden = !show;
  elements.inputAssessment.textContent = show ? assessment.text : "";
  if (show) elements.inputAssessment.dataset.level = assessment.level;
}

function clearResult() {
  state.results.forEach((item) => URL.revokeObjectURL(item.url));
  state.results = [];
  state.result = null;
  elements.resultView.hidden = true;
  elements.resultTools.hidden = true;
  elements.resultImage.removeAttribute("src");
  elements.originalImage.removeAttribute("src");
  elements.historyStrip.replaceChildren();
  elements.outputPlaceholder.hidden = false;
  elements.outputStage.classList.remove("has-result");
  elements.outputSymbol.hidden = false;
  elements.outputTitle.textContent = "Önizleme";
  elements.outputStatus.textContent = "Beklemede";
  elements.outputMessage.textContent = "Fotoğrafını yükle, ardından yüz düzenlemeyi başlat.";
  updateSwapAvailability();
}

const MAX_RESULT_HISTORY = 6;

function showProfileHealth(median, outliers) {
  const health = describeProfileHealth(median, outliers);
  if (!health) return;
  elements.profileHealth.textContent = health.text;
  elements.profileHealth.classList.toggle("is-warning", health.warn);
  elements.profileHealth.hidden = false;
}

// R134: favourites (kept when the history is full) and the result inspector.
function showFavoriteState(item) {
  for (const button of [elements.favoriteButton, elements.inspectorFavorite]) {
    if (!button) continue;
    button.setAttribute("aria-pressed", String(item?.favorite === true));
    button.textContent = item?.favorite ? "♥ Favoride" : "♡ Favori";
  }
}

function toggleFavorite() {
  const item = state.result;
  if (!item) return;
  item.favorite = !item.favorite;
  showFavoriteState(item);
  renderResultHistory();
  scheduleHistorySave();
  showToast(item.favorite
    ? (elements.historyKeepToggle?.checked ? "Favorilere eklendi; geçmiş dolduğunda bu görünüm silinmez." : "Favorilere eklendi; geçmiş dolduğunda bu görünüm silinmez (bu sekme açık kaldıkça).")
    : "Favorilerden çıkarıldı.");
}

// R136: the last session, kept in this browser only when the person turns it on.
const historyKeeper = { timer: null, record: null };

function showHistoryKeepState(note = "") {
  if (!elements.historyKeepToggle) return;
  const on = elements.historyKeepToggle.checked;
  elements.historyRestoreButton.disabled = !historyKeeper.record;
  elements.historyDeleteButton.disabled = !historyKeeper.record;
  const mode = on ? "Açık: yeni görünümler bu tarayıcıya kaydedilir." : "Kapalı: yeni görünümler kaydedilmez.";
  elements.historyKeepStatus.textContent = [note, mode, describeSavedHistory(historyKeeper.record)].filter(Boolean).join(" ");
}

function scheduleHistorySave() {
  if (!elements.historyKeepToggle?.checked) return;
  clearTimeout(historyKeeper.timer);
  historyKeeper.timer = setTimeout(saveHistoryNow, 800);
}

async function saveHistoryNow() {
  if (!elements.historyKeepToggle?.checked) return;
  const record = historyRecord({ results: state.results, shown: state.result, target: state.target, faceIndex: state.selectedFaceIndex });
  if (!record) return;
  if (!fitsHistoryBudget(record)) {
    showHistoryKeepState("Bu oturum yerel saklama sınırını (200 MB) aşıyor; kaydedilmedi, önceki kayıt duruyor.");
    return;
  }
  try {
    await saveHistory(record);
    historyKeeper.record = record;
    showHistoryKeepState();
  } catch {
    showHistoryKeepState("Geçmiş bu tarayıcıya kaydedilemedi; önceki kayıt değişmedi.");
  }
}

async function restoreSavedHistory() {
  const record = historyKeeper.record;
  if (!record || state.isSwapping || state.targetLoading) return;
  if (state.results.length) {
    const confirmed = await showAppDialog({
      title: "Son oturum geri yüklensin mi?",
      message: "Ekrandaki fotoğraf ve görünümlerin yerine kayıtlı oturum açılır. Ekrandakiler kaydedilmediyse kaybolur.",
      confirmLabel: "Geri yükle"
    });
    if (!confirmed) return;
  }
  const file = new File([record.file], record.fileName, { type: record.file.type || "image/png" });
  await restoreShownResults({ file, faceIndex: record.faceIndex, items: record.items, shownIndex: record.shownIndex },
    `Son oturum geri yüklendi: ${record.items.length} görünüm.`);
}

async function deleteSavedHistory() {
  const confirmed = await showAppDialog({
    title: "Kayıtlı oturum silinsin mi?",
    message: "Bu tarayıcıdaki kayıtlı fotoğraf ve görünümler silinir. Ekrandakiler ve indirdiğin dosyalar etkilenmez.",
    confirmLabel: "Kaydı sil",
    danger: true
  });
  if (!confirmed) return;
  try {
    await clearHistory();
    historyKeeper.record = null;
    showHistoryKeepState("Kayıt silindi.");
  } catch {
    showHistoryKeepState("Kayıt silinemedi; tekrar dene.");
  }
}

async function initializeHistoryKeeper() {
  if (!elements.historyKeepToggle) return;
  try { elements.historyKeepToggle.checked = window.localStorage.getItem(HISTORY_PREFERENCE_KEY) === "on"; } catch { /* optional storage */ }
  elements.historyKeepToggle.addEventListener("change", () => {
    const on = elements.historyKeepToggle.checked;
    try { window.localStorage.setItem(HISTORY_PREFERENCE_KEY, on ? "on" : "off"); } catch { /* optional storage */ }
    showHistoryKeepState(on ? "" : "Kayıt silinmedi; istersen Kaydı sil ile kaldırabilirsin.");
    if (on) scheduleHistorySave();
  });
  elements.historyRestoreButton.addEventListener("click", () => restoreSavedHistory());
  elements.historyDeleteButton.addEventListener("click", () => deleteSavedHistory());
  try {
    historyKeeper.record = await loadHistory();
  } catch {
    historyKeeper.record = null;
  }
  if (historyKeeper.record) elements.historyKeepDetails.open = true;
  showHistoryKeepState();
}

const inspector = { view: resetView(), base: null, side: false };

// R135: the surface the view is sized to: the overlay frame, or one pane side by side.
function inspectorSurface() {
  return inspector.side ? elements.inspectorSide.querySelector(".inspector-pane") : elements.inspectorFrame;
}

function inspectorFrameSize() {
  const box = inspectorSurface().getBoundingClientRect();
  return { width: box.width, height: box.height };
}

function applyInspectorView(view) {
  inspector.view = clampView(view, inspectorFrameSize());
  const { scale, x, y } = inspector.view;
  const transform = `translate(${x}px, ${y}px) scale(${scale})`;
  for (const layer of elements.inspectorDialog.querySelectorAll(".inspector-layer")) layer.style.transform = transform;
  elements.inspectorZoom.textContent = zoomLabel(inspector.view);
}

function renderInspectorChoices() {
  const select = elements.inspectorBase;
  select.replaceChildren(...compareChoices(state.results, state.result).map(({ value, label }) => {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    return option;
  }));
  select.value = inspector.base ? String(state.results.indexOf(inspector.base)) : "original";
}

function showInspectorItem() {
  const index = state.results.indexOf(state.result);
  if (index < 0 || !state.target) return;
  inspector.base = resolveCompareBase(state.results, state.result, inspector.base);
  const base = inspector.base;
  const baseUrl = base ? base.url : state.target.url;
  const baseLabel = base ? "Görünüm " + (state.results.indexOf(base) + 1) : "Orijinal";
  const strength = inspectorStrength(state.result, base, resultStrength());
  elements.inspectorOriginal.src = baseUrl;
  elements.inspectorSideBase.src = baseUrl;
  elements.inspectorResult.src = state.result.url;
  elements.inspectorSideResult.src = state.result.url;
  // The result is shown as it will be saved: at the chosen strength over the original.
  elements.inspectorResult.style.opacity = String(strength);
  elements.inspectorSideResult.style.opacity = "1";
  elements.inspectorSideBaseLabel.textContent = baseLabel;
  elements.inspectorSideResultLabel.textContent = "Görünüm " + (index + 1);
  elements.inspectorOriginal.alt = baseLabel;
  elements.inspectorBefore.textContent = base ? "Görünüm " + (state.results.indexOf(base) + 1) : "Önce";
  elements.inspectorPosition.textContent = `Görünüm ${index + 1} / ${state.results.length}`;
  elements.inspectorPrev.disabled = index <= 0;
  elements.inspectorNext.disabled = index >= state.results.length - 1;
  const notes = [];
  if (base) notes.push("İki aday motordan geldiği gibi karşılaştırılıyor (güç %100).");
  else if (strength < 1 && !inspector.side) notes.push(`Sonuç seçtiğin güçte (%${Math.round(strength * 100)}) gösteriliyor; indirilecek görüntü budur.`);
  if (inspector.side && !base && strength < 1) notes.push("Yan yana düzende sonuç %100 güçte gösterilir; indirme seçtiğin gücü kullanır.");
  elements.inspectorNote.textContent = notes.join(" ");
  elements.inspectorNote.hidden = notes.length === 0;
  renderInspectorChoices();
  showFavoriteState(state.result);
}

function setInspectorLayout(side) {
  inspector.side = side === true;
  elements.inspectorSide.hidden = !inspector.side;
  elements.inspectorFrame.hidden = inspector.side;
  elements.inspectorSplit.hidden = inspector.side;
  elements.inspectorBefore.hidden = inspector.side;
  elements.inspectorLayout.setAttribute("aria-pressed", String(inspector.side));
  elements.inspectorLayout.textContent = inspector.side ? "Üst üste" : "Yan yana";
  showInspectorItem();
  applyInspectorView(inspector.view);
}

function openInspector() {
  if (!state.result || !state.target) return;
  showInspectorItem();
  elements.inspectorSplit.value = "0";
  elements.inspectorFrame.style.setProperty("--split", "0%");
  elements.inspectorFrame.classList.remove("is-before");
  elements.inspectorBefore.setAttribute("aria-pressed", "false");
  if (!elements.inspectorDialog.open) elements.inspectorDialog.showModal();
  applyInspectorView(resetView());
}

function closeInspector() {
  if (document.fullscreenElement === elements.inspectorDialog) document.exitFullscreen?.().catch(() => {});
  if (elements.inspectorDialog.open) elements.inspectorDialog.close();
}

function stepInspector(delta) {
  const next = stepIndex(state.results.indexOf(state.result), delta, state.results.length);
  if (next >= 0 && state.results[next] !== state.result) selectResult(next);
}

function zoomInspector(factor, point = { x: 0, y: 0 }) {
  applyInspectorView(zoomAt(inspector.view, factor, point, inspectorFrameSize()));
}

function toggleInspectorBefore(force) {
  if (inspector.side) return;
  const on = typeof force === "boolean" ? force : !elements.inspectorFrame.classList.contains("is-before");
  elements.inspectorFrame.classList.toggle("is-before", on);
  elements.inspectorBefore.setAttribute("aria-pressed", String(on));
}

function toggleInspectorFullscreen() {
  const dialog = elements.inspectorDialog;
  if (document.fullscreenElement === dialog) document.exitFullscreen?.().catch(() => {});
  else if (typeof dialog.requestFullscreen === "function") {
    dialog.requestFullscreen().catch(() => showToast("Tam ekran bu tarayıcıda açılamadı; inceleme penceresi kullanılabilir."));
  } else showToast("Tam ekran bu tarayıcıda desteklenmiyor; inceleme penceresi kullanılabilir.");
}

// Wheel, double click, drag and pinch on one surface; every surface shares the view.
function bindInspectorSurface(surface) {
  const centred = (event) => {
    const box = surface.getBoundingClientRect();
    return { x: event.clientX - box.left - box.width / 2, y: event.clientY - box.top - box.height / 2 };
  };
  surface.addEventListener("wheel", (event) => {
    event.preventDefault();
    zoomInspector(event.deltaY < 0 ? ZOOM_STEP : 1 / ZOOM_STEP, centred(event));
  }, { passive: false });
  surface.addEventListener("dblclick", (event) => {
    if (inspector.view.scale > 1) applyInspectorView(resetView());
    else zoomInspector(2, centred(event));
  });
  const pointers = new Map();
  surface.addEventListener("pointerdown", (event) => {
    surface.setPointerCapture?.(event.pointerId);
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    surface.classList.add("is-panning");
  });
  surface.addEventListener("pointermove", (event) => {
    const last = pointers.get(event.pointerId);
    if (!last) return;
    if (pointers.size === 2) {
      // Pinch: the change of finger distance zooms around their midpoint.
      const other = [...pointers.entries()].find(([id]) => id !== event.pointerId)[1];
      const before = Math.hypot(last.x - other.x, last.y - other.y);
      const after = Math.hypot(event.clientX - other.x, event.clientY - other.y);
      if (before > 0 && after > 0) {
        zoomInspector(after / before, centred({ clientX: (event.clientX + other.x) / 2, clientY: (event.clientY + other.y) / 2 }));
      }
    } else {
      applyInspectorView(panBy(inspector.view, event.clientX - last.x, event.clientY - last.y, inspectorFrameSize()));
    }
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
  });
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
    surface.addEventListener(type, (event) => {
      pointers.delete(event.pointerId);
      if (!pointers.size) surface.classList.remove("is-panning");
    });
  }
}

// R138: regional touch-up. Paint where the result should go back to the
// original photo; the outcome is added as a new look and the shown one stays.
const touchUp = {
  history: createTouchUpHistory(), mode: "restore", radius: DEFAULT_BRUSH, stroke: null, mask: null,
  size: null, original: null, result: null, item: null, showMask: false, busy: false, frame: 0
};

function touchUpPixels(image, width, height) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  if (!context) throw new Error("Düzeltme alanı oluşturulamadı.");
  context.drawImage(image, 0, 0, width, height);
  return context.getImageData(0, 0, width, height).data;
}

// R151: one rectangle of a photo at its natural size (1:1, no scaling).
function touchUpRegionPixels(image, region) {
  const canvas = document.createElement("canvas");
  canvas.width = region.width;
  canvas.height = region.height;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  if (!context) throw new Error("Düzeltme alanı oluşturulamadı.");
  context.drawImage(image, region.x, region.y, region.width, region.height, 0, 0, region.width, region.height);
  return context.getImageData(0, 0, region.width, region.height).data;
}

function renderTouchUp() {
  touchUp.frame = 0;
  const { size, mask } = touchUp;
  if (!size || !mask) return;
  const out = compositeTouchUp(touchUp.original, touchUp.result, mask, size.width, size.height);
  if (touchUp.showMask) {
    for (let i = 0; i < mask.length; i++) {
      const weight = mask[i] * 0.45;
      if (weight <= 0) continue;
      out[i * 4] = Math.round(out[i * 4] * (1 - weight) + 255 * weight);
      out[i * 4 + 1] = Math.round(out[i * 4 + 1] * (1 - weight) + 64 * weight);
      out[i * 4 + 2] = Math.round(out[i * 4 + 2] * (1 - weight) + 64 * weight);
    }
  }
  elements.touchUpCanvas.getContext("2d").putImageData(new ImageData(out, size.width, size.height), 0, 0);
  showTouchUpState();
}

function scheduleTouchUpRender() {
  if (!touchUp.frame) touchUp.frame = requestAnimationFrame(renderTouchUp);
}

function showTouchUpState() {
  elements.touchUpUndo.disabled = !canUndo(touchUp.history);
  elements.touchUpRedo.disabled = !canRedo(touchUp.history);
  elements.touchUpSave.disabled = touchUp.busy || !canUndo(touchUp.history);
  elements.touchUpRestore.setAttribute("aria-pressed", String(touchUp.mode === "restore"));
  elements.touchUpKeep.setAttribute("aria-pressed", String(touchUp.mode === "keep"));
  elements.touchUpShowMask.setAttribute("aria-pressed", String(touchUp.showMask));
}

function setTouchUpHistory(history) {
  touchUp.history = history;
  touchUp.mask = rasterizeStrokes(history.strokes, touchUp.size.width, touchUp.size.height);
  scheduleTouchUpRender();
}

function setTouchUpBrush(value) {
  touchUp.radius = clampBrush(value);
  elements.touchUpBrush.value = String(Math.round(touchUp.radius * 100));
}

async function openTouchUp() {
  const item = state.result;
  if (!item || !state.target || item.generative || touchUp.busy) return;
  touchUp.busy = true;
  let original = null;
  let result = null;
  try {
    [original, result] = await Promise.all([loadImage(state.target.file), loadImage(item.blob)]);
    const size = previewSize(original.image.naturalWidth, original.image.naturalHeight);
    touchUp.original = touchUpPixels(original.image, size.width, size.height);
    touchUp.result = touchUpPixels(result.image, size.width, size.height);
    touchUp.size = size;
    touchUp.item = item;
  } catch {
    showToast("Düzeltme alanı hazırlanamadı; görünüm değişmedi.");
    return;
  } finally {
    if (original) URL.revokeObjectURL(original.url);
    if (result) URL.revokeObjectURL(result.url);
    touchUp.busy = false;
  }
  touchUp.history = createTouchUpHistory();
  touchUp.mask = new Float32Array(touchUp.size.width * touchUp.size.height);
  touchUp.stroke = null;
  touchUp.mode = "restore";
  touchUp.showMask = false;
  elements.touchUpCanvas.width = touchUp.size.width;
  elements.touchUpCanvas.height = touchUp.size.height;
  if (elements.inspectorDialog?.open) closeInspector();
  if (!elements.touchUpDialog.open) elements.touchUpDialog.showModal();
  renderTouchUp();
}

function finishTouchUp() {
  if (elements.touchUpDialog.open) elements.touchUpDialog.close();
  touchUp.original = touchUp.result = touchUp.mask = touchUp.item = null;
  touchUp.history = createTouchUpHistory();
}

async function cancelTouchUp() {
  if (touchUp.busy) return;
  if (canUndo(touchUp.history)) {
    const confirmed = await showAppDialog({
      title: "Düzeltme kaydedilmedi",
      message: "Boyadığın alanlar kaybolur. Görünümlerin değişmez.",
      confirmLabel: "Kaydetmeden kapat",
      cancelLabel: "Düzeltmeye dön",
      danger: true
    });
    if (!confirmed) return;
  }
  finishTouchUp();
}

async function saveTouchUp() {
  const item = touchUp.item;
  if (!item || touchUp.busy || !canUndo(touchUp.history) || !state.target) return;
  touchUp.busy = true;
  showTouchUpState();
  let original = null;
  let result = null;
  try {
    [original, result] = await Promise.all([loadImage(state.target.file), loadImage(item.blob)]);
    const width = original.image.naturalWidth;
    const height = original.image.naturalHeight;
    // R151: only the painted box is read and blended. Outside it the mask is
    // exactly zero, so those pixels are the result's, drawn once onto the canvas.
    // A 12 MP photo no longer needs four full-size pixel and mask copies.
    const region = targetRegion(maskBounds(touchUp.mask, touchUp.size.width, touchUp.size.height),
      touchUp.size.width, touchUp.size.height, width, height);
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext("2d", { willReadFrequently: true });
    if (!context) throw new Error("Görsel oluşturulamadı.");
    context.drawImage(result.image, 0, 0, width, height);
    if (region && region.width > 0 && region.height > 0) {
      const mask = resizeMaskRegion(touchUp.mask, touchUp.size.width, touchUp.size.height, width, height, region);
      const out = compositeTouchUp(touchUpRegionPixels(original.image, region),
        context.getImageData(region.x, region.y, region.width, region.height).data, mask, region.width, region.height);
      context.putImageData(new ImageData(out, region.width, region.height), region.x, region.y);
    }
    const blob = await new Promise((resolve, reject) => canvas.toBlob(
      (value) => (value ? resolve(value) : reject(new Error("Görsel oluşturulamadı."))), "image/png"));
    const share = restoredShare(touchUp.original, touchUp.result, touchUp.mask);
    const strokes = touchUp.history.strokes.length;
    touchUp.busy = false;
    finishTouchUp();
    addResult(blob, item.label + " · bölgesel düzeltme", { touchUp: { strokes, restoredShare: share } }, { protect: item });
    showToast("Düzeltilmiş görünüm eklendi; önceki görünüm de geçmişte duruyor.");
  } catch {
    showToast("Düzeltme kaydedilemedi; görünümlerin değişmedi.");
  } finally {
    if (original) URL.revokeObjectURL(original.url);
    if (result) URL.revokeObjectURL(result.url);
    touchUp.busy = false;
    if (elements.touchUpDialog.open) showTouchUpState();
  }
}

function touchUpPoint(event) {
  const box = elements.touchUpCanvas.getBoundingClientRect();
  if (!box.width || !box.height) return null;
  return { x: (event.clientX - box.left) / box.width, y: (event.clientY - box.top) / box.height };
}

function endTouchUpStroke() {
  const stroke = touchUp.stroke;
  touchUp.stroke = null;
  if (!stroke) return;
  const history = addStroke(touchUp.history, stroke);
  // The oldest stroke falls off at the cap: paint the mask again from the list.
  if (history.strokes.length === MAX_STROKES) setTouchUpHistory(history);
  else touchUp.history = history;
  showTouchUpState();
}

function initializeTouchUp() {
  if (!elements.touchUpDialog || !elements.touchUpButton) return;
  elements.touchUpButton.addEventListener("click", openTouchUp);
  elements.touchUpCancel.addEventListener("click", cancelTouchUp);
  elements.touchUpSave.addEventListener("click", saveTouchUp);
  elements.touchUpRestore.addEventListener("click", () => { touchUp.mode = "restore"; showTouchUpState(); });
  elements.touchUpKeep.addEventListener("click", () => { touchUp.mode = "keep"; showTouchUpState(); });
  elements.touchUpBrush.addEventListener("input", () => setTouchUpBrush(Number(elements.touchUpBrush.value) / 100));
  elements.touchUpUndo.addEventListener("click", () => setTouchUpHistory(undoStroke(touchUp.history)));
  elements.touchUpRedo.addEventListener("click", () => setTouchUpHistory(redoStroke(touchUp.history)));
  elements.touchUpShowMask.addEventListener("click", () => { touchUp.showMask = !touchUp.showMask; scheduleTouchUpRender(); });
  elements.touchUpDialog.addEventListener("cancel", (event) => { event.preventDefault(); cancelTouchUp(); });
  elements.touchUpDialog.addEventListener("keydown", (event) => {
    const action = touchUpAction(event);
    if (!action || !touchUp.size) return;
    event.preventDefault();
    if (action === "undo") setTouchUpHistory(undoStroke(touchUp.history));
    else if (action === "redo") setTouchUpHistory(redoStroke(touchUp.history));
    else if (action === "brush-down") setTouchUpBrush(touchUp.radius - 0.01);
    else if (action === "brush-up") setTouchUpBrush(touchUp.radius + 0.01);
  });
  const canvas = elements.touchUpCanvas;
  canvas.addEventListener("pointerdown", (event) => {
    if (!touchUp.size || touchUp.busy || (event.pointerType === "mouse" && event.button !== 0)) return;
    const point = touchUpPoint(event);
    if (!point) return;
    canvas.setPointerCapture?.(event.pointerId);
    touchUp.stroke = { mode: touchUp.mode, radius: touchUp.radius, points: [point], pointerId: event.pointerId };
    paintStroke(touchUp.mask, touchUp.size.width, touchUp.size.height, { ...touchUp.stroke, points: [point] });
    scheduleTouchUpRender();
  });
  canvas.addEventListener("pointermove", (event) => {
    const stroke = touchUp.stroke;
    if (!stroke || stroke.pointerId !== event.pointerId) return;
    const point = touchUpPoint(event);
    if (!point) return;
    const last = stroke.points[stroke.points.length - 1];
    stroke.points.push(point);
    paintStroke(touchUp.mask, touchUp.size.width, touchUp.size.height, { ...stroke, points: [last, point] });
    scheduleTouchUpRender();
    if (stroke.points.length >= MAX_POINTS_PER_STROKE) endTouchUpStroke();
  });
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
    canvas.addEventListener(type, (event) => {
      if (touchUp.stroke?.pointerId === event.pointerId) endTouchUpStroke();
    });
  }
}

function initializeInspector() {
  if (!elements.inspectorDialog || !elements.inspectButton) return;
  elements.inspectButton.addEventListener("click", openInspector);
  elements.favoriteButton.addEventListener("click", toggleFavorite);
  elements.inspectorFavorite.addEventListener("click", toggleFavorite);
  elements.inspectorClose.addEventListener("click", closeInspector);
  elements.inspectorPrev.addEventListener("click", () => stepInspector(-1));
  elements.inspectorNext.addEventListener("click", () => stepInspector(1));
  elements.inspectorZoomIn.addEventListener("click", () => zoomInspector(ZOOM_STEP));
  elements.inspectorZoomOut.addEventListener("click", () => zoomInspector(1 / ZOOM_STEP));
  elements.inspectorReset.addEventListener("click", () => applyInspectorView(resetView()));
  elements.inspectorBefore.addEventListener("click", () => toggleInspectorBefore());
  elements.inspectorFullscreen.addEventListener("click", toggleInspectorFullscreen);
  elements.inspectorLayout.addEventListener("click", () => setInspectorLayout(!inspector.side));
  elements.inspectorBase.addEventListener("change", () => {
    const value = elements.inspectorBase.value;
    inspector.base = value === "original" ? null : state.results[Number(value)] || null;
    showInspectorItem();
  });
  elements.inspectorSplit.addEventListener("input", () => {
    elements.inspectorFrame.style.setProperty("--split", Number(elements.inspectorSplit.value) + "%");
  });
  bindInspectorSurface(elements.inspectorFrame);
  for (const pane of elements.inspectorSide.querySelectorAll(".inspector-pane")) bindInspectorSurface(pane);
  elements.inspectorDialog.addEventListener("keydown", (event) => {
    const action = inspectorAction(event);
    if (!action) return;
    event.preventDefault();
    if (action === "previous") stepInspector(-1);
    else if (action === "next") stepInspector(1);
    else if (action === "zoom-in") zoomInspector(ZOOM_STEP);
    else if (action === "zoom-out") zoomInspector(1 / ZOOM_STEP);
    else if (action === "reset") applyInspectorView(resetView());
    else if (action === "fullscreen") toggleInspectorFullscreen();
    else if (action === "before") toggleInspectorBefore();
    else if (action === "favorite") toggleFavorite();
    else if (action === "layout") setInspectorLayout(!inspector.side);
  });
  window.addEventListener("resize", () => {
    if (elements.inspectorDialog.open) applyInspectorView(inspector.view);
  });
}

// Press and hold the result to see the original, release to see the result.
function initializeHoldToCompare() {
  const view = elements.resultView;
  const hold = (on) => view.classList.toggle("is-holding", on);
  view.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 && event.pointerType === "mouse") return;
    hold(true);
  });
  for (const type of ["pointerup", "pointerleave", "pointercancel"]) view.addEventListener(type, () => hold(false));
  view.addEventListener("contextmenu", (event) => event.preventDefault());
}

function resultStrength() {
  return Number(elements.strengthRange.value) / 100;
}

function updateResultView() {
  const split = Number(elements.compareRange.value);
  elements.resultView.style.setProperty("--split", split + "%");
  elements.resultView.style.setProperty("--strength", String(resultStrength()));
  elements.resultView.classList.toggle("is-comparing", split > 0);
  elements.strengthValue.textContent = "%" + elements.strengthRange.value;
}

function renderResultHistory() {
  elements.historyStrip.replaceChildren();
  elements.historyCount.textContent = state.results.length + " / " + MAX_RESULT_HISTORY;
  const best = bestResultIndex(state.results);
  state.results.forEach((item, index) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "history-item";
    button.setAttribute("aria-pressed", String(item === state.result));
    button.title = item.label;
    const image = document.createElement("img");
    image.src = item.url;
    image.alt = "";
    image.loading = "lazy";
    const caption = document.createElement("span");
    const score = similarityScore(item.similarity);
    const relative = relativeIdentity(item.similarity, item.referenceMedian);
    caption.textContent = relative !== null ? "%" + relative : score === null ? String(index + 1) : String(score);
    if (redrawIdentityScope(item.diagnostics || {})) {
      caption.title = redrawIdentityScope(item.diagnostics);
      button.title += " · " + caption.title;
    }
    if (item.favorite) {
      button.classList.add("is-favorite");
      caption.textContent = "♥ " + caption.textContent;
      button.title += " · favori";
    }
    if (index === best && state.results.length > 1) {
      button.classList.add("is-best");
      button.title = item.label + (redrawIdentityScope(item.diagnostics || {}) ? " · motor ölçümüne göre en benzer aday" : " · en benzer görünüm");
    }
    button.append(image, caption);
    button.addEventListener("click", () => selectResult(index));
    elements.historyStrip.append(button);
  });
}

function selectResult(index) {
  const item = state.results[index];
  if (!item || !state.target) return;
  state.result = item;
  elements.originalImage.src = state.target.url;
  elements.resultImage.src = item.url;
  elements.resultView.hidden = false;
  elements.resultTools.hidden = false;
  elements.outputPlaceholder.hidden = true;
  elements.outputStage.classList.add("has-result");
  elements.outputSymbol.hidden = true;
  elements.outputTitle.textContent = "Görünüm " + (index + 1);
  elements.outputStatus.textContent = item.label;
  // A regenerated photo is a different rendering: blending it with the
  // original would ghost two faces, so it is shown and saved at 100%.
  elements.strengthRange.disabled = item.generative === true;
  if (item.generative) elements.strengthRange.value = "100";
  elements.useResultAsTargetButton.hidden = item.generative !== true;
  // A regenerated photo is not a face layer over the original: painting the
  // original back into it would ghost two heads, so touch-up is not offered.
  if (elements.touchUpButton) elements.touchUpButton.hidden = item.generative === true;
  showFavoriteState(item);
  if (elements.inspectorDialog?.open) showInspectorItem();
  scheduleHistorySave();
  const quality = [
    describeTouchUp(item.touchUp),
    describeSimilarity(item.similarity, item.before, item.referenceMedian),
    redrawIdentityScope(item.diagnostics || {}),
    describeFinalNativeGeometry(item.diagnostics || {}),
    describeInputIdentity(item.diagnostics?.["x-retake-input-identity"], item.before, item.diagnostics?.["x-retake-identity-photo-level"]),
    describeGenerative(item.diagnostics),
    describeNaturalness(item.naturalness),
    item.identityModel ? "kimlik modeli: " + ({ hyperswap_1b_256: "HyperSwap 1b", alphaface_256: "AlphaFace" }[item.identityModel] || item.identityModel) : "",
    item.shapeTwin === "applied" ? "yüz şekli (çene hattı) referans kişiye uyarlandı" : item.shapeTwin === "kept-unshaped" ? "yüz şekli uyarlaması benzerliği düşürdüğü için uygulanmadı" : "",
    item.diagnostics?.['x-retake-identity-pixel-scope']==='visible-engine-crop' ? 'kimlik ölçümü: motorun görünür yüz kırpımı (tarayıcı ölçekleme öncesi)' : '',
    item.faceEdit ? `yüz içi değişim %${(item.faceEdit.changedRatio*100).toFixed(1).replace('.',',')} · ortalama en büyük RGB kanal farkı ${item.faceEdit.meanDelta.toFixed(1).replace('.',',')}/255` : "",
    describeAdaptiveQuality(item.similarity, item.before, item.identityAspiration, item.finalistAttempts),
    describePortraitEdit(item.portraitStatus, item.portraitProvider, item.portraitCount),
    describeFluxStatus(item.fluxStatus),
    describeFluxMetrics(item.fluxIdentityDelta,item.fluxDetailDelta,item.fluxStrength),
    item.fluxBlendMode === 'texture' ? 'FLUX ölçülen aday: sınırlı alın/yanak dokusu' : '',
    item.fluxBlendMode === 'texture' && Number.isFinite(item.fluxSkinGain) ? 'girişe göre cilt doku uyumu farkı '+(100*item.fluxSkinGain).toFixed(1).replace('.',',') : '',
    describeNvidiaJudge(item.nvidiaJudge, item.nvidiaJudgeVotes, item.nvidiaJudgeAgreement, item.nvidiaJudgeLayout),
    describeIdentitySufficiency(item.identitySufficient),
    describeSelfFidelity(item.selfFidelity),
    describeUltraSchedule(item.ultraSchedule, item.calibrationSamples),
    describeUltraDepth(item.ultraDepth, item.ultraRefinements, item.realismFinalists),
    describeFineFeatures(item.fineFeatures, item.fineDetail, item.catchlights, item.sclera),
    describeUltraTiming(item.ultraTiming, item.diagnostics?.["browser-redraw-seconds"]),
    describeNativeFinish(item.nativeFinish),
    item.nvidiaJudge === 'error' ? describeJudgeError(item.nvidiaJudgeError) : '',
    item.nvidiaJudgeReason ? ({NOT_ENOUGH_VOTES:'geçerli jüri oyu yetersiz',SPLIT_VOTE:'jüri oyları ayrıştı',NARROW_MARGIN:'jüri puan farkı yetersiz',CONSENSUS:'jüri uzlaşısı'})[item.nvidiaJudgeReason] || item.nvidiaJudgeReason : '',
    item.nvidiaJudgeModels ? 'Jüri modelleri: '+item.nvidiaJudgeModels : '',
    item.nvidiaJudgeFinalists > 0 ? 'jüri finalisti: '+item.nvidiaJudgeFinalists : '',
    item.nvidiaJudgeRetryAttempts > 0 ? 'jüri için ek yerel arama: '+item.nvidiaJudgeRetryAttempts+' deneme' : '',
    item.nvidiaJudge === 'single-finalist' ? 'NVIDIA karşılaştırması yapılmadı; yerel sonuç korundu' : '',
    item.nimEditor && item.nimEditor !== "retake-local/flux2-klein-4b" ? 'NVIDIA yerel model: '+item.nimEditor : '',
    item.detailGate === "passed" ? "bölgesel ayrıntı kontrolü geçti" : "",
    item.detailGate.startsWith("failed:") ? "uyarı: bölgesel ayrıntı zayıf (" + ({eyes:"gözler",nose:"burun",mouth:"ağız",lower_face:"çene"}[item.detailGate.slice(7).split("-")[0]] || "yüz") + ")" : "",
    item.detailRegions ? "Orijinale göre doku enerjisi: " + Object.entries({eyes:"göz",nose:"burun",mouth:"ağız",lower_face:"alt yüz"}).map(([region,name]) => { const part=item.detailRegions.split(",").find(value=>value.startsWith(region+":")); const ratio=part ? Number(part.split(":")[1]) : NaN; return name+" "+(Number.isFinite(ratio) && ratio>=0 ? ratio.toFixed(2)+"×" : "ölçülemedi"); }).join(", ") : "",
    item.regionalEdit ? "Bölgesel RGB farkı (/255): " + item.regionalEdit.split(",").map(part => { const [region,value]=part.split(":"); const name=({eyes:"göz",nose:"burun",mouth:"ağız",lower_face:"alt yüz",moustache:"bıyık",chin:"çene",forehead:"alın",brows:"kaşlar",left_cheek:"sol yanak",right_cheek:"sağ yanak",left_jaw:"sol çene",right_jaw:"sağ çene"})[region]; const delta=Number(value); return name && Number.isFinite(delta) && delta>=0 && delta<=255 ? name+" "+delta.toFixed(1) : ""; }).filter(Boolean).join(", ") : "",
    describePortraitEvidence(item.lowerTexture,item.referenceAppearance),
    describePortraitGeometry(item.portraitGeometry),
    describeExpressionChange(item.portraitGeometry),
    validQualityRevision(item.diagnostics?.["x-retake-quality-revision"]) ? "kalite sürümü "+item.diagnostics["x-retake-quality-revision"] : "",
    describeSourcePortraitQuality(item.sourcePortraitQuality),
    item.inputPreparation === 'native-contrast' ? 'küçük yüz için yerel kontrast hazırlığı kullanıldı' : '',
    item.neckStatus === "applied" ? "boyun/boğaz ten uyumu: "+item.neckPixels+" piksel" : item.neckStatus && item.neckStatus !== "off" ? "boyun korundu: "+(({ "no-mesh":"yüz işaretleri yetersiz","pose-uncertain":"poz belirsiz","skin-uncertain":"ten alanı belirsiz","neck-not-visible":"boyun görünmüyor","already-balanced":"ek düzeltme gerekli değil","quality-rejected":"kalite kontrolü","error":"işlem hatası","unreadable":"görüntü okunamadı"})[item.neckStatus] || "uygun aday yok") : "",
    describeNeckEvidence(item.neckEvidence),
    item.photoBalance ? "orijinal fotoğraf dokusu dengelendi" : "",
    item.before === null ? "orijinal kimlik ölçülemedi" : "",
    item.realism ? "fotoğraf gerçekçiliği" : "",
    item.texture && item.texture !== "average" ? "gerçek referans cilt dokusu" : "",
    item.realFace ? "gerçek fotoğraf dokusu" : "",
    item.lowerFace ? "referans sakal/çene dokusu" : "",
    item.completeIdentity ? "tam yüz referans ayrıntısı" : "",
    item.jawFocused ? "çene geometrisi uyarlaması" : "",
    item.rimCleanup ? "yüz kenarı yumuşatıldı" : "",
    item.upperSeam === "applied" ? "üst yüz renk geçişi iyileştirildi" +
      (Number.isFinite(item.upperSeamGain) ? " (kenar +"+item.upperSeamGain.toFixed(1).replace(".",",")+" puan)" : "") :
      item.upperSeam === "quality-rejected" ? "üst yüz geçiş adayı kalite kontrolünde elendi" : "",
    item.identitySelection === "identity-only" ? "referans sakal/çene aktarımı finalde seçilemedi" : ""
  ].filter(Boolean).join(" · ");
  elements.qualityBadge.textContent = quality;
  elements.qualityBadge.hidden = !quality;
  renderQcCentre(item);
  updateResultView();
  renderResultHistory();
  updateSwapAvailability();
}

// R140: quality-control centre for the shown look (measured checks only).
function renderQcCentre(item) {
  if (!elements.qcCentre) return;
  const rows = qcChecks(item, { expectedRevision: EXPECTED_QUALITY_REVISION });
  elements.qcCentre.hidden = rows.length === 0;
  elements.qcSummary.textContent = qcSummary(rows).text;
  elements.qcList.replaceChildren(...rows.map((entry) => {
    const line = document.createElement("li");
    line.dataset.status = entry.status;
    const label = document.createElement("strong");
    label.textContent = entry.label;
    const badge = document.createElement("span");
    badge.className = "qc-status";
    badge.textContent = QC_STATUS_TEXT[entry.status];
    const text = document.createElement("span");
    text.textContent = entry.text;
    line.append(label, badge, text);
    return line;
  }));
}

function addResult(blob, label, scores = {}, options = {}) {
  const item = {
    blob,
    url: createObjectURL(blob),
    label,
    faceEdit: scores.faceEdit ?? null,
    portraitStatus: scores.portraitStatus,
    portraitProvider: scores.portraitProvider,
    portraitCount: scores.portraitCount,
    nimEditor: scores.nimEditor || '',
    nvidiaJudge: scores.nvidiaJudge || "",
    identitySufficient: scores.identitySufficient || "",
    selfFidelity: scores.selfFidelity || "",
    ultraSchedule: scores.ultraSchedule || "",
    calibrationSamples: Number.isInteger(scores.calibrationSamples) ? scores.calibrationSamples : null,
    ultraDepth: scores.ultraDepth || "",
    fineFeatures: scores.fineFeatures || "",
    ultraTiming: scores.ultraTiming || "",
    nativeFinish: scores.nativeFinish && typeof scores.nativeFinish === "object" ? scores.nativeFinish : null,
    portraitGeometry: scores.portraitGeometry ?? null,
    sourcePortraitQuality: scores.sourcePortraitQuality ?? null,
    diagnostics: scores.diagnostics && typeof scores.diagnostics === "object" ? resultShellEvidence(scores.diagnostics) : null,
    qualityComparison: scores.qualityComparison || null,
    fineDetail: scores.fineDetail || "",
    catchlights: scores.catchlights || "",
    sclera: scores.sclera || "",
    ultraRefinements: scores.ultraRefinements || "",
    realismFinalists: Number.isInteger(scores.realismFinalists) ? scores.realismFinalists : null,
    nvidiaJudgeVotes: Number.isInteger(scores.nvidiaJudgeVotes) ? scores.nvidiaJudgeVotes : null,
    nvidiaJudgeAgreement: Number.isFinite(scores.nvidiaJudgeAgreement) ? scores.nvidiaJudgeAgreement : null,
    fluxStatus: scores.fluxStatus || "",
    fluxIdentityDelta: scores.fluxIdentityDelta ?? null,
    fluxDetailDelta: scores.fluxDetailDelta ?? null,
    fluxStrength: scores.fluxStrength ?? null,
    fluxBlendMode: scores.fluxBlendMode || '',
    fluxSkinGain: scores.fluxSkinGain ?? null,
    identityAspiration: scores.identityAspiration ?? null,
    finalistAttempts: scores.finalistAttempts ?? null,
    nvidiaJudgeError: scores.nvidiaJudgeError || "",
    nvidiaJudgeReason: scores.nvidiaJudgeReason || "",
    nvidiaJudgeModels: scores.nvidiaJudgeModels || "",
    nvidiaJudgeLayout: scores.nvidiaJudgeLayout || "",
    nvidiaJudgeFinalists: Number.isInteger(scores.nvidiaJudgeFinalists) ? scores.nvidiaJudgeFinalists : null,
    nvidiaJudgeRetryAttempts: Number.isInteger(scores.nvidiaJudgeRetryAttempts) ? scores.nvidiaJudgeRetryAttempts : null,
    detailGate: scores.detailGate || "",
    detailRegions: scores.detailRegions || "",
    regionalEdit: scores.regionalEdit || "",
    inputPreparation: scores.inputPreparation || "",
    lowerTexture: scores.lowerTexture || "",
    referenceAppearance: scores.referenceAppearance ?? null,
    neckStatus: scores.neckStatus || "",
    neckPixels: scores.neckPixels ?? null,
    neckEvidence: scores.neckEvidence || '',
    photoBalance: scores.photoBalance === true,
    similarity: scores.similarity ?? null,
    before: scores.before ?? null,
    realFace: scores.realFace === true,
    lowerFace: scores.lowerFace === true,
    completeIdentity: scores.completeIdentity === true,
    jawFocused: scores.jawFocused === true,
    rimCleanup: scores.rimCleanup === true,
    upperSeam: scores.upperSeam || "",
    upperSeamGain: Number.isFinite(scores.upperSeamGain) ? scores.upperSeamGain : null,
    identitySelection: scores.identitySelection || "",
    realism: scores.realism === true,
    texture: scores.texture || "average",
    referenceMedian: scores.referenceMedian ?? null,
    naturalness: scores.naturalness ?? null,
    identityModel: scores.identityModel || "",
    shapeTwin: scores.shapeTwin || "",
    // R138: a touch-up of another look; its identity was not measured again.
    touchUp: scores.touchUp && typeof scores.touchUp === "object"
      ? { strokes: Number.isInteger(scores.touchUp.strokes) ? scores.touchUp.strokes : 0,
          restoredShare: Number.isFinite(scores.touchUp.restoredShare) ? scores.touchUp.restoredShare : null }
      : null,
    // R41: a regenerated full photo, not a face layer over the original.
    generative: scores.generative === true
  };
  state.results.push(item);
  while (state.results.length > MAX_RESULT_HISTORY) {
    const [removed] = state.results.splice(evictionIndex(state.results, options.protect), 1);
    URL.revokeObjectURL(removed.url);
  }
  if (options.select === false) renderResultHistory();
  else {
    elements.compareRange.value = "0";
    elements.strengthRange.value = "100";
    selectResult(state.results.length - 1);
  }
  return item;
}

// The file that is saved or shared: the selected look at the chosen strength
// and format. At full strength as PNG it is the untouched lossless result.
function measureTransparency(image) {
  try {
    const width = image.naturalWidth || image.width;
    const height = image.naturalHeight || image.height;
    const scale = Math.min(1, 256 / Math.max(width, height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(width * scale));
    canvas.height = Math.max(1, Math.round(height * scale));
    const context = canvas.getContext("2d", { willReadFrequently: true });
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    return transparentFraction(context.getImageData(0, 0, canvas.width, canvas.height).data);
  } catch {
    return 0;
  }
}

async function buildExportFile() {
  let format = elements.exportFormat.value === "jpeg" ? "jpeg" : "png";
  if (format === "jpeg" && state.target?.transparent) {
    // JPG has no transparency: a removed background would be saved as black.
    format = "png";
    showToast("Fotoğrafın arka planı saydam; JPG'de siyah olacağı için PNG olarak kaydedildi.");
  }
  const strength = state.result.generative ? 1 : resultStrength();
  let blob = state.result.blob;
  if (state.result.generative && format === "jpeg") {
    const result = await loadImage(state.result.blob);
    try {
      const canvas = document.createElement("canvas");
      canvas.width = result.image.naturalWidth;
      canvas.height = result.image.naturalHeight;
      const context = canvas.getContext("2d");
      if (!context) throw new Error("Dışa aktarma alanı oluşturulamadı.");
      context.drawImage(result.image, 0, 0);
      blob = await new Promise((resolve, reject) => canvas.toBlob(
        (value) => (value ? resolve(value) : reject(new Error("Görsel dışa aktarılamadı."))), "image/jpeg", 0.95));
    } finally {
      URL.revokeObjectURL(result.url);
    }
  } else if (format === "jpeg" || strength < 1) {
    const [original, result] = await Promise.all([loadImage(state.target.file), loadImage(state.result.blob)]);
    try {
      const canvas = document.createElement("canvas");
      canvas.width = original.image.naturalWidth;
      canvas.height = original.image.naturalHeight;
      // PNG keeps a removed (transparent) background instead of turning it black.
      const context = canvas.getContext("2d", { alpha: format === "png" });
      if (!context) throw new Error("Dışa aktarma alanı oluşturulamadı.");
      context.drawImage(original.image, 0, 0);
      context.globalAlpha = strength;
      context.drawImage(result.image, 0, 0, canvas.width, canvas.height);
      blob = await new Promise((resolve, reject) => canvas.toBlob(
        (value) => (value ? resolve(value) : reject(new Error("Görsel dışa aktarılamadı."))),
        "image/" + format,
        0.95
      ));
    } finally {
      URL.revokeObjectURL(original.url);
      URL.revokeObjectURL(result.url);
    }
  }
  const extension = format === "jpeg" ? "jpg" : "png";
  return new File([blob], "retake-" + Date.now() + "." + extension, { type: "image/" + format });
}

function isLikelyMobile() {
  return /Android|iPhone|iPad|iPod/i.test(navigator.userAgent) ||
    (navigator.maxTouchPoints > 1 && /Macintosh/.test(navigator.userAgent));
}

function selectTargetFace(index) {
  if (state.isSwapping || state.targetLoading) return;
  if (!state.target || !Number.isInteger(index) || !state.target.faces[index]) return;
  state.selectedFaceIndex = index;
  // Every deliberate face pick is a new user-authorized run, including a
  // different face in the same photo after an earlier result was delivered.
  state.autoRunTargetToken = null;
  state.nextVariation = 0;
  clearResult();
  drawTargetPreview();
  renderFaceChips();
  updateSwapAvailability();
}

async function setTargetPhoto(file) {
  if (state.isSwapping || state.targetLoading) return;
  const validation = validateImageFile(file);
  if (!validation.valid) {
    showToast(validation.reason);
    return;
  }
  const token = ++state.targetLoadToken;
  state.targetLoading = true;
  elements.targetMeta.textContent = "Fotoğraf yükleniyor…";
  updateSwapAvailability();
  try {
    const loaded = await loadImage(file);
    if (token !== state.targetLoadToken) {
      URL.revokeObjectURL(loaded.url);
      return;
    }
    const dimensions = validateImageDimensions(loaded.image.naturalWidth, loaded.image.naturalHeight);
    if (!dimensions.valid) {
      URL.revokeObjectURL(loaded.url);
      state.targetLoading = false;
      elements.targetMeta.textContent = dimensions.reason;
      updateSwapAvailability();
      showToast(dimensions.reason);
      return;
    }
    let faces = [];
    let detectionMessage = "Yüz algılama yapılamadı.";
    if (state.detector) {
      try {
        faces = await detectFaces(loaded.image);
        detectionMessage = faces.length === 0
          ? "Fotoğrafta yüz bulunamadı."
          : faces.length + " yüz algılandı.";
      } catch (error) {
        detectionMessage = error.message;
      }
    } else {
      detectionMessage = "Yüz algılama motoru hazırlanıyor; fotoğraf şimdilik önizleme için açıldı.";
    }

    if (token !== state.targetLoadToken) {
      URL.revokeObjectURL(loaded.url);
      return;
    }
    if (state.target?.url) URL.revokeObjectURL(state.target.url);
    clearResult();
    const transparent = measureTransparency(loaded.image) > TRANSPARENT_TARGET_FRACTION;
    state.target = { file, image: loaded.image, url: loaded.url, faces, transparent };
    state.nextVariation = 0;
    state.targetLoading = false;
    // Never assume the first detected face is the user's intended target.
    // A deliberate click on the face (or its chip) is required to start a job.
    state.selectedFaceIndex = null;
    elements.targetEmpty.hidden = true;
    elements.targetPreview.hidden = false;
    elements.clearTarget.hidden = false;
    elements.targetMeta.textContent =
      loaded.image.naturalWidth + " × " + loaded.image.naturalHeight + " px · " + formatBytes(file.size) + " · " + detectionMessage;
    drawTargetPreview();
    renderFaceChips();
    updateSwapAvailability();
    // The background warning must not be overwritten by the detection toast.
    const selectionMessage = faces.length
      ? `${faces.length} yüz algılandı. Düzenlemek istediğin yüzün üzerine tıkla; motor yalnızca seçtiğin yüzü işleyecek.`
      : detectionMessage;
    showToast(transparent
      ? selectionMessage + " Bu fotoğrafın arka planı silinmiş (saydam): Retake yalnız yüzü değiştirir, arka planı geri getiremez. Arka planın görünmesi için orijinal fotoğrafı seç."
      : selectionMessage);
    // R152: a result left by a refresh comes back only onto this same photo.
    checkResumeJob();
  } catch (error) {
    if (token === state.targetLoadToken) {
      state.targetLoading = false;
      elements.targetMeta.textContent = error.message || "Fotoğraf yüklenemedi.";
      updateSwapAvailability();
    }
    showToast(error.message || "Fotoğraf yüklenemedi.");
  }
}

function clearTargetPhoto() {
  if (state.isSwapping || state.targetLoading) return;
  state.targetLoadToken += 1;
  if (state.target?.url) URL.revokeObjectURL(state.target.url);
  clearResult();
  state.target = null;
  state.nextVariation = 0;
  state.selectedFaceIndex = null;
  elements.targetCanvas.width = 1;
  elements.targetCanvas.height = 1;
  elements.targetPreview.hidden = true;
  elements.targetEmpty.hidden = false;
  elements.clearTarget.hidden = true;
  elements.faceSelection.hidden = true;
  elements.faceChips.replaceChildren();
  elements.targetMeta.textContent = "Henüz fotoğraf seçilmedi";
  elements.targetInput.value = "";
  updateSwapAvailability();
}

function renderReferenceBankCoverage() {
  const panel=$("#referenceBankCoverage");
  if(!panel)return;
  const profile=state.identityProfile;
  panel.textContent=describeReferenceBankCoverage(profile?.validCount===MAX_REFERENCE_FACES && profile.token===state.referenceLoadToken
    ? summarizeReferenceCoverage(profile.poseDescriptors,profile.weights,MAX_REFERENCE_FACES):null);
}

function renderReferences() {
  renderReferenceBankCoverage();
  elements.referencesGrid.replaceChildren();
  const readyCount = state.references.filter((item) => item.status === "ready").length;
  elements.referenceCount.textContent = readyCount + " / " + MAX_REFERENCE_FACES;
  elements.referencesEmpty.hidden = readyCount > 0;
  if (state.profileIsBuilding) {
    updateProfileIndicator({
      title: "Yüz profili oluşturuluyor",
      detail: "Referanslar hizalanıyor, kalite ağırlıkları ve kimlik profili hesaplanıyor.",
      progress: 72
    });
  } else if (state.identityProfile?.validCount === MAX_REFERENCE_FACES) {
    updateProfileIndicator({
      title: "Kişisel yüz profili hazır",
      detail: "Kimlik ve görünüm profili bu tarayıcıda önbelleğe alındı.",
      progress: 100,
      status: "ready"
    });
  } else if (state.referencesLoading) {
    updateProfileIndicator({
      title: "Profil kaynakları hazırlanıyor",
      detail: readyCount > 0 ? "Kaynak görseller kontrol ediliyor." : "Yerel profil kaynakları okunuyor.",
      progress: 8 + readyCount / MAX_REFERENCE_FACES * 34
    });
  } else if (readyCount === MAX_REFERENCE_FACES) {
    updateProfileIndicator({
      title: "Kaynak seti hazır",
      detail: "İlk düzenlemede yüz hizalama ve ArcFace kontrolü otomatik tamamlanacak.",
      progress: 46
    });
  } else {
    updateProfileIndicator({
      title: "Profil kaynakları eksik",
      detail: state.referenceLoadError || "Yerel referans dosyaları kontrol edilmeli.",
      progress: readyCount / MAX_REFERENCE_FACES * 36,
      status: "error"
    });
  }

  if (readyCount === 0) {
    const title = elements.referencesEmpty.querySelector("strong");
    const description = elements.referencesEmpty.querySelector("p");
    title.textContent = state.referencesLoading
      ? "Referans fotoğrafları yükleniyor"
      : "Henüz referans fotoğrafı yok";
    description.textContent = state.referencesLoading
      ? `${MAX_REFERENCE_FACES} fotoğraf hazırlanıyor.`
      : (state.referenceLoadError || "Kendi 25 fotoğrafını seç veya varsayılan havuza dön.");
  }

  state.references.forEach((reference) => {
    const card = document.createElement("article");
    card.className = "reference-card";

    if (reference.status === "ready" && reference.url) {
      const image = document.createElement("img");
      image.className = "reference-image";
      image.src = reference.url;
      image.alt = reference.name;
      image.loading = "lazy";
      image.decoding = "async";
      card.append(image);
    } else {
      const placeholder = document.createElement("div");
      placeholder.className = "reference-error";
      placeholder.textContent = reference.status === "loading" ? "Yükleniyor…" : "Görsel açılamadı";
      card.append(placeholder);
    }

    const name = document.createElement("span");
    name.className = "reference-name";
    name.textContent = reference.name;

    const label = document.createElement("span");
    label.className = "reference-state";
    label.textContent = reference.status !== "ready"
      ? (reference.status === "loading" ? "YÜKLENİYOR" : "AÇILAMADI")
      : reference.profileStatus === "included"
        ? (reference.profileMethod?.startsWith("FaceDetector") ? "PROFİLDE · YEDEK" : "PROFİLDE")
        : reference.profileStatus === "excluded"
          ? "PROFİLE ALINAMADI"
          : "YERELDE";
    if (reference.error || reference.profileError) label.title = reference.error || reference.profileError;

    card.append(name, label);
    elements.referencesGrid.append(card);
  });

  elements.reloadReferences.disabled = state.referencesLoading;
  elements.reloadReferences.textContent = state.referencesLoading ? "Yükleniyor…" : "Varsayılan havuza dön";
  elements.referenceProgress.textContent = state.referencesLoading && state.referenceLoadProgress
    ? `Fotoğraflar açılıyor · ${state.referenceLoadProgress.completed}/${state.referenceLoadProgress.total}`
    : state.profilePreparationProgress
      ? `Yüzler hizalanıyor · ${state.profilePreparationProgress.completed}/${state.profilePreparationProgress.total}`
    : "Fotoğraflar tarayıcıda işlenir; kişisel profil önbelleğini istediğin zaman temizleyebilirsin.";
  updateSwapAvailability();
}

async function loadLocalReferences({ force = false } = {}) {
  if (state.isSwapping) return 0;
  const token = ++state.referenceLoadToken;
  clearResult();
  state.identityProfile = null;
  state.referenceSetKey = null;
  state.referencesLoading = true;
  state.referenceLoadProgress = { completed: 0, total: MAX_REFERENCE_FACES };
  state.referenceLoadError = null;
  state.references.forEach((reference) => {
    if (reference.url) URL.revokeObjectURL(reference.url);
  });
  state.references = [];
  state.nextVariation = 0;
  renderReferences();

  try {
    const manifestUrl = new URL(REFERENCE_MANIFEST_URL, window.location.href).href;
    const { response: manifestResponse } = await fetchReferenceManifest(manifestUrl, { force });
    if (!manifestResponse.ok) {
      throw new Error("reference-faces/manifest.json bulunamadı.");
    }

    const references = parseReferenceManifest(await manifestResponse.json());
    if (token !== state.referenceLoadToken) return 0;
    state.references = references.map((reference) => ({ ...reference, status: "loading" }));
    renderReferences();

    const imageBaseUrl = new URL("./reference-faces/", window.location.href).href;
    const photoUrls = references.map((reference) => getReferenceImageUrl(reference.file, imageBaseUrl));
    // Photos are downloaded once and then read from this device's cache.
    requestPersistentStorage();
    let downloaded = 0;
    // Two at a time: 25 multi-megapixel photos decoded together stall the page
    // (and can exhaust a phone's memory).
    const results = await settleWithLimit(references, 2, async (reference, index) => {
      const endpoint = photoUrls[index];
      const { response, fromCache } = await fetchCachedReference(endpoint, {
        force,
        init: { headers: { Accept: "image/avif,image/webp,image/png,image/jpeg" } }
      });
      if (!fromCache && response.ok) downloaded += 1;
      if (!response.ok) throw new Error(`${reference.file}: HTTP ${response.status}`);

      const blob = await response.blob();
      if (!blob.size || blob.size > MAX_IMAGE_BYTES) {
        throw new Error(`${reference.file}: görsel boş veya 25 MB sınırını aşıyor.`);
      }

      const loaded = await loadReferenceImage(blob);
      return { ...reference, status: "ready", url: loaded.url, image: loaded.image, blob, size: blob.size };
    });

    if (token !== state.referenceLoadToken) {
      results.forEach((result) => {
        if (result.status === "fulfilled") URL.revokeObjectURL(result.value.url);
      });
      return 0;
    }

    if (results.every((result) => result.status === "fulfilled")) {
      pruneReferenceCache(photoUrls, manifestUrl).catch(() => {});
    }
    console.info(`Referans fotoğrafları: ${MAX_REFERENCE_FACES - downloaded} önbellekten, ${downloaded} indirildi.`);
    state.references = results.map((result, index) => result.status === "fulfilled"
      ? result.value
      : ({ ...references[index], status: "error", error: result.reason?.message || "Görsel açılamadı." }));
    const readyReferences = state.references.filter((reference) => reference.status === "ready" && reference.blob);
    const loadedCount = readyReferences.length;
    const failedCount = MAX_REFERENCE_FACES - loadedCount;
    if (loadedCount === MAX_REFERENCE_FACES) {
      try {
        state.referenceSetKey = await createReferenceSetKey(readyReferences);
      } catch (error) {
        console.warn("Referans profil anahtarı oluşturulamadı; bu oturumda profil bellekte tutulacak.", error);
      }
    }
    state.referencesLoading = false;
    state.referenceLoadProgress = null;
    state.profilePreparationProgress = null;
    state.referenceLoadError = failedCount
      ? `${loadedCount}/${MAX_REFERENCE_FACES} görsel yüklendi; ${failedCount} dosyayı manifest ve dosya adıyla karşılaştır.`
      : null;

    renderReferences();
    return loadedCount;
  } catch (error) {
    if (token !== state.referenceLoadToken) return 0;
    state.references = [];
    state.referencesLoading = false;
    state.referenceLoadProgress = null;
    state.profilePreparationProgress = null;
    state.referenceLoadError = error.message || "Yerel referans dosyaları okunamadı.";
    renderReferences();
    showToast(state.referenceLoadError);
    return 0;
  }
}

async function loadUserReferences(files) {
  if (state.isSwapping) return;
  const validation = validateReferenceFiles(files);
  if (!validation.valid) {
    showToast(validation.reason);
    return;
  }

  const token = ++state.referenceLoadToken;
  state.nextVariation = 0;
  clearResult();
  state.identityProfile = null;
  state.referenceSetKey = null;
  state.referenceFaceCropCount = null;
  state.selectedReferenceCount = 0;
  state.referencesLoading = true;
  state.referenceLoadProgress = { completed: 0, total: files.length };
  state.profilePreparationProgress = null;
  state.referenceLoadError = null;
  state.references.forEach((reference) => {
    if (reference.url) URL.revokeObjectURL(reference.url);
  });
  state.references = files.map((file, index) => ({
    file: file.name,
    name: file.name || `Kişisel referans ${index + 1}`,
    status: "loading"
  }));
  renderReferences();

  const results = [];
  for (let index = 0; index < files.length; index += 1) {
    const file = files[index];
    const name = file.name || `Kişisel referans ${index + 1}`;
    try {
      const loaded = await loadReferenceImage(file);
      results.push({
        status: "fulfilled",
        value: {
          file: file.name,
          name,
          status: "ready",
          url: loaded.url,
          image: loaded.image,
          blob: file,
          size: file.size
        }
      });
    } catch (error) {
      results.push({
        status: "rejected",
        reason: error,
        value: {
          file: file.name,
          name,
          status: "error",
          error: error?.message || "Görsel açılamadı."
        }
      });
    }

    if (token !== state.referenceLoadToken) {
      results.forEach((result) => {
        if (result.value?.url) URL.revokeObjectURL(result.value.url);
      });
      return;
    }
    state.references[index] = results[index].value;
    state.referenceLoadProgress.completed = index + 1;
    renderReferences();
    await new Promise((resolve) => window.setTimeout(resolve, 0));
  }

  state.references = results.map((result) => result.value);

  const readyReferences = state.references.filter((reference) => reference.status === "ready");
  if (readyReferences.length === MAX_REFERENCE_FACES) {
    try {
      state.referenceSetKey = await createReferenceSetKey(readyReferences);
    } catch (error) {
      console.warn("Kişisel referans profil anahtarı oluşturulamadı.", error);
    }
  }

  if (token !== state.referenceLoadToken) {
    state.references.forEach((reference) => {
      if (reference.url) URL.revokeObjectURL(reference.url);
    });
    return;
  }

  state.referencesLoading = false;
  const failedCount = MAX_REFERENCE_FACES - readyReferences.length;
  state.referenceLoadError = failedCount
    ? `${readyReferences.length}/${MAX_REFERENCE_FACES} fotoğraf açıldı; başarısız dosyaları yeniden seç.`
    : null;
  renderReferences();
  showToast(`${readyReferences.length}/${MAX_REFERENCE_FACES} kişisel referans yüklendi.`);
}

async function canvasToBlob(canvas, type = "image/png") {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => blob ? resolve(blob) : reject(new Error("Görsel hazırlanamadı.")),
      type,
      type === "image/jpeg" ? 0.92 : undefined
    );
  });
}

async function clearReferenceData() {
  if (state.referencesLoading || state.isSwapping) return;
  const confirmed = await showAppDialog({
    title: "Profil verilerini temizle?",
    message: "Seçili referanslar ve bu tarayıcıdaki kırpılmış profil önbelleği silinir. Kaynak fotoğraflar dosyalarından kaldırılmaz.",
    confirmLabel: "Temizle",
    danger: true
  });
  if (!confirmed) return;

  state.referenceLoadToken += 1;
  state.identityProfile = null;
  state.referenceSetKey = null;
  state.referenceFaceCropCount = null;
  state.selectedReferenceCount = 0;
  state.referencesLoading = false;
  state.referenceLoadProgress = null;
  state.profilePreparationProgress = null;
  state.referenceLoadError = null;
  state.references.forEach((reference) => {
    if (reference.url) URL.revokeObjectURL(reference.url);
  });
  state.references = [];
  clearResult();
  renderReferences();

  const removed = await deleteCachedProfile();
  showToast(removed
    ? "Seçili fotoğraflar ve yerel profil önbelleği temizlendi."
    : "Fotoğraflar kaldırıldı ancak yerel profil önbelleği silinemedi; tekrar deneyin.");
}

const PROFILE_PIPELINE_VERSION = "retake-25-reference-realface-v8"; // v8: pose-free 3D jaw/chin/cheek shape
const FACEFUSION_REFERENCE_WIDTH = 512;
const FACEFUSION_REFERENCE_HEIGHT = 682;

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value));
}

function measureAlignedReference(canvas, landmarks, face, sourceWidth, sourceHeight) {
  const context = canvas.getContext("2d", { willReadFrequently: true });
  const { width, height } = canvas;
  const imageData = context.getImageData(0, 0, width, height);
  const data = imageData.data;
  const leftEye = landmarks[33];
  const rightEye = landmarks[263];
  const nose = landmarks[1];
  const eyeMidX = (leftEye.x + rightEye.x) / 2;
  const eyeDistance = Math.hypot(
    (rightEye.x - leftEye.x) * sourceWidth,
    (rightEye.y - leftEye.y) * sourceHeight
  );
  const noseOffset = Math.abs(nose.x - eyeMidX) * sourceWidth;
  const frontalness = clamp(1 - (noseOffset / Math.max(eyeDistance, 1)) / 0.34, 0.12, 1);
  const faceAreaRatio = face.width * face.height;

  let sumLuma = 0;
  let sumLumaSquared = 0;
  let laplacianSum = 0;
  let laplacianSquared = 0;
  let samples = 0;
  const xMin = Math.floor(width * 0.16);
  const xMax = Math.floor(width * 0.84);
  const yMin = Math.floor(height * 0.16);
  const yMax = Math.floor(height * 0.88);
  const lumaAt = (x, y) => {
    const offset = (y * width + x) * 4;
    return data[offset] * 0.2126 + data[offset + 1] * 0.7152 + data[offset + 2] * 0.0722;
  };

  for (let y = yMin + 1; y < yMax - 1; y += 2) {
    for (let x = xMin + 1; x < xMax - 1; x += 2) {
      const luma = lumaAt(x, y);
      sumLuma += luma;
      sumLumaSquared += luma * luma;
      const laplacian = 4 * luma - lumaAt(x - 1, y) - lumaAt(x + 1, y) -
        lumaAt(x, y - 1) - lumaAt(x, y + 1);
      laplacianSum += laplacian;
      laplacianSquared += laplacian * laplacian;
      samples += 1;
    }
  }

  const meanLuma = samples ? sumLuma / samples : 128;
  const exposure = clamp(1 - Math.abs(meanLuma - 128) / 160, 0.15, 1);
  const laplacianMean = samples ? laplacianSum / samples : 0;
  const laplacianVariance = samples
    ? Math.max(0, laplacianSquared / samples - laplacianMean * laplacianMean)
    : 0;
  const sharpness = clamp(Math.log1p(laplacianVariance) / Math.log1p(700), 0.08, 1);

  // Normalize moderate exposure differences before averaging all reference faces.
  const gain = clamp(126 / Math.max(meanLuma, 1), 0.78, 1.28);
  if (Math.abs(gain - 1) > 0.01) {
    for (let index = 0; index < data.length; index += 4) {
      data[index] = Math.round(clamp(data[index] * gain, 0, 255));
      data[index + 1] = Math.round(clamp(data[index + 1] * gain, 0, 255));
      data[index + 2] = Math.round(clamp(data[index + 2] * gain, 0, 255));
    }
    context.putImageData(imageData, 0, 0);
  }

  const weight = calculateReferenceWeight({ faceAreaRatio, frontalness, sharpness, exposure });
  return { weight, frontalness, sharpness, exposure, faceAreaRatio, imageData };
}

function createAlignedReferenceCanvas(image, landmarks) {
  const leftEye = landmarks[33];
  const rightEye = landmarks[263];
  if (!leftEye || !rightEye) return null;

  const sourceWidth = image.naturalWidth || image.width;
  const sourceHeight = image.naturalHeight || image.height;
  const transform = getSimilarityTransform(
    { x: leftEye.x * sourceWidth, y: leftEye.y * sourceHeight },
    { x: rightEye.x * sourceWidth, y: rightEye.y * sourceHeight },
    { x: 168, y: 238 },
    { x: 344, y: 238 }
  );
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 682;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  if (!context) throw new Error("Yüz profili için hizalama alanı oluşturulamadı.");
  context.fillStyle = "#777777";
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.setTransform(transform.a, transform.b, transform.c, transform.d, transform.e, transform.f);
  context.drawImage(image, 0, 0);
  context.setTransform(1, 0, 0, 1, 0, 0);
  return canvas;
}

async function getReferenceFaceDetector(range = "short") {
  const normalizedRange = range === "full" ? "full" : "short";
  const detectorKey = normalizedRange === "full" ? "referenceDetectorFull" : "referenceDetector";
  const promiseKey = normalizedRange === "full" ? "referenceDetectorFullPromise" : "referenceDetectorPromise";
  if (state[detectorKey]) return state[detectorKey];
  if (!state[promiseKey]) {
    state[promiseKey] = (async () => {
      const vision = state.vision || await FilesetResolver.forVisionTasks(
        "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.2.2/wasm"
      );
      const options = {
        baseOptions: { modelAssetPath: FACE_DETECTOR_MODEL_URLS[normalizedRange], delegate: "GPU" },
        runningMode: "IMAGE",
        minDetectionConfidence: normalizedRange === "full" ? 0.15 : 0.20,
        minSuppressionThreshold: 0.30
      };
      try {
        return await FaceDetector.createFromOptions(vision, options);
      } catch (gpuError) {
        console.info(`Referans ${normalizedRange}-range yüz algılama GPU'da başlatılamadı; CPU deneniyor.`, gpuError);
        options.baseOptions.delegate = "CPU";
        return FaceDetector.createFromOptions(vision, options);
      }
    })();
  }
  try {
    state[detectorKey] = await state[promiseKey];
    return state[detectorKey];
  } catch (error) {
    state[promiseKey] = null;
    throw error;
  }
}

function normalizeFallbackFace(detection, sourceWidth, sourceHeight) {
  const box = detection?.boundingBox;
  const keypoints = detection?.keypoints || [];
  if (!box || keypoints.length < 3 || !Number.isFinite(box.originX) ||
      !Number.isFinite(box.originY) || !Number.isFinite(box.width) ||
      !Number.isFinite(box.height) || box.width <= 0 || box.height <= 0) return null;

  const bounds = {
    x: clamp(box.originX / sourceWidth, 0, 1),
    y: clamp(box.originY / sourceHeight, 0, 1),
    width: clamp(box.width / sourceWidth, 0, 1),
    height: clamp(box.height / sourceHeight, 0, 1)
  };
  bounds.width = Math.min(bounds.width, 1 - bounds.x);
  bounds.height = Math.min(bounds.height, 1 - bounds.y);
  if (bounds.width <= 0 || bounds.height <= 0) return null;

  // BlazeFace returns six normalized points: right eye, left eye, nose,
  // mouth center and two ear tragions. The eye/nose indices mirror the
  // FaceLandmarker indices used by Retake's canonical alignment code.
  const landmarks = new Array(478).fill(null);
  const centerX = bounds.x + bounds.width / 2;
  const centerY = bounds.y + bounds.height / 2;
  landmarks[33] = keypoints[0];
  landmarks[263] = keypoints[1];
  landmarks[1] = keypoints[2];
  landmarks[10] = { x: centerX, y: bounds.y };
  landmarks[152] = { x: centerX, y: bounds.y + bounds.height };
  landmarks[234] = { x: bounds.x, y: centerY };
  landmarks[454] = { x: bounds.x + bounds.width, y: centerY };

  const confidence = Number(detection.categories?.[0]?.score);
  return {
    landmarks,
    bounds,
    confidence: Number.isFinite(confidence) ? confidence : 0
  };
}

function buildReferenceFaceCandidate(reference, detected, sourceWidth, sourceHeight, detectionMethod) {
  const image = reference.image;
  const face = detected.bounds;
  const crop = getFaceCropRect(
    sourceWidth,
    sourceHeight,
    face,
    FACEFUSION_REFERENCE_WIDTH / FACEFUSION_REFERENCE_HEIGHT
  );
  const canvas = document.createElement("canvas");
  canvas.width = FACEFUSION_REFERENCE_WIDTH;
  canvas.height = FACEFUSION_REFERENCE_HEIGHT;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  if (!context) throw new Error("Referans yüzü için görsel alanı oluşturulamadı.");
  context.drawImage(
    image,
    crop.x, crop.y, crop.width, crop.height,
    0, 0, canvas.width, canvas.height
  );

  const alignedCanvas = createAlignedReferenceCanvas(image, detected.landmarks);
  if (!alignedCanvas) throw new Error("Göz noktaları hizalama için kullanılamadı.");
  const quality = measureAlignedReference(
    alignedCanvas,
    detected.landmarks,
    face,
    sourceWidth,
    sourceHeight
  );
  // BlazeFace's six keypoints are a reliable fallback, but less detailed than
  // the 478-point mesh. Keep its contribution conservative in both profiles.
  const weight = detectionMethod.startsWith("FaceDetector")
    ? Math.min(2, quality.weight)
    : quality.weight;

  return {
    canvas,
    alignedCanvas,
    // Only the full mesh carries real forehead/chin/cheek points.
    shapeRatio: detectionMethod === "FaceLandmarker"
      ? measureFaceShapeRatio(detected.landmarks, sourceWidth, sourceHeight)
      : null,
    jaw: detectionMethod === "FaceLandmarker" ? canonicalJaw(detected.landmarks, sourceWidth, sourceHeight) : null,
    shape3d: detectionMethod === "FaceLandmarker" ? shapeSampleFromMesh(detected.landmarks, sourceWidth, sourceHeight) : null,
    jawFrontalness: detectionMethod === "FaceLandmarker" ? meshFrontalness(detected.landmarks, sourceWidth, sourceHeight) : 0,
    pose: detectionMethod === "FaceLandmarker" ? poseDescriptor(detected.landmarks, sourceWidth, sourceHeight) : null,
    profilePixels: quality.imageData.data,
    weight,
    quality,
    detectionMethod,
    detectionConfidence: detected.confidence ?? 1,
    name: reference.name,
    file: reference.file
  };
}

async function createReferenceFaceInput(reference) {
  const image = reference.image;
  const sourceWidth = image.naturalWidth || image.width;
  const sourceHeight = image.naturalHeight || image.height;
  let primaryError = "FaceLandmarker yüz bulamadı.";

  try {
    const detection = state.detector.detect(image);
    const faces = (detection.faceLandmarks || [])
      .map((landmarks) => ({ landmarks, bounds: getLandmarkBounds(landmarks), confidence: 1 }))
      .filter((item) => item.bounds)
      .sort((a, b) =>
        (b.bounds.width * b.bounds.height) - (a.bounds.width * a.bounds.height)
      );

    for (const detected of faces) {
      try {
        return buildReferenceFaceCandidate(
          reference, detected, sourceWidth, sourceHeight, "FaceLandmarker"
        );
      } catch (error) {
        primaryError = error?.message || "FaceLandmarker hizalaması başarısız.";
      }
    }
  } catch (error) {
    primaryError = error?.message || "FaceLandmarker çalıştırılamadı.";
  }

  const fallbackErrors = [];
  for (const range of ["short", "full"]) {
    const detectorName = range === "short" ? "BlazeFace-short" : "BlazeFace-full";
    try {
      const fallbackDetector = await getReferenceFaceDetector(range);
      const detection = fallbackDetector.detect(image);
      const faces = (detection.detections || [])
        .map((item) => normalizeFallbackFace(item, sourceWidth, sourceHeight))
        .filter(Boolean)
        .sort((a, b) =>
          (b.bounds.width * b.bounds.height) - (a.bounds.width * a.bounds.height)
        );

      for (const detected of faces) {
        try {
          return buildReferenceFaceCandidate(
            reference, detected, sourceWidth, sourceHeight, `FaceDetector-${range}`
          );
        } catch (error) {
          fallbackErrors.push(`${detectorName}: ${error?.message || "hizalama başarısız"}`);
        }
      }
      if (faces.length === 0) fallbackErrors.push(`${detectorName}: yüz bulunamadı`);
    } catch (error) {
      fallbackErrors.push(`${detectorName}: ${error?.message || "algılayıcı başlatılamadı"}`);
    }
  }

  throw new Error(
    `FaceLandmarker: ${primaryError}; ${fallbackErrors.join("; ")}`
  );
}

function createAppearanceProfile(candidates) {
  const weightedPixels = weightedAverageRGBA(
    candidates.map((candidate) => ({
      data: candidate.profilePixels,
      weight: candidate.weight
    }))
  );
  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 682;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  if (!context) throw new Error("Kişisel görünüm profili oluşturulamadı.");
  context.putImageData(new ImageData(weightedPixels, canvas.width, canvas.height), 0, 0);
  return {
    canvas,
    weights: candidates.map((candidate) => candidate.weight),
    validCount: candidates.length,
    totalWeight: candidates.reduce((sum, candidate) => sum + candidate.weight, 0)
  };
}

async function buildLocalFaceFusionInputs(exactReference=null, useAngular=false) {
  state.profileIsBuilding = true;
  updateProfileIndicator({
    title: "Yüz profili oluşturuluyor",
    detail: "Referanslar hizalanıyor, kalite ağırlıkları hesaplanıyor ve önbellek hazırlanıyor.",
    progress: 58
  });
  const readyReferences = state.references.filter(
    (reference) => reference.status === "ready" && reference.image && reference.blob
  );
  if (readyReferences.length !== MAX_REFERENCE_FACES) {
    throw new Error(`İşlem için ${MAX_REFERENCE_FACES} yerel referansın tamamı yüklenmiş olmalı.`);
  }
  const face = state.target?.faces?.[state.selectedFaceIndex];
  if (!face) throw new Error("Önce hedef fotoğraftaki değiştirilecek yüzü seç.");

  const crop = getFaceCropRect(
    state.target.image.naturalWidth,
    state.target.image.naturalHeight,
    face
  );

  // Typical crops are sent pixel-for-pixel so the photo around the face is not
  // softened by a resize round trip.
  const targetSize = getTargetRenderSize(crop.width, crop.height);
  const targetCanvas = document.createElement("canvas");
  targetCanvas.width = targetSize.width;
  targetCanvas.height = targetSize.height;
  const targetContext = targetCanvas.getContext("2d", { willReadFrequently: true });
  if (!targetContext) throw new Error("Hedef yüz görseli oluşturulamadı.");
  targetContext.fillStyle = "#10151d";
  targetContext.fillRect(0, 0, targetCanvas.width, targetCanvas.height);
  targetContext.imageSmoothingQuality = "high";
  targetContext.drawImage(
    state.target.image,
    crop.x, crop.y, crop.width, crop.height,
    0, 0, targetCanvas.width, targetCanvas.height
  );

  const profileKey = `${PROFILE_PIPELINE_VERSION}:${state.referenceSetKey || await createReferenceSetKey(readyReferences)}`;
  if (!state.identityProfile || state.identityProfile.key !== profileKey) {
    const cached = await getCachedProfile(profileKey);
    const cachedIsValid = cached &&
      Array.isArray(cached.referenceBlobs) &&
      cached.referenceBlobs.length === MAX_REFERENCE_FACES &&
      cached.validCount === MAX_REFERENCE_FACES &&
      cached.referenceBlobs.every((blob) => blob instanceof Blob && blob.size > 0) &&
      cached.appearanceProfileBlob instanceof Blob &&
      cached.appearanceProfileBlob.size > 0 &&
      Array.isArray(cached.weights) &&
      cached.weights.length === cached.referenceBlobs.length;

    if (cachedIsValid) {
      readyReferences.forEach((reference) => {
        reference.profileStatus = "included";
        reference.profileMethod = "cache";
        reference.profileError = null;
      });
      renderReferences();
      state.identityProfile = {
        key: profileKey,
        token: state.referenceLoadToken,
        referenceBlobs: cached.referenceBlobs,
        weights: cached.weights,
        appearanceProfileBlob: cached.appearanceProfileBlob,
        validCount: cached.validCount,
        totalWeight: cached.totalWeight,
        shapeRatio: Number.isFinite(cached.shapeRatio) ? cached.shapeRatio : null,
        jawContour: Array.isArray(cached.jawContour) ? cached.jawContour : null,
        faceShape3d: cached.faceShape3d?.version === FACE_SHAPE_VERSION ? cached.faceShape3d : null,
        poseDescriptors: Array.isArray(cached.poseDescriptors) ? cached.poseDescriptors : null
      };
      renderReferenceBankCoverage();
      state.profileIsBuilding = false;
      updateProfileIndicator({
        title: "Kişisel yüz profili hazır",
        detail: "Daha önce oluşturulan profil bu cihazın yerel önbelleğinden açıldı.",
        progress: 100,
        status: "ready"
      });
    } else {
      const candidates = [];
      const referenceDiagnostics = [];
      state.profilePreparationProgress = { completed: 0, total: readyReferences.length };
      renderReferences();
      for (let index = 0; index < readyReferences.length; index += 1) {
        const reference = readyReferences[index];
        try {
          const candidate = await createReferenceFaceInput(reference);
          candidates.push(candidate);
          reference.profileStatus = "included";
          reference.profileMethod = candidate.detectionMethod;
          reference.profileError = null;
          referenceDiagnostics.push({
            file: reference.file,
            status: "included",
            method: candidate.detectionMethod,
            weight: candidate.weight,
            confidence: candidate.detectionConfidence
          });
        } catch (error) {
          const reason = error?.message || "Yüz tespiti veya hizalama başarısız.";
          reference.profileStatus = "excluded";
          reference.profileMethod = null;
          reference.profileError = reason;
          referenceDiagnostics.push({
            file: reference.file,
            status: "excluded",
            reason
          });
          console.warn("Referans yüz profili hazırlanamadı:", reference.name, reason);
        }
        state.profilePreparationProgress.completed = index + 1;
        renderReferences();
        await new Promise((resolve) => window.setTimeout(resolve, 0));
      }
      state.profilePreparationProgress = null;
      renderReferences();

      if (candidates.length !== MAX_REFERENCE_FACES) {
        const missing = referenceDiagnostics
          .filter((item) => item.status !== "included")
          .map((item) => `${item.file}: ${item.reason}`)
          .join(" | ");
        throw new Error(
          `25 fotoğrafın tamamı profile alınamadı (${candidates.length}/${MAX_REFERENCE_FACES}). ` +
          "Eksik referanslar: " + missing + ". İşlem 25 fotoğrafın tamamı olmadan durduruldu."
        );
      }

      const appearance = createAppearanceProfile(candidates);
      const [referenceBlobs, appearanceProfileBlob] = await Promise.all([
        Promise.all(candidates.map((candidate) => canvasToBlob(candidate.canvas))),
        canvasToBlob(appearance.canvas)
      ]);
      const profile = {
        referenceBlobs,
        weights: appearance.weights,
        appearanceProfileBlob,
        validCount: appearance.validCount,
        totalWeight: appearance.totalWeight,
        shapeRatio: summarizeReferenceShape(candidates.map((candidate) => ({
          value: candidate.shapeRatio,
          // Near-frontal, sharp references describe the face shape best.
          weight: candidate.quality.frontalness * candidate.weight
        }))),
        // The person's typical jaw/chin contour, from frontal, sharp references:
        // a turned head foreshortens one side of the jaw.
        jawContour: summarizeReferenceJaw(candidates
          .filter((candidate) => candidate.jaw && candidate.jawFrontalness >= 0.6)
          .map((candidate) => ({ points: candidate.jaw, weight: candidate.jawFrontalness * candidate.weight }))),
        // Pose-free 3D jaw/chin/cheek shape: every FaceLandmarker reference
        // counts (3D alignment removes the pose); frontal ones weigh more.
        faceShape3d: summarizeFaceShape3d(candidates
          .filter((candidate) => candidate.shape3d)
          .map((candidate) => ({ sample: candidate.shape3d, weight: candidate.weight * (0.5 + 0.5 * (candidate.jawFrontalness || 0)) }))),
        // Pose/expression signature of each reference, in reference order, to
        // pick the photo whose real face can be warped onto the target.
        poseDescriptors: candidates.map((candidate) => candidate.pose),
        referenceDiagnostics
      };
      state.identityProfile = {
        key: profileKey,
        token: state.referenceLoadToken,
        ...profile
      };
      const persisted = await saveCachedProfile(profileKey, profile);
      state.profileIsBuilding = false;
      updateProfileIndicator({
        title: "Kişisel yüz profili hazır",
        detail: persisted
          ? "Profil bu cihazda güvenli tarayıcı alanına kaydedildi."
          : "Profil bu oturum için hazır; kalıcı önbellek kullanılamadı.",
        progress: 100,
        status: "ready"
      });
      state.referenceFaceCropCount = appearance.validCount;
      state.selectedReferenceCount = appearance.validCount;
      renderReferences();
    }
  }

  const profile = state.identityProfile;
  state.referenceFaceCropCount = profile.validCount;
  state.selectedReferenceCount = profile.validCount;
  const scaleX = targetCanvas.width / crop.width;
  const scaleY = targetCanvas.height / crop.height;
  const faceX = clamp(crop.face.x * scaleX, 0, targetCanvas.width - 1);
  const faceY = clamp(crop.face.y * scaleY, 0, targetCanvas.height - 1);
  const faceBounds = {
    x: faceX,
    y: faceY,
    width: Math.min(crop.face.width * scaleX, targetCanvas.width - faceX),
    height: Math.min(crop.face.height * scaleY, targetCanvas.height - faceY)
  };
  // Lengthen/shorten/widen/narrow the head so the reference person's face
  // proportions sit naturally on it.
  const headFit = estimateHeadFit(profile.shapeRatio, face.shapeRatio);
  // Move the photo's jaw/chin contour towards the reference person's.
  const toCanvas = (point) => ({ x: (point.x - crop.x) * scaleX, y: (point.y - crop.y) * scaleY });
  // Pose-free 3D plan first: jaw, chin and cheeks follow the person in this
  // photo's own pose (turned heads too), the mandible follows the mouth.
  const shapePlan = face.shape3d && profile.faceShape3d
    ? planShapeWarp(mapShapeSample(face.shape3d, toCanvas, scaleX), profile.faceShape3d, {
      bounds: { width: targetCanvas.width, height: targetCanvas.height }
    })
    : null;
  // The 2D contour plan only when no trustworthy 3D fit exists.
  const flatPlan = !shapePlan && face.jaw && profile.jawContour
    ? planJawWarp({
      jaw: face.jaw.jaw.map(toCanvas),
      anchors: face.jaw.anchors.map(toCanvas),
      eyes: face.jaw.eyes.map(toCanvas),
      frontalness: face.jaw.frontalness
    }, profile.jawContour, { strength: 1.0, maxShift: 0.10 })
    : null;
  const jawWarp = shapePlan
    ? (shapePlan.controls.length ? { controls: shapePlan.controls, anchors: shapePlan.anchors, exact: true } : null)
    : flatPlan;
  const shapeSummary = shapePlan ? describeShapePlan(shapePlan) : (flatPlan ? describeShapePlan({ method: "2d" }) : "");
  // Always prepare pose-matched real-reference crops for the lower-face-only
  // candidate. This does NOT activate the full-face transplant switch.
  // If the mesh/pose is unreliable, the FaceFusion identity path continues.
  const realFace = await prepareRealFace(face, profile, readyReferences, toCanvas, exactReference, useAngular);
  // The face's mesh in crop pixels: the engine finds the beard and cheeks
  // with it to give the person's own facial-hair tone.
  const targetLandmarks = face.mesh
    ? meshToPixels(face.mesh, state.target.image.naturalWidth, state.target.image.naturalHeight, toCanvas)
    : null;

  return {
    targetCanvas,
    referenceBlobs: profile.referenceBlobs,
    exactReferenceIndex: exactReference ? readyReferences.indexOf(exactReference) : -1,
    referenceWeights: profile.weights,
    appearanceProfileBlob: profile.appearanceProfileBlob,
    // Only scalar pose distances leave the device: each reference's mesh
    // signature stays in the local profile; the server can try a smaller
    // pose-matched identity pool as well as the full 25-photo mean.
    poseDistances: Array.isArray(profile.poseDescriptors) && face.pose
      ? profile.poseDescriptors.map((descriptor) => {
          const distance = descriptorDistance(descriptor, face.pose);
          return Number.isFinite(distance) ? Math.round(distance * 10000) / 10000 : null;
        })
      : null,
    profileCount: profile.validCount,
    totalProfileWeight: profile.totalWeight,
    faceBounds,
    targetSize: { width: targetCanvas.width, height: targetCanvas.height },
    headFit,
    jawWarp,
    shapeSummary,
    realFace,
    targetLandmarks,
    crop
  };
}

// Full-face paste remains opt-in. Retake v18 tries *only* a conservative
// beard/chin/moustache reference candidate automatically in Ultra mode.
const REAL_FACE_STORAGE_KEY = "retake-real-face-v2";

function isRealFaceEnabled() {
  return elements.realFaceToggle ? elements.realFaceToggle.checked : false;
}

function restoreRealFacePreference() {
  if (!elements.realFaceToggle) return;
  try {
    elements.realFaceToggle.checked = window.localStorage.getItem(REAL_FACE_STORAGE_KEY) === "on";
  } catch { /* storage unavailable: keep the default (off) */ }
  elements.realFaceToggle.addEventListener("change", () => {
    try {
      window.localStorage.setItem(REAL_FACE_STORAGE_KEY, elements.realFaceToggle.checked ? "on" : "off");
    } catch { /* ignore */ }
  });
}

// NVIDIA visual jury (via Hafize): opt-in, off by default, and still confirmed
// per job in the consent dialog because face crops leave this computer.
const NVIDIA_JUDGE_STORAGE_KEY = "retake-nvidia-judge-v1";

function isNvidiaJudgeEnabled() {
  return Boolean(
    state.faceFusionStatus?.nvidiaJudge && elements.nvidiaJudgeToggle &&
    !elements.nvidiaJudgeToggle.disabled && elements.nvidiaJudgeToggle.checked
  );
}

function restoreNvidiaJudgePreference() {
  if (!elements.nvidiaJudgeToggle) return;
  try {
    elements.nvidiaJudgeToggle.checked = window.localStorage.getItem(NVIDIA_JUDGE_STORAGE_KEY) === "on";
  } catch { /* storage unavailable: keep the default (off) */ }
  elements.nvidiaJudgeToggle.addEventListener("change", () => {
    try {
      window.localStorage.setItem(NVIDIA_JUDGE_STORAGE_KEY, elements.nvidiaJudgeToggle.checked ? "on" : "off");
    } catch { /* ignore */ }
  });
}

// Quality depth (engine v23+): the person may trade waiting time for more
// measured candidates. Remembered on this device; "deep" by default.
function qualityDepthInputs() {
  return elements.qualityDepthRow ? [...elements.qualityDepthRow.querySelectorAll('input[name="qualityDepth"]')] : [];
}

function supportsQualityDepth() {
  return Boolean(state.faceFusionStatus?.configured && state.faceFusionStatus.qualityDepths);
}

function selectedQualityDepth() {
  return requestedDepth("max", { supported: supportsQualityDepth() });
}

function updateAdaptiveProfileRow(depth = normalizeDepth(qualityDepthInputs().find((input) => input.checked)?.value)) {
  if (!elements.adaptiveProfileRow) return;
  const allowed = adaptiveProfileAllowed({supported: supportsQualityDepth() && state.faceFusionStatus?.adaptiveProfile === true,
    remote: state.engine.remote === true, depth});
  elements.adaptiveProfileRow.hidden = !allowed;
  if (elements.adaptiveProfileToggle) elements.adaptiveProfileToggle.disabled = state.isSwapping || !allowed;
}

function updateQualityDepthNote() {
  if (!elements.qualityDepthNote) return;
  const depth = normalizeDepth(qualityDepthInputs().find((input) => input.checked)?.value);
  updateAdaptiveProfileRow(depth);
  elements.qualityDepthNote.textContent = `${depthLabel(depth)}: ${QUALITY_DEPTHS[depth].detail}. ` +
    (depth === "standard" ? "" : "Bu süre boyunca sayfayı açık tut; ekran kilitlenmesin diye uyku engellenir.");
}

function updateQualityDepthAvailability() {
  if (!elements.qualityDepthRow) return;
  const supported = supportsQualityDepth();
  elements.qualityDepthRow.hidden = !supported;
  updateBenchmarkCaseRow();
  for (const depth of Object.keys(QUALITY_DEPTHS)) {
    const label = document.getElementById(`qualityDepth${depth[0].toUpperCase()}${depth.slice(1)}Time`);
    if (!label) continue;
    const [low, high] = depthMinutes(depth, state.faceFusionStatus?.ultraDepths);
    label.textContent = `≈${low}–${high} dk` + (depth === DEFAULT_QUALITY_DEPTH ? " · önerilen" : "");
  }
  updateQualityDepthNote();
}

function updateBenchmarkCaseRow() {
  const row = document.getElementById("benchmarkCaseRow");
  const select = document.getElementById("benchmarkCaseSelect");
  if (!row || !select) return;
  const supported = Boolean(state.faceFusionStatus?.configured && state.faceFusionStatus.benchmarkCatalog);
  row.hidden = !supported;
  const current = select.value;
  const captured = state.faceFusionStatus?.benchmarkCases || [];
  const redraws = state.faceFusionStatus?.benchmarkRedrawCases || [];
  select.replaceChildren(new Option("Kaydetme", ""), ...benchmarkOptions(captured, redraws).map(o => new Option(o.label, o.value)));
  select.value = supported ? (benchmarkCase(current) || "") : "";
}

function restoreQualityDepthPreference() {
  const saved = "max";
  try { window.localStorage.setItem(QUALITY_DEPTH_STORAGE_KEY, saved); } catch { /* optional storage */ }
  for (const input of qualityDepthInputs()) {
    input.checked = input.value === saved;
    input.addEventListener("change", () => {
      if (!input.checked) return;
      updateSwapAvailability();
      try {
        window.localStorage.setItem(QUALITY_DEPTH_STORAGE_KEY, normalizeDepth(input.value));
      } catch { /* ignore */ }
      updateQualityDepthNote();
    });
  }
  updateQualityDepthNote();
}

// Long jobs: keep the screen awake (the page must stay open to collect the
// result) and warn before closing the tab. Both are best-effort.
const longJob = { wakeLock: null, active: false };

async function acquireWakeLock() {
  if (!longJob.active || longJob.wakeLock || document.visibilityState !== "visible") return;
  try {
    longJob.wakeLock = await navigator.wakeLock?.request("screen") ?? null;
    longJob.wakeLock?.addEventListener?.("release", () => { longJob.wakeLock = null; });
  } catch { longJob.wakeLock = null; }
}

function warnBeforeLeaving(event) {
  event.preventDefault();
  event.returnValue = "";
}

function startLongJob() {
  longJob.active = true;
  window.addEventListener("beforeunload", warnBeforeLeaving);
  acquireWakeLock();
}

function endLongJob() {
  longJob.active = false;
  window.removeEventListener("beforeunload", warnBeforeLeaving);
  const lock = longJob.wakeLock;
  longJob.wakeLock = null;
  lock?.release?.().catch?.(() => {});
}

document.addEventListener("visibilitychange", () => { if (longJob.active) acquireWakeLock(); });

// Real-photo face: the person's own reference photos closest in pose and
// expression (up to three primary plus three independently verified 360 views),
// with their 478-point meshes and the target's. The
// engine warps each onto the target face and keeps the one that fits best, so
// real skin, nose and lips replace the generated ones. Returns null when no
// reference is close enough; the AI swap alone is then used.
async function prepareRealFace(face, profile, readyReferences, toCanvas, exactReference=null, useAngular=false) {
  if (!face.mesh || !face.pose || !Array.isArray(profile.poseDescriptors)) return null;
  const candidates = [];
  for (const index of rankRealReferences(profile.poseDescriptors, profile.weights, face.pose, undefined, readyReferences.length)) {
    if(readyReferences[index]===exactReference)continue;
    if(candidates.length>=3)break;
    try {
      const candidate = await cropRealReference(readyReferences[index]);
      if (candidate) candidates.push(candidate);
    } catch (error) {
      console.info("Gerçek fotoğraf adayı hazırlanamadı:", readyReferences[index]?.name, error);
    }
  }
  if (useAngular && !exactReference) {
    // Keep the primary hypotheses and add several pose-diverse 360 views. The
    // local worker checks every supplemental source against the original bank.
    try {
      const additional = await bestAngularFaces(face, 3);
      candidates.unshift(...additional);
    } catch { /* Optional local bank never blocks the original engine. */ }
  }
  if (!candidates.length) return null;
  return {
    candidates,
    targetLandmarks: meshToPixels(face.mesh, state.target.image.naturalWidth, state.target.image.naturalHeight, toCanvas)
  };
}

async function bestAngularFaces(face, limit=3) {
  const ranked=[];
  let anchorSlot=null, anchorDistance=Infinity;
  async function evaluate(records) {
  for (const record of records) {
    const blob=record.blob;
    if (!(blob instanceof Blob) || !validateImageFile(blob).valid) continue;
    // Conservative protection against copying the target itself.
    if (blob.size===state.target?.file?.size) continue;
    let loaded;
    try {
      loaded=await loadReferenceImage(blob);
      const image=loaded.image,w=image.naturalWidth,h=image.naturalHeight;
      const meshes=state.detector.detect(image).faceLandmarks || [];
      if (meshes.length!==1 || meshes[0].length<478) continue;
      const mesh=meshes[0],distance=descriptorDistance(poseDescriptor(mesh,w,h),face.pose);
      if (!Number.isFinite(distance)) continue;
      const bounds=getLandmarkBounds(mesh);
      if (!bounds || Math.min(bounds.width*w,bounds.height*h)<100) continue;
      // A nearby but ineligible primary view can still guide the supplemental search.
      if(distance<anchorDistance){anchorDistance=distance;anchorSlot=record.id;}
      if(distance>MAX_POSE_DISTANCE)continue;
      const candidate=await cropRealReference({image,name:"Ek açı"},mesh);
      if(candidate)ranked.push({...candidate,angular:true,angularDistance:distance,angularSlot:record.id,angularFile:record.file||""});
    } catch { /* skip a failed profile, continue with the original 25 */ }
    finally { if(loaded?.url)URL.revokeObjectURL(loaded.url); }
  }
  }
  await evaluate(visibleFaceSlots(await readHeadBank()));
  if(anchorSlot){try{await evaluate(await readDenseCandidates(anchorSlot,globalThis.fetch,{faceOnly:true,limit:8}));}catch{/* optional catalog */}}
  ranked.sort((a,b)=>a.angularDistance-b.angularDistance||a.angularSlot.localeCompare(b.angularSlot)||a.angularFile.localeCompare(b.angularFile));
  const selected=[],perSlot=new Map();
  for(const candidate of ranked){
    if(selected.length>=Math.max(0,Math.min(3,Math.floor(limit)||0)))break;
    const count=perSlot.get(candidate.angularSlot)||0;
    if(count>=2)continue;
    selected.push(candidate);perSlot.set(candidate.angularSlot,count+1);
  }
  return selected;
}

// The reference photo cropped around its face (at most 1024 px) with its
// 478-point mesh in the crop's pixels.
async function cropRealReference(reference, suppliedMesh=null) {
  const image = reference?.image;
  if (!image) return null;
  const width = image.naturalWidth || image.width;
  const height = image.naturalHeight || image.height;
  const landmarks = suppliedMesh || (state.detector.detect(image).faceLandmarks || [])
    .map((mesh) => ({ mesh, bounds: getLandmarkBounds(mesh) }))
    .filter((item) => item.bounds)
    .sort((a, b) => (b.bounds.width * b.bounds.height) - (a.bounds.width * a.bounds.height))[0]?.mesh;
  if (!landmarks || landmarks.length < 478) return null;
  const area = referenceCrop(landmarks, width, height);
  const canvas = document.createElement("canvas");
  canvas.width = area.outWidth;
  canvas.height = area.outHeight;
  const context = canvas.getContext("2d");
  if (!context) return null;
  context.imageSmoothingQuality = "high";
  context.drawImage(image, area.x, area.y, area.width, area.height, 0, 0, canvas.width, canvas.height);
  return {
    blob: await canvasToBlob(canvas),
    name: reference.name,
    landmarks: meshToPixels(landmarks, width, height,
      (point) => ({ x: (point.x - area.x) * area.scale, y: (point.y - area.y) * area.scale }))
  };
}

async function applyGeneratedFacePatch(generatedTargetImage, crop, preblended = false, binaryTransport = false, renderSize = crop) {
  if (!state.target?.image) throw new Error("Hedef fotoğraf bellekte bulunamadı.");
  const sourceImage = state.target.image;
  const imageWidth = sourceImage.naturalWidth;
  const imageHeight = sourceImage.naturalHeight;
  const cropCanvas = document.createElement("canvas");
  cropCanvas.width = crop.width;
  cropCanvas.height = crop.height;
  const cropContext = cropCanvas.getContext("2d", { willReadFrequently: true });
  cropContext.drawImage(sourceImage, crop.x, crop.y, crop.width, crop.height, 0, 0, crop.width, crop.height);
  const sourceCrop = cropContext.getImageData(0, 0, crop.width, crop.height);

  const generatedCanvas = document.createElement("canvas");
  generatedCanvas.width = crop.width;
  generatedCanvas.height = crop.height;
  const generatedContext = generatedCanvas.getContext("2d", { willReadFrequently: true });
  const outputWidth = generatedTargetImage.naturalWidth || generatedTargetImage.width;
  const outputHeight = generatedTargetImage.naturalHeight || generatedTargetImage.height;
  if (binaryTransport && (outputWidth !== renderSize.width || outputHeight !== renderSize.height)) {
    throw new Error("Yerel motor kayıpsız çıktı boyutunu koruyamadı.");
  }
  // Binary extent must be decoded at native render size before scaling. A
  // scaled transparent bitmap would reintroduce fractional-alpha artifacts.
  if (binaryTransport) {
    generatedCanvas.width = outputWidth;
    generatedCanvas.height = outputHeight;
  }
  generatedContext.drawImage(
    generatedTargetImage,
    0, 0, outputWidth, outputHeight,
    0, 0, generatedCanvas.width, generatedCanvas.height
  );
  let generatedCrop = generatedContext.getImageData(0, 0, generatedCanvas.width, generatedCanvas.height);
  if (preblended && !binaryTransport) {
    throw new Error("Eski yerel motor yumuşak alfa taşıyor. Kontur hatasını önlemek için Retake motorunu güncelleyip yeniden başlat.");
  }
  if (binaryTransport && (outputWidth !== crop.width || outputHeight !== crop.height)) {
    // Resample opaque preblended RGB independently from its binary extent.
    // Use nearest-neighbor extent; never read resampled low-alpha RGB.
    const nativeRGBA = generatedCrop.data;
    binaryExtentFromRGBA(nativeRGBA, outputWidth, outputHeight);
    const maskCanvas = document.createElement("canvas");
    maskCanvas.width = outputWidth;
    maskCanvas.height = outputHeight;
    const maskContext = maskCanvas.getContext("2d", { willReadFrequently: true });
    const opaque = new Uint8ClampedArray(nativeRGBA);
    const extent = new Uint8ClampedArray(nativeRGBA.length);
    const targetNative = document.createElement("canvas");
    targetNative.width = outputWidth;
    targetNative.height = outputHeight;
    const nativeContext = targetNative.getContext("2d", { willReadFrequently: true });
    nativeContext.drawImage(cropCanvas, 0, 0, outputWidth, outputHeight);
    const nativeSource = nativeContext.getImageData(0, 0, outputWidth, outputHeight).data;
    for (let i = 0; i < nativeRGBA.length; i += 4) {
      const a = nativeRGBA[i + 3];
      if (a === 0) opaque.set(nativeSource.subarray(i, i + 3), i);
      opaque[i + 3] = 255;
      extent.set([a, a, a, 255], i);
    }
    generatedContext.putImageData(new ImageData(opaque, outputWidth, outputHeight), 0, 0);
    maskContext.putImageData(new ImageData(extent, outputWidth, outputHeight), 0, 0);
    const scaled = document.createElement("canvas");
    scaled.width = crop.width;
    scaled.height = crop.height;
    const scaledContext = scaled.getContext("2d", { willReadFrequently: true });
    scaledContext.imageSmoothingQuality = "high";
    scaledContext.drawImage(generatedCanvas, 0, 0, crop.width, crop.height);
    generatedCrop = scaledContext.getImageData(0, 0, crop.width, crop.height);
    scaledContext.imageSmoothingEnabled = false;
    scaledContext.drawImage(maskCanvas, 0, 0, crop.width, crop.height);
    const maskPixels = scaledContext.getImageData(0, 0, crop.width, crop.height).data;
    for (let i = 0; i < generatedCrop.data.length; i += 4) generatedCrop.data[i + 3] = maskPixels[i];
  }
  const parserAlphaMask = binaryTransport
    ? binaryExtentFromRGBA(generatedCrop.data, crop.width, crop.height)
    : alphaMaskFromRGBA(generatedCrop.data, crop.width, crop.height);
  const hasTransparentPixels = parserAlphaMask.some((alpha) => alpha < 0.999);
  // New local FaceFusion server embeds its parser/occlusion-derived change matte
  // in PNG alpha. Retain the ellipse only as a backward-compatible fallback.
  if (binaryTransport && !preblended) {
    throw new Error("Yerel motorun kayıpsız alfa maskesi geçersiz; bozuk görüntü gösterilmedi.");
  }
  const alphaMask = binaryTransport || hasTransparentPixels
    ? parserAlphaMask
    : createFaceAlphaMask(crop.width, crop.height, crop.face);
  // Native resolution (v27): a face crop larger than the engine's limit was
  // scaled up again here, which softens it next to the original skin. Undo
  // the interpolation blur and restore the photo's own grain level, inside
  // the matte only (outside pixels stay byte-identical).
  let nativeFinish = null;
  const upscale = Math.max(crop.width / outputWidth, crop.height / outputHeight);
  if (binaryTransport && preblended && upscale >= MIN_UPSCALE) {
    nativeFinish = finishUpscaledFace(
      sourceCrop.data, generatedCrop.data, alphaMask, crop.width, crop.height, upscale,
      (Math.imul(crop.width, 73856093) ^ Math.imul(crop.height, 19349663)) >>> 0
    );
  }
  // A local engine may deliver final, already-masked RGB + an edit-extent
  // alpha. Never blend that image a second time: alpha squared erases identity
  // characteristics along facial transitions.
  const blended = preblended && (binaryTransport || hasTransparentPixels)
    ? compositePreblendedRGBA(sourceCrop.data, generatedCrop.data, alphaMask, crop.width, crop.height)
    : compositeMaskedRGBA(sourceCrop.data, generatedCrop.data, alphaMask, crop.width, crop.height);

  const fullCanvas = document.createElement("canvas");
  fullCanvas.width = imageWidth;
  fullCanvas.height = imageHeight;
  const fullContext = fullCanvas.getContext("2d", { willReadFrequently: true });
  fullContext.drawImage(sourceImage, 0, 0, imageWidth, imageHeight);
  const original = fullContext.getImageData(0, 0, imageWidth, imageHeight);
  const output = new ImageData(new Uint8ClampedArray(original.data), imageWidth, imageHeight);
  const fullMask = new Float32Array(imageWidth * imageHeight);

  for (let y = 0; y < crop.height; y += 1) {
    const sourceOffset = y * crop.width * 4;
    const outputOffset = ((crop.y + y) * imageWidth + crop.x) * 4;
    output.data.set(blended.subarray(sourceOffset, sourceOffset + crop.width * 4), outputOffset);
    fullMask.set(
      alphaMask.subarray(y * crop.width, (y + 1) * crop.width),
      (crop.y + y) * imageWidth + crop.x
    );
  }

  const integrity = inspectOutsideMaskIntegrity(original.data, output.data, fullMask, imageWidth, imageHeight);
  if (!integrity.ok) {
    throw new Error("Güvenlik kontrolü başarısız: yüz maskesi dışında " + integrity.changedPixels + " piksel değişti.");
  }

  // Measure the actual delivered crop at native resolution, after all scaling
  // and masks. A high embedding score alone never proves an edit occurred.
  const faceEdit=measureFaceEdit(sourceCrop.data,blended,crop.width,crop.height,crop.face);
  if(!faceEdit.meaningful)throw new Error('Son görüntüde yüz içi değişim yetersiz; düzenlenmemiş fotoğraf başarılı sonuç olarak gösterilmedi.');
  fullContext.putImageData(output, 0, 0);
  // Re-detect the actual delivered face locally. A landmark failure is not
  // fabricated as unchanged geometry and never discards a valid engine result.
  let geometry = null;
  const selectedFace = state.target?.faces?.[state.selectedFaceIndex];
  const sourceGeometry = portraitGeometry(selectedFace?.mesh,imageWidth,imageHeight);
  if (sourceGeometry) {
    geometry = {source:sourceGeometry,delivered:null};
    try {
      const detected = refineFaceInRegion(fullCanvas,selectedFace,imageWidth,imageHeight);
      geometry.delivered = portraitGeometry(detected?.mesh,imageWidth,imageHeight);
    } catch (error) { console.info("Son geometri ölçümü kullanılamadı.",error); }
  }
  const inputQuality = sourcePortraitQuality(sourceCrop.data,crop.width,crop.height,crop.face);
  const blob = await canvasToBlob(fullCanvas);
  const decoded = await loadImage(blob);
  try {
    if (decoded.image.naturalWidth !== imageWidth || decoded.image.naturalHeight !== imageHeight) throw new Error("Son PNG boyutları doğrulanamadı.");
    // Verify decoded PNG against the actual canvas, in bounded strips.
    const strip = document.createElement("canvas");
    strip.width = imageWidth;
    strip.height = Math.min(128,imageHeight);
    const ctx = strip.getContext("2d",{willReadFrequently:true});
    for(let y=0;y<imageHeight;y+=strip.height){
      const h=Math.min(strip.height,imageHeight-y);
      ctx.clearRect(0,0,strip.width,strip.height);
      ctx.drawImage(decoded.image,0,y,imageWidth,h,0,0,imageWidth,h);
      const actual=ctx.getImageData(0,0,imageWidth,h).data;
      const expected=fullContext.getImageData(0,y,imageWidth,h).data;
      if(!sameVisiblePixels(expected,actual)) throw new Error("Son PNG piksel doğrulaması başarısız.");
    }
  } finally { URL.revokeObjectURL(decoded.url); }
  return {blob, faceEdit, nativeFinish, portraitGeometry:geometry, sourcePortraitQuality:inputQuality, pngVerified:true};
}

const stones = { hero: null, wait: null, timer: null };
// Share of the hero (from the top) the sculpture is centred in on desktop,
// and the clearance kept under the sticky top bar.
const HERO_SCULPTURE_AREA = 0.6;
const HERO_SCULPTURE_TOP = 40;

function initializeStones() {
  const wide = window.matchMedia("(min-width: 851px)");
  stones.hero = mountSculpture($("#heroSculpture"), {
    scale: 1,
    // Desktop: full-width sculpture above the headline, like the Forma page.
    // Placement depends only on the hero box (not on where the text happens
    // to be once fonts load), so it is identical in both themes and on reload.
    place: (width, height, aspect) => wide.matches
      ? placeWideSculpture(width, height, aspect, height * HERO_SCULPTURE_AREA, HERO_SCULPTURE_TOP)
      : null
  });
}

// While the local engine works, the stone moves into the result panel so the
// wait is something to play with rather than a frozen screen.
function setWaitProgress(step, total, text) {
  elements.waitProgress.style.width = Math.round(100 * step / Math.max(total, 1)) + "%";
  elements.waitStep.textContent = text;
}

function showWaitStage(title) {
  elements.waitTitle.textContent = title;
  elements.waitTimer.textContent = "00:00";
  setWaitProgress(0, 1, "Yüz profili hazırlanıyor…");
  elements.waitStage.hidden = false;
  elements.outputStage.classList.add("is-waiting");
  if (!stones.wait) {
    stones.wait = mountSculpture($("#waitSculpture"), {
      scale: 0.96,
      autopilot: true,
      options: { ambientIntensity: 1.2, intro: true }
    });
  } else {
    stones.wait.refreshTheme();
    stones.wait.setAutopilot(true);
  }
  const startedAt = Date.now();
  window.clearInterval(stones.timer);
  stones.timer = window.setInterval(() => {
    elements.waitTimer.textContent = formatElapsed((Date.now() - startedAt) / 1000);
  }, 500);
}

function hideWaitStage() {
  window.clearInterval(stones.timer);
  stones.timer = null;
  elements.waitStage.hidden = true;
  if (elements.earlyFinishButton) {
    elements.earlyFinishButton.hidden = true;
    elements.earlyFinishButton.onclick = null;
  }
  if (elements.cancelJobButton) {
    elements.cancelJobButton.hidden = true;
    elements.cancelJobButton.onclick = null;
    elements.cancelJobButton.disabled = false;
  }
  elements.outputStage.classList.remove("is-waiting");
  stones.wait?.setAutopilot(false);
}

// Long jobs are not tied to a single HTTP connection. Keep the original
// engine and pairing context, even if settings change while a job runs.
async function waitForEngineJob(jobId, total, readEngine = engineFetch, kind = "swap") {
  // R142: remember only the job id while waiting, so a refresh can find it again.
  rememberPendingJob(jobId, kind);
  try {
    await pollEngineJob(jobId, total, readEngine);
  } finally {
    forgetPendingJob(jobId);
  }
}

function rememberPendingJob(jobId, kind) {
  state.activeJobId = jobId;
  const record = pendingJobRecord(jobId, kind, Date.now());
  try { if (record) sessionStorage.setItem(PENDING_JOB_KEY, record); } catch {}
}

function forgetPendingJob(jobId) {
  if (state.activeJobId === jobId) state.activeJobId = null;
  try {
    const saved = parsePendingJob(sessionStorage.getItem(PENDING_JOB_KEY), Date.now());
    if (!saved || saved.jobId === jobId) sessionStorage.removeItem(PENDING_JOB_KEY);
  } catch {}
}

// R142: after a refresh, a job started by this tab may still hold the GPU.
// Its result cannot be put back into this page (the photo is gone), so the
// page says so and offers to stop it; it never restarts or re-sends anything.
async function checkOrphanJob() {
  let saved = null;
  try { saved = parsePendingJob(sessionStorage.getItem(PENDING_JOB_KEY), Date.now()); } catch {}
  if (!saved) {
    try { sessionStorage.removeItem(PENDING_JOB_KEY); } catch {}
    return;
  }
  if (!state.faceFusionStatus?.configured || state.activeJobId || !elements.orphanJobNote) return;
  let view = "unknown";
  try {
    const response = await engineFetch("/api/jobs/" + encodeURIComponent(saved.jobId), { headers: { Accept: "application/json" } });
    view = orphanJobState(response.status, await response.json().catch(() => null));
  } catch {
    return;
  }
  if (view === "unknown") return;
  if (view !== "running") {
    try { sessionStorage.removeItem(PENDING_JOB_KEY); } catch {}
    if (view === "finished" && savedResume()?.jobId !== saved.jobId) showToast("Sayfa yenilenmeden önce başlatılan iş motorda bitti; sonucu bu sayfaya alınamadı. Aynı fotoğrafla yeniden başlatabilirsin.");
    return;
  }
  elements.orphanJobText.textContent = "Sayfa yenilenmeden önce başlatılan bir iş motorda hâlâ sürüyor ve GPU'yu meşgul ediyor. Sonucu bu sayfaya alınamaz; yeni iş için durdurabilirsin.";
  elements.orphanJobNote.hidden = false;
  elements.orphanJobCancel.hidden = false;
  elements.orphanJobCancel.disabled = false;
  elements.orphanJobCancel.onclick = async () => {
    elements.orphanJobCancel.disabled = true;
    try {
      const response = await engineFetch("/api/jobs/" + encodeURIComponent(saved.jobId) + "/cancel", { method: "POST" });
      if (response.status !== 202 && response.status !== 409) throw new Error("not accepted");
      try { sessionStorage.removeItem(PENDING_JOB_KEY); } catch {}
      if (response.status === 202) forgetResume(saved.jobId);
      elements.orphanJobText.textContent = response.status === 202
        ? "Durdurma istendi; iş bir sonraki güvenli noktada sonuçsuz durur. Çalışan GPU adımı önce biter."
        : "İş zaten bitmiş; motor yeni iş alabilir.";
      elements.orphanJobCancel.hidden = true;
    } catch {
      elements.orphanJobCancel.disabled = false;
      showToast("Motor durdurma isteğini almadı; birazdan yeniden dene.");
    }
  };
}

// ---- R152: put an Ultra result back after a page refresh ------------------
let resumeBusy = false;
let resumeAgain = false;

async function photoFingerprint(target) {
  if (!globalThis.crypto?.subtle || !target?.file?.arrayBuffer || !target.image) return null;
  try {
    const digest = await globalThis.crypto.subtle.digest("SHA-256", await target.file.arrayBuffer());
    const sha256 = Array.from(new Uint8Array(digest), (value) => value.toString(16).padStart(2, "0")).join("");
    return { sha256, width: target.image.naturalWidth, height: target.image.naturalHeight };
  } catch {
    return null;
  }
}

async function rememberResume(jobId, crop, render, target, faceIndex) {
  const photo = await photoFingerprint(target);
  const record = photo ? resumeRecord({ jobId, crop, render, photo, faceIndex, startedAt: Date.now() }) : null;
  try { if (record) sessionStorage.setItem(RESUME_KEY, record); } catch { return null; }
  return record ? jobId : null;
}

function savedResume() {
  try { return parseResume(sessionStorage.getItem(RESUME_KEY), Date.now()); } catch { return null; }
}

function forgetResume(jobId) {
  if (!jobId) return;
  try {
    const saved = savedResume();
    if (!saved || saved.jobId === jobId) sessionStorage.removeItem(RESUME_KEY);
  } catch {}
}

function showResumeNote(text, { cancellable = null } = {}) {
  if (!elements.orphanJobNote) return;
  if (!text) {
    elements.orphanJobNote.hidden = true;
    return;
  }
  elements.orphanJobText.textContent = text;
  elements.orphanJobNote.hidden = false;
  if (cancellable === false) elements.orphanJobCancel.hidden = true;
}

// Called after the engine check on load and after every photo pick. It never
// starts or re-sends a job: it only reads the stored job and, for the same
// photo, downloads the finished result and composes it as the normal path does.
async function checkResumeJob() {
  const saved = savedResume();
  if (!saved) {
    try { sessionStorage.removeItem(RESUME_KEY); } catch {}
    return;
  }
  if (resumeBusy) {
    resumeAgain = true;
    return;
  }
  if (state.isSwapping || state.activeJobId || !state.faceFusionStatus?.configured) return;
  resumeBusy = true;
  try {
    let view = await readResumeJob(saved.jobId);
    if (view === "gone" || view === "failed") {
      forgetResume(saved.jobId);
      if (view === "failed") showResumeNote("");
      return;
    }
    if (view === "unknown") return;
    const target = state.target;
    const matched = Boolean(target) && photoMatches(saved, await photoFingerprint(target));
    if (state.target !== target) return;
    showResumeNote(resumeNotice(view, matched), { cancellable: view === "running" ? null : false });
    if (!matched) return;
    // Like the normal wait, a long job is followed to its actual outcome.
    while (view === "running") {
      await new Promise((resolve) => window.setTimeout(resolve, 5000));
      if (state.target !== target || savedResume()?.jobId !== saved.jobId) return;
      view = await readResumeJob(saved.jobId);
    }
    if (view !== "done") {
      if (view === "gone" || view === "failed") {
        forgetResume(saved.jobId);
        showResumeNote(view === "failed" ? "Sayfa yenilenmeden önceki iş motorda tamamlanamadı; aynı fotoğrafla yeniden başlatabilirsin." : "");
      }
      return;
    }
    if (state.target !== target || state.isSwapping) return;
    showResumeNote(resumeNotice("done", true), { cancellable: false });
    await recoverResumedResult(saved, target);
  } finally {
    resumeBusy = false;
    // A photo picked while this ran is checked once it has finished.
    if (resumeAgain) {
      resumeAgain = false;
      window.setTimeout(checkResumeJob, 0);
    }
  }
}

async function readResumeJob(jobId) {
  try {
    const response = await engineFetch("/api/jobs/" + encodeURIComponent(jobId), { headers: { Accept: "application/json" } });
    return resumeJobState(response.status, await response.json().catch(() => null));
  } catch {
    return "unknown";
  }
}

async function recoverResumedResult(saved, target) {
  state.isSwapping = true;
  updateSwapAvailability();
  let generated = null;
  try {
    const downloaded = await readJobWithRetry(
      (signal) => engineFetch("/api/jobs/" + encodeURIComponent(saved.jobId) + "/result", { signal }),
      readJobResult, { timeoutMs: 120_000, reconnectMs: 60_000 });
    const headers = downloaded.response.headers;
    if (!resumableResult((name) => headers.get(name))) {
      throw new Error("Bu sonuç türü sayfaya geri getirilemiyor");
    }
    if (state.target !== target) return;
    if (saved.faceIndex < target.faces.length && state.selectedFaceIndex !== saved.faceIndex) {
      state.selectedFaceIndex = saved.faceIndex;
      renderFaceChips();
      drawTargetPreview();
    }
    generated = await loadImage(downloaded.blob);
    const delivered = await applyGeneratedFacePatch(generated.image, saved.crop,
      headers.get("X-Retake-Compositing") === "preblended", true, saved.render);
    if (state.target !== target) return;
    const scores = scoresFromHeaders(headers);
    scores.diagnostics = { ...(scores.diagnostics || {}),
      "browser-resume": "page-refresh:same-photo-sha256",
      "browser-png-verification": delivered.pngVerified ? "decoded-visible-pixels-verified" : "not-verified" };
    const label = (scores.ultraDepth && scores.ultraDepth !== "standard" ? `Ultra ${depthLabel(scores.ultraDepth)}` : "Ultra-420") +
      " · sayfa yenilemesinden geri getirildi";
    addResult(delivered.blob, label, { ...scores, faceEdit: delivered.faceEdit, nativeFinish: delivered.nativeFinish,
      portraitGeometry: delivered.portraitGeometry, sourcePortraitQuality: delivered.sourcePortraitQuality });
    forgetResume(saved.jobId);
    showResumeNote("");
    showToast("Sayfa yenilenmeden önceki Ultra sonucu geri getirildi. Karşılaştırma ölçümleri bu görünüm için yeniden yapılmadı.");
  } catch (error) {
    forgetResume(saved.jobId);
    showResumeNote("Sayfa yenilenmeden önceki işin sonucu geri getirilemedi (" + (error?.message || "bilinmeyen hata") +
      "). Aynı fotoğrafla yeniden başlatabilirsin.", { cancellable: false });
  } finally {
    if (generated) URL.revokeObjectURL(generated.url);
    state.isSwapping = false;
    updateSwapAvailability();
  }
}

async function pollEngineJob(jobId, total, readEngine) {
  while (true) {
    await new Promise((resolve) => window.setTimeout(resolve, JOB_POLL_INTERVAL_MS));
    const job = await readJobWithRetry(
      signal => readEngine("/api/jobs/" + encodeURIComponent(jobId), { headers: { Accept: "application/json" }, signal }),
      readJobStatus,
      { onReconnect: () => setWaitProgress(0, 1, "Bağlantı kesildi · motor yeniden aranıyor; işlem yeniden başlatılmıyor…") }
    );
    const remaining = formatRemaining(job.eta_seconds);
    const minimumRemaining = Number(job.minimum_remaining_seconds) > 0
      ? formatRemaining(job.minimum_remaining_seconds)
      : "";
    setWaitProgress(
      job.step,
      job.total || total,
      `${Math.min(job.step + 1, job.total || total)} / ${job.total || total} · ${job.stage}` + (remaining ? ` · ${remaining}` : "") + (minimumRemaining ? ` · Ultra min. kalan ${minimumRemaining}` : "")
    );
    showEarlyFinish(jobId, job, readEngine);
    showCancelJob(jobId, job, readEngine);
    if (job.status === "done") return;
  }
}

// R117: "Şimdi bitir" asks the engine to stop searching and deliver the best
// verified candidate found so far. It only appears when the engine reports the
// field, and only says "requested" once the engine accepted the request.
function showEarlyFinish(jobId, job, readEngine) {
  const button = elements.earlyFinishButton;
  if (!button) return;
  const view = earlyFinishState(job);
  button.hidden = view === "hidden";
  if (view === "requested") {
    button.disabled = true;
    button.textContent = "Bitirme istendi";
    button.onclick = null;
    return;
  }
  if (view !== "available" || button.onclick) return;
  button.disabled = false;
  button.textContent = "Şimdi bitir";
  button.onclick = async () => {
    button.disabled = true;
    try {
      const response = await readEngine("/api/jobs/" + encodeURIComponent(jobId) + "/finish", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: "{}"
      });
      if (response.status !== 202) throw new Error("not accepted");
      button.textContent = "Bitirme istendi";
      button.onclick = null;
      showToast("Arama durduruluyor; en iyi doğrulanmış aday son kontrollerden geçirilip teslim edilecek.");
    } catch {
      button.disabled = false;
      showToast("Erken bitirme isteği motora ulaşmadı; işlem kendi süresinde devam ediyor.");
    }
  };
}

// R137: "İptal et" stops the job at its next safe point and delivers nothing.
// It only appears on engines that report the field, and says "requested" only
// once the engine accepted it; the job's own thread frees the GPU.
function showCancelJob(jobId, job, readEngine) {
  const button = elements.cancelJobButton;
  if (!button) return;
  const view = cancelState(job);
  button.hidden = view === "hidden";
  if (view === "requested") {
    button.disabled = true;
    button.textContent = "İptal istendi";
    button.onclick = null;
    return;
  }
  if (view !== "available" || button.onclick) return;
  button.disabled = false;
  button.textContent = "İptal et";
  button.onclick = async () => {
    button.disabled = true;
    const confirmed = await showAppDialog({
      title: "İş iptal edilsin mi?",
      message: "İş bir sonraki güvenli noktada durur ve sonuç üretilmez. Çalışan GPU adımı önce biter. Ekrandaki önceki sonuçlar korunur.",
      confirmLabel: "İptal et",
      cancelLabel: "Devam etsin",
      danger: true
    });
    if (!confirmed) {
      button.disabled = false;
      return;
    }
    try {
      const response = await readEngine("/api/jobs/" + encodeURIComponent(jobId) + "/cancel", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: "{}"
      });
      if (response.status !== 202) throw new Error("not accepted");
      button.textContent = "İptal istendi";
      button.onclick = null;
      showToast("İptal istendi; çalışan adım bitince iş durdurulacak.");
    } catch {
      button.disabled = false;
      showToast("İptal isteği motora ulaşmadı; işlem devam ediyor.");
    }
  };
}

async function drawToJpeg(image, width, height) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d");
  if (!context) throw new Error("Görsel hazırlanamadı.");
  context.imageSmoothingQuality = "high";
  context.drawImage(image, 0, 0, width, height);
  return canvasToBlob(canvas, "image/jpeg");
}

// R41: regenerate the whole person with a multi-reference image model on the
// engine's key; the engine measures every candidate against the 25 references.
// R44: the method chooser. "Otomatik" redraws a small or turned face with the
// free local model (then Retake fixes the identity) and face-swaps the rest.
const EDIT_METHOD_STORAGE_KEY = "retake-edit-method";

function editMethodInputs() {
  return elements.editMethodRow ? [...elements.editMethodRow.querySelectorAll('input[name="editMethod"]')] : [];
}

// R47: no blocking panels. The person chose this in one place: a run starts at
// once and says in a short note what goes where; only a paid call (OpenAI,
// Gemini) or the "Her işten önce sor" setting still asks.
const ASK_BEFORE_RUN_STORAGE_KEY = "retake-ask-before-run";

function askBeforeRun() {
  return elements.askBeforeRunToggle?.checked === true;
}

function restoreAskBeforeRun() {
  if (!elements.askBeforeRunToggle) return;
  try { elements.askBeforeRunToggle.checked = localStorage.getItem(ASK_BEFORE_RUN_STORAGE_KEY) === "1"; } catch { /* private mode */ }
  elements.askBeforeRunToggle.addEventListener("change", () => {
    try { localStorage.setItem(ASK_BEFORE_RUN_STORAGE_KEY, elements.askBeforeRunToggle.checked ? "1" : "0"); } catch { /* private mode */ }
  });
}

function selectedAccessories() {
  return normalizeAccessoryPolicy({
    eyewear: elements.generativeEyewear?.value,
    hat: elements.generativeHat?.value,
    earrings: elements.generativeEarrings?.value
  });
}

function selectedEditMethod() {
  if (!elements.editMethodRow || elements.editMethodRow.hidden) return "swap";
  const value = editMethodInputs().find((input) => input.checked)?.value;
  return EDIT_METHODS.includes(value) ? value : "auto";
}

function restoreEditMethod() {
  let saved = "";
  try { saved = localStorage.getItem(EDIT_METHOD_STORAGE_KEY) || ""; } catch { saved = ""; }
  for (const input of editMethodInputs()) {
    if (EDIT_METHODS.includes(saved)) input.checked = input.value === saved;
    input.addEventListener("change", () => {
      if (!input.checked) return;
      try { localStorage.setItem(EDIT_METHOD_STORAGE_KEY, input.value); } catch { /* private mode */ }
    });
  }
}

// ---- R154: re-running the same photo and settings ----------------------
function loadRuns() {
  try { return readRuns(window.localStorage.getItem(RERUN_STORAGE_KEY)); } catch { return []; }
}

function rememberRun(key, revision) {
  try { window.localStorage.setItem(RERUN_STORAGE_KEY, serializeRuns(recordRun(loadRuns(), key, revision, Date.now()))); } catch { /* private mode */ }
}

// Returns null when the person chose not to run, otherwise { attempt, key }.
// Only hashes leave this function; the photo never does.
async function prepareRerun() {
  const target = state.target;
  const faceIndex = state.selectedFaceIndex;
  const none = { attempt: 0, key: null };
  if (!target?.file?.arrayBuffer || !Number.isInteger(faceIndex) || !state.referenceSetKey || !globalThis.crypto?.subtle) return none;
  let key = null;
  try {
    const digest = await globalThis.crypto.subtle.digest("SHA-256", await target.file.arrayBuffer());
    const fileHash = Array.from(new Uint8Array(digest), (value) => value.toString(16).padStart(2, "0")).join("");
    key = await rerunInputKey(fileHash, { referenceKey: state.referenceSetKey, faceIndex, depth: selectedQualityDepth(),
      method: selectedEditMethod(), judge: isNvidiaJudgeEnabled(), full: isRealFaceEnabled() });
  } catch {
    key = null;
  }
  if (!key || state.target !== target || state.selectedFaceIndex !== faceIndex) return none;
  const plan = rerunPlan(previousRuns(loadRuns(), key), { revision: state.faceFusionStatus.qualityRevision || "",
    supported: state.faceFusionStatus.rerunSeeds === true });
  if (plan.ask) {
    const minutes = depthMinutes(selectedQualityDepth(), state.faceFusionStatus?.ultraDepths)?.[1];
    const approved = await showAppDialog(rerunDialog(plan, minutes));
    if (!approved || state.isSwapping || state.target !== target || state.selectedFaceIndex !== faceIndex) return null;
  }
  return { attempt: plan.attempt, key };
}

async function runPrimaryEdit(options = {}) {
  const automatic = options?.automatic === true;
  if (state.isSwapping) return;
  const info = state.faceFusionStatus.configured ? state.faceFusionStatus.generative : null;
  const accessories = selectedAccessories();
  const route = chooseEditRoute({ method: selectedEditMethod(), assessment: currentInputAssessment(), providers: info?.providers, accessories });
  if (route.route === "blocked") {
    showToast(describeEditRoute(route));
    return;
  }
  // R154: the same inputs already ran? Ask first; a re-run gets a new search.
  const rerun = await prepareRerun();
  if (!rerun) return;
  if (route.route === "redraw") {
    // R70: uncertain analysis is not a frontal face. Until a local GPU A/B
    // validates the new route, ask before using the existing redraw path.
    if (route.reason === "uncertain-input") {
      const target = state.target;
      const faceIndex = state.selectedFaceIndex;
      const approved = await showAppDialog({
        title: "Baş açısı doğrulanamadı",
        message: describeEditRoute(route) + " Baş boyutu ve maske kontrolleri korunur. İstersen iptal edip Yüz değiştir yöntemini elle seçebilirsin.",
        confirmLabel: "Yerel baştan çizim"
      });
      if (!approved || state.isSwapping || state.target !== target || state.selectedFaceIndex !== faceIndex) return;
    }
    // R49: the local redraw is free; six seeds instead of four. In the 14 Dec
    // padel runs only one of four candidates kept the head size (2,19 · 1,11 ·
    // 2,37 · 2,66): two more seeds give two more chances (~+1 min).
    const candidates = Math.min(AUTO_REDRAW_CANDIDATES, Number(info?.max_candidates) || AUTO_REDRAW_CANDIDATES);
    return runGenerativeEdit({ automatic, provider: "local", polish: true, fallbackToSwap: !hasAccessoryPreference(accessories), route, candidates, accessories, rerun });
  }
  const note = describeEditRoute(route);
  if (note) showToast(note);
  // R75: opt-in experiment, one extra local batch after a completed verified
  // swap, not after an ambiguous request failure. Never replaces the incumbent.
  const method = selectedEditMethod();
  const target = state.target, faceIndex = state.selectedFaceIndex;
  const bank = state.referenceLoadToken, engine = state.engine;
  const enabled = elements.adaptiveRecoveryToggle?.checked === true;
  const external = elements.openaiPortraitToggle.checked || isNvidiaJudgeEnabled();
  const earlyRecovery = allowEarlyRecovery({enabled, method, local:Boolean(info?.providers?.local),
    remote:state.engine.remote===true, external, ask:askBeforeRun(), accessories});
  const outcome = await runFaceFusionEdit({ automatic, route: `${method}:swap:${route.reason}`, earlyRecovery, rerun });
  if (!outcome || state.isSwapping || target !== state.target || faceIndex !== state.selectedFaceIndex ||
      bank !== state.referenceLoadToken || engine !== state.engine || method !== selectedEditMethod()) return outcome;
  const current = state.faceFusionStatus.generative;
  const plan = planLocalRecovery({enabled:enabled && elements.adaptiveRecoveryToggle?.checked === true,
    method, local:Boolean(current?.providers?.local), remote:state.engine.remote === true,
    external:external || elements.openaiPortraitToggle.checked || isNvidiaJudgeEnabled(),
    ask:askBeforeRun(), accessories:selectedAccessories(), outcome, maxCandidates:Number(current?.max_candidates)});
  if (!plan || !state.result) return outcome;
  const incumbent = state.result;
  showToast("Kimlik kazanımı durdu · en çok iki ücretsiz yerel alternatif karşılaştırma için hazırlanıyor.");
  try {
    await runGenerativeEdit({provider:"local", polish:false, fallbackToSwap:false, candidates:plan.candidates,
      recovery:true, accessories:{}});
  } finally {
    if (target === state.target && faceIndex === state.selectedFaceIndex) {
      const index = state.results.indexOf(incumbent);
      if (index >= 0) selectResult(index);
      showToast("Alternatif denemesi sona erdi; önceki sonuç korundu. Varsa yeni adayları geçmişte karşılaştır.");
    }
  }
  return outcome;
}

// R50: the how-many-th local redraw of this photo (new seeds each time).
// Browser storage may be missing or full: then it still advances in memory.
const redrawAttemptsInMemory = {};
function nextRedrawAttempt(file) {
  let saved = redrawAttemptsInMemory;
  try {
    const stored = JSON.parse(localStorage.getItem(REDRAW_ATTEMPTS_KEY) || "null");
    if (stored && typeof stored === "object") saved = { ...stored, ...redrawAttemptsInMemory };
  } catch { /* unavailable storage: memory only */ }
  const { attempt, next } = advanceRedrawAttempt(saved, redrawPhotoKey(file));
  for (const key of Object.keys(redrawAttemptsInMemory)) delete redrawAttemptsInMemory[key];
  Object.assign(redrawAttemptsInMemory, next);
  try { localStorage.setItem(REDRAW_ATTEMPTS_KEY, JSON.stringify(next)); } catch { /* memory only */ }
  return attempt;
}

async function runGenerativeEdit(options = {}) {
  if (state.isSwapping) return;
  const info = state.faceFusionStatus.configured ? state.faceFusionStatus.generative : null;
  const provider = typeof options.provider === "string" ? options.provider : elements.generativeProvider.value;
  if (!info || !info.providers?.[provider]) {
    showToast("Yeniden üretim için motor bilgisayarında bir sağlayıcı anahtarı gerekli.");
    return;
  }
  if (!state.target || !Number.isInteger(state.selectedFaceIndex) || !state.target.faces[state.selectedFaceIndex]) {
    showToast("Önce hedef fotoğrafı ve yüzü seç.");
    return;
  }
  if (state.references.filter((item) => item.status === "ready").length !== MAX_REFERENCE_FACES) {
    showToast(`${MAX_REFERENCE_FACES} referansın tamamı yüklenmeden işlem başlatılamaz.`);
    return;
  }
  const candidates = Number.isInteger(options.candidates) && options.candidates >= 1
    ? options.candidates : Number(elements.generativeCandidates.value);
  const imageSize = elements.generativeSize.value;
  const accessories = normalizeAccessoryPolicy(options.accessories ?? selectedAccessories());
  const accessoryEvidence = accessoryDiagnostic(accessories);
  const local = provider === "local";
  if (accessoryEvidence && !local) {
    showToast("Aksesuar tercihi yalnız ücretsiz yerel sağlayıcıda uygulanır. Ücretli veya harici sağlayıcıya gönderilmedi.");
    return;
  }
  const instruction = buildAccessoryInstruction(accessories, elements.generativeInstruction.value);
  const polish = typeof options.polish === "boolean" ? options.polish : elements.generativePolish.checked;
  const routeNote = describeEditRoute(options.route);
  const companyName = provider === "gemini" ? "Google (Gemini API)" : "OpenAI";
  // Like the local face swap, the automatic start asks nothing when the
  // photos never leave this computer.
  const consent = (local && !askBeforeRun()) || (options.automatic === true && local && !state.engine.remote) || await showAppDialog({
    title: "Kişi baştan çizilsin mi?",
    message: (routeNote ? routeNote + " " : "") + (local
      ? `Bilgisayarındaki FLUX.2 Klein, seçilen yüzün çevresindeki kafa bölgesini (saç, kulaklar, yüz, boyun) poza en yakın ${MAX_LOCAL_REFERENCES} referans kırpımına bakarak ${candidates} kez yeniden çizer ve fotoğrafa geri yerleştirir. Fotoğraflar bilgisayardan çıkmaz. `
      : `Motor, hedef fotoğrafı (en çok ${SCENE_MAX_EDGE} px) ve referans bankasından poza en uygun en fazla ${MAX_GENERATIVE_REFERENCES} fotoğrafı (en çok ${REFERENCE_MAX_EDGE} px) ${companyName} sunucularına gönderir ve ${candidates} aday üretir. Kafa, saç, kulak, boyun ve yüz yeniden çizilir; sahne, kıyafet ve poz korunur. `) +
      "Her aday 25 referansla ölçülür ve kişiye en yakını seçilir; diğer adaylar da görünümler arasına eklenir. " +
      (polish ? "Ardından en yakın aday hedef fotoğraf olur ve Retake yüz kimliğini Standart derinlikte pekiştirir. " : "") +
      describeGenerativeCost(provider, info.providers[provider], candidates, imageSize),
    confirmLabel: local ? "Bilgisayarımda çiz" : provider === "gemini" ? "Gemini ile üret" : "OpenAI ile üret"
  });
  if (!consent || state.isSwapping) return;
  if (routeNote) showToast(routeNote);
  const targetSnapshot = state.target;
  const faceIndex = state.selectedFaceIndex;
  const jobEngine = { ...state.engine };
  let polishBlob = null;
  let failed = false;
  let headSizeRejected = false;
  let rejectedScales = null;
  let polishMeta = null;
  state.isSwapping = true;
  updateSwapAvailability();
  elements.outputTitle.textContent = "Yeniden üretim";
  elements.outputStatus.textContent = "Bilgisayarda çalışıyor";
  showWaitStage(`Yeniden üretim · ${candidates} aday üretilip 25 referansla ölçülüyor`);
  startLongJob();
  // R48: the redraw's own wall time goes into the polish report (it was missing).
  const redrawStarted = Date.now();
  const attempt = local ? nextRedrawAttempt(targetSnapshot.file) : 0;
  try {
    const exactReference = await findExactReferenceFile(targetSnapshot.file, state.references);
    const inputs = await buildLocalFaceFusionInputs(exactReference, false);
    if (state.target !== targetSnapshot || state.selectedFaceIndex !== faceIndex) {
      throw new Error("Hedef fotoğraf değişti; işlemi yeniden başlat.");
    }
    const natural = { width: targetSnapshot.image.naturalWidth, height: targetSnapshot.image.naturalHeight };
    const scene = fitWithin(natural.width, natural.height, SCENE_MAX_EDGE);
    const faceBounds = generativeFaceBounds(targetSnapshot.faces[faceIndex], natural.width, natural.height, scene.scale);
    if (!faceBounds) throw new Error("Seçilen yüzün konumu ölçülemedi.");
    // R128: measured mouth state of the photo (closed/open/unknown) for the local redraw.
    const mouthState = mouthStateFromRatio(portraitGeometry(targetSnapshot.faces[faceIndex]?.mesh, natural.width, natural.height)?.values?.mouthOpen);
    const readyReferences = state.references.filter((reference) => reference.status === "ready" && reference.image && reference.blob);
    const eligibleReferences = Array.from({length: local ? inputs.referenceBlobs.length : readyReferences.length}, (_,index)=>index)
      .filter(index => local ? inputs.referenceBlobs[index] instanceof Blob : readyReferences[index]?.image?.naturalWidth > 0);
    const chosenReferences = chooseGenerativeReferences(inputs.poseDistances, inputs.referenceWeights,
      local ? MAX_LOCAL_REFERENCES : MAX_GENERATIVE_REFERENCES, inputs.exactReferenceIndex, eligibleReferences);
    const referenceEvidence = referenceCoverage(inputs.poseDistances, inputs.referenceWeights, eligibleReferences, chosenReferences, inputs.exactReferenceIndex);
    if (chosenReferences.length < MIN_GENERATIVE_REFERENCES) throw new Error("Yeniden üretim için yeterli referans fotoğrafı yok.");
    const form = new FormData();
    form.append("target", await drawToJpeg(targetSnapshot.image, scene.width, scene.height), "retake-scene.jpg");
    inputs.referenceBlobs.forEach((blob, index) => {
      form.append("reference", blob, `retake-reference-${String(index + 1).padStart(2, "0")}.png`);
    });
    for (const [order, index] of chosenReferences.entries()) {
      if (local) {
        // The aligned head crops of the identity profile: the local model sees faces, not full scenes.
        form.append("generative_reference", inputs.referenceBlobs[index], `retake-source-${order + 1}.png`);
        continue;
      }
      const image = readyReferences[index].image;
      const fitted = fitWithin(image.naturalWidth, image.naturalHeight, REFERENCE_MAX_EDGE);
      form.append("generative_reference", await drawToJpeg(image, fitted.width, fitted.height), `retake-source-${order + 1}.jpg`);
    }
    // R62: the engine puts the photo's own pixels back on every other detected face.
    const protectFaces = targetSnapshot.faces.map((face, index) => (index === faceIndex ? null
      : generativeFaceBounds(face, natural.width, natural.height, scene.scale))).filter(Boolean).slice(0, 8);
    // R115: a local FLUX redraw can go into the test catalog too (one capture per pick).
    const benchmarkSelect = document.getElementById("benchmarkCaseSelect");
    const redrawScenario = redrawBenchmarkCase({ provider, redrawSupported: state.faceFusionStatus?.benchmarkRedraw, value: benchmarkSelect?.value });
    if (redrawScenario) benchmarkSelect.value = "";
    form.append("metadata", JSON.stringify({
      ...(local ? { eyewearRemove: !state.engine.remote && accessories.eyewear === "remove", mouthState } : {}),
      ...(redrawScenario ? { benchmarkCase: redrawScenario } : {}),
      consent: true, provider, candidates, imageSize, instruction, faceBounds, ...(local ? { attempt } : {}),
      protectFaces,
      targetSize: { width: scene.width, height: scene.height }
    }));
    const readEngine = (path, opts = {}) => fetch(jobEngine.origin + path, {
      cache: "no-store", ...opts, headers: engineHeaders(jobEngine, opts.headers || {})
    });
    setWaitProgress(0, 1, "Fotoğraflar motora gönderiliyor…");
    let response;
    try {
      response = await readEngine("/api/generate", { method: "POST", body: form });
    } catch (error) {
      throw new Error("Motor isteğinin kabul edilip edilmediği doğrulanamadı. Yeni işlem başlatmadan önce motoru kontrol et.", { cause: error });
    }
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      throw new Error(payload.error || (response.status === 404
        ? "Bu motor yeniden üretimi bilmiyor; Retake motorunu güncelle."
        : `Yeniden üretim başlatılamadı (HTTP ${response.status}).`));
    }
    const accepted = await response.json();
    if (typeof accepted.job_id !== "string" || !/^[a-zA-Z0-9_-]{8,128}$/.test(accepted.job_id) || accepted.generative !== true) {
      throw new Error("Motor geçerli bir yeniden üretim işi döndürmedi.");
    }
    if (redrawScenario) showToast(describeBenchmarkCapture(redrawScenario, accepted.benchmark_capture, "redraw"));
    await waitForEngineJob(accepted.job_id, accepted.total || candidates + 3, readEngine, "redraw");
    setWaitProgress(1, 1, "Motor tamamladı · adaylar indiriliyor…");
    const jobPath = "/api/jobs/" + encodeURIComponent(accepted.job_id);
    const downloaded = await readJobWithRetry(signal => readEngine(jobPath + "/result", { signal }), readJobResult, { timeoutMs: 120_000 });
    const headers = downloaded.response.headers;
    if (headers.get("X-Retake-Edit-Mode") !== "generative") {
      throw new Error("Motor yeniden üretim sonucunu doğrulamadı. Motoru güncelleyip tekrar başlat.");
    }
    const diagnostics = collectDiagnosticHeaders(headers);
    const level = parseSimilarity(headers.get("X-Retake-Identity-Photo-Level"));
    const before = parseSimilarity(headers.get("X-Retake-Similarity-Before"));
    const delivered = Number.parseInt(headers.get("X-Retake-Generative-Delivered") || "1", 10);
    const base = {
      generative: true, referenceMedian: level, before,
      identitySufficient: headers.get("X-Retake-Identity-Sufficient") || ""
    };
    // The other measured candidates join the history; the closest is added
    // last so it stays selected.
    const others = [];
    for (let rank = 2; rank <= Math.min(Number.isInteger(delivered) ? delivered : 1, 6); rank += 1) {
      try {
        const extra = await readJobWithRetry(signal => readEngine(`${jobPath}/candidate/${rank}`, { signal }), readJobResult,
          { timeoutMs: 60_000, reconnectMs: 60_000 });
        others.push({ blob: extra.blob, rank, similarity: parseSimilarity(extra.response.headers.get("X-Retake-Similarity")) });
      } catch (error) {
        console.info("Ek aday indirilemedi:", error);
      }
    }
    const similarity = parseSimilarity(headers.get("X-Retake-Similarity"));
    // R46: measure every candidate's head against the photo's own face.
    const face = targetSnapshot?.faces?.[faceIndex];
    const sourceGeometry = portraitGeometry(face?.mesh, targetSnapshot?.image?.naturalWidth, targetSnapshot?.image?.naturalHeight);
    const ranked = [{ blob: downloaded.blob, rank: 1, similarity }, ...others];
    for (const candidate of ranked) {
      candidate.scale = await measureRedrawHeadScale(candidate.blob, face, sourceGeometry, targetSnapshot?.image?.naturalHeight);
    }
    let decision = chooseRedrawCandidate(ranked);
    let deliveryOrder = redrawDeliveryOrder(ranked, decision);
    // R69: only the redrawn head goes into the photo at its own resolution
    // (measured and chosen above on the engine's copy, so the choice is unchanged).
    let nativeValue = "";
    let nativeCompare = null;
    if (local) {
      const plan = await planNativeRedraw(downloaded.blob, headers.get("X-Retake-Redraw-Box"), protectFaces, targetSnapshot.image);
      let done = plan.mode !== "off";
      if (plan.mode === "replace") {
        for (const index of deliveryOrder) {
          const candidate = ranked[index];
          const native = await composeNativeRedraw(candidate.blob, plan, targetSnapshot.image).catch(() => null);
          if (native?.blob) candidate.blob = native.blob;
          else done = false;
          candidate.nativeValue = nativeCompositeDiagnostic(plan, Boolean(native?.blob));
          candidate.nativeProof = native?.blob && nativeProofPassed(native.proof) ? native.proof : (native?.proof && !nativeProofPassed(native.proof) ? native.proof : "v1;status=unmeasured");
          if (native?.blob && nativeProofPassed(native.proof)) {
            candidate.nativeOutput = "verified-native";
            candidate.finalGeometry = finalNativeGeometryEvidence(targetSnapshot.image.naturalWidth, targetSnapshot.image.naturalHeight,
              await measureRedrawHeadScale(native.blob, face, sourceGeometry, targetSnapshot.image.naturalHeight));
          }
        }
        if (deliveryOrder.length) {
          const verified = verifiedNativeDelivery(ranked, decision);
          decision = verified.decision;
          deliveryOrder = verified.order;
          if (!deliveryOrder.length) throw new Error("Tam çözünürlüklü PNG koruması doğrulanamadı; hiçbir aday uygulanmadı.");
        }
      } else if (plan.mode === "compare" && decision.index !== null) {
        nativeCompare = await composeNativeRedraw(ranked[decision.index].blob, plan, targetSnapshot.image).catch(() => null);
        done = Boolean(nativeCompare?.blob);
        if (nativeCompare?.blob && nativeProofPassed(nativeCompare.proof)) {
          nativeCompare.finalGeometry = finalNativeGeometryEvidence(targetSnapshot.image.naturalWidth, targetSnapshot.image.naturalHeight,
            await measureRedrawHeadScale(nativeCompare.blob, face, sourceGeometry, targetSnapshot.image.naturalHeight));
        }
      }
      nativeValue = nativeCompositeDiagnostic(plan, done);
    }
    const redrawSeconds = Math.max(0, Math.round((Date.now() - redrawStarted) / 1000));
    // R127: second look at each candidate when eyewear removal was asked.
    const residueOf = (candidate) => eyewearResidue(diagnostics["x-retake-redraw-eyewear-shadow"], candidate.rank, accessories);
    const scaleDiagnostics = (candidate) => ({
      "browser-redraw-head-scale": Number.isFinite(candidate.scale) ? candidate.scale.toFixed(3) : "",
      "browser-redraw-head-limits": `${REDRAW_HEAD_SCALE.min}-${REDRAW_HEAD_SCALE.max}`,
      "browser-redraw-choice": decision.status,
      "browser-redraw-rank": String(candidate.rank),
      "browser-redraw-measurement-scope": "engine-before-browser",
      "browser-redraw-reference-coverage": referenceEvidence,
      ...(candidate.nativeProof ? {"browser-redraw-native-proof":candidate.nativeProof} : {}),
      ...(candidate.finalGeometry ? {"browser-redraw-final-geometry":candidate.finalGeometry} : {}),
      ...(local ? {"browser-redraw-native-output":candidate.nativeOutput || "engine-copy"} : {}),
      ...(options.recovery === true ? {"browser-redraw-recovery":"comparison-only:low-identity-plateau"} : {}),
      ...(accessoryEvidence ? { "browser-redraw-accessories": accessoryEvidence } : {}),
      ...(residueOf(candidate) ? { "browser-redraw-eyewear-residue": eyewearResidueDiagnostic(residueOf(candidate)) } : {}),
      ...(diagnostics["x-retake-redraw-eyewear-shadow"] ? {"browser-redraw-eyewear-shadow": diagnostics["x-retake-redraw-eyewear-shadow"]} : {}),
      ...(diagnostics["x-retake-redraw-semantic"] ? {"browser-redraw-semantic": diagnostics["x-retake-redraw-semantic"]} : {}),
      ...(diagnostics["x-retake-redraw-expression-lock"] ? {"browser-redraw-expression-lock": diagnostics["x-retake-redraw-expression-lock"]} : {}),
      ...(candidate.rank === 1 && diagnostics["x-retake-redraw-eyewear-repair"] ? {"browser-redraw-eyewear-repair": diagnostics["x-retake-redraw-eyewear-repair"]} : {}),
      ...(diagnostics["x-retake-redraw-worker-timing"] ? {"browser-redraw-worker-timing": diagnostics["x-retake-redraw-worker-timing"]} : {}),
      ...(local ? { "browser-redraw-attempt": String(attempt), "browser-redraw-native": candidate.nativeValue || nativeValue } : {}),
      ...redrawRunDiagnostics(ranked, redrawSeconds, decision.index)
    });
    const label = (candidate, text) => (options.recovery === true ? "Deneysel karşılaştırma · " : "") + text + (Number.isFinite(candidate.scale) ? " · " + describeHeadScale(candidate.scale)
      : decision.index === null ? " · baş ölçülemedi" : "") + ((residueText) => residueText ? " · " + residueText : accessoryEvidence ? " · aksesuar kontrolü bekliyor" : "")(describeEyewearResidue(residueOf(candidate)));
    const shownBefore = state.result;
    const saveOptions = { protect: shownBefore, select: options.recovery !== true };
    if (!deliveryOrder.length) {
      // Do not create a downloadable selected result from rejected candidates,
      // including the first ever job when there was no incumbent to restore.
      headSizeRejected = true;
      rejectedScales = decision.scales;
      throw new Error(decision.status === "unmeasured"
        ? "Yeniden çizilen adaylarda baş boyutu ölçülemedi; hiçbir aday uygulanmadı."
        : "Yeniden çizilen adayların hepsinde baş boyutu değişti; hiçbir aday uygulanmadı.");
    }
    const chosen = ranked[decision.index];
    const chosenResidue = residueOf(chosen);
    const otherClear = deliveryOrder.some(index => index !== decision.index && residueOf(ranked[index])?.status === "clear");
    const candidateScores = candidate => ({
      ...base, similarity: candidate.similarity,
      diagnostics: { ...redrawCandidateEvidence(diagnostics, candidate.rank), ...scaleDiagnostics(candidate),
        "x-retake-similarity": candidate.similarity === null ? "" : candidate.similarity.toFixed(4) }
    });
    if (nativeCompare?.blob) {
      addResult(nativeCompare.blob, label(chosen, `Yeniden üretim · ${chosen.rank}. aday · tam çözünürlük karşılaştırması`),
        candidateScores({...chosen,nativeProof:nativeCompare.proof,nativeOutput:"verified-native",finalGeometry:nativeCompare.finalGeometry}), saveOptions);
    }
    for (const index of deliveryOrder) {
      const candidate = ranked[index];
      addResult(candidate.blob, label(candidate, index === decision.index
        ? `Yeniden üretim · ${candidate.rank}. aday · baş kapısından geçen seçim`
        : `Yeniden üretim · ${candidate.rank}. aday`), candidateScores(candidate), saveOptions);
    }
    if (polish && decision.index !== null) {
      polishBlob = ranked[decision.index].blob;
      polishMeta = scaleDiagnostics(ranked[decision.index]);
    }
    showToast(options.recovery === true ? "Karşılaştırma adayları hazır; önceki sonuç seçili."
      : "Yeniden üretim hazır · " + (describeSimilarity(chosen.similarity, before, level) || "kimlik ölçülemedi") + " · motor adayı ölçümü" + (accessoryEvidence ? " · aksesuar tercihi otomatik doğrulanmadı." : ".") +
        (["residue", "partial"].includes(chosenResidue?.status) ? " Seçilen adayda " + describeEyewearResidue(chosenResidue) + " (ölçüm, görsel kontrol gerekli)" +
          (otherClear ? "; geçmişte kalıntı çizgisi ölçülmeyen bir aday var, karşılaştırabilirsin." : "; yeniden denemek yeni tohumlar dener.") : ""));
    setRuntimeStatus(accessoryEvidence ? "Aday hazır · aksesuar kontrolü bekliyor" : "Yeniden üretim tamamlandı · sonuç hazır");
  } catch (error) {
    const cancelled = error?.cancelled === true;
    if (!cancelled) console.error("Yeniden üretim başarısız:", error);
    failed = true;
    if (state.result) {
      elements.outputTitle.textContent = "Önceki sonuç korunuyor";
      elements.outputStatus.textContent = cancelled ? "İptal edildi" : "Yeniden denenebilir";
    } else {
      elements.outputTitle.textContent = cancelled ? "Yeniden üretim iptal edildi" : "Yeniden üretim tamamlanamadı";
      elements.outputStatus.textContent = cancelled ? "İptal edildi" : "Hata";
      elements.outputPlaceholder.hidden = false;
      elements.outputPlaceholder.querySelector("strong").textContent = cancelled ? "Yeniden üretim iptal edildi" : "Yeniden üretim başarısız";
      elements.outputMessage.textContent = error.message || "Yeniden üretim isteği başarısız oldu.";
    }
    showToast(error.message || "Yeniden üretim başarısız.");
    setRuntimeStatus(cancelled ? "Yeniden üretim · iptal edildi" : "Yeniden üretim · hata");
  } finally {
    endLongJob();
    hideWaitStage();
    state.isSwapping = false;
    updateSwapAvailability();
  }
  if (polishBlob) await polishRegenerated(polishBlob, polishMeta);
  else if ((failed || headSizeRejected) && options.fallbackToSwap === true && !accessoryEvidence && state.target === targetSnapshot) {
    showToast(headSizeRejected ? "Baş boyutu korunamadı; orijinal fotoğrafta yüz değiştirme ile devam ediliyor."
      : "Baştan çizim tamamlanamadı; yüz değiştirme ile devam ediliyor.");
    const scales = (rejectedScales || []).map((scale) => Number.isFinite(scale) ? scale.toFixed(2) : "na").join(",");
    await runFaceFusionEdit({
      automatic: options.automatic === true,
      route: headSizeRejected ? `redraw-rejected:head-size:${scales}` : "redraw-failed",
      rerun: options.rerun
    });
  }
}

// R42: the redrawn head brings hair, ears, neck and light; Retake's identity
// pass then makes the face the person's own. The chain is the person's choice.
async function polishRegenerated(blob, redrawDiagnostics = null) {
  const saved = snapshotShownResults(state.results, state.result, state.target, state.selectedFaceIndex);
  let outcome = null;
  state.chainPending = true;
  try {
    await setTargetPhoto(new File([blob], "retake-yeniden-cizim-" + Date.now() + ".png", { type: "image/png" }));
    // This target belongs to the chain: never auto-run it separately.
    state.autoRunTargetToken = state.targetLoadToken;
    if (!state.target || state.target.faces.length !== 1) {
      showToast("Yeniden çizilen fotoğrafta tek bir yüz doğrulanamadı; kimlik pekiştirme atlandı.");
      return;
    }
    // This is an internal continuation of the already-selected face, not a
    // fresh user upload. Select its sole detected face without starting a
    // second automatic job.
    selectTargetFace(0);
    state.autoRunTargetToken = state.targetLoadToken;
    showToast("Yeniden çizilen fotoğraf hedef oldu · Retake yüz kimliğini Standart derinlikte pekiştiriyor.");
    // The redraw already brought the head; a Standard pass fixes the identity
    // (R40 keeps small edits when the redraw already matches the person).
    const run = runFaceFusionEdit({ automatic: true, depth: "standard", chain: "redraw-polish", redrawDiagnostics });
    state.chainPending = false;
    outcome = await run;
  } finally {
    state.chainPending = false;
  }
  if (needsChainRestore(saved, outcome, state.result)) await restoreShownResults(saved);
}

// R55: a failed identity pass must not cost the person the photo and results on screen.
async function restoreShownResults(saved, message = "Kimlik pekiştirme tamamlanamadı; önceki fotoğraf ve sonuçlar geri yüklendi.") {
  state.chainPending = true;
  try {
    await setTargetPhoto(saved.file);
    state.autoRunTargetToken = state.targetLoadToken;
    if (state.target?.file !== saved.file) return;
    if (Number.isInteger(saved.faceIndex) && state.target.faces[saved.faceIndex]) {
      state.selectedFaceIndex = saved.faceIndex;
      drawTargetPreview();
      renderFaceChips();
    }
    state.results = saved.items.map((item) => ({ ...item, url: createObjectURL(item.blob) }));
    selectResult(saved.shownIndex);
    updateSwapAvailability();
    showToast(message);
  } finally {
    state.chainPending = false;
  }
}

// R69: how a redraw candidate goes back into the photo at its own resolution.
async function planNativeRedraw(blob, boxHeader, protectFaces, original) {
  const box = parseRedrawBox(boxHeader);
  if (!box) return nativeCompositePlan(null);
  let loaded = null;
  try {
    loaded = await loadImage(blob);
    return nativeCompositePlan(box, { width: loaded.image.naturalWidth, height: loaded.image.naturalHeight },
      { width: original?.naturalWidth, height: original?.naturalHeight }, protectFaces);
  } catch {
    return { mode: "off", reason: "decode" };
  } finally {
    if (loaded) URL.revokeObjectURL(loaded.url);
  }
}

// R69: the photo itself, with only the redrawn head box pasted through the
// engine's own soft ellipse (head_mask: full inside 0.9, fading to 0 at the edge),
// and other people's faces put back from the photo.
async function verifyNativeRedraw(blob, original, plan) {
  // Decode the actual delivered PNG, then compare bounded tiles. No original
  // or candidate is transmitted. Memory overhead is two small tile canvases.
  const width=original.naturalWidth,height=original.naturalHeight;
  if (!(width>0&&height>0) || width*height>64_000_000) return "v1;status=unmeasured";
  let loaded=null;
  try {
    loaded=await loadImage(blob);
    if (loaded.image.naturalWidth!==width||loaded.image.naturalHeight!==height) return "v1;status=size-mismatch";
    const tiles=[document.createElement("canvas"),document.createElement("canvas")];
    const contexts=tiles.map(c=>c.getContext("2d",{willReadFrequently:true}));
    if(contexts.some(c=>!c)) return "v1;status=unmeasured";
    let checked=0,changed=0,max=0;
    const step=256;
    for(let y=0;y<height;y+=step) for(let x=0;x<width;x+=step){
      const w=Math.min(step,width-x),h=Math.min(step,height-y);
      for(let i=0;i<2;i++){
        tiles[i].width=w;tiles[i].height=h;
        contexts[i].drawImage(i===0?original:loaded.image,x,y,w,h,0,0,w,h);
      }
      const proof=compareProtectedTile(contexts[0].getImageData(0,0,w,h).data,
        contexts[1].getImageData(0,0,w,h).data,w,h,x,y,plan);
      if(!proof) return "v1;status=unmeasured";
      checked+=proof.checked;changed+=proof.changed;max=Math.max(max,proof.max);
    }
    return checked>0 ? `v1;checked=${checked};changed=${changed};max=${max}` : "v1;status=unmeasured";
  } catch {
    return "v1;status=unmeasured";
  } finally {
    if(loaded) URL.revokeObjectURL(loaded.url);
  }
}

async function composeNativeRedraw(blob, plan, original) {
  if (original.naturalWidth*original.naturalHeight>64_000_000) return {blob:null,proof:"v1;status=unmeasured"};
  const loaded = await loadImage(blob);
  try {
    const canvas = document.createElement("canvas");
    canvas.width = original.naturalWidth;
    canvas.height = original.naturalHeight;
    const context = canvas.getContext("2d");
    const piece = document.createElement("canvas");
    piece.width = plan.patch.width;
    piece.height = plan.patch.height;
    const patch = piece.getContext("2d");
    if (!context || !patch) return null;
    context.drawImage(original, 0, 0);
    patch.imageSmoothingQuality = "high";
    const { source } = plan;
    patch.drawImage(loaded.image, source.x, source.y, source.width, source.height, 0, 0, piece.width, piece.height);
    patch.globalCompositeOperation = "destination-in";
    patch.translate(piece.width / 2, piece.height * 0.5);
    patch.scale(piece.width * 0.47, piece.height * 0.49);
    const fade = patch.createRadialGradient(0, 0, 0, 0, 0, 1);
    fade.addColorStop(0, "rgba(0,0,0,1)");
    fade.addColorStop(0.9, "rgba(0,0,0,1)");
    fade.addColorStop(1, "rgba(0,0,0,0)");
    patch.fillStyle = fade;
    patch.fillRect(-3, -3, 6, 6);
    context.drawImage(piece, plan.patch.x, plan.patch.y);
    for (const face of plan.protect) {
      context.drawImage(original, face.x, face.y, face.width, face.height, face.x, face.y, face.width, face.height);
    }
    const output=await canvasToBlob(canvas);
    const proof=await verifyNativeRedraw(output,original,plan);
    // No verified native result if the final decoded pixels violate the
    // protected-region contract or the measurement itself fails.
    return {blob:nativeProofPassed(proof)?output:null,proof};
  } finally {
    URL.revokeObjectURL(loaded.url);
  }
}

// R46: head size of a redraw candidate against the photo's own face.
async function measureRedrawHeadScale(blob, face, sourceGeometry, sourceHeight) {
  if (!sourceGeometry || !face || !state.detector || !(sourceHeight > 0)) return null;
  let loaded = null;
  try {
    loaded = await loadImage(blob);
    const width = loaded.image.naturalWidth, height = loaded.image.naturalHeight;
    // R54: a head drawn much larger no longer fits the usual search region; look wider.
    let geometry = null;
    for (const factor of REDRAW_SEARCH_FACTORS) {
      geometry = portraitGeometry(refineFaceInRegion(loaded.image, face, width, height, factor)?.mesh, width, height);
      if (geometry) break;
    }
    // The scene may have been sent smaller than the photo: compare in photo pixels.
    return geometry ? redrawHeadScale(sourceGeometry, { height: geometry.height * (sourceHeight / height) }) : null;
  } catch (error) {
    console.info("Yeniden çizim baş ölçüsü alınamadı:", error);
    return null;
  } finally {
    if (loaded?.url) URL.revokeObjectURL(loaded.url);
  }
}

// R152: the measurements a face-edit result carries in its headers. Shared by the
// normal delivery and by the recovery after a page refresh, so both give the
// same fields (missing headers stay empty, never a guessed value).
function scoresFromHeaders(headers, shapeSummary = null) {
  const detailScore = parseSimilarity(headers.get("X-Retake-Detail-Score"));
  return {
    portraitStatus: headers.get("X-Retake-Portrait-Edit"),
    portraitProvider: headers.get("X-Retake-Portrait-Provider"),
    portraitCount: Number(headers.get("X-Retake-Portrait-References")),
    nimEditor: headers.get('X-Retake-NIM-Editor') || '',
    nvidiaJudge: headers.get("X-Retake-NVIDIA-Judge") || "",
    nvidiaJudgeVotes: Number.parseInt(headers.get("X-Retake-NVIDIA-Judge-Votes") || "", 10),
    nvidiaJudgeAgreement: Number.parseFloat(headers.get("X-Retake-NVIDIA-Judge-Agreement") || ""),
    fluxStatus: headers.get("X-Retake-FLUX-Status") || "",
    fluxIdentityDelta: headers.get("X-Retake-FLUX-Identity-Delta"),
    fluxDetailDelta: headers.get("X-Retake-FLUX-Detail-Delta"),
    fluxStrength: headers.get("X-Retake-FLUX-Strength"),
    fluxBlendMode: headers.get("X-Retake-FLUX-Blend-Mode") || "",
    fluxSkinGain: Number.parseFloat(headers.get("X-Retake-FLUX-Skin-Gain") || ""),
    identityAspiration: parseSimilarity(headers.get("X-Retake-Identity-Aspiration")),
    finalistAttempts: Number.parseInt(headers.get("X-Retake-Finalist-Attempts") || "",10),
    nvidiaJudgeError: headers.get("X-Retake-NVIDIA-Judge-Error") || "",
    nvidiaJudgeReason: headers.get("X-Retake-NVIDIA-Judge-Reason") || "",
    nvidiaJudgeModels: headers.get("X-Retake-NVIDIA-Judge-Models") || "",
    nvidiaJudgeLayout: headers.get("X-Retake-NVIDIA-Judge-Layout") || "",
    nvidiaJudgeFinalists: Number.parseInt(headers.get("X-Retake-NVIDIA-Judge-Finalists") || "",10),
    nvidiaJudgeRetryAttempts: Number.parseInt(headers.get("X-Retake-NVIDIA-Judge-Retry-Attempts") || "",10),
    detailGate: headers.get("X-Retake-Detail-Gate") || "",
    detailRegions: headers.get("X-Retake-Detail-Regions") || "",
    regionalEdit: headers.get("X-Retake-Regional-Edit") || "",
    inputPreparation: headers.get("X-Retake-Input-Preparation") || "",
    lowerTexture: headers.get("X-Retake-Lower-Texture") || "",
    referenceAppearance: headers.get("X-Retake-Reference-Appearance"),
    neckStatus: headers.get("X-Retake-Neck-Status") || "",
    neckPixels: Number.parseInt(headers.get("X-Retake-Neck-Pixels") || "",10),
    neckEvidence: headers.get("X-Retake-Neck-Evidence") || "",
    photoBalance: headers.get("X-Retake-Photo-Balance") === "on",
    similarity: parseSimilarity(headers.get("X-Retake-Similarity")),
    before: parseSimilarity(headers.get("X-Retake-Similarity-Before")),
    realFace: headers.get("X-Retake-Real-Face") === "on",
    lowerFace: headers.get("X-Retake-Lower-Face-Transfer") === "on",
    completeIdentity: headers.get("X-Retake-Complete-Identity") === "on",
    jawFocused: headers.get("X-Retake-Jaw-Focused") === "on",
    rimCleanup: headers.get("X-Retake-Rim-Cleanup") === "on",
    upperSeam: headers.get("X-Retake-Upper-Seam") || "",
    upperSeamGain: Number.parseFloat(headers.get("X-Retake-Upper-Seam-Border-Gain") || ""),
    identitySelection: headers.get("X-Retake-Identity-Selection") || "",
    realism: headers.get("X-Retake-Realism") === "on",
    texture: headers.get("X-Retake-Texture-Source") || "average",
    detailScore,
    referenceMedian: parseSimilarity(headers.get("X-Retake-Identity-Photo-Level"))
      ?? parseSimilarity(headers.get("X-Retake-Identity-Median-Similarity")),
    identitySufficient: headers.get("X-Retake-Identity-Sufficient") || "",
    selfFidelity: headers.get("X-Retake-Self-Fidelity") || "",
    ultraSchedule: headers.get("X-Retake-Ultra-Schedule") || "",
    calibrationSamples: Number.parseInt(headers.get("X-Retake-Calibration-Samples") || "", 10),
    ultraDepth: headers.get("X-Retake-Ultra-Depth") || "",
    fineFeatures: headers.get("X-Retake-Fine-Features") || "",
    ultraTiming: headers.get("X-Retake-Ultra-Timing") || "",
    // Measurements only (no image, name or path) for the copied report.
    diagnostics: { ...collectDiagnosticHeaders(headers), ...(shapeSummary ? { "retake-face-shape": shapeSummary } : {}) },
    fineDetail: headers.get("X-Retake-Fine-Detail") || "",
    catchlights: headers.get("X-Retake-Catchlights") || "",
    sclera: headers.get("X-Retake-Sclera") || "",
    ultraRefinements: headers.get("X-Retake-Ultra-Refinements") || "",
    realismFinalists: Number.parseInt(headers.get("X-Retake-Ultra-Realism-Finalists") || "", 10),
    naturalness: parseNaturalness(
      headers.get("X-Retake-Naturalness"), headers.get("X-Retake-Naturalness-Checks")
    ),
    shapeTwin: headers.get("X-Retake-Shape-Twin") || "",
    identityModel: /^[a-z0-9_]{3,40}$/.test(headers.get("X-Retake-Identity-Model") || "")
      ? headers.get("X-Retake-Identity-Model") : ""
  };
}

async function runFaceFusionEdit(options = {}) {
  // Also used as a click handler: only an explicit benchmark flag counts.
  const benchmark = options?.benchmark === true;
  const direct = !benchmark && options?.directPortrait === true;
  const automatic = !benchmark && options?.automatic === true;
  if (state.isSwapping) return;
  if (!state.faceFusionStatus.configured) {
    showToast("Önce bilgisayarındaki FaceFusion servisini başlat.");
    return;
  }
  if (!state.target || !Number.isInteger(state.selectedFaceIndex)) {
    showToast("Önce hedef fotoğrafı ve yüzü seç.");
    return;
  }
  if (state.references.filter((item) => item.status === "ready").length !== MAX_REFERENCE_FACES) {
    showToast(`${MAX_REFERENCE_FACES} referansın tamamı yüklenmeden işlem başlatılamaz.`);
    return;
  }

  const useOpenaiPortrait = !benchmark && state.faceFusionStatus.openaiPortrait === true && elements.openaiPortraitToggle.checked;
  if (direct && (!state.faceFusionStatus.directPortrait || (!useOpenaiPortrait && !state.faceFusionStatus.localPortraitReferences)
      || !state.target.faces[state.selectedFaceIndex]?.mesh)) {
    showToast("Referans portresi için ölçülmüş bir yüz ve kullanılabilir bir düzenleyici gerekli.");
    return;
  }
  const consentTarget = state.target;
  const consentFace = state.selectedFaceIndex;
  const consentBank = state.referenceLoadToken;
  const consentEngine = state.engine;
  const samePortraitJob = () => consentTarget === state.target && consentFace === state.selectedFaceIndex
    && consentBank === state.referenceLoadToken && consentEngine === state.engine;
  const useAngular = !benchmark && state.faceFusionStatus.angularReferences === true && document.getElementById('angularReferenceToggle')?.checked === true;
  const useNvidiaJudge = !direct && isNvidiaJudgeEnabled();
  // A benchmark stays at the seven-minute depth so its results compare.
  const depthOverride = !benchmark && typeof options?.depth === "string" && Object.hasOwn(QUALITY_DEPTHS, options.depth)
    ? options.depth : null;
  const qualityDepth = direct ? "standard" : depthOverride && supportsQualityDepth() ? depthOverride
    : requestedDepth(selectedQualityDepth(), { supported: supportsQualityDepth(), benchmark });
  const ultraDepths = state.faceFusionStatus.ultraDepths;
  const depthText = describeDepthDuration(qualityDepth, ultraDepths);
  const judgeNotice = useNvidiaJudge
    ? " NVIDIA görsel jürisi açık: motor, kimliği eşit en fazla 4 sonuç adayının yüz kırpımını (en çok 512 px) " +
      (state.faceFusionStatus?.nvidiaJudgeDirect ? "bilgisayarındaki NVIDIA anahtarıyla doğrudan" : "Hafize sunucun üzerinden") +
      " NVIDIA'nın barındırılan görsel modellerine gönderir. Jüri yalnız bu adaylardan en doğal görüneni seçer; 25 referans ve tam fotoğraf gönderilmez."
    : "";
  const portraitNotice = useOpenaiPortrait
    ? " OpenAI portresi açık. Motor, fotoğrafta seçtiğin yüzün yakın çevresini ve en fazla dört referans yüz kırpımını kimlik aktarımı için OpenAI Images API’ye bir kez gönderir. Aday elense bile API ücreti doğabilir."
    : "";
  // A benchmark asked for consent once, for all of its photos.
  const localAutopilot = automatic && !state.engine.remote && !useOpenaiPortrait && !useNvidiaJudge;
  const quietStart = !askBeforeRun() && !useOpenaiPortrait;
  const consent = benchmark || localAutopilot || quietStart || await showAppDialog({
    title: direct ? "Referans portresi oluşturulsun mu?" : state.result ? "Yeni bir görünüm oluştur?" : "Yerel düzenlemeyi başlat?",
    message: (state.engine.remote
      ? "Bu işlemde seçili fotoğrafın yüz kırpımı, 25 referansın yüz kırpımları, bunlardan hazırlanan yüz profili ve gerçek doku için en uygun en fazla 6 ek aday kırpımı, şifreli tünel sağlayıcısı (Cloudflare veya Tailscale) üzerinden eşleştirdiğin kendi bilgisayarındaki FaceFusion motoruna gönderilir."
      : "Bu işlemde seçili fotoğrafın yüz kırpımı, 25 referansın yüz kırpımları, bunlardan hazırlanan yüz profili ve gerçek doku için en uygun en fazla 6 ek aday kırpımı bu cihazdaki FaceFusion servisine gönderilir.") + (useAngular ? " 360° açı hafızasından hedef poza en yakın, ayrı ayrı kimlik doğrulamasından geçen en fazla üç yüz kırpımı bu adaylara eklenebilir." : "") + " Tek yüzlü fotoğraflarda, görünür üst boyun ve çene altındaki ten tonu güvenilir biçimde ayrılabiliyorsa yerel olarak dengelenebilir; boyun şekli değiştirilmez." + portraitNotice + judgeNotice +
      (qualityDepth === "standard" ? "" : ` Kalite derinliği: ${depthText}. Motor daha çok ayarı ölçer, kazananın çevresinde ince ayar yapar ve birden fazla finaliste fotogerçekçilik geçişi uygular; kimlik ve doku kontrolleri aynı kalır. Sonucu alabilmek için bu sayfa açık kalmalı (ekranın uyuması engellenir).`),
    confirmLabel: useOpenaiPortrait ? "OpenAI ile devam et" : state.engine.remote ? "Bilgisayarıma gönder" : "Yerel olarak devam et"
  });
  if (!consent || state.isSwapping || !samePortraitJob()) return;
  if (quietStart && !benchmark && !localAutopilot) {
    showToast("Başladı · " + (state.engine.remote ? "eşleşen bilgisayarındaki motor" : "bu bilgisayardaki motor") +
      (useNvidiaJudge ? " · NVIDIA jürisi en iyi adayların yüz kırpımlarına bakacak" : "") +
      (qualityDepth === "standard" ? "" : ` · ${depthText}`) + ". Sayfa açık kalmalı.");
  }
  if (useOpenaiPortrait) elements.openaiPortraitToggle.checked = false;

  state.isSwapping = true;
  updateSwapAvailability();
  // The engine owns the variation schedule for both workflows.
  const variation = 0;
  elements.outputTitle.textContent = direct ? "Referans portresi" : qualityDepth === "standard"
    ? "Ultra-420 · en az 7 dakika kalite araması"
    : `Ultra · ${depthText}`;
  elements.outputStatus.textContent = "Bilgisayarda çalışıyor";
  if (!state.result) {
    elements.outputPlaceholder.hidden = false;
    elements.outputPlaceholder.querySelector("strong").textContent = "Yüz profili hazırlanıyor…";
    elements.outputMessage.textContent = "İlk kullanımda profil hazırlanması biraz zaman alabilir.";
  }

  showWaitStage(direct ? "Referans portresi · yüz ve sahne ışığı eşleştiriliyor" : qualityDepth === "standard"
    ? "Ultra-420 v22 · tam yüz, çene ve sakal referansları karşılaştırılıyor"
    : `Ultra ${depthLabel(qualityDepth)} · 24 ayar, ince ayar ve gerçekçilik finalistleri karşılaştırılıyor`);
  if (direct || qualityDepth !== "standard" || benchmark) startLongJob();

  let generatedUrl = null;
  let resumeJobId = null;
  try {
    const targetSnapshot = state.target;
    const exactReference = await findExactReferenceFile(targetSnapshot.file, state.references);
    if (state.target !== targetSnapshot) throw new Error("Hedef fotoğraf değişti; işlemi yeniden başlat.");
    // All 25 references still build the identity profile. Do not copy the
    // identical target back as the direct photographic reference.
    if(exactReference)setWaitProgress(0,1,"Aynı dosya referans bankasında mevcut; diğer referanslardan yeni yüz ayrıntıları işleniyor…");
    const {
      targetCanvas,
      referenceBlobs,
      exactReferenceIndex,
      referenceWeights,
      appearanceProfileBlob,
      poseDistances,
      faceBounds,
      targetSize,
      headFit,
      jawWarp,
      shapeSummary,
      realFace,
      targetLandmarks,
      crop
    } = await buildLocalFaceFusionInputs(exactReference, useAngular);
    const targetBlob = await canvasToBlob(targetCanvas);

    const form = new FormData();
    form.append("target", targetBlob, "retake-target.png");
    form.append("appearance_profile", appearanceProfileBlob, "retake-25-photo-appearance-profile.png");
    referenceBlobs.forEach((blob, index) => {
      form.append("reference", blob, `retake-reference-${String(index + 1).padStart(2, "0")}.png`);
    });
    const metadata = { referenceWeights, poseDistances, faceBounds, targetSize, headFit, jawWarp, variation, neckHarmonize: Boolean(targetLandmarks) && state.target.faces.filter(face => Array.isArray(face.mesh) && face.mesh.length === 478).length === 1 && !state.target.faces.some(face => !face.mesh && face.confirmed && rectOverlap(face,state.target.faces[state.selectedFaceIndex]) > .1) };
    if (state.faceFusionStatus.directPortrait) metadata.portraitNativeScale = Math.min(1, crop.width / targetSize.width);
    if (direct) metadata.directPortrait = true;
    if (useOpenaiPortrait) metadata.openaiPortrait = true;
    if (exactReferenceIndex >= 0) metadata.exactReferenceIndex = exactReferenceIndex;
    if (benchmark) {
      if (exactReferenceIndex < 0) throw new Error("Öz-test hedefi referans bankasında bulunamadı.");
      metadata.selfTest = true;
    }
    if (useNvidiaJudge) metadata.nvidiaJudge = true;
    // R114: separate opt-in; the depth keeps its meaning.
    if (elements.adaptiveProfileToggle?.checked === true && !direct && !benchmark && !useOpenaiPortrait && !useNvidiaJudge &&
        options?.chain !== "redraw-polish" && supportsQualityDepth() &&
        adaptiveProfileAllowed({supported: state.faceFusionStatus?.adaptiveProfile === true, remote: state.engine.remote === true,
          depth: qualityDepth})) metadata.adaptiveProfile = true;
    if (options?.earlyRecovery === true && elements.adaptiveRecoveryToggle?.checked === true &&
        !state.engine.remote && !direct && !benchmark && !useOpenaiPortrait && !useNvidiaJudge &&
        !askBeforeRun() && ["deep","max"].includes(qualityDepth)) metadata.adaptiveRecovery = true;
    // R48: the target is the local FLUX redraw; the engine does not run FLUX on it again.
    if (options?.chain === "redraw-polish" && !direct && !benchmark) metadata.redrawPolish = true;
    // Only an engine that understands depths gets one (older ones reject nothing, but say nothing either).
    if (supportsQualityDepth()) metadata.qualityDepth = qualityDepth;
    // R154: a confirmed re-run of the same inputs (count of earlier delivered runs).
    if (Number.isInteger(options?.rerun?.attempt) && options.rerun.attempt > 0 && !direct && !benchmark &&
        options?.chain !== "redraw-polish" && state.faceFusionStatus.rerunSeeds === true) {
      metadata.rerunAttempt = Math.min(999, options.rerun.attempt);
    }
    if (targetLandmarks) metadata.targetLandmarks = targetLandmarks;
    // R105: one capture per pick; the self-test benchmark and portrait jobs are never captured.
    const benchmarkSelect = document.getElementById("benchmarkCaseSelect");
    const scenario = !benchmark && !direct && state.faceFusionStatus.benchmarkCatalog ? benchmarkCase(benchmarkSelect?.value) : null;
    if (scenario) { metadata.benchmarkCase = scenario; benchmarkSelect.value = ""; }
    if (realFace) {
      realFace.candidates.forEach((candidate, index) => {
        form.append("real_reference", candidate.blob, `retake-real-reference-${index + 1}.png`);
      });
      metadata.realFace = {
        // Both candidates are compared automatically in Ultra mode.
        // The explicit manual switch still forces full-face-only mode.
        mode: isRealFaceEnabled() ? "full" : "both",
        targetLandmarks: realFace.targetLandmarks,
        references: realFace.candidates.map((candidate) => ({ landmarks: candidate.landmarks, ...(candidate.angular ? {angular:true} : {}) }))
      };
    }
    form.append("metadata", JSON.stringify(metadata));
    // Hash only locally, before the request. Never include these keys in the
    // form or exported diagnostics. A failed hash simply disables comparison.
    const compareContext = await comparisonContext({target:targetSnapshot.file,
      referenceKey:state.referenceSetKey, faceIndex:state.selectedFaceIndex,
      depth:direct ? "portrait" : qualityDepth, judge:useNvidiaJudge, full:isRealFaceEnabled(), benchmark,
      prepared:[targetBlob,appearanceProfileBlob,...referenceBlobs,...(realFace?.candidates||[]).map(c=>c.blob)],metadata});

    setRuntimeStatus("Yerel yüz düzenleme · sonuç hazırlanıyor");

    setWaitProgress(0, 1, "Yüz kırpımları motora gönderiliyor…");
    if ((direct || useOpenaiPortrait) && !samePortraitJob()) throw new Error("Hedef yüz veya motor değişti. Düzenlemeyi yeniden başlat.");
    const jobEngine = { ...state.engine };
    const readEngine = (path, opts = {}) => fetch(jobEngine.origin + path, {
      cache: "no-store", ...opts, headers: engineHeaders(jobEngine, opts.headers || {})
    });
    let response;
    try {
      response = await readEngine("/api/face-swap", { method: "POST", body: form });
    } catch (error) {
      throw new Error("Motor isteğinin kabul edilip edilmediği doğrulanamadı. Yeni işlem başlatmadan önce motorun meşgul olup olmadığını kontrol et.", { cause: error });
    }
    let downloadedBlob = null;
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      throw new Error(payload.error || `FaceFusion işlemi başarısız (HTTP ${response.status}).`);
    }
    if (response.status === 202) {
      const accepted = await response.json();
      if (typeof accepted.job_id !== "string" || !/^[a-zA-Z0-9_-]{8,128}$/.test(accepted.job_id)) throw new Error("Motor geçerli işlem kimliği döndürmedi.");
      if (scenario) showToast(describeBenchmarkCapture(scenario, accepted.benchmark_capture));
      // R152: keep what is needed to put this result back after a refresh.
      if (!direct && !useOpenaiPortrait && !benchmark) {
        resumeJobId = await rememberResume(accepted.job_id, crop, targetSize, targetSnapshot, consentFace);
      }
      await waitForEngineJob(accepted.job_id, accepted.total || 4, readEngine);
      setWaitProgress(1, 1, "Motor tamamladı · sonuç indiriliyor…");
      const downloaded = await readJobWithRetry(
        signal => readEngine("/api/jobs/" + encodeURIComponent(accepted.job_id) + "/result", { signal }),
        readJobResult,
        { timeoutMs: 120_000, onReconnect: () => setWaitProgress(1, 1, "Sonuç hazır · indirme yeniden deneniyor…") }
      );
      response = downloaded.response;
      downloadedBlob = downloaded.blob;
    }
    if (direct && response.headers.get("X-Retake-Edit-Mode") !== "portrait") {
      throw new Error("Motor referans portresi işlemini doğrulamadı. Motoru güncelleyip tekrar başlat.");
    }
    if (!direct && response.headers.get("X-Retake-Ultra") !== "on") {
      throw new Error("Yerel motor Ultra Mod sonucunu doğrulamadı. Motoru güncelleyip tekrar başlat.");
    }
    const completedRounds = Number(response.headers.get("X-Retake-Ultra-Rounds"));
    const attemptedRounds = Number(response.headers.get("X-Retake-Ultra-Attempted"));
    const winnerRound = Number(response.headers.get("X-Retake-Ultra-Winner"));
    const detailScore = parseSimilarity(response.headers.get("X-Retake-Detail-Score"));
    const scores = scoresFromHeaders(response.headers, shapeSummary);
    showProfileHealth(
      response.headers.get("X-Retake-Identity-Median-Similarity"),
      response.headers.get("X-Retake-Identity-Outliers")
    );
    const appliedVariation = Number(response.headers.get("X-Retake-Variation"));
    const variationIndex = Number.isInteger(appliedVariation) &&
      appliedVariation >= 0 && appliedVariation < FACE_VARIATION_LABELS.length
      ? appliedVariation
      : variation;
    const generatedBlob = downloadedBlob || await response.blob();
    if (!generatedBlob.size || !generatedBlob.type.startsWith("image/")) {
      throw new Error("FaceFusion geçerli bir sonuç görseli döndürmedi.");
    }
    const generated = await loadImage(generatedBlob);
    generatedUrl = generated.url;
    const delivered = await applyGeneratedFacePatch(
      generated.image, crop, response.headers.get("X-Retake-Compositing") === "preblended",
      response.headers.get("X-Retake-Alpha-Transport") === "binary", targetSize
    );
    state.nextVariation = 0;
    const portraitLabel = scores.portraitStatus === "accepted" ? "Referans portresi" : "FaceFusion sonucu · portre adayı uygulanmadı";
    const resultLabel = direct ? portraitLabel : (scores.ultraDepth && scores.ultraDepth !== "standard" ? `Ultra ${depthLabel(scores.ultraDepth)}` : "Ultra-420") + " · en iyi sonuç" + (
      Number.isInteger(completedRounds) && completedRounds >= 1
        ? ` (${completedRounds}${Number.isInteger(attemptedRounds) && attemptedRounds >= completedRounds ? "/" + attemptedRounds : ""} doğrulanmış tur)` : ""
    );
    if (delivered.nativeFinish && scores.diagnostics) {
      const finish = delivered.nativeFinish;
      scores.diagnostics["browser-native-finish"] =
        `scale=${finish.scale};sharpen=${finish.sharpen};grain=${finish.resultGrain}>${finish.sourceGrain};added=${finish.addedGrain}`;
    }
    if (scores.diagnostics) {
      scores.diagnostics['browser-png-verification'] = delivered.pngVerified ? 'decoded-visible-pixels-verified' : 'not-verified';
      scores.diagnostics['browser-pixel-scope'] = 'Son PNG: tarayıcı ölçekleme/kompozisyon sonrası; ArcFace puanı motor kırpımına aittir.';
      if (delivered.portraitGeometry) {
        scores.diagnostics['browser-portrait-geometry'] = describePortraitGeometry(delivered.portraitGeometry);
        const expression = describeExpressionChange(delivered.portraitGeometry);
        if (expression) scores.diagnostics['browser-expression-change'] = expression;
      }
      if (delivered.sourcePortraitQuality) scores.diagnostics['browser-source-quality'] = describeSourcePortraitQuality(delivered.sourcePortraitQuality);
      const inputAssessment = currentInputAssessment();
      if (inputAssessment) scores.diagnostics['browser-input-assessment'] = inputAssessment.level + (inputAssessment.reasons.length ? ": " + inputAssessment.reasons.join(",") : "");
      if (typeof options?.route === "string" && /^[a-z0-9:.,-]{1,120}$/.test(options.route)) {
        scores.diagnostics['browser-route'] = options.route;
      }
      if (options?.chain === "redraw-polish") {
        scores.diagnostics['browser-chain'] = "redraw-polish";
        Object.assign(scores.diagnostics, redrawPolishEvidence(options.redrawDiagnostics));
      }
    }
    const qualityComparison = createQualityBaseline(await withComparisonOutput(compareContext, delivered.blob),scores.diagnostics);
    addResult(delivered.blob, resultLabel + (options.redrawDiagnostics?.["browser-redraw-accessories"] ? " · aksesuar kontrolü bekliyor" : ""), {...scores,qualityComparison,faceEdit:delivered.faceEdit,nativeFinish:delivered.nativeFinish,portraitGeometry:delivered.portraitGeometry,sourcePortraitQuality:delivered.sourcePortraitQuality});
    if (!direct) elements.disabledNote.textContent = "Ultra Mod her işlemde yeni adayları karşılaştırır; yalnızca en iyi doğrulanmış fotoğraf gösterilir.";
    // R154: one more delivered run of these inputs on this engine version.
    if (options?.rerun?.key && !direct && !benchmark) {
      rememberRun(options.rerun.key, validQualityRevision(response.headers.get("X-Retake-Quality-Revision")) || state.faceFusionStatus.qualityRevision || "");
    }
    const scoreText = [
      describeSimilarity(scores.similarity, scores.before, scores.referenceMedian),
      describeNaturalness(scores.naturalness)
    ].filter(Boolean).join(" · ");
    showToast(
      (direct ? portraitLabel : "Ultra sonuç hazır") +
      (Number.isInteger(winnerRound) && winnerRound > 0 ? ` · seçilen tur ${winnerRound}` : "") +
      (scoreText ? ` · ${scoreText}` : "") + "." +
      // R126: report-only advice; the swap kept the input's hair.
      (direct ? "" : (h => h ? " " + h : "")(hairRedrawAdvice(response.headers.get("X-Retake-Hair-Match"), options?.route)))
    );
    setRuntimeStatus("Yüz düzenleme tamamlandı · sonuç hazır");
    return { ...scores, winnerRound: Number.isInteger(winnerRound) ? winnerRound : null };
  } catch (error) {
    // The benchmark records the failure in its table and moves on.
    if (benchmark) throw error;
    state.profileIsBuilding = false;
    const cancelled = error?.cancelled === true;
    if (!cancelled && !state.identityProfile?.validCount) {
      updateProfileIndicator({
        title: "Profil hazırlanamadı",
        detail: error?.message || "Yerel profil oluşturma adımı başarısız.",
        progress: 0,
        status: "error"
      });
    }
    if (!cancelled) console.error("Yerel FaceFusion işlemi başarısız:", error);
    if (state.result) {
      elements.outputTitle.textContent = "Önceki sonuç korunuyor";
      elements.outputStatus.textContent = cancelled ? "İptal edildi" : "Yeniden denenebilir";
    } else {
      elements.outputTitle.textContent = cancelled ? "İş iptal edildi" : "İşlem tamamlanamadı";
      elements.outputStatus.textContent = cancelled ? "İptal edildi" : "Hata";
      elements.outputPlaceholder.hidden = false;
      elements.outputPlaceholder.querySelector("strong").textContent = cancelled ? "İş iptal edildi" : "Yüz düzenleme başarısız";
      elements.outputMessage.textContent = error.message || "FaceFusion isteği başarısız oldu.";
      elements.outputStage.classList.remove("has-result");
      elements.outputSymbol.hidden = false;
    }
    showToast(error.message || "FaceFusion yüz değiştirme başarısız.");
    setRuntimeStatus(cancelled ? "FaceFusion · iptal edildi" : "FaceFusion · hata");
  } finally {
    // R152: delivered here or failed here; either way nothing is left to put back.
    forgetResume(resumeJobId);
    if (generatedUrl) URL.revokeObjectURL(generatedUrl);
    endLongJob();
    hideWaitStage();
    state.isSwapping = false;
    updateSwapAvailability();
  }
}

// ---- Self-test benchmark ---------------------------------------------
function updateBenchmarkAvailability(referenceCount) {
  if (!elements.benchmarkStart) return;
  const running = Boolean(state.benchmark?.running);
  const supported = Boolean(state.faceFusionStatus.configured && state.faceFusionStatus.selfTestBenchmark);
  elements.benchmarkStart.disabled = running || !supported || !state.detector || state.isSwapping ||
    state.referencesLoading || referenceCount !== MAX_REFERENCE_FACES;
  elements.benchmarkStop.hidden = !running;
  if (!running && elements.benchmarkStatus && !state.benchmark?.rows) {
    elements.benchmarkStatus.textContent = !state.faceFusionStatus.configured
      ? "Önce bilgisayarındaki motoru başlat."
      : !supported
        ? "Bu motor sürümü öz-testi desteklemiyor: git pull ve update_retake_ultra.ps1 ile güncelle."
        : referenceCount !== MAX_REFERENCE_FACES || state.referencesLoading || !state.detector
          ? "25 referans ve yüz algılama hazır olunca başlatılabilir."
          : "Hazır. Görseller yalnız bu cihaz ile yerel motor arasında kalır.";
  }
}

function formatNumber(value, digits) {
  return Number.isFinite(value) ? value.toFixed(digits).replace(".", ",") : "—";
}

function renderBenchmarkRows(rows) {
  elements.benchmarkResults.hidden = rows.length === 0;
  elements.benchmarkRows.replaceChildren(...rows.map((row) => {
    const tr = document.createElement("tr");
    const cell = (text, className) => {
      const td = document.createElement("td");
      td.textContent = text;
      if (className) td.className = className;
      return td;
    };
    tr.append(cell(`${row.index + 1}. ${row.file || ""}`));
    if (row.error) {
      const td = cell(row.error, "benchmark-error");
      td.colSpan = 5;
      tr.append(td);
      return tr;
    }
    const score = fidelityScore(row.ssim, row.deltaE);
    tr.append(
      cell(formatNumber(row.ssim, 3)), cell(formatNumber(row.deltaE, 1)),
      cell(score === null ? "—" : formatNumber(score, 3)),
      cell(Number.isFinite(row.similarity) ? formatNumber(row.similarity * 100, 1) : "—"),
      cell(row.schedule === "learned-fidelity" ? "öğrenilmiş" : row.schedule === "learned-proxy" ? "öğreniyor" : "varsayılan")
    );
    return tr;
  }));
}

async function runSelfTestBenchmark() {
  if (state.isSwapping || state.benchmark?.running) return;
  if (!state.faceFusionStatus.configured || !state.faceFusionStatus.selfTestBenchmark) {
    showToast("Öz-test için motorun güncel sürümü çalışıyor olmalı.");
    return;
  }
  const items = pickBenchmarkReferences(state.references, Number(elements.benchmarkCount.value));
  if (items.length === 0) {
    showToast("Kıyaslama için hazır referans fotoğrafı yok.");
    return;
  }
  const judgeNotice = isNvidiaJudgeEnabled()
    ? " NVIDIA görsel jürisi açık olduğu için her testte en fazla 4 sonuç adayının yüz kırpımı Hafize üzerinden NVIDIA'ya da gönderilir."
    : "";
  const consent = await showAppDialog({
    title: "Öz-test kıyaslaması başlatılsın mı?",
    message: `${items.length} referans fotoğrafın sırayla hedef yapılıp her biri için Ultra çalıştırılır (her biri en az 7 dakika). Her testte o fotoğraf kimlik kaynaklarından tamamen çıkarılır; sonuç orijinal yüze karşı ölçülür ve motor hangi ayarların en doğal göründüğünü bu bilgisayarda öğrenir (yalnız sayılar saklanır). Görseller bu cihaz ile ${state.engine.remote ? "eşleştirdiğin bilgisayardaki" : "bu bilgisayardaki"} motor arasında kalır.` + judgeNotice,
    confirmLabel: "Kıyaslamayı başlat"
  });
  if (!consent) return;
  state.benchmark = { running: true, stop: false, rows: [] };
  updateSwapAvailability();
  renderBenchmarkRows([]);
  elements.benchmarkDownload.hidden = true;
  elements.benchmarkSummary.textContent = "";
  try {
    const rows = await runBenchmark({
      items,
      shouldStop: () => Boolean(state.benchmark?.stop),
      onProgress: ({ position, total, file, rows: done }) => {
        renderBenchmarkRows(done);
        elements.benchmarkStatus.textContent = file
          ? `Test ${position + 1}/${total}: ${file} · Ultra çalışıyor…`
          : "Kıyaslama tamamlandı.";
        elements.benchmarkSummaryNote.textContent = file ? `${position + 1}/${total}` : "Tamamlandı";
      },
      runOne: async (item, index) => {
        const file = new File([item.blob], item.file || `referans-${index + 1}.jpg`, { type: item.blob.type || "image/jpeg" });
        await setTargetPhoto(file);
        if (!state.target || state.target.file !== file) throw new Error("Fotoğraf hedef olarak yüklenemedi.");
        if (state.target.faces.length !== 1) throw new Error(`${state.target.faces.length} yüz algılandı; öz-test için tek yüz gerekir.`);
        selectTargetFace(0);
        // Keep the internal benchmark from triggering the normal autopilot
        // when its final availability refresh runs.
        state.autoRunTargetToken = state.targetLoadToken;
        const result = await runFaceFusionEdit({ benchmark: true });
        if (!result) throw new Error("İşlem başlatılamadı.");
        return result;
      }
    });
    const summary = summarizeBenchmark(rows);
    state.benchmark = { running: false, rows, report: buildBenchmarkReport(rows, { engineModel: "retake_hybrid_25_reference_ultra_v22" }) };
    renderBenchmarkRows(rows);
    elements.benchmarkSummary.textContent = summary.measured
      ? `Ortalama: SSIM ${formatNumber(summary.meanSsim, 3)} · ΔE ${formatNumber(summary.meanDeltaE, 1)} · doğallık ${formatNumber(summary.meanFidelity, 3)} (${summary.measured} ölçüm${summary.failed ? `, ${summary.failed} hata` : ""}). Aynı fotoğrafın JPEG yeniden kaydı ≈ 0,97 / 1,3 / 0,94.`
      : "Ölçüm alınamadı; tablodaki hata nedenlerine bak.";
    elements.benchmarkDownload.hidden = rows.length === 0;
    elements.benchmarkStatus.textContent = state.benchmark.rows.length < items.length
      ? "Kıyaslama durduruldu. Toplanan ölçümler motorun öğrenmesine eklendi."
      : "Kıyaslama tamamlandı. Motor sonraki işlemlerde en doğal ölçülen ayarları önce dener.";
  } catch (error) {
    state.benchmark = { running: false, rows: state.benchmark?.rows || [] };
    elements.benchmarkStatus.textContent = "Kıyaslama durdu: " + (error?.message || "bilinmeyen hata");
  } finally {
    if (state.benchmark) state.benchmark.running = false;
    updateSwapAvailability();
  }
}

function downloadBenchmarkReport() {
  const report = state.benchmark?.report;
  if (!report) return;
  const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `retake-oz-test-${new Date().toISOString().slice(0, 16).replace(/[:T]/g, "-")}.json`;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// One text with this result's measurements and the engine's state, to paste
// into a chat. Clipboard first; a .txt download when the clipboard refuses.
async function copyDiagnostics() {
  const item = state.result;
  if (!item?.diagnostics) return;
  let health = null;
  try {
    const response = await engineFetch("/health", { headers: { Accept: "application/json" }, signal: AbortSignal.timeout?.(4000) });
    if (response.ok) health = await response.json();
  } catch { /* the engine may be off: the result's own headers still help */ }
  const report = buildDiagnosticReport({
    headers: item.diagnostics, health, depth: item.diagnostics["x-retake-ultra-depth"] || "", appVersion: WEB_QUALITY_REVISION
  });
  const comparison=compareQualityBaseline(getQualityBaseline(),item.qualityComparison);
  const reportWithComparison=comparison?report+"\n\n"+comparison:report;
  try {
    await navigator.clipboard.writeText(reportWithComparison);
    showToast("Tanı raporu kopyalandı — sohbete yapıştırabilirsin (görsel içermez).");
  } catch {
    const url = URL.createObjectURL(new Blob([reportWithComparison], { type: "text/plain;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "retake-tani-raporu.txt";
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
    showToast("Pano kullanılamadı; tanı raporu .txt olarak indirildi.");
  }
}

async function downloadResult() {
  if (!state.result || !state.target) return;
  try {
    const file = await buildExportFile();
    const url = URL.createObjectURL(file);
    const link = document.createElement("a");
    link.href = url;
    link.download = file.name;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
  } catch (error) {
    showToast(error.message || "Sonuç kaydedilemedi.");
  }
}

async function shareResult() {
  if (!state.result || !state.target) return;
  try {
    const file = await buildExportFile();
    if (!navigator.canShare?.({ files: [file] })) {
      showToast("Bu cihaz dosya paylaşımını desteklemiyor; Sonucu indir düğmesini kullan.");
      return;
    }
    await navigator.share({ files: [file], title: "Retake" });
  } catch (error) {
    if (error?.name !== "AbortError") showToast(error.message || "Paylaşım başlatılamadı.");
  }
}

function applyEngineSettings(settings) {
  state.engine = { origin: settings.origin, remote: settings.remote, token: settings.token };
  elements.engineAddress.value = settings.remote ? settings.origin : "";
  elements.engineToken.value = settings.token;
}

async function saveEngineForm(event) {
  event.preventDefault();
  if (state.isSwapping) return;
  const settings = resolveEngineSettings(elements.engineAddress.value, elements.engineToken.value);
  if (!settings.ok) {
    elements.engineFormStatus.textContent = settings.reason;
    return;
  }
  applyEngineSettings(settings);
  const stored = saveEngineSettings(window.localStorage, settings);
  elements.engineFormStatus.textContent = "Bağlanılıyor…";
  await checkFaceFusionStatus();
  elements.engineFormStatus.textContent = state.faceFusionStatus.configured
    ? "Motor hazır." + (stored ? "" : " Ayar bu oturum için geçerli; tarayıcı kalıcı saklamaya izin vermedi.")
    : state.faceFusionStatus.message;
}

async function resetEngineForm() {
  if (state.isSwapping) return;
  elements.engineAddress.value = "";
  elements.engineToken.value = "";
  const settings = resolveEngineSettings("", "");
  applyEngineSettings(settings);
  saveEngineSettings(window.localStorage, settings);
  await checkFaceFusionStatus();
  elements.engineFormStatus.textContent = "Bu bilgisayardaki motor kullanılacak.";
}

function initializeEngineSettings() {
  let storage = null;
  try {
    storage = window.localStorage;
  } catch {
    // Private mode: pairing still works for this session.
  }
  applyEngineSettings(loadEngineSettings(storage));
  elements.engineForm.addEventListener("submit", saveEngineForm);
  elements.engineReset.addEventListener("click", resetEngineForm);
  elements.compareRange.addEventListener("input", updateResultView);
  elements.strengthRange.addEventListener("input", updateResultView);
  restoreRealFacePreference();
  restoreNvidiaJudgePreference();
  restoreQualityDepthPreference();
  elements.shareButton.addEventListener("click", shareResult);
  elements.diagnosticsButton?.addEventListener("click", copyDiagnostics);
  elements.baselineSave?.addEventListener("click", saveQualityBaseline);
  elements.baselineClear?.addEventListener("click", clearQualityBaseline);
  elements.shareButton.hidden = typeof navigator.share !== "function" || typeof navigator.canShare !== "function";
  // When the app comes back to the foreground (phone unlocked, tab restored)
  // re-check the engine instead of showing a stale status.
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && !state.isSwapping) checkFaceFusionStatus();
  });
}

async function initializeDetector() {
  setRuntimeStatus("Yüz algılama modeli yükleniyor…");
  try {
    const vision = await FilesetResolver.forVisionTasks(
      "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.2.2/wasm"
    );
    state.vision = vision;
    const options = {
      baseOptions: { modelAssetPath: MODEL_URL, delegate: "GPU" },
      runningMode: "IMAGE",
      numFaces: 20,
      minFaceDetectionConfidence: 0.5,
      minFacePresenceConfidence: 0.5,
      minTrackingConfidence: 0.5
    };

    try {
      state.detector = await FaceLandmarker.createFromOptions(vision, options);
    } catch (gpuError) {
      console.info("GPU yüz algılama kullanılamadı; CPU deneniyor.", gpuError);
      options.baseOptions.delegate = "CPU";
      state.detector = await FaceLandmarker.createFromOptions(vision, options);
    }

    if (state.target) {
      state.target.faces = await detectFaces(state.target.image);
      state.selectedFaceIndex = state.target.faces.length > 0 ? 0 : null;
      clearResult();
      elements.targetMeta.textContent =
        state.target.image.naturalWidth + " × " + state.target.image.naturalHeight + " px · " +
        formatBytes(state.target.file.size) + " · " +
        (state.target.faces.length === 0 ? "Fotoğrafta yüz bulunamadı." : state.target.faces.length + " yüz algılandı.");
      drawTargetPreview();
      renderFaceChips();
    }
    setRuntimeStatus("Yüz algılama hazır · Yerel yüz tespiti");
    renderReferences();
    updateSwapAvailability();
  } catch (error) {
    console.error("MediaPipe başlatılamadı:", error);
    elements.engineTitle.textContent = "Yüz algılama motoru yüklenemedi";
    elements.engineDescription.textContent =
      "Yüz algılama modeli yüklenemedi. İnternet bağlantısını kontrol edip sayfayı yenile.";
    setRuntimeStatus("Yüz algılama başlatılamadı");
    updateSwapAvailability();
    showToast("Yüz algılama modeli yüklenemedi. İnternet bağlantısını kontrol et.");
  }
}

function initializeTheme() {
  let theme = "dark";
  try {
    const saved = localStorage.getItem("retake-theme");
    if (saved === "light" || saved === "dark") theme = saved;
    else if (window.matchMedia?.("(prefers-color-scheme: light)").matches) theme = "light";
  } catch {
    // Theme persistence is optional.
  }
  document.documentElement.dataset.theme = theme;
  updateThemeButton();
}

function updateThemeButton() {
  const light = document.documentElement.dataset.theme === "light";
  elements.themeButton.setAttribute("aria-label", light ? "Koyu temaya geç" : "Açık temaya geç");
  elements.themeButton.title = light ? "Koyu tema" : "Açık tema";
  const themeColor = document.querySelector('meta[name="theme-color"]');
  if (themeColor) themeColor.content = light ? "#ebe8e2" : "#0e0d0c";
}

function toggleTheme() {
  const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
  document.documentElement.dataset.theme = next;
  try {
    localStorage.setItem("retake-theme", next);
  } catch {
    // Theme still changes for this session.
  }
  updateThemeButton();
  stones.hero?.refreshTheme();
  stones.wait?.refreshTheme();
}

function initializeInteractions() {
  elements.targetInput.addEventListener("change", async (event) => {
    const file = event.target.files?.[0];
    if (file) await setTargetPhoto(file);
    event.target.value = "";
  });

  elements.targetDropzone.addEventListener("click", (event) => {
    if (state.isSwapping || state.targetLoading) return;
    if (event.target === elements.targetCanvas || event.target.closest(".preview-hint")) return;
    elements.targetInput.click();
  });
  elements.targetDropzone.addEventListener("keydown", (event) => {
    if (state.isSwapping || state.targetLoading) return;
    if (event.target !== elements.targetDropzone) return;
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      elements.targetInput.click();
    }
  });

  ["dragenter", "dragover"].forEach((eventName) => {
    elements.targetDropzone.addEventListener(eventName, (event) => {
      if (state.isSwapping || state.targetLoading) return;
      event.preventDefault();
      elements.targetDropzone.classList.add("drag-over");
    });
  });
  ["dragleave", "drop"].forEach((eventName) => {
    elements.targetDropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      elements.targetDropzone.classList.remove("drag-over");
    });
  });
  elements.targetDropzone.addEventListener("drop", async (event) => {
    if (state.isSwapping || state.targetLoading) return;
    const file = event.dataTransfer?.files?.[0];
    if (file) await setTargetPhoto(file);
  });

  elements.targetCanvas.addEventListener("click", (event) => {
    if (!state.target || state.target.faces.length === 0) return;
    const rect = elements.targetCanvas.getBoundingClientRect();
    const x = (event.clientX - rect.left) / rect.width;
    const y = (event.clientY - rect.top) / rect.height;
    const candidates = state.target.faces
      .map((face, index) => ({ face, index }))
      .filter(({ face }) => x >= face.x && x <= face.x + face.width && y >= face.y && y <= face.y + face.height)
      .sort((a, b) => (a.face.width * a.face.height) - (b.face.width * b.face.height));
    if (candidates[0]) selectTargetFace(candidates[0].index);
  });

  elements.clearTarget.addEventListener("click", clearTargetPhoto);
  elements.reloadReferences.addEventListener("click", () => loadLocalReferences({ force: true }));
  elements.clearReferences.addEventListener("click", clearReferenceData);
  elements.chooseReferences.addEventListener("click", () => elements.referencesInput.click());
  elements.referencesInput.addEventListener("change", async () => {
    await loadUserReferences(Array.from(elements.referencesInput.files || []));
    elements.referencesInput.value = "";
  });
  elements.swapButton.addEventListener("click", () => runPrimaryEdit());
  restoreEditMethod();
  restoreAskBeforeRun();
  elements.directPortraitButton.addEventListener("click", () => runFaceFusionEdit({ directPortrait: true }));
  elements.generativeButton.addEventListener("click", () => runGenerativeEdit());
  for (const control of [elements.generativeProvider, elements.generativeCandidates, elements.generativeSize, elements.generativeEyewear, elements.generativeHat, elements.generativeEarrings].filter(Boolean)) {
    control.addEventListener("change", updateSwapAvailability);
  }
  elements.useResultAsTargetButton.addEventListener("click", async () => {
    const item = state.result;
    if (!item?.generative || state.isSwapping || state.targetLoading) return;
    await setTargetPhoto(new File([item.blob], "retake-yeniden-uretim-" + Date.now() + ".png", { type: "image/png" }));
    showToast("Yeniden üretilen görünüm hedef fotoğraf oldu. İstersen yüzü seçip Retake ile kimliği cilalayabilirsin.");
  });
  elements.openaiPortraitToggle.addEventListener("change", updateSwapAvailability);
  elements.benchmarkStart?.addEventListener("click", runSelfTestBenchmark);
  elements.benchmarkStop?.addEventListener("click", () => {
    if (!state.benchmark?.running) return;
    state.benchmark.stop = true;
    elements.benchmarkStatus.textContent = "Çalışan test bitince kıyaslama duracak.";
  });
  elements.benchmarkDownload?.addEventListener("click", downloadBenchmarkReport);
  elements.downloadButton.addEventListener("click", downloadResult);
  elements.themeButton.addEventListener("click", toggleTheme);
  elements.appDialog.addEventListener("close", () => {
    const resolve = state.dialogResolve;
    state.dialogResolve = null;
    resolve?.(elements.appDialog.returnValue === "confirm");
  });

  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();
    state.installPrompt = event;
    elements.installButton.hidden = false;
  });
  elements.installButton.addEventListener("click", async () => {
    if (!state.installPrompt) return;
    state.installPrompt.prompt();
    await state.installPrompt.userChoice;
    state.installPrompt = null;
    elements.installButton.hidden = true;
  });

  window.addEventListener("pagehide", (event) => {
    if (event.persisted) return;
    if (state.target?.url) URL.revokeObjectURL(state.target.url);
    state.results.forEach((item) => URL.revokeObjectURL(item.url));
    state.references.forEach((item) => {
      if (item.url) URL.revokeObjectURL(item.url);
    });
    state.detector?.close();
    state.referenceDetector?.close();
    state.referenceDetectorFull?.close();
  });
}

const HEAVY_INIT_DELAY_MS = 2600;

function whenPageSettled(delayMs) {
  return new Promise((resolve) => {
    let done = false;
    const go = () => {
      if (done) return;
      done = true;
      window.clearTimeout(timer);
      document.removeEventListener("pointerdown", onIntent, true);
      document.removeEventListener("keydown", onIntent, true);
      document.removeEventListener("dragenter", onIntent, true);
      resolve();
    };
    const onIntent = (event) => {
      // Playing with the sculpture is not a reason to start loading.
      if (event.target?.closest?.(".sculpture-host")) return;
      go();
    };
    const timer = window.setTimeout(() => {
      if ("requestIdleCallback" in window) window.requestIdleCallback(go, { timeout: 1500 });
      else go();
    }, delayMs);
    document.addEventListener("pointerdown", onIntent, true);
    document.addEventListener("keydown", onIntent, true);
    document.addEventListener("dragenter", onIntent, true);
  });
}

async function initializeApp() {
  initializeTheme();
  initializeInteractions();
  initializeStones();
  initializeEngineSettings();
  initializeHoldToCompare();
  initializeInspector();
  initializeHistoryKeeper();
  initializeTouchUp();
  initializeEngineCentre();

  // The sculpture's opening animation gets the first seconds to itself; the
  // heavy work (face model, 25 reference photos) starts once the page is
  // idle, or straight away when the user reaches for a photo.
  state.referencesLoading = true;
  updateSwapAvailability();
  const engineCheck = checkFaceFusionStatus().then(checkOrphanJob).then(checkResumeJob);
  // R142: leaving or refreshing while a job runs loses its result; ask first.
  window.addEventListener("beforeunload", (event) => {
    if (!state.activeJobId) return;
    event.preventDefault();
    event.returnValue = "";
  });
  await whenPageSettled(HEAVY_INIT_DELAY_MS);
  await Promise.allSettled([
    // Skip the default pool if the user already started loading their own.
    state.referenceLoadToken === 0 ? loadLocalReferences() : Promise.resolve(0),
    initializeDetector(),
    engineCheck
  ]);

  const loaded = state.references.filter((reference) => reference.status === "ready").length;
  setRuntimeStatus(
    (state.detector ? "Yüz algılama hazır" : "Yüz algılama kullanılamıyor") +
    " · Yerel referans: " + loaded + " / " + MAX_REFERENCE_FACES
  );
  updateSwapAvailability();

  if ("serviceWorker" in navigator && window.isSecureContext) {
    navigator.serviceWorker.register("./sw.js").catch((error) => {
      console.info("Service worker kurulamadı; uygulama çevrimiçi kullanılabilir.", error);
    });
  }
}

initializeApp();

function getQualityBaseline() {
  try { return readQualityBaseline(window.localStorage); } catch { return null; }
}

function updateQualityBaseline() {
  if (!elements.baselineSave || !elements.baselineClear || !elements.baselineStatus) return;
  const baseline=getQualityBaseline(), current=state.result?.qualityComparison;
  elements.baselineSave.disabled=!current||state.isSwapping;
  elements.baselineClear.disabled=!baseline||state.isSwapping;
  elements.baselineStatus.textContent=baseline
    ? (current?compareQualityBaseline(baseline,current):"Yerel ölçüm kaydı var; aynı fotoğraf ve ayarlarla yeni sonuç üret.")
    : "İstersen bu sonucu yerel kıyas ölçütü olarak kaydet. Görsel kaydedilmez.";
}

function saveQualityBaseline() {
  const current=state.result?.qualityComparison;
  if(!current||state.isSwapping)return;
  try {
    window.localStorage.setItem(QUALITY_BASELINE_KEY,JSON.stringify(current));
    showToast("Bu sonucun ölçümleri bu tarayıcıya kıyas ölçütü olarak kaydedildi.");
  } catch { showToast("Tarayıcı yerel ölçüm kaydına izin vermedi."); }
  updateQualityBaseline();
}

function clearQualityBaseline() {
  if(state.isSwapping)return;
  try {
    window.localStorage.removeItem(QUALITY_BASELINE_KEY);
    showToast("Yerel kıyas ölçütü silindi.");
  } catch { showToast("Yerel kıyas ölçütü silinemedi."); }
  updateQualityBaseline();
}
