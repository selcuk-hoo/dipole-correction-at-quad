# MGF — 24 Eylül 2026 kaynak kopyası

Bu klasör, dönen bobin sisteminin bilgisayar uygulaması ve RP2350 firmware kaynaklarını içerir.

- `host/`: PySide6 masaüstü arayüzü, bağlantı/protokol, örnek işleme ve manyetik analiz.
- `src/`, `include/`: rotor/stator firmware ve ortak protokol.
- `lib/`: ADS1263, W5500 ioLibrary ve PIO programları.
- `CMakeLists.txt`: `rotor` ve `stator` firmware hedefleri. Raspberry Pi Pico SDK 2.2.0 ve uygun ARM toolchain sistemde ayrıca kurulu olmalıdır.

Masaüstü uygulamasını `host/` çalışma dizininden `python radarMGF.py` komutuyla başlatın; Python bağımlılıkları `host/requirements.txt` içindedir. Firmware derlemesi Pico SDK ortamı hazırlandıktan sonra bu klasörde CMake ile yapılır.

## Merkezleme ölçüm penceresi

Kuadrupol merkezleme (depo kökündeki `merkezleme` programı) için büyük arayüze gerek yoktur; tek pencerelik minimal bir program vardır:

```bash
cd host
python merkezleme_olcer.py        # parametreler: ../merkezleme_olcer.yaml
```

Pencere cihaza bağlanır, ADC'yi ayarlar (32×, 7200 SPS, Sinc4, Voltage), seçilen düz bobini (varsayılan Düz bobin A, AIN2-AIN3; 6 Kasım'a kadar yanlışlıkla Morgan A, AIN0-AIN1 okunuyordu) okur ve motoru döndürür (en fazla 23 Hz). "Merkezleme'ye yaz" açıkken kendi kendine döner: `veri_kilidi/.kilit` yoksa (merkezleme yeni akımları ayarlamış demektir) kilidin silinmesinden SONRA gelen veriden ölçer ve kilidi yazar. Aynı anda depo kökünde `python -m merkezleme --dosyadan` (yarı otomatik) ya da `--otomatik --dosyadan --canli` (tam otomatik) çalıştırılır. Durdur, pencereyi kapatma ve her hata durumunda motor önce durdurulur, sonra servo kapatılır. Tema (açık/koyu) pencereden değiştirilebilir; **Yardım** düğmesi (F1) kısa bir kullanım kılavuzu açar.

