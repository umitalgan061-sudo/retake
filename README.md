# Retake — Kişisel Fotoğraf Stüdyosu

## Yerel video yüz değiştirme

Windows + NVIDIA GPU üzerinde video yüz değiştirme için [yerel video iş akışına](docs/VIDEO_WORKFLOW.md) bakın. İlk deneme 5 saniyelik önizleme üretir; tam video için `-PreviewSeconds 0` kullanılır.

Retake, galeriden seçilen bir hedef fotoğraftaki yüzü aynı kişiye ait referans fotoğraflarıyla değiştirmek için geliştirilen kişisel bir fotoğraf stüdyosudur. Kamera açmaz ve hedef fotoğrafın tamamını yeniden üretmez.

## Referans portresi

Fotoğrafı yükleyip yüzü seç ve **Referans portresi oluştur** düğmesine bas. Güncel yerel motor, 25 fotoğrafı kimlik için denetler. Çok görselli düzenleyiciye özgün hedef yüz kırpımını ve poza uygun iki ila dört ayrı referansı verir. Yönetilen yerel FLUX.2 Klein kurulumunda dört referanslı GPU denemesi geçtiyse dört referans kullanılır. Eski kurulumlar iki referansla çalışır. Kurulu modeli dört referansla sınamak için Retake klasöründe PowerShell üzerinden `.\tools\setup_retake_flux2.ps1 -ProbeOnly -EnableManaged -Offload sequential -MaxEdge 512` çalıştırılabilir. **OpenAI ile portre adayı** seçeneği işlem bazında onayla en fazla dört referans kullanır ve ayrıca API ücreti doğurabilir. Her iki yol da eşleştirilmiş FaceFusion motorunu gerektirir.

Bu yol bir FaceFusion sonucu ve tek bir referanslı portre önerisi üretir. Göz ve ağız hizası özgün fotoğrafa göre ölçülür. Uzak yüzlerde doku çekim ölçeğine indirilir. Renk düzeltmesi, yüzün hemen dışında tutarlı bir ışık farkı ölçülürse uygulanır. Portre kalite denetimlerini geçerse yüz maskesine yerleştirilir. Doğrulanmış FaceFusion sonucu seçilirse sonuç kartı bunu belirtir. **Yüzümü uygula** ile uzun Ultra aramasını kullanabilirsin.

## TrueDepth ve LiDAR derinlik rehberi

360° Kafa Stüdyosu iki özel tarama yuvası içerir: TrueDepth yüz ve LiDAR/tam kafa. OBJ veya standart PLY (ASCII, little/big endian) dosyasının 3B noktalarını tarayıcıdaki yerel Web Worker içinde doğrular, önizleme için örnekler, eksen döndürme ile siluet üretir. Dışa aktarılan dokular/MTL, USDZ, GLB ve Gaussian splat bu sürümde işlenmez. Tarama dosyasını başka bir uygulamadan kafa bölgesine kırpılmış geometri olarak al; 64 MB sınırını aşarsa önce sadeleştir. İki tarama cihazda ayrı IndexedDB alanında kalır; orijinalleri ayrıca sakla. Telefon ve PC arasında orijinal OBJ/PLY dosyasını elle aktar.

İsteğe bağlı 3B siluet, elle seçilmiş hedef sınırına oranı korunarak yerleştirilir ve hem 2B hem yerel FLUX kafa adayının maskesini daraltır. Fotoğraf pikselleri esas doku kaynağıdır; maske dışı değişmez. Ayrıca gerçek RGB vertex renkli OBJ/PLY varsa deneysel renkli 3B tarama adayı üretilebilir: z-buffer en yakın ölçülmüş yüzeyi seçer, siluette en az %65 doluluk yoksa çıktı verilmez; bilinmeyen noktalar şeffaf kalır. Bu aday otomatik kimlik doğrulamalı değildir. Tarama yönünü elle hizala. Yüz taraması arka/90° yan görünüme izin vermez. Bu yöntem gerçek kamera kalibrasyonu, kapalı 3B yüzey üretimi, tekstür projeksiyonu veya kimlik doğrulamalı 3B transfer değildir. Gerçek tarama dosyasıyla cihaz testi yapılmadan kalite artışı iddia edilmez.

## 360° Kafa Stüdyosu (deneysel)

Mevcut 25 yüz referansını değiştirmeden, ayrı 25 açılı bir banka oluşturmak için ana sayfadaki 360° Kafa Stüdyosu bağlantısını aç. Her fotoğrafı kendi açısına ekle. Ön/yan/arka ve üst/alt açılar elle etiketlenir, IndexedDB'de cihazda kalır. Cihazdan eklenen fotoğraflar depoya veya Firebase'e otomatik yazılmaz. İsteğe bağlı GitHub açı bankası için `head-references/bank.retakehead` dosyası dağıtılır; bu yayımlanan fotoğraflar herkese açıktır. Aynı açıda cihaz kaydı önceliklidir. Tarayıcı verileri silinirse yerel banka kaybolabilir; orijinalleri sakla. Telefondan bilgisayara geçerken açı arşivini dışa aktar ve bilgisayarda içe aktar; arşiv şifreli değildir ve orijinal fotoğrafları içerir. İçe aktarma tüm dosyalar doğrulanınca tek işlemde eski ek bankayı değiştirir.

Bir hedef ve en yakın açıyı seç, her iki fotoğrafta kafa sınırını elle çiz. 2B yol, kaynak pikselini hedef bölgesine uyarlar; yerel FLUX yolu iki 512px kırpımla bir aday üretir ve yalnız hedefte seçilen poligon içine yumuşak geçişle yerleştirir. Diğer pikseller değişmeden kalır (tarayıcı renk yönetimi/PNG kodlaması hariç). FLUX yolu yalnız bilgisayardaki doğrudan yerel motorda çalışır, OpenAI veya harici API kullanılmaz. Yüz görünmüyorsa ArcFace ölçümü yoktur. Bu bir otomatik kafa segmentasyonu, eğitimli 3D kafa modeli veya doğrulanmış fotogrametri değildir; saç ve ense görünümü için gerçek fotoğraflarla görsel kabul testi gerekir. Mevcut yüz motorunun kimlik doğrulama bankası aynı 25 referansla çalışır. Ana ekrandaki Ek açı bankasını kullan seçeneği, yeni bankanın yalnız yüzü görünür açılarında ölçülen 478 noktalı poz uyumuna göre bir yakın çekim adayını mevcut gerçek doku adaylarına ekler. Motor bu kaynağı özgün 25 fotoğraflık kimliğe karşı ArcFace ile ayrıca doğrular; uyumsuz veya ölçülemeyen kaynak elenir, eski adaylar korunur. Öz-testlere ek banka dahil edilmez.

## Yerel portre kalitesi (r18)

OpenAI zorunlu değildir. Yerel FaceFusion ve kuruluysa FLUX.2 Klein, mevcut 25 referans doğrulama bankasıyla çalışmaya devam eder. Yerel portre önerisi tek üretimden %35, %65 ve %100 aktarım adayları oluşturur; özgün maske ve alfa korunur, her aday aynı sabit yerel sonuçtan türetilir ve mevcut ayrıntı, doğallık, sakal/çene ve ArcFace kontrollerinden geçer. Yalnızca doğrulanmış daha iyi aday seçilir. Büyük yüz kırpımlarında mevcut yerel 768 piksel kapasitesi kullanılır; uzak yüzlerde gereksiz ek büyütme yoktur. Bu değişiklik yerel GPU üzerinde kişiye özel kalite artışının henüz ölçüldüğü anlamına gelmez.

## Referanslarla portre düzenleme (r17)

| Aşama | Önceki davranış | r17 ile gelen değişiklik |
| --- | --- | --- |
| Referans seçimi | FaceFusion tüm bankaya ek olarak konsensüs ve sekiz benzer pozlu fotoğrafı karşılaştırıyordu. Son görsel düzenleyicisinin girdileri yalnız kalite ağırlığına göre sıralanıyordu. | Ölçülmüş yakın pozlar küçük açı/ifade farkı gruplarında kalite ve kimlik tutarlılığına göre sıralanır. Dört yakın poz varsa FaceFusion bu dört fotoğraftan ayrı bir aday da üretir. Aykırılar ve hedefin birebir referansı bu seçimden çıkarılır. |
| Üretken modelin görevi | Yerel görsel düzenleyicisi önceden birleştirilmiş yüzde doku iyileştiriyordu. | Ayrı portre adayı özgün hedef yüz kırpımından başlar. İlk görsel sahne ve poz için, diğerleri kimlik için kullanılır. Talimat gözleri, burnu, dudakları, sakalı ve çeneyi referanslardan alıp hedefin bakışına, ifadesine, ışığına ve çekim mesafesine uyarlar. |
| Fotoğrafın korunması | Retake seçili yüzü zaten özgün çözünürlüğe maskeli olarak yerleştiriyor ve son piksellerde kimliği denetliyordu. | Üretken modelin önerisi yüz ovaliyle mevcut değişim maskesinin kesişimine alınır. Dışarı taşan pikseller, maskedeki delikler ve açık ağzın içi korunur. Göz ve ağız hizası kontrolü bariz kaymaları eler. Uzak yüzün kırpımı kamera ölçeğine geri örneklenir. |
| Adayın kabulü | Ultra kimlik, bölgesel ayrıntı, ışık, ton, gren, kenar ve sakal uyumunu karşılaştırıyordu. | Yeni aday aynı denetimlerden geçer. Ayrıca kimlikte ölçülebilir artış veya kimlik eşiği içinde daha yüksek fotoğraf doğallığı gerekir. Sonucu üreten yol, referans adedi ve seçim durumu tanı raporunda görünür. |

**Kullanım.** Güncel motorla **Yüzümü uygula** seçeneği dört pozlu FaceFusion adayını, yeterli referans varsa otomatik dener. Desteklenen çok görselli yerel bir düzenleyici kuruluysa ayrıca bağımsız portre önerisi üretir. Kullanılan modele göre iki ile dört ayrı referans gönderilir. Öneri her işte bir kez üretilir ve aynı işin finalistlerinde yeniden ölçülür. Tek görsel alan düzenleyiciler mevcut doku görevinde çalışır.

**İsteğe bağlı OpenAI yolu.** Motor bilgisayarında `RETAKE_OPENAI_API_KEY` ortam değişkenini tanımlayıp servisi yeniden başlat. **OpenAI ile portre adayı** seçeneğini işaretle ve o fotoğraf için gönderimi onayla. Motor `gpt-image-2` ile bir düzenleme ister. OpenAI'ye seçilen yüzün yakın çevresi ve en fazla dört hizalanmış referans kırpımı gönderilir. API kullanımı ayrıca ücretlendirilebilir. Servis yanıt vermezse aynı isteği yinelemeden doğrulanmış yerel sonuçla devam eder. Toplu öz-testlerde bu yol kapalıdır. Web stüdyosu ve telefonun eşleştirildiği motor bu akışı paylaşır.

**Doğrulama kapsamı.** Otomatik testler giriş sırasını, sağlayıcı sınırlarını, tek istek davranışını, yüz hizasını, özgün piksel ve maske korumasını denetler. Modelin bu kişide daha iyi göründüğünü değerlendirmek için aynı hedef, referans bankası ve kalite derinliğiyle yerel motor çıktıları karşılaştırılmalıdır.

