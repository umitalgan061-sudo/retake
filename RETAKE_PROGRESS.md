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
