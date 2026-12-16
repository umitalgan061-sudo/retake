# Retake — sürüm durumu

Her bileşen ayrı doğrulanır. Web yayını, Windows motorunun veya iOS uygulamasının
güncellendiği anlamına gelmez.

| Bileşen | Sürüm | Doğrulama |
| --- | --- | --- |
| Web (Hosting) | R50.1 → R51 → R52 | Merge sonrası "Retake verified hosting" + canlı SHA-256 |
| Service Worker | `retake-shell-v59` (R52) | Merge sonrası canlı `sw.js` kontrolü |
| Kalite hattı (motor) | `portrait-quality-20261216-r52` | Web bunu bekler; PC motoru otomatik güncelleme kurana kadar eski revizyonu bildirir (uyarı beklenen davranış) |
| Yerel motor (PC) | bilinmiyor | Bu oturumda erişim yok; otomatik güncelleme açıksa yeşil `main`'i motor boştayken kurar |
| Kişisel LoRA | deneme modu (raporlara göre) | Bağımsız doğrulanmadı |
| Referans bankası | 25 + 35 + 93 görüntü | `publish_policy.json` sayıları; R51'de 14 kullanılmayan fotoğraftan GPS kaldırıldı |
| Yayın politikası | `publish_policy.json` v1 | CI + deploy işinde zorunlu |
| iOS | SwiftUI temel; gerçek inference yok | Bu oturumda derleme/simülatör/cihaz yok |

## Yayın geçmişi (bu program)

| Sürüm | PR | Commit | CI | Hosting | Canlı doğrulama |
| --- | --- | --- | --- | --- | --- |
| R50.1 (başlangıç) | #173 | `eb2967d` | yeşil | yayında | iş akışı başarılı |
| R51 | #174 | `64061a6` | yeşil (PR + main) | bkz. aşağıdaki doğrulama | bkz. aşağıdaki doğrulama |
