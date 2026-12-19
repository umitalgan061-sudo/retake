# Retake — mimari

## Bileşenler

```
Tarayıcı / PWA (Firebase Hosting, statik)            Kullanıcının Windows PC'si (RTX A4000)
 index.html, app.js, src/*.js, sw.js                  tools/facefusion_local_server.py  (HTTP, 127.0.0.1)
  ├─ MediaPipe yüz algılama (cihazda)                  ├─ Origin + Host + X-Retake-Token eşleştirme
  ├─ 25 referans (IndexedDB / Cache Storage)           ├─ FaceFusion 3.9.2 (HyperSwap 1b / AlphaFace, XSeg, BiSeNet)
  ├─ hedef yüz seçimi, kırpım, çene/kafa geometrisi    ├─ ArcFace kimlik ölçümü (kalıcı scorer)
  ├─ tanı raporu (src/diagnostics.js)                  ├─ Ultra/Max arama (tools/ultra_*.py)
  └─ sonuç kurtarma (src/job-delivery.js) ── HTTP ──▶  ├─ bitiş: ton, gren, kontur, ince bölgeler, boyun
                                                       ├─ gerçekçilik işçisi (SD1.5 + IP-Adapter FaceID, isteğe bağlı kişisel LoRA)
                                                       ├─ yönetilen FLUX.2 Klein 4B (yeniden çizim)
                                                       ├─ sonuç deposu (job_result_store), olay günlüğü
                                                       ├─ R53 fotoğraf analiz profili + işlem planı (gölge mod)
                                                       └─ doğrulanmış otomatik güncelleme (retake_auto_update)
Hafize / NVIDIA (isteğe bağlı, işlem bazlı onay)      Native iOS (SwiftUI) — çevrimdışı; gerçek inference yok
 functions/ (Firebase), worker/ (Cloudflare) vekilleri
```

## Veri akışı (bir iş)

1. Tarayıcı hedef fotoğrafı bellekte tutar, yüzü seçtirir, kırpımı ve 25 referansı
   eşleştirilmiş yerel motora gönderir (`/face-swap` multipart).
2. Motor kırpımı doğrular, kimlik merkezini (ArcFace) hesaplar; R53 hedef kırpımın fotoğraf
   profilini ve önerilen planı üretir (yalnız rapor: `X-Retake-Photo-Profile`, `X-Retake-Plan`).
3. Kalite derinliğine göre aday üretilir; her aday orijinal hedef + 25 referanstan başlar.
4. Kapılar: kimlik, bölgesel ayrıntı, kenar/kontur, gerçeklik, kafa ölçeği, maske dışı eşitlik.
5. Kazanan kayıpsız PNG olarak döner; başlıklar (`X-Retake-*`) her kararın nedenini taşır.
6. Tarayıcı sonucu tam çözünürlüklü orijinale maskeyle yapıştırır ve rapor üretir.

## Sürüm bileşenleri

| Bileşen | Nerede |
| --- | --- |
| Web kabuğu | `sw.js` `SHELL_CACHE` (`retake-shell-vNN`) |
| Kalite hattı | `QUALITY_PIPELINE_REVISION` (motor) = `EXPECTED_QUALITY_REVISION` (web) |
| Yerel motor | git commit SHA (`/health`), otomatik güncelleme durumu |
| Kişisel LoRA | `personal_lora_policy.py` modu (`off/trial/active`), `/health` |
| Referans bankası | `reference-faces/manifest.json`, `head-references/**/manifest.json` |
| Yayın politikası | `tools/publish_policy.json` |
| Yayın parmak izi | canlı `retake-release.json` (R51.1) |
| Analiz profili sözleşmesi | `tools/image_intelligence.py` `PROFILE_VERSION` (R53) |

## Güvenlik sınırları

- Hosting: yalnız allowlist + git-izli + GPS'siz + sırsız dosyalar (`tools/publish_guard.py`).
- Motor: yalnız localhost, izinli Origin/Host, sabit zamanlı jeton karşılaştırması.
- Harici sağlayıcı: yalnız işlem bazlı kullanıcı onayıyla, 512 px yüz kırpımı.

## Ultra arama içindeki karar katmanları (R102–R124 durumu)

Kazanan seçimi `prefer_ultra_candidate` (kimlik önce, `IDENTITY_BAND` 0.010) ile yapılır. Üstüne eklenen katmanlar ve varsayılan durumları:

