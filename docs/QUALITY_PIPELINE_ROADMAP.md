# Retake kalite hattı — uygulananlar ve sınırlar

## Uygulananlar

- 25/25 referans zorunluluğu; FaceLandmarker ve BlazeFace kısa/tam menzil fallback algılama.
- FaceFusion 3.9.2 XSeg/BiSeNet semantik yüz ve örtülme maskeleri.
- Yerel FaceFusion ArcFace ONNX ile 25 crop için medoid/medyan tutarlılık taraması. Aykırı fotoğraflar raporlanır, kimlik oyları 1'e düşürülür; görünüm havuzundan sessizce silinmez.
- Pixel boost ilk denemesi 1024x1024, bellek hatasında 768x768 ve sonra 512x512.
- UniFace alt yüz high-frequency detay aktarımı düşük güçlü; AlphaFace kimlik geometrisi baskın.
- Near-no-op koruması: neredeyse değişmeyen çıktı yüz değişimi gibi sunulmaz.
- GFPGAN 1.4 opsiyonel, %25 blend, varsayılan kapalı.
- Dikişsiz birleştirme: kenar ton farkının harmonik (Poisson benzeri) düzeltmesi, Laplacian çok bantlı harmanlama, netlik/gren eşitleme (`tools/retake_compositing.py`).
- Kafa oranı oturtma: 25 referansın yüz oranına göre kafayı yumuşak sönümlü çarpıtmayla uzatma/kısaltma/genişletme/daraltma.
- Hedef kırpımın yeniden örneklemesiz gönderimi (1024–2048 px) ve iki aşamalı hedef yüz algılama.

## Henüz entegre edilmeyenler

- LivePortrait göz/dudak retargeting: sabit görsel retarget API'si ayrı post-stage olarak kalibre edilmeli. Video akışındaki eye/lip flag'leri WIP olduğundan etkinleştirilmez.
- ControlNet/IP-Adapter diffusion harmonization: model lisansları, VRAM maliyeti ve kimlik kayması değerlendirilmeden varsayılan hatta eklenmez.
- Native iOS Core ML inference: mevcut web akışı Windows CUDA yerel servisine bağlı; native iOS ayrı model dönüştürme, tensor adapter, compositing ve cihaz testi gerektirir.

## Kalibrasyon notları

Dikişsiz birleştirme ve kafa oturtma sentetik görüntülerle birim testinden ve sahte motorla uçtan uca tarayıcı testinden geçti; gerçek FaceFusion/CUDA çıktısıyla ton düzeltme gücü (`HARMONIZE_STRENGTH`), kenar payı (`RIM_INSET_RATIO`) ve kafa oturtma sönümü (`estimateHeadFit` damping) aynı hedeflerde A/B incelenmelidir. Ton düzeltmesi yüzün genel ten rengini hedef fotoğrafa yaklaştırır; referans kişinin teni belirgin farklıysa bu bilinçli bir tercihtir.

ArcFace çıktısı grup içi tutarlılık taramasıdır; biyometrik kimlik kanıtı değildir. 0.75 gibi sabit bir eşik kullanılmamıştır; poz, ışık ve açı çeşitliliği gerçek 25 fotoğrafta incelenmelidir.

1024x1024 FaceFusion pixel boost, iç yüz kırpımı inference ölçeğidir; 1024 px native çıktı veya 4x upscale anlamına gelmez. GFPGAN ve LivePortrait kimlik, sakal veya göz geometrisini değiştirebilir; sonuçlar aynı hedefte A/B test edilmelidir.

Model lisansları model ağırlığı bazında kontrol edilmelidir. AlphaFace 256 Non-Commercial, UniFace 256 Unknown olarak işaretlidir; ticari kullanım hakkı varsayılmamalıdır.

## R33 (2026-12-09) — FLUX yükleme hatası ve tekrar finalistler

