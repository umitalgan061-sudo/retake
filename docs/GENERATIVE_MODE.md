# Kişiyi baştan çiz (R41–R42)

**Ücretsiz yol (R42, varsayılan):** Bu bilgisayarda zaten kurulu olan FLUX.2 Klein
4B, seçilen yüzün çevresindeki kafa bölgesini (saç, kulaklar, yüz, boyun) poza
en yakın 4 referans kırpımına bakarak yeniden çizer. Çizim fotoğrafa yumuşak bir
maskeyle geri yerleştirilir; renk farkı bölgenin çerçevesinden ölçülüp düzeltilir.
Fotoğraflar bilgisayardan çıkmaz, ücret yoktur, yeni model indirilmez. Model bir
kez yüklenir ve tüm adaylar farklı tohumlarla aynı yüklemede üretilir. Her aday
25 referansla ölçülür. "Sonra Retake ile yüz kimliğini pekiştir" açıksa en yakın
aday otomatik olarak hedef olur ve normal Retake işi yüz kimliğini oturtur:
kafa, saç, kulak ve boyun çizimden, yüz kimliği Retake'ten gelir.

Sınır: FLUX.2 Klein 4B küçük (4 milyar parametre, 4 adım) ve yerelde 512 px
ile çalışır; Gemini kadar ayrıntılı değildir. Kimliği bu yüzden Retake'in kimlik
geçişi pekiştirir.

## Ana düğme ve otomatik başlatma (R44)

"Yöntem" seçimi ana düğmeyi ve fotoğraf yüklenince başlayan otomatik işi yönetir:

- **Otomatik (varsayılan):** yüz küçük, çok küçük, yana dönük veya profilse kişi
  yerel FLUX.2 Klein ile baştan çizilir (4 aday), ardından Retake kimliği Standart
  derinlikte pekiştirir. Diğer fotoğraflarda yüz değiştirilir.
- **Yüz değiştir:** her zaman eski yol (kafa ve saç girişten kalır).
- **Baştan çiz:** her zaman yerel yeniden çizim.

Yeniden çizim tamamlanamazsa iş kendiliğinden yüz değiştirme ile sürer.

## Ücretli seçenek (R41)

Yüz değiştirme (Ultra) hedef fotoğraftaki yüzün yalnız iç kısmını değiştirir.
Kafa şekli, saç çizgisi, kulaklar, boyun, ışık ve cilt hedef fotoğrafta kalır.
Kimlik modeli de 128–256 piksellik bir yüzle çalışır. Bu yüzden birçok sonuç
yapıştırılmış gibi görünür.

**Yeniden üret** modu kişiyi baştan çizer:

1. Hedef fotoğraf yalnız sahne, kıyafet ve poz için kullanılır.
2. Referans bankasından poza en yakın en fazla 8 gerçek fotoğraf kimlik kaynağı
   olarak gider. Gemini kafayı, saçı, kulakları, boynu ve yüzü bu
   fotoğraflardan yeniden çizer.
3. 2, 4 veya 6 aday üretilir. Motor her adayı bu bilgisayarda 25 referansın
   ArcFace kimliğiyle ölçer ve kişiye en yakın olanı seçer. Diğer adaylar da
   görünümlere eklenir.
4. İstenirse seçilen görünüm **Bu görünümü hedef fotoğraf yap** düğmesiyle yeni
   hedef olur. Ardından normal Retake işi kimliği cilalayabilir. Giriş zaten
   kişiyse R40 kuralları değişikliği küçük tutar.

## Kurulum (motor bilgisayarında, bir kez)

Gemini görüntü modellerinin **ücretsiz API kotası yok**. Ücreti Google hesabına
yansır. Liste fiyatı (2026-12): `gemini-3.1-flash-image` için görsel başına
1K yaklaşık 0,067 $, 2K yaklaşık 0,101 $. 4 aday, 2K ≈ 0,40 $.

1. https://aistudio.google.com/apikey adresinde faturalandırması açık bir proje
   için API anahtarı oluştur.
2. Retake klasöründe şunu çalıştır ve anahtarı yapıştır (ekranda görünmez):

   ```powershell
   powershell -ExecutionPolicy Bypass -File tools\setup_retake_gemini.ps1
   ```

   Betik anahtarı ücretsiz bir model bilgisi isteğiyle doğrular ve yalnız
   Retake klasöründeki `.env` dosyasına yazar. Bu dosya git tarafından yok
   sayılır ve sitede yayınlanmaz. Motoru yeniden başlatmak gerekmez.
3. Retake sayfasını yenile: **Yeniden üret** paneli açılır.

Başka bir Gemini görüntü modeli için: `-Model gemini-nano-banana-3`.
OpenAI (Codex'in kullandığı görüntü modeli) için: `-Provider openai`.
Anahtarı silmek için: `-Remove`.

## Neden ücretsiz NVIDIA anahtarı değil?

build.nvidia.com'daki barındırılan görüntü düzenleme uç noktaları (FLUX.2 klein,
FLUX.1 Kontext, Qwen-Image-Edit) deneme sürümünde kullanıcının kendi
fotoğraflarını kabul etmiyor; yalnız NVIDIA'nın hazır örnek görselleriyle
çalışıyor. Aynı modelleri yerel çalıştırmak büyük indirmeler gerektirir. İş
bilgisayarında bu yapılmıyor.

## Kimlik puanı nasıl okunur?

Retake kimliği ArcFace kosinüsüyle ölçer. Aynı kişinin iki farklı fotoğrafı bile
kosinüs 0,99'a ulaşmaz. Bu kişinin kendi fotoğrafları ortak kimliğe yaklaşık
0,89 benzer; buna **fotoğraf düzeyi** denir. Arayüz artık puanı bu düzeye göre
de gösterir: "kendi fotoğraflarına göre %99", sonuç kişinin kendi
fotoğrafları kadar ona benziyor demektir. Bu bir yeniden ölçeklemedir; kimliği
değiştirmez. Farklı bir kişi bu ölçekte %10'un altında kalır.

## Veri kuralı

- Fotoğraflar yalnız iş başına verilen onaydan sonra, seçilen sağlayıcıya
  HTTPS ile ve aday başına bir kez gider. Bunlar sahne (en çok 2048 px) ve en
  fazla 8 referans fotoğrafıdır (en çok 1536 px).
- Anahtar yalnız motor bilgisayarındaki `.env` dosyasında durur. Tarayıcıya,
  başlıklara, hata mesajlarına veya rapora yazılmaz.
- Başarısız bir istek yeniden denenmez; denense iki kez faturalanabilirdi.
  Yalnız HTTP 4xx ile reddedilen bir istek bir kez `v1beta` sürümünde denenir.
- Üretilen görseller sağlayıcının görünmez filigranını taşıyabilir (Gemini:
  SynthID).
