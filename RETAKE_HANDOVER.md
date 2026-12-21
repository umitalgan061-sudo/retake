# Retake — devir notu (sonraki ajan buradan başlar)

Son güncelleme: 16 Aralık 2026, R55 programı (Paket A yapıldı, Paket B sürüyor: R56).

## 1. Önce oku (bu sırayla)

1. `HAFIZE.md` — değişmez şartlar. Bunlar bu belgelerin hepsinden üstündür.
2. Bu dosya — nerede kaldığımız.
3. `RETAKE_PROGRESS.md` — paket paket yapılanlar ve kanıtları.
4. `RETAKE_GAP_ANALYSIS.md` — her sistemin gerçek durumu (doğrulanmış / GPU'da denenmemiş / eksik).
5. `RETAKE_MASTER_PLAN.md` — P0/P1/P2 sırası ve sıradaki paketler.
6. İhtiyaca göre: `RETAKE_ARCHITECTURE.md`, `RETAKE_MODEL_REGISTRY.md`,
   `RETAKE_QUALITY_BENCHMARK.md`, `RETAKE_TEST_MATRIX.md`,
   `RETAKE_SECURITY_AUDIT.md`, `RETAKE_RELEASE_STATUS.md`.
7. Ayrıntılı tarihçe: `docs/QUALITY_PIPELINE_ROADMAP.md` (R33–R50 her sürümün gerekçesi).

## 2. Çalışma ortamı gerçekleri

- Depo herkese açık: `umitalgan061-sudo/retake`, varsayılan dal `main`.
- `main`'e merge → "Web quality" CI → yeşilse "Retake verified hosting" iş akışı
  Firebase'e (`retake06-ua.web.app`) yayınlar ve canlı baytları SHA-256 ile doğrular.
  Elle deploy gerekmez; merge sonrası iş akışının sonucunu kontrol et.
- Kullanıcının Windows GPU bilgisayarı (RTX A4000 16 GB) isteğe bağlı otomatik
  güncelleme kullanıyor (`docs/AUTO_UPDATE.md`): yeşil `main` commit'ini motor boştayken
  kurar. **Yani motor (Python) değişiklikleri merge'den sonra kullanıcının GPU'suna
  kendiliğinden gider.** Motor davranışını değiştiren kod bu yüzden ya yalnız
  raporlayıcı olmalı ya da gerçek GPU A/B kanıtıyla gelmeli.
- Bulut oturumlarında GPU yok, kullanıcının bilgisayarı bağlı değil, Xcode yok.
  Bu ortamda "gerçek GPU testi", "iOS cihaz testi" yapılamaz; yapılmış gibi yazma.
- Kalite revizyonu iki yerde eşleşmeli: `tools/facefusion_local_server.py`
  `QUALITY_PIPELINE_REVISION` ve `src/diagnostics.js` `EXPECTED_QUALITY_REVISION`.
  Web kabuğu değişince `sw.js` `SHELL_CACHE` artırılır.

## 3. Testleri çalıştırma

```bash
npm test
```

```bash
python3 -m pip install numpy opencv-python-headless Pillow
```

```bash
python3 -m unittest discover -s tests -p "test_*.py"
```

```bash
python3 tools/validate_assets.py && python3 tools/publish_guard.py && python3 tools/hosting_manifest.py
```

Python takımı ~4,5 dk sürer (CPU). Bunlar birim ve sahte motor testleridir;
gerçek GPU/fotoğraf kalitesi testi değildir.

## 4. Nerede kaldık

Bkz. `RETAKE_PROGRESS.md` son bölüm. Açık işler ve engeller `RETAKE_MASTER_PLAN.md`
"Sıradaki paketler" ve "Engellenenler" bölümlerinde.

Kısa durum (R55): canlı web R54'tü; R55 motor tarafı baş ölçeği kapısını, yakın/önden
yüzde yeniden çizim önerisinin kaldırılmasını ve yeniden çizim → pekiştirme zincirinde
sonucun korunmasını getirir. Paket tablosu (A–W) `RETAKE_MASTER_PLAN.md`'de. R54/R55'in
gerçek GPU kanıtı yok: kullanıcının aynı selfie ile "Yeniden üret" tanı raporu
bekleniyor (rapor motor sürümü r55 göstermeli).

R56 (Paket B ilk adımı): motor her işte aşama sürelerini ve cihaz geneli VRAM/sistem
RAM tepesini yalnız raporda bildirir (`tools/job_telemetry.py`). Karar değiştirmez;
ölçemezse "ölçülmedi" yazar. Gerçek GPU değerleri ilk R56 raporuyla gelecek. R57: `/health` cihaz GPU belleğini
(15 sn önbellek) ve son işin kaynak satırını da bildirir.

R58 (gölge, karar değiştirmez): yerel yeniden çizimde ölçek dışı büyük başlar fotoğraf
ölçeğine küçültülüp baş ölçeği, kimlik ve doğallık önce/sonra ölçülür
(`X-Retake-Redraw-Rescale-Shadow`, `/health` → `last_redraw_evidence`). Bekleyen GPU
doğrulaması: kullanıcının ayna fotoğrafında motor r58 iken bir "Yeniden üret" raporu.
R59 (gölge): teslim edilen adaylar arasında kimlik + baş ölçeği + doğallık birlikte
seçimin hangi adayı alacağı `X-Retake-Redraw-Multi-Metric` ile raporlanır; aynı rapor yeter.
R60: yeniden çizilen yüzün ten kayması `X-Retake-Redraw-Tone` ile ölçülür; düzeltme
`RETAKE_REDRAW_TONE_MATCH=1` deneysel bayrağında, varsayılan kapalı.
R149–R150: optimizasyon ve kararlı ilan gerçek GPU ölçümünü (R147) bekliyor; aday web v139 + motor r135. Kullanıcı adımları RETAKE_RELEASE_STATUS'ta.
R148: yerel test karşılaştırması saç, ayrıntı kontrolü, baş kutusu dışı piksel ve FLUX yeniden denemesini de sürümler arasında karşılaştırır.
R146: entegrasyon denetimi CI'da (başlıklar, durum alanları, kabuk listesi, modül yükleme, sürüm eşleşmesi); hata bulunmadı.
R145: doğrulama raporunda 12 arıza durumunun koruması, kanıt testi ve bu PC'deki durumu; taklit yok.
R144: otomatik güncelleme depo sürücüsünde 1 GB'tan az boş alan varsa `low-disk` kararıyla bekler; hiçbir şey değişmez.
R143: motor açılıştan 2 dk sonra boştayken FaceFusion modellerini bir kez CRC ile denetler; /health model_integrity, durum merkezinde Modeller satırı. Silme/indirme yok. Motor r135.
R142: iş sürerken yenileme/çıkış onay ister; yenilemeden sonra motorda kalan iş görünür ve durdurulabilir (yalnız iş kimliği sessionStorage'da). Sonuç geri getirilmez.
R141: diskte 2048 MB'tan az boş alan varsa motor işi baştan 507 ile reddeder (RETAKE_MIN_FREE_DISK_MB); durum merkezinde Disk satırı. Motor r134.
R140: sonuç araçlarında "Kalite kontrol": seçili görünüm için 10 kontrol, tamam/uyarı/sorun/bilgi/ölçülmedi. Yalnız ölçülmüş başlıklar.
R139: motor kartı altında "Motor ve GPU durumu": `/health`'ten CUDA, kalite paketi uyumu, otomatik güncelleme, VRAM, son iş, deneysel bayraklar. Ek istek yok.
R138: "Düzelt" → fırçayla seçilen yerler orijinale döner, sonuç yeni görünüm olarak eklenir; yalnız tarayıcıda, motor çağrılmaz. Bölgesel yeniden üretim yok (GPU testi gerekir).
R137: bekleme ekranında "İptal et" → motor `/api/jobs/<id>/cancel`; iş bir sonraki güvenli noktada sonuçsuz durur, temizlik çalışır, GPU kilidi bırakılır. Motor r133.
R136: "Son oturumu bu tarayıcıda sakla" (varsayılan kapalı) ile fotoğraf ve 6 görünüm IndexedDB'de tutulur, geri yüklenir veya onayla silinir; favori ♥.
R135: İncele penceresinde "Karşılaştır" (orijinal veya başka aday) ve "Yan yana" düzeni (aynı yakınlaştırma); pencere sonucu indirilecek güçte gösterir.
R134: sonuçta "İncele" (1×–8× yakınlaştırma, kaydırma, önce/sonra, tam ekran, ←/→ geçmiş) ve "☆ Favori" (geçmiş dolunca atılmaz); yalnız sekme belleğinde.
R133: öğrenilmiş Ultra sırası her beşinci işi bağımsız test olarak ayırır ve uyumu raporlar (gölge); `-KalibrasyonuSifirla` eski kaydı yedekleyerek sıfırlar.
R132: test laboratuvarı her çalışmanın bayrak, model ve tohumlarını kaydeder; eski/yeni karşılaştırması önce koşul farklarını yazar.
R131: doğrulama aracı senaryo tekrarında aşama sürelerini saklar ve en uzun aşamaları, önceki çalışmaya göre değişimleri yazar (yalnız ölçüm).
R130: `/health` `orchestration` bloğu bu PC'deki düzenleme yollarını (var/yok, varsayılan, dışarı gönderim, ücret, kalibrasyon yok) raporlar; hiçbir işi yönlendirmez.
R129: `RETAKE_SELF_CORRECTION_REGIONS=1` (kapalı, R119 bayrağıyla birlikte) göz ve ağza ayrı ek tur verir; komşu bölge koruması ve `RETAKE_SELF_CORRECTION_BUDGET_S` (30 sn) süre bütçesi yürütücü her çalıştığında geçerlidir.
R128: `RETAKE_REDRAW_EXPRESSION_LOCK=1` (kapalı) yerel yeniden çizim istemine fotoğrafın ölçülen ağız durumunu ve bakışı koruma cümlesini ekler; `X-Retake-Restoration-Identity` göz/ağız onarımlarının kimlik etkisini her işte yazar.
R127: gözlük kaldır isteğinde R73 göz çevresi çizgi ölçümü aday başına "kalıntı olası / belirgin çizgi yok / belirsiz / ölçülemedi" olarak etikete ve tanıya yazılır; koru/otomatikte yarım çerçeve işaretlenir. Seçim değişmez.
R126: `X-Retake-Hair-Match` yüz değiştirmede girişten kalan saçın referanslara benzeyip benzemediğini yalnız raporlar; farklıysa web "Baştan çiz" önerir. Ayrı yüz+saç maskesi yok (saç segmentasyonu + GPU gerekir).
R125: `RETAKE_REFERENCE_WEIGHTS=1` (varsayılan kapalı) bulanık/kötü pozlanmış/farklı ışıktaki referansların ağırlığını düşürür, net ve poza yakın olanları bir adım yükseltir; `X-Retake-Reference-Quality` her işte gölge rapor.
R132 ön adım: `.\tools\retake_full_validation.ps1` tek komutla sürüm katmanlarını, CUDA/VRAM, model CRC32, 21 senaryolu kataloğu ve bayrakları raporlar; `-Calistir hizli` gerçek GPU çalıştırmasıdır. Rapor `~/.retake/validation` altında kalır.
R124: `RETAKE_ANATOMY_FIRST=1` (varsayılan kapalı) anatomi kusuru ekleyen adayın kimlik puanıyla seçilmesini engeller;
`X-Retake-Anatomy-First`, yalnız rapor `X-Retake-Identity-Method`. Revizyon r125, kabuk v120.
R123: `RETAKE_SCENE_TONE=1` (varsayılan kapalı) R110 sahne profiline göre yüz-içi ton adımının ayarını seçer
veya adımı atlar; fotoğrafın geri kalanı değişmez; `X-Retake-Scene-Tone`. Revizyon r124, kabuk v119.
R122: `RETAKE_BEARD_REPAIR=1` (varsayılan kapalı) açık kalan sakalda yalnız kıl benzeri pikselleri
koyulaştırır, dokusuz sakalı ve düzleştiren öneriyi reddeder; `X-Retake-Beard-Repair`. Revizyon r123, kabuk v118.
R121: `RETAKE_LIP_REPAIR=1` (varsayılan kapalı) dudak/diş tonunu fotoğrafın tene göre ilişkisine
sınırlı kazançla geri verir, ağız açıklığına ve görünmeyen dişlere dokunmaz; `X-Retake-Lip-Repair`.
Revizyon r122, kabuk v117.
R120: `RETAKE_GAZE_REPAIR=1` (varsayılan kapalı) kaymış bakışta fotoğrafın kendi göz içini aynı
kapılarla geri önerir; `X-Retake-Gaze-Repair`. Revizyon r121, kabuk v116.
R119: `RETAKE_SELF_CORRECTION=1` (varsayılan kapalı) R113 planındaki göz veya ağız ek turunu aynı
kapılarla bir kez dener; `X-Retake-Self-Correction-Run`. Revizyon r120, kabuk v115.
R118: `RETAKE_PERSISTENT_REALISM=1` (varsayılan kapalı) iş boyunca tek gerçekçilik işçisi tutar
(`--serve`, `tools/realism_service.py`); `X-Retake-Realism-Persistent`. Revizyon r119, kabuk v114.
R117: Ultra arama "Şimdi bitir" ile (`POST /api/jobs/<id>/finish`) en iyi doğrulanmış adayla erken biter;
`X-Retake-Early-Finish`, laboratuvarda Ctrl+C aynı isteği yollar. Revizyon r118, kabuk v113.
R116: laboratuvar çalışması motor sürümünü sabitler (`~/.retake/benchmark/hold.json`); otomatik güncelleme
`benchmark-running` ile bekler, sürüm değişirse çalışma `version-changed` ile durur. Motor/web sürümü değişmedi.
R115: yerel FLUX yeniden çizimi test kataloğuna kaydedilir (`redraw.bin`, bulut sağlayıcı asla) ve
`retake_benchmark.py calistir --tur cizim` ile `/api/generate` üzerinden aynen oynatılır. Revizyon r117, kabuk v112.
R114: Derin/En yüksek için isteğe bağlı "Adaptif bitirme (deneysel)" seçeneği, metadata
`adaptiveProfile`, başlık `X-Retake-Adaptive-Profile`; varsayılan kapalı, profillerin anlamı aynı. Revizyon r116, kabuk v111.
R113: bitirme zinciri sonrası kalan kusurlar, onarım adımlarının durumu ve en fazla bir ek tur planı
`X-Retake-Self-Correction` (gölge; hiçbir onarım çalışmaz). Revizyon r115, kabuk v110.
R112: kimliği sınırlayan etkenler `X-Retake-Identity-Limit` (poz boşluğu, küçük yüz, aynı havuzlar, orijinal daha yüksek,
kişinin kendi düzeyi; tahmin, seçim değişmedi). Revizyon r114, kabuk v109.
R111: gerçekçilik süreci başlatma sayısı ve sürecin bildirdiği model yükleme/işleme süreleri `X-Retake-Realism-Reload`
(kalıcı süreç kazancı tahmin olarak; davranış değişmedi). Revizyon r113, kabuk v108.
R110: sahne ışığı profili `X-Retake-Scene-Light` (gece/kar/renkli ışık/yüz yanında renk) ve uyarlamalı ton
adımının seçeceği ayar (gölge; R100 ayarı değişmedi). Revizyon r112, kabuk v107.
R109: sakal tonu/dokusu `X-Retake-Beard-Tone` (teslim edilen alt yüz/yanak farkı, kişinin profiline göre;
yalnız rapor) ve R106 gölgesinde sakal ölçütü. Revizyon r111, kabuk v106.
R108: dudak ve diş tonu `X-Retake-Lip-Tone` (çevredeki cilde göre, pozlamadan bağımsız; yalnız rapor) ve R106
gölgesinde dudak/diş ölçütü. Revizyon r110, kabuk v105.
R107: bakış yönü ölçümü `X-Retake-Gaze-Shift` (iris merkezinin fotoğrafa göre kayması, göz genişliği cinsinden;
yalnız rapor) ve R106 gölgesinde bakış ölçütü/uyarıları. Revizyon r109, kabuk v104.
R106: çok ölçütlü kalite gölgesi `X-Retake-Multi-Objective` (kimlik + doğallık + bölge + göz + ağız + ton, vetolar,
dengeli seçim); seçim değişmez. Revizyon r108, kabuk v103.
R104: ağır adımlardan önce bellek denetimi `X-Retake-Memory-Budget` (gölge); `RETAKE_MEMORY_GUARD=1` sınırlı bekleme,
varsayılan kapalı, hiçbir uygulama kapatılmaz. Revizyon r107, kabuk v102.
R103: aşama başına GPU/CPU/RAM ve tahmini darboğaz `X-Retake-Stage-Resources` (yalnız rapor); laboratuvar raporunda
"Darboğaz tahmini" satırı. Revizyon r106, kabuk v101.
R105: yerel test laboratuvarı. Web "Test kataloğuna kaydet" → motor isteği `~/.retake/benchmark/cases/` altına kaydeder;
`.\tools\run_retake_benchmark.ps1 -Mod hizli|tam -Senaryo kar,gece`, `-Devam`, `-Mod karsilastir`. Revizyon r105, kabuk v100.
R102: arama turu izi `X-Retake-Ultra-Round-Trace` ve gölge durma kararı `X-Retake-Adaptive-Rounds`;
`RETAKE_ADAPTIVE_ROUNDS=1` varsayılan kapalı. Çevrimdışı: `python tools\adaptive_rounds_sim.py rapor.txt`. Revizyon r102, kabuk v99.
R101: `X-Retake-Resources` Retake süreç ağacının RAM tepesini/ortalamasını, sistem RAM tepesindeki
payını, `ram_high` ve Windows bellek taahhüdünü de taşır (yalnız rapor). Revizyon r101, kabuk v98.
R100: ten düzeltmesinden önce/sonra kalan yüz–çevre ten farkı `X-Retake-Tone-Drift` ile raporlanır;
tam eşleme `RETAKE_TONE_FULL_MATCH=1` varsayılan kapalı. Revizyon r100 (üç hane), kabuk v97.
R99: gerçekçilik süreci rapor vermeden kapanırsa nedeni çıkış kodu/stderr'den sınıflanır ve çökme
anındaki RAM doluluğuyla `X-Retake-Realism-Crash` olarak raporlanır; tek çökmeden sonra yeniden deneme
`RETAKE_REALISM_CRASH_RETRY=1` varsayılan kapalı. Revizyon r99, kabuk v96.
R98: ağız onarımının "konum doğrulanamadı" kararı ağız kapanmasından kaynaklanabiliyordu;
üst dudak bandı kayması ve korunan ağız içi kontrastı `X-Retake-Mouth-Alignment` ile
raporlanır; karar bayrağı `RETAKE_MOUTH_ANCHOR_ALIGN=1` varsayılan kapalı. Revizyon r98, kabuk v95.
R97: göz kapağı inmesi R44 kontrastına ek olarak fotoğrafın göz çizgisi içinde açık kalan
satır payıyla da ölçülür (`X-Retake-Eye-Height`); yalnız rapor, karar bayrağı
`RETAKE_EYE_HEIGHT_TRIGGER=1` varsayılan kapalı. Revizyon r97, kabuk v94.
R76: teslim edilen adayların bakış yönü, göz beyazının iris çevresindeki dağılımından tahmin
edilir (`X-Retake-Redraw-Gaze`); yalnız rapor, seçimi değiştirmez. Revizyon r76.
R69: motor yeniden çizdiği baş kutusunu (`X-Retake-Redraw-Box`) ve kutu dışında değişen
pikselleri (`X-Retake-Redraw-Outside`, beklenen 0) bildirir; tarayıcı yalnız başı fotoğrafın
kendi çözünürlüğüne yerleştirir. Küçültme yoksa varsayılan, varsa yalnız karşılaştırma görünümü.
R68: teslim edilen adayların yüz genişlik/yükseklik oranı ve göz aralığı fotoğrafla
karşılaştırılır (`X-Retake-Redraw-Proportions`); baş ölçeği kapısı yalnız yüksekliğe bakar.
R67: tanı raporunda "Otomatik kalite özeti" satırı R60/R64/R65/R66 sonuçlarını toplar ve
ölçülemeyenleri ayrıca adlandırır (yalnız web).
R66: teslim edilen yüzün parlaklığı, yan ışığı ve gölge derinliği fotoğrafla karşılaştırılır
(`X-Retake-Redraw-Light`); karar yok.
R65: yeniden çizilen adayların baş dönüşü, eğikliği ve ifadesi beş yüz noktasından fotoğrafla
karşılaştırılır (`X-Retake-Redraw-Pose`); karar yok.
R64: teslim edilen baş için kenar geçişleri (saç/yanlar/çene-boyun renk sıçraması ve doku oranı)
`X-Retake-Redraw-Transitions` ile raporlanır; karar yok.
R63: yerel FLUX bir tohumda bellek hatası verirse önbelleği boşaltıp aynı tohumu bir kez yeniden
çalıştırır (`managed_flux2_diagnostics.last_oom_retries`).
R62: yeniden çizimde seçilmeyen yüzler (tarayıcının `protectFaces` kutuları) her adayda fotoğrafın
kendi pikselleriyle geri konur, ölçümden önce (`X-Retake-Redraw-Protected-Faces`).
R61: otomatik güncelleme, en yeni commit'in testi sürerken veya başarısızken main'de testten
geçmiş en yeni ara commit'i kurar ve meşgul motoru 15 dakikaya kadar bekler (`docs/AUTO_UPDATE.md`).

## 5. Kullanıcı onayı bekleyen kararlar

- ~~**Firebase Hosting depolama kotası dolu**~~ — **çözüldü 16 Aralık** (eski sürümler silindi, R54 yayında). Kota yeniden dolarsa aynı adımlar: R51.1/R52 deploy'ları HTTP 429 vermişti.
  Kullanıcının bilgisayarında (Firebase CLI oturumuyla) önce kuru çalışma:
  `node tools/firebase_hosting_storage.cjs prune --keep 2`, sonra `--yes`. Kalıcı silme.
  Ardından "Retake verified hosting" iş akışı `workflow_dispatch` ile yeniden çalıştırılır.

- Git geçmişinde GPS konumu içeren 14 fotoğrafın eski sürümleri duruyor
  (R51 yalnız güncel dosyaları temizledi). Geçmişi yeniden yazmak (force-push)
  geri döndürülemez; kullanıcı onayı olmadan yapılmaz. Bkz. `RETAKE_SECURITY_AUDIT.md`.
- 25 referans + 128 kafa/video karesi (Hosting'de 114; 14 IMG_54xx R51'den beri yayında değil)
  kullanıcının 13 Kasım kararıyla herkese açık repoda.
  Özel kasaya taşıma planı `RETAKE_SECURITY_AUDIT.md` §4'te; uygulanması onay ister.
- Açık PR #153 (R33 dalı): yararlı kısmı (LoRA katkı kanıtı) R52'de güncel koda taşındı.
  Taşınmayan kısmı: FLUX başlatma/yeniden deneme sayaçları (`attempt_count`/`retry_count`) —
  güncel `managed_flux2.managed_diagnostics()` bu alanları tutmuyor; R33 sonrası
  `X-Retake-FLUX-Retry` ve `X-Retake-FLUX-Time` aynı ihtiyacı karşılıyor. PR'ın kapatılması
  kullanıcıya bırakıldı.


### R81 — doğrulanmış native teslim ve aday kanıtı

R78–R80 ana dala alındı (PR #209–211). R81: replace modunda nihai PNG kanıtı başarısız/ölçülemeyen adayın motor kopyası normal sonuç olarak verilmez. Baş kapısından geçen doğrulanmış diğer adaylar değerlendirilir; hiçbiri geçmezse önceki sonuç korunur. Compare modu açıkça motor kopyası ve doğrulanmış native karşılaştırmayı ayırır. Ölçüm, yeniden çözülmüş RGBA ile sınırlıdır; motorun kalite revizyonu r77, web kabuğu v84. Yeni model veya kalibre edilmemiş kalite eşiği yok. Gerçek tarayıcı ve GPU A/B bekliyor.

### R92 devir güncellemesi
R91 #223 merge 5e1e9e7, PR CI 50022958520 başarılı. R92 aday web v92/motor r89; gerçek native PNG üzerinde geometri ölçümü, motor kimliği ayrı. JPEG ya da sonradan pekiştirilmiş fotoğraf için eski native kanıtı kullanma. Sıradaki P0: gerçek nihai ArcFace, yerel kalibrasyon profilleri ve fiziksel test. Firebase kota engeli, ücretsiz kal; otomatik silme yok.

### R151
Bölgesel düzeltme kaydı yalnız boyanan kutuyu tam çözünürlükte işler (web v140). Motor değişmedi (r135).

### R152
Ultra yüz düzenleme sonucu sayfa yenilemesinden sonra aynı fotoğraf seçilince geri gelir (`src/job-resume.js`, web v141). Motor değişmedi (r135).

### R147 / R153
21 Ara: ilk gerçek GPU işi (PC motoru r135 doğrulandı, En yüksek 44 dk; birleştirme 674 sn, GPU boşta). R153 birleştirme adımının iç parçalarını ölçer (motor r136, web v142, yalnız rapor). Kullanıcıya beş aynı sonuç dosyasının ayrı işler olup olmadığı soruldu.

### R154
Aynı girdiler tekrar çalıştırılınca önce sorulur; motor gerçekçilik finalistlerine yeni tohum verir (`src/rerun.js`, `ultra_mode.realism_finalist_seed`). Motor r137, web v143.
