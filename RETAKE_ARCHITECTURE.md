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