**Ölçüm süresi:** her ölçümde kullanılan veri süresi pencereden ayarlanır (varsayılan 2 s, en fazla cihaz arabelleğinin tuttuğu ~125 s). Rastgele gürültü 1/√süre ile azalır (testle doğrulandı: 8 s, 2 s'ye göre ~2 kat az saçılım). Dönmeyle eşzamanlı hatalar (bobin geometrisi, enkoder doğrusalsızlığı, mekanik titreşim) ve yavaş sürüklenme azalmaz; merkezleme'nin her adımı da o kadar uzar.

**Merkezleme olmadan ölçüm:** "Merkezleme'ye yaz" kapalıyken program her ölçüm süresinde bir sürekli ölçüm alır (birbiriyle örtüşmeyen pencereler); "Tek ölçüm" her zaman kullanılabilir. "Kaydet" açıkken (varsayılan) kayıtlar kendiliğinden depo kökündeki `kayitlar/<tarih_saat>/` klasörüne gider, program her açılışta yeni bir klasör açar: `olcumler.csv` (her ölçüm: hız, sinyal tepesi, faz ofseti, G, x_c, y_c ve n = 1..6 için b_n, a_n, Tesla), motor hızı her oturduğunda 10 s ham veri (`ham_<saat>_hiz_oturdu.csv`, süre `olcum.hiz_oturunca_kayit_s`), sürekli ölçüm dışındaki her ölçümün kullandığı ham veri (`ham_<saat>_olcumNNN_<tür>.csv`, NNN = olcumler.csv satırı), elle "Kaydet" ile alınan ham veri (`ham_<saat>_elle.csv`) ve pencere günlüğü (`gunluk.txt`). `./merkezle` ile çalışıldıysa merkezleme'nin çıktı klasörü de oraya `merkezleme` adıyla bağlanır. 4 Kasım'a kadarki kayıtlar `donen_bobin/olcumler/` içinde.

**Çok kutuplar sekmesi:** n = 1..6, logaritmik eksende. "Göster": normal ve skew yan yana (çubuk yüksekliği mutlak değer; içi boş çubuk negatif; etikette işaretli değer) ya da genlik |C_n|. "Ölçek": gerçek alan (Tesla, r_ref'te), n = 1'e göre ya da n = 2'ye göre (o mertebenin genliği 1). Çubuklar son 20 ölçümün karmaşık ortalamasıdır (faz kararlı olduğundan gürültü √N ile azalır); hata çubuğu tek ölçümlerin saçılımıdır, çubuktan uzunsa o terim gürültünün altındadır. Ortalama kanal, hız, ölçüm süresi ya da faz ofseti değişince (ve "Ortalamayı sıfırla" ile) sıfırlanır.

**Bobin akısı sekmesi:** son ölçüm penceresinde bobinden geçen akı (gerilimin zaman integrali), bütün turlar enkoder açısına göre üst üste; üzerindeki çizgi uydurulan harmoniklerin toplamıdır. Noktalar çizgiye oturuyorsa ölçüm sağlıklıdır; turlar arasında kayma ya da sıçrama açı, örnek kaybı ya da doyma sorununu gösterir.

**Bobin duyarlılığı:** bobinin n. mertebeye duyarlılığı n·K_n = −2i·R^n·sin(nα)/r_ref^(n−1) ile orantılıdır; burada R = √(20² + 10²) = 22.4 mm iletkenlerin eksene uzaklığı, α = 26.6° iletkenlerin bobin ortasından açısal yarı aralığıdır. sin(nα) yüzünden duyarlılık n = 3 civarında en yüksek, n = 6'da düşük, n ≈ 7'de neredeyse sıfırdır. Gerilimdeki gürültünün C_n'ye yansıması, n = 1'e göre: n = 2..5'te 0.6–0.95 kat, n = 6'da ~2.2 kat (n = 7 ölçülmez, ~8 kat olurdu).

**Referans mıknatısla sıfırla:** enkoderin sıfırı her açılışta değişir. Referans dipol mıknatısı takılıyken bu düğmeye basılınca faz ofseti, o alan saf normal ve pozitif (b0 > 0, a0 = 0) görünecek şekilde ayarlanır. Bu yalnızca raporlanan x/y yönlerini belirler; düzeltmenin yakınsamasını etkilemez. Faz ofseti **her bobin için ayrıdır** (dik iki bobin dönen çerçevede 90° farklı durur); bobin değiştirince o bobin için de referans alınmalıdır, alınmadıysa pencere ve günlük uyarır.

**Gecikme ölç (iki yön):** ADC örneği (Sinc4 filtresi) ile enkoder açısı (stator ~1 ms'de bir okur, RS485'le rotora gönderir) arasında sabit bir zaman gecikmesi vardır. Sabit hızda bu yalnızca bir açı ofsetidir (referans giderir); ama tur içi hız dalgalanmasında güçlü n=2'yi n=1/n=3'e karıştırır (simülasyonda 0,5° dalgada ~5 µm, 2° dalgada ~19 µm sahte merkez kayması). Düğme bir pencereyi bu yönde, motoru ters çevirip bir pencereyi öbür yönde alır; gecikme iki yön arasındaki faz farkından bulunur (yöne bağlı mil burulması/boşluk da buna katılır). Ölçülen değer `olcum.gecikme_ms`'e yazılmalıdır; faz ofseti yeni gecikmeye kendiliğinden taşınır. Bilinen gecikmeyle tek yönlü ölçüm, simülasyonda 2° dalgada bile 0,1 µm içindedir.

**Sağlık kontrolü ve çerçeve kilidi:** iki ölçüt var: akı uydurmasının artığı (`olcum.artik_esigi`, varsayılan 2e-2; mıknatısın 1 kHz %1 modülasyonu açıkken sağlıklı ölçümde bile ~6e-3 olur) ve okuma saati basamağı (`olcum.basamak_esigi`, 0.5 örnek). İkincisi örnek kaybını doğrudan yakalar: enkoder okumaları stator saatine bağlı düzenli aralıklarla gelir; bir ADC örneği kaybolursa sonraki bütün okumalar bir örnek kayar ve okuma saati artığında kalıcı bir basamak kalır. Basamak, her noktanın iki yanındaki 400 okumanın medyan farkının en büyüğüdür (26 Kasım raporu Ö1, 11 Aralık 2026). Kayıtlı 1340 ham ölçümde (11 Aralık dahil; `raporlar/lab_testleri_2026-12-11/analiz.py`): sağlıklı 1304 ölçümde medyan 0.14, en büyük 0.41 (2 s) ve 0.35 (10 s); kayıplı 36 ölçümde 0.54–133. Eski ölçüt (kayan medyanın tepe-tepesi, `sicrama_esigi`) aynı sağlıklı ölçümlerin 276'sında 0.6'yı aşıyordu; artık reddetmez, günlükte yan yana yazılır. Biri aşılırsa ölçüm merkezleme'ye yazılmaz ve bir sonraki pencereyle yeniden alınır (Ö2). Motor yalnızca kalıcı bozuklukta durur: uydurma büsbütün tutmuyorsa (artık eşiğin 10 katından fazla) üst üste 3, her türlü retten üst üste 10 retten sonra. Eskiden her türlü 3 ret motoru durduruyordu. Kayıplı ölçümlerin çoğu motor başlarken ya da kanal değişiminden hemen sonra alınan ilk penceredir. Stator'un attığı bozuk ADC örnekleri (durum paketindeki RS485 sayacı) günlüğe yazılır. "Merkezleme'ye yaz" açıkken bobin, hız, referans ve gecikme değiştirilemez.

### Fizik

`host/mgf/merkezleme_koprusu.py` bobin gerilimini zamana göre integre ederek akıyı bulur (Φ = −∫V dt, yamuk kuralı; yamuk kuralının harmonik başına küçük kazanç hatası düzeltilir) ve akıyı enkoder açısına göre en küçük kareler ile harmoniklere ayırır (sabit + zaman polinomu + 1..15. harmonik; 1..6 raporlanır). Hız hiç kullanılmaz: dönüş yönü ve hız dalgalanması sonucu etkilemez; tek koşul ADC örneklerinin zamanda düzgün ve kayıpsız olmasıdır. Enkoder açısındaki ~1 ms'lik merdiven, taze okumaların düzenli okuma saatine oturtulması ve kübik enterpolasyonla giderilir. Bobin geometrisinden (5 sarım, 135 mm, 20 mm yarıçapta 90°'lik teğet yay; 6 Kasım'a kadar yanlışlıkla 100×20 mm, eksene 20 mm) her mertebenin duyarlılığını hesaplayarak C₁..C₆'yı Tesla cinsinden, merkezleme'nin konvansiyonunda (r_ref = 25 mm) verir. Bu sayede merkez `z_c = −r_ref·C₁/C₂` gerçek uzunluk biriminde çıkar; ADC/elektronik kazanç hatası iki harmoniği aynı oranda etkilediğinden merkezi değiştirmez. n=1 sonucu `magnetic_analysis.py`'deki Bx/By formülüyle birebir aynıdır (testle doğrulanmıştır).

Bütün sayılar `merkezleme_olcer.yaml`'dadır. Açılışta `r_ref` ve birimin merkezleme yapılandırmasıyla tutarlılığı kontrol edilir.

### Makro komutu

Büyük arayüzün makro sisteminde `MERKEZLEME_OLCUM` komutu aynı hesabı tek seferlik yapar ("Merkezleme Kuadrupol Olcumu" hazır makrosu). Sürekli otomatik ölçüm için minimal pencere tercih edilmelidir.

Sistemin nasıl çalıştığı, zayıf yanları ve açık hatalar: [`DONEN_BOBIN_REHBERI.md`](DONEN_BOBIN_REHBERI.md). Hangi sistematik hatanın nasıl ve ne kadar düzeltildiği: [`SISTEMATIK_HATALAR_RAPORU.md`](SISTEMATIK_HATALAR_RAPORU.md).

### Lab doğrulama planı

1. **Tekrarlanabilirlik:** sürekli ölçümde x_c, y_c saçılımı; ölçüm süresini 2 → 8 s yapınca ~2 kat azalmalı.
2. **Gecikme:** "Gecikme ölç" iki-üç kez; değerler birbirine µs düzeyinde yakın olmalı (beklenen ~0,1–0,3 ms). `olcum.gecikme_ms`'e yazın.
3. **Yön karşılaştırması:** gecikme ayarlıyken aynı alanı +23 ve −23 Hz'de ölçün (Gecikme ölç sonrası motor ters yönde kalır); C₁..C₆ yön içinde ve yönler arasında aynı olmalı.
4. **İşaret/el kuralı:** mıknatısı (ya da bobini) bilinen bir miktar +x yönünde kaydırın; x_c beklenen işaret ve büyüklükte değişmeli (y için de). Yanlışsa kanal kutupları ya da bobin tipi ters demektir.
5. **Mutlak ölçek:** bilinen gradyen |C₂|/r_ref ile karşılaştırılır (K₂'yi, dolayısıyla bobin alanını/sarım sayısını doğrular). Merkezin ölçeği K₂/K₁'ye bağlıdır (eksene uzaklık); bunu 4. maddedeki bilinen kaydırma doğrular.
6. **Referans:** referans sonrası referans mıknatıs b0 > 0, a0 ≈ 0 vermeli; bobin 1 ve bobin 2 (dik) aynı C_n'leri vermeli.
7. **Sağlık ölçütleri:** sağlıklı ölçümlerde pencerede görünen "Artık / saat sıçr." ne düzeyde? Eşikler (2e-2 ve 0.6) gerçek gürültüye göre ayarlanabilir. Reddedilen ölçüm sık geliyorsa günlükte RS485 uyarısı olup olmadığına bakın.

**Bağlantı kopması:** firmware TCP bağlantısı kopunca motoru durdurmaz; motor son hızında dönmeye devam eder. Program yeniden bağlanınca normal durdurmadaki gibi önce hızı sıfırlar, motor durunca (ya da zaman aşımında) servoyu kapatır. Firmware'e bağlantı kopunca motoru rampalı durduran bir bekçi eklenmesi önerilir.

**Gecikme ve referans güvenilirliği:** fazın artıktan tahmin edilen belirsizliği büyükse (gecikmede ±2 µs, referansta ±0,05° üstü; mıknatıs yok, yanlış kanal ya da sinyal çok zayıf) ölçülen değer uygulanmaz, günlüğe nedeni yazılır.

**Bilinen sınırlama (protokol 2 firmware'i, 11 Aralık 2026'ya kadar):** örneklerde sıra numarası yok; stator ADC sağlama toplamı tutmayan örnekleri sessizce atıyor (yalnızca durum paketindeki sayaç artıyor) ve PC tarafında kuyruk dolarsa paket düşüyor. Akı integrali kayıpsız örnek varsayar; tek kayıp merkezde birkaç µm hata yapabilir. Okuma saati sıçraması bunu yakalar ve ölçüm reddedilir (onarılmaz). Protokol 3 bunu çözer (aşağıda).

**Protokol 3: zaman damgalı örnekler (2026-12-11, `firmware-zaman-damgasi` dalı; Pico'lara henüz yüklenmedi).** Eskiden stator enkoderi ana döngüde okuyup ms'de en çok bir kez rotora gönderiyordu; rotor her ADC örneğine elindeki son açıyı yapıştırıyordu. Okumanın gerçek anı bilinmediği için PC "okumalar düzenli 1 ms'de bir" varsayımıyla tahmin ediyordu (okuma saati). Ana döngü beklemesi bu tahmine ~45 µs saçılım ekliyor, kayıp örnek tahmini kaydırıyordu. Şimdi:
- *Stator* enkoderi okumadan hemen önce `time_us_32()` alır ve paketle gönderir (`EncUpdatePacket.t_us`, 10 → 14 bayt; CRC bunu da kapsar).
- *Rotor (ADS1263 kütüphanesi)* DRDY kesmesinde anı ve bir sayacı kaydeder. RDATA1 gönderilirken sayacın anlık görüntüsü kesmeler kapalıyken alınır. Komut sırasında yeni DRDY gelirse örnek "belirsiz" diye işaretlenir (bayrak 4); PC, aynı ham değerin iki kez okunduğunu görürse kopyayı atar.
- *Örnek paketi* (`FusedSamplePacket` 15 → 29, `TcpFusedSample` 15 → 29 bayt): DRDY sayacı (16 bit), DRDY anı (rotor saati), yapıştırılan enkoder değerinin okunma anı (stator saati) ve rotora varış anı (rotor saati).
- *PC* (`merkezleme_koprusu.zaman_damgasindan_aci`): DRDY anlarını sayaca karşı doğruya uydurur. İki saati, enkoder paketlerinin en hızlı varışlarından (alt zarf: fark ve kayma) eşler. Açıyı okuma anlarından örnek anlarına kübik enterpolasyonla taşır. Sayaçtaki boşluklar kaybolan örneklerdir: **kesin sayılır** ve gerilim o noktalarda doğrusal doldurulur. Ölçüm yalnızca kayıplar %0,1'i ya da 3 ardışık örneği aşarsa reddedilir. `aci_yontemi` "zaman damgası" olur. `olcumler.csv`'ye `kayip_ornek` ve `eslesme_yayilimi_us` sütunları, ham CSV'lere zaman damgası sütunları eklenir.
- Benzetim (`host/tests/test_zaman_damgasi.py`, bağımsız fizik modeli, ortalama 45 µs üstel okuma beklemesi, 30 ppm saat kayması, sayaç taşmaları): merkez hatası eski yöntemle 1,6 µm, yeni yöntemle 0,015 µm. 150 µs beklemede 9,5 µm'ye karşı 0,02 µm [benzetim; donanımda doğrulanmadı].
- PC programı iki protokolle de çalışır: paket boyundan anlar, eski firmware'de okuma saati yöntemi sürer. **Bu daldan önceki PC programı protokol 3 firmware'iyle çalışmaz** (paket boyu). `arayuz-duzen` dalı birleştirilmeden önce bu dalı almalı.

**Firmware yükleme:** `./pico_yukle.sh` (ikisini derler, önce statoru sonra rotoru yükler; BOOTSEL'e basılı tutarak takın). Eski sürüme dönmek için: `./pico_yukle.sh --kaynak calisan-surum-2026-11-22` (protokol 2, CRC'siz; 6 Kasım'dan beri Pico'larda olan sürüm). Pico SDK 2.2.0: `~/.pico-sdk/sdk/2.2.0`. `/usr/local/bin/cmake` bu dizüstünde bozuk; betik `/usr/bin/cmake`'e geçer.

**Firmware yükledikten sonra:**
1. Ölçüm penceresini açın: rotor çevrimiçi mi, örnek akışı ~7200/s mi? Akış yoksa iki Pico'dan biri eski sürümde kalmıştır.
2. 8 Hz'de tek ölçüm: günlükte/CSV'de `aci_yontemi` "zaman damgası", `kayip_ornek` 0 olmalı; `eslesme_yayilimi_us` birkaç–birkaç on µs.
3. **Referansı yeniden alın ve gecikmeyi yeniden ölçün** ("Gecikme ölç", iki yön): açının zaman tabanı değiştiği için sabit gecikme ve faz ofseti değişir. Eski kalibrasyon matrisi kuadrupol açısına göre döndürülerek kullanılabilir (ayar panelinde yön doğrulama).
4. Birkaç dakika sürekli ölçüm: kayıp sayısı ve merkez saçılımı eski günlerle karşılaştırılır (18 Kasım: 2 s'de σ = 4,4/2,6 µm).

**Enkoder paketinde CRC (2026-11-04; 2026-12-11'de uygulandı, Pico'lara protokol 3 ile birlikte yüklenecek):** stator → rotor enkoder güncellemesine (`EncUpdatePacket`, 9 → 10 bayt) tip..sıra baytlarını kapsayan bir CRC-8 (`crc.h:crc8`, polinom 0x07) eklendi. Rotor CRC'si tutmayan güncellemeyi atar; o anlardaki açı host tarafında enterpolasyonla doldurulur (yanlış açı ise doldurulamazdı: 23 Hz'de güncellemelerin ~%9'u bozuk geliyordu). Atılanların sayısı rotor durum paketiyle (`StatusPacketRS485.enc_crc_err`, 14 → 16 bayt) statora, oradan `TcpStatus.rotor_error_count` alanıyla PC'ye gelir; ölçüm penceresi artışları günlüğe yazar ve ham kayıtların başlığına ekler. Bu sayaç rotorun `error_count`'undan ayrıdır, yani hat gürültüsü watchdog yeniden başlatmasını tetiklemez. **Rotor ve stator birlikte yeniden yüklenmelidir:** paket boyları değiştiği için yeni rotor eski statorla (ve eski rotor yeni statorla) doğru çalışmaz. Bilgisayarda test: `host/tests/test_firmware_crc.py` (`test_firmware/enkoder_crc_testi.cpp`'yi g++ ile derler; paketin bütün 1–3 bitlik hatalarında yanlış açı kabul edilmediğini doğrular).

### Testler

```bash
cd host
QT_QPA_PLATFORM=offscreen python -m pytest tests/ -q
```

Sahte bir cihazla (motor, enkoder, bobin gerilimi) durum makinesi, pencere ve uçtan uca kapalı döngü sınanır: merkezleme'nin kendi akışı kilit dosyası üzerinden bu programla konuşarak ofsetli bir mıknatısı 5 µm'nin altına merkezler.
