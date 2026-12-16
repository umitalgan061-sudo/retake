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
