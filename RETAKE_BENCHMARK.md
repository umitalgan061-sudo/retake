# Retake — uçtan uca benchmark (R132; ilk gerçek GPU işi R147, 21 Aralık)

Bu belge **nasıl ölçüldüğünü** ve **neyin ölçülmediğini** kaydeder. Sayı yalnız kullanıcının PC'sinde gerçek GPU ile üretilmiş bir rapordan gelir; bu oturumda (bulut) GPU yoktur, burada hiçbir hız veya kalite sonucu üretilmez.

## Tek komut

```powershell
cd C:\AI\retake
.\tools\retake_full_validation.ps1                    # sürümler, CUDA/VRAM, model bütünlüğü, katalog (GPU işi yok)
.\tools\retake_full_validation.ps1 -Calistir hizli    # + hazır senaryoları yerel motorda çalıştır
.\tools\retake_full_validation.ps1 -Calistir tam -Senaryo paris-gozluk,plaj-sac
```

Rapor: `%USERPROFILE%\.retake\validation\<zaman>\rapor.json` ve `rapor.html`. Fotoğraf, dosya adı, yerel yol, EXIF/GPS, jeton ve kullanıcı adı içermez; sonuç görüntüleri kaydedilmez (`--goruntu-kaydetme`). Hiçbir şey dışarı gönderilmez; yalnız sürüm karşılaştırması için GitHub'dan `git fetch` ve web sitesinin `retake-release.json` / `sw.js` dosyaları okunur (`-Cevrimdisi` ile atlanır).

## Senaryolar (21)

Kayıt web uygulamasından yapılır ("Test kataloğuna kaydet"); istek yalnız PC'deki `~/.retake/benchmark` altında kalır.

| Kod | Senaryo | Ne ölçmek için |
| --- | --- | --- |
| `paris-gozluk` | Güneş gözlüklü | R127 aksesuar kalıntısı (çerçeve, sap, yansıma, burun izi) |
| `plaj-sac` | Plaj (saç farkı) | R126 saç/baş aktarım modu; kaynak saçının kalması |
| `onden`, `profil` | Tam önden / profil | R124 anatomi ve poz |
| `gece`, `sert-gunes` | Düşük ışık / sert güneş | R123 sahne tonu, R110 ışık profili |
| `sakalli`, `gulumseme`, `kapali-agiz` | Sakal, gülümseme, kapalı ağız | R121/R122 dudak, diş, sakal; ağzın açılıp kapanmaması |
| `uzak`, `kucuk-yuz`, `yuksek-cozunurluk` | Ölçek | Tarayıcı baş ölçeği → tam çözünürlük yerleşimi, süre ve VRAM |
| `kismi-ortulme`, `karmasik-arka-plan` | Örtülme / arka plan | Maske taşması, arka plan bozulması |
| `kar`, `scooter`, `ayna-tisortsuz`, `ayna-pembe-sac`, `kafe`, `koltuk`, `diger` | R105 ilk katalog | Geçmiş karşılaştırmalar |

## Her çalışmada kaydedilen

Senaryo başına: motor revizyonu, mod (hızlı/tam), tohum ve parametreler motorun kendi başlıklarından, kimlik (ArcFace kosinüsü — **yüzde değildir**), doğallık, motor süresi, VRAM ve RAM tepe, aşama darboğazları, çok amaçlı vetolar (göz, bakış, ağız, dudak, sakal, ton), deneysel bayrakların durumu. Bir önceki doğrulama raporu varsa senaryo senaryo "iyileşme / aynı / gerileme / ölçülmedi" karşılaştırması yazılır. İlk çalışma bir sonrakinin tabanıdır.

## Kurallar

- Ölçülemeyen alan "ölçülmedi" yazılır; varsayılan iyi değer atanmaz.
- Simülasyon veya sahte motor testleri GPU sonucu gibi sunulmaz (CI testleri yalnız mantığı sınar).
- Deneysel bayrak, aynı senaryolar bayrak kapalı ve açıkken çalıştırılıp karşılaştırılmadan varsayılan yapılmaz.
- Hız hedefleri (hızlı 15–45 sn, dengeli 45–120 sn, ultra 2–5 dk) **hedeftir**, ölçülmüş sonuç değildir. Bilinen son ölçüm: ultra iş yaklaşık 27 dk (kullanıcı raporu); darboğaz kırılımı R131'de raporun aşama süreleriyle ölçülecek.

