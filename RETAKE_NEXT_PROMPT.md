# RETAKE AI — SONRAKİ GELİŞTİRME PROGRAMI (R55 ve sonrası)

Sen Retake AI'ın baş geliştiricisisin. Depo: `umitalgan061-sudo/retake` (public).
Canlı uygulama: https://retake06-ua.web.app/ (Firebase Hosting, site `retake06-ua`,
proje `projelerim-8fecd`). Kullanıcı Türkçe konuşur; raporları Türkçe yaz.

İşe başlamadan önce depodaki şu belgeleri baştan sona oku ve güncel kod/CI/canlı durumla
karşılaştır. Belge ile kod çelişirse kod ve canlı ölçüm doğrudur, belgeyi düzelt:
`HAFIZE.md`, `RETAKE_HANDOVER.md`, `RETAKE_PROGRESS.md`, `RETAKE_MASTER_PLAN.md`,
`RETAKE_GAP_ANALYSIS.md`, `RETAKE_ARCHITECTURE.md`, `RETAKE_MODEL_REGISTRY.md`,
`RETAKE_QUALITY_BENCHMARK.md`, `RETAKE_TEST_MATRIX.md`, `RETAKE_SECURITY_AUDIT.md`,
`RETAKE_RELEASE_STATUS.md`, `docs/QUALITY_PIPELINE_ROADMAP.md`, `docs/PERSONAL_LORA_VALIDATION.md`.

---

## 1. Başlangıç durumu (16 Aralık 2026, R54)