| Katman | Modül | Varsayılan |
| --- | --- | --- |
| R106 çok amaçlı skor (kimlik + anatomi/görünüm vetoları) | `tools/quality_objectives.py` | Gölge (yalnız `X-Retake-Multi-Objective`) |
| R110 sahne ışığı profili | `tools/photo_naturalness.py` | Gölge (`X-Retake-Scene-Light`) |
| R119 öz düzeltme yürütücüsü | `tools/self_correction.py` | Bayrak, kapalı |
| R120 bakış, R121 dudak/diş tonu, R122 sakal onarımı | `tools/retake_appearance.py` ve ilgili modüller | Bayrak, kapalı |
| R123 sahneye uyarlanmış ten tonu | `photo_naturalness.scene_tone_settings` | `RETAKE_SCENE_TONE=1`, kapalı |
| R124 önce anatomi (ölçülmüş anatomi vetosu az olan aday, kimlik bandı içindeyse kazanır) | `tools/identity_method.py` | `RETAKE_ANATOMY_FIRST=1`, kapalı; `X-Retake-Identity-Method` her zaman gölge rapor |
| R146 entegrasyon denetimi | `tests/test_r146_integration_audit.py` | Açılmayan motor başlıkları `UNEXPOSED_BY_DESIGN` listesinde; yeni başlık bilinçli karar ister |
| R145 güvenilirlik matrisi | `retake_full_validation.reliability_matrix` | 12 durum, `/health` + yerel denetimler; gözlenemeyen durum tamam sayılmaz |
| R144 güncellemede düşük disk | `retake_auto_update.check_once` `low-disk` | 1024 MB altında betik çalışmaz, commit suçlanmaz; web v139 |
| R143 model bütünlüğü | `tools/model_integrity.py` + `facefusion_local_server.start_model_integrity_check` + `describeModels` | `RETAKE_MODEL_INTEGRITY` (varsayılan açık, yalnız rapor), motor r135, web v138 |
| R142 yarım kalan iş | `src/job-delivery.js` `parsePendingJob`/`orphanJobState` + `app.js` `checkOrphanJob` | `sessionStorage` `retake-pending-job-v1` (yalnız kimlik/tür/zaman), `beforeunload`, iptal ucu; web v137 |
| R141 düşük disk koruması | `facefusion_local_server.low_disk_refusal` + `src/engine-status.js` `describeDisk` | `RETAKE_MIN_FREE_DISK_MB` (varsayılan 2048), 507 GPU kilidinden önce, motor r134, web v136 |
| R140 kalite kontrol merkezi | `src/qc-centre.js` + `app.js` `renderQcCentre` | Sonuç başlıkları ve tarayıcı maske denetimi; ölçülmeyen "ölçülmedi"; web v135 |
| R139 motor/GPU durum merkezi | `src/engine-status.js` + `app.js` `renderEngineCentre` | Yalnız mevcut `/health`; ölçülmeyen alan "ölçülmedi"; web v134 |
| R138 bölgesel düzeltme | `src/touch-up.js` + `app.js` `openTouchUp`/`saveTouchUp` | Yalnız tarayıcı; önizleme maskesi (≤1024 px) tam çözünürlüğe büyütülür; yeni görünüm, kaynak korunur; web v133 |
| R137 iş iptali | `facefusion_local_server.JobCancelled` / `_cancel_job` / `src/job-delivery.js` `cancelState` | Bayrak yok (yalnız kullanıcı isteyince), `POST /api/jobs/<id>/cancel`, `/health` `job_cancel`, motor r133, web v132 |
| R136 isteğe bağlı kalıcı görünüm geçmişi | `src/result-history.js` / `app.js` `initializeHistoryKeeper` | `retake-keep-history-v1` (varsayılan kapalı), IndexedDB `retake-private-result-history`, web v131 |
| R135 aday karşılaştırma ve yan yana düzen | `src/studio.js` `compareChoices`/`inspectorStrength` / `app.js` `bindInspectorSurface` | Bayrak yok (yalnız görünüm), web v130 |
| R134 sonuç inceleme penceresi ve favoriler | `src/studio.js` / `app.js` `initializeInspector` | Bayrak yok (yalnız görünüm; piksel değişmez), web v129 |
| R133 kalibrasyon bağımsız testi ve yedekli sıfırlama | `ultra_calibration.holdout_status` / `CalibrationStore.reset` | Bayrak yok (gölge); `X-Retake-Calibration-Holdout`, `POST /api/calibration/reset` |
| R132 çalışma koşulları (bayrak, model, tohum) | `benchmark_catalog.run_conditions` / `condition_changes` | Bayrak yok; `run.json` `conditions` |
| R130 düzenleme yolları haritası (yalnız rapor) | `model_orchestrator.summary` | Bayrak yok; `/health` `orchestration` |
| R129 bölge bazlı öz düzeltme (bölge başına tek tur, komşu koruması, süre bütçesi) | `self_correction.executable_retries`, `side_regressed` | `RETAKE_SELF_CORRECTION=1` + `RETAKE_SELF_CORRECTION_REGIONS=1`, kapalı; `RETAKE_SELF_CORRECTION_BUDGET_S` |
| R128 ifade kilidi (ölçülen ağız durumu + bakış, yerel yeniden çizim istemi) | `generative_portrait.expression_clause` | `RETAKE_REDRAW_EXPRESSION_LOCK=1`, kapalı; `X-Retake-Redraw-Expression-Lock` her zaman rapor |
| R128 onarımların kimlik etkisi (yalnız rapor) | `restoration_identity_header` | Bayrak yok; `X-Retake-Restoration-Identity` |
| R127 gözlük kalıntısı ikinci bakışı (R73 şerit ölçümünden aday kararı; yalnız etiket/tanı) | `src/generative.js` `eyewearResidue` | Bayrak yok, seçim değişmez; `browser-redraw-eyewear-residue` |
| R126 saç uyumu (girişten kalan saç referanslara benziyor mu; yalnız öneri) | `tools/hair_match.py` | Bayrak yok, karar değiştirmez; `X-Retake-Hair-Match` her zaman rapor |
| R125 fotoğrafa göre referans ağırlıkları (netlik, pozlama, ışık uyumu) | `tools/reference_quality.py` | `RETAKE_REFERENCE_WEIGHTS=1`, kapalı; `X-Retake-Reference-Quality` her zaman gölge rapor |

Her katman yalnız ölçülmüş değerle karar verir; ölçülmeyen alan "ölçülmedi" kalır ve kazananı değiştirmez.

## Yerel doğrulama zinciri (R132)

`tools/retake_full_validation.ps1` → `tools/retake_full_validation.py` → mevcut `retake_doctor.collect` (motor, GPU, disk, paketler, site) + sürüm katmanları + model CRC32 + `benchmark_catalog` (21 senaryo) + isteğe bağlı `retake_benchmark.run`. Rapor `~/.retake/validation/<zaman>/rapor.json|html`; fotoğraf, yol, dosya adı içermez ve hiçbir yere gönderilmez.
