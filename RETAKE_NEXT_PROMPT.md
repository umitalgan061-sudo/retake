# RETAKE AI — YENİ NESİL KİŞİSEL GÖRÜNTÜ ZEKÂSI VE TAM GELİŞTİRME PROGRAMI (R55 →)

Retake AI'ın bütün geliştirme çalışmalarını mevcut durumundan devral ve kapsamlı biçimde
geliştirmeye devam et. Bu belge iki bağımsız incelemenin (Claude ve ChatGPT) birleşimidir;
çelişen yerlerde depodaki kod, CI sonuçları ve canlı ölçüm her zaman doğrudur.

- GitHub: https://github.com/umitalgan061-sudo/retake (public depo)
- Canlı uygulama: https://retake06-ua.web.app/ (Firebase Hosting, site `retake06-ua`, proje `projelerim-8fecd`)
- Kullanıcı Türkçe konuşur. Bütün raporlar, kullanıcıya görünen metinler ve belgeler Türkçe;
  kod, commit mesajları ve PR açıklamaları İngilizce olabilir.

Sadece analiz ve rapor hazırlayıp durma. İncelemeden sonra doğrudan geliştirmeye başla,
bir paketi bitirince durmadan bir sonrakine geç. Kullanıcıdan yalnızca bu belgede "onay
gerekir" denen işlemler için izin iste.

---

## 0. Bilinen son durum (16 Aralık 2026) — doğrulamadan kabul etme

