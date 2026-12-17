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
| R54/R55 yeniden çizim baş ölçeği (tarayıcı + motor kapısı) | Kullanıcının r54 raporlarında tarayıcı ölçümü görüldü (ölçekler 1,06–2,63); motor kapısı (r55+) PC'de henüz çalışmadı |
| R58 büyük başı küçültme gölge deneyi, R59 çok ölçütlü seçim (gölge) | Birim + sahte motor; ayna fotoğrafıyla r58+ raporu bekleniyor; varsayılan karar değişmedi |
| R60 ten kayması (düzeltme bayrakta kapalı), R64 kenar geçişleri, R65 baş açısı/ifade, R66 yüzdeki ışık | Yalnız rapor; gerçek işte değerleri henüz görülmedi |
| R62 diğer kişilerin yüzlerini koruma | Sahte motorla piksel eşitliği testli; gerçek ayna fotoğrafında görülmedi |
| R61 otomatik güncelleme (testten geçmiş ara sürüm, meşgul motoru bekleme), R63 FLUX bellek hatasında yeniden deneme | Birim testli; PC hâlâ R54 bildiriyordu (14:41), kurulum doğrulanmadı |
| R53 fotoğraf analiz profili ve işlem planı (gölge mod) | Sentetik görüntülerde ölçer yönleri testli; gerçek fotoğraflarda yalnız değer aralığı kontrolü; gerçek işlerle kalibrasyon yok |
| Otomatik güncelleme geri alma yolu | Birim testli; PC'de gerçek geri alma olayı raporlanmadı |

## C. Kısmen tamamlanmış

| Sistem | Durum |
| --- | --- |
| İş kurtarma | Sonuç kurtarma var (`tools/job_result_store.py`, `src/job-delivery.js`); adım bazlı durum makinesi, duraklatma, adım yeniden deneme yok |
| Çok boyutlu kalite | Kimlik, gerçeklik (ton/gren/kenar), bölgesel ayrıntı, kafa ölçeği, maske dışı ölçülüyor; poz/ifade korunumu, arka plan, diğer kişiler, aydınlatma yönü ayrı boyut olarak raporlanmıyordu → R53: hedef profili; yeniden çizimde R62 diğer kişiler (koruma), R64 kenar geçişleri, R65 poz/ifade, R66 ışık yönü ölçülüyor (yalnız rapor). Hâlâ açık: arka plan değişimi ve lens/perspektif tutarlılığı ayrı boyut değil; ölçümler karar vermiyor |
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
- Yeni ölçümleri (R64–R66) seçime bağlamak: gerçek GPU işlerinden veri ve kullanıcı A/B'si olmadan yapılmayacak.
- Yeniden çizimde erken durdurma (yeterli aday bulununca kalan tohumları atlama): yok; GPU süresi ölçülmeden açılmayacak.

### R92 güncellemesi
R90 main'e girdi; R91 #223 merge 5e1e9e7 (PR CI başarılı). R92 adayında native PNG üzerinde baş ölçeği/çözünürlük yeniden ölçülür; bu nihai ArcFace değildir. Model kalibrasyonu, gerçek Windows/GPU, nihai ArcFace, bağımsız LoRA doğrulaması ve iOS inference açık. Son belgelenen Hosting R83; kota çözülmedi.

### R95 aday — kontrollü yeniden çizim gren onarımı
R93 #225 main 68022c6, ana dal CI başarılı; Hosting kota korumasında durdu. R95 yerel FLUX adayında mevcut gren algoritmasını deneysel gerçek piksel onarımına bağlar, tam elips içi ve diğer yüz koruması, sabit maske ile tüm doğallık kontrolleri, kimlik ve geometri yeniden ölçümü. `RETAKE_REDRAW_GRAIN_REPAIR=1` veya yerel kalibrasyon `-Profile grain`, varsayılan kapalı. Motor r95, web v94 aday; CI, fiziksel RTX ve kalite A/B bekliyor. R94 ayrı PR'da, birleşik CI bekliyor.
