# Doğrulanmış otomatik güncelleme (R34)

Retake'in yerel motoru iş bilgisayarında çalışır. R34'e kadar `main`'e alınan
her düzeltme, biri o bilgisayarda `tools\update_retake_ultra.ps1` çalıştırana
kadar devreye girmiyordu. GitHub'daki web yayını da Firebase servis hesabı
gizli anahtarı geçersiz olduğu için 8 Aralık 2026'dan beri başarısız.
Otomatik güncelleme bu açığı kapatır. İsteğe bağlıdır, kullanıcı başınadır ve
yönetici yetkisi istemez.

## Kurulum (bir kez)

```powershell
cd <Retake klasörü>
.\tools\install_retake_auto_update.ps1              # yalnız yerel motor
.\tools\install_retake_auto_update.ps1 -PublishWeb  # + bu PC'den Firebase yayını (firebase login gerekli)
```

Gereken: gizli motor görevi (`install_retake_autostart.ps1`) aynı klasörde
kurulu olmalı. Klasör `main` dalında olmalı ve takip edilen dosyalarda yerel
değişiklik bulunmamalı.

Durum: `.\tools\install_retake_auto_update.ps1 -Action Status`.
Kaldırma: `-Action Remove`. Hemen bir kontrol: `-Action RunNow`.
Motorun `/health` yanıtında ve tanı raporunda `auto_update` alanı görünür.
`retake_doctor` raporunda "Otomatik güncelleme" bölümü vardır.

## Bir sürüm ne zaman kurulur

Görev her 30 dakikada bir (`-IntervalMinutes 15..1440`) tek bir kontrol
yapar. Yeni `origin/main` commit'i yalnız şu koşulların hepsi sağlanırsa
kurulur:

1. Klasör `main` dalında ve takip edilen dosyalarda değişiklik yok
   (yerel değişikliklerin üzerine asla yazılmaz).
2. Commit, mevcut HEAD'in hızlı ileri sarımı (fast-forward) ve `origin/main`
   üzerinde.
3. GitHub "Web quality" iş akışı **tam bu SHA üzerinde** `success` ile
   bitmiş. Bu herkese açık REST API'yle, jetonsuz okunur. GitHub'a kişisel
   veri gönderilmez. Sonuç okunamazsa (proxy, ağ) güncelleme yapılmaz.
4. Bu SHA bu bilgisayarda daha önce geri alınmamış.
5. Gizli motor yanıt veriyor, arka plan modunda ve boşta (`busy: false`).
   Çalışan fotoğraf işi kesilmez. Kapalı motor güncellenmez: başlayamayan
   bir motor commit'e haksız yere hata olarak yazılmasın diye.

R61 iki durumu düzeltti:

- **En yeni commit'in testi sürüyor veya başarısız:** main'e sık birleştirme
  yapılınca en yeni commit hep "testler sürüyor" durumundaydı ve bilgisayar eski
  motorda kalıyordu. Artık main'in birinci ebeveyn zincirinde, HEAD'den sonraki
  en fazla 10 commit'e yeniden eskiye bakılır; testten **tam o SHA üzerinde**
  geçmiş, bu bilgisayarda geri alınmamış ve HEAD'in hızlı ileri sarımı olan ilk
  commit kurulur. Geçmeyen ya da okunamayan commit hiçbir zaman kurulmaz; böyle
  bir ara sürüm yoksa karar eskisi gibi `ci-pending` / `ci-failed` / `known-bad`.
  Geçmişte bu durum `fallback: true` ve `newest` ile işaretlenir.
- **Kontrol bir fotoğraf işi sırasında geldi:** eskiden 30 dakika sonraki
  kontrole kalıyordu. Artık motor her dakika yoklanır, en fazla 15 dakika
  beklenir; iş biterse kurulum hemen yapılır (`waited` saniye kaydedilir).
  15 dakika + 25 dakikalık kurulum, görevin 45 dakikalık sınırına sığar. Motor
  beklerken kapanırsa karar `engine-offline` olur ve commit suçlanmaz.

Kurulumu `update_retake_ultra.ps1 -Unattended -TargetCommit <sha>` yapar.
Betik yönetilen motoru durdurur, **tam o commit'e** ilerler, motoru yeniden
başlatır ve kalite sürümünü `/health` üzerinden doğrular. `-Unattended` elle
açılmış motoru durdurmaz ve `-Force` ile birlikte kullanılamaz.

## Geri alma

Motor yeni kalite sürümüyle doğrulanamazsa önceki commit'e dönülür
(`-RollbackTo`, `git reset --keep`: yerel değişiklik varsa reddeder). Motor
yeniden doğrulanır ve SHA "kötü" olarak işaretlenir. Aynı SHA bir daha
otomatik kurulmaz. Daha yeni bir düzeltme commit'i normal yoldan kurulur.

Betik hiçbir şeyi değiştirmeden reddederse (örneğin motor meşgul) sonuç
`deferred` olur ve sonraki kontrolde yeniden denenir.

## Veri

`~/.retake/auto-update.json` yalnız SHA, zaman damgası ve sabit karar
sözcüklerini tutar (`up-to-date`, `updated`, `rolled-back`, `ci-pending`,
`busy` …). Yol, jeton, fotoğraf veya konsol çıktısı yazılmaz. `/health`
yalnız kısaltılmış SHA ile özeti gösterir.

## Güvenlik notu

Otomatik güncelleme, `main`'e yazabilen herkesin kodunun bu bilgisayarda
çalışması demektir. Koruma şudur: yalnız `main`, yalnız fast-forward, yalnız
CI'ı yeşil commit kurulur, yerel değişikliğin üzerine yazılmaz. Hafize'nin
kendini geliştirme ajanı yalnız dal ve taslak PR açar, `main`'e merge etmez
(HAFIZE.md). Depo erişimi tehlikeye girerse `-Action Remove` ile kapatın.
