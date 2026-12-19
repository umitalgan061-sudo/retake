# Retake Web Studio — teknik yapı

Son güncelleme: 9 Kasım 2026

## Kamera yok

Web ve iOS uygulamalarında kamera açılmaz. `getUserMedia`, WebRTC canlı video, `AVCaptureSession` ve kamera izni eklenemez. Yalnızca fotoğraf yükleme/PhotosPicker desteklenir.

## Kullanıcı akışı

1. Kullanıcı hedef fotoğrafını dosya seçiciyle veya sürükle-bırakla açar.
2. Dosya türü ve 25 MB üst sınırı doğrulanır. Hedef görsel yalnızca sayfa belleğinde tutulur.
3. MediaPipe Face Landmarker birden fazla yüzü cihazda algılar.
4. Kullanıcı yüz kutusuna veya yüz seçim düğmesine basarak hedef yüzü seçer.
5. Uygulama `reference-faces/manifest.json` içindeki 25 dosya adını okur ve görselleri aynı klasörden yükler.
6. Referanslar salt okunur gösterilir; kullanıcıdan yeniden yükleme istenmez. Kullanıcı isteğiyle (13 Kasım 2026) varsayılan 25 referans fotoğrafı ilk açılışta bir kez indirilir ve tarayıcının Cache Storage alanında (`retake-reference-photos-v1`) kalıcı olarak saklanır; sonraki açılışlarda ve PWA'da yeniden indirilmez.

## Modüller