Kaynak: `portrait-quality-20261209-r32` Max tanı raporu (24 tur, 71 dk; FLUX `worker-load`, 6 gerçekçilik finalistinin 3'ü `duplicate-input`).

- `managed_flux2`: torch CPU ayırıcı hatası (`DefaultCPUAllocator: not enough memory`) ve `OutOfMemoryError` artık genel `worker-load` değil, `host-memory` / `gpu-memory` olarak sınıflanır; 0xC0000005/0xC00000FD Windows çökmesi sayılır. Tek seferlik işçi yalnız istisna sınıf adını (`RETAKE_FLUX_ERROR=<Sınıf>`) yazar; mesaj, yol, istem ve piksel yazılmaz. Sınıf adı `X-Retake-FLUX-Error-Class` ve `/health` `managed_flux2_diagnostics.last_error_class` alanında görünür.
- Geçici FLUX hatası (`worker-load`, `worker-failed`, `host-memory`, `gpu-memory`, `windows-native-crash`) artık işin geri kalanını kapatmaz: 120 sn bekleme bittikten sonra aynı iş içinde tek bir ek deneme yapılır (`X-Retake-FLUX-Retry`: `attempted` / `failed` / `recovered`). Bağımlılık, model dosyası, üretim, çıktı ve zaman aşımı hataları yeniden denenmez. Kabul kapıları değişmedi.
- Her aday, gerçekçilik girdisinin kısa özetini (`X-Retake-Realism-Input`, piksel+geometri+kimlik SHA-256'sının ilk 16 hanesi) taşır. `finalist_specs` aynı girdiye en çok 2 finalist ayırır (gerçekçilik işçisinin tohum sınırı); üçüncü yerine sıradaki farklı aday seçilir. Seçim sırası ve kimlik bandı aynıdır.
- Değişmeyenler: önizleme/teslim alfası zaten önceden karıştırılmış RGB taşır (`binary` yalnız taşıma sınırıdır, sert kenar nedeni değildir); kontur temizliği her işte denenir, `off` yalnız kabul edilmediğini gösterir; aykırı referans (`Identity-Outliers` sıra numarası) zaten `trusted-24` ile dışarıda kalır. Ağız açıklığı/ifade koruması ve ince ayar erken durdurma gerçek GPU A/B ölçümü olmadan eklenmedi.

## R34 (2026-12-09) — doğrulanmış teslim mimarisi, sakal/kontur ayrımı, Ultra bütçesi

Kaynak: iki r32 Max tanı raporu (71 dk ve 60 dk). İkinci rapordaki site
sürümü r31'di: GitHub web yayını 8 Aralık'tan beri Firebase gizli anahtarı
yüzünden başarısız. Motor da elle güncellenmedikçe eski kalıyordu.

- **Teslim:** isteğe bağlı doğrulanmış otomatik güncelleme
  (`tools/retake_auto_update.py`, `tools/install_retake_auto_update.ps1`,
  ayrıntı `docs/AUTO_UPDATE.md`). Koşullar: `main`, fast-forward, tam SHA'da
  yeşil "Web quality", motor boşta. Sürüm doğrulanamazsa geri alınır.
  `update_retake_ultra.ps1` artık `-Unattended -TargetCommit/-RollbackTo`
  kabul eder. Durum `/health.auto_update`, tanı raporu ve doctor'da görünür.
- **Kontur:** `repair_dark_rim` ince mürekkep çizgisini geniş koyu bölgeden
  (yüz kenarına ulaşan referans sakalı/bıyık/çene gölgesi) ayırır.
  Kalınlık, yalnız kenar bandında değil tüm değişen yüzde ölçülür. Sentetik
  sakalda eski dedektör %15,4 "kontur" buldu ve 1124 sakal pikselini
  boyuyordu (üretimde iki işte %13,6 / %13,9, temizlik hep `off`).
  `X-Retake-Rim-Stage` hangi kapının reddettiğini söyler
  (`broad-dark-region`, `identity-rejected` …).
- **Ultra bütçesi:** aynı ek arama nedeni art arda 2 denemede kazanç (kazanan
  ya da zirve değişimi) getirmezse o neden işin geri kalanında kapanır, sıradaki
  zayıf boyuta geçilir; hiç kalmazsa `X-Retake-Extra-Search-Stop: no-gain`.
  Kimlik aynı kuralla 2 sonuçsuz denemeden sonra görsel boyutlara yer açar.
- **Teşhis:** doğrulanamayan arama turlarının nedeni
  (`X-Retake-Ultra-Unverified`; yalnız sınıf adı/sabit sözcük) ve FLUX'un iş
  başına çalıştırma sayısı/süresi (`X-Retake-FLUX-Time`).
- Değişmeyenler: kabul kapıları, kimlik bandı, finalist seçimi, jüri kuralları.

## R35 (2026-12-09) — Hosting'e yalnız git'in takip ettiği dosyalar

`firebase.json` depo kökünü (`"public": "."`) bir yasak listesiyle yayınlıyor.
Bu yüzden iş bilgisayarından yapılan yayın, klasörde duran ve listede olmayan
her şeyi de yükleyebiliyordu: `.gitignore`'un "özel biyometrik görüntü" dediği
`/private-assets/`, yerel `reference-faces/*.jpg`, `*.npy` gömmeleri, loglar.
Firebase, son PC yayınının sürüm başına boyutunu ~122 MB olarak tahmin etti.
Git'in takip ettiği yayınlanabilir dosyalar ise ~60 MB.

- `tools/hosting_manifest.py`: yayın kümesini yeniden üretir ve git'in takip
  etmediği tek bir dosya bile varsa yayını reddeder. (R35'teki ilk sürüm
  glob anlamını yanlış kurmuştu, R37'de düzeltildi.) `update_retake_ultra.ps1` (PC ve
  otomatik güncelleme) ile GitHub yayın iş akışı Firebase'den önce bunu
  çalıştırır.
- `firebase.json` yasak listesine ek olarak: `private-assets/**`,
  `**/__pycache__/**`, `*.pyc`, `*.npy`, `*.npz`, `*.onnx`, `*.safetensors`,
  `*.log`, `*.heic`, `reference-faces/*.jpg|png`. Git'in takip ettiği onaylı
  `reference-faces/*.jpeg` yayında kalır.

## R36 (2026-12-09) — Hosting depolama aracı (konsol hatasını atlar)

Firebase konsolundaki "Release storage settings" penceresi "Error saving
revisions history settings" veriyor. Tarayıcı, Google'ın ön kontrol (CORS)
yanıtı `PATCH`'e izin vermediği için isteği engelliyor. Bu, hesap yetkisi
değil konsol hatası. Proje Hosting kotası (10 GB) dolu olduğu için yayın 429
ile reddediliyor. Yerin çoğunu retake06-ua'daki 74 sürüm tutuyor.

`tools/firebase_hosting_storage.cjs` Firebase CLI'nin kendi oturumuyla
(`firebase login`) Hosting REST API'sini kullanır:

```powershell
node tools\firebase_hosting_storage.cjs                                  # rapor (salt okunur)
node tools\firebase_hosting_storage.cjs files live --minus c3bb5f       # bir sürümde olup diğerinde olmayan yollar
node tools\firebase_hosting_storage.cjs prune --keep 1 --also-keep c3bb5f  # kuru çalışma
node tools\firebase_hosting_storage.cjs prune --keep 1 --also-keep c3bb5f --yes  # KALICI silme
```

Canlı sürüm asla silinmez. `prune` varsayılan olarak yalnız ne silineceğini
gösterir; silme yalnız `--yes` ile yapılır. Silinen sürüme geri dönülemez.

Sürüm kimlikleri `report` çıktısının ilk sütunudur. Konsoldaki "Hash" sütunu
farklı bir değerdir. Canlı sürüm için `live` yazılabilir.

## R37 (2026-12-09) — `.git` klasörü yayından çıkarıldı

Bilgisayardan yapılan yayınlardaki fazla dosyalar (347–710) yerel `.git`
klasörüydü. `https://retake06-ua.web.app/.git/HEAD` herkese açık yanıt
veriyordu. Firebase CLI glob v10 kullanır. Bu sürümde bir ignore kalıbı
yalnız tam eşleştiği yolu dışlar: `**/.*`, `.git` girdisini dışlar, ama
içindekileri dışlamaz. GitHub CI'ın sığ (shallow) checkout'unda bu fark
küçük kaldı. Tam klonlu PC'de ise yüzlerce nesne dosyası ve sürüm başına
~60 MB yüklendi. `.git/config` içinde yalnız kullanıcı adı vardı; jeton ya
da şifre yoktu.

- `firebase.json`: `**/.*/**` ve `.git/**` eklendi. Gerçek firebase-tools
  15.34.2 `listFiles` ile yayın kümesi 378'den 207 dosyaya indi; hepsi git'te
  takip ediliyor.
- `hosting_manifest.py`: glob v10 anlamını birebir izler (yalnız tam eşleşme;
  klasör yalnız içeriğinin tamamı dışlanıyorsa budanır). Hangi kural olursa
  olsun her `.git/` yolu yayını durdurur. Eski `firebase.json` ile 179 dosyayı
  reddettiği test edildi.
- Yapılacak: yeni yayından sonra `.git` içeren eski PC sürümlerini
  `firebase_hosting_storage.cjs prune` ile silmek.

## R38 (2026-12-09) — kazançsız Ultra adımları için uyarlanır bütçe

Kaynak: üç Max raporu (r32, r32, r34). Her işte ~28 dakika sonuç değiştirmeyen
adımlara gitti:
- İnce ayar: üç işin üçünde 0/8 kazanım (her adım 23–98 sn).
- Yerel FLUX: çalıştığı iki işte de `detail-gain-insufficient`; r34 işinde 9
  çalıştırma / 781 sn, kimliğe +0,0003.
- NVIDIA jürisi: üç işin üçünde `SPLIT_VOTE`; uzlaşı 0,000–0,250; ikili tekrar
  oylama hep çekimser.

İki katman. İkisi de yalnız iş planını değiştirir. Kabul kapıları, kimlik
bandı ve seçim kuralları aynı kalır; kesilen adım sadece yeni aday üretmez.

1. **İş içinde** (`tools/ultra_step_budget.py` `InJobPatience`):
   - İnce ayar art arda 4 adımda kazanım ya da yakın ıska (kimlik farkı
     ≤ 0,002) görmezse durur (`X-Retake-Ultra-Refine-Stop: plateau`).
   - FLUX art arda 2 düzenlemesi kalite kapılarını geçemezse o işte durur
     (`X-Retake-FLUX-Stop: no-gain`, `X-Retake-FLUX-Edits: geçen/deneme`).
     Çalışan hatası kanıt sayılmaz; o, R33'ün tekrar mekanizmasına aittir.
   - Jüri: en çok oy alan seçenek oyların ≤ %25'ini aldıysa ikili tekrar
     oylama yapılmaz (`skipped-deep-split`).
2. **İşler arasında** (`StepHistory`, `~/.retake` önbelleğinde `ultra-steps.json`,
   yalnız sayılar):
   - Kişi başına (Ultra öğrenmesinin anonim referans özeti) bir adım, çalıştığı
     son 3 işin hepsinde kazanımsızsa "probe" moduna geçer: ince ayar en çok 2
     adım, FLUX sabrı 1. Jüri bu modda hiç sorulmaz (`learned-skip`).
   - Her 4. iş adımları yeniden tam dener, böylece fotoğraf ya da sürüm
     değişirse fark edilir.
   - `RETAKE_STEP_BUDGET=off` öğrenmeyi kapatır. Durum `X-Retake-Step-Budget`
     başlığında ve `/health.step_budget` alanında görünür.

Ayrıca **Ultra öğrenmesi artık her kalite sürümünde sıfırlanmıyor.** Değişken
sırası `CALIBRATION_EPOCH` ile anahtarlanır. Bu değer yalnız bir değişkenin ya
da sıralama ölçüsünün (kimlik, ayrıntı, doğallık, kontur oranı, görünüm)
anlamı değiştiğinde artırılır. Son değişiklik r34'teydi, bu yüzden r34'te
öğrenilen sıra r38'de korunur. Eski davranışta her sürüm artışı öğrenilen
sırayı siliyordu: r34 raporunda `calibration-samples: 0` ve
`schedule: default` görünmesinin nedeni buydu.

## R39 (2026-12-09) — sürekli zayıf ölçümlerin nedenini göster, beklentiyi baştan söyle

Kaynak: dört Max raporu. Bazı ölçümler her işte aynı kaldı: kenar 70–77,
ten 73, boyun `skin-uncertain` / 0 piksel, göz ışığı `0/2`. Rapor bunların
nedenini söylemiyordu. Ayrıca kötü giriş fotoğrafı ancak iş bittikten
sonra anlaşılıyordu.

- **Kenar ve ten teşhisi** (`photo_naturalness`, yalnız teşhis, puanlar
  değişmez): `X-Retake-Border-Channel` kenar puanını hangi kanalın
  belirlediğini söyler (`brightness`, `red-green`, `yellow-blue`).
  `X-Retake-Tone-Shift` yüzün çevresindeki tene göre hangi yöne kaydığını
  söyler (`redder`, `greener`, `yellower`, `bluer`).
- **Boyun:** `skin-uncertain` beş farklı nedenden doğuyordu. Hangisi olduğu
  artık `X-Retake-Neck-Reason` başlığında (örneğin `few-edited-skin-pixels`:
  çene altında düzenlenen ten yok, sakal ya da gölge).
- **Göz:** `X-Retake-Catchlight-Detail` ve `X-Retake-Sclera-Detail` her gözün
  sonucunu verir. `0/2` her zaman eksiklik değildir: `present` (yansıma zaten
  var) ya da `none-in-photo` (gece fotoğrafında yansıma yok) olabilir.
- **Giriş ön değerlendirmesi (tarayıcı):** Yüz seçilince, yüz küçükse
  (< 150 px, < 96 px çok küçük), baş yana dönükse (≥ 25°, ≥ 40° profil) ya da
  yüz noktaları doğrulanamadıysa, iş başlamadan bir not gösterilir. Not bir
  risk bildirir; puan tahmini yapmaz ve hiçbir işi engellemez. Gerekçe:
  104×138 px / -32° bir yüz üç sürümde 0,84'te kaldı. Öte yandan 79×104 px
  ama girişte zaten benzer olan bir yüz referans seviyesine (0,8925) ulaştı.
  Yani boyut tek başına sonucu belirlemiyor. Değerlendirme tanı raporunda
  `browser-input-assessment` olarak da görünür.
- Kalite sürümü r39. `CALIBRATION_EPOCH` r34'te kalır, çünkü sıralama
  ölçüsü değişmedi.

## R40 (2026-12-10) — giriş yüzü zaten kişiyse küçük düzenleme kabul, arama erken biter

Kaynak: bir Max raporu (sonuç r38 motorunda üretildi). Gece, 78×106 px,
yana dönük bir yüz. Orijinal yüz ArcFace ile 0,8809 ölçüldü. Referansların
kendi fotoğraf düzeyi 0,8925, yeterlilik eşiği 0,8725. Yani giriş yüzü
referans kişiye zaten kendi fotoğrafları kadar benziyordu. Bir yüzü kendi
kimliğiyle değiştirmek az piksel değiştirir. Bu yüzden 24 arama turunun 8'i
"anlamlı değişim" kapısına takıldı (`NoOpSwapError`). 38 dakika yalnızca
+0,0056 kosinüs getirdi; sonuç girişin neredeyse aynısıydı (yüz içi
değişim %4,3).

- **Giriş kimliği bir kez ölçülür** (`X-Retake-Input-Identity`): işin ilk
  turunda, sonradaki "orijinal" puanıyla aynı görünür kırpımda. İş içi
  önbellek sayesinde ek ölçüm yalnız bir kezdir. Sonuçlar:
  `already-matching` (orijinal ≥ yeterlilik eşiği, bir sonucun başarılı
  sayıldığı eşiğin aynısı), `below-level`, `unmeasured`, `reference-photo`
  (hedef referans bankasındaki bir fotoğraf veya öz-test).
- **Küçük ama gerçek düzenleme kabul edilir:** Giriş zaten kişiyse "anlamlı
  değişim" kapısı (yüz çekirdeğinin %3'ü 8+ seviye ve ortalama 1,5) yerine
  görünürlük kapısı uygulanır (%0,2 veya ortalama 0,5). Hiç değişmeyen yüz
  yine reddedilir; diğer kişilerde, öz-testte ve bankadaki fotoğraflarda
  kesin kapı aynen kalır.
- **Arama erken biter** (deep/max): En az 6 doğrulanmış tur ve 3 durgun tur
  sonunda hiçbir aday kimliği ±0,010'dan fazla değiştirmediyse ve en iyi aday
  doğal görünüyorsa (doğallık ≥ 85, her kontrol ≥ 70), kalan turlar atlanır
  (`input-already-matching`). Gerçek bir kazanç veya kayıp aramayı sürdürür.
- **Gerçekçilik finalistleri:** Böyle bir girişte ayrıntı ve referans görünüm
  puanları çoğunlukla ölçülemiyordu, bu yüzden max yakınsama kuralı hiç
  tetiklenmiyor ve 6 finalistin hepsi çalışıyordu. Artık beş doğallık
  kontrolü ≥ 85 ve doğallık ≥ 92 iken 3 deneme / 2 durgun deneme sonunda
  durur (`input-matched-convergence`). Kimlik korumaları değişmedi.
- **Ek kimlik finalisti:** Orijinalin kendi puanına gürültü içinde (0,010)
  kalan fark için ek kimlik araması yapılmaz.
- **Bekleyen kişiye söylenir:** İş sürerken ilerleme satırına "giriş yüzü
  zaten referans kişisine benziyor" notu eklenir. Sonuç panelinde ve raporda
  ölçülen sayılarla açıklanır.
- **Boşa giden tur adları:** `NoOpSwapError` yerine hangi kapının reddettiği
  yazılır: `small-change` (gerçek değişim, eşiğin altında) veya `unchanged`
  (yüz hiç değişmedi: algılama veya model sorunu).
- **FLUX durumu:** Aynı işte 3 kez çalışıp bütçe nedeniyle durdurulan FLUX
  "yapılandırılmadı" diye raporlanıyordu. Artık `budget-stopped`.
- **İnce ayar:** 8 adımda 0 kazanç; adımlar düz bir kimlik platosunda
  0,002 içinde kaldığı için sabır hiç dolmuyordu. İki yakın ıska artık bir
  verimsiz adım sayılır.
- **Tarayıcı baş açısı:** R39 değerlendirmesi, motorun 3B şekil uyumunun
  -30° ölçtüğü başı "profil" (≥ 40°) saydı. Burun ucunun yanak çizgisindeki
  kayması sin değil tan gibi büyür. Artık yüz ağının derinliğiyle iki göz
  köşesi çiftinden 3B yatay eksen kullanılır; derinlik yoksa 2B tahmin `atan`
  ile yapılır. Not: rapordaki "baş açısı" şekil planının referans pozuna
  göredir; referanslar önden çekilmişse mutlak açıyla aynıdır.
- **Rapor:** Sonucun üretildiği zaman (`X-Retake-Finished-At`) ve rapordan
  ne kadar önce olduğu yazılır. Sonuç eski sürümle üretildiyse yeni sürümün
  tanılarının raporda olmadığı açıkça belirtilir. "Arama zirvesinden fark"
  yerine yön yazılır ("zirvenin 0,36 puan altında", "hedefin 0,56 puan
  üstünde").
- Kalite sürümü r40. `CALIBRATION_EPOCH` r34'te kalır: hangi adayların
  sayıldığı değişti, öğrenilen sıranın ölçtüğü şey değişmedi.

## R41 (2026-12-10) — Yeniden üret: kişiyi baştan çiz, 25 referansla seç

Kaynak: Ümit'in değerlendirmesi. Gemini 3.1 ve Codex çıktıları gerçekçi,
Retake çıktıları değil. Gemini'nin ürettiği bir fotoğraf (R40 raporundaki giriş)
ArcFace ile 0,8809 ölçülmüştü: kişinin fotoğraf düzeyine (0,8925) çok yakın.
Yüz değiştirme ise kafa, saç, kulak, boyun ve ışığı hedefte bıraktığı için
yapıştırılmış görünüyor.

- **Yeni mod** (`/api/generate`, `tools/generative_portrait.py`): sahne
  fotoğrafı ve poza en yakın en fazla 8 tam referans fotoğrafı çok referanslı
  bir görüntü modeline gider (Gemini `gemini-3.1-flash-image` varsayılan;
  OpenAI `gpt-image-2` seçenek). 1–6 aday paralel üretilir.
- **Doğrulama:** Her aday yerel ArcFace ile 25 referansın ortak kimliğine göre
  ölçülür ve en yakını teslim edilir. Diğerleri `/api/jobs/<id>/candidate/<k>`
  ile görünümlere eklenir. Ölçülemeyen aday seçilmez; hiçbiri ölçülemezse iş
  hata verir.
- **Başlıklar:** `X-Retake-Generative-*` (sağlayıcı, model, istenen ve üretilen
  aday sayısı, kosinüsler, hata türleri, tahmini ücret, boyut ve oran). Tanı
  raporunda tek satır olarak görünürler.
- **Göreli kimlik:** Arayüz ve rapor puanı kişinin fotoğraf düzeyine göre de
  verir (`relativeIdentity`, %100 ile sınırlı). Farklı fotoğraflar arasında
  kosinüs 0,99'a ulaşılamaz; gerçek tavan kişinin kendi fotoğraflarının
  düzeyidir.
- **Kurulum:** `tools/setup_retake_gemini.ps1` anahtarı git'in yok saydığı
  `.env` dosyasına yazar. `retake_doctor` hazır olup olmadığını söyler.
- **Neden NVIDIA değil:** build.nvidia.com'daki görüntü düzenleme deneme uç
  noktaları yalnız hazır örnek görselleri kabul ediyor.
- Kalite sürümü r41. Ultra işleri ve `CALIBRATION_EPOCH` değişmedi.

## R42 (2026-12-10) — ücretsiz yeniden çizim: yerel FLUX.2 Klein + Retake kimliği

Ümit ücretsiz kullanım istiyor. Ücretsiz NVIDIA uç noktaları kişinin
fotoğraflarını kabul etmiyor; iş bilgisayarına yeni model indirilmiyor. Kurulu
olan tek üretici FLUX.2 Klein 4B.

- **`local` sağlayıcısı** (varsayılan, listede ilk): kafa bölgesi (yüz kutusunun
  çevresi; saç, kulaklar, boyun) yeniden çizilir ve fotoğrafa geri yerleştirilir.
  Kenar çerçevesinden ölçülen renk kayması ±18 ile düzeltilir. Bölge dışındaki
  pikseller değişmez.
- **Tek yükleme, çok tohum:** `local_flux2_editor` tek seferlik modda `seeds`
  listesi (1–6) kabul eder; model bir kez yüklenir. Yönetici zaman sınırı her
  ek tohum için 120 sn uzar.
- **VRAM:** FLUX başlamadan kalıcı ArcFace ölçücüsü kapatılır.
- **Zincir:** "Sonra Retake ile yüz kimliğini pekiştir" (varsayılan açık) en
  yakın adayı hedef yapar ve normal Retake işini başlatır.
- Rapor: `X-Retake-Generative-Region: head`, ücret yok. Doktor yerel sağlayıcıyı
  da sayar. Kalite sürümü r42.

## R43 — Say when face swapping has hit its limit (10 Dec 2026)

The tennis-court Max reports (r39 result, viewed again on the r42 site) ended at
0.8398 against a 0.8925 photo level (%94): a 104×138 px face turned −32°. Face
swapping keeps the input's head, so this is where it stops; the free local head
redraw from R42 is the next step, but nothing pointed there.

- `recommendNextStep(headers, health)` (src/diagnostics.js): when a non-generative
  result misses the identity target, is below %97 relative identity, or has
  naturalness under 85, and a regeneration provider exists, the report gains an
  "Önerilen sonraki adım" line naming the free local mode and the settings to use.
- The "Kişiyi baştan çiz" panel is highlighted and shows the same advice for such a result.
- Revision `portrait-quality-20261210-r43`; shell cache `retake-shell-v50`.

## R44 — The main button redraws hard photos; lowered lids come back (11 Dec 2026)

The padel-court Max report (r43): a 95×123 px face turned 30°, identity %91,
naturalness 79.9, eye openness 0.30→0.19 and 0.23→0.13 (a squint the input did
not have), NVIDIA jury `http-502 PROJECT_AI_UPSTREAM_FAILED` with no retry.
The R43 advice line appeared, but the automatic start runs the face swap as
soon as a photo is loaded, so the free redraw never ran.

- **Method chooser** (`#editMethodRow`, `chooseEditRoute` in src/generative.js):
  Otomatik (default) / Yüz değiştir / Baştan çiz, remembered per browser. Otomatik
  sends a small, tiny, turned or profile face to the local FLUX.2 Klein head redraw
  (4 candidates, then a Standard-depth Retake identity pass) and face-swaps
  everything else. The automatic start and the main button both use it; the main
  button reads "Kişiyi baştan çiz" when that is what it will do. A redraw that
  fails falls back to the face swap. No consent dialog for the automatic local
  redraw (photos stay on the PC), as for the local face swap.
- **Eye opening** (`open_eye_candidate`, `eye_open_ratio` in tools/fine_features.py):
  inside the photo's eye-opening outline, the result's contrast against its own
  lid ring is compared with the photo's; below 65 % the lid was lowered and the
  photo's eye interior is restored within the swap matte, kept only through
  `measured_finish` (identity floor, detail and visual gates, ≥0.12 gain).
  Header `X-Retake-Eye-Opening`; report line; the browser geometry check now
  names a squint ("iki göz de belirgin daha kapalı").
- **Jury**: one retry after 8 s on 5xx, timeout, network or
  `PROJECT_AI_UPSTREAM_*`; header `X-Retake-NVIDIA-Judge-Transient-Retry`; the
  report says why the jury gave no vote.
- The polish job after a redraw carries `browser-chain: redraw-polish`, so it is
  not advised back into the redraw.
- Revision `portrait-quality-20261211-r44`; shell cache `retake-shell-v51`.

## R45 — Stop when identity is at the photo level; subtle edits get the seam fix (14 Dec 2026)

14 Dec Max report (input already resembling the person, cosine 0.8113): result
0.8949 vs photo level 0.8925 (%100 relative), naturalness 93.2 — the best so
far. Weak spots: 40 minutes and the face edge (border 77). The winner came in
round 8; 16 more grid rounds never beat it, because the strict convergence
rule also needs border ≥ 85 and reference appearance ≥ 0.80. The upper-seam
fix was skipped as `invalid-region`: with a subtle edit (changed ratio 0.44,
mean delta 9.4) the 5-level change mask is fragmented.

- `level_reached_search_stop` (tools/ultra_mode.py): deep/max, ≥ 8 rounds, 4
  stale rounds, verified identity ≥ the photo level, naturalness ≥ 85 with all
  five checks ≥ 70 → `search-stop: identity-level-reached`.
- `level_reached_realism_converged`: ≥ 3 finalists, 2 stale, identity at the
  level, naturalness ≥ 92, all checks ≥ 75 → `identity-level-convergence`.
- Upper seam: when the changed-pixel contour is under 10 % of the face box, the
  swap matte's outline (25–140 % of the box) is used; still verified by the
  border, naturalness, detail and identity gates. Status `applied-matte`.
- Revision `portrait-quality-20261214-r45`; shell cache `retake-shell-v52`.

## R46 — A redraw keeps the head's size; the chain cannot be raced (14 Dec 2026)

The 14 Dec padel result looked unnatural: on the unchanged body the head was
about 1.4× taller (face 95×123 → 133×168 px, neck hidden by the beard). The
diagnosis: Otomatik sent the small, turned face to the local redraw (R44);
FLUX.2 Klein drew a larger, frontal head; then the automatic start fired on
the new target while the chain's Standard identity pass was waiting (its
consent dialog — the NVIDIA jury is configured), so a Max face swap ran on the
big head instead (report: depth max, no `browser-chain`).

- Prompts (local and cloud) require the same head size and neck as Image 1.
- Browser measures every redraw candidate's face height against the photo's
  own face (`redrawHeadScale`, scene resizing accounted for);
  `chooseRedrawCandidate` keeps the closest candidate within 0.85–1.15, else
  the next one; if all are outside, none is polished and Otomatik falls back
  to the face swap on the original. Labels and report line "Baş boyutu".
- `state.chainPending` and the target token stop the automatic start from
  running on the chain's target.
- Revision `portrait-quality-20261214-r46`; shell cache `retake-shell-v53`.

## R47 — No panels; the redraw sees the body; reports name the route (14 Dec 2026)

14 Dec 07:18 report: orjinal.jpg (small, turned face) came back as the same
face swap as on 11 Dec (0.8124, eyes 0.30→0.19). Most likely path: Otomatik
redrew the head, R46 measured every candidate's head outside 0.85–1.15 and
fell back to the face swap — whose consent panel then opened "after a while".
The person wants runs to start without questions.

- **No blocking panels**: the face swap and the local redraw start at once and
  show a short note on what goes where. "Her işten önce sor" (off by default,
  remembered) brings the panel back; paid OpenAI/Gemini calls still ask.
- **Redraw context** (`context_region`, `head_patch`): FLUX.2 Klein now sees the
  head with shoulders and chest (≈4.8 × 5 face sizes) instead of the tight head
  box, so it keeps the head in proportion to the body; only the head box is
  pasted back. Header `X-Retake-Generative-Region: head-in-body`.
- **Route in the report**: `browser-route` (e.g. `auto:swap:clear-input`,
  `redraw-rejected:head-size:1.37,1.42`) and a "Yol:" line; a swap that
  followed a rejected redraw is not advised back into the redraw.
- Revision `portrait-quality-20261214-r47`; shell cache `retake-shell-v54`.

## R48 — The redraw's identity pass: grain back, no second FLUX (14 Dec 2026)

14 Dec 13:05 report (r47), the first redraw that went through: Otomatik redrew
the small, turned padel head; R46 rejected the closest candidate (head too
big) and kept the next (scale 1.114); the Standard identity pass reached the
photo level (0.8948 / 0.8925, %100) with naturalness 90. Weakest check: grain
73 (the swap smooths the skin). Two steps paid nothing: the local FLUX ran
twice on its own redraw (texture alternatives + guided portrait, 155 s,
identity Δ 0.00003, both rejected), and the native skin finish never ran
because it was Max-only.

- **Grain finish** (`grain_match_candidate`, header `X-Retake-Grain-Match`):
  scales the face's own sub-pixel luminance residual — read exactly as the
  grain check reads it — on flat upper-face skin inside the matte, toward the
  photo's face/surround noise relation (gain bounded 1/1.8–1.8, ±6 levels,
  stochastic rounding with a fixed seed so a sub-level gain survives 8-bit
  rounding). No texture is copied; eyes, brows, lips, beard and the matte edge
  are untouched. Runs on finalist passes when grain < 90; same tournament and
  gates as the tone finish (three strengths, visual guard, identity floor,
  ≥ 2 grain points). On simulated 25–55 % grain loss: +8 to +14 points.
- **Finishes on every depth's finalist**: the R26 native skin/beard texture
  and R31 tone finishes were Max-only; they now also run on Standard/Deep
  finalist passes (search rounds still skip them). No model generation.
- **No FLUX on a FLUX redraw**: the browser marks the chain's job
  (`metadata.redrawPolish`); the engine drops the managed local FLUX worker
  (texture editor and guided portrait) for that job only. Header
  `X-Retake-Redraw-Polish`, FLUX status `redraw-polish` (not counted by the
  step budget). Saves ~2.5 min per redraw.
- **Report**: the redraw's own wall time (`browser-redraw-seconds`) is in the
  "Süre" line and its total; every candidate's head scale in rank order
  (`browser-redraw-scales`) is on the "Baş boyutu" line; grain, skin, beard,
  tone finishes and the skipped FLUX are named in plain words.
- Revision `portrait-quality-20261214-r48`; shell cache `retake-shell-v55`.

## R49 — A grain finish that can reach its target; six redraw seeds (14 Dec 2026)

14 Dec 14:26 report (r48), same padel photo: the output was pixel-identical to
r47's (the pipeline is deterministic: same seeds, same candidates, same
winner), 0.8947, naturalness 90, grain 73. What r48 changed did run: the
redraw's polish skipped FLUX (`launches:0`), the learned budget skipped the
jury, and the wait fell from ~16 to 11 min (redraw 2 min + polish 8.6 min).
Two findings:

