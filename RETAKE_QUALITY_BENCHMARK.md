# Retake — kalite ve performans ölçümleri

Kural: Yalnız gerçek motorda, gerçek fotoğrafta ölçülen sayı buraya girer. Sahte motor
veya sentetik test sayıları burada **kalite ölçümü** sayılmaz. ArcFace benzerliği bir
gerçeklik yüzdesi veya biyometrik kanıt değildir; fotoğraf düzeyine göre normalize
edilmiş değerler "normalize" olarak etiketlenir.

## Bilinen gerçek GPU ölçümleri (kullanıcı raporlarından, roadmap'ten)

| Sürüm | Fotoğraf | Ölçüm | Kaynak |
| --- | --- | --- | --- |
| R32 | — | ArcFace 0.8405, gerçeklik 81,4 (ton 73, gren 77, kenar 70) | PR #153 açıklaması |
| R49/R50 | padel fotoğrafı | 6 yeniden çizim adayı kimlik 0.805–0.674, kafa ölçeği 1.09–2.66; yalnız ölçek ≈1 olanlar kabul | `docs/QUALITY_PIPELINE_ROADMAP.md` R50 |
| v16 | bahçe/gece/stüdyo | HyperSwap vs AlphaFace (512/1024 px) tablosu | `tools/facefusion_local_server.py` yorumları |
| R32/R33 | Max | 24 tur, 71 dk; FLUX `worker-load` | roadmap R33 |

## Bu oturumda ölçülenler

- Kalite/performans: **gerçek GPU ölçümü yok** (GPU erişimi yoktu). Hiçbir hız veya
  kalite kazancı iddia edilmiyor.
- R53 ölçerleri sentetik görüntülerde doğru yönde (bulanıklık, gürültü σ ±%35, JPEG blok,
  yönlü bulanıklık, renk sıcaklığı, yatay ışık, alan derinliği, mesh pozu/göz/ağız).
  Depodaki 5 gerçek fotoğrafta değer aralığı kontrolü: 45–110 ms/kırpım (CPU). Bu kontrol
  dikey ışık yönünün yüz yapısıyla (kaş, sakal) karıştığını gösterdi; yalnız yatay eksen
  kullanılıyor. Bu bir kalite ölçümü değildir.

## Karşılaştırma protokolü (sonraki GPU oturumu)

1. Aynı 25 referans, sabit 5–10 hedef (önden, yarım profil, tam profil, küçük yüz, grup,
   gözlük, sakal, gece, düşük çözünürlük, bulanık).
2. Önceki ve yeni sürüm, aynı kalite derinliği, `realismSeedBase` sabit.
3. Kaydet: ArcFace (medyan, alt %10), gerçeklik ve alt kontroller, bölgesel ayrıntı,
   kafa ölçeği, maske dışı değişen piksel oranı, toplam süre, tepe VRAM ve RAM
   (`nvidia-smi --query-gpu=memory.used --format=csv -lms 500`).
4. Her işte `X-Retake-Photo-Profile` ve `X-Retake-Plan` (R53) kaydedilir; planın önerdiği
   rota/bütçe ile gerçek kazanan turu karşılaştırılır → eşik kalibrasyonu → P1-5.

## Yerel benchmark aracı (R55, Paket A iskeleti)

`tools/quality_benchmark.py` kullanıcının PC'sinde çalışır; fotoğraf okumaz. Girdi,
uygulamadaki **Tanı raporunu kopyala** metnidir (görsel, dosya adı, klasör yolu içermez).
Rapordan yalnız beyaz listedeki sayılar alınır; raporda olmayan değer `null` =
**ölçülmedi** olarak kaydedilir, sıfır sayılmaz. Vaka kimliği yalnız küçük harf/rakam/tire
olabilir (yol veya ad giremez). Kayıt dosyası özel klasörde kalır, depoya girmez.

Kategoriler: close-selfie, frontal, three-quarter, profile, small-face, far-sport, group,
night, glasses, beard, occlusion, mixed-light, motion-blur, low-resolution, wide-angle.

Bir ölçüm ekleme (raporu önce `rapor.txt` olarak kaydet):

```powershell
cd C:\AI\retake
python tools\quality_benchmark.py add --report C:\RetakePrivate\benchmark\rapor.txt --case selfie-16dec --category close-selfie --runs C:\RetakePrivate\benchmark\runs.jsonl
```

