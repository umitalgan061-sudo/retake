# Retake — model kaydı

Lisanslar model ağırlığı bazında ayrıdır; kod lisansı ağırlığı kapsamaz. "Kişisel kullanım"
dışında ticari hak varsayılmaz. Bu oturumda hiçbir model indirilmedi/değiştirilmedi.

| Rol | Model | Nerede | Lisans (bilinen) | Durum |
| --- | --- | --- | --- | --- |
| Kimlik aktarımı (varsayılan) | `hyperswap_1b_256` | FaceFusion | ResearchRAIL | Üretimde, GPU raporlarıyla ölçülü |
| Kimlik aktarımı (dönüşümlü/yedek) | `alphaface_256` | FaceFusion | Non-Commercial | Üretimde |
| Alt yüz ayrıntısı | `uniface_256` | FaceFusion | Unknown | Düşük güçte |
| Eski aday | `inswapper_128` | referans | Non-Commercial | Varsayılan değil |
| Kimlik ölçümü | `arcface_w600k_r50` | FaceFusion | InsightFace (araştırma) | Üretimde; biyometrik kanıt değildir |
| Yüz maskesi | `xseg_1`, `bisenet_resnet_34` | FaceFusion | FaceFusion katalog | Üretimde |
| Yüz iyileştirme | `gfpgan_1.4` | FaceFusion | Apache-2.0 kod; ağırlık ayrı | Varsayılan kapalı, %25 |
| Gerçekçilik | SD 1.5 + `ip-adapter-faceid_sd15` | `retake-realism` ortamı | CreativeML OpenRAIL-M / IP-Adapter FaceID (araştırma) | İsteğe bağlı |
| Kişisel model | yerel `personal-lora` / aday | PC, git dışı | Kullanıcının | Deneme modu; bağımsız doğrulanmamış |
| Yeniden çizim | `black-forest-labs/FLUX.2-klein-4B` | yönetilen FLUX | FLUX.2 Klein lisansı (model kartında doğrulanmalı) | Üretimde (generative yol) |
| NIM düzenleyici (isteğe bağlı) | `qwen/qwen-image-edit-2511/2509` | yerel NIM | Model kartına bakılmalı | Yapılandırılırsa |
| Web yüz algılama | MediaPipe Face Landmarker, BlazeFace | tarayıcı, CDN 1.2.2 | Apache-2.0 | Üretimde |
| Göz/ifade retarget | LivePortrait | — | Kod MIT; InsightFace bileşenleri ayrı | **Entegre değil** |

## Yeni model ekleme kuralı

1. Lisans (kod + ağırlık + yardımcı ağırlıklar) yazılı olarak doğrulanır.
2. VRAM ve süre RTX A4000'de ölçülür.
3. Aynı 25 referans, aynı hedefler, sabit tohumlarla A/B (ArcFace + gerçeklik + ayrıntı + maske dışı).
4. Ancak ölçülmüş kazançla varsayılana alınır; bu tabloya kanıtıyla eklenir.

R86: local-only experimental BiSeNet adapter reuses existing FaceFusion 3.9.2 `bisenet_resnet_34.onnx` (upstream model metadata identifies yakhyo/MIT, see https://github.com/facefusion/facefusion/blob/3.9.2/facefusion/face_masker.py and `choices.py`, `face_helper.py`). No new weight fetched; local CRC sidecar checked for integrity only, not publisher authenticity. CPU ONNX 512px, documented face/eyewear classes only; hair/beard/hat unsupported by this contract. Physical model inference and quality calibration pending.

## Model bütünlüğü (R132)

`tools/retake_full_validation.ps1`, FaceFusion `.assets/models` klasöründeki her `.onnx` dosyasını yanındaki `.hash` dosyasının CRC32 değeriyle (FaceFusion'ın kendi biçimi) karşılaştırır. Raporda yalnız model adları ve üç sayı bulunur: doğrulandı, uyuşmuyor, karşılaştırma dosyası yok. `.hash` dosyası olmayan model "iyi" sayılmaz, "doğrulanamadı" olarak listelenir. Araç model indirmez, silmez veya yeniden adlandırmaz; uyuşmayan model için yapılacak iş (FaceFusion'ın kendi indiricisiyle yeniden indirme) kullanıcının kararıdır.

R143: aynı denetim (`tools/model_integrity.py`) motor tarafından da, açılıştan 2 dakika sonra ve yalnız iş yokken bir kez arka planda yapılır; sonuç `/health` `model_integrity` alanında (durum, sayılar, en çok 10 bozuk model adı) ve stüdyonun durum merkezinde görünür. Motor da model indirmez, silmez veya taşımaz. `RETAKE_MODEL_INTEGRITY=0` denetimi kapatır.

## Kimlik yöntemi seçimi (R124–R130 durumu)

- Her varyant `hyperswap_1b_256` ve `alphaface_256` arasında dönüşümlü üretilir; havuz yalnız ArcFace ile seçilir. R124 `X-Retake-Identity-Method` başlığı hangi modelin kazandığını ve anatomisi temiz adaylar arasında hangisinin en iyi olduğunu gölge olarak raporlar.
- LoRA, FLUX ve gömme (IP-Adapter FaceID) yolları ayrı modlardır; tek fotoğraf için otomatik hibrit seçimi yoktur. R130 değerlendirmesi: kalibrasyon verisi olmadan puanlı seçim uydurulmaz; `/health` `orchestration` bloğu her PC'de hangi yolun kullanılabilir, varsayılan, dışarı gönderen veya ücretli olduğunu raporlar. Ücretli API otomatik seçilmez, harici jüri varsayılan değildir. Raporlarda görülmeyen bir yöntemin kullanıldığı iddia edilmez.
