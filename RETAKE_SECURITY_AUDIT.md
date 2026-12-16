# Retake — güvenlik ve gizlilik denetimi

Denetim: 16 Aralık 2026 (R51). Kapsam: herkese açık GitHub deposu, Firebase Hosting
yayın kümesi, yerel motor HTTP yüzeyi, gizli anahtar yönetimi, CI/CD.

## 1. Bulgular ve durum

| # | Önem | Bulgu | Durum |
| --- | --- | --- | --- |
| S1 | **P0** | `head-references/IMG_5473–5486.jpeg` (14 iPhone fotoğrafı) EXIF içinde **GPS konumu** taşıyordu; hem public repoda hem `retake06-ua.web.app`'te yayınlıydı. | R51: EXIF bloğu kayıpsız kaldırıldı (sıkıştırılmış piksel baytları aynı; yön etiketi 1 olduğu doğrulandı). Dosyalar Hosting yayınından çıkarıldı (hiçbir manifest kullanmıyordu; 16 Aralık'tan beri canlıda 404). **Eski sürümler git geçmişinde duruyor** → §3. |
| S2 | P1 | Bu 14 fotoğraf hiçbir manifestte yoktu ama Hosting'e yükleniyordu (gereksiz kişisel veri yayını). | R51: `firebase.json` ignore + allowlist ile kapatıldı. Dosyalar silinmedi. |
| S3 | P2 | `reference-faces/README.md`, `head-references/README.md` ve kullanılmayan `workflows/retake-flux-api.json` yayınlanıyordu (`*.md` deseni yalnız kök dizini kapsıyordu). | R51: `**/*.md`, `workflows/**` eklendi. |
| S4 | P1 | Yayın kümesi bir **deny-list** ile belirleniyordu; yeni bir dosya türü ya da listelenmemiş yeni fotoğraf sessizce yayınlanabilirdi. | R51: `tools/publish_guard.py` + `tools/publish_policy.json` **allowlist**; CI'da ve deploy işinde zorunlu. |
| S5 | Bilgi | 25 referans + 35 açı + 93 yoğun video karesi kullanıcı kararıyla (13 Kasım 2026) public. HAFIZE §4 ile çelişiyor. | Bilinçli karar; migrasyon planı §4. Onaysız silinmez. Guard, klasör başına sayıyı sabitler: yeni yüz fotoğrafı ancak politika dosyası düzenlenerek (incelenebilir) eklenebilir. |
| S6 | Bilgi | Yerel motor: yalnız izinli Origin + Host, `X-Retake-Token` eşleştirme jetonu `hmac.compare_digest` ile; istek boyut sınırları (dosya 25 MB, istek 180 MB). | Mevcut, testli (`tests/test_engine_server.py`). |
| S7 | Bilgi | Gizli anahtar taraması (NVIDIA `nvapi-`, Google `AIza`, GitHub token, HF token, private key, service account): izlenen dosyalarda **bulgu yok**. | R51 guard her CI'da tarar; eşleşen değeri asla yazdırmaz. |
| S8 | Bilgi | Ağırlık/embedding dosyası (`*.onnx`, `*.safetensors`, `*.npy`, `*.pt` …) izlenmiyor. | Guard her CI'da doğrular. |
| S9 | Bilgi | Deploy: yalnız yeşil `main`, en güncel commit, git-izli dosyalar; canlı baytlar SHA-256 ile doğrulanır; servis hesabı geçici dosyada 0600 ve iş sonunda silinir. | Mevcut (R27/R35/R37). |
| S11 | **P0** | R51'in yayından çıkarma değişikliği canlıya hiç gitmedi: deploy öncesi kontrol yalnız örnek dosyalara bakıyordu (yeşil CI, eski canlı sürüm). | R51.1: tüm yayın kümesinin parmak izi (`retake-release.json`) yayınlanır ve karşılaştırılır. |
| S12 | **P0** | Firebase Hosting depolama kotası dolu: deploy'lar HTTP 429 ile reddediliyor, GPS düzeltmesi canlıya ulaşamıyor. | **Çözüldü (16 Aralık)**: kullanıcı onayıyla eski sürümler silindi; R54 yayında, GPS'li dosyalar canlıda 404. Kota tekrar dolmaması için ara ara `prune --keep 2`. |
| S10 | Bilgi | Otomatik güncelleme: yalnız `main`, fast-forward, tam SHA'da yeşil CI, motor boştayken; başarısızsa geri alma. İmza doğrulaması yok — güven kökü GitHub + CI. | Açık iş: imzalı etiket/commit doğrulaması (MASTER_PLAN P1-SEC-3). |

## 2. Guard'ın kontrolleri (`tools/publish_guard.py`)

