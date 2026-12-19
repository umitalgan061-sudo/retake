# Retake — sürüm durumu

Her bileşen ayrı doğrulanır. Web yayını, Windows motorunun veya iOS uygulamasının
güncellendiği anlamına gelmez.

| Bileşen | Sürüm | Doğrulama |
| --- | --- | --- |
| Web (Hosting) | R152 yenileme sonrası sonucu geri getirme (`retake-shell-v141`) yayına alınıyor; R151 bölgesel düzeltme belleği (v140) yayında; önceki canlı R144 (`cd373a8`, v139) | 19 Aralık: merge sonrası otomatik yayın, yayın iş akışı canlı bayt doğrulaması `verified=true` (158/158 örnek dosya, 0 fark) ve tüm yayın kümesi parmak izi (197 dosya); R145, R146 ve R148 birleşmelerinden sonra da aynı doğrulama yeşil |
| Kalite hattı (motor, main) | `portrait-quality-20261216-r135` (R143); R144–R148 motoru değiştirmedi | GitHub main. Bu, PC'deki motorun güncellendiği anlamına gelmez. |
| Yerel motor (PC) | **r125 (R124)**, 18 Aralık 16:11, kullanıcının `retake_full_validation.ps1` raporu | O anda main r126'ydı (5 dk önce birleşmişti); otomatik güncelleme açık, son kontrol tamam. RTX A4000 16 GB, sürücü 580.97, motorda CUDA açık; 15 FaceFusion modeli CRC32 ile doğrulandı, 0 uyuşmazlık. Test kataloğu boş. |
| Deneysel motor bayrakları (R118–R125, R128, R129) | Hepsi **varsayılan kapalı** | Gerçek GPU A/B yapılmadı. Doğrulama raporu her bayrağın açık/kapalı olduğunu motorun `/health` yanıtından okur. |
| Kişisel LoRA | deneme modu | Bağımsız doğrulama fotoğraflarıyla GPU A/B yapılmadı; varsayılan değil. |
| Test kataloğu | 21 senaryo tanımlı (R132 ile 13 yeni) | Hangi senaryoların kayıtlı olduğu yalnız PC'de görülebilir; doğrulama raporu "Hazır/Eksik" listesini verir. |
| Yayın politikası | `publish_policy.json` v1 | CI + deploy işinde zorunlu |
| iOS | SwiftUI temel; gerçek inference yok | Bu oturumda derleme/simülatör/cihaz yok |

### Kullanıcı tarafında bekleyenler (bağımsız paketler bunlar yüzünden durmaz)

1. `cd C:\AI\retake; .\tools\retake_full_validation.ps1` çalıştırıp özet metni sohbete yapıştırmak (sürüm, CUDA/VRAM, model bütünlüğü, katalog).
2. Eksik katalog senaryolarını web uygulamasındaki "Test kataloğuna kaydet" ile kaydetmek (özellikle güneş gözlüklü ve plaj/saç fotoğrafları).
3. `-Calistir hizli` ile hazır senaryoları gerçek GPU'da çalıştırmak; ardından tek tek deneysel bayrak açıp aynı senaryolarla A/B.

## Yayın geçmişi (bu program)

| Sürüm | PR | Commit | CI | Hosting | Canlı doğrulama |
| --- | --- | --- | --- | --- | --- |
| R50.1 (başlangıç) | #173 | `eb2967d` | yeşil | yayında | iş akışı başarılı |
| R51 | #174 | `64061a6` | yeşil | iş akışı "başarılı" ama deploy atlandı (örnek kontrol hatası) | **Başarısız**: canlıda GPS'li IMG_5473 eski baytlarla duruyor |
| R51.1 | #176 | `34af938` | yeşil | deploy denendi → HTTP 429 kota | Canlı değişmedi |
| R52 | #175 | `fde0116` | yeşil | kota nedeniyle bekliyor | — |
| R53 | #177 | `bbcf826` | yeşil | deploy denendi → HTTP 429 kota | — |
| R54 | #178 | `f6674be` | yeşil | kota temizlendikten sonra elle başlatıldı → **yayında** | `verified: true`, 0 uyuşmazlık; 14 GPS'li IMG_* ve README/belgeler 404 |
| R55 | #182 | `449d63c` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R55 araçları | #184 | `a22b9d9` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R56 | #185 | `f27a64c` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R57 | #186 | `d7392ae` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R58 | #187 | `78f4ad7` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R59 | #188 | `c1771b9` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R60 | #189 | `9e2471a` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R61 | #190 | `5ad487f` | yeşil | otomatik yayın (motor betiği; web değişmez) | Paket J/L: otomatik güncelleme güvenilirliği |
| R62 | #191 | `94a72d0` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R63 | #192 | `6b70484` | yeşil | otomatik yayın (motor işçisi; web değişmez) | Paket B: FLUX bellek hatasında aynı tohumla yeniden deneme |
| R64 | #193 | `5b71a6d` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R65 | #194 | `d2c9123` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R66 | #195 | `f244353` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R67 | #196 | `2540d8f` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R68 | #197 | `6da2109` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |
| R69 | #199 | `15c3c38` | yeşil | otomatik → **yayında** | `verified: true`, 158/158, 0 uyuşmazlık |