[OpenAI Images düzenleme sözleşmesi](https://developers.openai.com/api/reference/resources/images/methods/edit) · [FLUX.2 Klein model kartı](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B)

## Mevcut web motoru

- Yerel FaceFusion `3.9.2` ile iki geçişli hibrit motor: kimlik için `hyperswap_1b_256` (Ultra'da `alphaface_256` ile dönüşümlü, kullanılamazsa yedek), görünüm/sakal için `uniface_256`.
- 25 fotoğrafın tamamı ortak göz koordinatına hizalanır ve netlik, açı, yüz alanı, ışık ölçütlerine göre ağırlık alır. 478 noktalı FaceLandmarker başarısız olursa BlazeFace'in altı anahtar noktalı yedek hizalaması kullanılır; yedek hizalamaların ağırlığı en fazla 2'dir.
- Pixel boost ilk denemesi `1024x1024`; CUDA bellek hatasında `768x768`, ardından `512x512` denenir. Bu yüz crop inference ölçeğidir, native çıktı büyütme değildir.
- FaceFusion ArcFace ONNX ile 25 crop için medoid/medyan tutarlılık taraması yapılır; güçlü aykırı referansların kimlik oyu 1'e düşürülür.
- UniFace'tan alt yüze düşük güçlü yüksek frekanslı ayrıntı aktarılır; AlphaFace geometrisi baskın kalır.
- GFPGAN 1.4 son iyileştirmesi isteğe bağlıdır ve varsayılan kapalıdır.
- Tüm geçerli referanslardan ağırlıklı kimlik gömmesi ortalaması ve ağırlıklı hizalanmış piksel görünüm profili oluşturulur.
- Profilin kırpılmış referansları ve hizalanmış görünüm görseli tarayıcı IndexedDB alanında cihazda saklanır; aynı referans kümesiyle sayfa yenilendiğinde tekrar hizalama yapılmaz.
- AlphaFace geçişi tüm referanslardan ağırlıklı kimlik ortalaması alır; UniFace geçişi 25 fotoğrafın tamamından oluşan tek hizalı görünüm profiliyle çalışır.
- RTX GPU üzerinde CUDA ile çıkarım; varsayılan yüz üretimi yerel GPU üzerinde çalışır. OpenAI portre adayı ayrıca etkinleştirilebilir. İsteğe bağlı **NVIDIA görsel jürisi** yalnız kimliği eşit finalistler arasında seçim yapar (aşağıya bak).
- Retake, tek yüz sonucu orijinal fotoğrafa maskeli olarak birleştirir ve maske dışındaki pikseller için bütünlük kontrolü yapar.
- Yerel FaceFusion servisi yalnızca `127.0.0.1:8765` üzerinde dinler.
- FaceFusion XSeg occlusion + BiSeNet region parser maskeleri iki üretim geçişinde de aktiftir; gözlük sınıfı değiştirme maskesinin dışında tutulur.
- FaceFusion 3.9.2'nin desteklediği yüz parser bölgeleri arasında saç sınıfı bulunmadığından saç stili kaynak fotoğraftan korunur; saç transferi bu motorda yapılmaz.
- **Dikişsiz birleştirme (`tools/retake_compositing.py`, üretken model değil, klasik görüntü işleme):** FaceFusion çıktısı fotoğrafa üç adımda yeniden oturtulur. (1) Değişen bölgenin iç kenarında ölçülen ton/ışık farkı yüzün içine harmonik olarak yayılıp çıkarılır (Poisson benzeri gradyan alanı düzeltmesi); yeni yüz çevresindeki cildin tonunu ve sahne ışığını alır, kendi hatlarını korur. (2) Laplacian piramidiyle çok bantlı harmanlama: renk farkı geniş bir kuşakta, ince ayrıntı dar bir kuşakta geçiş yapar; kesilmiş gibi görünen sınır çizgisi oluşmaz. (3) Yüzün netliği ve sensör greni fotoğrafın geri kalanına eşitlenir (yumuşaksa mikro kontrast + fotoğrafın kendi greni, fazla keskinse hafif yumuşatma).
- **Hız (önbellekler, `tools/retake_cache.py`):** 25 referansın ArcFace raporu, referanslar değişmedikçe `%USERPROFILE%\.retake\identity` altında saklanır ve sonraki işlemlerde bu adım atlanır. Aynı fotoğraf için iki FaceFusion geçişinin çıktısı motor açık kaldıkça bellekte tutulur; "Yeniden oluştur" alternatiflerinin ilk üçü aynı kimlik ağırlığını kullandığı için GPU geçişlerini yeniden çalıştırmadan saniyeler içinde hazırlanır, dördüncüsü daha yumuşak ayrı bir geçiş yapar. Her aşamanın bu bilgisayardaki süresi `%USERPROFILE%\.retake\timings.json` dosyasında hatırlanır ve bekleme ekranında kalan süre tahmini olarak gösterilir.
- **Çene, çene ucu ve yanak şekli (3B, v29):** Tarayıcı her referansın 478 noktalı yüz ağını derinliğiyle birlikte sabit noktalarda (göz köşeleri, burun kökü ve sırtı, burun ucu, alın) 3B olarak hizalar; baş dönüklüğü, eğikliği ve ölçek ortadan kalkar. Kişinin çene, çene ucu ve yanak hattı hizalanmış referansların ağırlıklı medyanıdır. Hedef fotoğrafta aynı hizalama başın 3B pozunu verir; kişinin hattı bu poza izdüşürülür ve fotoğraftaki hat oraya kaydırılır: yanaklarda %75, çenede tam güçle, her kayma yanak genişliğinin %10'uyla sınırlı. Ağız referanslardan daha açık ya da kapalıysa alt çene buna göre hareket ettirilir; açık ağız "kısa çene" sanılmaz. Dönük başlar artık atlanmaz: gizlenen taraf baş dönüklüğüyle orantılı daha az değişir. Boynun yan hatları çene köşelerinin yana kaymasını %60 izler; yeni çene değişmemiş bir boyna batmaz ya da taşmaz. Aynı kişinin fotoğrafı hangi pozda olursa olsun bükülmez (testle doğrulanır). Bu plan kişinin kendi hattını hedeflediği için motor onu en çok 1,0 ölçekle uygular (`exact`); eski 2B planı telafi eden 1,4–1,75 katlık "çene odaklı" abartma 3B planda yapılmaz, çene kişininkinden daha uç bir şekle itilmez. Güvenilir 3B uyum yoksa eski 2B hat planı kullanılır. Tanı raporunda `retake-face-shape` satırı hangi planın uygulandığını gösterir. Bu sürüm profili bir kez yeniden oluşturur.
- **Kişiye birebir benzerlik (kimlik öncelikli birleştirme):** Ölçümle bulundu: FaceFusion'ın ham AlphaFace çıktısı kişinin 25 fotoğrafına ArcFace'le 0,80 benziyor (fotoğrafların kendi aralarında 0,77), ama eski birleştirme bunu 0,62'ye düşürüyordu. Nedenleri: dikiş gizlemek için yüzün dış bandının (yüz genişliğinin %8'i) asıl fotoğrafa geri döndürülmesi; böylece yüz hatları, kaşlar ve çene hedef kişide kalıyordu. Bir de güçlü ten rengi ve ışık-gölge aktarımı. Şimdi harmanlama %3'te başlıyor, ton farkı %5'te FaceFusion'ın yumuşak kenarının ötesinde maskeli bulanıklaştırmayla ölçülüyor; ışık-gölge 0,35, ten rengi %40 güçte. Dikiş testleri geçmeye devam ediyor.
- **Kimlik öncelikli birleştirme seçimi:** Motor her işte üç birleştirme üretir. İlki en dikişsizidir; ton eşitleme 0,9'dur, yani asıl fotoğrafın ten tonu çekilir. Diğer ikisi swap'ın kendi cildini daha çok korur (0,6 ve 0,35). Her birinin kenar geçişi ölçülür (`matte_border_step`, yüz genişliğinin 100 pikseli başına). En dikişsizinin iki katını aşan varyant elenir. Kalanlar ArcFace ile ölçülür ve kişiye en çok benzeyen kullanılır. Ölçüm yapılamazsa en dikişsizi kalır.
- **Kişinin kendi sakal tonu:** Yüz değiştiriciler sakalı açık ve ince çizer. Motor, 25 fotoğrafın hizalanmış ortalama profilinden sakal bölgesinin yanağa göre ne kadar koyu olduğunu ölçer; bu oran sahne ışığından bağımsızdır. Çıktıda aynı bölgeyi bu orana yaklaştırır. Kıl gibi koyu pikseller değişimin çoğunu alır, çıplak cilt neredeyse hiç değişmez. Referanslardaki renk ilişkisi ışığa bağlı olduğu için yalnızca %25'i taşınır. Kullanıcının fotoğraflarında referanslar −70 L, swap −46 L çıktı; düzeltme sonrası −64 L oldu, kimlik benzerliği değişmedi. Tarayıcı hedef yüzün 478 noktalı ağını (`targetLandmarks`) bunun için gönderir.
- **Ölçülüp eklenmeyenler:**
  - 25 yerine en tutarlı 8, 12 veya 16 referansı kullanmak (0,789–0,800; 25'in tamamıyla 0,803).
  - Yüz iyileştiriciler GPEN, CodeFormer, GFPGAN ve RestoreFormer; hepsi benzerliği düşürdü.
  - Üçüncü bir değiştirici geçişi (+0,005; süreye değmez).
  - 3B yüz şekli bükmesi (güçlü swap'ta benzerliği düşürdü).
- **Kimlik pekiştirme:** AlphaFace sonucunun üstüne ikinci bir değiştirici (InSwapper 128) uygulanır. İki sonuç ArcFace ile ölçülür ve kişiye daha çok benzeyen kullanılır (`X-Retake-Identity-Reinforced`). Ölçümde ham benzerlik 0,803'ten 0,832'ye çıktı. Bahçe fotoğrafında zincirin tamamı (birleştirme, kafa oranı, fotoğrafa yapıştırma) eski ayarlarla 0,627 verdi. Pekiştirmeyle 0,764'e, birleştirme seçimi ve sakal tonuyla **0,801**'e çıktı; kişinin kendi fotoğraflarının birbirine benzerliği 0,766. Sonuç rozeti bu karşılaştırmayı gösterir ("fotoğraflarınla aynı düzeyde"). "Hafif" alternatifte uygulanmaz. **Netlik koruması (v22.1):** InSwapper yüzü 128 px'te çizer; büyük yüzlerde gözler ve dudaklar bulanıklaşır, göz kapakları çift görünür, ArcFace ise (InSwapper aynı ArcFace ailesiyle eğitildiği için) yine yükselir. Bu yüzden pekiştirme yalnız göz ve ağız bölgesindeki ince ayrıntının en az %85'ini 256 px geçişe göre koruyorsa kabul edilir; aksi halde daha net 256 px sonuç kalır (`X-Retake-Reinforce-Guard`). Küçük yüzlerde 128 px kayıp yaratmadığı için pekiştirme eskisi gibi çalışır.
- **Işık-gölge ve ten rengi (3B görünüm):** Yüz değiştirme modelleri yüzü düz, ortalama bir ışıkla üretir; yüz "kağıt gibi" görünür. Retake, asıl fotoğraftaki yüzün orta ölçekli ışık-gölge kabartmasını (burun sırtı ışığı, yanak ve göz çukuru gölgeleri, alın parlaması) logaritmik parlaklıkta yeni yüze aktarır; ince doku ve hatlar yeni yüzde kalır. Aynı yöntemle her bölgenin lokal ten rengi kısmen (%40) asıl fotoğraftakine çekilir; modelin bıraktığı kırmızı burun ucu, pembe ağız çevresi gibi lekeler azalır. Tam çekmek, hedef kişinin dudak ve kaş rengini de geri getirip benzerliği düşürdüğü için yapılmaz. Yalnızca yeni yüzde olan yapılar (sakal, bıyık) ve koyu bölgeler korunur. Güç `-ShadingStrength` ile ayarlanır (0 kapalı, 0.35 varsayılan, 1.2 en çok): `.\tools\start_facefusion_retake.ps1 -ShadingStrength 0.9`.
- **Fotoğraftan doku nakli (deneysel, varsayılan kapalı):** Varsayılan yol artık aşağıdaki fotoğraf gerçekçiliği katmanıdır; bu nakil bazı fotoğraflarda maske gibi durabilir. Yüz değiştirme modelleri yüzü 256 px'te üretip büyütür; burun, dudak ve cilt yumuşak ve "yapay" görünür. Retake, 25 referans içinden hedef yüzle baş açısı ve ifadesi en yakın 3 fotoğrafı seçer (478 noktalı yüz ağı ile). Motor her adayı yüz ağının üçgenleriyle hedef yüzün geometrisine büker; gözleri, kaşları, burun delikleri ve dudak çizgisi fotoğraftakilerle en iyi çakışanı (gözlüklü, eli yüzünde veya farklı ifadeli fotoğraflar böylece elenir), eşitlikte ışığı en benzer olanı kullanır. Yüz, alından çeneye kadar bu gerçek pikselle değiştirilir; alında yalnızca kişinin kendi yanak-burun ten rengine uyan pikseller alınır, böylece referanstaki perçem fotoğrafa taşınmaz. Gerçek fotoğrafın geniş ölçekli ışığı ve rengi sahneye eşitlenir (gözenek, kıl ve kırışıklık gibi ince doku fotoğrafın kendisinden kalır); büyük referans fotoğraf önce alan ortalamasıyla küçültülür, böylece sakal ve saç kumlanmaz. Kapalı dudaklar da gerçek fotoğraftan gelir. Hiçbir adayın hatları fotoğrafla yeterince çakışmıyorsa (uyum < 0,3) yapay zekâ sonucu kullanılır. Saç, el ve gözlük gibi modelin koruduğu bölgeler ile açık ağız fotoğrafta kalır. Ardından ışık-gölge, ten rengi ve gren eşleştirmesi bu yüze uygulanır. Yeterince yakın açılı referans yoksa veya fotoğraf işlenemezse yapay zekâ sonucu kullanılır. Ayar, "Yüzümü uygula" düğmesinin üstündeki **Fotoğraftan doku nakli** kutusuyla açılır. Motor kullanılan yolu `X-Retake-Real-Face: on/off` başlığıyla bildirir.
- **Çene altı ve boğaz (v29, r11):** Yüz ağı çene çizgisinde biter; gerçek referanstan alt yüz aktarımı da orada duruyordu, çene altına ve boğaza inen sakal ya da kişinin boğaz cildi fotoğrafınki kalıyordu. Artık aynı poza uyan referansta ve fotoğrafta çene çizgisi, yüzün kendi aşağı yönünde göz-çene mesafesinin %42'si kadar uzatılıp üç sıralı bir üçgen bandına çevrilir (boyun aşağı doğru %15 daralır). Referans bandı üçgen üçgen fotoğrafınkine bükülür. Yalnız **her iki fotoğrafta da** o yüzün kendi alt yüz renk dağılımına (cilt + sakal) uyan pikseller alınır: yaka, giysi, takı ve arka plan bayt bayt korunur. Pozlama ve beyaz dengesi her iki yüzün çıplak orta yüz cildinden (yanak ve burun) ölçülen kanal kazancıyla sahneye uyarlanır; yerel ışık eşleme koyu sakalı ten rengine açacağı için kullanılmaz. Bant çenenin biraz içinden başlar (alt yüz aktarımıyla dikiş olmaz) ve boyna ve yanlara doğru söner. Boğaz görünmüyorsa (balıkçı yaka, el), referansla poz farklıysa ya da cilt payı %35'in altındaysa adım atlanır. Ultra'nın kimlik, ayrıntı ve dikiş kapıları sonucu yine seçer. `RETAKE_THROAT_TRANSFER=off` kapatır.
- **Kafa oranı oturtma:** Tarayıcı 25 referansın 478 noktalı ağından kişinin yüz uzunluğu/genişliği oranını (3B ölçüm, baş dönüklüğüne dayanıklı ağırlıklı medyan) ve hedef fotoğraftaki kafanın oranını ölçer. Fark %1,5'ten büyükse kafa, yüz merkezinden dışa doğru yumuşakça sönen bir çarpıtmayla uzatılır/kısaltılır/genişletilir/daraltılır; oran farkının tamamı uygulanır (eksen başına en çok %15, güçlü alternatifte %18), çene hattı düzeltmesiyle birlikteyken dörtte üçü. Yüz, saç çizgisi, çene ve hemen çevresi birlikte hareket ettiği için yüz kenarında boşluk veya çift kenar oluşmaz; çarpıtma kırpım kenarına varmadan sıfırlanır.
- Hedef kırpım yerel motora mümkün olduğunda piksel piksel (1024–2048 px yükseklik aralığında yeniden örneklemesiz) gönderilir; yüz çevresi küçült-büyüt bulanıklığına uğramaz.
- Hedef fotoğrafta yüz iki aşamada aranır: FaceLandmarker, ardından BlazeFace tam/kısa menzil. İlk geçişin kaçırdığı küçük, uzak veya dönük yüzlerde bölgeye yakınlaşılıp 478 noktalı ağ yeniden çıkarılır.
- **Her zaman Ultra-420 (v16):** 24 birbirinden farklı ağırlık, geometrik uyarlama ve alt yüz doku ayarı denenir. İlk fotoğraf ve 25 referans her turda korunur; ara AI çıktıları tekrar kaynak yapılmaz. Yerel ArcFace kimlik puanı + göz/burun/ağız/alt yüz fotoğraf ayrıntısı (gerçekçilik için sezgisel ölçüm) kullanılır. **Yalnızca en iyi doğrulanmış fotoğraf** gösterilir. Yeni adaylara 420 saniye içinde başlanır; kullanıcı isteğine göre başarılı sonuç **en az 7 dakika sonra** sunulur. GPU aramayı daha erken bitirirse kalan süre dürüstçe bekleme aşamasıdır, aynı görüntü defalarca işlenmez. Gerçek GPU süresi bazen 7 dakikayı aşabilir. Kimlik ve gerçekçilikte yüzde yüz eşleşme garanti edilemez.
- Sayfanın en üstünde ve işlem sürerken sonuç panelinde, dokununca sıvı gibi dağılıp yeniden toplanan parçacık heykel animasyonu (`src/forma-sculpture.js`, WebGL2) ve geçen süre gösterilir. Motor ve görseller, Guglielmo Giannattasio'nun "Forma — Liquid Sculpture" 21st.dev bileşeninden alınmıştır (https://guglielmogiannattasio.it); görseller `assets/forma/` altında barındırılır ve servis çalışanı tarafından önbelleğe alınır.
- Arayüz buzlu cam yüzeyleri ve temaya uyumlu uyarı/onay pencereleriyle hem açık hem koyu modda çalışır.
- Son PNG, birleştirmenin ve kafa oturtmanın dokunduğu alanı kapsayan alfa matı taşır. Tarayıcı bu matı kullanarak yalnızca o alanı orijinal fotoğrafa uygular; alfa 0 olan her piksel bayt bayt korunur.

**Apple Retake ile aynı model değildir.** Retake, 25 referanstan ağırlıklı kimlik ortalaması ve hizalanmış görünüm ortalaması üretir; AlphaFace kimliği, UniFace ise alt yüz görünüm/sakal detay katmanını işler. Bu, kişiye özel diffusion modeli eğitimi veya LoRA fine-tuning değildir; kimlik benzerliği, sakal aktarımı ve saç transferi garanti edilmez.

### Kimlik yeterliliği: fotoğraflarının düzeyinden sonra gerçekçilik seçer

ArcFace benzerliği bir noktadan sonra "daha çok sen" demek değildir. Motor, 25 referansının her birini *diğer* 24'ün ortalamasıyla karşılaştırarak senin gerçek bir fotoğrafının kimlik merkezine tipik benzerliğini ölçer (`X-Retake-Identity-Photo-Level`, birini dışarıda bırakarak; fotoğraf kendine oy vermez). Bir aday bu düzeyin 0,02 altına kadar geldiyse kimlik "yeterli" sayılır:

- Yeterli adaylar arasında karar sırası: 128 px pekiştirme olmayan sonuç → daha temiz saç/çene çizgisi → göz/burun/ağızda gerçek fotoğrafın ayrıntısını daha çok koruyan sonuç → ancak sonra ArcFace.
- Yeterli bir sonuç, sırf daha yüksek kosinüslü (çoğunlukla 128 px pekiştirmeli) bir aday çıktı diye geri çekilmez; ek finalist araması da yapılmaz.
- Düzeyin altındaki adaylarda eski kimlik öncelikli kurallar aynen geçerlidir. Ölçüm yoksa (eski önbellek) davranış değişmez; kimlik raporu sürümü `centroid-v2` olduğu için ilk işte referanslar bir kez yeniden ölçülür.
- NVIDIA jürisine giden finalistler de artık yalnız ArcFace'e yakınlıkla değil, yeterli adaylar arasından gerçekçilik sırasıyla seçilir.
- Sonuç rozeti "Kimlik fotoğraflarının düzeyinde; adaylar arasından en doğal görünen seçildi" der; "fotoğraflarınla aynı düzeyde" karşılaştırması da artık aynı ölçekteki bu değere göre yapılır.

Aynı kural tek bir işlemin içinde de geçerli: 256 px geçiş zaten bu düzeye ulaştıysa 128 px InSwapper pekiştirmesi hiç uygulanmaz (`X-Retake-Reinforce-Guard: identity-sufficient`), ve başlık uydurma/ham-kafa/fotoğraf-dengesi gibi iç adaylar arasından gerçek fotoğraf ayrıntısını en çok koruyan seçilir.

**Öz-test ölçümü.** Hedef fotoğraf 25 referansından biriyse (aynı dosya), orijinal yüz doğru cevaptır. Bu durumda motor sonucu orijinalle karşılaştırır: yüz bölgesinde yapısal benzerlik (SSIM, 1 = aynı) ve ortalama renk farkı (ΔE, 0 = aynı); sonuç rozetinde "Öz-test" satırı olarak görünür (`X-Retake-Self-Fidelity`). Ölçek için: aynı fotoğrafı JPEG olarak yeniden kaydetmek ≈ 0,97 / 1,3 verir; 25 Kasım testindeki yapay görünen sonuç 0,69 / 7,2 idi (σ=2 bulanıklaştırılmış orijinal bile 0,77 / 2,4). Bu yalnız ölçümdür; seçimde kullanılmaz, yoksa test kendi cevabını görmüş olurdu.

Neden: Kendi referans fotoğrafınla yapılan bir testte sonuç ArcFace'te 0,85'ten 0,91'e çıktı ama gözler bulanık, burun delikleri lekeli, cilt mumsu göründü. Yüksek puan, gerçek bir fotoğrafından daha "sen" olduğu anlamına gelmiyordu.

### Öğrenen Ultra ve öz-test kıyaslaması (v22.3)

Bir GPU turu birkaç dakika sürdüğü için 7 dakikalık Ultra penceresinde 24 varyanttan genellikle yalnız ilk birkaçı çalışır; eskiden sabit sıra hangi ayarların hiç denendiğini fiilen belirliyordu. Artık motor bu bilgisayarda, her referans bankası (kişi) için ayrı olarak, hangi varyantların en doğal sonucu verdiğini öğrenir (`tools/ultra_calibration.py`, `%USERPROFILE%\.retake\ultra-calibration.json`):

- **Altın ölçü — öz-testler:** Hedef 25 referansından biriyse orijinal yüz doğru cevaptır; her tur SSIM ve ΔE ile ölçülür, doğallık = SSIM − 0,02·ΔE (aynı fotoğrafın JPEG yeniden kaydı ≈ 0,94; 25 Kasım'daki yapay sonuç ≈ 0,55).
- **Vekil ölçü — normal işler:** Korunan bölgesel fotoğraf ayrıntısı (128 px pekiştirmeye küçük ceza). Yalnız yeterli öz-test yokken kullanılır.
- **Sıra:** Ortalama + keşif payı (UCB). Kanıtlanmış varyantlar önce çalışır, hiç denenmemiş olanlar da işler arasında denenmeye devam eder. Ek finalistler de bu sıradan seçilir. Kimlik, ayrıntı ve diğer tüm kapılar aynen geçerli; öğrenme yalnız *hangi sırayla denendiğini* değiştirir.
- Yalnız sayılar saklanır (görsel, gömme vektörü yok). `RETAKE_ULTRA_LEARNING=off` kapatır; dosyayı silmek sıfırlar; varyantların anlamı değişirse (profil sürümü) öğrenme kendiliğinden sıfırlanır. Motorun `/api/calibration` ucu varyant başına sayı/ortalama özetini verir. Rozet "Öğrenilmiş sıra: …" satırıyla hangi kanıtla sıralandığını söyler.

**Öz-test kıyaslaması** (sitede "Öz-test kıyaslaması" paneli): Tek onayla 3/5/10/25 referans fotoğrafı, bankaya eşit aralıklarla dağılacak biçimde sırayla hedef yapılır ve her biri için Ultra çalışır. Bu modda (`selfTest`) hedef fotoğraf **tüm kimlik kaynak havuzlarından çıkarılır** (gerçek "birini dışarıda bırak"); aksi halde test kopyalamayı ölçerdi. Tablo her fotoğraf için SSIM, ΔE, doğallık, kimlik ve sıranın öğrenilmiş olup olmadığını gösterir; ortalama ve en iyi/en kötü özetlenir; rapor yalnız sayılardan oluşan JSON olarak indirilebilir. "Bu testten sonra durdur" ile yarıda bırakılabilir; toplanan ölçümler yine öğrenmeye eklenir. Görseller yalnız tarayıcı ile yerel motor arasında kalır.

### Kalite derinliği ve iş boyu geçiş önbelleği (v23)

Sonuç kalitesi süreden daha önemliyse sitede **Kalite derinliği** seçilir (motor v23 gerekir; tercih bu cihazda saklanır):

| Derinlik | Süre (yaklaşık) | Ne yapar |
| --- | --- | --- |
| Standart | 8–15 dk | 7 dakikalık varyant araması, 1 gerçekçilik finalisti (eski davranış; öz-test kıyaslaması hep bunu kullanır) |
| **Derin** (varsayılan) | 25–40 dk | 25 dakikalık arama, kazanan ayarın çevresinde 3 adımlık ince ayar, 2 gerçekçilik finalisti, 3 ek finalist |
| En yüksek | 60–95 dk | 1 saatlik arama (24 ayarın hepsi), 6 adımlık ince ayar, 3 gerçekçilik finalisti, 4 ek finalist |

- **İnce ayar:** 24 varyant kaba bir ızgaradır. Kazananın sürekli ayarları (alt yüz ayrıntı gücü, kafa oranı gücü) pusula aramasıyla adım adım denenir: kazanan yön sürdürülür, tüm komşular ölçülünce adım yarıya iner. Yüz değiştirici ağırlığı değişmez; bu yüzden FaceFusion geçişleri önbellekten gelir ve bir ince ayar yeni kimlik geçişi değil, yalnız birleştirme + ölçüm maliyetidir. Bir adım yalnız normal seçim kuralları (kimlik, yeterlilik, ayrıntı kapısı) onu tercih ederse kalır.
- **Birden fazla gerçekçilik finalisti:** Difüzyon rastgeledir. Kazanan varsayılan tohumlarla, sonraki farklı finalistler (kimlik eşitlik bandındaki veya fotoğraf düzeyindeki adaylar) başka tohumlarla gerçekçilik geçişinden geçer; en iyi doğrulanmış sonuç seçilir.
- **Geçiş önbelleği:** Bir turda ağırlık başına ~6–9 FaceFusion geçişi (kimlik havuzları, pekiştirme, görünüm, doku) yapılır. Eski 8 girdilik önbellek, ağırlık her değiştiğinde (1,00/0,95/0,90) tüm geçişleri yeniden çalıştırıyordu — turların ~3 dk sürmesinin ana nedeni buydu. Önbellek artık bir işin tüm geçişlerini tutar (96 girdi, en çok 1,5 GB RAM; `RETAKE_PASS_CACHE_MB` ile 64–8192 MB) ve her işten sonra boşaltılır. Aynı ağırlığın sonraki turları kimlik geçişlerini yeniden çalıştırmaz; bu, Standart derinlikte bile 7 dakikaya daha çok varyant sığdırır. `/health` içindeki `pass_cache.last_job` son işin isabet/ıska sayısını gösterir.
- Uzun işlerde sonuç bu sayfaya gelir: sayfa açık kalmalı. Tarayıcı ekranın uyumasını engeller (Wake Lock) ve sekme kapatılırken uyarır. Bekleme süresi derinliğe göre 45/90/150 dakikadır; motor 7 dakikalık asgari süreyi her derinlikte korur.
- Sonuç rozeti ne yapıldığını yazar: "Derin arama · ince ayar sonucu 1 adımda iyileştirdi (3 denendi) · 2 gerçekçilik finalisti karşılaştırıldı". Yanıt başlıkları: `X-Retake-Ultra-Depth`, `X-Retake-Ultra-Refinements`, `X-Retake-Ultra-Realism-Finalists`, `X-Retake-Variation-Params`.
- Eski tarayıcılar derinlik göndermez; motor onlar için Standart çalışır. Motor derinliği desteklemiyorsa site seçimi gizler ve Standart gönderir.

### Doğal çözünürlükte bitiş: gren ve büyütme yumuşaması (v27)

Motor en çok 1600×2048 piksel işler. Telefonla çekilmiş yakın bir portrede yüz kırpımı bundan büyüktür; sonuç tarayıcıda yeniden büyütülür ve yeni yüz fotoğrafın geri kalanından daha pürüzsüz görünür — gözenek ve sensör greni olmayan bir yüz, değiştirilmiş yüzün en bilinen işaretlerinden biridir. Artık yalnız büyütülen sonuçlarda (≥ 1,05×), yalnız düzenleme maskesinin içinde (`src/grain.js`):

- **Büyütme yumuşaması:** Büyütme oranıyla sınırlı, yalnız parlaklık kanalında hafif keskinleştirme (en çok 0,35; renk kenarlarında saçaklanma olmaz).
- **Fotoğrafın greni:** Orijinal yüz bölgesinin doğal çözünürlükteki gren düzeyi, kenarlardan etkilenmeyen sağlam bir ölçüyle (medyan mutlak sapma) sonucunkiyle karşılaştırılır; sonuç belirgin biçimde daha pürüzsüzse (fotoğrafın %85'inin altında) yalnız eksik kısım parlaklık greni olarak eklenir (en çok 6). Orijinal yüzden doku kopyalanmaz. Gren tohumludur: aynı fotoğraf her dışa aktarmada aynı sonucu verir.
- Maskenin dışındaki pikseller bayt bayt aynı kalır (son bütünlük denetimi bunu zaten zorunlu kılar). Rozet ne yapıldığını yazar ("Doğal çözünürlük: yüz 1,4× büyütüldü · büyütme yumuşaması giderildi · fotoğrafın greni eklendi (1,4 → 3,1)"); tanı raporunda `browser-native-finish` satırı olarak görünür.

### Tanı raporu ve süre dökümü; ince bölgeler seçimde (v26)

- **Tanı raporu:** Sonuçtan sonra "Tanı raporu" düğmesi bu sonucun tüm ölçümlerini ve motorun durumunu tek bir metin olarak panoya kopyalar (pano yoksa `.txt` indirir). Rapor yalnız sayılar ve durumlar içerir: görsel, dosya adı, klasör yolu, anahtar veya eşleştirme kodu içermez (yollar ve dosya adları `[yol]`/`[dosya]` olarak silinir; motor durumu beyaz listeden geçer). Sohbete yapıştırınca motor o bilgisayara göre ayarlanabilir.
- **Süre dökümü:** `X-Retake-Ultra-Timing` (`search=19x72;refine=4x31;realism=2x210;extra=1x65;judge=40;hold=0;total=2210`) her aşamanın sayısını ve ortalama süresini verir; rozet "Süre: 19 tur × 72 sn · 4 ince ayar × 31 sn · …" diye yazar. `X-Retake-Engine-Stats` bu işin geçiş önbelleği isabet/ıskasını ve ArcFace ölçüm sayısı × ortalama süresini verir.
- **İnce bölgeler seçimde:** Her adayın teslim edilen piksellerindeki göz/kaş/dudak doğallığı (`X-Retake-Fine-Quality`, 0–1) artık Ultra eşitliklerinde kullanılır: kimlik yeterliyse kontur temizliğinden hemen sonra, yeterli değilse yalnız kimlik eşitlik bandı içinde. Kimlik hâlâ önce gelir; 0,03'ten küçük farklar dikkate alınmaz.

### Kalıcı ArcFace ölçümü (v25)

Her kimlik ölçümü eskiden yeni bir Python süreci açıp FaceFusion'ı içe aktarıyor, YOLO yüz algılayıcısını ve ArcFace ONNX oturumunu (CUDA kurulumu dahil) sıfırdan yüklüyordu. Bir render 5–7 kez ölçüm yaptığı için (havuz seçimi, pekiştirme, karışımlar, son adaylar, ince bölge ve kontur adımları), geçiş önbelleği devreye girdikten sonra turun büyük kısmı aynı iki modeli yüklemekle geçiyordu.

- Motor artık iş boyunca tek bir ArcFace çalışanını modeller yüklü halde tutar ve stdin/stdout üzerinden satır satır JSON ile konuşur (`tools/identity_scorer.py`, çalışanın `--serve` kipi). Ölçüm sonuçları aynı modelden ve aynı kodla gelir; yalnız yükleme tekrarlanmaz.
- Yalnız hızlandırıcıdır: başlatma hatası, çökme, zaman aşımı veya bozuk yanıtta çalışan kapatılır ve o ölçüm eski tek seferlik yolla yapılır. Art arda 3 hatada kalıcı yol motor yeniden başlayana kadar kapanır.
- GPU belleği: çalışan her işten sonra ve difüzyon gerçekçilik geçişinden önce kapatılır. Bir FaceFusion geçişi bellek hatası verirse, kaliteyi (pixel boost) düşürmeden önce ArcFace çalışanı kapatılıp aynı ayarla yeniden denenir.
- Kapatmak için: `RETAKE_PERSISTENT_ARCFACE=off`. `/health` → `identity_scorer` başlatma, ölçüm, hata sayısını ve ortalama ölçüm süresini gösterir.

### İnce bölgeler: göz, kirpik, kaş, dudak, burun ucu, diş, göz ışığı ve göz akı (v24)

Yüz genelindeki doku eşleştirmesi tek bir keskinlik oranı kullanır: yanakları keskinleştirirken gözler yumuşak kalabilir. Bir yüz değişiminin "yapay" görünmesinin en sık nedeni de tam bu küçük yerlerdir — kirpik ve göz kapağı çizgisi silinir, kaş kılı mumlaşır, dudak çizgileri kaybolur, gözbebeğindeki ışık yansıması (catchlight) söner, göz akı griye/sarıya kayar. Motor artık her adayda, tarayıcının 478 noktalı yüz ağıyla bu bölgeleri tek tek ölçer (`tools/fine_features.py`):

- **Ölçüm:** Sağ/sol göz (kirpik ve kapak kıvrımı dahil), sağ/sol kaş, dudaklar, burun ucu ve ağız açıksa dişler için ince (kirpik, kıl, gözenek) ve orta (kapak kıvrımı, dudak çizgisi) frekans enerjisi orijinal fotoğrafla karşılaştırılır. Baş oranı ve çene uyarlaması özellikleri birkaç piksel kaydırabildiği için konum faz korelasyonuyla yeniden hizalanır.
- **Yumuşamış bölge:** Sonucun *kendi* ayrıntısı sınırlı bir kazançla geri kazandırılır (en çok 2,2×). Hedef fotoğraftan doku kopyalanmaz; hedef kişinin özellikleri yeni yüze sızmaz.
- **Aşırı keskin bölge** (hale, çınlama): fotoğrafın odak düzeyine yumuşatılır.
- **Sönmüş göz ışığı:** Orijinal fotoğrafın iris içindeki speküler yansıması (sahnenin ışık kaynağı, kimlik değil) kaydırılmış irise geri konur. Kapalı gözlere dokunulmaz.
- **Göz akı tonu:** Gri, sarı veya patlamış göz akı, aynı ışık altındaki fotoğrafın kendi göz akına doğru sınırlı bir Lab kaymasıyla çekilir; iris boyanmaz.
- **Doğrulama:** İyileştirme yalnız ArcFace kimliği en çok 0,003 düşerse, bölgesel ayrıntı kapısı geçerse ve ince bölgeler ölçülebilir biçimde fotoğrafa yaklaşırsa (veya göz ışığı/göz akı düzeldiyse) kalır; aksi halde doğrulanmış sonuç aynen korunur. Maskenin dışındaki tek bir piksel bile değişmez.
- Sonuç rozeti ne yapıldığını yazar ("İnce bölgeler iyileştirildi (fotoğrafa göre ayrıntı: sağ göz 0,61→0,97, …) · göz ışığı 1/2 gözde geri getirildi"). Yanıt başlıkları: `X-Retake-Fine-Features`, `X-Retake-Fine-Detail`, `X-Retake-Catchlights`, `X-Retake-Sclera`. Yüz ağı yoksa (`no-mesh`) adım atlanır.

### NVIDIA görsel jürisi (isteğe bağlı, Hafize üzerinden)

Ultra araması kimlik için yerel ArcFace'i, doku için bölgesel ayrıntı ölçümünü kullanır; ama "hangisi gerçek fotoğraf gibi duruyor" sorusunu bir insan gözü daha iyi yanıtlar. Jüri bu boşluğu NVIDIA'nın ücretsiz barındırılan görsel modelleriyle doldurur:

- Ultra, ArcFace eşitlik bandındaki (en iyi skordan en çok 0,002 düşük) ve bölgesel ayrıntı kapısını geçmiş adayları saklar. Yerel kazanan ve en güçlü 3 eşdeğer aday, yüz çevresi bağlamıyla 512 px JPEG kırpım olarak Hafize'nin `/api/project-ai/retake/vision-judge` ucuna gider.
- Hafize, NVIDIA anahtarını kendisi tutar; panel modellerine (aşağıda jüri v2) adayları iki farklı sırayla gösterir (konum yanlılığı dengelenir). Modeller dikiş/hale, ten ve ışık uyumsuzluğu, mumsu cilt, bozuk göz/diş, çarpıklık ve netlik farkına puan verir; kişiyi tanıması istenmez.
- En az 2 geçerli oy, ⅔ uzlaşı ve belirgin puan farkı yoksa jüri karar vermez; motor da bu eşikleri yerelde yeniden uygular. Hata, zaman aşımı veya kararsızlıkta yerel seçim korunur. Jüri piksel üretmez, kimlik kapısını aşamaz.
- Varsayılan kapalıdır. Motor yapılandırılmışsa sitede **NVIDIA görsel jürisi** kutusu görünür; kutu açıkken her işlemden önceki onay penceresi neyin nereye gittiğini ayrıca yazar. Sonuç rozeti gerçek sonucu gösterir: "daha doğal görünen finalisti seçti", "yerel seçimi onayladı", "kararsız kaldı" veya "ulaşılamadı".
- Jüri 7 dakikalık Ultra süresinin içinde çalışır; GPU araması süreyi zaten doldurduysa en çok ~2 dk ekler (Render uykudaysa uyanma süresi dahil).
- **Jüri v2 (Retake v28 + Hafize jüri v2):** Panel dört farklı üreticinin güncel ücretsiz çok kipli modelidir — `nemotron-3.5-super-vl-120b`, `mistral-large-4`, `step-5-preview`, `glm-5.3-flash` — böylece tek bir model ailesinin zevki kararı belirlemez. 3'ten az model geçerli oy verirse yedekler (`muse-glimmer-30b`, `nemotron-3-nano-omni`) sorulur. Her finalist artık tek bir **inceleme paftası** olarak gider: solda yüz ve çevresi, sağda aynı düzenlemenin göz-kaş ve ağız yakın planları (yüz ağı varsa ağdan, yoksa yüz kutusundan; en çok 3× büyütme). Görsel modeller büyük görselleri küçülttüğü için kirpik, iris, göz ışığı, kaş kılı ve dudak çizgisi böylece görünür kalır. Hafize sunucusu paftayı henüz tanımıyorsa motor bir kez düz yüz kırpımlarıyla yeniden dener. Rozet "göz ve ağız yakın planlarıyla" diye yazar; `X-Retake-NVIDIA-Judge-Layout` hangi düzenin kullanıldığını söyler. Veri kuralı aynıdır: yalnız onay verilen işte, yalnız finalistlerin yüz bölgesi, yalnız Hafize'ye.

Kurulum (bir kez, PowerShell, Retake klasöründe):

```powershell
.\tools\setup_hafize_judge.ps1
```

Betik rastgele bir proje jetonu üretir, ham jetonu yalnız `%USERPROFILE%\.retake\hafize-project-token` dosyasında (yalnız senin kullanıcın okuyabilir) saklar ve Hafize için `{"retake":"<sha256>"}` özetini verir. Bu özeti Render'da `hafize-free` servisine `HAFIZE_PROJECT_AI_TOKEN_HASHES` ortam değişkeni olarak ekle ve servisi yeniden dağıt (Cloud Run kullanılırsa aynı değer Hafize deposunda GitHub Secret olur). Motor varsayılan olarak `https://hafize-free.onrender.com` adresine bağlanır; Render Free uykudan uyanırken ilk istek bir dakika kadar sürebilir. Sonra Retake motorunu yeniden başlat; `/health` içinde `nvidia_judge: "configured"` görünür. Kontrol: `.\tools\setup_hafize_judge.ps1 -Check`. Kapatmak: `-Disable` veya `RETAKE_NVIDIA_JUDGE=off`. Farklı Hafize adresi için `RETAKE_HAFIZE_JUDGE_URL` yalnız `hafize-ua.web.app`, `hafize-free.onrender.com` veya `*.run.app` üzerindeki aynı yolu kabul eder.

**Hafize jetonu olmadan, doğrudan NVIDIA:** Bilgisayarda `NVIDIA_API_KEY` varsa (ortam değişkeni ya da Retake klasöründeki git dışı `.env`, `functions\.env`, `.dev.vars`; başka dosya için `RETAKE_ENV_FILE`) jüri Hafize'yi beklemeden NVIDIA'nın `integrate.api.nvidia.com` ucuna doğrudan gider. `nemotron-3.5-super-vl`, `mistral-large-4` ve `glm-5.3-flash` paralel sorulur; her model adayları farklı sırada görür ve bir oy verir; tek görsel kabul eden modele numaralı tek karşılaştırma görseli gider. Aynı ⅔ uzlaşı kuralı yerelde uygulanır. Hafize jetonu varsa önce o kullanılır. Anahtarın değeri hiçbir yere yazılmaz; açılış logu yalnız kaynağını söyler. Test (kişisel fotoğraf göndermez, sentetik görsel):

```powershell
conda run --no-capture-output -n facefusion python tools\nvidia_judge.py
```

Neden NVIDIA'nın görüntü düzenleme modelleri (FLUX.2 Klein, FLUX.1 Kontext, Qwen-Image-Edit) yüzü üretmek için kullanılmıyor: ücretsiz barındırılan uçlar düzenleme modunda yalnız NVIDIA'nın önceden tanımlı örnek görsellerini kabul ediyor, kişisel fotoğraf yüklenemiyor; yerel NIM konteynerleri ise 48–80 GB VRAM istiyor (bkz. [docs/NVIDIA_SETUP.md](docs/NVIDIA_SETUP.md)).

## Windows kurulumu

Gereksinimler: Windows 10/11, NVIDIA CUDA destekli GPU (bu geliştirme yapılandırması RTX A4000 16 GB), Conda, Git ve FFmpeg.

PowerShell'de Retake deposunu açıp:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\\tools\\install_facefusion_windows.ps1
```

Kurulum FaceFusion 3.9.2, Python 3.12, CUDA 12.9 runtime, cuDNN 9.10 ve CUDA destekli ONNX Runtime ortamını hazırlar.

Ardından yerel servisi başlat:

```powershell
.\\tools\\start_facefusion_retake.ps1
```

Servis sağlık kontrolü: `http://127.0.0.1:8765/health`

Ayrıntılı kurulum ve sorun giderme: [docs/LOCAL_FACEFUSION_SETUP.md](docs/LOCAL_FACEFUSION_SETUP.md).

### Tek komutla tanı raporu (doctor)

Kalite beklenenden düşükse veya motor yanıt vermiyorsa önce bunu çalıştır:

```powershell
.\tools\retake_doctor.ps1              # tam denetim, rapor panoya kopyalanır
.\tools\retake_doctor.ps1 -ProbeJury   # + Hafize jürisine iki sentetik renk kartı (fotoğraf değil)
.\tools\retake_doctor.ps1 -Offline     # yalnız bu bilgisayar (GitHub/Hafize/site yok)
```

Rapor tek metinde şunları denetler ve önem sırasıyla yapılacak adımları yazar:
depo sürümü ve `origin/main` farkı, çalışan motorun kalite sürümü (depoyla aynı mı),
açılış görevinin doğru klasörü çalıştırıp çalıştırmadığı, 8765'i başka bir programın
tutup tutmadığı, CUDA, yüz çözünürlüğü (1024x1024 değilse uyarır), ArcFace/önbellek
durumu, ekran belleğini kullanan diğer uygulamalar (ör. ArcGIS Pro), boş disk,
motor ortamındaki paket çakışmaları (`onnxruntime` + `onnxruntime-gpu`), kimlik modeli dosyaları
(`hyperswap_1b_256` ve yedeği hazır mı), jüri yolu (Hafize jetonu ya da `.env` içindeki
`NVIDIA_API_KEY` ile doğrudan; anahtarın değeri okunmaz, yazılmaz) ve Hafize jürisinin model
sağlığı, yayındaki sitenin sürümü ve motor olay kaydı (yedek kimlik modeline düşme ve bölgesel
ayrıntı uyarıları dahil). `-ProbeJury` doğrudan yolda motorun kendi öz testini çalıştırır.
Hiçbir ayarı değiştirmez, hiçbir şey indirmez veya kurmaz.

**Gizlilik:** rapor fotoğraf, dosya adı, eşleştirme kodu, Hafize jetonu, anahtar,
Windows kullanıcı/bilgisayar adı ve yerel yol içermez (testlerle doğrulanır).

**Motor olay kaydı:** gizli (açılış görevi) motor ham çıktısını yine saklamaz; yalnız
kaliteyi açıklayan satırlar — GPU bellek hatasıyla çözünürlüğe inme, gerçekçilik
aşaması hatası, atlanan jüri veya ince adım, iş sonucu (tur, benzerlik, süre) —
yolları, adresleri ve uzun dizgeleri temizlenmiş olarak `%USERPROFILE%\.retake\engine-events.jsonl`
dosyasına yazılır (256 KB'ta döner; eşleştirme kodu/jeton içeren satırlar hiç yazılmaz).
Kapatmak için: `RETAKE_EVENT_LOG=off`.

### Fotoğraf gerçekçiliği katmanı (önerilir, tek seferlik kurulum)

FaceFusion'ın yüz modelleri yüzü 256 px'te çizer: cilt mumsu, dudak düz ve parlak, gözler bulanık kalır. Bu katman, yüzü gerçek fotoğraflarla eğitilmiş bir difüzyon modeliyle (Realistic Vision 6, SD 1.5 inpainting) yeniden işler. Model **kişinin kendi ArcFace kimliğiyle** (25 referansın kimlik merkezi, IP-Adapter FaceID) yönlendirilir; böylece gerçekçilik yüzü "genel bir insana" çekmez. Sonuç sahnenin ışığını ve rengini FaceFusion'dan alır, gözenek, kıl, dudak kıvrımı ve göz parıltısı gibi ince dokuyu modelden.

Motor her işte üç sürüm üretir, hepsini ArcFace ile ölçer ve kişiye en yakın olanı kullanır. Hiçbiri FaceFusion sonucundan iyi değilse FaceFusion sonucu kalır. Kullanıldığında sonuç rozetinde "fotoğraf gerçekçiliği" yazar; motor bunu `X-Retake-Realism: on` başlığıyla bildirir. Kullanıcının fotoğraflarıyla yapılan ölçümde ArcFace benzerliği FaceFusion'da 0,394 iken bu katmanla 0,45–0,47 oldu.

```powershell
.\tools\install_realism.ps1
```

Kurulum `retake-realism` adlı ayrı bir conda ortamı açar; FaceFusion ortamına dokunmaz. Modeller `C:\AI\RetakeRealism\models` altına iner (~2,6 GB). NVIDIA GPU (~4 GB bellek) gerekir. Kurulumdan sonra `start_facefusion_retake.ps1` katmanı kendiliğinden açar; kapatmak için `-DisableRealism` kullanılır.

### Kişisel model (en yüksek benzerlik için, tek seferlik eğitim)

Gerçekçilik katmanı, kişinin 25 fotoğrafıyla eğitilen bir LoRA ile "kişiyi tanıyan" bir modele dönüşür. Model sakalı (yanaklara ne kadar yayıldığı dahil), cildi, kaşları ve dudakları öğrenir. Fotoğraflardan yüz kırpımları otomatik çıkarılır; gözleri görünmeyen fotoğraflar (güneş gözlüğü) eğitime alınmaz. Eğitim ayarları GPU belleğine göre seçilir: 512 px, yaklaşık 1000 adım, 10 GB altında bellek tasarrufu açık. Etkin kişisel model varsa motor onu kullanır ve her sürüm ArcFace ile ölçülür. Yeni eğitimler etkin modeli değiştirmez; ayrı aday klasörüne kaydedilir. Bağımsız kabul testi ve elle etkinleştirme gerekir.

Kişisel model varken her render'ın bir de **hibrit** sürümü üretilir: yanaklar, çene, sakal, bıyık ve dudaklar kişisel modelden; gözler, kaşlar ve burun swap'tan gelir. Gözler, kaşlar ve burun ArcFace kimliğinin çoğunu taşır. Kullanıcının fotoğraflarıyla ölçümler (CPU'da 600 adımlık eğitim):
- Hiç fotoğraf verilmeden yazıyla üretilen yüzler kişiye 0,58 ve 0,49 benziyor; genel modelde 0,07 ve 0,006.
- Bahçe fotoğrafında tam kişisel render 0,69, swap zinciri 0,794, hibrit **0,788**. Hibritte sakal, referanslardaki gibi yanaklara kadar dolu.

```powershell
.\tools\train_personal_model.ps1
```

Önce `install_realism.ps1` kurulmuş olmalı. Temel model (~2,1 GB) ilk seferde iner. Fotoğraflar değişirse eğitim yeniden çalıştırılır. Yeni 93 kare için `python tools/personal_dataset_audit.py` ile aday veri denetimi yapılabilir; otomatik eğitim girdisi değildir. [Bağımsız doğrulama ve aday modeli](docs/PERSONAL_LORA_VALIDATION.md).

## Web uygulaması

- `index.html` statik web arayüzüdür.
- Ana akışta yalnızca fotoğraf yükleme, sonuç ve "Yeniden oluştur" bulunur. Kişisel referans yönetimi kapalı bir "Yüz profili ayarları" alanındadır; varsayılan 25 referans otomatik yüklenir.
- Her düzenleme veya yeniden oluşturma öncesinde tema uyumlu onay penceresi gösterilir; hedef ve referans yüz kırpımları gönderilmeden önce işlem bazında açık onay alınır.
- **Kendi 25 fotoğrafını seç** ile varsayılan havuz yerine kişisel referans fotoğraflarını kullanabilirsin. 25 JPG, PNG veya WebP dosyası gerekir; her dosya en fazla 25 MB ve görsel en fazla 20 MP olabilir. Referans görselleri işlem belleğini sınırlamak için 2048 px kenara küçültülür; kaynaklar profil anahtarı için değişmeden kullanılır. Yeni sayfa oturumunda fotoğrafları gizlilik nedeniyle yeniden seçmen gerekir.
- MediaPipe, tarayıcıda hedef ve referans fotoğraflarındaki yüzleri algılar; profil aynı sekmede bir kez oluşturulup sonraki hedeflerde bellekte yeniden kullanılır.
- Her referans önce FaceLandmarker, gerekirse BlazeFace kısa menzil ve tam menzil modelleriyle yeniden algılanır. Bir fotoğraf yine de hizalanamazsa işlem durur ve dosya adı gösterilir; 19/25 gibi eksik bir profille devam edilmez.
- Hedef yüz crop'u, 25 referansın tamamından alınan yüz crop'ları, ağırlıklar ve hizalanmış profil aynı bilgisayardaki FaceFusion servisine gönderilir. Sunucu bu crop'ların ArcFace tutarlılık raporunu da çıkarır.
- AlphaFace ve UniFace sonuçları tek hibrit yüze birleştirilir; alt yüz bölgesinde sakal/bıyık görünümü desteklenir. Sonuç hedefe maske ile uygulanır ve maske dışı piksel bütünlüğü kontrol edilir.
- İlk kez açarken tarayıcı `retake06-ua.web.app` için yerel ağ erişimi isterse izin verilmelidir.
- Arka planı silinmiş (saydam) bir fotoğraf seçilirse uyarı gösterilir: Retake yalnız yüzü değiştirir, silinmiş arka planı geri getiremez. Böyle bir fotoğraf JPG'de siyah arka plana döneceği için PNG olarak kaydedilir.
- Seçilen kişisel fotoğraflar tarayıcıda açılır ve yüz crop'ları çıkarılır. Yalnızca kullanıcı düzenlemeyi başlatıp açık onay verdikten sonra hedef yüz crop'u ve referans crop'ları bu bilgisayardaki `127.0.0.1:8765` servisine gönderilir; üçüncü taraf çıkarım API'si kullanılmaz.
- Varsayılan 25 referans fotoğrafı ilk açılışta bir kez indirilir ve tarayıcı önbelleğinde (Cache Storage) kalıcı olarak saklanır; sonraki açılışlarda ve ana ekrana eklenen uygulamada yeniden indirilmez. Yalnızca birkaç KB'lık liste dosyası kontrol edilir. **Varsayılan havuza dön** fotoğrafları yeniden indirir. Tarayıcı verileri silinirse fotoğraflar bir kez daha iner.
- Referans fotoğrafları sırayla açılıp küçültülür; profil hazırlama ilerlemesi görünür. **Fotoğrafları ve profili temizle** seçili fotoğrafları oturum belleğinden ve önbelleğe alınmış kırpılmış profili IndexedDB'den siler. Kaynak fotoğrafları cihazdaki dosyalarından silmez.

## Tasarım

- "Atelier" teması: porselen (açık) ve obsidyen (koyu) zemin, şampanya altını vurgu; Geist ve Instrument Serif yazı tipleri `assets/fonts/` altında barındırılır (SIL Open Font License 1.1, lisans metinleri aynı klasörde).
- Logo: heykelin halkasından esinlenen, tek şerit gibi akan "R" monogramı (`icons/retake.svg`, PNG simgeler bundan üretilir).
- Masaüstünde heykel tüm genişliğe yayılır ve yeri yalnızca hero kutusunun boyutuna göre hesaplanır; açık ve koyu temada aynıdır. Telefonda heykel kartında parmakla sürükleme fare gibi parçacıkları dağıtır.
- Açılışta önce heykel çizilir; yüz algılama modeli ve 25 referans fotoğrafı sayfa boşa çıkınca (ya da fotoğraf seçmeye uzanınca) yüklenir. Referanslar ikişer ikişer açılır.

## Telefon, tablet ve PWA ile kullanım

Yüz dönüşümü NVIDIA ekran kartlı bilgisayarda çalışır; telefon bu bilgisayardaki motoru şifreli bir tünel ve eşleştirme koduyla kullanır. Fotoğraflar bir AI servisine yüklenmez, yalnızca tünel sağlayıcısının (Cloudflare veya Tailscale) şifreli bağlantısından geçer.

1. Bilgisayarda motoru eşleştirme moduyla başlat:

   ```powershell
   .\tools\start_facefusion_retake.ps1 -EnablePairing
   ```

   Pencerede bir **EŞLEŞTİRME KODU** yazar (`%USERPROFILE%\.retake\pairing-token` dosyasında saklanır, her açılışta aynıdır).
2. Ayrı bir pencerede tüneli aç ([cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/) kurulu olmalı):

   ```powershell
   cloudflared tunnel --url http://127.0.0.1:8765
   ```

   Çıktıdaki `https://….trycloudflare.com` adresini not et. Tailscale kullanıyorsan `tailscale serve` ile verilen `https://….ts.net` adresi de çalışır.
3. Telefonda https://retake06-ua.web.app adresini aç → **Motor bağlantısı** → adresi ve kodu gir → **Bağlan**.
4. Safari'de **Paylaş → Ana Ekrana Ekle** (Android Chrome'da **Uygulamayı yükle**) ile Retake'i uygulama olarak kurabilirsin. Adres ve kod yalnızca o cihazın tarayıcısında saklanır.

Notlar:
- Eşleştirme açıkken motora gelen her istek kodu taşımak zorundadır; kodu bilen herkes motoru kullanabilir, paylaşma. Kodu yenilemek için `pairing-token` dosyasını silip motoru yeniden başlat.
- Ücretsiz `trycloudflare.com` adresi tünel her açıldığında değişir; telefonda adresi güncellemek gerekir.
- Uzun işlemler arka plan işi olarak çalışır; telefon ekranı kapansa bile işlem bilgisayarda sürer, uygulama yeniden açıldığında durum tekrar sorgulanır.

## Sonuç stüdyosu

- **Kimlik benzerliği:** Motor her sonucu ve orijinal yüz kırpımını, 25 referansın ortak ArcFace kimlik vektörüyle (aykırılar hariç ortalama) karşılaştırır. Sonuç panelinde "Kimlik benzerliği 66 · Çok güçlü · orijinal 21" gibi gösterilir; her görünümün küçük resminde puanı yazar, en benzer görünüm ★ ile işaretlenir. Bu bir benzerlik ölçüsüdür, kimlik kanıtı değildir; ölçüm başarısız olursa sonuç yine gelir, yalnızca puan gösterilmez.
- **Profil sağlığı:** Yüz profili ayarlarında 25 referansın birbirine uyumu ve diğerlerine benzemeyen fotoğraflar (etkileri otomatik azaltılır) listelenir.
- **Basılı tut, karşılaştır:** Sonuç fotoğrafına basılı tutunca orijinal, bırakınca sonuç görünür.

- **Önce / Sonra** kaydırıcısı orijinal ile sonucu aynı karede karşılaştırır.
- **Dönüşüm gücü** (%30–100) sonucu orijinalle harmanlar; indirme ve paylaşım bu ayarı kullanır.
- Son altı görünüm küçük resim olarak tutulur; aralarında geçiş yapılabilir.
- PNG (kayıpsız) veya JPG olarak indirilebilir; destekleyen telefonlarda **Paylaş** ile doğrudan Fotoğraflar'a kaydedilebilir.

## Firebase Hosting

Firebase projesi: `projelerim-8fecd`  
Hosting hedefi: `retake06` → site `retake06-ua`  
Canlı adres: https://retake06-ua.web.app

Sadece bu siteyi dağıtmak için:

```bash
npx --yes firebase-tools@latest deploy --only hosting:retake06 --project projelerim-8fecd
```

Diğer Hosting sitelerini güncellememek için `--only hosting:retake06` hedefini koru. Firebase CLI oturumu yoksa önce `npx --yes firebase-tools@latest login --no-localhost` ile doğrulama yap.

Eski adres https://retake06.web.app (`hafize-23465` projesi, `.firebaserc` içinde `legacy`) bant genişliği kotası dolduğu için yerini yeni siteye bıraktı. Yerel FaceFusion motoru iki adrese de izin verir.

## Gizlilik ve referans görselleri — önemli

Yüz profili ve çıkarım yerel bilgisayarda yapılır; kırpılmış profil görselleri ve ağırlıklar tarayıcının IndexedDB alanında cihazda saklanır. Ancak 25 orijinal referans JPEG'i public GitHub deposunda ve Firebase Hosting alanında bulunabilir; eski Git commit'lerinde de kalmış olabilir. Yerel profil önbelleği bu kaynak fotoğrafları public olmaktan çıkarmaz. Bunları gizli kabul etme. Fotoğrafları public depodan çıkarmak ve Git geçmişini temizlemek ayrı bir güvenlik çalışmasıdır; yalnızca yeni commit'ten silmek geçmiş kopyaları ortadan kaldırmaz.

R51'den beri her CI koşusu ve her Hosting yayını `tools/publish_guard.py`'den geçer: yayınlanan dosyalar `tools/publish_policy.json` allowlist'inde olmalı, yayınlanan fotoğraflar bir referans manifestinde listelenmeli, kişisel fotoğraf klasörlerinin sayısı politikadakine eşit olmalı, hiçbir görüntü GPS konumu taşımamalı ve izlenen dosyalarda ağırlık, embedding ya da gizli anahtar bulunmamalı. Yeni bir yüz fotoğrafı ancak politika dosyası bilinçli olarak düzenlenerek yayınlanabilir. Ayrıntı ve migrasyon planı: `RETAKE_SECURITY_AUDIT.md`.

Model ağırlıklarının lisansları farklıdır. FaceFusion kataloğunda `hyperswap_1b_256` ResearchRAIL, `alphaface_256` Non-Commercial, `uniface_256` ise Unknown olarak listelenir. Ticari kullanım hakkı olduğunu varsayma; iki modelin ve yardımcı ağırlıkların lisansını ayrı ayrı doğrula.

## Testler

```bash
npm test
npm run validate
```

Yerel FaceFusion Windows servisi Python tarafında `tools/facefusion_local_server.py` ile çalışır; Retake web arayüzünün Node sunucusuna veya Firebase Functions'a ihtiyacı yoktur.

## Native iOS

`ios/Retake.xcodeproj` SwiftUI uygulama kabuğu ve PhotosPicker/Vision altyapısını içerir. FaceFusion'ın Windows/CUDA motoru iOS üzerinde çalışmaz; native iOS için ayrı Core ML uyumlu model, model lisansları ve performans çalışması gereklidir. Şu an native iOS inference tamamlanmış değildir.

## 7 dakikalık Ultra-420 v16'ya geçiş

Github'a kod eklenmesi **Firebase Hosting** sürümünü ya da Windows üzerinde zaten açık FaceFusion sürecini değiştirmez. Canlı sayfada eski `app.js` ve `/health.model=retake_hybrid_25_reference_v11` görülüyorsa yeni sürüm hâlâ kullanılmıyor demektir. Retake klasöründe PowerShell:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\\tools\\update_retake_ultra.ps1
```

Bu komut `git pull --ff-only origin main` yapar, Firebase CLI mevcut ve oturum açıksa `projelerim-8fecd` projesindeki `hosting:retake06` hedefine yayınlamayı dener; yalnızca Retake'nin eski Python köprüsünü durdurup FaceFusion sunucusunu v16 ile yeniden başlatır. Eşleştirme açıksa korunmaya çalışılır. CUDA/FaceFusion ve isteğe bağlı gerçekçilik modelleri zaten kurulu olmalıdır; ilk kez kurmak için `docs/LOCAL_FACEFUSION_SETUP.md` dosyasına bak. Firebase yoksa `npm install -g firebase-tools` ve `firebase login` kullan.

Güncel motorun sağlık değerleri: `model=retake_hybrid_25_reference_ultra_v16`, `ultra_mode=true`, `ultra_rounds=24`, `ultra_min_seconds=420`. ArcFace'in `0.83` değeri kalibre edilmiş %83 kimlik ihtimali değildir.

## Retake v17: ince koyu yüz konturu ve Ultra zaman tahmini

v16 ile yapılan gerçek fotoğraf denemesinde, aktarılan yüzün alın–yanak–çene boyunca ince koyu bir kesme çizgisi oluşabildiği gözlendi. v17, yalnızca **değişmiş yüzün kenarındaki** yeni ve belirgin kararmaları tespit ederek 5×5 medyan tabanlı dar bir kontur düzeltmesini alternatif aday olarak oluşturur (`tools/retake_rim_cleanup.py`). Fotoğrafın dışı ve PNG alfa kanalı değiştirilmez. **ArcFace** ile kişisel profil benzerliği yeniden ölçülür; 0.004 mutlak kosinüs puanından daha büyük bir kayıp varsa düzeltme atılır. Bu tek başına kişisel kimlik benzerliğinin artacağını garanti etmez; çizgi artefaktını azaltmayı amaçlar.

Ultra-420 tahmini kalan süre artık teorik 24 turun tamamını (ör. 73 dakika) toplamaktan kaçınır. Yeni GPU turu 420 saniyelik arama penceresi dolduğunda başlatılmaz; devam eden CUDA geçişi bu süreyi aşabilir. Eksik hız geçmişinde veya final süre beklemesinde ETA hesabı hata vermez. Ekrandaki ArcFace sayı değeri artık 83 yerine örneğin **82,8** ya da **83,3** gibi bir ondalıkla gösterilir; bu sayı doğrulanmış kişinin kimlik olasılığı değildir.

Yeni sürüme geçmek için `.\\tools\\update_retake_ultra.ps1` çalıştırılmalı ve gerekirse Firebase yayını tamamlanmalıdır. Sağlık kontrolü `model=retake_hybrid_25_reference_ultra_v17` göstermelidir. Web arayüzü geçiş süresince hem v16 hem v17 Ultra motorlarına bağlanabilir.


## Retake v18 — otomatik sakal, bıyık ve çene transferi (Ultra-420)

Önceki v17 sürümünde sakal çoğunlukla açık/koyu renk dengelemesiyle işleniyordu; gerçek referans fotoğrafını yüzün üzerine taşıyan seçenek ise varsayılan olarak kapalıydı. v18 ile MediaPipe 478 işaretli yüzde **pozla eşleşen en fazla 3 gerçek referans fotoğrafı**, varsayılan olarak *yalnızca sakal / bıyık / çene* adayı için hazırlanır. `tools/lower_face_transfer.py` kaynak fotoğraftaki gerçek kıl/doku bilgisini hedef yüze 478 noktalı üçgenlerle taşır, dudakları, ağız açıklığını, gözleri, saç ve kıyafetleri değiştirmez. Yüzün tümünü gerçek fotoğraftan aktarmak hâlâ ayrı bir kullanıcı seçeneği olarak kalır.

Ayrıca, referans yüzün ölçülen çene konturunu daha güçlü uygulayan bazı Ultra varyasyonları bulunur. Ortaya çıkan alternatifler yine v18 motorundaki ArcFace kimlik, kenar dikişi ve gerçekçilik kontrollerinden geçirilir; değişiklik yüzü daha az benzetiyorsa önceki güvenilir adaya dönülür. Pozu eşleşen referans bulunamadığında alt yüz nakli devreye girmez. **Bu algoritma 83 skorunu kesin olarak yükseltme garantisi vermez** ve salt koyuluk/eşleştirme ölçüleri biyometrik çene/sakal kimlik skoru değildir.

GitHub `main` güncellenmesi tek başına **Firebase web yayını veya Windows'ta açık FaceFusion motorunu** güncellemez:

```powershell
Set-Location "C:\\AI\\retake"
.\\tools\\update_retake_ultra.ps1
```

Yeni yerel motorun `/health` yanıtında `model=retake_hybrid_25_reference_ultra_v18` görünmelidir. Canlı `app.js` dosyasında `X-Retake-Lower-Face-Transfer` bulunması web yayınının güncelliğine işarettir. Güncel arayüz, v18 motorunu zorunlu kılar.

## Retake v19 — full-face identity reconstruction (Ultra-420)

Retake v19 now compares **three distinct kinds of identity-preserving candidate** automatically: FaceFusion's original masked AI identity, a 478-point triangulated transfer of the person's own *beard/moustache/chin*, and a broader reference **full-face** transfer including visible skin, eyes, nose and lower-face detail. The reference face is warped to the target pose and lighting; the target's mouth opening, hairline, scene, clothes and outer image are preserved. Since FaceFusion's official `--face-mask-regions` choices do **not** include a beard region, the real-reference candidate explicitly covers beard pixels **even where the skin-only FaceFusion swap left the original facial hair unchanged**. Masks fade within the mesh; mismatched poses and visible seam failures are rejected.

**Selection is not forced.** Every reference candidate competes against the pure AI candidate using local ArcFace, invisible seam, texture and realism gates. A near-tied complete-reference candidate can win, but never at the cost of a significant verified identity drop. The source reference shortlist now tolerates moderate pose differences, which are separately verified by the real-photo landmark fit. Some occlusions (a hand over the face) cannot be reliably detected without additional segmentation: those photos may need a different source/pose.

**GPU time:** Up to 24 identity variants still use a **420-second search budget and a minimum 420-second elapsed time** for a successful result. The heavyweight diffusion/personal LoRA photographic-realism stage now runs **once, on the leading verified finalist** rather than once in each candidate. If it worsens identity/texture, the original best stays. Reference triangle warp results are cached within each round rather than computed three times for every tone setting. A running GPU pass can exceed 420 seconds; no absolute completion SLA or exact 100% identity guarantee is possible.

**Activate the already-merged code on your Windows PC and Firebase site**:

```powershell
Set-Location "C:\\AI\\retake"
Set-ExecutionPolicy -Scope Process Bypass
.\\tools\\update_retake_ultra.ps1
```

The helper pulls main, tries `firebase deploy --only hosting:retake06 --project projelerim-8fecd` if CLI/authentication is available, and restarts only the Retake Python bridge. It **does not** magically install missing CUDA, diffusion checkpoints or train a personal LoRA. To confirm the new engine: `(Invoke-RestMethod "http://127.0.0.1:8765/health").model` must equal `retake_hybrid_25_reference_ultra_v19`. The live `app.js` should contain `X-Retake-Complete-Identity`. GitHub merge does not automatically publish or restart the user's computer.


## Retake v20 — Gerçek GPU logundan doğrulanan kritik Ultra hataları

23 Kasım 2026 tarihli **canlı v19 GPU testi** iki ayrı kalite sorununu doğruladı. İlk olarak FaceFusion 3.9.2 yalnızca **0.05 aralıklarla** verilen `--face-swapper-weight` değerlerini kabul ederken, v19'un 24 adaylık listesinde `0.94, 0.99, 0.98, 0.97, 0.96, 0.92` gibi geçersiz değerler vardı. Bu turlar sessizce eleniyor, gerçekte çok daha az varyasyon çalışıyordu. v20, tüm 24 varyasyonu doğrudan geçerli değerlerle tanımlar (1.00 / 0.95 / 0.90). `supported_facefusion_weight()` CLI'ye gönderim **ve GPU önbellek anahtarı** için ikinci bir güvenlik katmanı olarak 0.05'e yuvarlama yapar; tüm varyasyonların CLI uyumluluğu regresyon testleriyle sınanır.

İkincisi, v19'daki gerçek sakal/çene ve tam yüz nakli **ara aday** olarak başarıyla oluşturulsa da ArcFace skorları (sakal 0.797–0.817, tam yüz yaklaşık 0.632–0.652) saf kimlik yedeğinin (0.833) altında kalınca **nihai çıktı sürekli `identity-only`** oluyordu. Böylece gerçek referans sakalı ve çene şekli geri alınmış oluyordu. v20, güçlü kimlik yedeğinin ÜZERİNE doğrudan, iki ayrı güçte (0.35, 0.65) gerçek sakal/çene adayı, iki düşük güçte (0.20, 0.40) tam yüz referans dokusu adayı ve referansa göre ayrı bir çene geometrisi adayı oluşturur. Bölgesel sakal adayları, mevcut kimlik yedeğinin sınır dikişine göre belirgin daha kötü kenar oluşturmuyorsa ölçülür. **Sadece 0.003 veya daha küçük mutlak ArcFace kaybı** varsa, referans sakalı/çene varyantı kimliği değiştirmeyen yedeğin yerine geçebilir. Büyük kimlik kaybı varsa yine `identity-only` korunur; başarı garantisi veya sahte skor yükseltmesi yapılmaz.

Üçüncüsü, ana gerçekçilik/difüzyon modelleri üç render üretmiş ama ArcFace 0.730 / 0.722 / 0.703 ölçtüğünden v19 bunları doğru biçimde elemişti. v20 bu kimlik koruma filtresini **gevşetmez**. Bu skorlar kalibre edilmiş kimlik yüzdeleri değildir.

Sonuç ekranı, saf kimlik yedeği seçildiğinde **referans sakal/çene aktarımının finalde kullanılmadığını** dürüstçe gösterir. `/health.model` v20'yi, `X-Retake-Identity-Selection` ise gerçekten seçilen final yöntemini belirtir. Örneğin `identity-beard` veya `identity-jaw` ancak ArcFace ve kenar koşulları sağlanınca döner.

Windows kurulumunda eski `C:\AI\retake` klasörü GitHub geçmişiyle ayrışmıştı. Onun yerine 23 Kasım'da oluşturulan güvenli worktree kullanılır:

```powershell
Set-Location "C:\AI\retake-v19-20261123-143224"
git pull --ff-only origin main
.\tools\update_retake_ultra.ps1 -SkipPull
```

Devam eden iş yokken motor yeniden başlatılmalıdır. Firebase deployment başarılıysa tarayıcıda Ctrl+F5; motor `(Invoke-RestMethod "http://127.0.0.1:8765/health").model` ile `retake_hybrid_25_reference_ultra_v20` olarak kontrol edilir. Bir GitHub merge işlemi **bilgisayarda çalışan servisi veya canlı siteyi** kendiliğinden güncellemez.


## Retake v21 — ölçülen kontur onarımı

Gerçek v20 GPU çıktısında saç çizgisi, şakaklar ve çene altında koyu yapay sınır görülürken motor "6496 piksel yüz konturu temizlendi" diyordu. Önceki 5x5 medyan filtre piksel sayısını başarı olarak bildiriyor, 2–4 piksel kalınlığındaki koyu çizgiyi tam kaldırmıyordu.

v21, sınır bandını genişleterek **yalnızca orijinal hedef fotoğraftan belirgin şekilde daha koyu hale gelmiş, alfa içindeki** kontur piksellerini Telea ile tamamlar; medyan filtre alternatifini de karşılaştırır. Düzenleme başarılı kabul edilmek için tespit edilen koyu çizginin **en az %25 azalması** gerekir. Göz, sakalın içi, fotoğraf çevresi ve alfa maskesi korunur. Son ArcFace testi önceki **en fazla 0,004 skor kaybı** koşulunu korur. Loglarda artık tespit edilen koyu sınırın gerçekte yüzde kaç azaldığı da gösterilir.

Bu, görsel yüz kenarı iyileştirmesidir; **kimlik skorunu artırma veya kusursuz eşleşme garantisi değildir**. Sentetik testler gerçek fotoğraftaki bütün hataları dışlamaz. Beklenen `/health.model`: `retake_hybrid_25_reference_ultra_v21`.

Bilgisayarındaki çalışan güncel worktree klasöründen (eski `C:\AI\retake` Git geçmişi ayrıştığı için kullanılmamalı), fotoğraf işi yokken:

```powershell
Set-Location "C:\AI\retake-v19-20261123-143224"
git pull --ff-only origin main
if ($LASTEXITCODE -ne 0) { throw "Güncelleme tamamlanmadı" }
.\tools\update_retake_ultra.ps1 -SkipPull
```

GitHub merge tek başına yerel GPU motorunu veya Firebase Hosting'i yayımlamaz.


### Retake v22 — ince yüz/çene çizgisi ve karar kayıtları

v21 gerçek fotoğraf testinde motor ve Firebase doğru sürümde çalışsa da v20 ve v21 çıktıları piksel bazında neredeyse aynı kaldı; kazanan ilk tur için kontur temizliği uygulanmamıştı. v21 koyu çizginin geniş 11–27 piksellik sınır bandının en az %3'ünü kaplamasını beklediği için ince fakat uzun bir çizgi elenebiliyordu. v22, şüpheli koyulaşmayı **yalnızca 7–13 piksellik dar gerçek kontur şeridinde** puanlar, en az %1,5 şerit payı / asgari koyu piksel koşulunu kullanır ve işe yarayan onarımı yine ArcFace doğrulamasına gönderir. Çizgi hedef fotoğrafın kendisinde de varsa onarılmaz.

Her doğrulanan turda `[Retake] Kontur taraması: koyu piksel=...; kenar payı=%...; karar=...; azalma=%...` yazılır. `karar=repaired` olsa dahi sonraki `Kontur adayı kimliği koruyamadı; atlandı` kaydı olasıdır: bu durumda onarım **nihai sonuçta kullanılmamıştır**. Bu yeni tanı kayıtları gerçek kaynak fotoğraf olmadan önceki atlanmanın kesin sebebini varsaymak yerine sonraki testte ölçmeye yarar.

Güncelleme, tamamlanan fotoğraf işlemi yokken: `git pull --ff-only origin main`, ardından `.\tools\update_retake_ultra.ps1 -SkipPull`. Motor `retake_hybrid_25_reference_ultra_v22` dönmelidir. Görsel kalitenin arttığı ancak yeni üretilmiş gerçek sonuçla doğrulanabilir.

### Doğrulanmış GitHub Hosting dağıtımı (R27)

`Retake verified hosting` iş akışı yalnız başarılı **main push** Web quality çalıştırmasının ardından ve test edilen commit hâlâ main ise çalışır. Önce canlı dosyaların SHA-256 değerlerini kontrol eder. Yayın zaten eşleşiyorsa tekrar dağıtım yapmaz. Yayın farklıysa yalnız bu repoda önceden yetkilendirilmiş `FIREBASE_SERVICE_ACCOUNT_PROJELERIM_8FECD` Actions sırrı varsa `projelerim-8fecd / retake06` Hosting hedefini dağıtır; yoksa açık hata verir. Sır veya yetki bu kod tarafından oluşturulmaz, genişletilmez veya yazdırılmaz. PR'lar üzerinden dağıtım yapılmaz. Sonrasında `python tools/verify_live_hosting.py` kodu, manifestleri ve listelenen referans JPEG'lerini canlı CDN'den tekrar okuyup karşılaştırır. Başarısız eşleşme canlı yayının doğrulanmadığı anlamına gelir. Yerel Windows motoru ve LoRA eğitimi ayrıca çalıştırılmalıdır.