- the grain finish ran but came back `visual-rejected`, which r48 also
  reported when the measured gain was merely below 2 points — the real gate
  is unknown;
- the four redraw candidates' head scales were 2.19 · 1.11 · 2.37 · 2.66: one
  of four kept the head size. Earlier, with the tight head box (R46), all four
  were 1.37–1.42.

Changes:
- **Calibrated grain** (`grain_match_candidate`): the check reads the whole
  face core (beard included) but only flat upper-face skin may change. The
  skin gain is now found by a golden-section search on the simulated check
  (same dither as delivered), up to 2.5× and ±6 levels; r48 applied the
  whole-core ratio (≤ 1.8×) to the skin alone. Simulated 25–55 % grain loss:
  grain back to ~100 (r48: +8–14). `allow_smoothing=False` when the target is
  a redraw (`redrawPolish`): never smooth toward a generated face.
- **Finish statuses name the gate**: `measured_finish` returns
  `gain-insufficient`, `visual-rejected` or `detail-rejected` (grain, tone,
  mouth). `X-Retake-Grain-Detail: want=…;skin=…;best=±…` gives the wanted
  noise ratio, the skin gain and the best measured grain change.
- **Six redraw seeds** on the automatic (free, local) route instead of four
  (`AUTO_REDRAW_CANDIDATES`), ≈ +1 min: with about one in four candidates
  keeping the head size, two more seeds give two more chances. The manual
  "Yeniden üret" button keeps its own count.
