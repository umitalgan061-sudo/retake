# Retake — bilinen sorunlar

Son güncelleme: 19 Aralık 2026 (R152). "Kullanıcı gözlemi" satırları kullanıcının gönderdiği sonuçlardan gelir; kök neden bu oturumda GPU ile doğrulanmamıştır.

| # | Sorun | Kaynak | Durum / plan |
| --- | --- | --- | --- |
| 1 | Plaj fotoğrafında kaynak fotoğrafın saçı kaldı; yalnız yüz değişti | Kullanıcı gözlemi | Kısmen. R126: kök neden yüz değiştirmenin saçı girişten bırakması; artık `X-Retake-Hair-Match` ölçer ve farklıysa "Baştan çiz" (tam baş + kimlik) önerilir. Ayrı yüz+saç maskesi yok: saç segmentasyon modeli ve GPU doğrulaması gerekir |
| 2 | Paris fotoğrafında güneş gözlüğü kalıntısı (çerçeve, sap, koyu göz çevresi) | Kullanıcı gözlemi | Kısmen. Koru/kaldır/otomatik R71'den beri var; R127 ikinci bakış her yeniden çizim adayında kalıntıyı ölçüp etikete ve tanıya yazar (kaldır isteğinde kalıntı olası/yok/belirsiz, otomatikte yarım çerçeve). Seçimi değiştiren kapı ve piksel temizliği GPU kanıtı bekliyor |
| 3 | Ultra iş ~27 dakika sürdü | Kullanıcı raporu | Açık. R131: doğrulama aracı senaryo tekrarında aşama sürelerini ve en uzun aşamaları raporluyor; GPU ölçümü kullanıcıda, ölçüm olmadan hız iddiası yok |
| 4 | Ham ArcFace kosinüsü başarı yüzdesi gibi okunabiliyor | Program incelemesi | Açık. R125: bağımsız veriyle kalibrasyon; raporda yüzde gösterilmez |
| 5 | Göz/ağız onarımı kaynak kimliği geri getirebilir | Program incelemesi | R120–R122 gerçek akışta, bayrak arkasında; ortak kimlik tabanı toplam kaybı 0,004 ile sınırlar. R128: `X-Retake-Restoration-Identity` her onarımın kimlik etkisini her işte gösterir; yeniden çizimde ifade kilidi bayrak arkasında (GPU A/B bekliyor). R129: öz düzeltme ek turu komşu bölgeyi (bakış, dudak tonu) bozuyorsa uygulanmaz |
| 6 | PC'deki motor sürümü bulut oturumundan görülemiyor | Ortam sınırı | `retake_full_validation.ps1` "Motor" satırı ile kullanıcı doğrular (18 Ara 16:11: r125, main r126; beklenen gecikme) |
| 11 | Doğrulama aracı v1 web sitesini "ölçülmedi" gösterdi: yayın işareti commit değil dosya parmak izi taşıyor | Kullanıcı raporu 18 Ara | R125 PR'ında düzeltildi: yayınlanan dosya parmak izi depoyla karşılaştırılıyor |
| 7 | Test kataloğunda çoğu senaryo kayıtlı değil (kayıt yalnız PC'de) | Ortam sınırı | Kullanıcı web uygulamasından kaydeder; araç eksikleri listeler |
| 8 | Kişisel LoRA bağımsız doğrulanmadı | R52 | Deneme modunda; yeni eğitim yok, A/B kullanıcı onayıyla |
| 9 | Canlı siteye bu oturumdan doğrudan erişim yok (vekil sunucu 403) | Ortam sınırı | Yayın iş akışının canlı bayt doğrulaması (`verified`, 158/158) kullanılır |
| 10 | PR #153 açık | Geçmiş | Kapatma kararı kullanıcıda |
| 17 | Sayfa yenilenince sürmekte olan işin sonucu sayfaya geri getirilemez | R142 incelemesi | Büyük ölçüde çözüldü (R152): Ultra yüz düzenleme işinde aynı sekmede yenileme sonrası aynı fotoğraf yeniden seçilince (SHA-256 ve piksel boyutu eşleşirse) motorun sakladığı sonuç indirilip aynı kırpımla yerleştirilir; iş sürüyorsa bitince gelir. Kapsam dışı: yeniden çizim adayları, portre modu, sekme kapatılınca (sessionStorage) ve karşılaştırma ölçümleri yeniden yapılmaz. Gerçek tarayıcıda denenmedi |
| 16 | Bölgesel yeniden üretim yok; bölgesel düzeltme yalnız orijinale geri boyar. Çok büyük fotoğraflarda (≈12 MP üstü) kaydetme sırasında tarayıcı belleği yüksek kullanılır | R138 incelemesi | Bölgesel yeniden üretim motor değişikliği ve GPU testi ister (gölge mod). R151: kaydetme artık yalnız boyanan alanı tam çözünürlükte okuyup karıştırıyor; tam boy maske ve piksel kopyaları kalktı. Telefonda gerçek bellek ölçümü yapılmadı |
| 15 | İptal, çalışan GPU adımını kesmez; yerel yeniden çizimde FLUX adayları bitmeden iptal gerçekleşmez | R137 incelemesi | Bilinçli sınır. İptal güvenli noktalarda çalışır; gerçek GPU'da iptalden durmaya kadar geçen süre ölçülmedi |
| 14 | Sonuç geçmişi ve favoriler sayfa yenilenince kaybolur | R134 incelemesi | Kısmen çözüldü (R136). "Son oturumu bu tarayıcıda sakla" açıksa en yeni oturum geri yüklenebilir; varsayılan kapalı olduğundan açılmadıkça davranış aynı. Yalnız bir oturum saklanır; telefonda gerçek tarayıcı denemesi yapılmadı |
| 13 | Öğrenilmiş Ultra sırasının gerçekten daha iyi olduğu bağımsız veriyle gösterilmedi | R133 incelemesi | Açık. R133 her beşinci işi bağımsız test yapar ve uyumu raporlar; karar etkisi yok. Veri kullanıcının GPU işlerinden birikecek |
| 12 | Uçtan uca tekrar tarayıcı aşamalarını kapsamıyor (baş ölçeği seçimi, tam çözünürlükte yerleştirme) | R132 incelemesi | Açık. Motor tekrarı kaydedilen isteği oynatır; tarayıcı aşamaları web testleriyle sınanır. Yeniden çizim raporunda yazılı |