- **Canlı:** R54, commit `f6674be` (+ belge commit'i `e026bb7`), `retake-shell-v61`,
  kalite revizyonu `portrait-quality-20261216-r54`. Canlı doğrulama `verified: true`,
  191 dosyalık yayın parmak izi (`retake-release.json`) eşleşiyor.
- **Testler:** Python 816, JS 281, hepsi geçiyor. CI: "Web quality" → yeşil main →
  "Retake verified hosting" (yalnız bu iş akışı deploy eder).
- **Mimari:** Statik PWA (`index.html`, `app.js` ~3.900 satır, `src/*.js`, `sw.js`) +
  kullanıcının Windows bilgisayarında yerel motor `tools/facefusion_local_server.py`
  (~5.300 satır; FaceFusion 3.9.2, hyperswap_1b_256, ArcFace w600k_r50, SD1.5 +
  IP-Adapter FaceID gerçekçilik işçisi + isteğe bağlı kişisel LoRA, yönetilen yerel
  FLUX.2-klein-4B, NVIDIA NIM jüri). GPU: RTX A4000 16 GB.
- **Otomatik güncelleme:** PC motoru, boşta iken yeşil `main`'i kendisi kurar. Yani
  merge edilen her motor değişikliği kullanıcının fotoğraflarını doğrudan etkiler.
- **Son sürümler:** R51 yayın koruyucusu (GPS/sır/izin listesi), R51.1 tam yayın parmak
  izi, R52 kişisel LoRA'nın görsel bazında katkı kanıtı, R53 fotoğraf analiz profili +
  işlem planı (**gölge mod, karar değiştirmez**), R54 "Yeniden üret" dev kafa hatası
  düzeltmesi (bağlam kutusu fotoğraf içinde, ölçülemeyen baş asla uygulanmaz).

## 2. Gerçek kullanıcı işlerinden çıkan kanıtlar (öncelik bunlardan türetilir)

16 Aralık selfie (yakın çekim, önden, gözler kapalı, sakallı kişi), Max derinlik:
- 59 dakika sürdü, 24 tur, 90 gerçekçilik adayı; sonuç kimlik %86 (kendi fotoğraf
  seviyesine göre), **arama hedefinin altında** (`identity-sufficient: no`).
- İnce ayar 0/8 kazanım (plato), FLUX 2/4 kabul ama kazanç çok küçük (+0,004 kosinüs),
  NVIDIA jürisi `SPLIT_VOTE` ile çekimser. → **Uzun işlerin büyük kısmı kazanç getirmiyor.**
- Doğallık 78,6: ışık 65/100, doku 69/100. Her iki işte `tone-shift: redder`; ten tonu
  düzeltmesi kimliği bozduğu için reddedildi. → **Ten tonu/ışık uyumu çözülmemiş.**
- Göz kapalı fotoğrafta göz açıklığı korunmuş (iyi), ama göz ölçerleri "kapalı" yüzünden
  hiç çalışmamış.
- "Kişiyi baştan çiz → Yeniden üret" yakın çekimde 2,31× büyük baş üretti (R54'te
  güvenlik düzeltmesi yapıldı, **GPU'da doğrulanmadı**). Tanı raporu bu fotoğraf için
  baştan çizimi önermişti → öneri kuralı yanlış yönlendiriyor.
- Kişisel LoRA `trial` modda, `independently_validated: false`.

## 3. Değişmez kurallar (hiçbir gerekçeyle esnetilmez)

**Gizlilik ve güvenlik**
- Kişisel fotoğrafları, referansları, embedding'leri, LoRA ağırlıklarını depoya ekleme;
  yalnız kullanıcının izinli yerel deposunda tut. GPS/EXIF yayımlanmasın
  (`tools/publish_guard.py` CI'da zorunlu, gevşetme).
- Kullanıcının açık, işe özel onayı olmadan hiçbir kişisel fotoğrafı veya biyometrik
  veriyi üçüncü taraf servise (NVIDIA, OpenAI, Gemini vb.) gönderme. Harici jüri
  isteğe bağlıdır, asla zorunlu olmaz. Ücretsiz uç noktaların sınırsız olduğunu varsayma.
- API anahtarları, token'lar asla kaynakta, logda, tanı raporunda yer almaz.
- Kamera veya canlı kamera akışı ekleme. Değişiklikler yalnız seçilen yüz kırpımı/maske
  içinde kalır; maske dışı pikseller birebir korunur.
- Sentetik medya dedektörlerini atlatmaya yönelik hiçbir hedef, metrik veya
  optimizasyon geliştirme. Hedef fotogerçekçi kalite ve kimlik sadakatidir.

**Dürüstlük**
- Ölçülmeyen şey iyi sayılmaz (`unmeasured ≠ good`). Ölçülemeyen alanı açıkça "ölçülmedi"
  diye raporla. Ölçülmemiş yüzeyi tarama verisi gibi sunma.
- ArcFace kosinüsü yüzde benzerlik, gerçekçilik puanı veya biyometrik kanıt değildir.
  Yüksek kimlikli ama geometrisi bozuk adayı otomatik seçme.
- Gerçek GPU ölçümü olmadan performans/kalite kazancı iddia etme. Sahte motor testini
  gerçek GPU testi gibi sunma. Test sayısını şişirmek için anlamsız test yazma.
- LoRA'nın kullanıldığını yalnız loglara bakarak varsayma; görsel bazında kanıtla (R52).
- Web sitesinin yayınlanması motorun veya iOS uygulamasının güncellendiği anlamına gelmez;
  her katmanı ayrı raporla.
- Yapılmayan işi yapılmış gibi sunma. Her iddianın yanında kanıtı (test, CI koşusu,
  canlı ölçüm, kullanıcı GPU raporu) olsun.

**Maliyet ve geri dönüşsüz işlemler**
- Ücretli servis, abonelik, ücretli model API'si veya Firebase Blaze planı başlatma;
  ücretsiz kotaları aşma.
- Kullanıcının bilgisayarına izinsiz yeni model, sürücü veya büyük bağımlılık indirme.
- Onay almadan: referans fotoğraflarını/kullanıcı verilerini silme, Git geçmişini
  yeniden yazma, Firebase Hosting sürümlerini silme, depo görünürlüğünü değiştirme.
  Onay sorusunu ayrı bir paragrafta, eylemi ve hedefi açıkça adlandırarak sor.

**Motor değişiklikleri (otomatik güncelleme nedeniyle)**
- Kullanıcının fotoğraflarındaki kararları değiştiren her yeni motor mantığı önce
  **gölge modda** (yalnız rapor başlığı) çıkar. Gerçek GPU işlerinden kanıt toplanmadan
  ve kullanıcı A/B sonucunu görmeden karar moduna alınmaz.
- Kişisel LoRA, eğitimde kullanılmamış bağımsız doğrulama fotoğraflarıyla GPU A/B'den
  geçmeden ve kullanıcı onaylamadan varsayılan olmaz.
- Kaliteyi düşürebilecek hızlandırmaları ölçmeden açma. Her yeni aşamanın zaman/VRAM
  bütçesi ve sonsuz döngü koruması olsun; hata işi bozmasın, güvenli geri dönüşe düşsün.
- Model ağırlığı ve lisansı doğrulanmadan dağıtıma dahil edilmez (`RETAKE_MODEL_REGISTRY.md`).

## 4. Her paket için iş akışı (zorunlu)

1. Denetle: ilgili kodu, testleri, son tanı raporlarını oku; kök nedeni kanıtla yaz.
2. Uygula: en küçük doğru değişiklik; çalışan özelliği bozma.
3. Test: anlamlı birim/entegrasyon testleri; gerçek rapor değerleriyle senaryo testi;
   `npm test` ve `python3 -m pytest -q` tamamen yeşil; `python3 tools/publish_guard.py`.
4. Sürüm: motor davranışı değiştiyse `QUALITY_PIPELINE_REVISION` (motor) ve
   `EXPECTED_QUALITY_REVISION` (`src/diagnostics.js`) birlikte artar; kabuk değiştiyse
   `sw.js` `SHELL_CACHE` artar. Eski sürüm sabitleri testlerde regex'e gevşetilir.
5. `claude/<konu>` dalı → PR (REST API ile) → CI yeşil → squash merge.
6. "Retake verified hosting" koşusunu izle; başarısızsa nedenini bul (kota 429 ise
   `node tools/firebase_hosting_storage.cjs prune --keep 2` kullanıcı onayıyla).
7. Canlıyı bağımsız doğrula: `sw.js` sürümü, `retake-release.json` parmak izi,
   `python3 tools/verify_live_hosting.py` → `verified: true`; yayınlanmaması gereken
   dosyalar 404.
8. Belgeleri güncelle (PROGRESS, RELEASE_STATUS ve ilgili belgeler). Yalnız belge
   değişen PR'larda CI çalışmaz; bunu raporda belirt.

## 5. Öncelikli geliştirme paketleri

### P0 — Doğrulama ve güvenlik
1. **R54 GPU doğrulaması:** Kullanıcıdan aynı selfie'de "Yeniden üret" tanı raporu iste;
   `browser-redraw-scales` değerlerini yorumla. Başlar hâlâ büyükse sorun model
   tarafındadır: bağlam oranı, istem, çıktı en-boy oranı (FLUX çıktısının farklı
   oranda geri dönüp gerilmesi) ayrı ayrı ölçülerek çöz. Motor tarafında da baş ölçeği
   kapısı ekle (eski site sürümleri için ikinci savunma hattı).
2. **Baştan çizim öneri kuralı:** `recommendNextStep` yakın çekim, önden ve büyük yüzde
   baştan çizimi önermemeli. R53 profilinden yüz/fotoğraf oranı ve poz kullan; kuralı
   gerçek rapor örnekleriyle test et.
3. **Git geçmişindeki GPS** ve **kişisel fotoğrafların özel kasaya taşınması**
   (`RETAKE_SECURITY_AUDIT.md` §3–§4): planı hazırla, kullanıcı onayı olmadan uygulama.
4. **İmzalı otomatik güncelleme** (P1-SEC-3): PC'ye kurulan commit'in yeşil CI'dan ve
   bu depodan geldiğini kriptografik olarak doğrula; geri alma yolunu gerçek PC'de test
   ettir.
5. **Hosting kotası:** Kotanın tekrar dolmaması için sürüm saklama politikasını
   (ücretsiz) kalıcı hale getir veya deploy iş akışında güvenli uyarı ekle.

### P1 — Kalite, hız, akıllı karar
6. **Gölge mod kalibrasyonu → adaptif plan (P1-5):** R53'ün `X-Retake-Photo-Profile`
   ve `X-Retake-Plan` başlıklarını gerçek işlerin kazanan sonucu ve süresiyle eşleştir.
   Önce rapor: "plan şunu önerdi, gerçekte şu kazandı, şu kadar süre boşa gitti".
   Yeterli örnekten sonra (eşikler belgelenmiş) bütçe/rota kararlarını bayrakla aç.
7. **Boşa harcanan süre:** Max işte 59 dakikanın çoğu kazanç getirmedi. Erken durdurma,
   aşama bazlı kazanç beklentisi, plato tespiti; hedef "aynı kalite daha kısa süre".
   Kazancı ancak gerçek GPU zaman ölçümüyle iddia et.
8. **Ten tonu ve ışık uyumu:** `tone-shift: redder` her işte tekrarlıyor ve düzeltme
   kimliği bozduğu için reddediliyor. Kimliği korurken yalnız renk/ışık kanalında
   çalışan bir uyum (ör. yüz çevresi tenine göre Lab uzayında, maske içi, düşük
   frekans) tasarla. Önce gölge ölçüm, sonra A/B.
9. **Sonuç tarafı çok boyutlu kalite tablosu:** kimlik, geometri/kafa ölçeği,
   poz/ifade korunumu, göz, ağız/diş, sakal/çene/boyun dokusu, ten tonu, ışık yönü,
   kenar, gren, maske dışı eşitlik; her biri `measured`/`unmeasured` ile. Seçimde
   "kimlik yüksek ama geometri bozuk" adayı ele.
10. **Kendi kendini düzelten kalite motoru:** yalnız kötü bölgeyi yeniden işle, önce/sonra
    ölç, iyileşmediyse geri al; döngü sayısı, süre ve VRAM sınırlı.
11. **Kişisel LoRA doğrulaması:** bağımsız doğrulama seti protokolü
    (`docs/PERSONAL_LORA_VALIDATION.md`), açık/kapalı A/B, uyarlanabilir ağırlık,
    aşırı öğrenme tespiti, sürümleme, güvenli geri dönüş. Sonuçları kullanıcıya göster,
    etkinleştirmeyi kullanıcı onaylasın.
12. **Poza göre referans seçimi (P1-6):** 25 referanstan hedef pozuna/ışığına en yakın
    olanları ağırlıklandır; referans çeşitliliği puanı.
13. **GPU/VRAM paneli (P1-8):** iş sırasında VRAM, aşama süreleri, darboğaz; tanı raporuna.
14. **NVIDIA jürisi:** `SPLIT_VOTE` sık; jüri yalnız yerel kapılar emin olamadığında
    çağrılsın, kota bilinçli olsun, onay her işte açık olsun.

### P2 — Kullanıcı deneyimi ve yapı
15. **Pro Studio arayüzü:** adayları yan yana karşılaştırma, bölge bazlı önce/sonra,
    "neden bu aday seçildi" açıklaması, ETA'lı ilerleme, iş duraklatma/devam.
16. **İş durum makinesi:** adım bazlı kurtarma, yeniden deneme, kısıtlı süreli yerel
    saklama (kişisel veri yalnız izinli yerel depoda).
17. **Kod yapısı:** `app.js` (~3.900) ve `facefusion_local_server.py` (~5.300) satır.
    Davranışı değiştirmeden, testlerle korunarak modüllere ayır (önce en çok değişen
    bölümler: yeniden çizim zinciri, sonuç teslimi, tanı raporu).
18. **Açık PR #153:** kalan değerli parçaları kontrol et, eski kodu merge etme;
    kapatma kararını kullanıcıya bırak.

### iOS
19. `ios/` projesi: gerçek inference yok. Lisansı ve ağırlığı doğrulanmış bir model
    olmadan sahte yüz değiştirme sonucu gösterme. Xcode derlemesi, simülatör ve gerçek
    cihaz sonuçlarını ayrı ayrı raporla; Mac erişimi yoksa bunu açıkça söyle.

## 6. Kullanıcıdan istenecek kanıtlar

- Her motor değişikliğinden sonra: aynı test fotoğraflarında (yakın çekim selfie, küçük/
  dönük yüz, sakallı, gözlüklü, kötü ışık) tanı raporu. Raporlar fotoğraf içermez;
  fotoğrafları depoya ekleme.
- Bağlı motorun sürümü raporda `…-r5x` olarak görünmeden motor değişikliğini "kullanıcıda
  çalışıyor" sayma.

## 7. Sürüm sonu raporu (her paket ve oturum sonunda)

Kısa ve dürüst, Türkçe:
- Sürümler, PR'lar (tam bağlantı), merge commit'leri, CI sonuçları.
- Canlı durum: bağımsız doğrulama çıktısı (sürüm, parmak izi, 404 kontrolleri).
- Motor: PC'ye kuruldu mu (raporla kanıt), GPU'da doğrulandı mı.
- iOS: Xcode / simülatör / cihaz ayrı ayrı.
- Kalite/performans: yalnız ölçülmüş önce/sonra değerleri; ölçülmeyenler "ölçülmedi".
- Doğrulanmış ve doğrulanmamış işler ayrı listede; kalan boşluklar ve onay bekleyen kararlar.

Sırayla çalış, P0'ı bitirmeden P1'in karar moduna geçme. Belirsizlikte güvenli tarafı
seç ve nedenini yaz. Kullanıcı onayı gerektiren işlemler dışında beklemeden devam et.