1. Hosting allowlist; yayınlanan her fotoğraf bir referans manifestinde listeli olmalı.
2. Kişisel fotoğraf klasörü başına izlenen görüntü sayısı politikadakine eşit olmalı.
3. İzlenen hiçbir görüntüde GPS (EXIF GPS IFD, XMP GPS, PNG eXIf, WebP EXIF, gömülü ikincil JPEG) olmamalı.
4. Yasak dosyalar: ağırlık, embedding, anahtar, `.env`, video.
5. Gizli anahtar desenleri. Çıktıda yalnız kategori ve yol.

`python3 tools/publish_guard.py --strip-location` GPS içeren JPEG'leri kayıpsız temizler;
EXIF yönü 1 değilse (fotoğraf dönerdi) reddeder.

## 3. Git geçmişindeki konum verisi (kullanıcı onayı gerekir)

R51 öncesi commit'lerdeki 14 dosya hâlâ GPS içeriyor ve public geçmişten indirilebilir.
Kalıcı çözüm geçmişi yeniden yazmaktır (`git filter-repo` ile bu 14 yolun eski blob'larını
temizlenmiş sürümle değiştirmek + force-push + GitHub'dan önbellek temizliği talebi).
Bu işlem **geri döndürülemez**, tüm commit SHA'larını değiştirir, otomatik güncelleme
ve açık PR'ları etkiler. Bu yüzden yapılmadı; kullanıcının açık onayını bekliyor.
Daha hafif alternatif: konumun hassasiyetini kullanıcı değerlendirir ve kabul eder.

**Salt okunur denetim aracı (R55):** `python tools/history_location_audit.py` geçmişteki
bütün görüntü blob'larını publish_guard'ın konum dedektörüyle tarar; koordinat yazmaz,
hiçbir şeyi değiştirmez. `--plan` onay sonrası adımları yalnız metin olarak yazdırır.
16 Aralık sonucu: geçmişte 199 görüntü blob'u, **14'ü konum taşıyor** (yalnız
`head-references/IMG_5473–5486.jpeg`'in R51 öncesi sürümleri), güncel HEAD'de 0.
Yeniden yazma hâlâ kullanıcının açık onayını bekliyor.

## 4. Public kişisel verilerin özel kasaya taşınması — migrasyon planı (onay bekliyor)

Hedef: yüz fotoğrafları ve video kareleri yalnız kullanıcının cihazlarında kalsın.

1. **Hazırlık (geri alınabilir):** Web uygulaması referansları zaten IndexedDB/Cache
   Storage'da tutabiliyor; Hosting'den indirme yalnız "varsayılan banka" içindir.
   Yerel motor zaten 25 referansı tarayıcıdan istekte alır.
2. **Özel kaynak:** Varsayılan bankayı yerel motorun `/reference-bank` ucundan
   (Origin + eşleştirme jetonu ile) sunan seçenek eklenir; kaynak klasör PC'de
   `C:\RetakePrivate\` (git dışı). Tarayıcı önce yerel motoru, sonra (geçiş süresince)
   Hosting'i dener.
3. **Yayını kapatma:** Kullanıcı onayıyla `firebase.json`'a `reference-faces/*.jpeg`,
   `head-references/**/*.jpeg` eklenir; `publish_policy.json` güncellenir. Canlı siteden
   kalkar, repoda kalır.
4. **Repodan kaldırma:** Ayrı onayla dosyalar `git rm` ile çıkarılır (geçmişte kalır).
5. **Geçmişi temizleme:** §3 ile aynı, en son ve ayrı onayla.

Her adım bağımsız ve sırayla geri alınabilir (5 hariç).

## 5. Diğer öneriler (sıralı)

- P1-SEC-1: İndirilen tanı raporlarının kişisel veri içermediği zaten testli
  (`tests/diagnostics.test.js`, doctor testi). Korunmalı.
- P1-SEC-2: `functions/` ve `worker/` NVIDIA vekilleri: anahtar yalnız sunucu tarafında;
  CORS ve oran sınırı mevcut testlerle kapsanıyor (`tests/nvidia-backend.test.js`,
  `tests/cloudflare-worker.test.js`).
- P1-SEC-3: Otomatik güncellemeye imzalı etiket doğrulaması.
- P2-SEC-4: Şifreli kişisel yedek (WebCrypto AES-GCM, parola türetme PBKDF2/Argon2) —
  henüz yok.
- P2-SEC-5: Bağımlılık denetimi: web tarafında npm bağımlılığı yok (yalnız sabitlenmiş
  MediaPipe CDN varlıkları); `functions/package.json` için `npm audit` CI adımı önerilir.
