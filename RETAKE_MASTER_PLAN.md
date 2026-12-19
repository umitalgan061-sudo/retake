# Retake — ana geliştirme planı

Amaç: Retake'i, izinli kişisel referansları anlayan, fotoğrafı analiz edip doğru yöntemi
seçen, yalnız seçilen bölgeyi değiştiren yerel ve ücretsiz bir kişisel portre stüdyosuna
dönüştürmek. Değişmez şartlar `HAFIZE.md`'dedir ve bu plandan üstündür.

## Çalışma kuralları

- Paketler bağımlılık sırasıyla, her biri ayrı PR, test edilmiş, CI yeşil.
- Motor davranışını değiştiren her paket ya yalnız raporlar (gölge mod) ya da gerçek GPU
  A/B kanıtıyla gelir — otomatik güncelleme merge edilen motoru kullanıcının PC'sine taşır.
- Ücret doğuran, kişisel veri paylaşan, geri döndürülemez işlem yok (onaysız).

## P0 — güvenlik, kararlılık, doğrulama

| ID | İş | Durum |
| --- | --- | --- |
| P0-1 | Yayın allowlist'i, GPS/sır/ağırlık taraması, foto envanteri (R51) | **Tamam** |
| P0-2 | Public fotoğraflardaki GPS temizliği (R51) | **Tamam** (geçmiş: onay bekliyor) |
| P0-3 | Kalıcı devir belgeleri (`RETAKE_*.md`) | **Tamam**, her pakette güncellenir |
| P0-4 | Git geçmişini temizleme | **Onay bekliyor** |
| P0-5 | Public kişisel verilerin özel kasaya taşınması | **Plan hazır, onay bekliyor** |

## P1 — yapay zekâ, model, kalite, performans

