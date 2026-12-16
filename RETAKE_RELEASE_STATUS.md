# Retake — sürüm durumu

Her bileşen ayrı doğrulanır. Web yayını, Windows motorunun veya iOS uygulamasının
güncellendiği anlamına gelmez.

| Bileşen | Sürüm | Doğrulama |
| --- | --- | --- |
| Web (Hosting) | **Canlıda R54** (`f6674be`, `retake-shell-v61`) | 16 Aralık: kullanıcı onayıyla eski sürümler silindi, `workflow_dispatch` → canlı doğrulama `verified: true`, 191 dosyalık yayın parmak izi eşleşti |
| Service Worker | canlıda `retake-shell-v61` (R54) | Bağımsız `curl` kontrolü (16 Aralık) |
| Kalite hattı (motor) | `portrait-quality-20261216-r54` | Web bunu bekler; PC motoru otomatik güncelleme kurana kadar eski revizyonu bildirir (uyarı beklenen davranış) |
| Yerel motor (PC) | bilinmiyor | Bu oturumda erişim yok; otomatik güncelleme açıksa yeşil `main`'i motor boştayken kurar |
| Kişisel LoRA | deneme modu (raporlara göre) | Bağımsız doğrulanmadı |
| Referans bankası | 25 + 35 + 93 görüntü | `publish_policy.json` sayıları; R51'de 14 kullanılmayan fotoğraftan GPS kaldırıldı |
| Yayın politikası | `publish_policy.json` v1 | CI + deploy işinde zorunlu |
| iOS | SwiftUI temel; gerçek inference yok | Bu oturumda derleme/simülatör/cihaz yok |

## Yayın geçmişi (bu program)

| Sürüm | PR | Commit | CI | Hosting | Canlı doğrulama |
| --- | --- | --- | --- | --- | --- |
| R50.1 (başlangıç) | #173 | `eb2967d` | yeşil | yayında | iş akışı başarılı |
| R51 | #174 | `64061a6` | yeşil | iş akışı "başarılı" ama deploy atlandı (örnek kontrol hatası) | **Başarısız**: canlıda GPS'li IMG_5473 eski baytlarla duruyor |
| R51.1 | #176 | `34af938` | yeşil | deploy denendi → HTTP 429 kota | Canlı değişmedi |
| R52 | #175 | `fde0116` | yeşil | kota nedeniyle bekliyor | — |
| R53 | #177 | `bbcf826` | yeşil | deploy denendi → HTTP 429 kota | — |
| R54 | #178 | `f6674be` | yeşil | kota temizlendikten sonra elle başlatıldı → **yayında** | `verified: true`, 0 uyuşmazlık; 14 GPS'li IMG_* ve README/belgeler 404 |
