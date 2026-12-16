# Retake — sistem durum sınıflandırması ve boşluk analizi

Tarih: 16 Aralık 2026 (başlangıç: R50.1, `eb2967d`, PR #173).
Kanıt kaynakları: kod, testler, CI geçmişi, `docs/QUALITY_PIPELINE_ROADMAP.md`'deki
kullanıcı GPU raporlarından alınmış ölçümler (R32–R50). Bu oturumda GPU, kullanıcı
bilgisayarı ve iOS cihazı **yoktu**; o sınıflar burada yeniden ölçülmedi.

## A. Tamamlanmış ve gerçek ortamda doğrulanmış

| Sistem | Kanıt |
| --- | --- |
| Yerel FaceFusion/CUDA motoru, Ultra/Max arama, ArcFace kimlik kapıları | R32–R50 gerçek GPU tanı raporları (roadmap'te tablolar: ör. R50 altı aday kimlik/kafa ölçeği) |
| Kayıpsız PNG teslim, maske dışı piksel eşitliği | `docs/LOSSLESS_OUTPUT_TRANSPORT.md`, `X-Retake-PNG-Verification`, testler |
| Doğrulanmış Hosting yayını (yalnız yeşil `main`, canlı SHA-256 doğrulama) | GitHub Actions "Retake verified hosting" başarılı koşuları (son: `eb2967d`) |
| Tanı raporu (kişisel veri içermeyen) + doctor | JS/Python testleri, Windows CI doctor adımı, kullanıcının yapıştırdığı raporlar |
| Yerel FLUX.2 Klein yeniden çizim (generative) yolu | R47–R50 raporlarında gerçek aday ölçümleri |
| Yayın koruyucusu (R51) | CI + deploy işi; bu oturumda depo üzerinde koşturuldu |

## B. Kodlanmış ancak fiziksel GPU'da doğrulanmamış

| Sistem | Eksik doğrulama |
| --- | --- |
| Kişisel LoRA deneme modu (R32) | Bağımsız (eğitimde kullanılmamış) doğrulama fotoğrafı yok; `personal_model_independently_validated=false` |
| `paired_quality_gate.py` eşli kapı | 8–32 bağımsız vaka seti hiç oluşturulmadı |
| R52 LoRA katkı kanıtı başlıkları (#153'ten taşındı) | Birim + sahte motor testli; gerçek işte değerleri henüz görülmedi |
| R54/R55 yeniden çizim baş ölçeği (tarayıcı + motor kapısı) | Birim + sahte motor testli; gerçek FLUX adaylarında ölçülmedi (kullanıcı raporu bekleniyor) |
| R53 fotoğraf analiz profili ve işlem planı (gölge mod) | Sentetik görüntülerde ölçer yönleri testli; gerçek fotoğraflarda yalnız değer aralığı kontrolü; gerçek işlerle kalibrasyon yok |
| Otomatik güncelleme geri alma yolu | Birim testli; PC'de gerçek geri alma olayı raporlanmadı |

## C. Kısmen tamamlanmış

| Sistem | Durum |
| --- | --- |
| İş kurtarma | Sonuç kurtarma var (`tools/job_result_store.py`, `src/job-delivery.js`); adım bazlı durum makinesi, duraklatma, adım yeniden deneme yok |
| Çok boyutlu kalite | Kimlik, gerçeklik (ton/gren/kenar), bölgesel ayrıntı, kafa ölçeği, maske dışı ölçülüyor; poz/ifade korunumu, arka plan, diğer kişiler, aydınlatma yönü ayrı boyut olarak raporlanmıyordu → R53: hedef profili `measured`/`unmeasured` sözleşmesiyle; sonuç tarafı boyut tablosu açık |
| NVIDIA görsel jüri | Hafize/NIM danışman jüri var; çok model uzlaşısı kısmi, kota yönetimi istemci tarafında sınırlı |
| Kişisel kimlik profili | 25 referans tutarlılık/aykırı tespiti var; açı/ışık çeşitliliği puanı ve hedefe göre dinamik referans seçimi yok |

## D. Deneysel

360° Kafa Stüdyosu, TrueDepth/LiDAR derinlik rehberi (OBJ/PLY), Forma heykel önizlemesi,
yoğun açı bankası. Ölçülmemiş yüzeyleri ölçülmüş gibi göstermez; gerçek tarama verisiyle
uçtan uca kalite kazancı kanıtlanmadı.

## E. Hatalı (bu oturumda bulunan)

| Hata | Durum |
| --- | --- |
| 14 public fotoğrafta GPS konumu | R51'de düzeltildi; git geçmişi onay bekliyor |
| Kullanılmayan kişisel fotoğraflar ve README'ler Hosting'de | R51'de düzeltildi, **canlıya gidemedi** (aşağı) |
| Deploy öncesi kontrol yalnız örnek dosyalara bakıyordu (R51 değişikliği "zaten yayında" sayıldı) | R51.1'de düzeltildi |
| Firebase Hosting depolama kotası dolu → deploy HTTP 429 | Çözüldü 16 Aralık (eski sürümler silindi, R54 canlıda) |
| #153'ün LoRA katkı kanıtı hiç main'e girmemişti (raporlar LoRA'nın gerçekten kazanana katkı verip vermediğini söyleyemiyordu) | R52'de taşındı |

## F. Eksik / yeni geliştirilmesi gereken

- Merkezi fotoğraf analiz profili ve dinamik işlem planı → R53 gölge modda (karar değiştirmez; gerçek iş verisiyle kalibrasyon sonrası bağlanacak).
- Adaptif aday bütçesi (zorluk, kalite, çeşitlilik) → R53 planı öneri olarak üretir (gölge).
- LivePortrait / göz-ifade retarget: entegre değil (lisans + VRAM + A/B gerekli).
- Native iOS gerçek inference: yok (lisanslı ağırlık ve tensor sözleşmesi yok).
- Şifreli kişisel yedek, özel referans kasası: yok (plan `RETAKE_SECURITY_AUDIT.md` §4).
- GPU kuyruğu/duraklatma/ETA'lı iş durum makinesi: yok.
- Toplu işleme, çok aday yan yana karşılaştırma: yok.
