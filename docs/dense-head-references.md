# Ek 360° kafa referansları

Mevcut 25 ana kimlik fotoğrafı, 14 ek JPEG ve 21 birincil video açısı değişmez. Ek kareler `head-references/dense/` altında ayrı katalogda tutulur. Orijinal video, bağlantısı ve erişim bilgileri repoya konmaz.

Özel kaynak videonun yerel kopyasıyla:

```sh
python -m pip install opencv-python numpy
python tools/extract_dense_head.py /path/to/IMG_5487.mov head-references/dense --count 96
npm test
```

FFmpeg PATH üzerinde olmalıdır. Araç önce 12 FPS küçük önizlemeleri değerlendirir; zamansal kapsama, keskinlik, pozlama ve yakın tekrar kontrolü ile kare seçer, ardından tam çözünürlüklü JPEG yazar. Açı etiketleri bu videonun önceki yaklaşık zaman işaretlerine dayanır, gerçek 3B kalibrasyon değildir. Dikey açılar video ile tamamlanamaz. Her kare SHA-256, boyut, zaman ve yaklaşık açı bilgisi içerir.

Tarayıcı yalnızca birincil eşleşmeye en yakın dört görünür-yüz adayını indirir. Arka açılar yüz eşleştiricisine gitmez; katalog eksikse veya bozuksa mevcut motor çalışır. Tüm karelerin aynı anda indirilmesi gerekmez. Gerçekçilik artışı, fiziksel GPU üzerinde karşılaştırmalı test yapılmadan garanti edilmez.

**Gizlilik:** Repo ve Hosting herkese açıktır. Buraya konan fotoğrafları herkes indirebilir. Kaynak video özel kalmalıdır. Sadece yayımlanmasına izin verilen kareleri commit edin.

## Hazır ZIP arşivini doğrulama ve içe aktarma

```sh
python tools/import_dense_head.py /path/to/retake-93-ek-kare.zip --check-only
python tools/import_dense_head.py /path/to/retake-93-ek-kare.zip
python tools/validate_assets.py
git add head-references/dense
```

Araç sadece tanımlı JPEG ve manifest dosyalarını okur; beklenmedik dosya, yinelenen içerik, bozuk SHA-256, boyut veya geçersiz açı kaydında mevcut bankaya dokunmaz. Kaynak videoyu veya Drive erişim bağlantısını commit etmez. Hazır klasör varsa otomatik üzerine yazılmaz. Fotoğraf verileri yalnız açıkça izin verilen repoya yüklenmelidir. Windows yayın aracı Firebase dağıtımından önce varlık doğrulaması yapar, dağıtımdan sonra yeni kafa stüdyosu modüllerinin ve varsa tüm ek karelerin SHA-256 eşleşmesini denetler.

### Kapsama ve eğitim hazırlığı

İçe aktarma aracı Pillow ile her JPEG'i gerçekten çözer ve manifest boyutlarını denetler; `slotsCovered`, `missingSlots` ve `perSlot` sayımlarını verir. `independentValidationReady=false` tek bir video oturumundaki ardışık karelerin bağımsız doğrulama kümesi sayılmadığını belirtir. LoRA başarısını değerlendirmek için farklı bir çekim oturumundan, eğitimde kullanılmayan fotoğraflar gerekir. Dikey açıları boş bırakan yatay dönüş videosu tam 3B baş taraması değildir.