- **Report**: each redraw candidate's identity (cosine) next to its head
  scale, and which one was polished (`browser-redraw-similarities`,
  `browser-redraw-chosen`).
- Revision `portrait-quality-20261214-r49`; shell cache `retake-shell-v56`.

## R50 — A rerun draws new candidates; a textured face is kept (14 Dec 2026)

14 Dec 15:47 report (r49), same padel photo, third identical picture. The six
redraw candidates were the old four plus two new seeds:

| rank | identity | head scale |
| --- | --- | --- |
| 1 | 0.805 | 2.19 (rejected) |
| 2 | 0.734 | 1.11 (polished) |
| 3 | 0.721 | 1.09 |
| 4 | 0.701 | 1.16 |
| 5 | 0.681 | 2.37 |
| 6 | 0.674 | 2.66 |

The new in-size candidates were less like the person than #2, so #2 won again
and everything after it is deterministic. The grain finish measured
`want=0.82`: the swapped face is grainier than the FLUX drawing it is compared
with (not smoother), so R49 correctly did not smooth it — but the report said
"difference too small" and listed "doku 73" as a weakness.

- **New seeds per attempt** (`redraw_seeds`, metadata `attempt`): the browser
  counts local redraws per photo (anonymous FNV-1a key of name|size|modified,
  last 40 photos, browser storage with an in-memory fallback). Attempt 0 keeps
  the original seeds; attempt n uses seeds n·6 … n·6+5, never reused. Header
  `X-Retake-Generative-Attempt`, report line "Deneme: …". The browser's first
  counted run of a photo is already attempt 1 (fresh seeds): attempt 0 is what
  every earlier site version drew (shell cache `retake-shell-v58`).
