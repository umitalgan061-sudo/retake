# Retake — ilerleme günlüğü

Her paket: ne yapıldı, kanıt, sorunlar, sonraki adım. En yeni en altta.

## Başlangıç durumu (16 Aralık 2026)

- `main` = `eb2967d` (R50.1, #173). CI yeşil, Hosting yayında.
- Yerel: JS 271/271, Python 766/766 (R51 testleri hariç) (bulut oturumu, CPU).
- Açık PR: #153 (R33 dalı, 9 Aralık; R34–R50 sonrası eski).

## R51 — P0 yayın güvenliği ve devir belgeleri

**Yapılanlar**
- `tools/publish_guard.py` + `tools/publish_policy.json`: Hosting allowlist'i,
  manifestte olmayan fotoğrafın yayınını reddetme, kişisel fotoğraf klasörü sayım
  kilidi, GPS (EXIF/XMP/PNG/WebP/gömülü JPEG) taraması, ağırlık/embedding/anahtar
  dosyası ve gizli anahtar deseni taraması. CI'da ve deploy işinde zorunlu.
- 14 public iPhone fotoğrafından GPS içeren EXIF kayıpsız kaldırıldı (piksel
  baytları aynı, doğrulandı); bu kullanılmayan dosyalar Hosting'den çıkarıldı.
- Alt klasör README'leri ve kullanılmayan `workflows/` Hosting'den çıkarıldı.
- 10 kalıcı belge: `RETAKE_*.md`.

**Kanıt**: `tests/test_publish_guard.py` (12 test), tüm Python takımı 778/778,
JS 271/271 (yerel). CI ve canlı doğrulama sonucu `RETAKE_RELEASE_STATUS.md`'de.

**Sorunlar**: Eski commit'lerde GPS'li sürümler duruyor (onay bekliyor).

**Sonraki**: R52 (#153 LoRA katkı kanıtı), R53 (fotoğraf analiz profili, gölge mod).

## R51.1 — "yeşil ama yayınlanmamış" deploy hatası

**Bulgu**: R51 merge edildi, "Retake verified hosting" başarılı bitti, ama canlı sitede
GPS'li `head-references/IMG_5473.jpeg` eski baytlarıyla (1 879 731 B) duruyordu. Deploy
öncesi "canlı sürüm zaten eşleşiyor mu" kontrolü yalnız kabuk dosyalarını ve manifestteki
fotoğrafları örnekliyordu; `firebase.json` ignore değişikliği bu örnekte görünmediği için
deploy atlanmıştı.

**Düzeltme**: deploy işi artık tüm yayın kümesinin (her yol + SHA-256) parmak izini
`retake-release.json` olarak yayınlıyor; `verify_live_hosting.py` canlı parmak izi
checkout'unkine eşit değilse sürümü "eşleşmiyor" sayar → deploy çalışır.

**Kanıt**: `tests/test_verify_live_hosting.py` +4 test (örneklenmeyen dosyanın yayından
çıkması deploy'u zorlar; işaretsiz sürüm eşleşme sayılmaz). Yerelde canlıya karşı:
157/157 örnek dosya eşleşiyor, parmak izi eşleşmiyor → doğru karar "yayınla".
## R52 — LoRA katkısının ölçülebilir kanıtı (#153'ten taşındı)

**Yapılanlar**
- Gerçekçilik işçisinin her çıktı için verdiği `personal` bayrağı artık motor tarafından
  yalnız doğrulanmış yollar için tutuluyor (`validated_realism_outputs(..., provenance)`,
  zaman aşımı kontrol noktası dahil).
- Yeni başlıklar: `X-Retake-Realism-Source` (birleştirilen piksellerin kaynağı:
  `personal` / `generic` / `none` / `unknown`), `X-Retake-LoRA-Generated`,
  `-Generic-Generated`, `-LoRA-Visual-Passed`, `-LoRA-Ranked`, `-LoRA-Best-Cosine`,
  `-Generic-Best-Cosine`. Ultra özeti finalistler boyunca toplar; kazanan kaynağı sayılardan
  çıkarılmaz, yalnız kazananın kendi başlığından alınır.
- Tanı raporu satırı: "Seçilen gerçekçilik katkısı: …"; LoRA hiç üretmediyse bunu açıkça söyler.
- Revizyon `portrait-quality-20261216-r52`, kabuk önbelleği `retake-shell-v59`.
- #153'ten taşınmayan: FLUX başlatma/yeniden deneme sayaçları (güncel kodda karşılığı farklı).

**Kanıt**: `tests/test_r52_lora_provenance.py` (9), `tests/r52-provenance.test.js` (3),
sahte motor uçtan uca: `test_engine_server` iki testte kaynak ve sayılar doğrulandı.

**Sınır**: Bu, LoRA'nın *katıldığını* ölçer; LoRA'nın kaliteyi artırdığını kanıtlamaz.
Bağımsız doğrulama seti hâlâ yok (`docs/PERSONAL_LORA_VALIDATION.md`).