### R70 aday durumu (17 Aralık)

Web kabuğu v75: belirsiz poz için mevcut yerel yeniden çizim yolunu kullanıcı onayıyla öneren düzeltme. Motor revizyonu R69 olarak kalır (yeni motor karar kuralı değil, gölge plan düzeltmesi). CI, Hosting ve gerçek GPU doğrulaması bu kayıt sırasında bekliyor; R69 son doğrulanmış yayın.

### R71 aday durumu

Web kabuğu v76, opt-in aksesuar tercihleri; motor kalite revizyonu değişmez. CI/Hosting ve gerçek GPU doğrulaması bekliyor. Aksesuar segmentasyonu ve kalıntı doğrulaması henüz yok.

### R72 aday durumu

Motor R72 ve web kabuğu v77: CPU telemetrisi (yalnız rapor), örnek sınırı. CI/Hosting/PC doğrulaması bekliyor; gerçek GPU performansı henüz ölçülmedi.

R70 #201 ve R71 #202: main CI ve verified hosting başarılı. R72 #203: PR CI başarılı, merge c5e3286; main yayın/PC doğrulaması ayrı. R73 aday: gölge görsel ölçüm ve durgunluk, CI/Hosting/GPU bekliyor.

R74 aday: FLUX işçi süre ayrımı, motor R74/kabuk v79; CI, Hosting ve fiziksel GPU doğrulaması bekliyor.

R75 aday: varsayılan kapalı otomatik yerel alternatif karşılaştırma (web kabuğu v80, motor R74). CI/Hosting ve gerçek GPU doğrulaması bekliyor.

### R77 uzlaştırma adayı (17 Aralık)

R73 #204: main CI başarılı ve Hosting 49982690706 başarılı. R76 #207 merge c921ef54bffa; PR CI başarılı, main CI/yayın bu kayıtta bekliyor. R74 #205 ve R75 #206 önceki PR CI başarılı; R76 üstünde birleştirilen R77 adayı, motor r77/kabuk v81. Birleşik CI, yayın ve yerel GPU doğrulaması bekliyor. #153 eski dalı merge edilmez.

R78 aday: web kabuğu v82, motor r77; gerçek teslim seçimi ve rapor kapsamı düzeltmesi. Birleşik CI ve yayın bekliyor.

R79 aday: web kabuğu v83, nihai native PNG koruma kapısı. CI/Hosting ve gerçek tarayıcı testleri bekliyor.

R80 aday: yerel benchmark ölçümleri ve karşılaştırma izolasyonu, web ve motor revizyonu değişmez. CI bekliyor.


### R81 — doğrulanmış native teslim ve aday kanıtı