- **`kept-texture`**: in a redraw's polish, a face grainier than the drawing is
  kept and named; the quality summary marks "doku" as measured against the
  drawing.
- Revision `portrait-quality-20261214-r50`; shell cache `retake-shell-v57`.

## R51 — publish allowlist and location-free photos (16 Dec 2026)

Security only; the engine and web shell are unchanged. See `RETAKE_SECURITY_AUDIT.md`.

## R52 — LoRA participation is measured, not inferred (16 Dec 2026)

Ported from the open PR #153 (R33 branch) onto the R50 engine. The worker's
per-output `personal` flag is kept for validated paths; each result reports the
source of the merged realism render and LoRA/generic counts at each gate
(`X-Retake-Realism-Source`, `X-Retake-LoRA-*`, `X-Retake-Generic-*`). Selection,
gates and budgets are unchanged. Revision `portrait-quality-20261216-r52`; shell
cache `retake-shell-v59`.

## R53 — photo profile and advisory plan, shadow mode (16 Dec 2026)

`tools/image_intelligence.py` profiles the target crop (face size, sharpness,
noise, JPEG blocks, motion blur, exposure, approximate CCT, horizontal key light,
depth of field, mesh pose/eyes/mouth; undetectable fields are `unmeasured`) and
proposes a route and candidate budget. Every job returns `X-Retake-Photo-Profile`
and `X-Retake-Plan`; nothing in the search, gates or budgets changes yet.
Revision `portrait-quality-20261216-r53`; shell cache `retake-shell-v60`.

