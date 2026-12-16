# Retake — sürüm durumu

Her bileşen ayrı doğrulanır. Web yayını, Windows motorunun veya iOS uygulamasının
güncellendiği anlamına gelmez.

| Bileşen | Sürüm | Doğrulama |
| --- | --- | --- |
| Web (Hosting) | **Canlıda R57** (`d7392ae`, `retake-shell-v64`); R58 PR'ı birleşince v65 | 16 Aralık: merge sonrası otomatik yayın, canlı doğrulama `verified: true`, 158/158 dosya, 0 uyuşmazlık |
| Service Worker | canlıda `retake-shell-v64` (R57) | Yayın iş akışının canlı bayt doğrulaması (bu oturumdan doğrudan `curl` vekil sunucu tarafından engelli) |
| Kalite hattı (motor) | `portrait-quality-20261216-r60` (R60 PR'ı birleşince) | Web bunu bekler; PC motoru otomatik güncelleme kurana kadar eski revizyonu bildirir (uyarı beklenen davranış) |
| Yerel motor (PC) | **R54** (`f6674be`, 16 Aralık 14:41 raporu) | Otomatik güncelleme açık; R55 kurulduğu ancak raporda "Şu an bağlı motorun kalite sürümü" r55 görünce kabul edilir |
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
| R55 | #182 | `449d63c` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R55 araçları | #184 | `a22b9d9` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R56 | #185 | `f27a64c` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R57 | #186 | `d7392ae` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R58 | #187 | — | — | — | Paket C/I: büyük başı küçültme deneyi (gölge) |
| R59 | #188 | — | — | — | Paket C: çok ölçütlü aday seçimi (gölge) |
| R60 | — | — | — | — | Paket H: yeniden çizimde ten kayması ölçümü (düzeltme kapalı bayrak) |
