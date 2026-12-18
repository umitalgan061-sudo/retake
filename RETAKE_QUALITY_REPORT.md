# Retake — kalite raporu

Son güncelleme: 18 Aralık 2026 (R132). Bu belge yalnız **gerçekten ölçülmüş** kaliteyi kaydeder. Bulut oturumunda GPU olmadığı için R102–R132 arasındaki hiçbir paketin görsel kalite etkisi ölçülmemiştir.

## Durum özeti

| Alan | Durum | Kanıt |
| --- | --- | --- |
| Kimlik | Ölçülüyor (ArcFace kosinüsü, raporda ham değer) | Kullanıcının GPU iş raporları; kosinüs yüzde benzerlik değildir, bağımsız kalibrasyon R125'te |
| Anatomi (göz, bakış, ağız) | Ölçülüyor, karar gölgede (R106/R124) | `X-Retake-Multi-Objective`, `X-Retake-Identity-Method` |
| Saç uyumu | **Ölçülmüyor** | Plaj fotoğrafında kaynak saçı kaldı (kullanıcı gözlemi); R126 |
| Aksesuar kalıntısı | **Ölçülmüyor** | Güneş gözlüğü kalıntısı (kullanıcı gözlemi); R127 |
| Renk / ten | Ölçülüyor (ton farkı, sahne ışığı), R123 uyarlaması kapalı | `X-Retake-Tone-Drift`, `X-Retake-Scene-Light`, `X-Retake-Scene-Tone` |
| Maske dışı koruma | Ölçülüyor | Maske dışı piksel eşitliği kapısı |
| Süre / VRAM / RAM | Ölçülüyor (iş başına) | `X-Retake-Resources`, `X-Retake-Stage-Resources`; son bilinen ultra iş ~27 dk |
| Hata oranı / yeniden deneme | Kısmen | Olay günlüğü; toplu oran R146'da |

## Deneysel özellikler (hepsi kapalı, GPU A/B yok)

R118 kalıcı gerçekçilik işçisi, R119 öz düzeltme yürütücüsü, R120 bakış onarımı, R121 dudak/diş tonu, R122 sakal onarımı, R123 sahneye uyarlanmış ten tonu, R124 önce anatomi seçimi, R125 fotoğrafa göre referans ağırlıkları, R128 yeniden çizimde ifade kilidi, R129 bölge bazlı öz düzeltme. R126 saç uyumu yalnız rapor/öneridir (karar değiştirmez); eşikleri gerçek fotoğrafta doğrulanmadı. R127 gözlük kalıntısı ikinci bakışı da yalnız etiket/tanıdır; gözlük sınıflandırıcısı değildir. R130 yol haritası yalnız rapordur; hiçbir yol GPU ile kalibre edilmedi.

## Ölçüm girişi

Yeni sonuçlar yalnız `retake_full_validation.ps1 -Calistir` raporundan bu tabloya işlenir (motor revizyonu, senaryo, değer, tarih).

| Tarih | Motor | Senaryo | Kimlik | Doğallık | Süre | VRAM tepe | Not |
| --- | --- | --- | --- | --- | --- | --- | --- |
| — | — | — | — | — | — | — | Henüz rapor yok |