| ID | İş | Durum |
| --- | --- | --- |
| P1-1 | LoRA katkısının ölçülebilir kanıtı (#153'ün güncel koda taşınması) (R52) | **Tamam (birim + sahte motor)**; gerçek işte gözlenmeli |
| P1-2 | Fotoğraf analiz profili (Image Intelligence) (R53) | **Gölge mod** (sentetik testli; gerçek iş verisi bekleniyor) |
| P1-3 | İşlem planı / orkestrasyon önerisi, adaptif aday bütçesi (R53) | **Gölge mod** |
| P1-4 | Çok boyutlu kalite sözleşmesi, ölçülemeyen = `unmeasured` (R53) | Kısmen: profil alanları `unmeasured` sözleşmesiyle; sonuç tarafı boyut tablosu açık |
| P1-5 | Planı motora bağlama (aday bütçesi, erken durdurma) | Bekliyor: P1-2..4 GPU kalibrasyonu |
| P1-6 | Hedef poza göre referans seçimi (açı bankasından) | Planlandı |
| P1-7 | Kişisel LoRA bağımsız doğrulama seti | Kullanıcı yeni oturum fotoğrafları çekmeli |
| P1-8 | GPU kaynak paneli (VRAM/RAM tepe, model yükleme süreleri) `/health`'te | Planlandı |
| P1-SEC-3 | Otomatik güncellemede imzalı etiket doğrulaması | Planlandı |

## P2 — kullanıcı deneyimi

| ID | İş | Durum |
| --- | --- | --- |
| P2-1 | Analiz profilini ve planı sonuç raporunda gösterme (R53) | **Tamam** (rapor satırları) |
| P2-2 | Sürüklenebilir önce/sonra, senkron yakınlaştırma | Kısmen var (sonuç stüdyosu); denetlenecek |
| P2-3 | Çok aday karşılaştırma, toplu işleme | Planlandı |
| P2-4 | Şifreli kişisel yedek | Planlandı |
| P2-5 | MediaPipe CDN varlıklarını kendi Hosting'imizden sunma (tedarik zinciri) | Planlandı |

## R55 programı — paket tablosu (16 Aralık'tan itibaren)

Her paket: ayrı PR, CI yeşil, canlı doğrulama. "GPU" sütunu yalnız gerçek GPU işinden
gelen kanıtı gösterir; sahte motor testi GPU testi sayılmaz.

| Paket | İş | Öncelik | Durum | Test | GPU | PR |
| --- | --- | --- | --- | --- | --- | --- |
| A | R54 doğrulama, motor tarafı baş ölçeği kapısı, öneri kuralı, sonucun korunması, belge tutarlılığı, benchmark iskeleti, GPS geçmişi/özel kasa planı | P0 | **R55 (#182) + araçlar (#184) yapıldı**; R54 ilk GPU kanıtı alındı; geçmiş yeniden yazımı onay bekliyor | birim + sahte motor | R54 GPU: kapı çalıştı; R55 **ölçülmedi** | R55 |
| B | GPU ölçümü, aşama süreleri, erken durdurma (gölge) | P0 | **R56: aşama süreleri + VRAM/RAM ölçümü (yalnız rapor); R57: /health GPU; R63: FLUX bellek hatasında aynı tohumla bir yeniden deneme**; zamanlayıcı ve erken durdurma ölçüm bekliyor | birim + sahte motor | **ölçülmedi** (R56 raporu bekleniyor) | R56, R57, R63 |
| C | Kalite 2.0 + anatomi (büyük baş kimlik avantajı kazanmasın, çok ölçütlü değerlendirme) | P0 | **R58: büyük başı küçültüp ölçek + kimlik + doğallığı birlikte ölçen gölge deney; R59: kimlik + baş ölçeği + doğallık birlikte seçim (gölge); R64: baş kenarı geçişleri bölge bölge (yalnız rapor); R65: baş açısı ve ifade farkı (yalnız rapor); R66: yüzdeki ışık yönü ve gölge derinliği (yalnız rapor); R67: bunları tek satırda toplayan otomatik kalite özeti; R68: yüz genişlik/yükseklik oranı ve göz aralığı (yalnız rapor)** | birim + sahte motor | **ölçülmedi** (ayna fotoğrafı raporu bekleniyor) | R58, R59, R64–R68 |
| D–F | Image Intelligence 2.0, referans seçimi, orkestrasyon | P1 | Bekliyor | — | — | — |
| G | Kişisel LoRA | P1 | **Onay gerekir** | — | — | — |
| H | Gerçekçilik: ten rengi, ışık | P1 | **R60: yeniden çizimde ten kayması ölçümü; düzeltme kapalı bayrak** | birim + sahte motor | **ölçülmedi** | R60 |
| I–O | Yeniden çizim 2.0, iş kuyruğu, özel kasa, imzalı güncelleme, kota, göz/ifade, 360° | P1/P2 | I: R58 gölge deney, **R62 diğer kişilerin yüzlerini koruma (güvenlik)**, **R69 maske dışı piksellerin korunması (kutu dışı ölçüm + tam çözünürlükte yerleştirme)**; **J/L: R61 otomatik güncelleme güvenilirliği (testten geçmiş ara sürüm, meşgul motoru bekleme)**; **N: R65 baş açısı ve ifade farkı (yalnız rapor)**; diğerleri bekliyor (K ve imzalı güncelleme onay gerektiren adımlar içerir) | birim | PC kurulumu **doğrulanmadı** | R61, R62, R65, R69 |
| P | NVIDIA | P2 | **Onay gerekir** | — | — | — |
| Q–W | Araştırma notları, GPU benchmark, Studio 2.0, modülerleştirme, iOS, E2E, son doğrulama | P2 | Bekliyor | — | — | — |

## Sıradaki paketler (öneri sırası)

1. ~~R52~~ tamam.
2. ~~R53~~ tamam (gölge mod).
3. R53 gölge mod verisini kullanıcının gerçek işlerinden topla → eşikleri kalibre et.
4. P1-5: plan → aday bütçesi (yalnız ölçülmüş süre/kalite kazancıyla).
5. P1-8 GPU paneli, P1-6 poz duyarlı referans seçimi.
6. P2-3 çok aday karşılaştırma.

## Engellenenler (erişim/donanım)

- ~~Kota engeli~~ **çözüldü 16 Aralık (R54 canlıda).** Geçmiş: **Firebase Hosting depolama kotası doldu (16 Aralık):** R51.1'den beri her deploy HTTP 429 ile reddediliyor; canlı site R50.1'de kaldı (GPS'li 14 fotoğraf dahil). Çözüm: eski Hosting sürümlerini silmek (`node tools/firebase_hosting_storage.cjs prune --keep 2`, önce kuru çalışma) — kalıcı silme olduğu için kullanıcı onayı gerekir. Ücretli Blaze planı kural dışı.

- Gerçek GPU testleri: bulut oturumunda GPU yok, kullanıcı bilgisayarı bağlı değildi.
- iOS: Xcode/simülatör/cihaz yok; lisanslı yüz değiştirme ağırlığı yok.
- NVIDIA API yetenek doğrulaması: anahtar yok, kişisel fotoğraf gönderimi onay ister.

## R70 — belirsiz poz güvenliği (17 Aralık)

- D/F: R57 sahil raporunda no-mesh + sert yan ışık, 24 tur, 1595 sn, 0.4628/0.8725 kosinüs. R70 tarayıcıda ölçülemeyen pozu zor olarak sınıflandırır; mevcut ücretsiz baştan çizim yolunu açık kullanıcı onayıyla önerir. Motor planı yalnız gölge modda değişir. Gerçek GPU A/B bekliyor.
- Sonraki bağımsız işler: gözlük çerçeve/sap/kalıntı segmentasyonu ve kalite kapısı (önce gölge); poz/saç/örtülme için güven ölçümü; arama durgunluğu ve yöntem değişimi (önce gölge); CPU/model yükleme telemetrisi; izinli sentetik regresyonlar. Mevcut maske, diğer yüz koruması ve ücret/onay kuralları değişmez.
- Kullanıcı görselleri, embedding ve yollar repo/CI içine alınmaz. R69 yerel motor raporda görüldü fakat R57 üretimine geriye dönük kanıt değildir.

### R71 — açık aksesuar tercihleri

- Kullanıcı seçimiyle gözlük, şapka ve küpe koru/kaldır seçenekleri, ücretsiz yerel baştan çizim yoluna aktarılır. Klasik swap ile çelişirse durur; yerel model yoksa harici sağlayıcıya geçmez. Başarısızlıkta sessiz swap geri dönüşü yok.
- Talimat üretim ve cilalama raporunda ölçülmedi olarak gösterilir. Bu paket segmentasyon veya kalıntı tespiti değildir; otomatik doğrulama ve gerçek GPU A/B hâlâ açık.

### R72 — kaynak telemetrisi

- Windows/Linux cihaz geneli CPU ortalama/tepe kullanımı, örnek sayısı; VRAM/RAM korunur. RAM ölçülemese de örnek sayısı sınırlanır. Model yükleme ve süreç başına CPU/GPU ayrıştırması açık; hızlanma iddiası yok.

### R73 — görsel eleştirmen ve durgun arama kanıtı

Göz hizasına dönüştürülmüş sol/köprü/sağ bölgelerde koyu çizgisel piksel oranı (her yerel yeniden çizim adayı, gölge); bu segmentasyon veya kalıntı yokluğu doğrulaması değildir. Ultra doğrulanmış kimlik skorlarının sırasından düşük kimlik durgunluğu ölçülür; ilk eşik turu raporlanır, yöntem henüz değişmez. Gerçek GPU kalibrasyonu ve bağımsız aksesuar sınıflandırma/onarım açık.

### R74 — FLUX işçi aşama süreleri

Yerel yeniden çizimin başarılı tek seferlik FLUX işçisinde girdi, model yükleme, CUDA senkronizasyonu dahil üretim ve PNG/base64 kodlama ayrı duvar saati ölçümleri. Eski işçiyle uyumlu, hatalı ölçüm yok sayılır. Süreç başlatma/başarısız yeniden denemeler ve saf GPU çekirdek süresi bu ölçümün dışında; FaceFusion model yükleme ayrı açık.

### R75 — sınırlı otomatik alternatif (deneysel, varsayılan kapalı)

Otomatik swap tamamlanınca R73 doğrulanmış düşük kimlik durgunluğu varsa ve sonuç hâlâ hedefin en az 0.079 altında ise, açık kullanıcı tercihiyle aynı yerel motorda en çok 2 yeniden çizim adayı. Harici sağlayıcı, uzaktan motor, aksesuar tercihi, elle swap veya her işten önce sor etkinse çalışmaz. Eski sonuç seçili kalır, cilalama ve geri dönüş döngüsü yok. Daha erken tur durdurma ve otomatik kazanan seçimi ayrı GPU A/B bekler.

### R76 — bakış yönü (yalnız rapor)

17 Aralık GPU raporunda (motor r69) sonuç kameraya bakarken fotoğraftaki kişi yana bakıyordu; R65 bunu göremedi. Göz beyazının iris çevresindeki dağılımından bakış yönü tahmini her teslim edilen aday için raporlanır (`X-Retake-Redraw-Gaze`). Seçimi değiştirmez; gerçek GPU raporlarında tutarlılık bekleniyor. Aynı rapor R69'u doğruladı: kutu dışı 0 piksel.

### R77 — R74/R75/R76 dal uzlaştırması

R76 main'e bağımsız girdi; R74 ve R75 başarılı eski CI'larına rağmen R76 ile ortak revizyon ve CORS çakışması yaşadı. R77 üçünün kodunu birlikte korur, R75 varsayılan kapalıdır. R74/R75 önceki bağımsız CI kanıtı, birleşik R77 CI yerine geçmez.

### R78 — teslim güvenliği

Baş kapısından geçmeyen aday artık normal sonuç geçmişine girmez. En yüksek kimlikli ilk aday geçmiyorsa seçilen uygun aday gösterilir; tümü reddedilirse önceki sonuç korunur, yeni başarılı sonuç oluşturulmaz. R75 karşılaştırması önceki seçimi korur. Adaya özel kalite özeti doğru sıra numarasına bağlanır, rank-1 ton/kenar/ışık ölçümü başka adaya kopyalanmaz. Motor ölçümü nihai tarayıcı piksel ölçümü olarak sunulmaz. Yeni model/kalite eşiği yok.

### R79 — nihai PNG piksel bütünlüğü

Tarayıcı tam çözünürlükte birleştirdiği PNG'yi yeniden çözer; baş kutusu dışı ve korunan yüz piksellerini 256×256 parçalarla karşılaştırır. Ölçülemeyen veya fark bulunan native çıktı teslim edilmez; mevcut motor kopyası karşılaştırma olarak kalır. 64 MP üstünde native birleştirme yapılmaz. Ölçüm RGBA canvas pikselidir, EXIF/renk profili veya nihai ArcFace garantisi değildir.

### R80 — yerel kalibrasyon genişletmesi

Yeni ölçümler sayısal allowlist ile benchmark'a eklenir, aday sırası ve kategori/derinlik ayrımı korunur. Gerçek seed/model/ayar eşitliği ayrıca kullanıcı tarafından sağlanır; otomatik A/B kanıtı değildir.


### R81 — doğrulanmış native teslim ve aday kanıtı

R78–R80 ana dala alındı (PR #209–211). R81: replace modunda nihai PNG kanıtı başarısız/ölçülemeyen adayın motor kopyası normal sonuç olarak verilmez. Baş kapısından geçen doğrulanmış diğer adaylar değerlendirilir; hiçbiri geçmezse önceki sonuç korunur. Compare modu açıkça motor kopyası ve doğrulanmış native karşılaştırmayı ayırır. Ölçüm, yeniden çözülmüş RGBA ile sınırlıdır; motorun kalite revizyonu r77, web kabuğu v84. Yeni model veya kalibre edilmemiş kalite eşiği yok. Gerçek tarayıcı ve GPU A/B bekliyor.


### R82 — sonuç kökeni ve yerel web benchmark izolasyonu

Motor r77 ile web kabuğu v85 ayrı izlenir. Sonuç oluşturulduğunda web kabuğu kaydedilir; sonradan açık olan sayfadan sürüm tahmin edilmez. Kimlik pekiştirmesinde önceki PNG kanıtı yalnız ara aşama kanıtıdır, nihai çıktı değildir. Eksik indirilen adayın sıra numarası boş bırakılır; listeler kaymaz. `quality_benchmark.py report-web` aynı motor revizyonunda iki doğrulanmış web kabuğunu karşılaştırır; bilinmeyen sürümleri dışlar. Gerçek GPU/tarayıcı doğrulaması bekler; kalite kararını değiştirmez.


### R83 — referans kapsamı ve gölge poz/kalite önerisi

Kullanılabilir referanslar sıralama bütçesinden önce filtrelenir; kullanılamayan bir dosya FLUX'un sınırlı referans yuvasını tüketmez. Öz-test hedefi dışlanmaya devam eder. Mevcut poz-önce sıralama korunur; alternatif poz ve kalite sıralamasının örtüşmesi yalnız gölge modda, toplam sayılar olarak raporlanır (referans kimliği, embedding ve dosya yok). Eksik poz/kalite ölçümü alternatif kazanç sayılmaz. Web kabuğu v86, motor r77. Yeni model yok; fiziksel GPU A/B açık.

### R84 — işlemsel ten rengi onarımı

R60 deneysel düzeltmesi artık yeni PNG'nin tam görüntü ve seçili yüz kırpımı kimliğini tekrar ölçer; baş ölçeği ve korunan pikselleri kontrol eder. Ton iyileşmez, kimlik geriler veya kanıt eksikse eski bayt ve skor korunur. Onaylanan adayda sonraki ölçümler yeni pikselleri kullanır; önceki rescale gölge deneyi ara aşamadır. Varsayılan kapalı. Tarayıcı nihai PNG kimliği, diğer onarımlar ve gerçek GPU A/B ayrı açık.

### R85 — izinli düşük kimlikte erken grid durdurma

Mevcut deneysel yerel alternatif açıkken, Derin/Maksimum modda en az 12 doğrulanmış tur + 4 durgun seçim turu + son 6 turda tepe kazanımı en çok .004 ve hedefe en az .08 uzaklık varsa kalan grid durabilir. Yerel FLUX yapılandırması gerekli; harici, manuel, öz-test ve pekiştirme hariç. İnce ayar/finalist aşamaları değişmez; R75 en çok iki karşılaştırma adayı koşullu çalışır. Varsayılan kapalı, gerçek GPU süre/kalite A/B bekliyor.

### R86 — gerçek yerel semantik yüz maskesi adaptörü

Kurulu FaceFusion BiSeNet dosyası ve yerel hash doğrulanır; 5 nokta ile FFHQ hizalama, CPU ONNX çıkarımı, belgelenmiş sınıflardan ayrı piksel maskeleri üretilir. `RETAKE_REDRAW_SEMANTIC_PARSE=1` deneysel; varsayılan kapalı, dosya indirme yok. Fotoğraf/aday başına gözlük etiketli piksel sayısı raporlanır, kalıntı yokluğu/onarıldı kanıtı değildir. Saç/sakal/şapka sözleşmesi ve bölgesel üretim açık. Gerçek ağırlıkla GPU/CPU PC doğrulaması bekliyor.

### R87 — ücretsiz Hosting güvenliği

Otomatik yayın öncesi GitHub yayın geçmişinden doğrulanmış Hosting storage 429 engeli kontrol edilir; açık manuel yeşil-main dispatch veya başarılı gerçek deploy ile tekrar denenir. Ham yayın seti boyutu raporlanır (proje kota kullanımının ölçümü değildir). Prune canlı finalized sürüm yoksa durur, her kalıcı silmeden önce canlı işaretçiyi tekrar okur. Kendi kendine silme/Blaze yok. 17 Aralık kota engeli çözülmedi; kullanıcı yetkili depolama raporu ve açık silme onayı gerekir.

### R88 — semantik maskeden sınırlı piksel onarımı

Yerel BiSeNet maskesi ters affine ile kırpım koordinatına taşınır. Açık gözlük kaldır tercihi ve `RETAKE_REDRAW_EYEWEAR_REPAIR=1` birlikte varsa, aynı işteki ikinci uygun adaydan ölçülü gözlük maskesine en fazla bir piksel aktarım önerisi. Donör uygun semantik sınıfta olmalı, hedef göz/kaş etiketine dokunulmaz, maskenin dışı ve diğer kişiler korunur. Yeniden tam ve seçili yüz kimliği, baş ölçeği, poz, semantik alan ve koyu çizgi kazanımı aranır; reddedilirse eski aday. Bu inpainting değildir, tüm gözlük sapı/gölge temizliği garantisi yok; gerçek ONNX/GPU A/B gerekli, varsayılan kapalı.

### R89 — tek komutlu yerel kalibrasyon ilk çalışan kapsam

Salt okunur ön kontrol, özel vaka manifesti, eşleştirilmiş ve açıkça etkinleştirilen localhost motoru, aynı seed ile baseline/ton/semantik/gözlük varyantı, gerçek iş API ve sayısal JSONL. Normal kullanıcı varsayılanı değişmez. Kurulu CRC ve yerel FLUX readiness doğrulanır, arşivlenmiş nihai PNG ve diğer deney profilleri henüz yok. Fiziksel A/B bekliyor.

### R90 — Firebase'den bağımsız yerel web

HEAD Git nesnelerinden sabit, allowlist/ignore ve referans manifesti kontrollü localhost:4173 web sunumu. Host/Origin/cross-site koruması; çalışma ağacı özel dosyaları ve Git içeriği sunulmaz. Mevcut motor ayrı 8765; Firebase gerekmiyor, ilk MediaPipe kurulumu için ağ gerekebilir. Gerçek tarayıcı ve Windows testi açık.

### R91 — kalibrasyon sonuç kanıtı
Motor PNG'sini gerçekten doğrula ve çöz; yerel sağlayıcı, model, deneme ve sahne geometrisi makbuzlarını kontrol et. Eşleştirilmiş JSONL farkları yalnız aynı model/revizyon/seed/boyut ile ölçülür. Dış bölge kanıtı motor bildirimi olarak ayrıdır. Otomatik kazanan veya varsayılan değişikliği yok; native PNG ve fiziksel GPU doğrulaması açık.

### R92 — tarayıcı nihai PNG geometrisi
R79/R81 koruma kapısından geçen gerçek native PNG üzerinde seçili yüz bölgesi tekrar FaceLandmarker ile ölçülür; çözünürlük ve baş ölçeği ayrı aday kanıtı olur. Karar ve kimlik skoru değiştirilmez. Motor ArcFace skoru nihai PNG kimliği değildir; JPEG dönüşümü ve sonraki pekiştirme bu kanıtı taşımaz. Gerçek tarayıcı/GPU ve nihai ArcFace açık.

### R97 — göz açıklığı yüksekliği (yalnız rapor)
R44 kontrast kontrolü, inmiş kapağın koyu kirpikleri fotoğrafın göz çizgisini doldurduğunda "matched" diyordu (17 Aralık scooter: tarayıcı 0,32→0,19 ve 0,29→0,17 ölçtü, motor "matched"). Fotoğrafın göz çizgisi içinde kapak teninden belirgin ayrışan satır sayısı fotoğraf ile sonuç arasında karşılaştırılır; `X-Retake-Eye-Height` raporlanır. Karar yalnız `RETAKE_EYE_HEIGHT_TRIGGER=1` ile mevcut doğrulanmış R44 onarımını tetikler, varsayılan kapalı. Gerçek fotoğrafta ölçüm ve tarayıcı geometrisiyle uyum açık.

### R98 — ağız açıklığı ve üst dudak bandı hizası (yalnız rapor)
R27 ağız onarımı, açıklığı içeren ağız bölgesini korele ettiği için kapanmış ağzı konum hatası sanıyordu (17 Aralık ayna: tarayıcı 0,24→0,05, motor `alignment-uncertain`). Çeneyle hareket etmeyen burun tabanı–üst dudak bandı ayrı ölçülür, korunan ağız içi kontrastıyla birlikte `X-Retake-Mouth-Alignment` raporlanır. Karar yalnız `RETAKE_MOUTH_ANCHOR_ALIGN=1` ile mevcut doğrulanmış R27 onarımının hizalama kapısını banda bırakır, varsayılan kapalı. Gerçek fotoğrafta ölçüm açık.

### R99 — gerçekçilik süreci çökme nedeni (yalnız rapor)
17 Aralık ayna işinde yerel gerçekçilik süreci rapor yazmadan kapandı ve kalan finalistler denenmedi; rapor nedenini vermiyordu. Çıkış kodu ve stderr sınıflanır (metin saklanmaz), çökme anındaki RAM doluluğuyla `X-Retake-Realism-Crash` raporlanır. Tek çökmeden sonra sonraki finalisti deneme yalnız `RETAKE_REALISM_CRASH_RETRY=1` ile, varsayılan kapalı. Gerçek çökme sınıfı ölçülmedi.

### R100 — ten ilişkisi farkı (yalnız rapor)
17 Aralık gece fotoğrafında ten düzeltmesi uygulandığı hâlde yüz çevresine göre yeşil kaldı; R31 adayı ölçülen farkın ×0,75'ini, en çok 5 Lab birimini düzeltiyor. Önce/sonra fark ve sınırın devreye girip girmediği `X-Retake-Tone-Drift` ile raporlanır. Tam eşleme yalnız `RETAKE_TONE_FULL_MATCH=1` ile, aynı kapılardan geçerek; varsayılan kapalı. Gerçek fotoğrafta ölçülmedi.

### R101 — RAM baskısının kaynağı (yalnız rapor)
17 Aralık kar fotoğrafı işinde sistem RAM'i %99,5'e çıktı, GPU ortalama %15 kullanıldı; rapor RAM'i kimin doldurduğunu söylemiyordu. Motor süreci ve alt süreçlerinin yerleşik belleği, sistem RAM tepesindeki payı, %95 üstü örnek payı ve Windows bellek taahhüdü `X-Retake-Resources` ile raporlanır. Karar değişmez; gerçek işte ölçülmedi.

### R102 — uyarlamalı tur bütçesi (gölge + deneysel bayrak)
Kar fotoğrafında kimlik 8. turda durdu, 16 tur ≈ 19 dk boşa gitti. Her turun süresi, kimliği ve korunan adayın kimlik/doğallığı izlenir; çok ölçütlü kural (kimlik +0,005 veya aynı kimlikte +3 doğallık) max'te 8, deep'te 6 turdan sonra 6/4 tur kazanımsızlıkta durur. Gölge başlık kazanılacak süreyi ve sonraki turların gerçek katkısını ölçer; çevrimdışı simülatör kopyalanan raporlarda çalışır. Kesme yalnız `RETAKE_ADAPTIVE_ROUNDS=1` ile. Gerçek işte ölçülmedi.

### R103 — aşama aşama CPU/GPU darboğazı (yalnız rapor)
GPU'nun %11–19 kullanımını açıklamak için kaynak örnekleri aşamalara dağıtılır; aşama başına GPU/CPU ortalaması, GPU'nun boşta kaldığı örnek payı ve tahmini darboğaz `X-Retake-Stage-Resources` ile raporlanır. Tahmin olarak işaretlenir, karar değişmez. Sıradaki adım (R104): bu veriler gelince bellek bütçesi; agresif bellek politikası gerçek Windows ölçümleri olmadan varsayılan olmaz.

### R104 — bellek bütçesi (gölge + kapalı deneysel koruma)
Model yükleyen her adımdan önce boş RAM ve Windows taahhüdü ölçülür; gölge başlık korumanın nerede bekleyeceğini söyler. `RETAKE_MEMORY_GUARD=1` yalnız sınırlı bekleme ve motorun kendi çöpünü toplama yapar; uygulama kapatma, öncelik veya sistem ayarı yoktur. Varsayılan olması gerçek Windows laboratuvar karşılaştırmasına bağlı.

### R106 — çok ölçütlü kalite (gölge)
Her aday kimlikle birlikte doğallık, en zayıf bölge, göz, ağız ve ton üzerinden karşılaştırılır; göz kapağı düşmesi, ağız açıklığı kaybı, güçlü ton kayması ve zayıf bölge veto sayılır. Dengeli seçim en çok 0,010 kosinüs kimlikten vazgeçebilir. Yalnız rapor; karar moduna geçiş laboratuvar kanıtı ve kullanıcı A/B onayından sonra.

### R107 — göz ve bakış (yalnız rapor)
Teslim edilen fotoğrafta her gözün koyu iris/göz bebeği merkezi fotoğrafa göre ölçülür (`X-Retake-Gaze-Shift`, göz genişliği cinsinden). Kayma ve iki gözün ters yöne gitmesi R106 gölgesinde uyarıdır. Düzeltme adımı yok; ölçüm gerçek laboratuvar verisiyle güvenilir çıkarsa düzeltme önce gölgede denenir.

### R108 — ağız ve dudak (yalnız rapor)
Dudak rengi ve parlaklığı ile görünen dişlerin parlaklığı, ağız çevresindeki cilde göre fotoğraf ve sonuçta karşılaştırılır (`X-Retake-Lip-Tone`). Solmuş/kızarmış dudak ve matlaşmış/fazla parlak diş R106 gölgesinde uyarıdır. Düzeltme yok; önce gerçek laboratuvar verisi.

### R109 — sakal ve bıyık (yalnız rapor)
Teslim edilen alt yüzün yanağa göre tonu kişinin 25 fotoğraflık profilindeki ilişkiyle karşılaştırılır, ince doku oranı ayrıca yazılır (`X-Retake-Beard-Tone`). Açık kalmış veya yumuşamış sakal R106 gölgesinde uyarıdır; mevcut `match_beard` değişmedi.

### R110 — ton ve ışık (gölge uyarlamalı seçim)
Fotoğrafın kendi ışık profili (gece, kar, renkli ışık, yüz yanında güçlü renk) ölçülür ve uyarlamalı ton adımının hangi ayarı seçeceği raporlanır (`X-Retake-Scene-Light`). R100 ayarı değişmedi; karar modu laboratuvar ve A/B sonrası.

### R111 — işçi dayanıklılığı: model yeniden yükleme ölçümü (yalnız rapor)
Her gerçekçilik finalisti için yerel süreç yeniden başlatılır ve difüzyon modelleri her seferinde yeniden yüklenir. Başlatma sayısı ile sürecin kendi bildirdiği yükleme ve işleme süreleri toplanır (`X-Retake-Realism-Reload`); sürekli açık kalan bir sürecin kazandıracağı süre tahmin olarak işaretlenir. Sürekli süreç henüz yok; bu ölçüm, yapılmaya değer olup olmadığını gerçek iş verisiyle göstermek için.

### R112 — kimliği sınırlayan etkenler (yalnız rapor)
Mevcut dinamik referans sistemi (tümü / güvenilir / uzlaşı / poz eşleşmeli / portre-4 havuzları, gerçek çıktı ArcFace ile seçilir) değişmedi. Her sonuç için kimliği neyin sınırladığı tahmin olarak yazılır (`X-Retake-Identity-Limit`): referanslarda yakın baş açısı yok, yüz kırpımda küçük, referans havuzları aynı sonucu veriyor, orijinal fotoğraf sonuçtan yüksek puan alıyor, sonuç zaten kişinin kendi fotoğraf düzeyinde. Sıradaki adım, laboratuvar verisi bu tahminleri doğrularsa havuz ve tur bütçesini sınıra göre yönlendirmek (gölgede).

### R113 — kendini düzelten görüntü motoru (gölge plan)
Bitirme zinciri zaten bir düzeltme döngüsüdür: göz, ağız, ten tonu, gren ve doku adımları bölgesel aday önerir, ölçer, yalnız doğrulanmış kazançla ve kimlik tabanı korunarak kabul eder, yoksa önceki görüntü kalır. R113, zincir sonrası hâlâ ölçülen her kusur (R106 uyarıları) için mevcut onarım adımını ve ne yaptığını raporlar, tetiklenmemiş adımlar için en fazla bir ek tur planlar (`X-Retake-Self-Correction`). Plan çalıştırılmaz; karar moduna laboratuvar ve A/B sonrası, varsayılan kapalı bayrakla alınır. Bakış, dudak ve sakal için henüz onarım yöntemi yok.

### R114 — akıllı kalite profilleri: adaptif bitirme (isteğe bağlı)
Standart / Derin / En yüksek profillerinin anlamı değişmedi. Derin ve En yüksek için ayrı bir "Adaptif bitirme (deneysel)" seçeneği eklendi (varsayılan kapalı, yalnız bu seçeneği bilen yerel motorda görünür). Açıkken sabit tur sayısı yerine R102 kazanım kuralı kullanılır: son turlar kimlik ve doğallıkta anlamlı kazanım getirmezse kalan grid turları atlanır, en iyi doğrulanmış aday korunur; ince ayar ve finalist kontrolleri aynen çalışır. Sonuç raporu durdurmanın olup olmadığını yazar (`X-Retake-Adaptive-Profile`). Gerçek GPU'da süre kazancı ve kalite kaybı ölçülmeden varsayılan yapılmaz.

### R149–R150 — optimizasyon ve kararlı sürüm (bekliyor)

R149 optimizasyonu gerçek GPU ölçümü olmadan yapılmadı: ölçülmemiş hız kazancı iddia edilmez, kaliteyi düşürebilecek hızlandırma açılmaz. Aday seçimi R147 çalışmalarındaki ölçülen en uzun aşamalara göre yapılacak. R150: kararlı sürüm adayı web v139 + motor r135; kararlı ilan R147 gerçek GPU sonuçlarından sonra. Ayrıntı ve kullanıcının yapacağı adımlar RETAKE_RELEASE_STATUS'ta.

### R148 — sürüm başına görsel karşılaştırma

Program sürüm başına kimlik, anatomi, saç, aksesuar kalıntısı, renk, maske, arka plan, süre, VRAM/RAM, başarısızlık oranı ve yeniden deneme ölçümünü istiyor. Yerel test laboratuvarı (`retake_benchmark`) kimlik, doğallık, süre, VRAM/RAM ve başarısız iş sayısını zaten karşılaştırıyordu. R148: motorun zaten ölçtüğü dört görsel denetim de özete ve karşılaştırmaya eklendi: saç uyumu (benziyor/farklı), bölgesel ayrıntı kontrolü (geçti/geçmedi), yeniden çizimde baş kutusu dışında değişen piksel sayısı (0 dışı kural ihlali) ve FLUX'un yeniden denenip denenmediği. İki sürüm arasında bunlardan biri kötüleşirse satırda "gerileme" yazar ve senaryo gerileme sayısına bir kez eklenir; bir tarafta ölçüm yoksa karşılaştırılmaz. Görsel piksel karşılaştırması (aynı fotoğrafın iki sürümdeki görüntüsünün farkı) yapılmadı: aynı tohumla bile GPU sonuçları birebir aynı olmadığından anlamlı eşik ancak gerçek GPU çalışmalarıyla belirlenebilir (R147, kullanıcının bilgisayarında). Motor ve web değişmedi.

### R146 — entegrasyon denetimi

Katmanlar arası denetim yapıldı ve CI koruması olarak bırakıldı (`tests/test_r146_integration_audit.py`). Bulgular: web'in okuduğu her `X-Retake-*` başlığı motorun CORS "expose" listesinde (tarayıcı okuyamazsa ölçüm sessizce "ölçülmedi" olurdu) — eksik yok. Motorun gönderip tarayıcıya açmadığı 10 başlık var; hepsi bilinçli (istek başlığı, gizli jeton, laboratuvar veya motor içi) ve artık açık bir listede tutuluyor: yeni bir başlık açılmadan eklenirse test kırılır. Web'in okuduğu her iş durumu alanı ve durum merkezinin okuduğu her `/health` alanı motorda var. Her `src/*.js` modülü uygulama kabuğu (`sw.js`) önbellek listesinde ve uygulama tarafından yükleniyor (kullanılmayan modül yok); kabuktaki her dosya depoda mevcut. Web'in beklediği kalite paketi ile motorun bildirdiği aynı, servis çalışanı ve tanı sürümü aynı. `tools/` altındaki 8 betik başka kodca içe aktarılmıyor; bunlar elle çalıştırılan komut satırı araçları (ör. kişisel veri seti hazırlama), modül değil. Davranış değişikliği yok.

### R145 — güvenilirlik matrisi (12 durum)

R141–R144 boşlukları kapattıktan sonra, programdaki on iki arıza durumu (GPU belleği yetmemesi, CUDA yokluğu, bozuk model, motor çökmesi, sayfa yenileme, çevrimdışı, yarım kalan iş, eşzamanlı iş, sürüm uyuşmazlığı, başarısız güncelleme, düşük disk, Firebase kotası) tek komutluk doğrulama raporuna (`.\tools\retake_full_validation.ps1`) "[Güvenilirlik]" bölümü olarak eklendi. Her satır: korumanın ne yaptığı, korumayı kanıtlayan test dosyası ve bu bilgisayarda şu anki durum (motorun `/health` yanıtı, model CRC denetimi, sürüm karşılaştırması, otomatik güncelleme kararı, yayın parmak izi). Araç hiçbir arızayı kullanıcının bilgisayarında taklit etmez; gözlemleyemediği durum "BİLGİ" ya da "ÖLÇÜLMEDİ" yazar, tamam sayılmaz. Bir test, her satırın andığı test dosyasının depoda gerçekten bulunduğunu denetler. Rapor yol, fotoğraf veya kullanıcı adı içermez. Web ve motor değişmedi.

### R144 — güvenilirlik: güvenli otomatik güncelleme ve kullanıcı verisi

İnceleme: doğrulanmış otomatik güncelleme yalnız `main` dalında, temiz çalışma ağacında, ileri sarma (fast-forward) ile ve GitHub testlerinden geçmiş commit'i kurar; motor meşgulse bekler, yerel test laboratuvarı çalışırken kurmaz, kurulumdan sonra motorun yeni kalite paketini bildirdiğini doğrular, doğrulanamazsa `git reset --keep` ile önceki commit'e döner ve o commit'i bir daha denemez. Güncelleme betiği `~/.retake` altındaki fotoğraflara, referanslara, kişisel modele, geçmişe ve eşleştirme koduna dokunmaz (yalnız eşleştirme kodunu okur). Boşluk: disk neredeyse doluyken güncelleme başlıyor, alma/geçiş/yeniden başlatma yarıda kalırsa geri almaya düşüyordu. R144: depo sürücüsünde 1024 MB'tan az boş alan varsa denetim yeni `low-disk` kararıyla bekler; hiçbir şey değişmez, commit suçlanmaz, sonraki denetimde yeniden denenir. Karar doktor raporunda ve durum merkezinde Türkçe görünür (her karar için etiket bulunduğu testle denetlenir). Motor değişmedi (r135); web v139.

### R143 — güvenilirlik: model bütünlüğü

İnceleme: FaceFusion modellerinin bütünlüğü (her `.onnx` dosyasının yanındaki `.hash` CRC32 değeri) yalnız elle çalıştırılan doğrulama aracında denetleniyordu; motor bozuk bir modelle açılıp işi yarıda bırakabiliyor, kullanıcı nedenini göremiyordu. Kişisel LoRA'nın SHA-256 meta denetimi zaten vardı. R143: denetim `tools/model_integrity.py` içinde ortak hale getirildi (doğrulama aracı aynısını kullanır). Motor açıldıktan 2 dakika sonra, yalnız iş yokken (iş sürüyorsa her dakika yeniden bakar) modelleri bir kez arka planda denetler; sonuç `/health` `model_integrity` alanında (durum, sayılar ve en çok 10 bozuk model adı; yol yok) ve durum merkezindeki "Modeller" satırında görünür. Hiçbir model silinmez, taşınmaz veya indirilmez; denetim hatası motoru durdurmaz. `RETAKE_MODEL_INTEGRITY=0` ile kapatılabilir. Karşılaştırma dosyası olmayan model "doğrulanamadı" yazılır, iyi sayılmaz. Motor r135, web v138.

### R142 — güvenilirlik: sayfa yenilenince yarım kalan iş

İnceleme: motor biten sonucu bir süre bilgisayarda saklıyor (yerel sonuç kurtarma) ama web iş kimliğini hiçbir yerde tutmuyordu. İş sürerken sayfa yenilenirse ya da kapanırsa motordaki iş sahipsiz kalıyor, GPU dakikalarca meşgul oluyor ve yeni iş "başka bir fotoğrafı işliyor" (409) ile reddediliyordu; kullanıcının bunu durdurma yolu yoktu. R142: (1) iş beklenirken yalnız iş kimliği, türü ve başlama zamanı bu sekmenin `sessionStorage`'ına yazılır (fotoğraf, dosya adı veya sonuç yazılmaz; iş bitince/iptalde silinir; 2 saatten eski kayıt yok sayılır). (2) İş sürerken sayfadan çıkmak ya da yenilemek tarayıcının "ayrılmak istiyor musun" onayını ister. (3) Sayfa açılınca böyle bir kayıt varsa motora işin durumu sorulur: iş sürüyorsa "Sayfa yenilenmeden önce başlatılan bir iş motorda hâlâ sürüyor" notu ve "Motordaki işi durdur" düğmesi çıkar (R137 iptal ucu); iş bitmişse sonucun bu sayfaya alınamadığı dürüstçe söylenir. Sonuç bu sayfaya geri getirilmez, çünkü yüz katmanı orijinal fotoğrafla birleştirilir ve fotoğraf artık sayfada yoktur; iş hiçbir zaman kendiliğinden yeniden başlatılmaz veya yeniden gönderilmez. Motor değişmedi (r134); web v137.

### R141 — güvenilirlik: düşük disk koruması

İnceleme (R141–R145 güvenilirlik listesi): GPU belleği yetmemesi (FLUX OOM yeniden denemesi, gerçekçilik süreci çökmesi), CUDA yokluğu (web işi başlatmaz, doktor uyarır), bozuk model (doğrulama aracının CRC denetimi, kişisel model meta denetimi), motor çökmesi, eşzamanlı iş (tek GPU kilidi, 409), sürüm uyuşmazlığı (kalite paketi karşılaştırması), başarısız güncelleme (geri alma ve sorunlu sürümü engelleme), Firebase kotası (sürüm saklama sınırı) için kod ve test vardı. Disk dolu durumu yalnız doktor aracında uyarılıyordu: motor, neredeyse dolu diskte işi başlatıp aday, önbellek ve kurtarılan sonuç yazarken yarıda kalabiliyordu. R141: motor iş başlatmadan önce geçici klasör ve kullanıcı klasörü sürücüsünde boş alanı denetler; varsayılan 2048 MB altında (ortam değişkeniyle 512–51200 MB arasında ayarlanabilir) işi GPU kilidini almadan 507 ve Türkçe açıklamayla reddeder ("fotoğrafların ve modellerin silinmedi"). Okunamayan disk işi engellemez. Bu "daha az uygulama" yönünde bir güvenlik düzeltmesidir (R55 §4.5 istisnası). `/health` artık `disk_free_mb` ve `disk_min_mb` verir; durum merkezinde "Disk" satırı görünür. Hiçbir dosya silinmez. Motor r134, web v136.

### R140 — stüdyo: kalite kontrol merkezi

İnceleme: bir sonucun ölçümleri seçilince tek bir uzun bilgi satırında (" · " ile birleştirilmiş 40'tan fazla parça) gösteriliyordu; hangi kontrolün geçtiği, hangisinin uyarı verdiği, hangisinin hiç ölçülmediği bir bakışta görülemiyordu. R140: sonuç araçlarına açılır "Kalite kontrol" bölümü eklendi. Seçili görünüm için on kontrol satırı: kimlik (ArcFace kosinüsü, orijinalle karşılaştırma; yüzde olarak gösterilmez), maske dışı koruma (yüz katmanında tarayıcının denetimi, yeniden çizimde motorun baş kutusu dışı ölçümü), bölgesel ayrıntı, doğallık ölçümleri (80 altı uyarı), ten ve renk, saç uyumu, aksesuar kalıntısı, süre, GPU ve bellek, kalite paketi. Durumlar: tamam / uyarı / sorun / bilgi / ölçülmedi; özet satırı sayıları verir. Yalnız mevcut sonuç başlıkları ve tarayıcı denetimi kullanılır; yeni ölçüm uydurulmaz, ölçülmeyen kontrol geçmiş sayılmaz. Bölgesel düzeltme görünümünde kimlik "yeniden ölçülmedi" yazar. Bu satırlar R146–R150'deki sürüm başına kalite ölçümünün (kimlik, anatomi, saç, aksesuar, renk, maske, süre, VRAM) ekrandaki karşılığıdır. Eski uzun bilgi satırı ayrıntı için korunur. Motor değişmedi (r133); web v135.

### R139 — stüdyo: motor ve GPU durum merkezi

İnceleme: motorun `/health` yanıtı GPU belleği (`gpu`), otomatik güncelleme durumu (`auto_update`), meşguliyet (`busy`), son işin kaynak ölçümü (`last_job_telemetry`), deneysel bayraklar, sonuç kurtarma ve kişisel model durumunu zaten veriyordu; ama stüdyo bunları yalnız "tanı raporunu kopyala" metninde kullanıyordu. Kullanıcı motorun güncel olup olmadığını, GPU belleğini ya da deneysel bir ayarın açık kalıp kalmadığını ekranda göremiyordu. R139: motor kartının altına açılır "Motor ve GPU durumu" bölümü eklendi. Satırlar: bağlantı, CUDA, kalite paketi (bu web sürümünün beklediğiyle karşılaştırılır: aynı / yeni / eski / doğrulanamadı), otomatik güncelleme (son karar Türkçe, son denetim zamanı, kurulu commit, engellenen sorunlu sürüm sayısı), GPU adı ve VRAM/kullanım, şu an meşgul mü, son işin süresi ve kaynak tepe değerleri, açık deneysel ayarlar (varsayılan hepsi kapalı), sonuç kurtarma ve kişisel model durumu. Yalnız mevcut `/health` okunur; ek istek veya yeni motor ucu yok, fotoğraf gönderilmez. Ölçülmeyen her alan "ölçülmedi"/"bilinmiyor" yazar; hiçbir alan varsayılan olarak iyi gösterilmez. Bölüm açılınca ve "Yenile" ile yeniden okunur. Motor değişmedi (r133); web v134.

### R138 — stüdyo: bölgesel düzeltme fırçası, geri al/yinele

İnceleme: stüdyoda bölgesel maske düzenleme, bölgesel yeniden üretim ve geri al/yinele yoktu. Bir sonucun yalnız bir bölgesi (ör. kaş, ağız kenarı, saç çizgisi) kötü olduğunda tek yol gücü bütün yüz için düşürmek ya da işi baştan çalıştırmaktı. R138: "Düzelt" penceresinde yumuşak bir fırçayla boyanan yerler orijinal fotoğrafa döner ("Orijinale boya"); "Sonuca boya" bunu geri alır. Fırça boyutu, Geri al / Yinele (Ctrl+Z, Ctrl+Shift+Z, Ctrl+Y), "Alanı göster" ve [ ] kısayolları var. Önizleme en çok 1024 piksel kenarda boyanır; kaydedince maske tam çözünürlüğe yumuşak biçimde büyütülür ve sonuç **yeni bir görünüm** olarak eklenir, kaynak görünüm değişmez (geçmişte korunur). İşlem tamamen tarayıcıda yapılır; fotoğraf cihazdan çıkmaz, motor çağrılmaz. Düzeltme yalnız pikselleri orijinale doğru taşır; motorun yüz maskesi dışındaki pikseller zaten orijinal olduğundan maske dışı koruma bozulmaz. Yeni görünümün kimlik benzerliği yeniden ölçülmez ve "en benzer" seçiminde aday olmaz; bilgi satırı değişen alanın ne kadarının orijinale döndüğünü ölçerek yazar. Yeniden çizilmiş (generative) fotoğraflarda sunulmaz, çünkü orijinali içine boyamak iki başı üst üste bindirir. Kapsam dışı (dürüstçe): bölgesel **yeniden üretim** (yalnız seçili bölgeyi motorda yeniden çizmek) motor tarafında yeni karar mantığı ve gerçek GPU testi gerektirir; R55 §4.5 gereği gölge modda ve ölçümle gelmeli, bu pakette eklenmedi. Kuyruk da eklenmedi (motor tek GPU işi çalıştırır). Web v133; motor değişmedi (r133).

### R137 — stüdyo: gerçek aşama bilgisi, ölçülmüş süre ve iptal

İnceleme: bekleme ekranı motorun gerçek aşamasını (`stage`), adım/toplamı ve kalan süreyi zaten gösteriyor; kalan süre motorun bu bilgisayarda ölçtüğü aşama sürelerinden (`StageTimings`) hesaplanıyor, ölçüm yoksa hiç gösterilmiyor (uydurma yüzde yok). Yeniden denemek için ana düğme aynı ayarlarla yeniden başlatıyor ve önceki sonuçlar korunuyor. Eksik: iptal yoktu. "Şimdi bitir" (R117) yalnız Ultra aramayı kısaltıp en iyi adayı teslim ediyor; yeniden çizim ve doğrudan portre işleri durdurulamıyordu, sekmeyi kapatmak da motordaki işi durdurmuyor ve GPU dakikalarca meşgul kalıyordu. R137: motorda `POST /api/jobs/<id>/cancel` (eşleştirme gerekli) yalnız bir bayrak koyar; iş kendi iş parçacığında bir sonraki güvenli noktada (aşama geri çağrıları: adım geçişi, ince ayar/finalist/jüri başlangıcı, 7 dakikalık bekleme döngüsü, yeniden çizimde aday ve ölçüm adımları) `JobCancelled` ile durur. Bu bir `BaseException`; adaya özgü `except Exception` işleyicileri onu yutmaz, çalışan GPU adımının ortasında kesmez, bütün `finally` temizlikleri çalışır ve GPU kilidi bırakılır. İptal edilen iş sonuç üretmez; durum `error` + `cancelled: true` (eski web sürümleri bunu sıradan bir hata mesajı olarak gösterir). Web: bekleme ekranında "İptal et" (yalnız alanı bildiren motorda, onay penceresiyle); kabul edilince "İptal istendi"; iş bitince başlık "İş iptal edildi", önceki sonuçlar korunur. Sınır (dürüstçe): yerel yeniden çizimde FLUX adayları üretilirken araya girilemez; iptal adaylar bitince (ölçümden önce) gerçekleşir. Ücretli sağlayıcıya gönderilmiş istekler geri alınamaz (otomatik ücretli yol zaten yok). Kuyruk (sıra) eklenmedi: motor tek GPU işini kilitle çalıştırır, ikinci iş 409 ile reddedilir; gerçek kuyruk GPU testinden sonra değerlendirilecek. Motor r133, web v132.

### R136 — stüdyo: geçmiş ve sürümleri cihazda saklama (isteğe bağlı)

İnceleme: geçmiş (son 6 görünüm) ve R134 favorileri yalnız sekme belleğindeydi; sayfa yenilenince, tarayıcı kapanınca veya PWA telefonda arka planda kapatılınca bütün görünümler kayboluyordu (KNOWN_ISSUES #14). Ayrıca en benzer görünüm işareti ile favori işareti aynı ★ simgesini kullanıyordu. R136: "Görünüm geçmişini bu cihazda sakla" bölümü; "Son oturumu bu tarayıcıda sakla" seçeneği varsayılan kapalı (kişisel fotoğraf açık rıza olmadan diske yazılmaz). Açıkken hedef fotoğraf, en fazla 6 görünüm, favoriler, seçili görünüm ve yüz seçimi tarayıcının IndexedDB deposuna (`retake-private-result-history`) yazılır; en yeni oturum öncekinin yerine geçer; 200 MB üstü kaydedilmez ve önceki kayıt korunur. Sayfa açılınca kayıt varsa bölüm açılır, "Son oturumu geri yükle" ekrandakilerin yerine geçeceği için ekranda sonuç varsa onay sorar; "Kaydı sil" ayrı onayla siler; seçeneği kapatmak kaydı silmez (kullanıcı verisi silinmez). Modül ağa hiç istek atmaz (testli). Favoriler artık ♥ ile, en benzer görünüm ★ ile gösterilir. Motor değişmedi (r132), web v131.

### R135 — stüdyo: adayları yan yana karşılaştırma

İnceleme: R134 penceresi sonucu yalnız orijinalle karşılaştırıyordu; iki adayı (ör. Görünüm 2 ile Görünüm 4) aynı yakınlaştırmada karşılaştırmak için geçmişte ileri geri gitmek gerekiyordu. Ayrıca pencere sonucu hep %100 güçte gösteriyordu; güç kaydırıcısı düşükken indirilen görüntü pencerede görünenden farklıydı. R135: "Karşılaştır" seçimi (Orijinal veya geçmişteki başka bir görünüm, favoriler ★); "Yan yana" düzeni iki paneli aynı yakınlaştırma ve kaydırmayla gösterir (telefonda alt alta), "Üst üste" düzeni kaydırıcı ve "Önce" ile çalışır; L kısayolu. Karşılaştırılan aday geçmişten düşer veya gösterilen olursa Orijinal'e döner. Orijinalle karşılaştırırken sonuç seçilen güçte (indirmeyle aynı kural; yeniden çizim hep %100) gösterilir ve pencere bunu yazar; iki aday motordan geldiği gibi (%100) karşılaştırılır ve bu da yazılır. Yalnız görünüm; piksel ve indirme değişmez. Motor değişmedi (r132), web v130.

### R134 — stüdyo: sonuç inceleme penceresi

İnceleme: stüdyoda önce/sonra kaydırıcısı, basılı tutarak karşılaştırma, sürükle-bırak, son 6 sonucun geçmiş şeridi, erken bitirme, adım sayısına dayalı ilerleme ve orijinal çözünürlükte indirme zaten çalışıyor. Eksikler: tam ekran yoktu, yakınlaştırma yoktu (ince saç, göz ve dikiş kusurları telefonda görülemiyordu), geçmişte klavyeyle gezilemiyordu, beğenilen sonuç işaretlenemiyordu ve geçmiş dolunca en eski sonuç beğenilmiş olsa da atılıyordu. R134: sonuç araçlarına "İncele" ve "☆ Favori" düğmeleri; İncele penceresi (`src/studio.js` saf hesaplar + `app.js` bağlantısı) 1×–8× yakınlaştırma (tekerlek imlecin altındaki noktayı sabit tutar, çift tık 2×/sığdır, iki parmakla sıkıştırma), sürükleyerek kaydırma (resmin dışında boşluk bırakmaz), önce/sonra kaydırıcısı, "Önce" düğmesi, tam ekran (tarayıcı desteklemezse Türkçe uyarı), geçmişte önceki/sonraki ve kısayollar (←/→, +/−, 0, F, B, S; yazı alanında devre dışı). Favori sonuç geçmiş dolunca atılmaz (hepsi favoriyse en eskisi gider) ve şeritte ★ ile görünür. Yakınlaştırma yalnız görünümü büyütür; indirilen PNG'nin pikselleri değişmez. Sınır (dürüstçe): geçmiş ve favoriler yalnız bu sekmenin belleğinde; sayfa yenilenince kaybolur (kalıcı geçmiş/sürümler R137'de). Motor değişmedi (r132), web v129.

### R133 — otomatik kalibrasyon: öğrenme ve bağımsız test ayrımı

İnceleme: fotoğrafa göre parametre seçimi zaten var ve gerçek akışta: Ultra 24 varyasyonun her biri kimlik ağırlığı, ayrıntı/doku aktarım gücü ve baş uyum gücünün (`X-Retake-Variation-Params`) bir birleşimi; `ultra_calibration` her kişi (referans bankası) ve poz bağlamı için hangi varyasyonun ölçülü olarak en doğal çıktığını bu bilgisayarda öğrenip sırayı ona göre kuruyor (öz testlerde SSIM/ΔE, olağan işlerde doğallık/kimlik/ayrıntı vekili; yalnız sayı, görüntü yok). R125 referans ağırlıkları ve R38 adım bütçesi de geçmişten öğreniyor. Eksikler: (1) öğrenme ile sınama aynı işlerden yapılıyordu, aşırı uyum görülemiyordu; (2) sıfırlama yalnız kodda vardı, kullanıcıya sunulmuyordu ve dosyayı siliyordu. R133: her kişinin her beşinci işi bağımsız test işidir: öğrenmeye hiç katılmaz, yalnız o ana kadar öğrenilen sıranın bu işteki ölçülen sıralamayı doğru tahmin edip etmediğini sayar (eşitlikler, 0,005 altı fark, atlanır). En az 10 karşılaştırmada uyum ≥ 0,60 "destekleniyor", altı "kanıtlanmadı", az veride "yetersiz". `X-Retake-Calibration-Holdout` başlığı ve web tanısı bunu yazar; doğrulama aracı "[Kalibrasyon]" bölümünde kişi başına öğrenme ve test sayılarını verir. Sıfırlama: `.\tools\retake_full_validation.ps1 -KalibrasyonuSifirla` → motorun `/api/calibration/reset` ucu (eşleştirme kodu ve boşta motor gerekir); eski kayıt tarihli yedek olarak saklanır (en yeni 3), silinmez. Seçim kuralları değişmedi: test sonucu henüz sırayı etkilemiyor (gölge); "kanıtlanmadı" durumunda varsayılan sıraya dönme kararı GPU verisi birikince ve kullanıcı A/B'si ile verilecek. Programın saydığı diğer parametreler (LoRA gücü, FLUX guidance/adım/denoise, maske genişletme/yumuşatma, saç gücü, renk düzeltme, onarım gücü) fotoğrafa göre öğrenilmiyor; sabit veya ölçüm kapılarıyla seçiliyor. Bunlar için ayrı GPU kanıtı olmadan öğrenme eklenmeyecek. Motor r132, web v128.

### R132 — uçtan uca karşılaştırma: aynı koşullarla eski/yeni

İnceleme: 14 senaryonun hepsi test kataloğunda tanımlı (Paris ve güneş gözlüğü, sahil ve saç, önden, profil, düşük ışık, sert güneş, sakallı, gülümseme, kapalı ağız, uzak, küçük yüz, yüksek çözünürlük, kısmen kapalı, karmaşık arka plan). Kaydedilen isteğin baytları aynen tekrar oynatılıyor (aynı girdi); tohumlar deterministik (takas varyasyon tablosu, yeniden çizim `1009+7919·n`), parametreler her senaryonun ham motor başlıklarında; iptal, `-Devam` ve sürüm sabitleme (R116) testli. Eksik: çalışma bayrakları ve modelleri kaydetmiyordu, bu yüzden bir "gerileme" bayrak açılmasından mı yoksa motordan mı geldiği ayrılamıyordu. R132: her çalışma `run.json` içine koşulları yazar (`benchmark_catalog.run_conditions`: deneysel bayraklar, kimlik modelleri, yeniden çizim modeli, yüz iyileştirme, piksel büyütme, varsayılan derinlik, CUDA, öz düzeltme bütçesi, yeniden çizim tohumları; yol veya gizli bilgi yok). Rapor açık bayrakları yazar; `karsilastir` ve doğrulama aracının karşılaştırması önce koşul farklarını listeler ("Koşul farkı: Deneysel bayrak lip_repair: kapalı → açık"), fark yoksa "Koşullar aynı" der. Eski çalışmada koşul yoksa "doğrulanamadı" yazılır. Kapsam sınırı (dürüstçe): motor tekrarı referans seçimi, kimlik, maske, üretim, aday seçimi, renk ve son düzeltmeyi kapsar; tarayıcının baş ölçeği seçimi ve tam çözünürlükte yerleştirmesi tekrar oynatmada yoktur (rapor bunu yazar), bunlar web testleriyle sınanır. Motor ve web değişmedi.

### R131 — GPU performansı: 27 dakikalık işin ölçümü

İnceleme: motor her işte aşama sürelerini (`X-Retake-Stage-Timing`), kaynakları ve aşama darboğazını (R103) zaten ölçüyor, web tanısı tek iş için gösteriyor. Ama doğrulama aracının senaryo tekrarı yalnız toplam süreyi saklıyordu; 27 dakikanın nereye gittiği ve bir sürümden ötekine hangi aşamanın değiştiği görülemiyordu. R131: `benchmark_catalog.stage_seconds` her senaryonun aşama sürelerini saklar (bozuk değer atılır, tahmin edilmez); doğrulama raporu "[GPU süre dağılımı (motor ölçümü)]" bölümünde her senaryonun toplamını, en uzun üç aşamayı ve payını, aşamaya atanmamış süreyi yazar; "[Aşama süresi değişimleri]" önceki doğrulamaya göre %10 ve 5 sn'den büyük farkları listeler (daha küçüğü ölçüm gürültüsü sayılır). Ölçüm yoksa "ölçülmedi" yazar ve kullanıcıya 27 dakikalık fotoğrafı katalogla `-Calistir tam` çalıştırmasını önerir. Hız iyileştirmesi yapılmadı ve iddia edilmedi: hangi aşamanın hızlandırılacağı bu ölçümden sonra (R149) seçilecek. Motor ve web değişmedi.

### R130 — çok modelli düzenleme: yol haritası

İnceleme: yöntem seçimi iki yerde ve sabit kurallarla yapılıyor: tarayıcıdaki `chooseEditRoute` (değiştir / yerel baştan çiz; otomatik mod yalnız bu iki ücretsiz yolu seçer, ücretli Gemini/OpenAI yalnız açık seçim ve onay penceresiyle) ve takas içinde ArcFace + anatomi kapısı (HyperSwap/AlphaFace dönüşümlü). Gerçekçilik işçisi, kişisel LoRA, yerel NIM ve harici jüri ayrı, isteğe bağlı yollar. Bunları puanlayıp otomatik birleştirecek kalibrasyon verisi depoda yok; puan uydurmak yerine R130 her PC için dürüst bir harita çıkarır. `tools/model_orchestrator.py` `/health` yanıtından yol başına: kullanılabilir mi, varsayılan mı, fotoğraf dışarı çıkar mı, ücretli mi, GPU kalibrasyonu var mı (hepsi `false`). Motor `/health` içinde `orchestration` bloğu (hata işi bozmaz); doğrulama aracı "[Düzenleme yolları]" bölümünü yazar; web tanı raporu bu bilgisayardaki yolları sabit Türkçe etiketlerle listeler ve ücretli/dışarı gönderen bir yol varsayılan görünürse uyarır. Karar mantığı değişmedi. Otomatik hibrit seçim, R131–R133 GPU ölçümü ve kalibrasyonundan sonra. Motor r131, web v127.

### R129 — bölge bazlı öz düzeltme

İnceleme: R119 yürütücüsü (`RETAKE_SELF_CORRECTION=1`, kapalı) yalnız göz ve ağız adımlarını, bütün yüz için tek ek turla çalıştırıyordu; bir bölgenin onarımının komşu ölçümü bozup bozmadığına bakmıyor, süre sınırı yoktu. R129: (1) `RETAKE_SELF_CORRECTION_REGIONS=1` (kapalı) ile her bölge (göz, ağız) kendi tek ek turunu alır; bölge başına en fazla bir tur olduğu için döngü bölge sayısıyla sınırlı, tekrar etmez. (2) Komşu bölge koruması her zaman açık: kazanan öneri ancak komşu ölçüm o adımın anlamlı kazancından fazla kötüleşmediyse uygulanır (göz turu → bakış kayması, ağız turu → dudak/diş tonu); kötüleşirse bölge önceki pikselleri korur ("side-regressed-…"). Ölçülemeyen komşu engellemez ve öyle raporlanır. (3) Süre bütçesi `RETAKE_SELF_CORRECTION_BUDGET_S` (varsayılan 30 sn, 5–120): bütçe dolunca yeni tur başlamaz, başlamış tur yarıda kesilmez. `X-Retake-Self-Correction-Run` bölge sonuçlarını, süreyi ve bütçeyi yazar; web tanısı Türkçe. Sağlıkta `self_correction_regions` ve `self_correction_budget_s`. Motor r130, web v126. Ölçülmedi: GPU'da gerçek süre ve bölge sonuçlarının dağılımı.

### R128 — doğal yüz ayrıntıları: ifade kilidi ve onarımların kimlik etkisi

İnceleme: R119–R122 (öz düzeltme, bakış, dudak/diş tonu, sakal) ve R44/R27 göz–ağız onarımları zaten gerçek takas akışında, her biri ortak turnuvadan geçiyor; kimlik tabanı (`finishing_identity_floor`, ilk kabul edilen değerin 0,004 altı, hiç düşmez) fotoğrafın kendi yüzünün geri gelmesini sınırlıyor, R121 görünmeyen diş üretmiyor. Eksik olan: (1) bu sınırın her işte görünmesi, (2) yerel FLUX yeniden çiziminin "Natural expression" istemiyle açık ağzı kapatabilmesi, görünmeyen diş çizebilmesi ve bakışı değiştirebilmesi. R128: `X-Retake-Restoration-Identity` kabul edilen her onarımın ArcFace kosinüs farkını ve toplamını yazar (yüzde değil; web tanısı Türkçe). Tarayıcı 478 noktalı ağdan fotoğrafın ağız durumunu ölçer (iç dudak aralığı / ağız genişliği: <0,06 kapalı, >0,18 açık, arası bilinmiyor) ve yerel yeniden çizim isteğine `mouthState` ekler. `RETAKE_REDRAW_EXPRESSION_LOCK=1` (varsayılan kapalı) yerel isteme ölçülen duruma göre "dudakları kapalı tut, diş gösterme" / "ağzı fotoğraftaki kadar açık tut, yalnız görünen dişleri göster" ve "bakış yönünü ve göz kapağı açıklığını koru" cümlelerini ekler; kapalıyken `X-Retake-Redraw-Expression-Lock` neyin isteneceğini yalnız raporlar, varsayılan istem değişmez. Sağlıkta ve doğrulama aracında `expression_lock`. Motor r129, web v125. Ölçülmedi: modelin bu isteme ne ölçüde uyduğu (GPU A/B).

### R127 — gözlük kalıntısı ikinci bakışı (yalnız rapor)

Mevcut durum: R71 aksesuar tercihi (koru/kaldır/otomatik) yerel yeniden çizime iletiliyor; R73 motor her adayda ve fotoğrafta göze hizalı üç şeritte (sol şakak, köprü, sağ şakak) koyu çizgi payını ölçüyor ama sonuç yalnız ham sayı olarak tanıda kalıyordu; R86 anlamsal maske ve gözlük onarımı ayrı deneysel bayraklarda. R127 bu ölçümü aday başına karara çevirir: "kaldır" isteğinde fotoğrafta çizgi varken adayda en az iki şeritte çizginin yarısı (veya ≥%10) kalıyorsa "kalıntı olası", hepsi fotoğrafın ¼'ünün (veya %4) altına indiyse "belirgin çizgi ölçülmedi", arası "belirsiz"; fotoğrafta çizgi yoksa "ölçülemedi" (hiçbir zaman temiz denmez). Koru/otomatikte yalnız yarım kalmış çerçeve (bir şerit duruyor, diğeri gitmiş) "gözlük kısmen kalmış olabilir" diye işaretlenir — Paris tipi kalıntı. Aday etiketi, sonuç bildirimi ve tanı (`browser-redraw-eyewear-residue`) bunu yazar; seçilen adayda kalıntı varsa ve geçmişte temiz ölçülen aday varsa karşılaştırma önerilir. Aday seçimi değişmedi (§4.5); kaş ve kirpik ölçüm şeritlerinin dışında kalır, hiçbir piksel değişmez. Saç, gölge ve kaş da koyu çizgi verdiği için bu bir gözlük sınıflandırıcısı değildir. Yalnız web değişti: kabuk v124, motor r128 aynı. Ölçülmedi: gerçek Paris fotoğrafında isabet.

### R126 — saç uyumu ölçümü ve tam baş önerisi (yalnız rapor)

Kök neden (plaj fotoğrafı): Otomatik yöntem yüz büyük ve önden olduğu için "Yüz değiştir"i seçti; yüz değiştirme yalnız iç yüzü değiştirir, kafa, saç çizgisi ve saç girişten kalır. Yeni `tools/hair_match.py` hedefte ve 25 referansta yüz kutusunun hemen üstündeki saç çizgisi bandını ve şakak şeritlerini ölçer: aynı fotoğrafın teninden göreli saç açıklığı (Lab L), göreli saç rengi (a/b) ve bandın ten olmayan payı (saç yoğunluğu/saç çizgisi). Göreli değer sahne ışığının çoğunu götürür; arka plan banda girebildiği için karar yalnız büyük farkta ve referansların kendi yayılımının 3 katı üstünde verilir, en az 5 ölçülmüş referans gerekir, aksi halde "ölçülmedi". Referans yüz kutuları artık ArcFace raporunda tutulur (`reference_boxes`). Rapor `X-Retake-Hair-Match` (`v1;status=differs|similar|unmeasured;refs;reasons;luma;colour;coverage`); web tanısı Türkçe yazar ve yüz değiştirme sonrası saç farklı ölçüldüyse sonuç bildiriminde "Baştan çiz" yöntemini önerir. Yöntem seçimi değişmedi (§4.5 gölge kuralı). Üç kapsam: yalnız yüz = Yüz değiştir, tam baş + kimlik = Baştan çiz (FLUX.2 Klein saç dahil kafayı referanslardan çizer); ayrı bir "yüz + saç" maskesi henüz yok, çünkü saç segmentasyon modeli ve GPU doğrulaması gerekir (bilinen sorun #1). Motor r128, web v123. Ölçülmedi: gerçek fotoğraflarda eşiklerin isabeti; plaj senaryosu kullanıcının kataloğunda koşunca görülecek.

### R125 — fotoğrafa göre referans kalitesi ve ağırlıkları (isteğe bağlı, varsayılan kapalı)

Her referans için netlik (Laplace varyansı, ortak ölçek), ortalama parlaklık ve kırpılmış piksel oranı; hedef yüzün parlaklığıyla ışık uyumu ölçülür. Bulanık veya pozlaması kaybolmuş fotoğraf 1 oya iner, farklı ışıktaki fotoğraf bir adım düşer, poza yakın + net + ArcFace uyumu medyanın üstünde olan fotoğraf bir adım çıkar (1..3 içinde; ArcFace aykırısı asla yükselmez; en az 5 ölçüm gerekir). `X-Retake-Reference-Quality` her zaman gölge rapor; `RETAKE_REFERENCE_WEIGHTS=1` ağırlıkları havuzlara uygular, havuzlar yine üretilen sonucun ölçülmüş ArcFace puanıyla seçilir. Mevcut LoRA yeniden eğitilmedi; kimlik kalibrasyonu mevcut kendi-fotoğraf düzeyi (leave-one-out) ile sürer, ham kosinüs yüzde gösterilmez. Motor r127, web v122. GPU A/B kullanıcıda.

### R132 (ön adım) — tek komutluk tam doğrulama ve 21 senaryolu katalog

`.\tools\retake_full_validation.ps1`: depo / GitHub main / yerel motor / web sitesi sürümleri ayrı ayrı okunur ve karşılaştırılır; CUDA ve VRAM (`nvidia-smi`), FaceFusion model CRC32 bütünlüğü, test kataloğu hazır/eksik listesi, deneysel bayraklar; `-Calistir hizli|tam` ile hazır senaryolar mevcut test laboratuvarından çalışır ve önceki doğrulamayla karşılaştırılır. JSON + HTML rapor yalnız PC'de; fotoğraf, yol, dosya adı yok. Katalog R132 senaryolarıyla 21'e çıktı (güneş gözlüğü, plaj saçı, önden, profil, sert güneş, sakal, gülümseme, kapalı ağız, uzak, küçük yüz, yüksek çözünürlük, kısmi örtülme, karmaşık arka plan). Motor r126, web v121. Gerçek GPU çalıştırması kullanıcıda.

### R124 — önce anatomi seçimi ve kimlik yöntemi raporu (isteğe bağlı, varsayılan kapalı)
Ultra seçici kimlik öncelikliydi; R106 her adayda anatomi kusurlarını (göz kapağı düşmesi, bakış kayması/ayrışması, ağız açıklığı kaybı) ölçüyor ama yalnız raporluyordu. `RETAKE_ANATOMY_FIRST=1` ile seçici sarılır: anatomi kusuru ekleyen bir aday, ArcFace'i ne kadar yüksek olursa olsun, kusursuz adayın yerine geçmez; daha az anatomi kusuru olan aday, kimliği R106 bandı (0,010 kosinüs) içindeyse kusurlu adayın yerine geçer. Yalnız iki adayda da ölçülmüş anatomi sayılır; ölçülmemiş değer temiz sayılmaz. Görünüm kusurları (dudak/sakal tonu, ton farkı, zayıf bölge) bitirme adımlarına bırakılır. Diğer her durumda eski kural karar verir; bütün adaylar zaten kimlik kapılarından geçmiştir. Rapor `X-Retake-Anatomy-First` (`off` veya `v1;on;switched=n;kept_clean=n`), sağlıkta `anatomy_first`. Yalnız rapor olarak `X-Retake-Identity-Method`: her takas modeli (HyperSwap, AlphaFace) için aday sayısı, en iyi kimlik ve anatomisi temiz aday sayısı, seçilen sonucun modeli ve önce-anatomi seçiminin hangi modeli öne çıkaracağı; fotoğraf türüne göre yöntem seçimini öğrenmek için. Web tanısı Türkçe yazar. Revizyon r125, kabuk v120. Ölçülmedi: gerçek işlerde seçimin ne sıklıkla değiştiği ve kimlik maliyeti.

### R123 — sahneye uyarlanmış ten tonu (isteğe bağlı, varsayılan kapalı)
R100 ten tonu adımı her fotoğrafta aynı ayarı kullanıyordu (×0,75 ±5 veya operatör bayrağıyla tam eşleme); R110 sahneyi ölçüp hangi ayarın seçileceğini yalnız raporluyordu. `RETAKE_SCENE_TONE=1` ile bu seçim gerçekten uygulanır: yüzün yanında güçlü renk (pembe saç, renkli giysi) ten halkasını boyuyorsa adım atlanır; loş (gece) veya patlamış/parlak (kar) sahnede küçük adım korunur; nötr yüzeylerde ölçülen bir renk tonu sahneye aitse tam eşleme seçilir; sahne ölçülemezse operatörün ayarı kalır. Değişen yalnız ayardır: ton adımı yine yalnız yüz maskesi içindeki üst yüz tenine dokunur, fotoğrafın geri kalanı yeniden renklendirilmez ve sonuç yine ölçümlü turnuvadan (kimlik tabanı, görsel ve ayrıntı kapıları, en az 2 puan ton kazancı) geçmezse uygulanmaz. Rapor `X-Retake-Scene-Tone` (`v1;status=off` veya `v1;mode=…;reason=…;status=…`), `X-Retake-Skin-Tone` atlanınca `scene-skip`, sağlıkta `scene_tone`; R110 başlığındaki `tone_now` artık kullanılan ayarı yazar; web tanısı Türkçe yazar. R113 planı `scene-skip`i bilinçli ret sayar, yeniden denemez. Revizyon r124, kabuk v119. Ölçülmedi: gerçek kar/gece/kafe/ayna fotoğraflarında kabul oranı, eşiklerin uygunluğu.

### R122 — sakal onarımı (isteğe bağlı, varsayılan kapalı)
R109 teslim edilen sakalın kişinin kendi sakalından (25 fotoğraflık profil) belirgin açık kaldığını ve dokusunun yumuşadığını ölçüyordu. `RETAKE_BEARD_REPAIR=1` ile bitirme zinciri yalnız `beard-lighter` işaretinde çalışır: alt yüzde yanaktan zaten koyu olan, yani kıl benzeri pikseller kıl benzerliği oranında koyulaştırılır; kıllar arasındaki çıplak ten ve renk (Lab a/b) değişmez. Sakal dokusu kaybolmuşsa (`beard-smoothed`) hiçbir şey yapılmaz, çünkü dokusuz bir bölgeyi koyulaştırmak düz koyu bir yama olur; öneri alt yüzün ton yayılımını veya ince ayrıntısını azaltırsa da reddedilir. Her güç aynı ölçümlü turnuvadan geçer; kazanç kişinin sakalına olan farkın azalmasıdır, en az 4 L birimi. Rapor `X-Retake-Beard-Repair` (`off`, `matched`, `applied`, `texture-lost`, `flat-risk`, `no-profile` …), sağlıkta `beard_repair`, web tanısı Türkçe yazar. R113 gölge planı `beard-lighter` kusurunu bu adıma bağlar; doku kaybı (`beard-smoothed`) için yöntem hâlâ yok. Revizyon r123, kabuk v118. Ölçülmedi: gerçek fotoğraflarda kabul oranı, ince sakal ve kirli sakalda davranış.

### R121 — dudak ve diş tonu onarımı (isteğe bağlı, varsayılan kapalı)
R108 dudakların solduğunu, kızardığını, açılıp koyulaştığını ve fotoğrafta görünen dişlerin parlaklığının değiştiğini tene göre ölçüyordu; onarım yoktu. `RETAKE_LIP_REPAIR=1` ile bitirme zinciri işaretli dudaklara fotoğrafın kendi dudak/ten ilişkisini geri verir: her renk kanalı için tek bir kazanç, yalnız fotoğrafın dudak çizgisinin içinde, en fazla ±%20. Dişlere yalnız fotoğrafta dişler görünüyorsa dokunulur (aynı R108 kuralı); kapalı ağız veya fotoğrafta görünmeyen dişler için hiçbir şey üretilmez. Ağız açıklığı taşınmaz, kapatılmaz ve doldurulmaz. Her güç aynı ölçümlü turnuvadan geçer; kazanç R106 dudak hedefinin ölçeğindeki sapma azalmasıdır, en az 0,10. Rapor `X-Retake-Lip-Repair`, sağlıkta `lip_repair`, web tanısı Türkçe yazar. R113 gölge planı dudak ve diş kusurlarını bu adıma bağlar. Revizyon r122, kabuk v117. Ölçülmedi: gerçek fotoğraflarda kabul oranı, ruj ve sakal kenarında davranış, ±%20 sınırının yeterliliği.

### R120 — bakış onarımı (isteğe bağlı, varsayılan kapalı)
R107 iris/göz bebeğinin yer değiştirdiğini ölçüyor ama onaracak yöntem yoktu. `RETAKE_GAZE_REPAIR=1` ile bitirme zinciri, bakışı 0,12 göz genişliğinden fazla kaymış göz için orijinal fotoğrafın kendi göz içini (yalnız fotoğrafın göz açıklığı çizgisinin içi; kapaklar ve ten değil) sınırlı güçlerle geri önerir. Bakış yönü böylece orijinal fotoğraftan gelir; iris çizilmez veya taşınmaz, göz anatomisi değişmez. Gözün tamamı kaymışsa (kapak ve çevre ten hizası, iris dışlanarak ölçülür) ya da hiza doğrulanamıyorsa dokunulmaz. Her güç ilk turdaki aynı ölçümlü turnuvadan geçer (kimlik tabanı, ayrıntı ve görsel kapılar); kazanç bakış kaymasındaki azalmadır, en az 0,04 göz genişliği. Rapor `X-Retake-Gaze-Repair` (`off`, `matched`, `applied`, `alignment-uncertain`, `gain-insufficient` …), sağlıkta `gaze_repair`; web tanısı uygulandığında ve reddedildiğinde Türkçe yazar. R113 gölge planı artık bakış kusurunu bu adıma bağlar (`gaze-shifted=gaze:…`); R119 yürütücüsü bakışı çalıştırmaz. Revizyon r121, kabuk v116. Ölçülmedi: gerçek fotoğraflarda kabul oranı, gözlük ve yansımalarda davranış, eşiğin uygunluğu.

### R119 — öz düzeltme yürütücüsü (isteğe bağlı, varsayılan kapalı)
R113 yalnız plan yazıyordu: bitirme zincirinden sonra hâlâ ölçülen bir kusur varsa ve o kusurun onarım adımı hiç bakmamışsa (tetikleyici kaçırmış), bir ek tur öneriyordu. `RETAKE_SELF_CORRECTION=1` ile motor bu ek turu gerçekten dener; en çok bir tur, yalnız göz ve ağız adımları için. Göz adımı R97 açıklık yüksekliği tetikleyicisiyle, ağız adımı R98 ağız içi hizalamasıyla yeniden çalışır; önerilen her güç ilk turdaki aynı ölçümlü turnuvadan geçer (kimlik tabanı, ayrıntı ve görsel kapılar, asgari kazanç). Kazanan yoksa görüntü değişmez. Zaten denenip reddedilmiş veya uygulanmış bir onarım tekrar denenmez, ölçülemeyen bir kusur denenmez, döngü yoktur. Ten, gren ve doku adımları planda kalır (yürütülmez). Hata işi bozmaz. Rapor `X-Retake-Self-Correction-Run` (`off`, `v1;step=none` veya `v1;step=eyes|mouth;result=applied|identity-rejected|gain-insufficient|...`), sağlıkta `self_correction_executor`. Gerçek GPU kanıtı olmadığından varsayılan kapalı. Revizyon r120, kabuk v115. Ölçülmedi: ek turun gerçek fotoğraflarda ne sıklıkla kabul edildiği, süre maliyeti, yeni kusur oluşturup oluşturmadığı (kapılar dışında).

### R118 — kalıcı gerçekçilik işçisi (isteğe bağlı, varsayılan kapalı)
Her gerçekçilik finalisti için yeni bir süreç açılıyor ve inpainting modeli, VAE ve IP-Adapter FaceID her seferinde yeniden yükleniyordu (R111 bunu `X-Retake-Realism-Reload` ile ölçüyor). `RETAKE_PERSISTENT_REALISM=1` ile motor iş boyunca tek bir işçiyi açık tutar (`retake_realism_worker.py --serve`, satır başına bir JSON isteği); işçi son yüklenen modeli saklar ve aynı model gerektiğinde yeniden kullanır. Genel ve kişisel model arasında geçiş yine yükleme yapar; planlar, tohumlar ve kapılar tek seferlik yolla aynıdır. Her istekten sonra işçi ekran kartı belleğini bildirir: ilk isteğe göre 1 GB'tan fazla büyüme (sızıntı şüphesi) veya 1 GB'ın altında boş bellek işçiyi kapatır, sonraki finalist yenisini açar. Çökme veya bozuk yanıt o aday için eski tek seferlik sürece döner, iki hatada işte kapanır; süre aşımı eskisi gibi ara adayları kurtarır. İşçi iş sonunda ve iş temizliğinde her zaman kapatılır. Rapor `X-Retake-Realism-Persistent` (`off` veya çağrı, yükleme, yeniden kullanım, geri dönüş, yeniden başlatma sayıları ve tepe bellek). Gerçek GPU ölçümü olmadığından varsayılan kapalı. Revizyon r119, kabuk v114. Ölçülmedi: RTX A4000'de yükleme süresi kazancı, ArcFace ile aynı anda VRAM kullanımı, uzun işlerde sızıntı.

### R117 — Ultra aramayı erken bitirme (adaylar korunur)
Ultra işi beklenirken web arayüzünde "Şimdi bitir" düğmesi çıkar (yalnız destekleyen motorda, yalnız Ultra yüz değiştirmede; yeniden çizim ve referans portresi kendi süresinde biter). Düğme `POST /api/jobs/<id>/finish` gönderir (aynı köken ve eşleştirme denetiminden geçer); motor yalnız bir işaret koyar. Arama bir sonraki güvenli noktada durur (ızgara, iyileştirme, ek finalist ve 7 dakikalık asgari bekleme); ızgarada en az bir doğrulanmış aday olmadan durmaz. En iyi doğrulanmış aday seçilir ve kimlik sınırı, gerçekçilik ve teslim kontrolleri her zamanki gibi çalışır. Durma noktası `X-Retake-Early-Finish` (`off` veya `v1;at=search|refine|extra|hold`) ve `X-Retake-Ultra-Search-Stop: user-finish` ile raporlanır. Laboratuvarda Ctrl+C, motora o anki aramayı bitirmesini söyler; böylece GPU daha erken boşalır. Bitirme istenmezse davranış birebir aynıdır. Revizyon r118, kabuk v113. Ölçülmedi: gerçek GPU'da erken bitirmenin süre kazancı ve kalitesi.

### R116 — test laboratuvarında motor sürümü sabitleme
Laboratuvar çalışması başladığı andaki motor sürümünü sabitler ve çalışma boyunca `~/.retake/benchmark/hold.json` dosyasını taze tutar (yalnız çalışma kimliği, sürüm ve zaman; fotoğraf veya yol yok). Otomatik güncelleme bu dosya tazeyken hiçbir şey kurmaz (`benchmark-running`), çalışma bitince veya iptal edilince dosya silinir; çöken bir çalışmanın dosyası 45 dakikada kendiliğinden geçersizleşir. Her senaryodan önce motor sürümü yeniden okunur; değişmişse senaryo `version-changed` olarak yazılır ve çalışma durur, `--devam` da başka sürümdeki motorla eski çalışmayı sürdürmez. Ölçülmedi: Windows Görev Zamanlayıcı ile gerçek çakışma. Motor işi iptali (adayları kaybetmeden) ayrı paket R117.

### R115 — FLUX destekli test kataloğu
Yerel FLUX.2 Klein ile yapılan yeniden çizim artık "Test kataloğuna kaydet" ile kaydedilebiliyor. Motor aynı senaryonun yanına ayrı bir yeniden çizim kaydı yazar (`redraw.bin`/`redraw.json`; eski `request.bin` kayıtları aynen okunur). Bulut sağlayıcılarla (Gemini, OpenAI) yapılan çizimler ve kalibrasyon varyantları hiç kaydedilmez; yeniden oynatma yerel FLUX dışındaki bir isteği reddeder, böylece fotoğraflar bilgisayardan çıkmaz. `retake_benchmark.py calistir --tur cizim` (PowerShell `-Tur cizim`) kaydı `/api/generate` üzerinden aynen oynatır; kalite derinliği uygulanmaz, mod yalnız süre sınırıdır. Laboratuvar kaydı `<senaryo>-cizim` adıyla tutulur, yüz değiştirmeyle karışmaz. Ölçülmedi: gerçek GPU'da yeniden oynatma; tarayıcı tarafındaki baş ölçeği seçimi ve yerel çözünürlükte yerleştirme raporda yok.

### R105 — yerel test laboratuvarı (öne alındı)
Kullanıcının seçtiği senaryonun isteği yalnız kendi bilgisayarında kataloglanır; laboratuvar senaryoları sırayla, kaynak bekleyerek yeniden oynatır, dört sürümü ayırır, Türkçe toplu rapor ve karşılaştırma üretir, sonuçları R55 kayıt dosyasına ekler. Sıradaki: `/api/generate` yeniden çizim isteğini de kataloglamak; motor tarafında iş iptali; kayıtlı aday PNG'leri üzerinde yeniden üretimsiz çevrimdışı ölçüm.

### Gerçek GPU/Windows doğrulaması bekleyenler (tek laboratuvar çalışmasında toplanacak)
R97 göz yüksekliği tetikleyicisi, R98 ağız hizalama, R99 çökme yeniden denemesi, R100 ten farkı, R101 RAM kaynağı (Windows süreç ağacı ve sayfa dosyası yolu), R102 uyarlamalı tur bütçesi `loss` değerleri, R103 aşama darboğazı, R104 bellek bütçesi eşikleri, R106 çok ölçütlü eşikler, R107 bakış eşikleri, R108 dudak/diş eşikleri, R109 sakal eşikleri, R110 sahne ışığı profilleri, R111 yeniden yükleme süresi, R112 kimlik sınırı eşikleri, R113 ek tur planı, R119 öz düzeltme yürütücüsü (bayrak açık/kapalı A/B), R120 bakış onarımı (A/B), R121 dudak/diş tonu onarımı (A/B), R122 sakal onarımı (A/B), R123 sahneye uyarlanmış ten tonu (A/B), R124 önce anatomi seçimi (A/B), R125 fotoğrafa göre referans ağırlıkları (A/B), R126 saç uyumu eşikleri (plaj senaryosu), R127 gözlük kalıntısı eşikleri (Paris senaryosu), R128 ifade kilidi (gülümseme/kapalı ağız senaryoları), R129 bölge bazlı öz düzeltme süresi ve komşu koruması (A/B), R114 adaptif bitirmenin süre/kalite dengesi, R105 laboratuvarın kendisi. Bayraklar varsayılan kapalı kalır.