- \`index.html\`: Anlamsal, Türkçe ve erişilebilir sayfa iskeleti.
- \`styles.css\`: Responsive masaüstü/tablet/mobil düzen, koyu/açık tema ve hareket azaltma tercihleri.
- \`app.js\`: MediaPipe yaşam döngüsü, hedef fotoğraf seçimi, yerel referans manifesti, NVIDIA isteği ve sonuç dışa aktarma.
- \`src/nvidia-pipeline.js\`: Hedef yüz crop'u, 25 fotoğraflı kimlik panosu ve yumuşak eliptik yüz maskesi.
- \`src/face-only.js\`: RGBA kompozitleme ve maske dışı piksel bütünlüğü kontrolü.
- \`functions/index.js\`: NVIDIA API anahtarını Secret Manager'dan alan sunucu proxy'si.
- \`src/core.js\`: Görsel doğrulama, landmark sınır kutusu, aspect-ratio ve dosya boyutu yardımcıları.
- `src/studio.js`: R134 sonuç inceleme penceresinin saf hesapları (yakınlaştırma/kaydırma sınırları, geçmişte gezinme, kısayollar, favori korumalı geçmiş tahliyesi) ve R135 aday karşılaştırma seçimi ile pencere gücü kuralı.
- `src/result-history.js`: R136 isteğe bağlı kalıcı görünüm geçmişi (IndexedDB `retake-private-result-history`, tek oturum, varsayılan kapalı, ağ isteği yok).
- `src/touch-up.js`: R138 bölgesel düzeltme fırçası (orijinale/sonuca boyama, geri al/yinele, yumuşak maske, birleştirme); sonuç yeni görünüm olarak eklenir, işlem tarayıcıda kalır, ağ isteği yok.
- `src/engine-status.js`: R139 motor ve GPU durum merkezi; motorun `/health` yanıtını Türkçe satırlara çevirir, ölçülmeyeni "ölçülmedi" yazar, ağ isteği yapmaz.
- `src/qc-centre.js`: R140 kalite kontrol merkezi; seçili görünümün ölçülmüş başlıklarından 10 kontrol satırı üretir, ölçülmeyeni "ölçülmedi" yazar, ağ isteği yapmaz.
- \`sw.js\`: Uygulama kabuğu ve açıkça izin verilen MediaPipe varlıkları için önbellek.
- \`manifest.webmanifest\`: PWA adı, başlangıç URL'si, kapsam ve tema.
- \`tests/core.test.js\`: Node.js yerleşik test koşucusuyla yardımcı fonksiyon testleri.

## Yüz algılama

MediaPipe Tasks Vision sürümü CDN URL'sinde sabitlenmiştir: \`@mediapipe/tasks-vision@1.2.2\`.

Görsel, ara bir Image/ImageData sarmalayıcısına çevrilmeden doğrudan \`FaceLandmarker.detect(HTMLImageElement)\` metoduna verilir. Öncelikle GPU delegate denenir; başlatılamazsa CPU ile tekrar denenir. MediaPipe giriş görüntüsünü cihazda işler. Kütüphane çalışma/performans ölçümlerini Google'a iletebilir; ayrıntı için https://goo.gle/mediapipe-privacy adresi kullanılır.

## Yerel depolama ve gizlilik

- Hedef fotoğraf varsayılan olarak IndexedDB'ye yazılmaz; sayfa oturumu sona erdiğinde bellek referansı serbest bırakılır. Yalnız kullanıcı "Son oturumu bu tarayıcıda sakla" seçeneğini açarsa (R136) fotoğraf ve en fazla 6 görünüm bu tarayıcının IndexedDB deposuna (`retake-private-result-history`) yazılır; ağa gönderilmez ve "Kaydı sil" ile kaldırılır.
- Referans fotoğrafları `reference-faces/manifest.json` ile yerel statik dosyalardan okunur; uygulama bunları IndexedDB'ye yazmaz.
- Onaylanan 25 referans fotoğrafı `reference-faces/**` ile Firebase Hosting'de yayımlanır. Bu URL'lere erişebilen herkes görselleri indirebilir; gizli depolama gerekiyorsa kimlik doğrulamalı özel depolama kullanılmalıdır.
- Sayfa, varsayılan 25 referans fotoğrafı ilk açılışta bir kez indirilir ve tarayıcının Cache Storage alanında (`retake-reference-photos-v1`) kalıcı olarak saklanır; sonraki açılışlarda ve PWA'da yeniden indirilmez. Manifest her açılışta ağdan kontrol edilir (yaklaşık 1 KB); listeden çıkan fotoğraflar önbellekten silinir. **Varsayılan havuza dön** fotoğrafları yeniden indirir.
- Tarayıcı depolamasının temizlenmesi veya özel gezinme modu referans fotoğraflarını silebilir. Önemli dosyaların ayrıca yedeklenmesi kullanıcı sorumluluğundadır.
- Service Worker uygulama kabuğunu ve MediaPipe varlıklarını önbelleğe alır; referans fotoğraf önbelleğini sürüm güncellemelerinde silmez. Barındırma hata verirse (ör. 509 kota aşımı) kurulu uygulama önbellekten açılır.

## PWA ve çevrimdışı davranış

İlk kurulumda HTTPS/localhost üzerinden çevrimiçi açılış gerekir. Service Worker uygulama kabuğunu, MediaPipe WASM dosyalarını ve model dosyasını indirip cache'e ekler. Bu varlıklar önbelleğe alındıktan sonra desteklenen tarayıcılarda arayüz ve yüz algılama çevrimdışı da çalışabilir. Tarayıcı cache'i her zaman silebilir; çevrimdışı kullanım garantisi disk alanı ve tarayıcı politikalarına bağlıdır.

## NVIDIA FLUX deneysel düzenleme hattı

Web sürümü, kullanıcı onayından sonra seçili hedef yüz crop'unu ve yerel klasörden okuduğu 25 referansı tek bir 1568×1024 panoda birleştirir. Pano \`functions/index.js\` üzerinden NVIDIA NVCF Asset API'ye yüklenir ve FLUX.1-Kontext-dev endpoint'ine gönderilir. Tam hedef fotoğrafın geri kalanı NVIDIA'ya gönderilmez. Referansların yerel klasörden okunması, NVIDIA'ya aktarılmayacağı anlamına gelmez; aktarım için açık onay sorulur.

FLUX.1-Kontext-dev özel bir Face Swap/kimlik encoder modeli değildir. Yirmi referansı tek bir kimlik profiline dönüştürmez ve kimlik benzerliğini garanti etmez; prompt ve görsel panoyla yönlendirilen deneysel bir görsel düzenleme yöntemidir. Model kartı ticari olmayan kullanıma işaret eder; dağıtım öncesinde NVIDIA ve Black Forest Labs'ın güncel koşulları incelenmelidir.

Sonuçta yalnızca hedef yüz crop'u alınır ve tarayıcıda yumuşak eliptik maskeyle orijinal fotoğrafa yerleştirilir. \`inspectOutsideMaskIntegrity\` maskenin dışındaki her pikselin kaynakla aynı olduğunu kontrol eder. Maske semantik face parsing değildir; gözlük, saç teli, el veya başka örtücüleri otomatik tanımaz. Bu nedenle maskenin dışındaki piksel garantisi vardır, ancak maskenin içindeki bölgede model hatası oluşabilir.

NVIDIA API anahtarı istemci kodunda tutulmaz. Firebase Function, \`NVIDIA_API_KEY\` Secret'ını okur; tarayıcı yalnızca Function URL'sine istek gönderir. Kurulum ve izinler: \`docs/NVIDIA_SETUP.md\`.

## Gerçek kimlik korumalı Face Swap ile arasındaki fark

MediaPipe yalnızca yüz landmark'ı tespit eder. FLUX genel amaçlı görsel düzenleme modelidir; özel yüz kimlik aktarımı, biyometrik referans karşılaştırması veya kalite skoru sunmaz. 25 fotoğrafın tek kişiye ait olduğu varsayılır; kod bunu henüz bir identity encoder ile doğrulamaz. Bu akış deneysel sonuç verebilir, ancak deterministik veya profesyonel Face Swap garantisi değildir.

## Geliştirici doğrulaması

Node.js 22 veya üstü:

\`\`\`bash
npm test
npm run validate
node --check app.js
node --check src/nvidia-pipeline.js
node --check functions/index.js
node --check functions/lib/nvidia.js
node --check sw.js
\`\`\`

GitHub Actions aynı kontrolleri \`.github/workflows/web-quality.yml\` üzerinden yürütür.