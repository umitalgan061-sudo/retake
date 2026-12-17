# Retake — test matrisi

Test türleri ayrı sayılır. "Sahte motor" testi gerçek GPU testi değildir.

| Tür | Komut / yer | Ortam | Son sonuç |
| --- | --- | --- | --- |
| JS birim | `npm test` | CI (ubuntu), bulut oturumu | bkz. `RETAKE_RELEASE_STATUS.md` |
| Python birim + sahte motor | `python3 -m unittest discover -s tests -p "test_*.py"` | CI (ubuntu), bulut oturumu | aynı |
| Windows başlatma/temizlik (GPU'suz) | `web-quality.yml` `windows-startup` | CI (windows) | aynı |
| Güvenlik: yayın koruyucusu | `python3 tools/publish_guard.py` + `tests/test_publish_guard.py` | CI + deploy işi | aynı |
| Depo varlık doğrulama | `tools/validate_assets.py`, `tools/hosting_manifest.py` | CI + deploy | aynı |
| Canlı yayın doğrulama | `tools/verify_live_hosting.py` | deploy işi | aynı |
| iOS derleme | `.github/workflows/ios-build.yml` | CI (macOS) — yalnız `ios/**` değişince | Bu oturumda tetiklenmedi |
| iOS simülatör / cihaz | — | **yok** | Yapılmadı |
| Tarayıcı uçtan uca | yok (depoda Playwright takımı yok) | — | Açık iş |
| Fiziksel GPU | kullanıcının PC'si, doctor + tanı raporu | **bu oturumda erişim yok** | Yapılmadı |

## Senaryo kapsamı

| Senaryo | Kapsayan test | Tür |
| --- | --- | --- |
| Önden / yana dönük / tam profil | `test_r53_image_intelligence` (mesh pozu), `head-geometry`, `face-shape` JS | birim |
| Küçük ve uzak yüz | `core.test.js` kırpım sınırları | birim |
| Grup fotoğrafı | `face-only.test.js` (yalnız seçilen yüz) | birim |
| Gözlük, sakal | `test_lower_face_transfer`, `test_retake_rim_cleanup` (sakal ≠ kontur) | birim |
| Farklı ışık / gece | `test_photo_naturalness` | birim |
| Düşük çözünürlük, bulanıklık, JPEG artefaktı | `test_photo_naturalness`, `test_r53_image_intelligence` | birim |
| Bozuk dosya | `test_engine_server` (multipart/görüntü doğrulama) | birim |
| Yetersiz referans | `test_identity_sufficiency`, `validate_reference_count` | birim |
| GPU bellek yetersizliği | `run_with_memory_fallback` testleri, FLUX `gpu-memory` sınıfı | birim (sahte) |
| FLUX çökmesi | `test_managed_flux2` | birim (sahte) |
| NVIDIA API kesintisi | `test_nvidia_judge`, `nvidia-backend.test.js` | birim (sahte) |
| Tarayıcı kapanması / yeniden açılma | `job-delivery.test.js`, `test_job_result_store` | birim |
| Motor yeniden başlaması | `test_engine_lifecycle` | birim |
| PWA eski önbellek | `service-worker.test.js` | birim |
| Web/motor sürüm uyuşmazlığı | `diagnostics.test.js` (revizyon eşleşmesi) | birim |
| Firebase yayın hatası | `firebase-hosting-*.test.js`, `test_hosting_manifest`, `test_verify_live_hosting` (parmak izi) | birim; gerçek: 16 Aralık kota 429'u |
| Otomatik güncelleme başarısızlığı | `test_auto_update` | birim |
| Kişisel veri sızıntısı | `test_publish_guard`, doctor kullanıcı adı kontrolü | birim + CI |

R73: sentetik göz çevresi çizgisi/boş bölge ve eksik landmark, düşük kimlik durgunluğu ve gelişen skor dizisi (`test_r73_visual_shadow.py`), tanı raporu (`r73-visual-shadow.test.js`). Gerçek fotoğraf aksesuar doğruluğu ve GPU A/B ayrı açık.

R75: deneysel alternatif yönlendirme (düşük kimlik, yeterli doğrulanmış turlar, açık onay, yerel model, harici/uzak/aksesuar engelleri, en çok iki aday); birim test, gerçek GPU doğrulaması açık.

R77: R74/R75/R76 birlikte test edilir; ayrı dal yeşil sonuçları birleşik test yerine geçmez.

R78: aday teslim sırası, tümü reddedilince boş teslim, karşılaştırma geçmişi koruma ve aday bazlı tanı (`r78-redraw-delivery.test.js`). GPU/gerçek tarayıcı doğrulaması açık.

R79: sentetik RGBA farkı, izinli maske, korunan yüz, parça ofseti ve geçersiz rapor (r79-native-pixel-proof.test.js). Gerçek tarayıcı/telefon ve GPU A/B ayrı açık.

R80: rank bazlı sayısal benchmark, eksik ölçüm ve geçersiz piksel kanıtı, vaka/kategori/derinlik izolasyonu (`test_r80_benchmark.py`).

R81: doğrulanmış native teslim sırası, tüm adayların reddi, sınır/çelişkili PNG kanıtı, gerçek aday sırası ve motor kopyasının benchmark kanıtı olarak sayılmaması. `tests/r81-native-delivery.test.js`, `tests/test_r81_benchmark.py`. Gerçek GPU ve tarayıcı ayrı.

R82: web kabuğu sözleşmesi, ara çıktı PNG kanıtı, eksik aday sırası ve motor/web izolasyonu (`tests/r82-provenance.test.js`, `tests/test_r82_benchmark.py`).

R83: referans bütçesinden önce uygunluk filtresi, hedef dışlama, eksik poz/kalite, gölge sıralama ve sayısal kapsam (`tests/r83-reference-coverage.test.js`, `tests/test_r83_reference_benchmark.py`).

R84: ton onarımında yeni tam görüntü skoru, kırpım skoru gerilemesi, ölçülmeyen skor, ölçek hatası ve byte geri alma (`test_r60_redraw_tone.py`). Fiziksel GPU açık.

R85: durgunluk yeni kazançla kesildiğinde durmama, minimum tur, açık izin, derinlik, yerel model ve çelişen metadata (`test_r85_early_recovery.py`, `r85-early-recovery.test.js`). Gerçek GPU süre ve kalite ayrı açık.

R86: yerel hash kontrolü, hizalama, sahte ONNX çıktı sözleşmesi/etiket maskeleri, geçersiz geometri ve rapor (`test_r86_semantic_parser.py`, `r86-semantic-parser.test.js`). Gerçek kurulu ONNX model testi ayrı açık.

R87: geçmiş kota engelinin kalması, başarılı deploy ile sıfırlanması, genel 429 ayrımı, canlı işaretçi yok/değişti durumunda prune reddi. Gerçek Firebase API testi ayrı açık.

R88: ters affine, semantik maskenin dışına piksel aktarılmaması, göz/kaş koruma, donör gözlük veya bilinmeyen etiket reddi, rapor. Gerçek model ve kullanıcı A/B ayrı.

R89: eşleştirilmiş seed planı, model CRC, özel klasör sınırı, sahte HTTP iş akışı ve sonuç kökeni (`test_r89_calibration_lab.py`). Fiziksel GPU ve Windows PowerShell gerçek çalıştırma ayrıca bekliyor.

R90: geçici git snapshot testi (çalışma ağacı, untracked, listelenmemiş referanslar), Host/Origin/URL güvenliği. Gerçek tarayıcı/Windows ayrı açık.

R91: gerçek sentetik PNG çözme, bozuk/kesik PNG, yanlış sahne geometrisi/sağlayıcı/deneme, farklı model/boyut eşleştirme reddi ve motor dış bölge raporu. Fiziksel GPU ve native tarayıcı PNG testi ayrı bekliyor.

R92: native geometri makbuzu, geçersiz boyut/ölçü, motor kopyasının dışlanması, pekiştirme sonrası eski kanıtın taşınmaması (r92-native-geometry.test.js). Fiziksel tarayıcı/ArcFace ve JPEG/strength dönüşümü sonrası ölçüm ayrı açık.

R94: referans kapsamı, eksik/bozuk descriptor, görünüm ayrımı, minimum örnek, ağırlık ve 2B oran testleri; tarayıcı gerçek fotoğraf testi açık.

### R95 aday — kontrollü yeniden çizim gren onarımı
R93 #225 main 68022c6, ana dal CI başarılı; Hosting kota korumasında durdu. R95 yerel FLUX adayında mevcut gren algoritmasını deneysel gerçek piksel onarımına bağlar, tam elips içi ve diğer yüz koruması, sabit maske ile tüm doğallık kontrolleri, kimlik ve geometri yeniden ölçümü. `RETAKE_REDRAW_GRAIN_REPAIR=1` veya yerel kalibrasyon `-Profile grain`, varsayılan kapalı. Motor r95, web v94 aday; CI, fiziksel RTX ve kalite A/B bekliyor. R94 #226 merge 8e0d842, birleşik PR CI başarılı.