## R54 — redraw head size on close-ups (16 Dec 2026)

User report: "Yeniden üret" on a close-up selfie returned a giant head
(`browser-redraw-scales: 2.31,na,na,na,na,na`, unmeasured candidate 2 polished).
The R47 context box reached ~40 % past the photo (edge-smeared padding) and an
oversized head fell outside the 2.2x measuring region. Fix: `redraw_boxes` keeps
both boxes inside the photo; unmeasured heads are never polished; the measure
retries at 4.5x; a rejected redraw does not replace the shown result.
Revision `portrait-quality-20261216-r54`; shell `retake-shell-v61`.

## R55 — engine head-scale gate, close-face advice, chain recovery (16 Dec 2026)

The local FLUX redraw now measures each candidate's face against the photo's face
on the same crop (the ArcFace worker returns the detected box with `faces: true`).
With the photo face measured, candidates outside 0.85–1.15 and unmeasured
candidates are dropped; none left → `head-size` error, the shown result stays.
New headers `X-Retake-Redraw-Engine-Scales`, `-Engine-Gate`, `-Output-Aspect`.
`recommendNextStep` no longer advises a redraw for a close (≥300 px), frontal face;
a caution line explains why. A failed identity pass after a redraw restores the
previous photo and results. Revision `portrait-quality-20261216-r55`; shell
`retake-shell-v62`. Not yet measured on GPU.

## R56 — stage timing and resource telemetry, report only (16 Dec 2026)

`tools/job_telemetry.py` records wall-clock seconds per engine stage
(`X-Retake-Stage-Timing`) and samples device-wide VRAM / GPU utilisation through
`nvidia-smi` plus system RAM every 2 s (`X-Retake-Resources`). Swap and redraw jobs
carry both headers; the diagnostic report prints them in Turkish. Nothing changes a
decision; a failed or missing measurement is reported as `unmeasured`. Model load
time is inside each stage's subprocess and is not separated. Revision
`portrait-quality-20261216-r56`; shell `retake-shell-v63`. Not yet measured on GPU.

## R57 — /health GPU snapshot (16 Dec 2026)

`/health` adds `gpu` (device-wide VRAM total/used/free and utilisation, cached 15 s so
polling never floods `nvidia-smi`; `{"measured": false}` without a reading) and
`last_job_telemetry` (the last finished job's R56 resource line and total seconds).
Both appear under "Motor durumu" in the diagnostic report. No decision changes.
Revision `portrait-quality-20261216-r57`; shell `retake-shell-v64`.