R78–R80 ana dala alındı (PR #209–211). R81: replace modunda nihai PNG kanıtı başarısız/ölçülemeyen adayın motor kopyası normal sonuç olarak verilmez. Baş kapısından geçen doğrulanmış diğer adaylar değerlendirilir; hiçbiri geçmezse önceki sonuç korunur. Compare modu açıkça motor kopyası ve doğrulanmış native karşılaştırmayı ayırır. Ölçüm, yeniden çözülmüş RGBA ile sınırlıdır; motorun kalite revizyonu r77, web kabuğu v84. Yeni model veya kalibre edilmemiş kalite eşiği yok. Gerçek tarayıcı ve GPU A/B bekliyor.


### R82 — sonuç kökeni ve yerel web benchmark izolasyonu

Motor r77 ile web kabuğu v85 ayrı izlenir. Sonuç oluşturulduğunda web kabuğu kaydedilir; sonradan açık olan sayfadan sürüm tahmin edilmez. Kimlik pekiştirmesinde önceki PNG kanıtı yalnız ara aşama kanıtıdır, nihai çıktı değildir. Eksik indirilen adayın sıra numarası boş bırakılır; listeler kaymaz. `quality_benchmark.py report-web` aynı motor revizyonunda iki doğrulanmış web kabuğunu karşılaştırır; bilinmeyen sürümleri dışlar. Gerçek GPU/tarayıcı doğrulaması bekler; kalite kararını değiştirmez.


### R83 — referans kapsamı ve gölge poz/kalite önerisi

Kullanılabilir referanslar sıralama bütçesinden önce filtrelenir; kullanılamayan bir dosya FLUX'un sınırlı referans yuvasını tüketmez. Öz-test hedefi dışlanmaya devam eder. Mevcut poz-önce sıralama korunur; alternatif poz ve kalite sıralamasının örtüşmesi yalnız gölge modda, toplam sayılar olarak raporlanır (referans kimliği, embedding ve dosya yok). Eksik poz/kalite ölçümü alternatif kazanç sayılmaz. Web kabuğu v86, motor r77. Yeni model yok; fiziksel GPU A/B açık.

R83 #214 merge cc2c7b9, CI başarılı; main yayın ayrıca doğrulanır. R84 aday: motor r84 ve kabuk v87, deneysel ten onarımı yeniden ölçüm/geri alma. CI ve fiziksel GPU doğrulaması bekliyor.

R85 aday: motor r85, kabuk v88, açık izinli deneysel erken grid durdurma. CI/Hosting ve GPU A/B bekliyor.

R86 aday: motor r86, kabuk v89, yerel BiSeNet semantik segmentasyon adaptörü; CI/Hosting ve gerçek model doğrulaması bekliyor. Onarım yok, deneysel kapalı.

R86 #217 merge 378e54b; PR CI 359 JS + 976 Python başarılı. R85 Hosting 49993457248 HTTP 429; son doğrulanmış canlı R83. R87 aday: geçmiş kota engeli, salt okunur yayın boyutu ve prune güvenlik kontrolü. CI bekliyor; gerçek Firebase kota verisi alınmadı, hiçbir yayın silinmedi.

R88 aday: motor r88, web kabuğu v90, deneysel gerçek semantik donor piksel onarımı. CI bekliyor, fiziksel doğrulama açık; Hosting kota engeli sürüyor.

R87 main CI 360 JS + 980 Python başarılı; Hosting 50000312269 kota korumasıyla deploy öncesi durdu. R88 #219 merge 1bd04d3, PR CI 361 JS + 983 Python başarılı. R89 aday: yerel kalibrasyon laboratuvarı, motor r89/kabuk v91; gerçek GPU ve CI/yayın bekliyor.

R90 aday: yerel web başlatıcı ve sabit commit snapshot, web/motor revizyonu R89 ile aynı. CI bekliyor; Firebase yayın değil.

R91 aday: kalibrasyon makbuzları ve gerçek motor PNG çözme, eşli fark raporu. Motor r89 ve web kabuğu v91 değişmez. CI, fiziksel GPU ve Firebase yayın doğrulaması ayrı.

R91 #223 merge 5e1e9e7; PR Web quality 50022958520 başarılı. R92 aday: web kabuğu v92, motor r89 değişmez; native PNG geometri ölçümü ve motor kimlik kapsamı etiketi. Main CI, Hosting ve fiziksel tarayıcı/GPU ayrı doğrulanır.

R94 aday: web v93, motor r89; yerel referans kapsamı ve 2B geometri paneli. CI, Hosting ve gerçek tarayıcı doğrulaması ayrı.

### R102–R124 yayın kaydı (18 Aralık)

R102–R114 (#235–#247), R115 #248, R116 #249, R117 #250, R118 #251, R119 #252, R120 #253, R121 #254, R122 #255, R123 #256 (`5ed8ce7`, hosting 50294874790) ve R124 #257 (`15ff610`, hosting 50297910090): her biri CI (test + windows-startup) yeşil, otomatik yayın `verified: true`, 158/158, 0 uyuşmazlık. Hepsinde yeni karar mantığı gölge modda veya varsayılan kapalı bayrak arkasındadır; gerçek GPU ölçümü yoktur.

### R132 — tek komutluk tam doğrulama

`tools/retake_full_validation.ps1` + `.py`: depo / GitHub main / yerel motor / web sitesi sürümlerini ayrı ayrı okur ve karşılaştırır, CUDA ve VRAM, FaceFusion model CRC32 bütünlüğü, test kataloğu, deneysel bayraklar; istenirse hazır senaryoları çalıştırır ve önceki doğrulamayla karşılaştırır. JSON + HTML rapor yalnız PC'de kalır.


### R126 — saç uyumu ölçümü

`X-Retake-Hair-Match`: yüz değiştirmede girişten kalan saç bandı (göreli açıklık, renk, yoğunluk) 25 referansla karşılaştırılır; yalnız rapor ve "Baştan çiz" önerisi, yöntem seçimi değişmez. Motor r128, web v123. GPU ve gerçek fotoğraf doğrulaması kullanıcıda.

### R127 — gözlük kalıntısı ikinci bakışı

Yalnız web (v124): yeniden çizim adaylarında R73 göz çevresi çizgi ölçümünden kalıntı kararı; etiket, bildirim ve tanı. Aday seçimi değişmez. Gerçek fotoğraf doğrulaması kullanıcıda.

### R128 — ifade kilidi ve onarımların kimlik etkisi

`X-Retake-Restoration-Identity` (rapor) ve `RETAKE_REDRAW_EXPRESSION_LOCK=1` (kapalı). Motor r129, web v125. GPU A/B kullanıcıda.

### R129 — bölge bazlı öz düzeltme

`RETAKE_SELF_CORRECTION_REGIONS=1` (kapalı), komşu bölge koruması ve süre bütçesi (30 sn). Motor r130, web v126. GPU A/B kullanıcıda.

### R130 — düzenleme yolları haritası

`/health` `orchestration` (yalnız rapor), doğrulama aracı ve tanı satırı. Motor r131, web v127. Yönlendirme değişmedi.

### R131 — GPU süre dağılımı

Yalnız doğrulama aracı ve katalog özeti değişti; motor (r131) ve web (v127) aynı. GPU ölçümü kullanıcıda.

### R132 — çalışma koşulları

Yalnız test laboratuvarı ve doğrulama aracı değişti; motor (r131) ve web (v127) aynı. Gerçek GPU karşılaştırması kullanıcının çalıştırmasıyla gelecek.

### R133 — kalibrasyon bağımsız testi

Motor r132 (öğrenmede bağımsız test işi ayrımı, gölge başlık, yedekli sıfırlama ucu), web v128 (tanı satırı). Seçim kuralları değişmedi. Gerçek GPU verisi kullanıcının işlerinden birikecek.

### R134 — sonuç inceleme penceresi

Web v129 (İncele penceresi: yakınlaştırma, kaydırma, önce/sonra, tam ekran, klavye; favoriler). Motor değişmedi (r132). Yalnız görünüm: sonuç pikselleri ve indirme aynı. Gerçek cihazda (telefon) dokunmatik sıkıştırma bu oturumda denenmedi; birim testleri hesapları doğrular.

### R135 — adayları yan yana karşılaştırma

Web v130 (Karşılaştır seçimi, Yan yana düzen, sonucun indirme gücünde gösterimi). Motor değişmedi (r132). Yalnız görünüm. Telefonda dokunmatik kullanım bu oturumda denenmedi.

### R136 — isteğe bağlı kalıcı görünüm geçmişi

Web v131 (varsayılan kapalı "Son oturumu bu tarayıcıda sakla"; IndexedDB, ağ isteği yok; onaylı geri yükleme ve silme; favori ♥). Motor değişmedi (r132). Gerçek tarayıcıda IndexedDB'ye büyük görsel yazma bu oturumda denenmedi; birim testleri kayıt kurallarını doğrular.

### R137 — iş iptali

Motor r133 (`/api/jobs/<id>/cancel`, güvenli noktada `JobCancelled`, temizlik ve kilit bırakma testli), web v132 ("İptal et" düğmesi, iptalin sakin gösterimi). Karar mantığı değişmedi; iptal istenmedikçe iş aynı. PC'deki motor kendi otomatik güncellemesiyle r133'e geçer; bu oturumda doğrulanmadı. Gerçek GPU'da iptal süresi ölçülmedi.

### R138 — bölgesel düzeltme fırçası

Yalnız web (v133): "Düzelt" penceresi, geri al/yinele, sonuç yeni görünüm olarak eklenir. Motor değişmedi. Gerçek telefonda bellek ve dokunmatik fırça denemesi yapılmadı.

### R139 — motor ve GPU durum merkezi

Yalnız web (v134): motor kartı altında `/health`'ten okunan durum satırları. Motor değişmedi. PC'deki motorun gerçek yanıtıyla bu oturumda denenmedi (motora buradan erişilemiyor); satırlar test verisiyle doğrulandı.

### R140 — kalite kontrol merkezi

Yalnız web (v135): seçili görünüm için 10 kontrol satırı. Motor değişmedi. Gerçek bir sonuçla bu oturumda denenmedi; satırlar test başlıklarıyla doğrulandı.

### R141 — düşük disk koruması

Motor r134 (iş başlamadan disk denetimi, 507), web v136 (Disk satırı). Karar mantığı değişmedi; yeterli disk varken iş aynı. PC'deki motor kendi otomatik güncellemesiyle r134'e geçer; bu oturumda doğrulanmadı.

### R142 — yarım kalan iş

Yalnız web (v137): yenileme/çıkış onayı, motorda kalan işi görme ve durdurma. Motor değişmedi. Gerçek tarayıcıda yenileme denemesi bu oturumda yapılmadı.

### R143 — model bütünlüğü

Motor r135 (açılıştan sonra boştayken tek CRC denetimi, yalnız rapor), web v138 (Modeller satırı). Karar mantığı değişmedi. PC'deki motor kendi otomatik güncellemesiyle r135'e geçer; gerçek modellerle bu oturumda denenmedi.

### R144 — güncellemede düşük disk

Otomatik güncelleme aracı: 1 GB altında `low-disk` ile bekler. Web v139 (etiket). Motor değişmedi. PC'deki güncelleme aracı bir sonraki başarılı güncellemeyle bu kuralı alır; bu oturumda doğrulanmadı.

### R145 — güvenilirlik matrisi

Yalnız yerel doğrulama aracı: raporda 12 durumluk güvenilirlik bölümü. Web ve motor değişmedi. Kullanıcının bilgisayarında çalıştırılmadı; `cd C:\AI\retake; .\tools\retake_full_validation.ps1` ile görülebilir.

### R146 — entegrasyon denetimi

Yalnız test (CI koruması). Web ve motor değişmedi; entegrasyon hatası bulunmadı.

### R148 — sürüm başına görsel karşılaştırma

Yalnız yerel test aracı. Web ve motor değişmedi. R147 (gerçek GPU benchmarkı) kullanıcının bilgisayarında bekliyor.

### R149–R150 — optimizasyon ve kararlı sürüm: durum

**R149 (optimizasyon) gerçek GPU ölçümünü bekliyor.** Bu ortamda GPU yok; ölçülmemiş hız kazancı iddia edilmez ve kaliteyi düşüren hızlandırma açılmaz. Ölçüm altyapısı hazır: aşama süreleri ve darboğaz sınıflaması (`X-Retake-Stage-Timing`, `X-Retake-Stage-Resources`), sürüm karşılaştırması (R148) ve tek komutluk doğrulama raporu. Optimizasyon adayları ancak R147 çalışmalarındaki ölçülen en uzun aşamalara göre seçilecek.

**R150 (kararlı sürüm) adayı: web `retake-shell-v139` + motor `portrait-quality-20261216-r135`.** Kararlı ilan edilmedi, çünkü programın kuralı gereği gerçek GPU testi (R147) olmadan başarı ilan edilmez. Aday için durum:

| Katman | Durum |
| --- | --- |
| Web | Canlıda, bayt bayt doğrulandı (158/158, 197 dosya parmak izi) |
| Motor (main) | r135; CI yeşil (Linux testleri + Windows açılış testi) |
| Motor (kullanıcının PC'si) | Son doğrulanan r125 (18 Aralık 16:11); r135'e otomatik güncelleme bu oturumda doğrulanmadı |
| Deneysel bayraklar | Hepsi kapalı |
| Kişisel LoRA | Deneme modu, varsayılan değil |
| Gerçek GPU benchmarkı | Yapılmadı (kullanıcının bilgisayarında bekliyor) |

Kararlı ilan için kullanıcının bilgisayarında yapılacaklar (sırayla):

1. `cd C:\AI\retake; .\tools\retake_full_validation.ps1` — motorun r135'e geçtiğini, modellerin ve diskin durumunu ve 12 güvenilirlik satırını gösterir.
2. Web uygulamasında 14 senaryodan en az birkaçını "Test kataloğuna kaydet" ile kaydet.
3. `cd C:\AI\retake; .\tools\retake_full_validation.ps1 -Calistir hizli` (ardından gerekirse `-Calistir tam`) — gerçek GPU kimlik, doğallık, süre, VRAM/RAM, saç, ayrıntı ve başarısızlık ölçümleri.
4. Stüdyo özelliklerini telefonda ve bilgisayarda dene: inceleme, karşılaştırma, kalıcı geçmiş, iptal, bölgesel düzeltme, durum merkezi, kalite kontrol.
