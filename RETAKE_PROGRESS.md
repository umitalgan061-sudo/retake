# Retake — ilerleme günlüğü

Her paket: ne yapıldı, kanıt, sorunlar, sonraki adım. En yeni en altta.

## Başlangıç durumu (16 Aralık 2026)

- `main` = `eb2967d` (R50.1, #173). CI yeşil, Hosting yayında.
- Yerel: JS 271/271, Python 766/766 (R51 testleri hariç) (bulut oturumu, CPU).
- Açık PR: #153 (R33 dalı, 9 Aralık; R34–R50 sonrası eski).

## R51 — P0 yayın güvenliği ve devir belgeleri

**Yapılanlar**
- `tools/publish_guard.py` + `tools/publish_policy.json`: Hosting allowlist'i,
  manifestte olmayan fotoğrafın yayınını reddetme, kişisel fotoğraf klasörü sayım
  kilidi, GPS (EXIF/XMP/PNG/WebP/gömülü JPEG) taraması, ağırlık/embedding/anahtar
  dosyası ve gizli anahtar deseni taraması. CI'da ve deploy işinde zorunlu.
- 14 public iPhone fotoğrafından GPS içeren EXIF kayıpsız kaldırıldı (piksel
  baytları aynı, doğrulandı); bu kullanılmayan dosyalar Hosting'den çıkarıldı.
- Alt klasör README'leri ve kullanılmayan `workflows/` Hosting'den çıkarıldı.
- 10 kalıcı belge: `RETAKE_*.md`.

**Kanıt**: `tests/test_publish_guard.py` (12 test), tüm Python takımı 778/778,
JS 271/271 (yerel). CI ve canlı doğrulama sonucu `RETAKE_RELEASE_STATUS.md`'de.

**Sorunlar**: Eski commit'lerde GPS'li sürümler duruyor (onay bekliyor).

**Sonraki**: R52 (#153 LoRA katkı kanıtı), R53 (fotoğraf analiz profili, gölge mod).

## R51.1 — "yeşil ama yayınlanmamış" deploy hatası

**Bulgu**: R51 merge edildi, "Retake verified hosting" başarılı bitti, ama canlı sitede
GPS'li `head-references/IMG_5473.jpeg` eski baytlarıyla (1 879 731 B) duruyordu. Deploy
öncesi "canlı sürüm zaten eşleşiyor mu" kontrolü yalnız kabuk dosyalarını ve manifestteki
fotoğrafları örnekliyordu; `firebase.json` ignore değişikliği bu örnekte görünmediği için
deploy atlanmıştı.

**Düzeltme**: deploy işi artık tüm yayın kümesinin (her yol + SHA-256) parmak izini
`retake-release.json` olarak yayınlıyor; `verify_live_hosting.py` canlı parmak izi
checkout'unkine eşit değilse sürümü "eşleşmiyor" sayar → deploy çalışır.

**Kanıt**: `tests/test_verify_live_hosting.py` +4 test (örneklenmeyen dosyanın yayından
çıkması deploy'u zorlar; işaretsiz sürüm eşleşme sayılmaz). Yerelde canlıya karşı:
157/157 örnek dosya eşleşiyor, parmak izi eşleşmiyor → doğru karar "yayınla".
## R52 — LoRA katkısının ölçülebilir kanıtı (#153'ten taşındı)

**Yapılanlar**
- Gerçekçilik işçisinin her çıktı için verdiği `personal` bayrağı artık motor tarafından
  yalnız doğrulanmış yollar için tutuluyor (`validated_realism_outputs(..., provenance)`,
  zaman aşımı kontrol noktası dahil).
- Yeni başlıklar: `X-Retake-Realism-Source` (birleştirilen piksellerin kaynağı:
  `personal` / `generic` / `none` / `unknown`), `X-Retake-LoRA-Generated`,
  `-Generic-Generated`, `-LoRA-Visual-Passed`, `-LoRA-Ranked`, `-LoRA-Best-Cosine`,
  `-Generic-Best-Cosine`. Ultra özeti finalistler boyunca toplar; kazanan kaynağı sayılardan
  çıkarılmaz, yalnız kazananın kendi başlığından alınır.
- Tanı raporu satırı: "Seçilen gerçekçilik katkısı: …"; LoRA hiç üretmediyse bunu açıkça söyler.
- Revizyon `portrait-quality-20261216-r52`, kabuk önbelleği `retake-shell-v59`.
- #153'ten taşınmayan: FLUX başlatma/yeniden deneme sayaçları (güncel kodda karşılığı farklı).

**Kanıt**: `tests/test_r52_lora_provenance.py` (9), `tests/r52-provenance.test.js` (3),
sahte motor uçtan uca: `test_engine_server` iki testte kaynak ve sayılar doğrulandı.

**Sınır**: Bu, LoRA'nın *katıldığını* ölçer; LoRA'nın kaliteyi artırdığını kanıtlamaz.
Bağımsız doğrulama seti hâlâ yok (`docs/PERSONAL_LORA_VALIDATION.md`).

## Firebase Hosting kotası (16 Aralık) — engel

R51.1 merge sonrası deploy gerçekten denendi ve Firebase "Hosting storage quota exceeded"
(HTTP 429) ile reddetti. Canlı site R50.1'de; GPS'li 14 fotoğraf hâlâ canlı. Buluttan
Hosting API'sine kimlik doğrulaması yok (401) ve eski sürümleri silmek kalıcı olduğu için
yapılmadı. Kullanıcı onayı bekleniyor (`RETAKE_HANDOVER.md` §5).

## R53 — Image Intelligence (gölge mod)

**Yapılanlar**
- `tools/image_intelligence.py`: hedef kırpımın yapılandırılmış profili — yüz piksel boyutu,
  keskinlik, gürültü (Immerkær σ), JPEG blok oranı, yönlü (hareket) bulanıklık, pozlama ve
  kırpılma, yaklaşık renk sıcaklığı (McCamy), yatay ışık yönü ve gölge kontrastı, alan
  derinliği, 478 noktalı mesh'ten yaklaşık yaw/pitch/roll, göz açıklığı, ağız açıklığı.
  Bakış, ifade, gözlük, örtülme, sakal/saç, diğer kişiler: açıkça `unmeasured`.
- Zorluk puanı + önerilen rota (`no-change`, `minimal-fix`, `standard-swap`,
  `high-quality-swap`, `pose-aware-hybrid`, `regional-texture-fix`), aday bütçesi,
  pixel boost, aşamalar; motorda kurulu olmayan aşama asla planlanmaz.
- Motor her işte `X-Retake-Photo-Profile` ve `X-Retake-Plan` döndürür; tanı raporu iki
  satır gösterir ("gölge mod, kararları henüz değiştirmez").
- **Karar değiştirmez**: arama, kapılar, bütçeler aynı. Analiz hatası işi asla bozmaz.
- Revizyon `portrait-quality-20261216-r53`, kabuk `retake-shell-v60`.

**Kanıt**: `test_r53_image_intelligence` (15), `test_r53_engine_profile` (4),
`r53-photo-profile.test.js` (3). Python 810/810, JS 277/277 (yerel). Depodaki 5 gerçek
fotoğrafta değer aralığı kontrolü (CPU 45–110 ms); bu kontrol dikey ışık ölçümünün
yanıltıcı olduğunu gösterdi ve düzeltildi.

**Neden henüz adaptif değil**: planı motor kararlarına bağlamak (P1-5) gerçek GPU işlerinde
profil ↔ kazanan sonuç eşleşmesi gerektirir. Otomatik güncelleme merge edilen motoru
kullanıcının PC'sine kendiliğinden kurduğu için, kalibre edilmemiş bir karar mekanizması
doğrudan kullanıcının fotoğraflarını etkilerdi. Önce gölge veri toplanacak.

## R54 — "Yeniden üret" büyük kafa hatası (16 Aralık, kullanıcı raporu)

**Belirti**: Yakın çekim selfie'de "Kişiyi baştan çiz → Yeniden üret" çıktısında baş
fotoğrafın çoğunu kaplayan dev bir kafa oldu. Tanı raporu: `browser-redraw-scales:
2.31,na,na,na,na,na`, `browser-redraw-choice: unmeasured`, `browser-redraw-chosen: 2`.

**Kök neden (iki hata üst üste)**
1. Motor (R47 bağlam kutusu): FLUX'a gönderilen bölge yüz boyutunun katlarıyla
   hesaplanıyordu; yakın çekim bir yüzde fotoğrafın ~%40 dışına taşıyor, taşan kısım
   kenar piksellerinin uzatılmasıyla dolduruluyordu. Model bu bulanık çerçevede başı
   2,3 kat büyük çizdi.
2. Tarayıcı (R46 seçimi): 1. aday 2,31× ölçüldü; diğer 5 adayda baş, arama bölgesi
   (eski yüzün 2,2 katı) dışına taştığı için **bulunamadı**. Kural "ölçülemeyen aday,
   ölçülen uygun aday yoksa kullanılır" idi → ölçülmemiş dev baş kimlik pekiştirmesine
   gitti. Yani "ölçülmedi" burada "çok büyük" demekti.

**Düzeltme**
- `generative_portrait.redraw_boxes`: bağlam kutusu fotoğrafın içine kaydırılır, sığmazsa
  fotoğraf boyutunda kesilir; baş kutusu bağlamın içinde kalır. Model yalnız gerçek
  piksel görür. Fotoğrafın içinde kalan kutular (14 Aralık padel) aynen korunur.
- `chooseRedrawCandidate`: ölçülmemiş baş **asla** pekiştirmeye gitmez.
- Baş ölçümü önce 2,2×, bulamazsa 4,5× genişlikte bölgede aranır.
- Reddedilen yeniden çizim geçmişe eklenir ama ekrandaki önceki sonucun yerine geçmez.
- Eski raporlarda (R54 öncesi) "ölçülmeyen baş kabul edildi" uyarısı gösterilir.
- Revizyon `portrait-quality-20261216-r54`, kabuk `retake-shell-v61`.

**Kanıt**: `tests/r54-redraw-head.test.js` (4), `tests/test_r54_redraw_context.py` (6) —
raporlanan ölçeklerle birebir senaryo. **GPU'da doğrulanmadı**: FLUX'un fotoğraf içi
bağlamla başı doğru boyutta çizip çizmediği gerçek bir çalıştırmayla görülmeli. Çizmezse
artık dev baş uygulanmaz; aday geçmişte "baş %… büyük" etiketiyle görünür.

**Bilinen sınır**: "Önerilen sonraki adım" bu selfie için baştan çizimi önermişti
(doğallık %86 < 85 eşiği değil, kimlik yetersiz). Yakın çekim, önden bir yüzde baştan
çizim yüz değiştirmeye göre risklidir; öneri kuralı gölge mod verisiyle (R53 profili:
yüz boyutu, poz) yeniden ayarlanacak.

## Canlı yayın yeniden açıldı (16 Aralık)

Kullanıcı onayıyla kendi bilgisayarında `node tools/firebase_hosting_storage.cjs prune --keep 2 --yes`
çalıştırıldı (eski Hosting sürümleri kalıcı silindi). Ardından "Retake verified hosting"
`expected_sha=f6674be` ile başlatıldı: deploy tamamlandı, canlı doğrulama `verified: true`,
0 uyuşmazlık, yayın parmak izi 191 dosya eşleşti. Bağımsız `curl` kontrolü: `sw.js`
`retake-shell-v61`; `head-references/IMG_5473–5486.jpeg`, `README.md`,
`reference-faces/README.md`, `RETAKE_PROGRESS.md` → 404. **Canlı site artık R54.**
Eski Git commit'lerindeki GPS hâlâ geçmişte duruyor (ayrı onay gerekiyor).

## R55 — motor tarafı baş ölçeği kapısı, öneri kuralı, sonucun korunması (Paket A)

**Neden**: R54 tarayıcıda dev başı reddediyordu, ama motor yine de adayı teslim ediyordu
(tek savunma hattı). 16 Aralık selfie raporu ayrıca yakın, önden ve büyük bir yüzde
"baştan çizimi dene" öneriyordu; bu fotoğraf tipinde yüz değiştirme kafayı zaten
fotoğraf ölçeğinde tutar.

**Yapılan**
- Motor (`generative_portrait.generate_and_verify`, yalnız yerel FLUX): her aday ile
  fotoğrafın aynı kırpımında ArcFace kimlik işçisi yüz kutusunu da döndürür
  (`faces: true`). Baş ölçeği = aday yüz yüksekliği / fotoğraf yüz yüksekliği; sınır
  0,85–1,15 (tarayıcıyla aynı). Fotoğraf yüzü ölçülürse **ölçülemeyen aday reddedilir**.
  Hiçbir aday geçmezse iş `head-size` hatasıyla biter, ekrandaki sonuç kalır.
  Fotoğraf yüzü ölçülemezse (eski işçi, hata) motor karar vermez, tarayıcı kapısı
  geçerli kalır ve rapor "ölçülmedi" der. Uzak sağlayıcılar etkilenmez.
- Yeni başlıklar: `X-Retake-Redraw-Engine-Scales`, `X-Retake-Redraw-Engine-Gate`,
  `X-Retake-Redraw-Output-Aspect` (FLUX çıktısının gönderilen boyuttan en-boy farkı —
  "çıktı gerilmesi" hipotezini ölçmek için). CORS listesine eklendi; tanı raporunda
  "Motor baş ölçeği kapısı" satırı.
- Öneri kuralı (`recommendNextStep`): R53 profili yüzü önden (`pose=frontal`) ve
  ≥300 px gösteriyorsa ya da tarayıcı girdiyi "ok" sayıyorsa baştan çizim önerilmez;
  kimlik/doğallık kısaysa onun yerine "Yeniden çizim önerilmiyor…" uyarısı görünür.
  Küçük, dönük, profil yüzlerde öneri aynen sürer.
- Sonucun korunması: yeniden çizim → kimlik pekiştirme zinciri hedef fotoğrafı
  değiştirdiği için geçmişi siliyordu; pekiştirme başarısız olur ya da yüz bulamazsa
  önceki fotoğraf, seçili yüz, bütün sonuçlar ve ekrandaki sonuç geri yüklenir.
  Diğer yollar denetlendi: yeniden çizim hatası (yeni `head-size` dahil), FaceFusion /
  FLUX / jüri hatası zaten `state.result`'ı koruyordu ("Önceki sonuç korunuyor").
- Revizyon `portrait-quality-20261216-r55`, kabuk `retake-shell-v62`.

**Güvenlik sınıfı**: "daha az uygulama" yönünde güvenlik düzeltmesi (§4.5 istisnası);
yeni karar yalnız baş ölçeği bozuk adayı düşürür.

**Kanıt**: `tests/test_r55_head_gate.py`, `tests/r55-next-step.test.js`,
`tests/r55-result-preservation.test.js` (gerçek rapor değerleriyle). **GPU'da
ölçülmedi**: FLUX çıktısının en-boy farkı ve motor kapısının gerçek adaylardaki ölçeği
kullanıcının PC'sinden gelecek tanı raporuyla görülecek. Rapor "Şu an bağlı motorun
kalite sürümü" = r55 göstermeden motorun güncellendiği varsayılmaz.

**Açık**: R54 hipotezleri (bağlam oranı, istem, çıktı gerilmesi, çözünürlük) bu
ölçümlerle ayrıştırılacak; benchmark iskeleti ve GPS geçmişi/özel kasa planı Paket A'nın
kalan işleri.

## R54'ün ilk gerçek GPU kanıtı (16 Aralık, kullanıcı raporu)

Koltukta oturan tam boy fotoğraf, Standart derinlik, "Yeniden üret" (2. deneme), motor
R54 (`f6674be`). Bağlam kutusu fotoğrafın içinde kaldı; yine de FLUX adayları baş
ölçeğini 1,35 · 1,51 · 2,04 · 1,14 · 1,15 · 1,35 çizdi. R54 tarayıcı kapısı 1,14 adayını
seçti (kimlik sırası 4.); pekiştirme sonrası kimlik kendi fotoğraf düzeyine göre %100,
doğallık 91,8 (kenar 79). Sonuçlar:
- Büyük baş yalnız kenar dolgusundan gelmiyor: FLUX.2 Klein bu fotoğrafta da 6 adayın
  4'ünde başı büyüttü (medyan ≈1,35). Kalan hipotezler: çıktı gerilmesi (R55
  `X-Retake-Redraw-Output-Aspect` ölçecek), referansların yakın plan olması, istem,
  çözünürlük.
- Kimlik kosinüsü baş büyüdükçe yükseldi (0,738 @1,35 → 0,628 @1,14): kimliğe göre sıralama
  yanlış ölçeği öne çıkarıyor. Kapı bu yüzden zorunlu.
- 1,14 sınıra (1,15) çok yakın; dar pay. Ölçek düzeltme (çizilen başı fotoğraf ölçeğine
  küçültme) kararı değiştireceği için önce gölge modda ölçülmeli.

## R55 araçları: yerel benchmark ve geçmiş konum denetimi (Paket A)

- `tools/quality_benchmark.py`: tanı raporundan anonim sayısal kayıt (beyaz liste,
  ölçülmeyen = `null`), JSONL kayıt dosyası kullanıcının özel klasöründe, iki revizyon
  karşılaştırması (3'ten az örnekte "yetersiz örnek"). Kullanım:
  `RETAKE_QUALITY_BENCHMARK.md`.
- `tools/history_location_audit.py`: geçmişteki GPS'li blob'ları salt okunur listeler;
  plan yalnız metin. 16 Aralık: 199 blob, 14 konumlu, HEAD'de 0.
- Testler: `tests/test_r55_quality_benchmark.py` (8), `tests/test_r55_history_audit.py` (2).
- Birleşti: PR #184 (`a22b9d9`).

## R54.1 — her commit'te CI (otomatik güncelleme takılması)

16 Aralık 14:41 raporunda `auto_update.last_result: ci-pending`. Neden: main yalnız belge
commit'leriyle bitiyordu; "Web quality" yol filtreli olduğu için bu commit'lerde koşu yoktu
ve güncelleyici yalnız kendi push koşusu başarılı olan main commit'ini kurar. Kod
commit'inden sonra belge commit'i gelirse PC kodu hiç almayabilirdi; ayrıca belge PR'larında
yayın koruyucusu (sır/GPS taraması) çalışmıyordu. Düzeltme: yol filtreleri kaldırıldı, her
PR ve main push'u test edilir. Yayın kümesi değişmediyse Hosting yeniden yüklenmez (tam
parmak izi karşılaştırması), kota kullanılmaz. Test: `tests/test_r54_1_ci_every_commit.py`.

## R56 — aşama süreleri ve kaynak ölçümü, yalnız rapor (Paket B, ilk adım)

| Alan | Değer |
| --- | --- |
| Kimlik / öncelik | B-1 / P0 |
| Bağımlılık | R55 (rapor biçimi, benchmark aracı) |
| Durum | kod + test tamam; PR #185 |
| Test | `tests/test_r56_job_telemetry.py` (sahte saat, sahte `nvidia-smi` çıktısı, hata → ölçülmedi, motor işine bağlantı, benchmark okuma), `tests/r56-telemetry.test.js` (rapor satırları, biçim dışı değerin reddi) |
| GPU durumu | **ölçülmedi**: gerçek GPU işinde ilk değerler kullanıcının R56 raporuyla gelecek |
| Güvenlik | başlıklarda kişisel veri yok: aşama adları, saniyeler, GPU model adı (güvenli karakterler), MB değerleri |
| Performans etkisi | ölçülmedi; tasarım gereği 2 sn'de bir `nvidia-smi` (5 sn zaman aşımı, Windows'ta pencere açmadan); `RETAKE_RESOURCE_SAMPLING=0` ile kapatılabilir |
| Karar etkisi | yok (yalnız rapor); hata işi bozmaz, `unmeasured` yazar |

- `tools/job_telemetry.py`: `StageClock` (aşama başına duvar saati süresi ve giriş
  sayısı, işe başlama beklemesi, toplam) ve `ResourceSampler` (arka plan iş parçacığı:
  `nvidia-smi` ile cihaz geneli VRAM ve GPU kullanımı, sistem RAM; tepe ve ortalama).
- Yeni başlıklar: `X-Retake-Stage-Timing: v1;identity=182.4x6;…;queue=0.0;total=643.1`,
  `X-Retake-Resources: v1;gpu=…;vram_total;vram_peak;vram_mean;util_mean;ram_total;ram_peak;samples;interval`
  veya `vram=unmeasured:<neden>`. Takas ve yeniden çizim işlerine eklendi; CORS'ta açık.
- Tanı raporu iki Türkçe satır ekler: "Aşama süreleri (motor ölçümü): …" ve
  "Kaynaklar (cihaz geneli, iş süresince, n örnek): …".
- Ölçülmeyenler, açıkça: model yükleme süresi aşama alt sürecinin içinde, ayrı
  ölçülmedi; VRAM işlem bazında değil cihaz genelidir (başka programlar da sayılır);
  RAM sistem genelidir. Yoğun kuyruk yok (motor meşgulken iş reddedilir), bu yüzden
  "bekleme" yalnız istekten işçinin başlamasına kadar geçen süredir.
- `tools/quality_benchmark.py` bu başlıkları okur (`engine_seconds`, `peak_vram_mb`,
  `peak_ram_mb`); kullanıcının kendi ölçümü verilirse o geçerlidir.
- Sürüm: `portrait-quality-20261216-r56`, kabuk `retake-shell-v63`.
- Paket B'nin kalanı (sonraki adımlar): GPU zamanlayıcı/OOM kurtarma, erken durdurma
  (gölge), Fast/Standard/Ultra/Max eğrileri. Hepsi R56 ölçümlerini bekler; ölçümsüz
  hız iddiası yok.

## R57 — /health'te GPU belleği ve son işin ölçümü (Paket B, ikinci adım)

| Alan | Değer |
| --- | --- |
| Kimlik / öncelik | B-2 / P1 |
| Durum | **canlıda** (PR #186, `d7392ae`; canlı doğrulama 158/158, 0 uyuşmazlık) |
| Test | `tests/test_r57_health_gpu.py` (15 sn önbellek, okuma yok/hata → `measured: false`, son iş değerleri), `tests/test_engine_server.py` (health alanları) |
| GPU durumu | **ölçülmedi** (gerçek değer kullanıcının tanı raporundaki "Motor durumu" bölümünde görünecek) |
| Karar etkisi | yok |

- `/health` iki alan ekler: `gpu` (cihaz geneli VRAM toplam/kullanılan/boş ve kullanım;
  `nvidia-smi` en çok 15 sn'de bir çağrılır) ve `last_job_telemetry` (son biten işin
  R56 kaynak satırı ve toplam süresi). Tanı raporunun "Motor durumu" bölümünde görünür.
- Sürüm `portrait-quality-20261216-r57`, kabuk `retake-shell-v64`.

## R58 — büyük yeniden çizilmiş başı fotoğraf ölçeğine küçültme deneyi (gölge; Paket C/I)

| Alan | Değer |
| --- | --- |
| Kimlik / öncelik | C-1 + I-1 / P0 |
| Bağımlılık | R55 motor baş ölçeği kapısı |
| Durum | kod + test tamam; **karar değiştirmez** (gölge, `RETAKE_REDRAW_RESCALE_SHADOW=0` kapatır) |
| Test | `tests/test_r58_rescale_shadow.py` (geometri, başlık, seçimin değişmediği, hata durumunda kanıtın korunması, /health), `tests/r58-rescale.test.js` |
| GPU durumu | **ölçülmedi — kullanıcının ayna fotoğrafıyla GPU doğrulaması bekliyor** |
| Güvenlik | kişisel görüntü depoya veya üçüncü tarafa gitmez; geçici klasörde kalır |
| Performans | adaylar arasında ölçek dışı olanlar için bir ek ArcFace çağrısı + aday başına iki doğallık ölçümü (CPU); süresi **ölçülmedi** |

Neden: 16 Aralık'taki üç R54 raporunda 18 yerel adaydan yalnız 4'ünün başı 0,85–1,15
aralığındaydı ve baş büyüdükçe kimlik puanı yükseliyordu (2,06× baş 0,787). FLUX başı
sistematik olarak büyütüyor, profilde daha çok. R55 kapısı bu adayları reddediyor;
R58 ise reddedilen büyük başın fotoğraf ölçeğine küçültülünce ne olacağını ölçer.

- Her ölçek dışı büyük baş (en çok 6), yüz merkezinin etrafında 1/ölçek oranında
  küçültülüp fotoğraftaki yüz merkezine yerleştirilir ve aynı yumuşak baş maskesiyle
  dokunulmamış fotoğrafa karıştırılır (büyük baştan hiçbir şey kalmaz).
- Aynı baş kırpımında üç ölçüt önce/sonra karşılaştırılır: baş ölçeği (anatomi),
  ArcFace kimliği ve R33 fotoğraf doğallığı (kenar, ten, gren, detay, ışık).
- `better` yalnız üçü birlikte iyiyse sayılır: ölçek sınıra döndü, kimlik bugün seçilen
  adaydan yüksek ve doğallık düşmedi. Tek ölçüte bakılmaz; ölçülemeyen doğallık iyi sayılmaz.
- Başlık `X-Retake-Redraw-Rescale-Shadow`; tanı raporunda "Küçültme deneyi (gölge,
  seçimi değiştirmez)" satırı. Bütün adaylar reddedilip sonuç teslim edilmediğinde de
  kanıt `/health` → `last_redraw_evidence` ile rapora ulaşır.
- Yöntem varsayılan değildir. Karar moduna almak için gerçek GPU raporlarında
  `better` sayısının ve görsel karşılaştırmanın kullanıcıyla birlikte değerlendirilmesi gerekir.
- Sürüm `portrait-quality-20261216-r58`, kabuk `retake-shell-v65`.

## R59 — tek ölçüte bağlı kalmayan aday seçimi (gölge; Paket C)

| Alan | Değer |
| --- | --- |
| Kimlik / öncelik | C-2 / P0 |
| Bağımlılık | R55 kapısı, R58 doğallık ölçümü |
| Durum | kod + test tamam; **karar değiştirmez** (gölge, `RETAKE_REDRAW_MULTI_METRIC_SHADOW=0` kapatır) |
| Test | `tests/test_r59_multi_metric.py`, `tests/r59-multi-metric.test.js` |
| GPU durumu | **ölçülmedi — ayna fotoğrafı raporu bekliyor** (R58 ile aynı rapor yeter) |
| Performans | teslim edilen aday başına bir doğallık ölçümü (CPU); süre **ölçülmedi** |

- Bugün kapıdan geçen adaylar arasında seçimi yalnız kimlik puanı yapıyor; 16 Aralık
  raporlarında kimlik başla birlikte büyüdüğü için sınırdaki (1,15'e yakın) baş avantajlı.
- R59, teslim edilen adaylar için üç ölçütü birlikte değerlendirir: 25 referans kimliği,
  baş ölçeğinin fotoğraftakine uzaklığı (büyük baş hiçbir zaman "daha iyi" sayılmaz) ve
  R33 doğallığı. Ağırlık uydurulmaz: başka bir aday tarafından her ölçütte geçilen aday
  elenir, kimliği en iyiden 0,03'ten fazla düşük aday seçilemez, kalanlar arasında sıra
  toplamı en düşük olan seçilir; eşitlikte kimlik karar verir. Ölçülmeyen ölçüt iyi sayılmaz, kullanılmaz.
- Başlık `X-Retake-Redraw-Multi-Metric`, rapor satırı "Çok ölçütlü seçim (gölge, seçimi
  değiştirmez …)": çok ölçütlü seçimin hangi aday olacağı ve bugünkü seçimle aynı olup olmadığı.
- Karar moduna alma ölçütü: birkaç gerçek GPU raporunda çok ölçütlü seçimin farklı olduğu
  durumlarda görsel karşılaştırma kullanıcıyla yapılmadan açılmaz.
- Sürüm `portrait-quality-20261216-r59`, kabuk `retake-shell-v66`.

## R148 — sürüm başına görsel karşılaştırma

- `tools/benchmark_catalog.py`: `visual_checks` (saç, ayrıntı kontrolü, baş kutusu dışı piksel, FLUX yeniden deneme), `summarize` içinde.
- `tools/retake_benchmark.py`: senaryo satırında ve iki çalışma karşılaştırmasında bu denetimler; gerileme bir kez sayılır.
- Test: `tests/test_r148_version_metrics.py` (4).

## R146 — entegrasyon denetimi

- `tests/test_r146_integration_audit.py` (7): okunan başlıklar açık, açılmayan başlıklar bilinçli listede, iş durumu ve `/health` alanları motorda, kabuk listesi tam ve dosyalar mevcut, her modül yükleniyor, web/motor sürümleri ve kabuk sürümleri eşleşiyor. Bulunan entegrasyon hatası yok.

## R145 — güvenilirlik matrisi

- `tools/retake_full_validation.py`: `RELIABILITY_CASES` (12 durum: koruma + test dosyası), `reliability_matrix(report, health)`; raporda `reliability` alanı ve "[Güvenilirlik]" bölümü.
- Test: `tests/test_r145_reliability_matrix.py` (4).

## R144 — güncellemede düşük disk

- `tools/retake_auto_update.py`: `UPDATE_MIN_FREE_MB = 1024`, `disk_free_mb`, yeni karar `low-disk` (güncel değilse ve disk azsa, betik çalışmadan).
- `tools/retake_doctor.py` ve `src/engine-status.js`: `low-disk` Türkçe etiketi. Kabuk v139.
- Test: `tests/test_r144_update_low_disk.py` (4).

## R143 — model bütünlüğü

- Yeni `tools/model_integrity.py` (`crc32_file`, `model_integrity`, `public_summary`, `BackgroundModelCheck`); `retake_full_validation.py` bunu kullanır.
- Motor: `start_model_integrity_check` (2 dk gecikme, yalnız boştayken, tek geçiş), `/health` → `model_integrity`. Kalite hattı r135.
- Web: durum merkezinde "Modeller" satırı (`describeModels`). Kabuk v138.
- Test: `tests/test_r143_model_integrity.py` (5), `tests/r143-model-row.test.js` (1).

## R142 — yarım kalan iş

- `src/job-delivery.js`: `pendingJobRecord`, `parsePendingJob` (2 saat sınırı), `orphanJobState`.
- `app.js`: `waitForEngineJob` iş kimliğini bekleme süresince hatırlar (`try/finally`); `beforeunload` uyarısı; açılışta `checkOrphanJob` → not ve "Motordaki işi durdur". Kabuk v137.
- Test: `tests/r142-orphan-job.test.js` (4).

## R141 — düşük disk koruması

- Motor: `min_free_disk_mb`, `free_disk_mb`, `low_disk_refusal`; `/api/face-swap` ve `/api/generate` GPU kilidinden önce 507 döner; `/health` → `disk_free_mb`, `disk_min_mb`. Kalite hattı r134.
- Web: durum merkezinde "Disk" satırı (`describeDisk`). Kabuk v136.
- Test: `tests/test_r141_low_disk.py` (5), `tests/r141-disk-row.test.js` (1).

## R140 — kalite kontrol merkezi

- `src/qc-centre.js`: seçili görünüm için on kontrol (kimlik, maske dışı, bölgesel ayrıntı, doğallık, ten/renk, saç, aksesuar kalıntısı, süre, GPU/bellek, kalite paketi) ve özet sayıları. Ağ ve DOM yok.
- `index.html`/`app.js`/`styles.css`: sonuç araçlarında açılır "Kalite kontrol" bölümü. Kabuk v135.
- Test: `tests/r140-qc-centre.test.js` (5).

## R139 — motor ve GPU durum merkezi

- `src/engine-status.js`: `/health` → Türkçe satırlar (CUDA, kalite paketi uyumu, otomatik güncelleme kararları, GPU VRAM, meşguliyet, son iş, deneysel bayraklar, sonuç kurtarma, kişisel model). Ağ ve DOM yok.
- `index.html`/`app.js`/`styles.css`: motor kartı altında açılır durum bölümü, "Yenile". Kabuk v134.
- Test: `tests/r139-engine-centre.test.js` (5); otomatik güncelleme karar listesinin motorla eşleştiği testle denetlenir.

## R138 — bölgesel düzeltme fırçası

- `src/touch-up.js`: fırça darbesi doğrulama, geri al/yinele geçmişi (en çok 200 darbe), yumuşak fırça maskesi, maske büyütme, birleştirme, orijinale dönen payın ölçümü, klavye kısayolları. Ağ çağrısı yok.
- `index.html`/`app.js`/`styles.css`: "Düzelt" düğmesi ve düzeltme penceresi; kaydetme yeni görünüm ekler (kaynak korunur); yeniden çizilmiş fotoğrafta düğme gizli. Kabuk v133.
- Test: `tests/r138-touch-up.test.js` (7).

## R137 — iş iptali

- Motor: `JobCancelled` (BaseException), `raise_if_cancelled`, `mark_cancelled`; `run_job` ve `run_generative_job` geri çağrılarında güvenli nokta kontrolü; `POST /api/jobs/<id>/cancel` (`_cancel_job`, eşleştirme arkasında); iş durumunda `cancel_requested`/`cancelled`; `/health` → `job_cancel: true`. Kalite hattı r133.
- Web: `cancelState`, `readJobStatus` iptali ayırır; bekleme ekranında "İptal et" (onaylı); hata başlıkları iptali sakin gösterir. Kabuk v132.
- Testler: `tests/test_r137_job_cancel.py` (7), `tests/r137-job-cancel.test.js` (3).

## R136 — isteğe bağlı kalıcı görünüm geçmişi

- `src/result-history.js` (yeni): `historyRecord`, `fitsHistoryBudget`, `isHistoryRecord`, `describeSavedHistory`, `saveHistory`/`loadHistory`/`clearHistory` (IndexedDB, tek kayıt).
- `index.html`: "Görünüm geçmişini bu cihazda sakla" bölümü (varsayılan kapalı seçenek, geri yükle, kaydı sil).
- `app.js`: `initializeHistoryKeeper`, gecikmeli kayıt (`scheduleHistorySave`), onaylı geri yükleme (`restoreShownResults` mesaj alır), onaylı silme; favori simgesi ♥.
- `sw.js`: modül önbellekte, kabuk v131.
- Testler: `tests/r136-saved-history.test.js` (4); R135 testi ♥ simgesine göre güncellendi. Motor değişmedi (r132).

## R135 — adayları yan yana karşılaştırma

- `src/studio.js`: `compareChoices`, `resolveCompareBase`, `inspectorStrength`, L kısayolu.
- `index.html`: `#inspectorBase` seçimi, `#inspectorLayout`, `#inspectorSide` iki panel, `#inspectorNote`.
- `app.js`: ortak görünüm tüm panellere uygulanır (`bindInspectorSurface`), pencere sonucu seçilen güçte gösterir.
- Testler: `tests/r135-candidate-compare.test.js` (4). Motor değişmedi (r132), web v130.

## R134 — sonuç inceleme penceresi

- `src/studio.js` (yeni): `clampView`, `zoomAt`, `panBy`, `resetView`, `zoomLabel`, `stepIndex`, `inspectorAction`, `evictionIndex`.
- `index.html`: "İncele" ve "☆ Favori" düğmeleri, `#inspectorDialog` (yakınlaştırma, önce/sonra, tam ekran, önceki/sonraki).
- `app.js`: inceleme penceresi bağlantısı (tekerlek, çift tık, sürükleme, sıkıştırma, klavye), favori işareti, geçmiş tahliyesi `evictionIndex` ile.
- `styles.css`: pencere ve tam ekran düzeni; `sw.js`: `src/studio.js` önbellekte, kabuk v129.
- Testler: `tests/r134-result-inspector.test.js` (5). Motor değişmedi (r132), web v129.

## R133 — kalibrasyonda bağımsız test ve yedekli sıfırlama

- `tools/ultra_calibration.py`: her beşinci iş bağımsız test (`HOLDOUT_EVERY`), `holdout_status`, `holdout_header`, `CalibrationStore.holdout`; `reset` artık tarihli yedek bırakır (en yeni 3).
- Motor: `X-Retake-Calibration-Holdout` (gölge), `POST /api/calibration/reset` (eşleştirme + boşta motor).
- Doğrulama aracı: "[Kalibrasyon]" bölümü, `--reset-calibration` / `-KalibrasyonuSifirla`.
- Web: `describeCalibrationHoldout` tanı satırı.
- Testler: `tests/test_r133_calibration_holdout.py` (6) + `tests/r133-calibration-holdout.test.js` (2); iki eski öğrenme testi bağımsız test işine göre güncellendi. Motor r132, web v128.

## R132 — uçtan uca karşılaştırmada çalışma koşulları

- `tools/benchmark_catalog.py`: `run_conditions`, `condition_changes`, `flags_line`.
- `tools/retake_benchmark.py`: `run.json` → `conditions` (tohumlar dahil); rapor bayrak satırı; `karsilastir` koşul farkları.
- `tools/retake_full_validation.py`: `compare_runs` önce koşul farklarını yazar.
- Testler: `tests/test_r132_run_conditions.py` (4). İptal/devam/sabitleme mevcut testlerle (R105, R116) doğrulandı. GPU çalıştırması yok.

## R131 — GPU süre dağılımı ölçümü

- `tools/benchmark_catalog.py`: `stage_seconds`; `summarize` artık `stages` döndürür.
- `tools/retake_full_validation.py`: `performance_profile`, `stage_deltas`, `performance_lines`; rapor bölümleri ve 27 dakikalık iş için kullanıcı adımı.
- Testler: `tests/test_r131_gpu_timing.py` (8). Gerçek GPU ölçümü kullanıcıda; hız iddiası yok.

## R130 — düzenleme yolları haritası

- Yeni `tools/model_orchestrator.py` (`paths`, `summary`): yedi yol, her biri kullanılabilirlik, varsayılan, dışarı gönderim, ücret ve `calibrated=false` ile.
- Motor `/health` → `orchestration`; doğrulama aracı `orchestration_paths` ve "[Düzenleme yolları]".
- Web: `describeOrchestration` tanı raporunda; etiketler sabit, yanıttaki metin kullanılmaz.
- Testler: `tests/test_r130_orchestration.py` (6) + `tests/r130-orchestration.test.js` (2). Yönlendirme değişmedi.

## R129 — bölge bazlı öz düzeltme

- `tools/self_correction.py`: `regions_enabled`, `budget_seconds`, `executable_retries`, `side_regressed`, `regions_run_header`, `SIDE_CHECK`.
- Motor: R119 bloğu bölge döngüsüne çevrildi; her turdan önce bütçe, uygulamadan önce komşu ölçüm (bakış / dudak tonu); `/health` ayarları.
- Web: `describeSelfCorrectionRun` yeni biçimi ve eski R119 biçimini okur.
- Testler: `tests/test_r129_region_self_correction.py` (9) + `tests/r129-region-self-correction.test.js` (2). Gerçek GPU ölçümü yok.

## R128 — ifade kilidi ve onarımların kimlik etkisi

- Motor: `restoration_identity_header`, `X-Retake-Restoration-Identity` (ağız, göz, bakış, dudak, sakal, öz düzeltme); `mouthState` ayrıştırma (geçersiz → bilinmiyor); `/health` `expression_lock`.
- `tools/generative_portrait.py`: `expression_lock_enabled`, `expression_clause`, `expression_lock_header`, `X-Retake-Redraw-Expression-Lock`; bayrak kapalıyken istem aynı.
- Web: `mouthStateFromRatio`, yerel yeniden çizim isteğinde `mouthState`; `describeRestorationIdentity`, `describeExpressionLock`. Doğrulama aracı bayrağı listeler.
- Testler: `tests/test_r128_expression_restoration.py` (8) + `tests/r128-expression.test.js` (3). Gerçek GPU ölçümü yok.

## R127 — gözlük kalıntısı ikinci bakışı

- `src/generative.js`: `eyewearResidue` (kaldır: kalıntı olası / belirgin çizgi yok / belirsiz / ölçülemedi; koru-otomatik: yarım kalmış çerçeve), `describeEyewearResidue`, `eyewearResidueDiagnostic`.
- `app.js`: yeniden çizim adaylarının etiketi, sonuç bildirimi ve tanı satırı; aday seçimi değişmedi.
- `src/diagnostics.js`: `describeEyewearResidueDiagnostic`. Kabuk v124 (motor değişmedi, r128).
- Testler: `tests/r127-eyewear-residue.test.js` (5). Gerçek fotoğraf/GPU ölçümü yok.

## R126 — saç uyumu ölçümü

- Yeni `tools/hair_match.py`: saç çizgisi bandı + şakaklar; tenden göreli açıklık, renk ve yoğunluk; referans yayılımına göre karar, en az 5 referans.
- ArcFace işçisi referans yüz kutularını rapora ekler (`reference_boxes`); önbellekteki eski rapor "ölçülmedi" verir, hata vermez.
- Motor: `X-Retake-Hair-Match` (CORS açık), ölçüm hatası işi bozmaz. Yöntem seçimi değişmedi.
- Web: `describeHairMatch` tanı satırı, yüz değiştirme sonrası `hairRedrawAdvice` önerisi; yöntem açıklamaları üç kapsamı adlandırır.
- Testler: `tests/test_r126_hair_match.py` (11) + `tests/r126-hair-match.test.js` (4). Gerçek GPU ölçümü yok.

## R125 — fotoğrafa göre referans kalitesi

- Yeni `tools/reference_quality.py`: netlik, parlaklık, kırpılma, hedefle ışık farkı; `dynamic_weights` ve `reference_quality_header`.
- Motor: ölçüm havuz planından önce, hata işi bozmaz; `RETAKE_REFERENCE_WEIGHTS` bayrağı (kapalı), `/health` `reference_weights`.
- Web: `describeReferenceQuality` Türkçe satır. Doğrulama aracı bayrağı listeler.
- Testler: `tests/test_r125_reference_quality.py` (10) + JS testi. Gerçek GPU ölçümü yok.

## R132 (ön adım) — tek komutluk tam doğrulama

- Yeni: `tools/retake_full_validation.py` + `.ps1` (doktor kontrolleri yeniden kullanılır; sürüm katmanları, GPU, model CRC32, katalog, bayraklar, isteğe bağlı senaryo çalıştırma, önceki raporla karşılaştırma).
- Katalog 8 → 21 senaryo (Python `SCENARIOS` ve web `BENCHMARK_SCENARIOS` aynı; test eşleşmeyi doğrular).
- Yeni belgeler: `RETAKE_BENCHMARK.md`, `RETAKE_QUALITY_REPORT.md`, `RETAKE_KNOWN_ISSUES.md`; `RELEASE_STATUS`, `ARCHITECTURE`, `MODEL_REGISTRY` gerçek duruma göre güncellendi.
- Testler: `tests/test_r132_full_validation.py` (14). Gerçek GPU ölçümü yok; araç kullanıcının PC'sinde çalışacak.

## R124 — önce anatomi seçimi ve kimlik yöntemi raporu (isteğe bağlı)

**Neden:** R115 programı §10 ve §19.10: kimlik yöntemini fotoğrafa göre seçme; kimlik puanı
uğruna anatomiyi feda etmeme.

**Denetim:** Ultra seçici (`prefer_ultra_candidate`) kimlik öncelikli; R106 anatomi kusurlarını
ve "dengeli" seçimi yalnız raporluyor. Takas modeli varyanta göre sırayla HyperSwap/AlphaFace.

**Yapılan:**
- `tools/identity_method.py`: `anatomy_preference`, seçici sarmalayıcı `AnatomyFirst` (değişen
  kararları sayar), rapor `identity_method_header`.
- Motor: `run_ultra_search` içinde beş seçim noktası `prefer_candidate`; bayrak kapalıyken aynı
  fonksiyon. Başlıklar `X-Retake-Anatomy-First`, `X-Retake-Identity-Method`; sağlıkta
  `anatomy_first`; web tanısı.
- Varsayılan kapalı; bayrak yokken seçim birebir aynı. Revizyon r125, kabuk v120.

**Ölçülmedi:** gerçek işlerde seçim değişikliği sıklığı ve kimlik maliyeti. Laboratuvarda A/B gerekli.

## R123 — sahneye uyarlanmış ten tonu (isteğe bağlı)

**Neden:** R115 programı §12 ve §19.9: sahneye göre bölgesel renk uyarlaması; bütün fotoğrafı
yeniden renklendirmeme.

**Denetim:** R100 ton adımı tek ayarla çalışıyor; R110 sahne profili (`low-light`, `high-key`,
`colour-cast`, `colour-near-face`) yalnız raporda "şu ayar seçilirdi" diyordu.

**Yapılan:**
- `photo_naturalness.scene_tone_settings`: R110 profilinden ayar; yüz yanında renk → atla,
  loş/parlak → küçük adım, sahne renk tonu → tam eşleme, ölçülemeyen sahne → operatör ayarı.
- Motor: `RETAKE_SCENE_TONE=1` ise ton adımı bu ayarla çalışır veya atlanır (`scene-skip`).
  Ton adımının kendisi değişmedi: yalnız yüz teni, `measured_finish` kapıları. Başlık
  `X-Retake-Scene-Tone`, sağlıkta `scene_tone`, web tanısı; R110 `tone_now` gerçek ayarı yazar.
- Varsayılan kapalı; bayrak yokken davranış birebir aynı. Revizyon r124, kabuk v119.

**Ölçülmedi:** gerçek sahnelerde kabul oranı ve profil eşikleri. Laboratuvarda A/B gerekli.

## R122 — sakal onarımı (isteğe bağlı)

**Neden:** R115 programı §9 ve §19.8: "Koyu ve düz bir renk yaması oluşturarak sakal
benzerliğini yapay biçimde artırma."

**Denetim:** birleştirmede `match_beard` sakalı profile doğru koyulaştırıyor (çıplak tene de %25
ağırlıkla). R109 teslim edilen sakalı ölçüyor ama yalnız raporluyordu.

**Yapılan:**
- `retake_appearance.beard_repair_candidate`: yalnız `beard-lighter`; ağırlık yalnız kıl
  benzerliği (çıplak tene taban ağırlık yok), yalnız L kanalı; `beard-smoothed` varsa
  `texture-lost`, alt yüzü düzleştiren öneri `flat-risk`. `beard_gap` kazanç ölçüsü.
- Motor: dudak adımından sonra, `RETAKE_BEARD_REPAIR=1` ise `measured_finish` kapılarıyla. Başlık
  `X-Retake-Beard-Repair`, sağlıkta `beard_repair`, web tanısı. R113 planına eklendi; bilerek
  reddedilen durumlar tekrar denenmez.
- Varsayılan kapalı; bayrak yokken davranış birebir aynı. Revizyon r123, kabuk v118.

**Ölçülmedi:** gerçek fotoğraflarda kabul oranı, kirli sakal. Laboratuvarda A/B gerekli.

## R121 — dudak ve diş tonu onarımı (isteğe bağlı)

**Neden:** R115 programı §8 ve §19.7: "Orijinal fotoğrafta açık olan ağzı yapay biçimde
kapatma. Görünmeyen dişleri gereksiz yere üretme."

**Denetim:** ağız açıklığı zaten R27/R98 ile korunuyor. R108 dudak ve diş tonunu tene göre
ölçüyor ama yalnız raporluyordu. Diş ölçümü, fotoğrafta dişler görünmüyorsa "hidden" diyor.

**Yapılan:**
- `fine_features.lip_tone_candidate`: R108 işaretleri varsa dudak çizgisi içinde kanal başına
  sınırlı kazanç (±%20); diş işareti yalnız fotoğrafta görünen dişlerde. `lip_tone_deviation`
  kazanç ölçüsü.
- Motor: bakış adımından sonra, `RETAKE_LIP_REPAIR=1` ise `measured_finish` kapılarıyla. Başlık
  `X-Retake-Lip-Repair`, sağlıkta `lip_repair`, web tanısı.
- R113 gölge planı dudak/diş kusurlarını yeni adıma bağladı.
- Varsayılan kapalı; bayrak yokken davranış birebir aynı. Revizyon r122, kabuk v117.

**Ölçülmedi:** gerçek fotoğraflarda kabul oranı, ruj, sakal kenarı. Laboratuvarda A/B gerekli.

## R120 — bakış onarımı (isteğe bağlı)

**Neden:** R115 programı §7 ve §19.6: "Gözün anatomisini bozma. Orijinal fotoğraftaki bakış
yönünü koru."

**Denetim:** R107 bakış kaymasını göz genişliği cinsinden ölçüyor, yalnız rapor. R44 göz adımı
kapak kapanmasını onarıyor ama bakışı görmüyor. İrisi çizen veya kaydıran bir yöntem anatomiyi
bozabilir; fotoğrafın kendi göz içi ise doğru yönü zaten taşıyor.

**Yapılan:**
- `fine_features.gaze_restore_candidate`: kaymış göz için fotoğrafın göz içini (yalnız açıklık
  çizgisinin içi, yumuşak kenar, swap matte'i ile sınırlı) öneri olarak kurar. Hiza, iris
  dışlanarak kapak ve çevre tenden ölçülür; tüm göz kaymışsa veya korelasyon zayıfsa öneri yok.
- `gaze_shift_amount`: kazanç ölçüsü (bakış kaymasındaki azalma).
- Motor: göz adımından sonra, `RETAKE_GAZE_REPAIR=1` ise `measured_finish` ile aynı kapılardan
  geçer. Başlık `X-Retake-Gaze-Repair`, sağlıkta `gaze_repair`. Web tanısı R119 ek turunu da artık
  Türkçe yazıyor.
- R113 gölge planı bakış kusurunu yeni adıma bağladı.
- Varsayılan kapalı; bayrak yokken davranış birebir aynı. Revizyon r121, kabuk v116.

**Ölçülmedi:** gerçek fotoğraflarda kabul oranı, gözlük/yansıma, 0,12 eşiği. Laboratuvarda
bayrak açık/kapalı A/B ile karşılaştırılmalı.

## R119 — öz düzeltme 3.0 yürütücüsü (isteğe bağlı)

**Neden:** R115 programı §6 ve §19.5: plan değil, bütçeli ve döngüsüz gerçek bir ek onarım turu.

**Denetim:** R113 kusurları ve önerilen ek turu yalnız raporluyordu. Onarım adımlarının
ikisinin (göz, ağız) ölçülmüş alternatif tetikleyicisi zaten var (R97, R98) ama yalnız ortam
bayrağıyla, her işte açılıp kapanıyordu. Ten, gren ve doku için ikinci bir tetikleyici yok.

**Yapılan:**
- `tools/self_correction.py`: `executor_enabled`, `executable_retry` (yalnız göz/ağız, yalnız
  tetikleyicisi kaçırmış veya hiç denenmemiş, en çok bir), `run_header`.
- Motor: göz adımından sonra, ince ayrıntılardan önce; bayrak açıksa ve yüz noktaları varsa plan
  kurulur, seçilen adım güçlü tetikleyiciyle yeniden önerilir ve `measured_finish` ile aynı
  kapılardan geçer. Yalnız kazanan uygulanır; kimlik tabanı ve görsel ilerleme ilk turdaki gibi
  güncellenir. Yeni başlık `X-Retake-Self-Correction-Run`, sağlıkta `self_correction_executor`.
- Varsayılan kapalı; bayrak yokken davranış birebir aynı. Revizyon r120, kabuk v115.

**Ölçülmedi:** gerçek fotoğraflarda kabul oranı, ek süre, kapıların yakalamadığı yeni kusur.
Laboratuvarda bayrak açık/kapalı A/B ile karşılaştırılmalı.

## R118 — kalıcı gerçekçilik işçisi ve model yaşam döngüsü (isteğe bağlı)

**Neden:** R115 programı §3: modeli bir kez yükle, oturumu yeniden kullan, VRAM bütçesi,
sızıntı kontrolü, çökme kurtarma, süre sınırı ve süreç tabanlı geri dönüş.

**Denetim:** ArcFace ölçümü zaten kalıcı bir sunucuda (v25). Difüzyon gerçekçilik işçisi ise her
finalistte yeni süreçle açılıyor, modelleri her seferinde baştan yüklüyordu. FLUX işçisi bu
paketin dışında bırakıldı (başka bir çalışmanın alanı).

**Yapılan:**
- `retake_realism_worker.py`: işleme gövdesi `render_request(args, cache)` oldu; tek seferlik
  çalışma aynen sürüyor. `--serve` modu hazır satırı yazar, her JSON isteğine kimliğiyle bir rapor
  döner, hatalı istekte kapanmaz; raporda yükleme/yeniden kullanım sayısı ve bellek bilgisi var.
- Yeni `tools/realism_service.py`: `PersistentRealismWorker` (başlatma, istek, süre sınırı,
  çökmede tek seferlik sürece geri dönüş, iki hatada kapanma, bellek büyümesi ve düşük boş bellekte
  yeniden başlatma, kapatma).
- Motor: `RETAKE_PERSISTENT_REALISM=1` olduğunda işin ilk finalistinde işçi açılır; rapor aynı
  doğrulamadan geçer. İş sonunda ve `cleanup_after_job` içinde kapatılır. Yeni başlık
  `X-Retake-Realism-Persistent`, sağlıkta `persistent_realism`.
- Varsayılan kapalı; bayrak yokken davranış birebir aynı. Revizyon r119, kabuk v114.

**Ölçülmedi:** gerçek GPU'da süre kazancı, ArcFace sunucusuyla birlikte VRAM, sızıntı eşiklerinin
uygunluğu. Bayrağın açılması gerçek GPU karşılaştırmasından sonra önerilecek.

## R117 — Ultra aramayı en iyi adayı koruyarak erken bitirme

**Neden:** R115 programı §4 ve §19.2: benchmark ve uzun işler adaylar kaybolmadan güvenle
iptal edilebilmeli.

**Denetim:** motorda iş iptali yoktu. Laboratuvarda Ctrl+C yalnız istemciyi durduruyor, motor
Ultra aramayı (Derin/En yüksek'te uzun sürebilir) sonuna kadar sürdürüyordu. Web arayüzünde de
beklemeyi kısaltmanın yolu yoktu; sekmeyi kapatmak işi durdurmuyordu.

**Yapılan:**
- Motor: `run_ultra_search(..., should_finish=...)`. Istek varsa ızgara (en az bir doğrulanmış
  aday sonrası), iyileştirme, ek finalist döngüleri ve asgari süre beklemesi bir sonraki güvenli
  noktada durur. En iyi doğrulanmış aday seçilir; kimlik sınırı, gerçekçilik ve teslim kontrolleri
  değişmeden çalışır. Kontrol hata verirse istek yokmuş gibi devam edilir.
- `POST /api/jobs/<id>/finish`: köken ve eşleştirme denetimi sonrası yalnız sıradaki veya çalışan
  Ultra işinde işaret koyar (202). Yeniden çizim, referans portresi ve biten iş 409, bilinmeyen 404.
- İş durumu `finish_requested` alanını, sağlık `early_finish: true` bilgisini verir. Yeni başlık
  `X-Retake-Early-Finish` (CORS listesinde), arama durma nedeni `user-finish`.
- Web: bekleme ekranında "Şimdi bitir" düğmesi; yalnız motor alanı bildirdiğinde görünür, motor
  isteği kabul edince "Bitirme istendi" olur, ulaşmazsa iş kendi süresinde sürer.
- Laboratuvar: Ctrl+C'de motora o anki aramayı bitirmesi söylenir (yalnız yüz değiştirme);
  senaryo `cancelled` olarak kalır, `-Devam` ile sürdürülür.
- Revizyon r118, kabuk v113.

**Ölçülmedi:** gerçek GPU'da erken bitirmenin süre kazancı, kalitesi ve kullanıcı deneyimi.
Kayıtlı adayların yeniden üretimsiz çevrimdışı ölçümü ayrı paket.

## R116 — test laboratuvarında motor sürümü sabitleme ve otomatik güncellemeyi bekletme

**Neden:** R115 programı §4: benchmark başında motor sürümünü sabitle, otomatik güncelleme
sonuçları karıştırmasın; iptal ve yeniden başlatmada sonuç kaybolmasın.

**Denetim:** otomatik güncelleme yalnız motorun `busy` durumuna bakıyordu. Laboratuvar
senaryolar arasında motoru boşta bıraktığı için güncelleme çalışmanın ortasında kurulabiliyor,
aynı çalışmada iki sürüm karışabiliyordu. `--devam` da yeni sürümdeki motorla eski çalışmayı
sürdürüyordu; rapor yalnız sonradan "üreten motor" farkını gösteriyordu.

**Yapılan:**
- `benchmark_catalog`: `write_hold`, `read_hold`, `clear_hold`. Dosya yalnız çalışma kimliği,
  sabitlenen sürüm ve son yaşam sinyali zamanını içerir; 45 dakika güncellenmezse geçersiz sayılır.
- `retake_benchmark`: çalışma başında sürüm sabitlenir, dosya her senaryoda ve iş beklenirken
  dakikada bir tazelenir, çalışma bitince, iptalde veya hatada silinir. Her senaryodan önce motor
  sürümü okunur; farklıysa senaryo `version-changed` olarak kaydedilir ve çalışma durur (sonuçlar
  korunur, rapor yazılır). Sürüm okunamazsa bunu açıkça söyler.
- `retake_auto_update`: taze dosya varken `benchmark-running` kararıyla kurulumu erteler (hem
  ilk kontrolde hem meşgul bekleme sonrasında). `retake_doctor` bu kararı Türkçe açıklar.
- Motor ve web dosyası değişmedi; revizyon r117, kabuk v112 aynı.

**Ölçülmedi:** Windows Görev Zamanlayıcı ile gerçek bir çalışma sırasında güncelleme çakışması.
Motordaki iş iptali henüz yok (R117).

## R115 — FLUX destekli test kataloğu (yerel yeniden çizim kaydı ve yeniden oynatma)

**Neden:** R115 programı §4 ve §19.1: yerel FLUX yeniden çizim işleri test kataloğuna
kaydedilemiyordu; laboratuvar yalnız yüz değiştirmeyi yeniden oynatabiliyordu.

**Denetim:** kayıt yalnız `/api/face-swap` isteğinde yapılıyordu. `/api/generate` gövdeyi
doğrudan ayrıştırıyor ve saklamıyordu; web uygulaması yeniden çizim isteğine senaryo
göndermiyordu; `retake_benchmark.py` yalnız `/api/face-swap` uç noktasına izin veriyordu.

**Yapılan:**
- Katalog: kayıt türü (`swap`, `redraw`). Aynı senaryoda iki tür yan yana durur; yeni kayıt
  yalnız aynı türdeki eskisinin yerine geçer. 2 GB sınırı iki türü birlikte sayar. Türü
  yazmayan eski kayıtlar yüz değiştirme kaydı olarak okunur.
- Motor: `/api/generate` isteğinde `benchmarkCase` yalnız sağlayıcı `local` ve kalibrasyon
  varyantı yokken kabul edilir; istek baytları aynen kaydedilir, yeniden oynatma başlığıyla
  gelen istek kaydedilmez, kayıt hatası işi durdurmaz. Sağlık: `benchmark_redraw`,
  `benchmark_redraw_cases`.
- Test aracı: `calistir --tur cizim` kaydı `/api/generate` üzerinden aynen oynatır, sonucun
  `X-Retake-Edit-Mode: generative` olduğunu doğrular, PNG'yi `<senaryo>-cizim.png` olarak saklar,
  R55 kaydına `<senaryo>-cizim` adıyla ekler. `--devam` çalışmanın türünü korur. Yeniden
  oynatma yerel FLUX olmayan veya onaysız bir kaydı reddeder.
- Web: "Test kataloğuna kaydet" seçimi yerel FLUX yeniden çiziminde de gönderilir (motor
  destekliyorsa), seçim tek kullanımlıktır; liste hangi türlerin kayıtlı olduğunu yazar.
- Revizyon r117, kabuk v112.

**Ölçülmedi:** gerçek GPU'da yeniden çizim yeniden oynatması. Raporda yalnız motorun ürettiği en
iyi aday var; tarayıcıdaki baş ölçeği seçimi (R46) ve yerel çözünürlükte yerleştirme (R69)
yeniden oynatmada çalışmaz.

## R114 — akıllı kalite profilleri: adaptif bitirme seçeneği (isteğe bağlı, varsayılan kapalı)

**Neden:** programın §13 maddesi: sabit tur sayısı yerine kalite kazanımı ve kaynak bütçesi
kullan; kullanıcının seçtiği profilin anlamını izinsiz değiştirme; uygunsa ayrı seçenek ekle.

**Denetim:** Standart/Derin/En yüksek sabit grid bütçeleriyle çalışıyor. R102 kazanım kuralı
(son turlar kimlik ve doğallıkta anlamlı kazanım getirmezse dur, en iyi adayı koru) yalnız
`RETAKE_ADAPTIVE_ROUNDS=1` ortam değişkeniyle açılabiliyordu; web'den seçilemiyordu.

**Yapılan:**
- Motor: yeni istek alanı `adaptiveProfile` (true/false, varsayılan false). Yalnız Derin ve En
  yüksekte, öz-test, doğrudan portre, yeniden çizim pekiştirmesi, NVIDIA jüri ve OpenAI portre
  dışında geçerli; Standart'ta yok sayılır. Açıkken o iş için R102 kuralı karar modunda çalışır.
  Başlık `X-Retake-Adaptive-Profile` (`off`, `on;stopped=yes|no`), sağlık alanı `adaptive_profile`.
- Web: kalite derinliğinin altında ayrı "Adaptif bitirme (deneysel)" kutusu; yalnız motor
  destekliyorsa, yerel motorda ve Derin/En yüksek seçiliyken görünür, her açılışta kapalı başlar.
  Rapor satırı durdurmanın olup olmadığını söyler; laboratuvar satırı da okur.
- Revizyon r116, kabuk v111.

**Ölçülmedi:** gerçek GPU'da ne kadar süre kazandırdığı ve kaliteyi düşürüp düşürmediği. Bu
yüzden varsayılan kapalı; laboratuvarda aynı senaryo açık/kapalı karşılaştırılınca karar verilir.

## R113 — öz düzeltme döngüsü: kalan kusurlar ve ek tur planı (gölge)

**Neden:** programın öz düzeltme maddesi (§8): analiz → kusur → yöntem → yeni aday → yeniden ölç
→ iyileştiyse kabul, kötüleştiyse geri dön.

**Denetim:** bu döngü bitirme zincirinde zaten var. Doku, gren, ten tonu, ağız ve göz adımları
yalnız yüz bölgesinde aday üretir, ölçer, kimlik tabanı ve görsel/detay kapılarından geçerse kabul
eder; geçmezse önceki görüntü kalır. Eksik olan: zincir tek tur, her adımın kendi tetikleyicisi
var ve yeni ölçümler (R97 göz yüksekliği, R98 ağız, R100 ton, R107 bakış, R108 dudak, R109 sakal)
zincirden sonra kusur görse bile hiçbir adım yeniden bakmıyor.

**Yapılan:**
- `tools/self_correction.py`: teslim edilen sonuçtaki her R106 uyarısı için mevcut onarım adımı ve
  adımın durumu sınıflanır: onarıldı ama hâlâ uyarı, denendi-doğrulanamadı, çalışmadı, kusuru
  görmedi, ölçemedi, yöntem yok. Çalışmamış veya kusuru görmemiş adımlar için en fazla bir ek tur
  planlanır (sonsuz döngü yok); reddedilmiş onarım yeniden denenmez.
- Başlık `X-Retake-Self-Correction` (`mode=shadow`); web raporu ve R105 laboratuvarı Türkçe okur.
  Hiçbir onarım çalıştırılmaz. Revizyon r115, kabuk v110.

**Ölçülmedi:** gerçek fotoğrafta çalışmadı. Laboratuvar sonuçları ek turun hangi kusurlarda
gerçekten işe yarayacağını gösterince, varsayılan kapalı bir bayrakla karar moduna alınabilir.
Bakış, dudak ve sakal için ayrı bölgesel onarım yöntemi sonraki iş.

## R112 — kimliği sınırlayan etkenlerin teşhisi (yalnız rapor)

**Neden:** programın kimlik maddesi (§6). Kar fotoğrafında kimlik 0,718'de kaldı, hedef 0,873'tü;
aynı işlemi tekrarlamak sınırı aşmıyor. Önce sınırın nerede olduğunu bilmek gerekiyor.

**Denetim:** dinamik referans seçimi zaten var: `plan_identity_source_sets` tümü, güvenilir,
uzlaşı ve poz eşleşmeli havuzlar kuruyor; `portrait-4` yakın açılı dört referansı ekliyor;
gerçek çıktı ArcFace ile ölçülerek havuz seçiliyor. Eksik olan, neden yükselmediğinin raporu.

**Yapılan:**
- `tools/identity_limits.py`: sonucun puanı, orijinal fotoğrafın puanı, kişinin kendi fotoğraf
  düzeyi, havuz puanları, aykırı referanslar hariç poz mesafeleri ve kırpımdaki yüz genişliğinden
  beş sınır çıkarılır: orijinal daha yüksek (≥0,03), yakın açılı referans yok (≤0,18 mesafede
  hiç yok), küçük yüz (<112 px), havuzlar aynı (≥3 havuz, fark <0,01), kişinin kendi düzeyinde.
- Başlık `X-Retake-Identity-Limit` (`est=1`); web raporu ve R105 laboratuvarı Türkçe okur.
  Seçim mantığı değişmedi. Revizyon r114, kabuk v109.

**Ölçülmedi:** eşikler gerçek fotoğraflarda doğrulanmadı. Laboratuvarın Kar ve Scooter
senaryoları sınırın poz mu, referans mı, takas modeli mi olduğunu gösterecek.

## R111 — gerçekçilik sürecinin model yeniden yükleme süresi (yalnız rapor)

**Neden:** programın işçi dayanıklılığı maddesi (§12) ve GPU kullanımının düşük kalması (§4).
`run_realism` her finalist için yeni bir süreç başlatır; difüzyon modelleri her seferinde
diskten yeniden yüklenir ve bu sürede GPU boşta bekler. Ne kadar süre gittiği ölçülmüyordu.

**Yapılan:**
- `tools/realism_crash.py` `record_launch` / `reload_header`: her başlatma sayılır; sürecin
  kendi raporundaki `load_seconds` ve `render_seconds` toplanır. Çöken veya süresi dolan
  başlatma sayılır ama saniye eklemez. Geçersiz değerler alınmaz.
- Başlık `X-Retake-Realism-Reload`: başlatma sayısı, toplam yükleme, ilk yükleme, toplam işleme;
  en az iki raporlu başlatmada "süreç açık kalsaydı" kazancı `est=1` ile **tahmin** olarak yazılır.
- Web raporu ve R105 laboratuvarı Türkçe okur. Süreç başlatma davranışı değişmedi.
  Revizyon r113, kabuk v108.

**Ölçülmedi:** gerçek GPU'da çalışmadı. Kalıcı süreç yazılmadı; laboratuvar sonuçları yükleme
süresinin işin önemli bir payı olduğunu gösterirse sonraki adım, varsayılan kapalı bir bayrakla
kalıcı süreç olur.

## R110 — sahne ışığı profili ve uyarlamalı ton seçimi (gölge)

**Neden:** programın uyarlamalı renk maddesi (§11). R100 ten adımı her fotoğrafta aynı ayarı
kullanır (kısmi ×0,75 ±5; tam ayar yalnız operatör bayrağıyla). Gece fotoğrafında cilt halkası
gürültülüdür, karda pikseller patlar, renkli ışık sahnenin parçasıdır, pembe saç da yüzün
yanındaki halkayı boyar ve ton adımının karşılaştırdığı cilt değerini bozar.

**Yapılan:**
- `tools/photo_naturalness.py` `scene_light_header`: yalnız fotoğrafın kendisinden, yüz kutusu
  dışarıda bırakılarak ortanca parlaklık, patlamış piksel payı, nötr yüzeylerdeki renk kayması
  ve yüz çevresindeki renk doygunluğu ölçülür. Profiller: loş/gece, çok parlak/kar, renkli ışık,
  yüzün yanında güçlü renk. Ten renginde bir duvar renkli ışık sayılmaz (nötr yüzey yoksa ölçülmez).
- Uyarlamalı seçimin ne yapacağı yazılır: yüz yanında güçlü renk → ton adımını atla, loş/parlak →
  kısmi, renkli ışık → tam. **Motor bugünkü ayarda kalır**; başlık `X-Retake-Scene-Light`.
- Web raporu ve R105 laboratuvarı Türkçe okur. Revizyon r112, kabuk v107.

**Ölçülmedi:** gerçek fotoğrafta çalışmadı. Laboratuvarın Kar, Gece, Pembe saçlı ayna ve Kafe
senaryoları bu profillerin doğru çıkıp çıkmadığını gösterecek; seçim ancak o sonuçlar ve senin
A/B karşılaştırman sonrası karar moduna alınabilir.

## R109 — sakal tonu ve dokusu ölçümü (yalnız rapor, gölge kalite ölçütü)

**Neden:** programın sakal/bıyık maddesi. Takas modelleri sakalı açık ve ince çizer; mevcut
`match_beard` bunu kişinin 25 fotoğraflık profiline göre düzeltiyordu ama teslim edilen sonuçta
sakalın kişinin kendisine ne kadar yaklaştığı raporlanmıyordu.

**Yapılan:**
- `tools/retake_appearance.py` `beard_tone_header`: teslim edilen fotoğrafta alt yüzün yanağa göre
  Lab farkı, aynı fark fotoğrafın kendisinde (sahnenin ışığı için bağlam) ve kişinin profilindeki
  farkla birlikte yazılır; `gap` sonucun profile göre ne kadar açık kaldığıdır. Alt yüzün ince
  dokusunun yanağa oranı da yazılır.
- Uyarılar: kişinin profilinde sakal/kirli sakal görünüyorsa (−15 L veya koyu) ve sonuç 15 L veya
  daha açıksa "sakal açık"; profil belirgin sakal gösteriyorsa (−25 L) ve doku oranı 1,15 altındaysa
  "doku yumuşamış". Profil yoksa yargı yazılmaz.
- Başlık `X-Retake-Beard-Tone`; R106 gölgesine "sakal tonu" ölçütü ve uyarıları; web raporu ve R105
  laboratuvarı Türkçe okur. Revizyon r111, kabuk v106.

**Ölçülmedi:** gerçek fotoğrafta ve GPU işinde çalışmadı. Eşikler `match_beard` notundaki ölçümden
(profil −70, takas −46, düzeltilmiş −64) türetilmiş ilk tahminlerdir. Doku oranı gren ve ışıktan
etkilenebilir; laboratuvar verisiyle ayarlanacak. Düzeltme davranışı değişmedi.

## R108 — dudak ve diş tonu ölçümü (yalnız rapor, gölge kalite ölçütü)

**Neden:** programın ağız/dudak maddesi. R98 ağız açıklığını ve hizasını ölçüyordu; dudak renginin
solması, fazla kızarması ve dişlerin matlaşması ya da fotoğrafın ışığına göre fazla parlaması
ölçülmüyordu.

**Yapılan:**
- `tools/fine_features.py` `lip_tone_header`: dudak (ağız içi hariç) ve ağız çevresindeki cilt,
  fotoğrafta ve teslim edilen piksellerde ölçülür. Renk kırmızı/yeşil kromatiklik olarak (pozlamadan
  etkilenmez), parlaklık dudak/cilt oranı olarak cilde göre karşılaştırılır; bu yüzden yüzün genel
  olarak koyulaşması veya ısınması dudak değişikliği sayılmaz. Ağız açıksa ve fotoğrafta diş
  görünüyorsa diş/cilt parlaklık oranının değişimi de ölçülür.
- Uyarılar: kırmızılık −3,5 veya altı (solmuş), +4,5 veya üstü (kızarmış), parlaklık %20 değişim,
  diş parlaklığı %20 değişim. Başlık `X-Retake-Lip-Tone`; teslim edilen dosya üzerinde, seçimi
  değiştirmeden.
- R106 gölgesine "dudak/diş tonu" ölçütü ve uyarıları; web raporu ve R105 laboratuvarı Türkçe okur.
  Revizyon r110, kabuk v105.

**Ölçülmedi:** gerçek fotoğrafta ve GPU işinde çalışmadı. Eşikler ilk tahmindir; ruj, sakal/bıyık
gölgesi ve ağız çevresi gölgeleri ölçümü etkileyebilir, laboratuvar verisiyle görülecek. Düzeltme
adımı yok.

## R107 — bakış yönü ölçümü (yalnız rapor, gölge kalite ölçütü)

**Neden:** programın göz ve bakış maddesi (17 Aralık, §9). Ultra yolunda bakışın kayıp
kaymadığını gösteren bir ölçüm yoktu; yalnız yeniden çizimde R76 `X-Retake-Redraw-Gaze` vardı.

**Yapılan:**
- `tools/fine_features.py` `gaze_shift_header`: her gözde, fotoğrafın kendi göz çizgisinin içindeki
  en koyu %25'lik bölgenin (iris/göz bebeği) ağırlıklı merkezi hem fotoğrafta hem teslim edilen
  piksellerde bulunur; fark göz genişliği cinsinden yazılır. Göz genişliğinin %12'si ve üstü
  "kaymış", iki göz en az %8 ters yönlere kaymışsa "ayrışmış" sayılır. Fotoğrafta kapalı/dar göz
  ölçülmez, iyi sayılmaz.
- Ölçüm bütün bitirme adımlarından sonra, teslim edilen dosya üzerinde yapılır; başlık
  `X-Retake-Gaze-Shift`. Hiçbir pikseli değiştirmez, seçimi değiştirmez.
- R106 çok ölçütlü gölgeye "bakış yönü" ölçütü ve `gaze-shifted` / `gaze-diverged` uyarıları eklendi.
- Web raporu Türkçe satır yazar ("tahmini ölçüm"); R105 laboratuvarı "R107 bakış yönü" kanıtını ve
  satırdaki bakış kaymasını okur. Revizyon r109, kabuk v104.

**Ölçülmedi:** gerçek fotoğrafta ve GPU işinde çalışmadı. %12/%8 eşikleri ilk tahmindir; gözlük
yansıması, koyu kirpik ve gölgeli göz çukurunun ölçümü nasıl etkilediği laboratuvar verisiyle
görülecek. Bakışı düzelten bir adım yok; o ancak ölçüm güvenilir çıkarsa gölgede denenir.

## R106 — çok ölçütlü kalite karşılaştırması (gölge)

**Neden:** Ultra seçici kimlik önceliklidir; kullanıcı yalnız kimlik için anatomiyi bozan adayın
avantaj kazanmamasını ve tek ölçüte bağlı kalınmamasını istedi (16 Aralık). Kimlik artmasa da
doğallık, göz, ağız ve ton iyileşmesi değerlendirilmeli (17 Aralık, §3).

**Yapılan:**
- `tools/quality_objectives.py`: her ölçülen aday için kimlik, doğallık, en zayıf fotoğraf bölgesi
  (kenar/ton/gren/ayrıntı/ışık), göz açıklığı (R97), açık ağzın korunan açıklığı (R98) ve kalan ten
  kayması (R100). Ölçülmeyen ölçüt yazılmaz, iyi sayılmaz.
- Uyarılar (veto): göz kapakları %70 veya altına düşmüş, açık ağız açıklığının %60'ından azı kalmış,
  ten kayması 6 birim ve üstü, bir fotoğraf bölgesi 45/100 altında.
- Seçilen aday başka bir aday tarafından her ortak ölçütte geçiliyor mu (baskınlık) ve "dengeli seçim":
  uyarısız, kimliği en iyiden en çok 0,010 kosinüs geride olanlar arasında en zayıf kalite ölçütü en
  yüksek aday. Fark 3 puandan küçükse seçicinin adayı korunur.
- `X-Retake-Multi-Objective` başlığı; web raporu ve R105 laboratuvarı Türkçe okur. **Seçim
  değişmez**; karar moduna geçiş gerçek GPU laboratuvar sonuçlarına ve kullanıcının A/B
  değerlendirmesine bağlı. Revizyon r108, kabuk v103.

**Ölçülmedi:** gerçek işte çalışmadı. Eşikler (0,010 kosinüs bandı, 3 puan, veto sınırları) ilk
tahmindir; laboratuvar verisiyle ayarlanacak.

## R104 — bellek bütçesi: ağır adımlardan önce RAM/taahhüt denetimi (gölge + kapalı deneysel koruma)

**Neden:** 17 Aralık kar fotoğrafında sistem RAM'i %99,5'e çıktı. Model yükleyen her adım (FaceFusion
çalıştırması, yüz iyileştirme, fotogerçekçilik işçisi) yeni bir süreç başlatıyor; bellek dolarken
başlatılan adım çökme veya sayfa dosyası yüzünden yavaşlama riski taşıyor.

**Yapılan:**
- `tools/memory_budget.py`: her ağır adımdan önce boş sistem RAM'ini ve Windows'ta boş taahhüt
  miktarını (RAM + sayfa dosyası) ölçen denetim noktası. Eşikler 3072 MB RAM ve 4096 MB taahhüt.
- Varsayılan **gölge**: hiçbir şey beklemez, yalnız `X-Retake-Memory-Budget` başlığına kaç ağır
  adımın eşik altında başladığını, en düşük boş RAM/taahhüdü ve korumanın hangi adımlardan önce
  bekleyeceğini yazar.
- `RETAKE_MEMORY_GUARD=1` (deneysel, kapalı): bellek düşükse adımdan önce motorun kendi çöpünü
  toplar ve en çok 90 sn (ayarla en çok 600 sn) bellek düzelene kadar bekler; sonra yine devam eder.
  Hiçbir uygulamayı kapatmaz, öncelik düşürmez, sayfa dosyası veya Windows ayarına dokunmaz
  (test kodu bunu denetler).
- Web tanı raporu ve R105 laboratuvarı aynı başlığı Türkçe okur. Revizyon r107, kabuk v102.

**Ölçülmedi:** gerçek Windows işinde çalışmadı. Koruma bayrağı, laboratuvarın aynı senaryolarda
gölge ile koruma arasında süre ve hata farkı göstermesinden önce varsayılan yapılmaz.

## R103 — aşama aşama CPU/GPU darboğaz ölçümü (Paket C, yalnız rapor)

**Neden:** A4000 gerçek işlerde ortalama %11–19 kullanılıyor; rapor yalnız işin tamamı için tek bir
GPU ortalaması veriyordu. Hangi aşamanın GPU'yu beklettiği (model yükleme, CPU ön işleme, disk,
süreç başlatma) görünmüyordu.

**Yapılan:**
- `ResourceSampler` her örneği (2 sn) o anda çalışan aşamaya da yazar (`StageClock.current`).
  Aşama başına GPU ortalaması ve tepesi, %20 altındaki örnek payı, VRAM tepesi, CPU ortalaması ve
  tepesi, sistem RAM tepesi ve %95 üstü pay tutulur; en çok 16 aşama kutusu, aşama dışı örnekler
  `between` kutusunda.
- `X-Retake-Stage-Resources` başlığı ve tahmini darboğaz sınıfı: GPU yoğun, CPU yoğun, sistem RAM
  dolu, "GPU ve CPU düşük" (model yükleme, disk, süreç başlatma veya tek çekirdek), karışık; 3'ten az
  örnekte sınıf verilmez. Ölçülemeyen değer başlığa yazılmaz, sıfır atanmaz.
- Web tanı raporu "Aşamalara göre kaynak" satırını Türkçe yazar ve bunun bir tahmin olduğunu,
  CPU değerinin bütün çekirdeklerin ortalaması olduğunu belirtir.
- R105 laboratuvarı aynı başlığı okur: senaryo başına "Darboğaz tahmini" satırı ve "R103 aşama
  darboğazı ölçüldü/ölçülmedi".
- Karar değişmez; hiçbir ayar veya Windows yapılandırması değiştirilmez. Revizyon r106, kabuk v101.

**Ölçülmedi:** gerçek GPU işinde henüz çalışmadı (sahte örnekleyiciyle test edildi). Tek çekirdeğe
bağlı darboğaz cihaz geneli CPU ortalamasında düşük görünebilir; süreç başına CPU ölçülmüyor.
Model yükleme süresi aşama içinde ayrıca ayrılmıyor.

## R105 — yerel test laboratuvarı: senaryo kataloğu, sıralı tekrar oynatma, Türkçe toplu rapor (Paket C, öne alındı)

**Neden öne alındı:** her küçük motor sürümünden sonra aynı fotoğrafı web uygulamasında yeniden
hazırlayıp 40–50 dakika işletmek gerekiyordu; R102, R101 ve R97–R100 ölçümleri gerçek GPU işini
bekliyor. Kullanıcı 17 Aralık'ta R105'in öne alınmasını istedi.

**Yapılan:**
- Web uygulamasında "Test kataloğuna kaydet" seçimi (Kar, Scooter, Tişörtsüz ayna, Pembe saçlı ayna,
  Gece, Kafe, Koltuk, Diğer). Yalnız motor `benchmark_catalog` bildirirse görünür; seçim bir iş için
  geçerlidir ve sonra "Kaydetme"ye döner. Web yalnız senaryo adını gönderir.
- Motor (`tools/benchmark_catalog.py`) o işin tarayıcıdan gelen isteğini birebir, yalnız bu bilgisayarda
  `~/.retake/benchmark/cases/<senaryo>/` altına kaydeder (sha256 ile; toplam 2 GB sınırı; başka
  senaryoyu silerek yer açmaz). Kayıt hatası işi asla durdurmaz. Fotoğraf dosya adları saklanmaz.
- `tools/retake_benchmark.py` + `tools/run_retake_benchmark.ps1`: katalog listesi; hızlı (standart
  derinlik) ve tam (kaydedilen derinlik) modlarında senaryoları sırayla yeniden oynatır. Her senaryodan
  önce motorun boşta olmasını ve en az 4 GB boş RAM'i bekler (en çok 15 dk; hiçbir uygulamayı kapatmaz,
  sonra senaryoyu atlar). Ctrl+C ile iptal, `-Devam <çalışma>` ile kaldığı yerden sürer.
- Tekrar oynatma isteği `X-Retake-Benchmark-Replay` taşır, katalog işaretini çıkarır ve yeniden kayda
  yol açmaz. Sonuç PNG'leri yalnız çalışma klasöründe kalır (`-GoruntuKaydetme` ile hiç saklanmaz).
- Türkçe toplu rapor: dört sürüm ayrı yazılır (canlı web kabuğu, yerel depodaki kurulu motor, çalışma
  başında çalışan motor, her senaryoyu gerçekten üreten motor). Üreten motor çalışan motordan farklıysa
  sonuç "yeni sürüm testi sayılmaz" diye işaretlenir. Senaryo başına kimlik, ham tepe, doğallık, süre,
  VRAM/RAM tepe, GPU ortalaması, Retake süreç RAM'i, R102 gölge kazancı ve R58/R76/R95/R97–R102 başlıklarının
  ölçülüp ölçülmediği. Raporda fotoğraf, dosya adı, klasör yolu, EXIF veya konum yok; ham motor başlıkları
  `[senaryo]` bölümleri olarak eklenir.
- Karşılaştırma: iki çalışma kimliği veya iki rapor dosyası (web tanı raporu dahil) için senaryo başına
  kimlik/doğallık/süre/RAM/VRAM farkı ve başarısız iş sayısı; iki motor sürümü (`-Onceki r102 -Yeni r105`)
  için mevcut R55 `quality_benchmark.py` karşılaştırması medyan ve "yetersiz örnek" kuralıyla kullanılır.
  Laboratuvar her tamamlanan işi R55 kayıt biçiminde `~/.retake/benchmark/runs.jsonl` dosyasına da ekler
  (yeni kategori `local-lab`; R55'e `deep` derinliği eklendi).

**Sınırlar:** yalnız Ultra yüz değiştirme isteği (`/api/face-swap`) kaydedilir; yerel FLUX yeniden çizim
(`/api/generate`) isteği henüz kataloğa girmiyor, bu yüzden R58 ve R76 başlıkları laboratuvar raporunda
"ölçülmedi" görünebilir. R68 yüz geometrisi tarayıcıda ölçüldüğü için laboratuvar raporunda yok. Motorun
o anki işi iptal ucu yok; iptal yeni senaryo başlatmayı durdurur. Gerçek Windows bilgisayarda
çalıştırılmadı; testler sahte motorla yapıldı. Revizyon r105, kabuk v100.

## R102 — uyarlamalı tur bütçesi: tur izi, gölge karar, çevrimdışı simülatör (Paket C)

**Kanıt (17 Aralık kar fotoğrafı, max, sonuç r97):** 24 doğrulanmış turun kimlik tepesi 8. turda
durdu (R73 gölge satırı `first=8`); kalan 16 tur × 72 sn ≈ 19 dk bir şey katmadı. Var olan R85
deneysel durdurma yalnız uyarlamalı kurtarma açık ve NVIDIA jürisi kapalıyken çalışıyor, R73 satırı
yalnız hedefin en az 0,08 altındaki kimlikte durgunluk arıyor ve sonraki turların gerçekten bir şey
katıp katmadığını ölçmüyordu.

**Yapılan:** yeni `tools/adaptive_rounds.py`. Her arama turu için süre, turun doğrulanmış kimliği,
korunan en iyi adayın kimliği ve doğallığı ile ham kimlik tepesi izlenir (`X-Retake-Ultra-Round-Trace`).
Çok ölçütlü kural: ham tepe veya korunan aday kimlikte en az +0,005 kazanırsa, ya da korunan aday
kimliği 0,003'ten fazla düşmeden en az 3 doğallık puanı kazanırsa tur "anlamlı kazanım" sayılır.
Kural deep'te en az 6, max'te en az 8 doğrulanmış turdan sonra ve son 4/6 doğrulanmış tur kazanımsızsa
durur; doğrulanmış en iyi aday yoksa asla durmaz, standart derinliğe dokunmaz. `X-Retake-Adaptive-Rounds`
durma noktasını tam aramanın sonucuyla karşılaştırır: kazanılacak tur ve saniye, sonraki turların
seçilen adaya kimlik, ham tepe ve doğallık katkısı. Böylece her gerçek iş, durmanın ne kazandıracağını
ve ne kaybettireceğini ölçer. `tools/adaptive_rounds_sim.py` kopyalanan tanı raporlarında aynı kuralı
çevrimdışı çalıştırır; tur izi olmayan eski raporlarda yalnız tahmin verir ve kaybı "ölçülmedi" yazar.

**Çevrimdışı simülasyon (mevcut raporlar):** kar fotoğrafı (r97) için tahmin: 8. turda durur,
16 tur ≈ 19 dk kazanılırdı; kalite kaybı ölçülmedi (tur izi yok). 17 Aralık'taki dört r73/r85 raporu
R73 eşiğine girmediği için bu raporlardan tahmin yapılamadı.

**Karar:** varsayılan gölge. `RETAKE_ADAPTIVE_ROUNDS=1` deneysel ayarı aramayı kuralın durduğu turda
keser; ince ayar, gerçekçilik finalistleri, ek arama ve jüri olduğu gibi çalışır, en iyi aday korunur.
Gerçek GPU işinde ölçülmedi; etkinleştirme önerisi için birden fazla fotoğrafta `loss` değerlerinin
görülmesi gerekiyor. Revizyon r102, kabuk v99.

## R101 — RAM baskısı: Retake süreçleri mi, diğer programlar mı (yalnız rapor; Paket B)

**Kanıt (17 Aralık, kullanıcının GPU raporu, kar fotoğrafı, sonuç r97):** 50 dakikalık max işte
sistem RAM tepesi 32305/32458 MB (%99,5), GPU kullanımı ortalama %15, VRAM ortalaması 2941 MB.
R99'daki gerçekçilik süreci çökmeleri de bellek baskısına işaret ediyordu. Ama R56 kaynak ölçümü
yalnız sistem genelini veriyordu: RAM'i Retake'in mi yoksa tarayıcı ve diğer programların mı
doldurduğu ayırt edilemiyordu.

**Yapılan:** `tools/job_telemetry.py` içinde `retake_memory` motor sürecini ve bütün alt
süreçlerini (gerçekçilik işçisi, FaceFusion çalıştırmaları, ArcFace) bulur ve yerleşik belleklerini
toplar (Windows'ta Toolhelp + `K32GetProcessMemoryInfo`, Linux'ta `/proc`). Windows'ta
`system_commit` bellek taahhüdünü (RAM + sayfa dosyası) okur. `X-Retake-Resources` şimdi
`ram_mean`, `ram_high` (örneklerin %95 ve üstü dolu olduğu payı), `retake_peak/mean/procs`,
`retake_at_ram_peak` ve Windows'ta `commit_total/peak` taşır. Tanı raporu sistem RAM tepesindeyken
Retake'in ve diğer programların payını ayrı yazar. Ölçülemeyen kısım "ölçülmedi" olarak yazılır;
okuma hatası işi bozmaz, eski raporlar aynı kalır.

**Karar:** hiçbir seçim değişmedi. Gerçek GPU işinde ölçülmedi; bir sonraki raporla RAM'i kimin
doldurduğu görülecek ve ancak ondan sonra bellek bütçesi veya süreç düzeni önerilecek.
Revizyon r101, kabuk v98.

## R100 — ten ilişkisi farkı: düzeltme sonrası kalan yeşil kayma (yalnız rapor; Paket D/N)

**Kanıt (17 Aralık, kullanıcının GPU raporu, motor r85):** gece fotoğrafında (renk sıcaklığı
≈ 2691 K) ten düzeltmesi "uygulandı" dedi, ama `X-Retake-Tone-Shift: greener` ve ten kontrolü 82
kaldı; tanı raporu "yüz, çevresindeki tene göre daha yeşil kaldı" yazdı. R31 ten adayı ölçülen
yüz–çevre ten farkının yalnız ×0,75'ini ve Lab a/b'de en çok 5 birimi düzeltiyor.

**Yapılan:** `tools/photo_naturalness.py` içinde `face_tone_drift` (ten kontrolüyle aynı görünür
piksel, değişim maskesi ve çevre ten halkası) ve `tone_drift_header`. Motor ten adımından önce ve
sonra farkı ölçüp `X-Retake-Tone-Drift` gönderir (`v1;before=+7.4,-1.2;after=+3.1,-0.3;cap=hit;mode=partial`);
tanı raporu yönü (yeşil/kırmızı, sarı/mavi), önce→sonra değerlerini ve sınırın yetmediğini yazar.
Sentetik testte +10 Lab a yeşil kaymada kısmi düzeltme farkı 6'ya, tam eşleme 4'e indirdi; ten
kontrolü 39,5'e karşı 53,8.

**Karar:** varsayılan değişmedi. `RETAKE_TONE_FULL_MATCH=1` deneysel ayarı farkın tamamını (en çok 8)
önerir; aday yine aynı görsel, kazanç ve kimlik kapılarından geçer. Varsayılan kapalı. Gerçek
fotoğrafta ölçülmedi.

**Revizyon üç haneye geçti (r100):** iki haneli revizyon/kabuk bekleyen eski "en az rNN" test
kalıpları `[1-9]\d{2,}` ile genişletildi; motor otomatik güncellemesi ve tarayıcı revizyonları
sayısal karşılaştırdığı için etkilenmez. Kabuk v97.

## R99 — gerçekçilik süreci çökmesinin nedeni (yalnız rapor; Paket D/N)

**Kanıt (17 Aralık, kullanıcının GPU raporu, motor r73):** pembe saçlı ayna fotoğrafında
`X-Retake-Ultra-Realism-Stop: worker-crash`; finalist durumları `accepted,no-output,not-configured`.
İkinci finalistte yerel gerçekçilik süreci rapor yazmadan kapandı, üçüncü finalist hiç denenmedi.
Rapor nedenini söyleyemiyordu. Aynı işlerde sistem RAM tepesi 30,7–31,5/32,4 GB idi.

**Yapılan:** yeni `tools/realism_crash.py`: çıkış kodu (Windows NTSTATUS dahil) ve stderr'in son
satırları okunup sınıfa çevrilir (`cuda-oom`, `ram-oom`, `access-violation`, `import-error` …);
stderr metni veya dosya yolu saklanmaz. Çökme anındaki sistem RAM doluluğu da eklenir. Motor
`X-Retake-Realism-Crash` gönderir (`v1;crashes=1;class=ram-oom;rc=0xC0000005;ram=96;retry=off`);
tanı raporu "Gerçekçilik süreci çökmesi" satırını yazar.

**Karar:** varsayılan değişmedi: ilk çökmede süreç iş boyunca kapatılır. `RETAKE_REALISM_CRASH_RETRY=1`
deneysel ayarıyla tek çökmeden sonra sonraki finalist yine denenir, ikinci çökme süreci kapatır;
varsayılan kapalı. Gerçek çökme sınıfı ve RAM ilişkisi ölçülmedi. Revizyon r99, kabuk v96.

## R98 — ağız açıklığı: kapanan ağzı konum hatası sanmamak (yalnız rapor; Paket C/N)

**Kanıt (17 Aralık, kullanıcının GPU raporları, motor r89):** ayna fotoğrafında tarayıcı ağız
açıklığını 0,24→0,05 ölçtü; motorun R27 ağız onarımı `X-Retake-Mouth-Preservation:
alignment-uncertain` diyerek denenmedi. Neden: R27 konumu ağız bölgesinin faz korelasyonuyla
ölçüyor ve bu bölge açıklığın kendisini içeriyor; ağız kapanınca içerik değiştiği için kayma
yüksek çıkıyor, yani kapı ağız en çok değiştiğinde kapanıyor. Sentetik testte tam hizalı ama
ağzı kapanmış sonuçta ağız bölgesi kayması 7,8 px ölçüldü (eşik 2,5 px).

**Yapılan:** `tools/fine_features.py` içinde `mouth_anchor_shift`: burun tabanından iç üst dudağa
kadar olan bant (çene kapanınca yer değiştirmez) ayrı faz korelasyonuyla ölçülür;
`mouth_opening_keep` fotoğrafın ağız içi kontrastının sonuçta korunan payını verir. Motor
`X-Retake-Mouth-Alignment` başlığını gönderir (`v1;full=7.8;anchor=0.5;keep=0.21` veya
`status=unmeasured:…`); tanı raporu "Ağız açıklığı" satırını yazar ve onarım konum yüzünden
atlanıp bant hizalıysa bunu ayrıca belirtir. Sentetik testte hizalı kapanmış ağızda bant 0,5 px
altında kaldı; gerçek 4–5 px kaymalarda bant 4–5 px ölçtü ve onarım yine engellendi.

**Karar:** varsayılan değişmedi. `RETAKE_MOUTH_ANCHOR_ALIGN=1` ile ağız bölgesi kayması eşiği
aştığında üst dudak bandı hizalıysa mevcut R27 onarımı (fotoğrafın ağız içi, kimlik tabanı ve
görsel kapılar) denenebilir; bayrak varsayılan kapalı. Gerçek fotoğrafta ölçüm ve tarayıcı
geometrisiyle uyum açık. Revizyon r98, kabuk v95.

## R97 — göz açıklığı yüksekliği: inmiş kapağı motor da görsün (yalnız rapor; Paket C/N)

**Kanıt (17 Aralık, kullanıcının GPU raporları, motor r89):** scooter fotoğrafında tarayıcı
nihai PNG'de göz açıklığını 0,32→0,19 ve 0,29→0,17 ölçtü ("iki göz de belirgin daha kapalı"),
motorun R44 kontrolü ise `X-Retake-Eye-Opening: matched` dedi. Neden: R44 fotoğrafın göz
çizgisi içindeki ortalama kontrasta bakıyor; inen kapağın koyu kirpik çizgisi bu alanı koyu
piksellerle doldurunca kontrast %65'in üstünde kalıyor.

**Yapılan:** `tools/fine_features.py` içinde `eye_opening_heights`: fotoğrafın göz çizgisindeki
her satır, kapak teninden belirgin ayrışan piksel payı ≥%35 ise "açık" sayılır; sonucun bu
satırlardan koruduğu pay raporlanır. Sentetik testte kapağın üst %60'ı kapandığında kontrast
oranı 0,76 ("matched") kalırken yükseklik 0,52 ölçüldü; bulanıklık (σ 0,8), gürültü (σ 8),
%30 karartma ve 2 px kaymada 0,91–1,00 arası kaldı. Motor `X-Retake-Eye-Height` başlığını
gönderir (`v1;eye_r=0.52;eye_l=0.52;lowered=eye_r,eye_l` veya `status=unmeasured:…`); tanı
raporu "Göz açıklığı yüksekliği" satırını ve kontrast ile ayrıştığını yazar.

**Karar:** varsayılan değişmedi. `RETAKE_EYE_HEIGHT_TRIGGER=1` ile yalnız mevcut R44 onarımı
(fotoğrafın göz içi, kimlik tabanı ve görsel kapılar) tetiklenebilir; bayrak varsayılan kapalı.

**Ölçülmedi:** gerçek fotoğrafta motor ölçümü ile tarayıcı geometrisinin uyumu; bayrağın gerçek
GPU işinde kaliteye etkisi. Revizyon r97, kabuk v94.

## R76 — bakış yönü: yeniden çizilen gözler fotoğraftaki yöne mi bakıyor? (yalnız rapor; Paket C/N)

- **Kanıt (17 Aralık, gerçek GPU, motor r69):** koltuk fotoğrafında fotoğraftaki kişi yana bakıyor, teslim edilen
  yeniden çizim kameraya bakıyordu. R65 "baş açısı fotoğrafa yakın" dedi; çünkü 5 yüz noktası başın dönüşünü
  görür, irisi görmez. Aynı raporda R69 doğrulandı: baş kutusu dışında 0 piksel değişti, `replace;factor=1.000`.
- **Ne eklendi:** `gaze_features` her gözün çevresindeki pencerede göz beyazının irisin sağında mı solunda mı
  kaldığını sayar (−1 görüntünün sağına, +1 soluna, 0 ileri). Fotoğraf ve her teslim edilen aday için
  `X-Retake-Redraw-Gaze: v1;photo=-0.63;1:+0.00` başlığı; tanı raporunda "Bakış yönü" satırı ve fark ≥ 0,35 ise
  otomatik kalite özetinde "bakış yönü fotoğraftan farklı (tahmin)". Seçimi ve görüntüyü değiştirmez.
- **Ölçülen:** sentetik gözlerde ileri/sağ/sol ayrımı ve göz noktası irise oturduğunda da yön; kullanıcının gönderdiği
  iki görüntüde elle yerleştirilen göz noktalarıyla yerel deneme: fotoğraf −0,63 (sağa), sonuç 0,00 (ileri).
  Görüntüler depoya eklenmedi.
- **Ölçülmedi:** gerçek motorun göz noktalarıyla GPU raporu; kapalı/bulanık göz, gözlük ve profil (tek göz) için
  güvenilirlik. Bu bir tahmindir, biyometrik veya kesin bakış ölçümü değildir.
- **Sonraki adım (önce gölge):** bakış farkı büyük adayları ayırma veya üretim talimatına bakış yönü ekleme,
  ancak gerçek GPU raporlarında tahminin tutarlı olduğu görüldükten sonra.

## R69 — yeniden çizimde maske dışı piksellerin korunması (Paket I; ürün kuralı §4.2)

| Alan | Değer |
| --- | --- |
| Kimlik / öncelik | I-3 / P0 (ürün kuralı) |
| Durum | uygulandı; aday seçimi değişmez. Küçültme yoksa varsayılan; büyütme gerekiyorsa yalnız karşılaştırma görünümü |
| Test | `tests/test_r69_outside_preserved.py` (6), `tests/r69-native-composite.test.js` (6), R62 istek testi güncellendi |
| GPU durumu | **ölçülmedi** — motor kutu dışını ölçer; tarayıcıdaki yerleştirme yalnız birim testli (canvas tarayıcıda denenmedi) |

- Bulunan sorun: tarayıcı fotoğrafı en uzun kenarı 2048 olacak şekilde küçültüp JPEG olarak
  gönderiyordu, motor yeniden JPEG'e çeviriyordu ve sonuç bu küçük kopyanın tamamıydı. Telefon
  fotoğrafında (4032×3024) teslim edilen fotoğrafın tamamı yarı çözünürlüğe iniyordu; 2048'den
  küçük fotoğraflarda bile maske dışı pikseller iki kez JPEG kaybına uğruyordu. Bu, "maske dışı
  pikseller birebir korunur" kuralına aykırıydı.
- Motor: yeniden çizdiği baş kutusunu `X-Retake-Redraw-Box` (`v1;scene=WxH;box=l,t,r,b;mask=ellipse`)
  ile bildirir ve teslim ettiği her adayda kutu dışında değişen piksel sayısını ve en büyük farkı
  `X-Retake-Redraw-Outside` ile ölçer (`v1;candidates=N;changed=0;max=0`; `/health` →
  `last_redraw_evidence.outside`). Değişen piksel varsa rapor bunu kural ihlali olarak yazar.
- Tarayıcı: adaylar yine motorun kopyasında ölçülür ve seçilir (seçim değişmez). Sonra yalnız baş
  kutusu, motorun kendi yumuşak elipsiyle (iç %90 tam, kenara doğru sıfır) fotoğrafın kendi
  boyutuna yerleştirilir; diğer kişilerin yüzleri fotoğrafın kendi piksellerinden geri konur.
  - Ölçek farkı yoksa (fotoğraf ≤ 2048): bütün adaylar bu yerleştirmeyle değiştirilir; kimlik
    pekiştirme de bu fotoğraftan başlar. Kayıpsız iyileştirme olduğu için varsayılan.
  - Fotoğraf küçültülerek gönderildiyse: baş, çevresinden daha yumuşak kalabilir. Bu yüzden
    varsayılan sonuç değişmez; seçilen aday için "tam çözünürlük karşılaştırması" görünümü
    eklenir. Varsayılan yapılması kullanıcının karşılaştırmasını bekler.
- Rapor satırı "Maske dışı koruma"; tarayıcı değeri `browser-redraw-native`.
- Sürüm `portrait-quality-20261216-r69`, kabuk `retake-shell-v74`.

## R68 — yüz oranları: genişlik/yükseklik ve göz aralığı (yalnız rapor; Paket C)

| Alan | Değer |
| --- | --- |
| Kimlik / öncelik | C-6 / P1 |
| Durum | uygulandı; yalnız rapor, hiçbir seçimi değiştirmez |
| Test | `tests/test_r68_face_proportions.py` (4), `tests/r68-proportions.test.js` (2), R67 özet testleri güncellendi |
| GPU durumu | **ölçülmedi** — gerçek yeniden çizim raporunda "Yüz oranları" satırı görünecek |

- R55 baş ölçeği kapısı yalnız yüz yüksekliğini fotoğrafla karşılaştırır. Yanlara doğru
  genişlemiş veya daralmış bir yüz (oran bozulması, lens etkisi) kapıdan geçer.
- R68, kapının ölçtüğü yüz kutularından teslim edilen her adayın genişlik/yükseklik oranını
  fotoğrafınkine böler (1,00 = aynı) ve R65'in yüz noktalarından göz aralığı / yüz genişliği
  farkını verir. Nokta yoksa yalnız oran verilir, göz aralığı "ölçülmedi" der.
- Başlık `X-Retake-Redraw-Proportions`; rapor satırı "Yüz oranları"; `/health` →
  `last_redraw_evidence.proportions`. R67 özeti bu boyutu da toplar (beşinci boyut).
- Sürüm `portrait-quality-20261216-r68` (R67 yalnız web olduğu için r67 motor sürümü yok),
  kabuk `retake-shell-v73`.

## R67 — yeniden çizim için otomatik kalite özeti (web; Paket C/V, yalnız rapor)

| Alan | Değer |
| --- | --- |
| Kimlik / öncelik | C-5 / P1 |
| Durum | uygulandı; yalnız tanı raporu, motor ve seçim değişmez (sürüm r66 kalır) |
| Test | `tests/r67-redraw-check.test.js` (4) |
| GPU durumu | **ölçülmedi** — satır gerçek raporda motor r66 iken dolu görünecek |

- R60, R64, R65 ve R66 dört ayrı satırda rapor veriyordu; okuyanın hangisinin sorun olduğunu
  ayıklaması gerekiyordu. R67 yerel yeniden çizim raporlarına tek bir "Otomatik kalite özeti"
  satırı ekler: ten rengi, baş kenarı, baş açısı/ifade ve ışıktan hangisinin teslim edilen
  sonuçta fotoğraftan farklı olduğunu ve hangisinin ölçülemediğini söyler.
- Ölçülemeyen boyut "fotoğrafa yakın" sayılmaz, ayrıca adlandırılır. Hepsi ölçülemediyse
  satır motorun r66'dan eski olabileceğini söyler. Kimlik puanı bu boyutları içermez.
- Kabuk `retake-shell-v72`.

## R66 — yüzdeki ışık: parlaklık, yan ışık ve gölge derinliği (yalnız rapor; Paket H)

| Alan | Değer |
| --- | --- |
| Kimlik / öncelik | H-3 / P1 |
| Durum | uygulandı; yalnız rapor, hiçbir seçimi veya pikseli değiştirmez |
| Test | `tests/test_r66_face_light.py` (6), `tests/r66-light.test.js` (2) |
| GPU durumu | **ölçülmedi** — gerçek yeniden çizim raporunda "Yüzdeki ışık" satırı görünecek |

- R60 ten rengini (Lab a/b) ölçüyordu; ışığın yönü ve sertliği ölçülmüyordu. FLUX yandan ışıklı bir
  yüzü düz önden ışıkla yeniden çizebilir; renk aynı kalsa bile yüz "yapıştırılmış" görünür.
- R66, R60'ın yüz çekirdeği kutusunda (yanaklar, burun, alın; saç ve sakal dışı) Lab L üzerinden
  dört değer ölçer: ortanca parlaklık, sağ yarı − sol yarı (yan ışık), üst − alt, %90 − %10
  (gölge derinliği). Fotoğrafın yan ışığı ve teslim edilen yüzün farkları verilir.
- Başlık `X-Retake-Redraw-Light`; rapor satırı "Yüzdeki ışık"; `/health` →
  `last_redraw_evidence.light`. Eşik veya düzeltme yok: önce gerçek işlerden veri toplanacak.
- Sürüm `portrait-quality-20261216-r66`, kabuk `retake-shell-v71`.

## R65 — baş açısı ve ifade: adaylar fotoğraftaki pozu koruyor mu? (yalnız rapor; Paket C/N)

| Alan | Değer |
| --- | --- |
| Kimlik / öncelik | C-4, N-1 / P1 |
| Durum | uygulandı; yalnız rapor, hiçbir seçimi değiştirmez |
| Test | `tests/test_r65_pose_expression.py` (10), `tests/r65-pose.test.js` (2) |
| GPU durumu | **ölçülmedi** — gerçek yeniden çizim raporunda "Baş açısı ve ifade" satırı görünecek; motor r65'ten eskiyse satır görünmez |

- Profil ve yarı profil fotoğraflarda yeniden çizilen baş öne dönebilir, eğilebilir veya ifade
  değişebilir. Böyle bir aday kimlikte yüksek puan alabilir; kimlik skoru tek başına pozu göstermez.
- Yüz algılayıcı zaten beş yüz noktası (iki göz, burun, iki ağız köşesi) buluyordu ama yalnız
  kimlik hesabında kullanılıyordu. R65 bu noktaları ArcFace işçisinden (`points`) ölçerden geçirip
  baş ölçeği kapısıyla aynı kırpımda okur. Eski işçi nokta vermezse satır "ölçülemedi" der.
- Dört değer: baş dönüşü (burnun göz-ağız eksenine göre kayması / yüz genişliği), eğiklik (göz
  çizgisinin açısı), ağız genişliği / yüz genişliği, göz-ağız yüksekliği / yüz yüksekliği.
  Fotoğrafın değerleri ve teslim edilen her adayın farkı verilir.
- Başlık `X-Retake-Redraw-Pose`; rapor satırı "Baş açısı ve ifade"; `/health` →
  `last_redraw_evidence.pose`. Beş nokta kaba bir ölçüdür; eşik veya karar yok, önce gerçek
  işlerden veri toplanacak.
- Sürüm `portrait-quality-20261216-r65`, kabuk `retake-shell-v70`.

## R64 — baş kenarındaki geçişler: saç, kulak/yanak, çene-boyun ve doku (yalnız rapor; Paket C/H)

| Alan | Değer |
| --- | --- |
| Kimlik / öncelik | C-3 / P1 |
| Durum | uygulandı; yalnız rapor, hiçbir seçimi değiştirmez |
| Test | `tests/test_r64_transition_zones.py` (6), `tests/r64-transitions.test.js` (2) |
| GPU durumu | **ölçülmedi** — gerçek yeniden çizim raporunda "Baş kenarındaki geçişler" satırı görünecek |

- Yeni baş fotoğrafa yumuşak bir elipsle konuyor. Renk veya doku farkı bu kenarda dikiş gibi görünür.
  R33 doğallık puanı kenarı tek sayıyla ölçüyordu; hangi bölgede olduğu görünmüyordu.
- R64, teslim edilen adayda kenarın hemen içi (karışım tam) ile hemen dışı (fotoğraf korunur)
  arasındaki Lab renk farkını dört bölgede ölçer: saç çizgisi, sol yan, sağ yan, çene-boyun.
  Aynı farkı orijinal fotoğrafta da ölçer ve ikisinin farkını verir (0 = kenar eskisi gibi).
- `texture`: kenarın içindeki ince doku seviyesi / dışındaki, adayda ve fotoğrafta oranlanır.
  1,0 aynı gren; 0,8'in altı fotoğraftan pürüzsüz (yapay görünebilir).
- Başlık `X-Retake-Redraw-Transitions`; rapor satırı "Baş kenarındaki geçişler"; `/health` →
  `last_redraw_evidence.transitions`. Eşik veya karar yok: önce gerçek işlerden veri toplanacak.
- Sürüm `portrait-quality-20261216-r64`, kabuk `retake-shell-v69`.

## R63 — FLUX bellek hatasında aynı tohumla bir kez yeniden deneme (Paket B, OOM kurtarma)

| Alan | Değer |
| --- | --- |
| Kimlik / öncelik | B-3 / P1 |
| Durum | uygulandı; sonucu değiştirmez (aynı tohum aynı resmi verir), yalnız bellek hatasında işin boşa gitmesini önler |
| Test | `tests/test_r63_flux_oom_retry.py` (6) |
| GPU durumu | **ölçülmedi** — bellek hatası olmadan bu yol çalışmaz; `/health` → `managed_flux2_diagnostics.last_oom_retries` kaç tohumun kurtarıldığını gösterir |

- Yerel FLUX tek yüklemede 6 tohumu sırayla üretiyor. 4. tohumda CUDA bellek hatası olursa
  önceki 3 resim dahil bütün yeniden çizim kayboluyordu.
- Artık bellek hatası veren tohum için ayırıcının önbelleği boşaltılır (`synchronize` +
  `empty_cache`, model yüklü kalır) ve **aynı tohum** bir kez daha çalıştırılır. İkinci bellek
  hatası veya başka bir hata işi eskisi gibi bitirir; ayar düşürme veya kalite kaybı yoktur.
- Sunucu işçinin günlüğünden yalnız `RETAKE_FLUX_OOM_RETRY=<sayı>` satırını okur. Mesaj, yol veya
  istem okunmaz.
- Motor kalite revizyonu değişmez (karar mantığı değişmedi).

## R62 — diğer kişilerin yüzleri her adayda fotoğrafın kendi pikselleri (güvenlik; Paket I/V)

| Alan | Değer |
| --- | --- |
| Kimlik / öncelik | I-2 / P0 (ürün kuralı: diğer kişilerin yüzleri değişmez) |
| Durum | uygulandı; daha az değiştirme yönünde güvenlik düzeltmesi olduğu için doğrudan açık (§4.5 istisnası) |
| Test | `tests/test_r62_protect_other_faces.py` (8), `tests/r62-protect-faces.test.js` (3) |
| GPU durumu | **ölçülmedi** — yan yana/ayna fotoğrafında motor r62 iken bir rapor "Diğer kişilerin yüzleri" satırını gösterecek |

- Yerel yeniden çizim başı, seçilen yüzün çevresindeki yumuşak bir elips maskeyle fotoğrafa koyar.
  Yakında duran başka biri (ör. 16 Aralık ayna fotoğrafındaki ikinci kişi) bu elipse girebiliyordu.
  O fotoğrafta ikinci kişi değişmemişti, fakat bunu garanti eden bir kontrol yoktu.
- Tarayıcı artık seçilmeyen yüzlerin kutularını (`protectFaces`, en fazla 8) gönderir. Motor, her
  adayda bu kutuları fotoğrafın kendi pikselleriyle birebir geri koyar (kutunun dışına doğru yumuşak
  geçiş). Bu, kimlik ölçümünden ve baş ölçeği kapısından **önce** yapılır, yani ölçülen ve teslim
  edilen pikseller aynıdır.
- Seçilen yüzün kendi kutusu hiçbir zaman geri alınmaz. Seçilen yüzle büyük ölçüde örtüşen kutu
  (aynı yüzün ikinci algılanması) korunmaz. Farklı boyutlu aday olduğu gibi bırakılır.
- Rapor satırı "Diğer kişilerin yüzleri": kaç kişi korundu, yeniden çizim kaç adayda bu yüzlere
  dokunmuştu ve en büyük ortalama fark. Başlık `X-Retake-Redraw-Protected-Faces`, `/health` →
  `last_redraw_evidence.protected_faces`.
- Sürüm `portrait-quality-20261216-r62`, kabuk `retake-shell-v68`.

## R61 — otomatik motor güncellemesinin güvenilirliği (Paket J/L)

| Alan | Değer |
| --- | --- |
| Kimlik / öncelik | L-1 / P0 (motoru eski sürümde bırakan hata) |
| Durum | uygulandı; karar mantığı yalnız güncellemeyi etkiler, fotoğraf sonucunu değiştirmez |
| Test | `tests/test_r61_auto_update_reliability.py` (10 test), mevcut `tests/test_auto_update.py` |
| PC durumu | **doğrulanmadı** — PC bu sürümü kendi kendine kurunca raporda "Şu an bağlı motorun kalite sürümü" yeni revizyonu göstermeli |

- 16 Aralık raporlarında PC motoru R54'te kalmıştı; otomatik güncelleme geçmişi "busy" ve
  "ci-pending" gösteriyordu. Neden: main'e sık birleştirme yapılınca en yeni commit'in testi
  hep sürüyordu, kontrol uzun bir fotoğraf işine denk gelince de 30 dakika bekleniyordu.
- Testleri sürmekte ya da başarısız olan en yeni commit yerine, main zincirinde testten geçmiş
  en yeni ara commit kurulur (en fazla 10 commit geriye, geri alınmış olanlar atlanır, hızlı ileri
  sarım şartı korunur). Testten geçmemiş commit yine asla kurulmaz.
- Meşgul motor dakikada bir yoklanır, en fazla 15 dakika beklenir. Motor kaybolursa
  `engine-offline` (commit kara listeye girmez).
- Tanı aracının metinleri buna göre güncellendi. Ayrıntı: `docs/AUTO_UPDATE.md`.

## R60 — yeniden çizilen yüzde ten rengi kayması (Paket H; ölçüm + kapalı bayrak)

| Alan | Değer |
| --- | --- |
| Kimlik / öncelik | H-1 / P1 |
| Durum | ölçüm her yerel yeniden çizimde açık; düzeltme **varsayılan kapalı** (`RETAKE_REDRAW_TONE_MATCH=1` ile deneysel) |
| Test | `tests/test_r60_redraw_tone.py`, `tests/r60-redraw-tone.test.js` |
| GPU durumu | **ölçülmedi** — ayna fotoğrafı raporu ölçümü gösterecek; düzeltme için ayrıca GPU A/B gerekir |
| Güvenlik | yalnız seçilen baş maskesi içinde, yalnız cilt renkli piksellerin a*/b* kanalları; parlaklık, doku ve maske dışı değişmez |

- Mevcut birleştirme yalnız başın çevresindeki sahneye göre genel bir renk kaydırması
  yapıyordu; cilt tonu ayrıca ölçülmüyordu. 16 Aralık ayna fotoğrafı raporunda ton kayması "redder".
- R60, teslim edilen adayın yüz cildinin (yanak/burun/alın, saç-sakal-göz hariç) Lab a*/b*
  medyanını fotoğraftaki kendi yüz cildiyle aynı ışıkta karşılaştırır: `X-Retake-Redraw-Tone`
  (`da`, `db`, kayma yönü, uygulandı mı). Rapor satırı "Yeniden çizilen yüzün ten rengi".
- Bayrak açıkken 1,5–6 Lab birimlik kayma, yumuşak maske içinde düşük frekansla geri alınır;
  6'dan büyük fark farklı ışık sayılır ve dokunulmaz. Düzeltme kimlik ölçümünden sonra
  uygulanır; kimlik başlığı düzeltme öncesini gösterir (bayrak bu yüzden de kapalı).
- Sürüm `portrait-quality-20261216-r60`, kabuk `retake-shell-v67`.


### R81 — doğrulanmış native teslim ve aday kanıtı

R78–R80 ana dala alındı (PR #209–211). R81: replace modunda nihai PNG kanıtı başarısız/ölçülemeyen adayın motor kopyası normal sonuç olarak verilmez. Baş kapısından geçen doğrulanmış diğer adaylar değerlendirilir; hiçbiri geçmezse önceki sonuç korunur. Compare modu açıkça motor kopyası ve doğrulanmış native karşılaştırmayı ayırır. Ölçüm, yeniden çözülmüş RGBA ile sınırlıdır; motorun kalite revizyonu r77, web kabuğu v84. Yeni model veya kalibre edilmemiş kalite eşiği yok. Gerçek tarayıcı ve GPU A/B bekliyor.


### R82 — sonuç kökeni ve yerel web benchmark izolasyonu

Motor r77 ile web kabuğu v85 ayrı izlenir. Sonuç oluşturulduğunda web kabuğu kaydedilir; sonradan açık olan sayfadan sürüm tahmin edilmez. Kimlik pekiştirmesinde önceki PNG kanıtı yalnız ara aşama kanıtıdır, nihai çıktı değildir. Eksik indirilen adayın sıra numarası boş bırakılır; listeler kaymaz. `quality_benchmark.py report-web` aynı motor revizyonunda iki doğrulanmış web kabuğunu karşılaştırır; bilinmeyen sürümleri dışlar. Gerçek GPU/tarayıcı doğrulaması bekler; kalite kararını değiştirmez.


### R83 — referans kapsamı ve gölge poz/kalite önerisi

Kullanılabilir referanslar sıralama bütçesinden önce filtrelenir; kullanılamayan bir dosya FLUX'un sınırlı referans yuvasını tüketmez. Öz-test hedefi dışlanmaya devam eder. Mevcut poz-önce sıralama korunur; alternatif poz ve kalite sıralamasının örtüşmesi yalnız gölge modda, toplam sayılar olarak raporlanır (referans kimliği, embedding ve dosya yok). Eksik poz/kalite ölçümü alternatif kazanç sayılmaz. Web kabuğu v86, motor r77. Yeni model yok; fiziksel GPU A/B açık.

### R91 ve R92
R91 #223, merge 5e1e9e7, PR Web quality başarılı (50022958520). Kalibrasyon PNG ve eşli makbuz doğrulaması tamamlandı; fiziksel GPU ayrı. R92 aday: doğrulanmış native PNG'nin baş ölçeği ve çözünürlüğü tarayıcıda yeniden ölçülür; motor kimlik skoru açıkça motor adayına ait olarak etiketlenir. Rapor/ölçüm değişikliği, seçim kuralı yok.

R94 aday: mevcut yerel 25 referansın poz descriptor ve kalite ağırlıklarından yaklaşık 2B görünüm kapsamı; önden görünümde en az 3 geçerli örnekle gözler arası mesafeye normalize medyan bölgesel ölçüler. Kullanıcıya yerel profil panelinde gösterilir, model seçimi değişmez. Gerçek fotoğraf/3B anatomik doğrulama açık.

## R151 — bölgesel düzeltmede bellek (19 Aralık 2026)

- Sorun (bilinen sorun #16): bölgesel düzeltme kaydedilirken orijinal, sonuç, çıktı ve maske tam çözünürlükte ayrı ayrı kopyalanıyordu; 12 MP bir fotoğrafta bu yaklaşık 190 MB ek dizi demek, iPhone'daki tuval bellek sınırına takılabilir.
- Yapılan: `src/touch-up.js` `maskBounds`, `targetRegion`, `resizeMaskRegion`. Kaydetme sonucu tuvale bir kez çiziyor; yalnız boyanan kutunun tam çözünürlükteki karşılığını okuyup karıştırıyor. Kutu dışında maske tam sıfır olduğundan çıktı piksel piksel aynı.
- Kanıt: `tests/r151-touch-up-region.test.js` dört farklı boyutta bölge maskesinin tam maskeyle birebir eşit olduğunu ve kutu dışında sıfır kaldığını, bölgesel karıştırmanın tam karıştırmayla aynı fotoğrafı verdiğini sınar. Web v140.
- Ölçülmedi: telefonda gerçek bellek kullanımı.

## R152 — sayfa yenilenince Ultra sonucunu geri getirme (19 Aralık 2026)

- Sorun (bilinen sorun #17): uzun bir Ultra işi sırasında sayfa yenilenirse motor sonucu 24 saat saklasa da sayfa kırpım bilgisini kaybettiği için sonuç geri alınamıyordu.
- Yapılan: `src/job-resume.js`. İş kabul edilince sekmenin sessionStorage'ına yalnız iş kimliği, yüz kırpımı, motor çizim boyutu, seçilen yüz ve fotoğrafın SHA-256 parmak izi ile piksel boyutu yazılır (fotoğraf, ad, yol, EXIF yok). Yenilemeden sonra aynı fotoğraf seçilirse sonuç indirilir ve normal yoldaki `applyGeneratedFacePatch` ile yerleştirilir; iş sürüyorsa beş saniyede bir durum okunur ve bitince gelir. Sonuç başlıklarını okuyan kod (`scoresFromHeaders`) normal teslimatla ortak. Tanıya `browser-resume` satırı eklenir.
- Sınırlar: yalnız Ultra yüz düzenleme (yeniden çizim adayları bellekte tutulduğu için kapsam dışı), aynı sekme, karşılaştırma ölçümü yeniden yapılmaz. Hiçbir iş yeniden gönderilmez.
- Kanıt: `tests/r152-resume-after-refresh.test.js`. Web v141. Gerçek tarayıcıda yenileme denemesi yapılmadı.

## R147 — ilk gerçek GPU işi (21 Aralık 2026, kullanıcının PC'si)

- Kaynak: kullanıcının yapıştırdığı tanı raporu (görsel, ad, yol içermez). RTX A4000 16 GB; PC'deki motor `4a1512d`, kalite sürümü r135 (otomatik güncelleme "güncel"). Bu, PC motorunun ilk doğrulanmış r135 kanıtı.
- İş: En yüksek derinlik, 24/24 doğrulanmış tur, toplam 2643 sn (44 dk). Giriş zor: yüz 133 px, yaklaşık 26° dönük. Baştan çizim denendi, tamamlanamadı; yüz değiştirme ile teslim edildi.
- Aşama süreleri: birleştirme 674 sn ×24, son fotogerçekçilik 483 sn ×6, kimlik geçişi 444 sn ×24, ölçüm 348 sn ×24, ek finalist 294 sn ×6. Birleştirme ve son fotogerçekçilikte GPU örneklerin %80–84'ünde boşta; motorun tahmini "bekleme" (işlemci, disk veya süreç başlatma).
- Kaynaklar: VRAM tepe 7,5/16,4 GB; sistem RAM tepe 32,2/32,5 GB (o anda Retake 12,6 GB, diğer programlar 19,6 GB). Bellek bütçesi eşiği hiç aşılmadı.
- Gölge ölçümler: uyarlamalı tur bütçesi 8. turda durup ~14 dk kazanacak, seçilen aday değişmeyecekti (kayıp 0,0000). Gerçekçilik işçisi açık kalsaydı ~35 sn kazanılırdı (tahmin).
- Kalite: kimlik kosinüsü 0,820 (giriş −0,027; kişinin kendi fotoğraflarının düzeyi 0,8925). Doğallık 77/100 (ışık 54 en zayıf). Uyarılar: sakal kişinin kendisinden açık (+24 L) ve yumuşamış, dudak cilde göre açık. NVIDIA jürisi 502 verdi, seçim yerel yapıldı.
- Not: kullanıcının gönderdiği beş sonuç dosyası bayt bayt aynı; ayrı işler mi aynı sonucun tekrar kaydı mı, kullanıcıya soruldu.
- Bu tek iş varsayılan değiştirmek için yeterli kanıt değil; hiçbir bayrak açılmadı.

## R153 — birleştirme adımının iç süreleri (21 Aralık 2026)

- Neden: R147 işinde birleştirme 674 sn sürdü ve GPU boştaydı; aşama süresi hangi parçanın uzun sürdüğünü göstermiyordu.
- Yapılan: `tools/job_telemetry.py` `PartTimer`; `process_swap` birleştirme adımını dört parçaya ayırarak ölçer: ton ve referans karışımları (üretilen dosya sayısıyla), karışım seçimi (kimlik ölçümü), baş ve çene uyarlaması, yedek kimlik adayları. Tüm turların toplamı `X-Retake-Composite-Timing` başlığında, tanı raporunda "Birleştirme adımının içi" satırında. Yalnız rapor; hiçbir karar değişmedi. Motor r136, web v142.
- Kanıt: `tests/test_r153_composite_timing.py`, `tests/r153-composite-timing.test.js`. Gerçek değerler kullanıcının bir sonraki işinden gelecek.

## R154 — aynı fotoğrafı tekrar çalıştırma (21 Aralık 2026)

- Sorun: kullanıcı aynı fotoğrafı aynı ayarlarla beş kez çalıştırdı (onayladı: ayrı işler); beş sonuç bayt bayt aynıydı. Her model adımı belirlenimci olduğu için aynı girdi aynı 44 dakikalık işi tekrarlıyordu.
- Yapılan (web): `src/rerun.js`. Ana düğmede iş başlamadan fotoğrafın SHA-256'sı, referans seti, seçilen yüz, derinlik, yöntem ve jüri/tam yüz anahtarından bir iş anahtarı çıkar; teslim edilen her iş bu tarayıcıda sayılır (yalnız özet ve sayı, en çok 20 kayıt). Aynı girdiler aynı motor sürümünde daha önce çalıştıysa önce sorulur ("Farklı aramayla başlat" / "Vazgeç"); sayı motora `rerunAttempt` olarak gider.
- Yapılan (motor): `rerunAttempt` 0–999 doğrulanır, öz-test, doğrudan portre ve yeniden çizim pekiştirmesinde 0'dır. Gerçekçilik finalistleri yeni difüzyon tohumlarıyla çalışır (`realism_finalist_seed`); ilk çalıştırmada tohumlar birebir eskisi gibi. Plan ve kalite kapıları değişmez. Rapor `X-Retake-Rerun`; test kataloğu kaydı bu alanı saklamaz. Motor r137, web v143.
- Sınır: yüz değiştirme turları belirlenimci kalır; sonuç ancak seçilen aday gerçekçilik adımından geliyorsa değişir. Daha iyi olacağı garanti değil ve gerçek GPU'da denenmedi.
- Kanıt: `tests/r154-rerun.test.js`, `tests/test_r154_rerun_seeds.py`.
