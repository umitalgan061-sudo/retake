# Retake — sürüm durumu

Her bileşen ayrı doğrulanır. Web yayını, Windows motorunun veya iOS uygulamasının
güncellendiği anlamına gelmez.

| Bileşen | Sürüm | Doğrulama |
| --- | --- | --- |
| Web (Hosting) | **Canlıda R64** (`5b71a6d`, `retake-shell-v69`); R65 → v70, R66 → v71, R67 → v72, R68 → v73 birleşince | 16 Aralık: merge sonrası otomatik yayın, canlı doğrulama `verified: true`, 158/158 dosya, 0 uyuşmazlık |
| Service Worker | canlıda `retake-shell-v69` (R64) | Yayın iş akışının canlı bayt doğrulaması (bu oturumdan doğrudan `curl` vekil sunucu tarafından engelli) |
| Kalite hattı (motor) | `portrait-quality-20261216-r68` (R68 PR'ı birleşince; R67 yalnız web; R61 ve R63 revizyonu değiştirmez) | Web bunu bekler; PC motoru otomatik güncelleme kurana kadar eski revizyonu bildirir (uyarı beklenen davranış) |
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
| R58 | #187 | `78f4ad7` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R59 | #188 | `c1771b9` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R60 | #189 | `9e2471a` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R61 | #190 | `5ad487f` | yeşil | otomatik yayın (motor betiği; web değişmez) | Paket J/L: otomatik güncelleme güvenilirliği |
| R62 | #191 | `94a72d0` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R63 | #192 | `6b70484` | yeşil | otomatik yayın (motor işçisi; web değişmez) | Paket B: FLUX bellek hatasında aynı tohumla yeniden deneme |
| R64 | #193 | `5b71a6d` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R65 | #194 | — | — | — | Paket C/N: baş açısı ve ifade (yalnız rapor) |
| R66 | #195 | — | — | — | Paket H: yüzdeki ışık (yalnız rapor) |
| R67 | #196 | — | — | — | Paket C/V: otomatik kalite özeti (yalnız web) |
| R68 | — | — | — | — | Paket C: yüz oranları (yalnız rapor) |