## Ölçüm geçmişi

| Tarih | Motor | Senaryo sayısı | Kaynak |
| --- | --- | --- | --- |
| 18 Ara 16:11 | r125 | 0 (katalog boş) | İlk doğrulama raporu: yalnız sürüm/donanım/model bütünlüğü; GPU senaryo çalıştırması yok |

## R131 — aşama süreleri

Doğrulama aracının senaryo tekrarı (`-Calistir hizli|tam`) her senaryo için motorun kendi aşama sürelerini saklar. Rapor: toplam süre, en uzun üç aşama ve payı, aşamaya atanmamış süre; önceki doğrulamaya göre %10 ve 5 sn'den büyük aşama değişimleri. Bu oturumda GPU ölçümü yapılmadı; 27 dakikalık işin dağılımı kullanıcının çalıştırmasıyla gelecek.

## R132 — aynı koşullarla karşılaştırma

Her çalışma `run.json` içine koşullarını yazar: deneysel bayraklar, kimlik modelleri, yeniden çizim modeli, yüz iyileştirme, piksel büyütme, varsayılan derinlik, CUDA, öz düzeltme bütçesi ve yeniden çizim tohumları. Girdi, kaydedilen isteğin aynen tekrarıdır; motor sürümü çalışma boyunca sabitlenir (R116). `retake_benchmark.py karsilastir --onceki A --yeni B` ve doğrulama aracı önce koşul farklarını yazar; bayrak veya model farkı varsa sonuç farkı motora atfedilmemelidir. Kapsam: motor aşamaları; tarayıcının baş ölçeği seçimi ve tam çözünürlükte yerleştirme tekrarda yok. Bu oturumda GPU çalıştırması yapılmadı.

## R133 — öğrenilmiş sıra için bağımsız test

Öğrenilmiş Ultra sırası her kişinin her beşinci işini öğrenmeye katmaz; o işte ölçülen varyasyon sıralamasını öğrenilen ortalamalarla karşılaştırır. Uyum 0,50 rastgele düzeydir; en az 10 karşılaştırmada ≥ 0,60 "destekleniyor" sayılır. Doğrulama raporunun "[Kalibrasyon]" bölümü bu sayıları verir. Bu oturumda GPU verisi yok; ilk gerçek değerler kullanıcının Ultra işlerinden gelecek.

## R148 — karşılaştırmaya görsel denetimler

`retake_benchmark karsilastir` artık kimlik, doğallık, süre ve bellek yanında saç uyumu, bölgesel ayrıntı kontrolü, yeniden çizimde baş kutusu dışı piksel ve FLUX yeniden denemesini de iki sürüm arasında karşılaştırır. Bu ortamda gerçek GPU çalışması yapılmadı; sayı üretilmedi.

## R134–R145 — benchmark etkisi yok

Web görünümü (inceleme, karşılaştırma, kalıcı geçmiş) ve iş iptali eklendi; iptal istenmedikçe motor yolu aynı, tekrar oynatma değişmedi, yeni ölçüm yok.

## İlk gerçek GPU işi (21 Aralık 2026)

Kaynak: kullanıcının tanı raporu, RTX A4000 16 GB, motor r135. Tek iş; senaryo kataloğundan değil.

| Ölçü | Değer |
| --- | --- |
| Derinlik / tur | En yüksek, 24/24 doğrulanmış |
| Toplam süre | 2643 sn (44 dk) |
| En uzun aşamalar | birleştirme 674 sn ×24 · son fotogerçekçilik 483 sn ×6 · kimlik geçişi 444 sn ×24 · ölçüm 348 sn ×24 |
| GPU | VRAM tepe 7524 MB, ortalama kullanım %12; birleştirmede örneklerin %84'ünde boşta |
| Sistem RAM | tepe 32196/32458 MB (diğer programlar 19,6 GB) |
| Kimlik kosinüsü | 0,820 (giriş −0,027; kişinin fotoğraf düzeyi 0,8925) — yüzde değildir |
| Doğallık | 77/100 (ışık 54, kenar 72, doku 73) |
| Uyarılar | sakal açık ve yumuşamış, dudak açık |
| Gölge: uyarlamalı tur | 8. turda dururdu, ~14 dk kazanç, seçim değişmezdi |