R56'dan itibaren motor raporu `x-retake-stage-timing` (aşama süreleri, toplam) ve
`x-retake-resources` (cihaz geneli tepe VRAM ve sistem RAM) satırlarını içerir; araç
bunları `engine_seconds`, `peak_vram_mb`, `peak_ram_mb` olarak kaydeder. Raporda yoksa
değer `null` (ölçülmedi) kalır. Kendin `nvidia-smi` ile ölçtüysen
`--peak-vram-mb 14100` raporun değerinin yerine geçer.

İki sürümü karşılaştırma:

```powershell
cd C:\AI\retake
python tools\quality_benchmark.py report --runs C:\RetakePrivate\benchmark\runs.jsonl --baseline portrait-quality-20261216-r54 --candidate portrait-quality-20261216-r55
```

Çıktı Türkçe Markdown tablodur. Bir tarafta 3'ten az ölçüm varsa fark "yetersiz örnek"
diye işaretlenir; kazanç iddiası için en az 3'er ölçüm gerekir. Tam otomatik çalıştırıcı
(aynı hedefi tarayıcı olmadan motora göndermek) yüz işaretlerini tarayıcı hazırladığı için
henüz yok; Paket R/V'de ele alınacak.

## R80 — ölçüm kapsamı ve karşılaştırma

R72 CPU/GPU, R73 durgunluk ve göz çevresi çizgileri, R74 FLUX işçi süreleri, R65/R68 poz/oran, R76 bakış tahmini ve R79 native PNG kanıtı beyaz listedeki sayılarla kaydedilir. Aday sırası olmayan eski raporların adaya özgü metrikleri ölçülmedi sayılır; 1. adayın tonu başka adaya aktarılmaz. Vaka + kategori + derinlik birlikte gruplanır. Seed/model/ayar eşitliği tanı raporundan kanıtlanamaz; aynı koşullarda üçer tekrar ve kullanıcı A/B protokolü hâlâ gerekli. Yeni kategoriler: high-resolution, gaze, hair, padel.


### R82 — sonuç kökeni ve yerel web benchmark izolasyonu

Motor r77 ile web kabuğu v85 ayrı izlenir. Sonuç oluşturulduğunda web kabuğu kaydedilir; sonradan açık olan sayfadan sürüm tahmin edilmez. Kimlik pekiştirmesinde önceki PNG kanıtı yalnız ara aşama kanıtıdır, nihai çıktı değildir. Eksik indirilen adayın sıra numarası boş bırakılır; listeler kaymaz. `quality_benchmark.py report-web` aynı motor revizyonunda iki doğrulanmış web kabuğunu karşılaştırır; bilinmeyen sürümleri dışlar. Gerçek GPU/tarayıcı doğrulaması bekler; kalite kararını değiştirmez.

Örnek: `python tools/quality_benchmark.py report-web --runs C:\\RetakePrivate\\benchmark\\runs.jsonl --revision portrait-quality-20261216-r77 --baseline-shell retake-shell-v84 --candidate-shell retake-shell-v85`. Aynı ayar/seed ve bağımsız tekrarlar hâlâ gerekir.


### R83 — referans kapsamı ve gölge poz/kalite önerisi

Kullanılabilir referanslar sıralama bütçesinden önce filtrelenir; kullanılamayan bir dosya FLUX'un sınırlı referans yuvasını tüketmez. Öz-test hedefi dışlanmaya devam eder. Mevcut poz-önce sıralama korunur; alternatif poz ve kalite sıralamasının örtüşmesi yalnız gölge modda, toplam sayılar olarak raporlanır (referans kimliği, embedding ve dosya yok). Eksik poz/kalite ölçümü alternatif kazanç sayılmaz. Web kabuğu v86, motor r77. Yeni model yok; fiziksel GPU A/B açık.

R89 gerçek yerel deney çalıştırıcısı ilk kapsam: `docs/LOCAL_CALIBRATION.md`. Varsayılan ön kontrol; açık -Run ve motor etkinleştirme ile aynı seed/byte çiftleri. JSONL motor kapsamı; eski betimsel benchmark'tan ayrı. Gerçek GPU deneyi bekliyor.