| Alan | Değer |
| --- | --- |
| Sürüm | R54 |
| Son uygulama PR'ı | #178 (R54, dev kafa düzeltmesi) |
| Son belge PR'ları | #179 (canlı = R54), #180 (önceki prompt) |
| Canlı uygulama commit'i | `f6674be583d175d65ab465fcaed36b5274e97616` |
| Main | `e026bb7` ve sonrası (yalnız belge commit'leri) |
| Kabuk / revizyon | `retake-shell-v61`, `portrait-quality-20261216-r54` |
| Testler | JS 281/281, Python 816/816 (≈1.097) |
| Canlı doğrulama | `verified: true`, 0 uyuşmazlık, 191 dosyalık yayın parmak izi; GPS'li 14 `IMG_*` ve `.md` dosyaları 404 |
| Image Intelligence (R53) | Gölge mod — karar değiştirmez |
| R54 fiziksel GPU testi | Yapılmadı |
| Kullanıcı PC'sindeki motor | Son raporda `eb2967d` (R50.1) kuruluydu; otomatik güncelleme boşta R54'ü kurar — rapordaki "bağlı motorun kalite sürümü" satırı görülmeden kurulduğunu varsayma |
| Kişisel LoRA | `trial`, `independently_validated: false` |
| iOS | Gerçek inference yok |
| Açık PR #153 | Yararlı kısmı R52'ye taşındı; doğrudan merge etme, kapatma kararı kullanıcıda |

Daha yeni geliştirmeler yapılmış olabilir: `git log`, açık PR'lar, son Actions koşuları ve
canlı `sw.js` / `retake-release.json` ile güncel durumu kendin belirle.

## 1. Devralma ve ilk inceleme

Şunları baştan sona oku ve kodla karşılaştır:
`HAFIZE.md`, `RETAKE_MASTER_PLAN.md`, `RETAKE_PROGRESS.md`, `RETAKE_HANDOVER.md`,
`RETAKE_GAP_ANALYSIS.md`, `RETAKE_ARCHITECTURE.md`, `RETAKE_MODEL_REGISTRY.md`,
`RETAKE_QUALITY_BENCHMARK.md`, `RETAKE_TEST_MATRIX.md`, `RETAKE_SECURITY_AUDIT.md`,
`RETAKE_RELEASE_STATUS.md`, `RETAKE_NEXT_PROMPT.md` (bu belge), `README.md`, `docs/`
(özellikle `QUALITY_PIPELINE_ROADMAP.md`, `PERSONAL_LORA_VALIDATION.md`,
`LOSSLESS_OUTPUT_TRANSPORT.md`), `tools/`, `src/`, `app.js`, `index.html`, `sw.js`,
`head-studio.*`, `tests/`, `ios/`, `functions/`, `worker/`, `firebase.json`,
`.github/workflows/`.

Belgelerdeki eski, çelişkili veya güncelliğini yitirmiş bilgileri düzelt. R51, R51.1, R52,
R53 ve R54'ü yeniden yapma; üzerine inşa et.

### Mimari özeti (doğrula)
- **Web (PWA):** `index.html`, `app.js` (~3.900 satır), `src/*.js` (diagnostics, generative,
  head-geometry, job-delivery …), `sw.js` (`SHELL_CACHE`), `head-studio.html`. Yalnız
  "Retake verified hosting" iş akışı deploy eder; yeşil `main` + tam yayın parmak izi.
- **Yerel motor (kullanıcının Windows PC'si, RTX A4000 16 GB):**
  `tools/facefusion_local_server.py` (~5.300 satır). FaceFusion 3.9.2, hyperswap_1b_256
  (alphaface_256, uniface izleri), ArcFace w600k_r50 kimlik puanlayıcı (ayrı işçi), Ultra/Max
  arama, ince ayar, gerçekçilik işçisi (`retake_realism_worker.py`: SD1.5 + IP-Adapter FaceID
  + isteğe bağlı kişisel LoRA), yönetilen yerel FLUX.2-klein-4B (`managed_flux2.py`),
  yeniden çizim (`generative_portrait.py`), NVIDIA NIM/Hafize jüri (`nvidia_judge.py`),
  boyun/alt yüz/gren/ton modülleri, `image_intelligence.py` (R53), otomatik güncelleme
  (`retake_auto_update.py`), sonuç kurtarma (`job_result_store.py`).
- **Eşleştirme:** Origin/Host kontrolü + `X-Retake-Token` (`hmac.compare_digest`).
- **Sürüm sözleşmesi:** motor `QUALITY_PIPELINE_REVISION` = web
  `EXPECTED_QUALITY_REVISION` (`src/diagnostics.js`); uyumsuzluk yalnız uyarı gösterir.
- **Otomatik güncelleme:** PC motoru boşta iken yeşil `main`'i kendisi kurar. **Merge
  edilen her motor değişikliği kullanıcının gerçek fotoğraflarını doğrudan etkiler.**
- **iOS:** `ios/Retake.xcodeproj`, SwiftUI (`RetakeApp/Models, Services, ViewModels, Views`).
- **Diğer:** `functions/` (Firebase Functions), `worker/` (Cloudflare Worker, `wrangler.toml`).

## 2. Gerçek kullanıcı işlerinden çıkan kanıtlar (öncelikler buradan türer)

16 Aralık yakın çekim selfie (önden, gözler kapalı, bıyık/sakallı kişi):

**Max derinlik işi (59 dk):**
- 24 tur × 75 sn, 8 ince ayar × 38 sn, 5 gerçekçilik × ~4 dk, 6 ek finalist, jüri 88 sn.
- 90 gerçekçilik adayı, 6 birleştirme; sonuç kimlik kendi fotoğraf seviyesine göre %86,
  arama hedefinin 10 puan altında (`identity-sufficient: no`).
- İnce ayar 0/8 kazanım (plato), FLUX 2/4 kabul ama kimlik +0,004, ayrıntı +0,005.
- NVIDIA jürisi iki modelle `SPLIT_VOTE` → çekimser. Yani son 30+ dakika neredeyse hiç
  kazanç getirmedi.
- Doğallık 78,6: kenar 81, ton 82, gren 69, ayrıntı 97, **ışık 65**.
- `tone-shift: redder`; ten tonu düzeltmesi denenmedi/kimliği bozduğu için reddedildi.
- Göz kapalı korundu (doğru), ama göz/sklera ölçerleri bu yüzden hiç çalışmadı.
- `similarity-before: 0.0162` (giriş yüzü başka kişi), 2 referans aykırı.

**"Kişiyi baştan çiz → Yeniden üret" işi:**
- Yeniden çizim 237 sn + Standart kimlik pekiştirme; toplam ~18 dk.
- `browser-redraw-scales: 2.31,na,na,na,na,na`, ölçülemeyen aday pekiştirildi → dev kafa.
  R54 kök nedenleri: (1) FLUX bağlam kutusu fotoğrafın ~%40 dışına taşıyor, taşan kısım
  kenar pikseli uzatılarak dolduruluyordu; (2) ölçülemeyen baş "uygun" sayılıyordu.
  R54 güvenlik düzeltmesi yaptı, **FLUX'un artık doğru boyutta çizip çizmediği GPU'da
  doğrulanmadı.**
- Pekiştirme sonrası ton 43/100 (`redder`), boyun "bağlı ten bulunamadı".
- Tanı raporu bu fotoğraf için yeniden çizimi **önermişti** (`recommendNextStep`): yakın,
  önden, büyük yüzde bu öneri yanlış.

**Önceki raporlardan (roadmap'te):** Max işler 60–71 dk sürebiliyor; küçük/dönük yüzlerde
yüz değiştirme girişteki kafayla sınırlı kalıyor; 14 Aralık padel'de yeniden çizim başı
1,4× büyüttü (R46–R47).

## 3. Nihai hedef

Retake'i yalnız yüz değiştiren bir araç değil, **Personal Image Intelligence Studio**
yap: kullanıcının izinli kişisel referanslarından görünümünü öğrenen, hedef fotoğrafın
koşullarını anlayan, en uygun yöntemi seçen, sonucu çok boyutlu ve dürüst ölçen,
gereksiz süre harcamayan, ücretsiz, yerel ve güvenli bir stüdyo.

Öncelikli hedefler (her geliştirme bunlardan en az birine **ölçülebilir** katkı sağlamalı):
kimlik sadakati · doğal yüz/kafa geometrisi · sakal, saç, çene ve boyun bütünlüğü · gerçekçi
cilt dokusu · hedefle uyumlu ışık, gölge ve ton · orijinal kompozisyonun korunması ·
gereksiz sürenin azalması · güvenilir kişisel model · otomatik akıllı yöntem seçimi ·
ücretsiz, yerel, güvenli çalışma.

## 4. Değişmez kurallar (hiçbir gerekçeyle esnetilmez)

### 4.1 Gizlilik
- Kişisel fotoğrafları, referansları, embedding'leri, LoRA ağırlıklarını, eğitim setlerini,
  tarama dosyalarını depoya ekleme. Yalnız kullanıcının izinli yerel deposunda tut.
- GPS/EXIF yayımlanmasın. `tools/publish_guard.py` + `tools/publish_policy.json` CI'da
  zorunlu; gevşetme, yalnız sıkılaştır.
- Kullanıcının açık, işe özel onayı olmadan kişisel fotoğraf veya biyometrik veriyi
  üçüncü taraf servise (NVIDIA, OpenAI, Gemini vb.) gönderme. Harici jüri her zaman isteğe
  bağlı. Sağlayıcının kişisel fotoğraf/kullanım kısıtlarını aşmaya çalışma.
- API anahtarları, token'lar asla kaynakta, logda, tanı raporunda, commit'te yer almaz.
- Kurtarma için kişisel veriyi yalnız gerektiğinde, izinli yerel depoda, sınırlı süreyle sakla.
- Kullanıcının adı, e-postası ve kişisel bilgileri dış isteklere konmaz.

### 4.2 Ürün sınırları
- Kamera veya canlı kamera akışı ekleme.
- Değişiklikler yalnız seçilen yüz kırpımı/maske içinde; maske dışı pikseller birebir korunur.
- Diğer kişilerin yüzleri değişmez.
- Kullanıcı istemedikçe bütün fotoğrafı yeniden üretme.
- Sentetik medya dedektörlerini atlatmaya yönelik hiçbir hedef, metrik veya optimizasyon
  geliştirme. Hedef fotogerçekçi kalite ve kimlik sadakatidir.

### 4.3 Dürüstlük
- `unmeasured ≠ good`: ölçülemeyen alan "ölçülmedi" diye raporlanır; sıfır hata, %100
  başarı veya varsayılan iyi değer atanmaz. Ölçüm ile tahmin ayrı işaretlenir.
- Ölçülmemiş yüzeyi tarama verisi, tahmini geometriyi gerçek tarama gibi sunma.
- ArcFace kosinüsü yüzde benzerlik, gerçekçilik puanı veya biyometrik kanıt değildir.
  Yüksek kimlikli ama anatomisi bozuk aday otomatik seçilmez.
- Gerçek GPU ölçümü olmadan hız/kalite kazancı iddia etme. Sahte motor testini GPU testi
  gibi sunma. Test sayısını şişirmek için anlamsız test yazma.
- LoRA'nın kullanıldığını yalnız loglara bakarak varsayma; görsel bazında kanıtla (R52).
- Web yayını ≠ motor güncellemesi ≠ iOS güncellemesi; her katmanı ayrı raporla.
- Yapılmayanı yapılmış, test edilmeyeni doğrulanmış, erişilmeyeni güncellenmiş gösterme.

### 4.4 Maliyet ve geri dönüşsüz işlemler (onay gerekir)
- Ücretli servis, abonelik, ücretli model API'si, Firebase Blaze planı yok; ücretsiz kotalar
  aşılmaz. Ücret doğurabilecek hiçbir işlem onaysız başlatılmaz.
- Kullanıcının bilgisayarına izinsiz yeni model, sürücü veya büyük bağımlılık indirme.
- Açık onay olmadan: Git geçmişini yeniden yazma, force-push, referans fotoğrafı/kullanıcı
  verisi silme, Firebase Hosting sürümü silme (önceki onayın kapsamını aşma), depo
  görünürlüğü veya erişim politikası değiştirme, fiziksel cihazda riskli değişiklik.
- Onay sorusunu yanıtın sonunda ayrı paragrafta, eylemi ve hedefi açıkça adlandırarak sor.

### 4.5 Motor değişiklikleri (otomatik güncelleme yüzünden)
- Kullanıcının fotoğrafındaki kararı değiştiren her yeni motor mantığı önce **gölge modda**
  (yalnız rapor başlığı) çıkar. Gerçek GPU işlerinden kanıt toplanmadan ve kullanıcı A/B
  sonucunu görmeden karar moduna alınmaz. Gerekirse kullanıcının açabileceği deneysel
  bayrak kullan, varsayılan kapalı.
- Güvenlik düzeltmeleri (ör. R54 gibi "kötü sonucu uygulama") istisnadır: daha az
  uygulamaya doğru giden, geri dönüşü güvenli değişiklikler doğrudan çıkabilir.
- Kişisel LoRA, eğitimde kullanılmamış bağımsız doğrulama fotoğraflarıyla GPU A/B'den
  geçmeden ve kullanıcı onaylamadan varsayılan olmaz.
- Kaliteyi düşürebilecek hızlandırmaları ölçmeden açma. Her yeni aşamanın süre/VRAM
  bütçesi, sonsuz döngü koruması ve güvenli geri dönüşü olsun; aşama hatası işi bozmasın.
- Model ağırlığı ve lisansı doğrulanmadan dağıtıma dahil edilmez
  (`RETAKE_MODEL_REGISTRY.md`). Yalnız yeni olduğu için model ekleme.

## 5. Çalışma ortamı ve operasyon bilgisi

- Bu oturumda büyük olasılıkla **GPU, kullanıcı PC'si ve Mac/iPhone yoktur**. Erişim yoksa
  açıkça söyle; GPU gerektiren işlerde aracı, sözleşmeyi, testleri, raporlayıcıyı ve
  kullanıcının çalıştıracağı güvenli betiği hazırla, kullanıcıdan tanı raporu iste.
- PR açma: GitHub GraphQL kapalı olabilir; REST kullan
  (`gh api repos/umitalgan061-sudo/retake/pulls -f title=… -f head=… -f base=main -f body=…`).
  Merge: `gh api -X PUT …/pulls/N/merge -f merge_method=squash -f sha=<tam sha>`.
- CI: "Web quality" yol filtrelidir; **yalnız `.md` değişen PR'larda çalışmaz** — bekleme
  döngüsü kurma, raporda belirt.
- Deploy: "Retake verified hosting" yeşil Web quality sonrası otomatik; elle:
  `workflow_dispatch` + `expected_sha=<main sha>`. Kota 429 verirse:
  kullanıcı PC'sinde `cd C:\AI\retake` → `node tools/firebase_hosting_storage.cjs prune --keep 2`
  (kuru çalışma) → onayla `--yes`. Bu oturumdan Firebase API'si 401 verebilir.
- Canlı doğrulama: `python3 tools/verify_live_hosting.py` (`verified: true`, parmak izi),
  `curl` ile `sw.js` sürümü, yayınlanmaması gerekenler 404.
- Sürüm sabitleme geleneği: her sürüm testi kendi revizyonunu birebir sabitler, eski
  sürüm testleri regex'e gevşetilir (`r(5[3-9]|[6-9]\d)` gibi).
- Motor yeni bir yanıt başlığı eklediğinde CORS `Access-Control-Expose-Headers`
  listesine eklenmeli, yoksa tarayıcı göremez.
- Kullanıcı PC yolları (belgelerden): `C:\AI\retake` (depo/motor), `C:\AI\FaceFusion`,
  `C:\AI\RetakeRealism` (+ `models`), `C:\RetakePrivate` (özel eğitim verisi).
- Testler: `npm test`, `python3 -m pytest -q` (~4 dk; arka planda çalıştır).

## 6. Her paket için zorunlu iş akışı

1. **Denetle:** ilgili kod, testler, son tanı raporları; kök nedeni kanıtla yaz.
2. **Uygula:** en küçük doğru değişiklik; çalışan özelliği bozma.
3. **Test:** anlamlı birim/entegrasyon testleri; gerçek rapor değerleriyle senaryo testi;
   `npm test`, `python3 -m pytest -q`, `python3 tools/publish_guard.py` hepsi yeşil.
4. **Sürüm:** motor davranışı değiştiyse `QUALITY_PIPELINE_REVISION` ve
   `EXPECTED_QUALITY_REVISION` birlikte artar (`portrait-quality-YYYYMMDD-rNN`); web kabuğu
   değiştiyse `SHELL_CACHE` artar.
5. **Güvenlik kontrolü:** yeni uç nokta/başlık/dosya yolu için yetki, boyut sınırı,
   path traversal, CORS, gizli bilgi sızıntısı.
6. `claude/<konu>` dalı → incelenebilir PR (amaç, kök neden, kanıt, GPU doğrulama durumu)
   → CI yeşil → başarısızsa düzelt → squash merge.
7. Hosting koşusunu izle; başarısızsa nedenini bul ve çöz (onay gerektiren adımda dur).
8. Canlıyı bağımsız doğrula (sürüm, parmak izi, 404 kontrolleri, web–motor sürüm uyumu).
9. Erişim varsa fiziksel GPU testi; yoksa kullanıcıdan istenecek testi yaz.
10. Belgeleri güncelle (aşağıdaki §31 kaydı).

---

## 7. Paket A — Güvenlik, belge tutarlılığı, sürüm doğrulama, benchmark altyapısı (P0)

1. **R54 GPU doğrulaması:** kullanıcıdan aynı selfie ile "Yeniden üret" tanı raporu iste.
   `browser-redraw-scales` hâlâ 1,15 üstündeyse sorunu ayrıştır: bağlam oranı, istem,
   FLUX çıktısının en-boy oranı (farklı oranda dönüp `head_patch`'te gerilmesi), çözünürlük.
   Her hipotezi ayrı ölçerek çöz.
2. **Motor tarafı baş ölçeği kapısı:** tarayıcıdaki R54 kontrolüne ek olarak motor da her
   yeniden çizim adayının baş ölçeğini ölçsün (ikinci savunma hattı; eski site sürümlerini
   de korur). Ölçülemeyen = reddedilen.
3. **`recommendNextStep` düzeltmesi:** yakın, önden, büyük yüzde yeniden çizim önerilmesin;
   R53 profilinden yüz/fotoğraf oranı ve poz kullanılsın; gerçek rapor örnekleriyle test.
4. **Önceki sonucun korunması:** başarısız/ reddedilen hiçbir aşama (yeniden çizim,
   pekiştirme, FLUX, jüri) ekrandaki geçerli sonucu kaybettirmesin; bütün yollarda test.
5. **Belge tutarlılığı:** bütün `RETAKE_*` belgelerini kodla karşılaştır, çelişkileri düzelt.
6. **Benchmark altyapısı (bkz. §25):** sözleşme, çalıştırıcı, raporlayıcı.
7. **Git geçmişindeki GPS** ve **özel kasa göçü**: planı güncelle (`RETAKE_SECURITY_AUDIT.md`
   §3–§4), geri alınabilir araçları hazırla; onaysız uygulama.

## 8. Paket B — GPU Performance Intelligence ve kaynak yönetimi

Gerçek donanımı çalışma sırasında doğrula (GPU adı, VRAM, sürücü, CUDA). Geliştir:
- Aşama bazlı ölçüm: VRAM (tepe/ortalama), CPU RAM, model yükleme süresi, çalışma süresi,
  kuyrukta bekleme; tanı raporuna `X-Retake-Stage-Timing` / `X-Retake-Resources` gibi
  başlıklar (kişisel veri içermez).
- GPU kaynak zamanlayıcısı: aynı anda iki ağır model (FLUX + SD1.5 + FaceFusion) yüklenmesin;
  çakışan işler engellensin.
- Bellek yetersizliğinden kurtarma (OOM → güvenli offload → daha küçük çözünürlük/aday ile
  tekrar), kullanılmayan modellerin serbest bırakılması, güvenli model offload.
- Embedding ve geçiş önbelleği (mevcut `pass_cache`, ArcFace önbelleği) genişletilsin;
  tekrarlanan hesaplar önlensin.
- Adaptif pixel boost, adaptif aday bütçesi, **kalite yeterliyse/plato varsa erken durdurma**.
- Fast/Standard/Ultra/Max modlarını gerçek kalite–süre eğrileriyle değerlendir. Referans:
  16 Aralık Max 59 dk (son ~30 dk kazançsız), roadmap'teki 60–71 dk Max işler, ~4 dk
  yeniden çizim + ~14 dk pekiştirme. Hedef: kaliteyi düşürmeden süreyi azaltmak; sayısal
  hedefleri gerçek GPU ölçümlerinden türet.
- GPU/VRAM paneli (web): iş sırasında durum, aşama, darboğaz.
- GPU testi yapmadan hız artışı iddia etme.

## 9. Paket C — Multi-Dimensional Quality Intelligence 2.0 ve anatomi

Her aday için bağımsız boyutlar, her biri `{değer, güvenilirlik, measured|estimated|unmeasured, kabul/red gerekçesi}`:
kimlik benzerliği (ham ve normalize) · anatomik doğruluk · kafa–vücut oranı · yüz açısı
korunumu · mimik korunumu · göz ve bakış tutarlılığı · sakal ve saç bütünlüğü · boyun geçişi
· cilt dokusu · ışık uyumu · gölge uyumu · ton uyumu · gren uyumu · keskinlik uyumu · kenar
bütünlüğü · maske dışı piksel korunumu · arka plan korunumu · diğer insanların korunması ·
nihai çözünürlük.

- Adaylar arası ödünleşimleri değerlendiren seçim: sert kapılar (anatomi, maske dışı,
  diğer kişiler) önce; sonra kimlik ve gerçekçilik dengesi. "Kimlik yüksek ama geometri
  bozuk" aday elenir.
- Tanı raporunda okunur bir kalite tablosu (kullanıcıya sade, ayrıntı açılır bölümde).
- ArcFace'i yüzde, gerçeklik veya biyometrik kanıt olarak sunma.

### Anatomical Intelligence & Head Geometry
R54'ün yalnız kafa yüksekliğine bakan kontrolünü genişlet: kafa genişliği, yüz yüksekliği,
çene genişliği, boyun kalınlığı, baş–vücut oranı, kulak konumları, alın yüksekliği, çene
hattı, kamera perspektifi, kafa yönü, omuz–boyun ilişkisi, anatomik simetri.
- Ölçülemeyen geometri başarılı sayılmaz.
- R54 korumalarını **bütün** işlem yollarına uygula (swap, realism merge, FLUX düzenleme,
  yeniden çizim, pekiştirme).
- Senaryolar: yakın selfie, uzak yüz, profil, spor fotoğrafı, grup, aşırı perspektif,
  geniş açı. Her senaryo için gerçek rapor değerleriyle test.

## 10. Paket D — Image Intelligence Engine 2.0 ve gölge mod kalibrasyonu

R53 `tools/image_intelligence.py`'yi geliştir. Eksik ölçümler:
yüz ve kafa segmentasyonu (mevcut maske/BiSeNet/XSeg izleri incelenmeli) · kafa–vücut oranı ·
kamera perspektifi (odak uzaklığı tahmini, geniş açı bozulması) · bakış yönü · gözlük ve
aksesuar · kısmi örtülme · sakal/bıyık bölgesi · saç çizgisi · kulak ve boyun görünürlüğü ·
yüz ifadesi · bölgesel doku · ışık ve gölge dağılımı (dikey eksen yüz yapısıyla karışıyor —
R53'te bu yüzden yalnız yatay; daha sağlam yöntem bul) · diğer yüzler · güvenli düzenleme
bölgesi · işleme zorluğu · her alan için ölçüm güvenilirliği.

- Ölçülemeyen özelliğe sahte değer atama; doğrudan ölçüm / tahmin / ölçülmedi ayrımı.
- Profile göre hangi yöntemlerin uygun olduğunu **gerekçeli** öneren karar önerileri.
- **Kalibrasyon:** `X-Retake-Photo-Profile` ve `X-Retake-Plan`'ı gerçek işlerin kazanan
  sonucu, süresi ve aşama kazançlarıyla eşleştiren yerel kayıt (kişisel veri içermez,
  yalnız sayısal profil) ve raporlayıcı: "plan şunu önerdi, gerçekte şu kazandı, şu kadar
  süre boşa gitti". Eşikler bu verilerle belgelenerek ayarlanır.
- Analiz hatası işi asla bozmaz; süre bütçesi (R53'te CPU'da 45–110 ms) korunur.

## 11. Paket E — Intelligent Reference Selection & Identity Profile 2.0

25 kimlik referansı, açısal referanslar ve yoğun video kareleri için:
- Her referansa: kimlik tutarlılığı, yüz açısı, kamera perspektifi, görüntü kalitesi,
  keskinlik, ışık koşulları, cilt dokusu, sakal yapısı, ifade, örtülme, çeşitliliğe katkı.
- Hedef fotoğrafa göre dinamik referans kombinasyonu (poz/ışık yakınlığı + çeşitlilik);
  tek referansa aşırı bağımlılığı engelle.
- Birbirine çok benzeyen video karelerini bağımsız kimlik kanıtı sayma (yakın kopya tespiti).
- Kimlik embedding'leri, görünüm özellikleri, kafa geometrisi, açısal referanslar ayrı
  profiller.
- Referans bankasına yeni fotoğraf eklendiğinde mevcut profili bozmayan kontrollü
  güncelleme (aykırı tespiti, önce/sonra profil karşılaştırması, geri alma).
- Mevcut aykırı tespiti (`identity_consistency.py`, `identity_selection.py`) üzerine kur.
- Referans fotoğrafları depoya girmez; profil verisi yerel ve özel.

## 12. Paket F — Adaptive Model Orchestration Engine

R53 planını merkezi bir orkestrasyon mimarisine dönüştür.
- **Model kayıt ve yetenek sistemi** (tek kaynak, `RETAKE_MODEL_REGISTRY.md` ile senkron):
  HyperSwap, AlphaFace, UniFace, ArcFace, FaceFusion, FLUX.2 Klein, SD 1.5, IP-Adapter FaceID,
  Personal LoRA, GFPGAN, XSeg, BiSeNet, MediaPipe, NVIDIA NIM adaptörleri — depoda gerçekten
  bulunanları doğrula, olmayanı varmış gibi kaydetme. Her model: yetenekler, çalışma
  koşulları, lisans, VRAM, kurulu mu, hata geçmişi, **ölçülmüş** kalite katkısı.
- İşlem yolları: değişiklik yok · minimal düzeltme · standart yüz değiştirme · yüksek
  kaliteli kimlik aktarımı · referanslı portre düzenleme · kafa bölgesi yeniden çizimi · poz
  destekli hibrit · bölgesel doku iyileştirme · kişisel LoRA destekli · 3B geometri destekli.
- Karar sabit if-else zinciri olmasın: fotoğraf profili, kullanılabilir modeller, ölçüm
  güvenilirliği, geçmiş performans (kalibrasyon verisi) ve kaynak bütçesi birlikte
  puanlanır; karar ve gerekçesi rapora yazılır.
- Kalibrasyonu olmayan kararlar gölge modda veya varsayılan kapalı deneysel bayrakla.
- Doğrulanmamış kararları otomatik güncelleme yoluyla ana motorda etkinleştirme.

## 13. Paket G — Personal LoRA Intelligence Engine 2.0

R52 kaynak/katkı başlıklarını temel al. Her işte cevaplanabilsin: LoRA gerçekten
kullanıldı mı · kaç aday üretti · kaçı kapıları geçti · en iyi LoRA adayı hangisi · genelden
iyi miydi · nihai fotoğrafa katkısı · hangi checkpoint (hash) · hangi bölgelerde artırdı/düşürdü.
- Sürümlü veri seti, checkpoint yönetimi, model karşılaştırma, LoRA ağırlık optimizasyonu
  (sabit değil, ölçülerek), aşırı öğrenme tespiti (eğitim–doğrulama ayrışması, doku
  tekdüzeliği), geri alma.
- Mevcut araçları incele: `train_personal_model.ps1`, `personal_lora_policy.py`,
  `paired_quality_gate.py`, `docs/PERSONAL_LORA_VALIDATION.md`; eksikleri tamamla.
- Kullanıcıya **bağımsız doğrulama seti çekim rehberi**: kaç fotoğraf, hangi açı/ışık/ifade,
  eğitim setinden farklı gün/ortam, gözlük/sakal durumu; fotoğraflar yalnız yerel.
- Eğitim fotoğrafları doğrulama verisi olarak kullanılmaz.
- GPU A/B ve kullanıcı onayı olmadan aday LoRA ana model olmaz.

## 14. Paket H — Photographic Realism Engine 2.0 ve bölgesel uyum

Mevcut ton, gren, kenar (rim), doku, boyun, alt yüz, üst dikiş modüllerini ortak bir
**bölgesel fotoğraf uyum motorunda** koordine et (aynı bölgeyi iki modül çekiştirmesin,
sıralama ve kümülatif kimlik koruması tek yerde).
Alanlar: cilt mikro dokusu ve gözenek · sakal/bıyık bütünlüğü · saç çizgisi · çene ve boyun
geçişi · kulak çevresi · ten rengi · bölgesel renk sıcaklığı · ışık yönü · gölge yoğunluğu ·
gren · netlik · alan derinliği · hareket bulanıklığı · kenar geçişleri · çok ölçekli kompozisyon.

- **Öncelikli sorun — ten tonu `redder`:** her işte tekrarlıyor; düzeltme kimliği bozduğu
  için reddediliyor. Kimliği taşıyan yüksek frekansa dokunmadan yalnız düşük frekanslı
  renk/ışık kanalında (ör. Lab a*/b*, yüz çevresi tenine göre, maske içi) çalışan uyum
  tasarla; önce gölge ölçüm, sonra A/B.
- **Işık 65/100:** ışık yönü/gölge uyumu için ölçer + düzeltme (relighting değerlendirmesi §24).
- Her bölge için gereken işlem ayrı belirlenir; bütün yüze aynı filtre uygulanmaz.
- Sakal veya doğal gölgeyi kontur sanıp silme; cildi aşırı yumuşatma/keskinleştirme.
- Her değişiklikten sonra kimlik, anatomi, maske ve görsel kalite korumaları çalışır.

## 15. Paket H2 — Self-Correcting Quality Engine

Ölç → kötü bölgeyi tespit et → yalnız o bölgeyi yeniden işle → karşılaştır → iyileşme yoksa
geri al → seç. Sonsuz döngü yok; tur, süre ve VRAM bütçeleri sabit ve raporlanır. Mevcut
`fine_features`, `regional_edit`, `native_*` modülleriyle tekrar etmeden bütünleş.

## 16. Paket I — Advanced Generative Reconstruction Engine

FLUX.2 Klein yeniden çizimini geliştir:
dinamik hedef kırpımı (R54 `redraw_boxes` üzerine) · hedef poza uygun referanslar ·
geometri kontrollü üretim · görsel koşullandırma · adaptif aday sayısı (6 zorunlu değil) ·
adaptif çözünürlük · **adayların erken değerlendirilmesi ve yeterli kalitede durdurma** ·
üretim çeşitliliği · tekrarlanan sonuç tespiti (R50 tohum sorunu) · başarısız bölgelerin
yeniden işlenmesi · bölgesel yeniden çizim · kimlik pekiştirme · kompozisyon koruması.
- Başarısız adayın nedenini kaydet (baş ölçeği, kimlik, doku…) ve sonraki aday planında kullan.
- Gerçek GPU kalite ve süre kazancını ölç.
- Yakın çekimlerde yeniden çizim riskli: profil bazlı uygunluk kuralı (§7.3).

## 17. Paket J — Job Intelligence, Queue & Recovery

Yaşam döngüsü: oluşturuldu → kuyrukta → analiz → referans hazırlama → model yükleme →
aday üretimi → kalite değerlendirme → sonuç hazırlama → tamamlandı / duraklatıldı /
iptal / başarısız / kurtarılıyor.
- Güvenli benzersiz iş kimliği; GPU iş kuyruğu; ilerleme ve ETA (gerçek aşama sürelerinden);
  güvenli iptal; uygun aşamalarda duraklatma; son başarılı adayın saklanması; aşama bazlı
  yeniden deneme; tarayıcı yenilenmesinden ve motor yeniden başlamasından kurtarma;
  tekrarlanan isteklerin engellenmesi; teslimde bütünlük kontrolü (mevcut PNG doğrulaması);
  geçici dosyaların güvenli temizliği.
- Mevcut `job_result_store.py`, `src/job-delivery.js`, `local_result_ttl_seconds` üzerine kur.
- Kişisel görüntü yalnız gerektiğinde, izinli yerel depoda, sınırlı süreyle.

## 18. Paket K — Private Identity Vault

Mevcut allowlist, GPS koruması, yayın parmak izini koru. Kişisel referanslar için
**şifreli yerel kasa**: kimlik referansları, açısal fotoğraflar, kafa taramaları,
embedding'ler, kişisel modeller, eğitim setleri, kullanıcı izinleri, yedekler.
- Tarayıcı–motor arası güvenli referans erişimi (eşleştirme token'ı ile, en az yetki).
- Şifreli yedekleme, güvenli içe/dışa aktarma; anahtar yönetimi açıkça belgelenmiş.
- Public depodaki kişisel fotoğrafların kasaya **geri alınabilir** göç aracı.
- Git geçmişindeki GPS planını güncelle. Onaysız: geçmiş yeniden yazma, force-push,
  fotoğraf silme, erişim politikası değişikliği yok. Public depoya yeni kişisel fotoğraf,
  ağırlık veya embedding yüklenmez.

## 19. Paket L — Security, Supply Chain & Verified Updates

İncele ve güçlendir: yerel HTTP motoru, eşleştirme, Origin/Host, CORS, Firebase yapılandırması,
otomatik güncelleme.
- **İmzalı otomatik güncelleme:** PC'ye kurulan commit'in bu depodan ve yeşil CI'dan
  geldiğini kriptografik olarak doğrula; güvenilir sürüm kaynağı; geri alma (gerçek PC'de
  test ettir). Test edilmemiş motor davranışı kullanıcı PC'sine taşınmasın (ör. "kanarya"
  bayrağı, sürüm başına gölge mod).
- Minimum yetki; bağımlılık güvenlik denetimi (npm/pip, sabitlenmiş sürümler); gizli anahtar
  taraması (mevcut publish_guard + CI); zararlı dosya koruması (görüntü çözme sınırları,
  decompression bomb); bellek tüketimi saldırısı sınırları; path traversal; SSRF; CORS;
  kişisel veri içermeyen olay kayıtları (`retake_event_log.py`); Service Worker bütünlüğü;
  CDN varlıklarının sabitlenmiş sürüm + bütünlük (SRI/hash) yönetimi; MediaPipe varlıklarının
  sabitlenmiş ve doğrulanmış kaynaktan sunulması.
- Mevcut güvenlik kontrollerini hiçbir geliştirme uğruna zayıflatma.

## 20. Paket M — Free Infrastructure & Firebase Management

16 Aralık kota sorunu (HTTP 429, eski sürümler kullanıcı onayıyla silindi) tekrar yaşanmasın:
- Salt okunur kota/depolama kullanım raporu (mevcut `firebase_hosting_storage.cjs report`),
  yayın boyutu kontrolü, sürüm birikimi tespiti, kota yaklaşırken CI uyarısı.
- Değişmeyen yayın kümesinin tanınması (parmak izi aynıysa deploy atlanır — R51.1'deki
  "örnek kontrolüyle atlama" hatasını tekrarlama: karar tam parmak izine dayanmalı).
- Ücretsiz sürüm saklama politikasının kalıcı ayarı (konsol PATCH CORS hatası veriyor;
  CLI/REST yolu) — kullanıcı onayıyla.
- Canlı sürüm asla silinmez. Blaze, ücretli API, abonelik yok.

## 21. Paket N — Göz, Bakış, Mimik ve Expression Intelligence

Mevcut göz açma/catchlight/sklera mantığını incele (kapalı gözde ölçerler çalışmıyor —
"ölçülmedi" olarak raporla, sahte değer üretme). Alanlar: göz açıklığı, göz kapağı
geometrisi, bakış yönü, iris konumu, iki göz tutarlılığı, kaş geometrisi, dudak şekli,
ağız açıklığı, gülümseme, doğal ifade.
- Hedefteki ifade gereksiz yere değiştirilmez (kapalı göz fotoğrafı kapalı kalır).
- LivePortrait ve alternatifleri: lisans, VRAM, süre ve gerçek kalite doğrulaması olmadan
  varsayılan motora eklenmez; önce araştırma notu ve isteğe bağlı deneysel yol.

## 22. Paket O — 360° Head Studio & Spatial Intelligence (deneysel)

Mevcut Head Studio, yoğun açı bankası (`head_view.py`, `extract_dense_head.py`,
`import_dense_head.py`), TrueDepth/LiDAR rehberi, OBJ/PLY.
- Otomatik açı sınıflandırması, açısal referans kalitesi, kafa geometrisi hizalama, nokta
  bulutu ön işleme, siluet eşleştirme, 3B kamera perspektifi tahmini, ölçülen yüzeylere doku
  projeksiyonu, eksik yüzey tespiti, geometri güvenilirliği, 2B/3B hibrit, anatomik oran
  doğrulaması, güvenli referans dışa aktarma.
- GLB/USDZ için lisans, güvenlik, bellek, performans analizi.
- Gerçek tarama yoksa tahmini geometriyi tarama gibi sunma; fiziksel veriyle doğrulanmadan
  üretim kalitesi sayma.

## 23. Paket P — NVIDIA Multi-Model Visual Intelligence

Mevcut jüri ve Hafize entegrasyonunu (`nvidia_judge.py`, `setup_hafize_judge.ps1`) incele.
- Güncel NVIDIA model kataloğu ve resmî API belgelerini araştır; gerçekten erişilebilir
  görsel modeller için adaptörler.
- Merkezi model keşfi, yetenek doğrulaması, kota takibi, timeout, hata sınıflandırması,
  circuit breaker, yapılandırılmış (JSON şemalı) cevap, önbellek, alternatif model.
- Yardımcı değerlendirme alanları: anatomik tutarlılık, fotoğrafik doğallık, ışık/gölge,
  sakal/cilt dokusu, ifade, kenar, artefakt.
- `SPLIT_VOTE` sık: çelişen görüşleri yönet; jüri yalnız yerel kapılar kararsızken çağrılsın
  (süre ve kota tasarrufu). Harici görüş yerel kapıların yerine geçmez.
- Her iş için açık onay; ücretsiz kota sınırsız değil; kişisel fotoğraf kısıtlarını aşma.

## 24. Paket Q — Automated Research & Model Evaluation

Araştır: face swap, identity-conditioned editing, face/head reconstruction, 3D face geometry,
pose-aware generation, face segmentation, portrait harmonization, skin texture preservation,
restoration, relighting, expression retargeting, local diffusion inference, ONNX/TensorRT,
Core ML optimizasyonları.
- Resmî model kartı, kaynak kodu, lisans (ticari/kişisel kullanım, ağırlık lisansı ayrı),
  donanım gereksinimi (16 GB VRAM'e sığar mı).
- Her aday için: neden yararlı, mevcut modelden farkı, test yöntemi, beklenen risk.
  Sonuçları `docs/` altında araştırma notu olarak kaydet.
- İş bilgisayarına izinsiz büyük model dosyası veya yeni sürücü indirme.

## 25. Paket R — Quality Calibration & Real GPU Benchmark Program

Gerçek fotoğraf kalibrasyonu merkezi önceliktir.
- **Yerel benchmark sistemi** (kullanıcı PC'sinde çalışır, fotoğraflar yerel kalır):
  aynı hedef + aynı referans + aynı seed + aynı model ayarı + aynı derinlikle R54'e karşı
  yeni sürüm karşılaştırması.
- Test kategorileri: yakın selfie · ön cephe · yarım profil · tam profil · küçük yüz · uzak
  spor · grup · gece · gözlük · sakal · örtülme · farklı ışık · hareket bulanıklığı · düşük
  çözünürlük · geniş açı.
- Kaydedilen: ham ArcFace, normalize kimlik, anatomik oranlar, bölgesel kalite, fotoğrafik
  uyum, maske dışı değişiklik, aday sayısı, toplam ve aşama süreleri, tepe VRAM, tepe RAM,
  başarı/hata oranları.
- Bağımsız, eğitim dışı doğrulama setleri.
- Çıktı: kişisel veri içermeyen JSON + okunur Türkçe rapor; benchmark sonuçları depoya
  yalnız sayısal ve anonim olarak girebilir (kullanıcı onayıyla).
- GPU yoksa: araç, sözleşme, raporlayıcı ve güvenli çalıştırma betiğini tamamla; gerçek
  ölçüm olmadan "kalite arttı" deme.

## 26. Paket S — Retake Professional Studio 2.0 (web)

Mevcut tasarım dilini bozmadan:
- Sade **Otomatik** mod + ayrı **Uzman** mod; teknik bilgiler açılır bölümlerde.
- Orijinal/sonuç karşılaştırması, sürüklenebilir önce/sonra, senkron yakınlaştırma, yüz
  bölgesine odak, çoklu aday karşılaştırma (yan yana, bölge bazlı), aday seçme ve yeniden
  üretme, bölgesel düzenleme maskesi, anatomik analiz görünümü, kalite paneli, işlem planı
  ve "neden bu aday seçildi", model ve LoRA katkıları, GPU durum paneli, işlem geçmişi, iş
  kuyruğu, referans bankası yönetimi, kişisel model yönetimi, toplu işleme, gelişmiş tanı
  raporu, web + motor sürüm bilgisi.
- Mobil görünüm, erişilebilirlik (WCAG 2.1 AA hedefi), PWA güncelleme deneyimi (yeni sürüm
  bildirimi, kabuk önbelleği).
- Kamera/canlı kamera yok.

## 27. Paket T — Kod yapısı ve sürdürülebilirlik

`app.js` (~3.900) ve `facefusion_local_server.py` (~5.300) satır. Davranışı değiştirmeden,
mevcut testlerle korunarak modüllere ayır; önce en çok değişen bölgeler (yeniden çizim
zinciri, sonuç teslimi, tanı raporu, arama döngüsü). Her ayrıştırma ayrı PR, sıfır davranış
değişikliği, CI yeşil.

## 28. Paket U — Native iOS AI Engine

Hedef: iPhone 17 Pro Max. SwiftUI uygulamasında: Vision yüz algılama, yerel kimlik profili,
yüz hizalama, Core ML model adaptörleri, tensor sözleşmeleri, Neural Engine optimizasyonu,
yerel inference, kompozisyon, yerel referans kasası, model sürüm yönetimi, bellek
optimizasyonu, fotoğraf kitaplığına kaydetme, tam çevrimdışı, isteğe bağlı güvenli aktarım.
- Lisansı doğrulanmış gerçek ağırlık yoksa adaptör ve test altyapısında çalış; sahte yüz
  değiştirme sonucu üretme.
- Xcode derlemesi, simülatör, fiziksel cihaz ayrı raporlanır; Mac yoksa açıkça söyle.
- Kamera akışı yok (fotoğraf kitaplığından seçim).

## 29. Paket V — Comprehensive End-to-End Testing

Mevcut ~1.097 testin kapsamını ve kalitesini incele (tekrarlayan/değersiz testleri belirle,
eksik senaryoları ekle).
- Gerçek tarayıcı E2E (Playwright) + sahte motor: fotoğraf yükleme, yüz seçme, referans
  yükleme, otomatik yöntem, eşleştirme, iş başlatma, ilerleme, iptal, yeniden deneme, sonuç
  teslimi, önce/sonra, aday seçimi, indirme, PWA önbellek güncellemesi, mobil görünüm, eski
  motor sürümü, motor çökmesi, GPU OOM, FLUX hatası, NVIDIA hatası, Firebase kota hatası,
  güncelleme ve geri alma, güvenlik ihlali girişimleri.
- Test fotoğrafları sentetik veya lisansı uygun olmalı; kişisel fotoğraf kullanma.
- Raporlama kategorileri ayrı: birim · entegrasyon · tarayıcı · sahte motor · fiziksel GPU ·
  fiziksel cihaz.

## 30. Paket W — Bütünleşik regresyon, güvenlik denetimi, nihai sürüm doğrulaması

Tüm paketlerden sonra: tam test, güvenlik taraması, publish guard, canlı doğrulama, web–motor
sürüm uyumu, belgelerin son durumu.

## 31. Merkezi geliştirme ve ilerleme yönetimi

Her paket sonunda `RETAKE_*` belgelerini güncelle. Her geliştirme için kayıt
(`RETAKE_MASTER_PLAN.md` tablosu + `RETAKE_PROGRESS.md` bölümü):
geliştirme kimliği · öncelik · bağımlılıklar · uygulama durumu · test durumu · GPU doğrulama
durumu · güvenlik değerlendirmesi · performans etkisi (ölçülmüş/ölçülmemiş) · PR numarası ·
commit SHA · yayın durumu · kalan eksikler.
Bağlam sıkıştırması veya oturum değişikliğinde bilgi kaybolmasın: bir sonraki ajan yalnız
belgeleri okuyarak kaldığın yerden devam edebilmeli (`RETAKE_HANDOVER.md` her zaman güncel).

## 32. Geliştirme sırası

Bağımlılık sırası (depo daha ilerideyse uyarlayabilirsin):

| Sıra | Paket | Not |
| --- | --- | --- |
| 1 | A — güvenlik, belge tutarlılığı, R54 doğrulama, öneri kuralı, benchmark iskeleti | P0 |
| 2 | B — GPU/RAM ölçümü, aşama süreleri, kaynak yönetimi, erken durdurma (gölge) | |
| 3 | C — çok boyutlu kalite sözleşmesi + anatomi | |
| 4 | D — Image Intelligence 2.0 + kalibrasyon kaydı | |
| 5 | E — dinamik referans seçimi, kimlik profili | |
| 6 | F — kontrollü adaptif orkestrasyon, aday bütçesi | gölge → bayrak |
| 7 | G — LoRA yönetimi ve bağımsız değerlendirme | onay gerekir |
| 8 | H/H2 — fotoğrafik uyum (ton/ışık öncelikli), kendini düzelten kalite | |
| 9 | I — yeniden çizim 2.0 | |
| 10 | J — iş kuyruğu, kurtarma, duraklatma, iptal | |
| 11 | K — özel kasa, şifreli yedek | göç onaylı |
| 12 | L — imzalı güncelleme, tedarik zinciri | |
| 13 | M — Firebase kota yönetimi | |
| 14 | N — göz/ifade | |
| 15 | O — 360°/3B | deneysel |
| 16 | P — NVIDIA görsel zekâ | onaylı |
| 17 | Q — araştırma notları | sürekli |
| 18 | R — gerçek GPU benchmark programı | sürekli |
| 19 | S — Professional Studio 2.0 | |
| 20 | T — kod modülerleştirme | sürekli, küçük PR'lar |
| 21 | U — iOS | |
| 22 | V/W — E2E testler, nihai doğrulama | |

Bir paketi bitirip durma; erişim ve güvenlik sınırları içinde uygulanabilir sonraki pakete
geç. Yeni hata, eksik veya fırsat görürsen merkezi plana ekle ve güvenli biçimde uygula.

## 33. Merge ve canlı yayın

Her güvenli paket: kod denetimi → regresyon testleri → güvenlik kontrolü → ayrı PR →
Actions sonuçları → başarısızları düzelt → (kurallar uygunsa) merge → Hosting yayınını
doğrula → parmak izi → canlı sürüm → web–motor sürüm uyumu → erişim varsa GPU testi →
belgeler.
Web, Windows yerel motor, kişisel model ve iOS sürümlerini ayrı takip et. Canlı web başarılı
olsa da yerel motorun güncellendiğini varsayma. GPU doğrulaması gerektiren motor
değişikliklerini doğrulanmadan varsayılan olarak etkinleştirme.

## 34. Kullanıcıdan istenecek kanıtlar

- Her motor sürümünden sonra standart test fotoğraflarında (yakın selfie, küçük/dönük yüz,
  sakallı, gözlüklü, kötü ışık, grup) tanı raporu; raporlar fotoğraf içermez.
- Raporda "Şu an bağlı motorun kalite sürümü" yeni revizyonu göstermeden motor değişikliği
  "kullanıcıda çalışıyor" sayılmaz.
- İstekler net, kısa ve Türkçe; kullanıcının çalıştıracağı komutlar PowerShell'e uygun,
  hangi klasörde çalışacağı belirtilmiş (`cd C:\AI\retake`).

## 35. Nihai rapor

Çalışmanın sonunda açıkça bildir: başlangıç ve son sürüm · tamamlanan geliştirmeler · yeni
özellikler · düzeltilen hatalar · mimari değişiklikler · yeni testler ve başarılı test
sayıları (kategori bazında) · PR'lar (tam bağlantı) ve merge durumu · canlı yayın durumu
(bağımsız doğrulama çıktısıyla) · kalite ölçümleri · performans ölçümleri · GPU ve RAM
tüketimi · yerel motor durumu (kuruldu mu, kanıtı) · kişisel LoRA durumu · iOS durumu
(Xcode/simülatör/cihaz ayrı) · güvenlik durumu · doğrulanamayan özellikler · erişim
gerektiren işler · onay bekleyen kararlar · kalan eksikler.
Sahte başarı raporu yok. Yapılmayanı tamamlanmış, test edilmeyeni doğrulanmış, erişilmeyeni
güncellenmiş gösterme. Ölçülmüş ve ölçülmemiş her şey ayrı listede.

---

Şimdi Retake'in güncel durumunu incele, önceki geliştirmeleri koru ve Paket A'dan başlayarak
uygulanabilir bütün eksikleri tamamla, yeni nesil özellikleri geliştir. Gereken güvenli
işlemleri gerçekleştir, test et, merge et, canlıya al ve doğrula. Yalnız bu belgede
yazanlarla sınırlı kalma: Retake'i daha kaliteli, daha hızlı, daha akıllı, daha güvenli ve
sürdürülebilir bir kişisel fotoğraf stüdyosu yapmak için gerekli gördüğün diğer
geliştirmeleri de planla ve uygula — bu belgedeki kurallar ve onay sınırları içinde.
