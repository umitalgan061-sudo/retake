# Retake kalite hattı — uygulananlar ve sınırlar

## Uygulananlar

- 25/25 referans zorunluluğu; FaceLandmarker ve BlazeFace kısa/tam menzil fallback algılama.
- FaceFusion 3.9.2 XSeg/BiSeNet semantik yüz ve örtülme maskeleri.
- Yerel FaceFusion ArcFace ONNX ile 25 crop için medoid/medyan tutarlılık taraması. Aykırı fotoğraflar raporlanır, kimlik oyları 1'e düşürülür; görünüm havuzundan sessizce silinmez.
- Pixel boost ilk denemesi 1024x1024, bellek hatasında 768x768 ve sonra 512x512.
- UniFace alt yüz high-frequency detay aktarımı düşük güçlü; AlphaFace kimlik geometrisi baskın.
- Near-no-op koruması: neredeyse değişmeyen çıktı yüz değişimi gibi sunulmaz.
- GFPGAN 1.4 opsiyonel, %25 blend, varsayılan kapalı.
- Dikişsiz birleştirme: kenar ton farkının harmonik (Poisson benzeri) düzeltmesi, Laplacian çok bantlı harmanlama, netlik/gren eşitleme (`tools/retake_compositing.py`).
- Kafa oranı oturtma: 25 referansın yüz oranına göre kafayı yumuşak sönümlü çarpıtmayla uzatma/kısaltma/genişletme/daraltma.
- Hedef kırpımın yeniden örneklemesiz gönderimi (1024–2048 px) ve iki aşamalı hedef yüz algılama.

## Henüz entegre edilmeyenler

- LivePortrait göz/dudak retargeting: sabit görsel retarget API'si ayrı post-stage olarak kalibre edilmeli. Video akışındaki eye/lip flag'leri WIP olduğundan etkinleştirilmez.
- ControlNet/IP-Adapter diffusion harmonization: model lisansları, VRAM maliyeti ve kimlik kayması değerlendirilmeden varsayılan hatta eklenmez.
- Native iOS Core ML inference: mevcut web akışı Windows CUDA yerel servisine bağlı; native iOS ayrı model dönüştürme, tensor adapter, compositing ve cihaz testi gerektirir.

## Kalibrasyon notları

Dikişsiz birleştirme ve kafa oturtma sentetik görüntülerle birim testinden ve sahte motorla uçtan uca tarayıcı testinden geçti; gerçek FaceFusion/CUDA çıktısıyla ton düzeltme gücü (`HARMONIZE_STRENGTH`), kenar payı (`RIM_INSET_RATIO`) ve kafa oturtma sönümü (`estimateHeadFit` damping) aynı hedeflerde A/B incelenmelidir. Ton düzeltmesi yüzün genel ten rengini hedef fotoğrafa yaklaştırır; referans kişinin teni belirgin farklıysa bu bilinçli bir tercihtir.

ArcFace çıktısı grup içi tutarlılık taramasıdır; biyometrik kimlik kanıtı değildir. 0.75 gibi sabit bir eşik kullanılmamıştır; poz, ışık ve açı çeşitliliği gerçek 25 fotoğrafta incelenmelidir.

1024x1024 FaceFusion pixel boost, iç yüz kırpımı inference ölçeğidir; 1024 px native çıktı veya 4x upscale anlamına gelmez. GFPGAN ve LivePortrait kimlik, sakal veya göz geometrisini değiştirebilir; sonuçlar aynı hedefte A/B test edilmelidir.

Model lisansları model ağırlığı bazında kontrol edilmelidir. AlphaFace 256 Non-Commercial, UniFace 256 Unknown olarak işaretlidir; ticari kullanım hakkı varsayılmamalıdır.

## R33 (2026-12-09) — FLUX yükleme hatası ve tekrar finalistler

Kaynak: `portrait-quality-20261209-r32` Max tanı raporu (24 tur, 71 dk; FLUX `worker-load`, 6 gerçekçilik finalistinin 3'ü `duplicate-input`).

- `managed_flux2`: torch CPU ayırıcı hatası (`DefaultCPUAllocator: not enough memory`) ve `OutOfMemoryError` artık genel `worker-load` değil, `host-memory` / `gpu-memory` olarak sınıflanır; 0xC0000005/0xC00000FD Windows çökmesi sayılır. Tek seferlik işçi yalnız istisna sınıf adını (`RETAKE_FLUX_ERROR=<Sınıf>`) yazar; mesaj, yol, istem ve piksel yazılmaz. Sınıf adı `X-Retake-FLUX-Error-Class` ve `/health` `managed_flux2_diagnostics.last_error_class` alanında görünür.
- Geçici FLUX hatası (`worker-load`, `worker-failed`, `host-memory`, `gpu-memory`, `windows-native-crash`) artık işin geri kalanını kapatmaz: 120 sn bekleme bittikten sonra aynı iş içinde tek bir ek deneme yapılır (`X-Retake-FLUX-Retry`: `attempted` / `failed` / `recovered`). Bağımlılık, model dosyası, üretim, çıktı ve zaman aşımı hataları yeniden denenmez. Kabul kapıları değişmedi.
- Her aday, gerçekçilik girdisinin kısa özetini (`X-Retake-Realism-Input`, piksel+geometri+kimlik SHA-256'sının ilk 16 hanesi) taşır. `finalist_specs` aynı girdiye en çok 2 finalist ayırır (gerçekçilik işçisinin tohum sınırı); üçüncü yerine sıradaki farklı aday seçilir. Seçim sırası ve kimlik bandı aynıdır.
- Değişmeyenler: önizleme/teslim alfası zaten önceden karıştırılmış RGB taşır (`binary` yalnız taşıma sınırıdır, sert kenar nedeni değildir); kontur temizliği her işte denenir, `off` yalnız kabul edilmediğini gösterir; aykırı referans (`Identity-Outliers` sıra numarası) zaten `trusted-24` ile dışarıda kalır. Ağız açıklığı/ifade koruması ve ince ayar erken durdurma gerçek GPU A/B ölçümü olmadan eklenmedi.
