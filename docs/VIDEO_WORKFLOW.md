# Retake — Yerel video yüz değiştirme

Bu akış, Retake deposundaki 25 referans fotoğrafını FaceFusion 3.9.2 ile kullanır. Video FaceFusion'ın yerleşik video hedefi olarak işlenir; kareleri tek tek yeniden başlatmak yerine tek bir video işi oluşturulur. İşlem yerel Windows bilgisayarında CUDA ile çalışır.

## Ön koşullar

- Windows 10/11
- NVIDIA CUDA destekli ekran kartı
- Git, Conda/Miniconda ve FFmpeg
- Retake deposunun güncel kopyası
- FaceFusion kurulumu: `tools\\install_facefusion_windows.ps1`

FaceFusion kurulumu tamamlandıktan sonra PowerShell'i kapatıp yeniden açın.

## Önce 5 saniyelik önizleme

Retake depo klasöründe PowerShell açın:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\\tools\\retake_video.ps1 -InputPath "C:\\Users\\Kullanici\\Videos\\video.mp4"
```

Varsayılan olarak ilk 5 saniye işlenir. Sonuç, kaynak videonun yanında `video_umit_retake.mp4` adıyla kaydedilir.

## Tam videoyu üret

Önizlemede yüz takibi, açı ve ışık uyumu kabul edilebilir durumdaysa:

```powershell
.\\tools\\retake_video.ps1 -InputPath "C:\\Users\\Kullanici\\Videos\\video.mp4" -PreviewSeconds 0
```

Daha yüksek yüz ayrıntısı için 1024 piksel deneyebilirsiniz; daha fazla VRAM ve süre kullanır:

```powershell
.\\tools\\retake_video.ps1 -InputPath "C:\\Users\\Kullanici\\Videos\\video.mp4" -PreviewSeconds 0 -PixelBoost "1024x1024"
```

## İşlem sırası

1. Video FFmpeg ile geçici çalışma dosyasına dönüştürülür.
2. Bu örnek videodaki sağ taraftaki Instagram işareti/kullanıcı adı ve alt yazı için iki delogo alanı uygulanır.
3. FaceFusion 25 referansı kaynak olarak alır ve videodaki yüzü kareler boyunca değiştirir.
4. Son videonun ses kanalı orijinal videodan alınır.
5. Sonuç MP4 olarak kaydedilir.

Delogo alanları bu sohbetteki 720×1280 örnek videoya göre ayarlanmıştır. Başka bir video için aynı koordinatlar uygun olmayabilir. FaceFusion sonucu, profil açıları ve örtülme durumuna göre değişebilir; kusursuz benzerlik garanti edilmez.

## Seçenekler

- `-PreviewSeconds 5`: ilk 5 saniyeyi işler (varsayılan).
- `-PreviewSeconds 0`: tüm videoyu işler.
- `-PixelBoost 512x512|768x768|1024x1024`: yüz işleme çözünürlüğü.
- `-Model hyperswap_1b_256|alphaface_256`: FaceFusion yüz değiştirici modeli.
- `-OutputPath "D:\\Cikti\\sonuc.mp4"`: çıktı konumunu değiştirir.
- `-KeepTemp`: geçici ara dosyaları saklar.

Model ağırlıklarının lisansları birbirinden farklıdır. Bu betik kişisel kullanım içindir; ticari kullanımdan önce her modelin lisansını ayrıca kontrol edin.
