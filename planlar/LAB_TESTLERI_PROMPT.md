# İstem: dönen bobin sistematiklerini ayıran lab testleri

*Hazırlayan: Claude, 26 Kasım 2026. Lab gününden önce yeni bir Claude Code oturumu açıp aşağıdaki bölümü (çizgiler
arası) istem olarak verin. Klasör: `/home/selcuk/projeler/dipole-correction-at-quad`. Dayandığı rapor:
`raporlar/sistematik_hatalar_2026-11-26/rapor.pdf` (Kısım I: sorunlar, Kısım III: öneriler; test adları T1–T8 oradan).*

---

Bu depoda hava çekirdekli kuadrupolün dört bobin akımıyla elektriksel merkezlemesi üzerinde çalışıyoruz. Bugün
lab'da, merkez ölçümündeki doğrulanmamış sistematik hataları ayıran kısa testler yapacağız. Önce aşağıdakileri oku,
sonra bana **kısa** bir plan ver (en çok 15 satır: hangi testler, hangi sırayla, toplam süre, neye ihtiyacın var) ve
onay bekle. Donanıma dokunma.

## Önce oku

1. `raporlar/sistematik_hatalar_2026-11-26/rapor.pdf` (kaynak: `rapor.tex`): Bölüm 3 (A1–A5), Kısım III (Ö1–Ö2,
   T1–T8, önerilen sıra). Sayılar `analiz.py`'den gelir; işlevlerini (okuma saati artığı, basamak ölçütü, tur içi açı
   dalgası) tekrar kullan.
2. `raporlar/merkezleme_2026-11-18/rapor.pdf`, Bölüm 1 ve 6; `planlar/YAPILACAKLAR.md`.
3. `merkezleme/tani_testi.py` ve `merkezleme/arayuz_testi.py`: arayüzü ekransız açıp donanımı süren mevcut test
   betikleri. Yeni testleri bunların düzeninde yaz (akımları ayarlama, SIGTERM/hata/zaman aşımında rampa ile sıfırlama,
   kayıt). `donen_bobin/host/mgf/olcum_dongusu.py`: `kanal_sec`, `hiz_ayarla`, `tek_olcum`, `gecikme_olc`.
4. `git status`, `git branch -vv`, `git log --oneline -10`; bellek klasöründeki notlar
   (`~/.claude/projects/-home-selcuk-projeler-dipole-correction-at-quad/memory/`).

## Kurallar

- **Motoru döndüren ya da akım açan her adımdan önce ayrı onay al** (kısa deneme ve test betiği dahil; bir önceki onay
  sonrakini kapsamaz). Soruyu hem sohbete yaz hem `~/bin/claude-sor "soru" evet hayir` ile Telegram'dan gönder, cevabı
  `claude-sor --bekle N --zaman 3000` ile arka planda bekle; Telegram'dan gelen cevap geçerlidir.
- Pico tek bağlantı kabul eder: test betiği çalışırken `./merkezle` penceresi kapalı olmalı (ya da tersi).
- 20 dakikadan uzun ölçümleri ayrı bir kullanıcı servisi olarak çalıştır (`systemd-run --user ...`; 12 Kasım'da arka plan
  görevi 2 saat sınırına takıldı). Bilgisayarın uyumasını engelle (`donen_bobin/host/uyku.py`).
- Yeni iş ayrı dalda (ör. `lab-testleri-<tarih>`); `main`'de doğrudan çalışma, uzak depoya gönderme. Commit mesajlarının
  sonuna ilgili `Co-Authored-By` satırı.
- Belgelenen her sayı çalıştırılmış koddan gelsin; iddiaları [Ölçüldü] / [Yorum] / [Hipotez] diye ayır. Rapor Türkçe
  LaTeX (LuaLaTeX), yazar satırı "Hazırlayan: Claude".
- Sonuç kötü çıkarsa (ör. iki bobin farklı merkez gösterirse) bunu açıkça yaz; yorumu ölçümden ayır.

## Laba gitmeden önce (donanımsız; zaman varsa)

- **Ö1: sıçrama ölçütü.** `donen_bobin/host/mgf/merkezleme_koprusu.py`'de okuma saati artığına basamak ölçütü ekle
  (her aday noktada iki yanındaki ~400 okumanın medyan farkı, kenarlarda pencere kısalır; eşik ~0.5 örnek). Mevcut
  ölçütü bir süre günlükte yan yana yaz. Kayıtlı bütün ham dosyalarda iki ölçütü karşılaştır (raporda: sağlıklı
  0.08–0.25, kayıplar 1.27 ve 6.83; 16:30'un ilk ölçümündeki kayıp pencerenin son 0.1 s'sinde). Testler
  (`python3 -m pytest -q tests` ve `donen_bobin/host` içinde aynı komut) geçmeli; kayıp benzetimlerine test ekle.
- **Ö2: üç ret kuralı.** Ret durumunda ölçümü yeniden al; motoru yalnızca ağır bozulmada durdur.
- **T9 ön kontrolü (rapor v3, Ek B):** iki düz bobinin (A: AIN2-AIN3, B: AIN6-AIN7) mildeki açısal konumunu belgelerden/çizimden bul
  (rehberde "simetrik" ve "birbirine dik" diye iki ifade var) ve `donen_bobin/src/rotor.cpp`'de ADS1263'ün iki girişi eşzamanlı örnekleyip
  örnekleyemediğine bak (şu an tek INPMUX çifti). Sonucu kullanıcıya bildir; firmware/kablolama değişikliği için Telegram'dan onay iste.
  Rapor: kuadrupolü sıfırlayan dijital bucking, enkoder hatasından gelen sahte merkezi benzetimde 28–2000 kat bastırıyor
  (`raporlar/sistematik_hatalar_2026-11-26/bucking_enkoder.py`).
- Bunlar yapılamadıysa testleri mevcut `main` ile yap; o zaman ret satırlarını say (eşik 0.9 donanımda ilk kez
  deneniyor).

## Testler (önerilen sıra; her blok ayrı onay)

**0. Başlangıç ve ısınma (1–2 saat, diğer testlerle iç içe).** Motor 8 Hz; 5 dk akımsız ortam; kayıtlı kalibrasyonla
merkezleme (`--kalibrasyon son --akimlardan`, 10 s ölçüm). Merkezlenmiş akımları (I0) sakla. 17 Kasım'da soğuk
başlangıçta merkez τ ≈ 55 dk ile 22 µm kaydı; 17 Kasım raporu merkezlemeden önce ~2 saat (≈2τ) ısıtmayı öneriyor.
I0'da en az 60 dk, tercihen 2 saat ısınma bekle ve ısınmadan sonra merkezlemeyi tekrarla; bu sürede T3 ve T6'yı yap. Mümkünse
mıknatısa bir termometre koy ve sıcaklığı yaz.

**T3. Gecikme ve dönüş yönü (~10 dk).** "Gecikme ölç" (iki yönlü) üç kez; değerler birkaç µs içinde tutarlı mı? Ortalamayı
`donen_bobin/merkezleme_olcer.yaml` → `olcum.gecikme_ms`'e yaz (kullanıcıya sorarak). Sonra aynı akımlarda +8 ve −8 Hz'de
5'er ölçüm; merkez aynı mı? Beklenti: hız dalgası küçük olduğu için merkez etkisi ~0.1 µm [rapor A5]; kalan fark
yöne bağlı bilinmeyen bir etkiyi gösterir. Yerçekimi referansı işi için de gerekli.

**T6. Tekrarlanabilirlik (~10 dk).** I0'da art arda 30 ölçüm (10 s). Ortalama, σ, ortalamanın standart hatası, Allan
sapması (10–300 s). 18 Kasım'da 2 s'de σ = 4.4/2.6 µm ve 10–20 s'lik 5–10 µm dalgalanma görülmüştü; bu sayılar Ö3
(yakınsama ölçütü) için kullanılacak. Isınma eğrisi de buradan izlenir.

**T1. İki bobin karşılaştırması: enkoder hatası (~15 dk, ısınmadan sonra).** En önemli test (rapor A1: tur başına
1 yay dakikalık enkoder hatası merkezi 4.1 µm kaydırır ve merkezleme bunu göremez).
- I0'da "Düz bobin A (AIN2-AIN3)" ile 10 ölçüm, "Düz bobin B (AIN6-AIN7)" ile 10 ölçüm, sonra yine A ile 10 ölçüm
  (sürüklenmeyi ayırmak için A-B-A).
- Aynısını I0 + küçük bir H adımında (merkezi ~30–50 µm kaydıracak kadar, kalibrasyon matrisinden hesapla) tekrarla.
- Analiz: her bobinin merkezini kendi kuadrupol çerçevesine döndür (ψ = ½·arg C₂). ψ'nin 180° belirsizliğini, H adımının
  yarattığı kaymanın iki bobinde aynı yönde çıkmasını şart koşarak çöz. Adım tepkilerinin oranı iki bobinin ölçek
  farkını verir. I0'daki A−B farkı enkoder hatasının ölçüsüdür (eski benzetimde B'nin sahte kayması A'nınkinin 90°
  döndürülmüşü). Beklenti: fark birkaç µm'nin altındaysa A1 büyük ölçüde gerçek hız dalgasıdır.
- Kanal değiştirirken koşul kilidine dikkat (merkezleme'ye yazma kapalıyken değiştir); B kanalının ADC ayarları ve faz
  ofseti A'yla aynı mı, kontrol et.

**T2. Hız taraması (~20 dk).** I0'da 4, 6, 8, 10, 12 Hz (enkoder hattı ~13 Hz'e kadar temiz; üstüne çıkma), her
hızda 2 dk oturma ve 8 ölçüm (10 s), sonunda yine 8 Hz. Her hızda bir 10 s ham kayıt sakla. Analiz: (a) merkez hıza bağlı
mı (6 Kasım'da 4 ile 8 Hz arasında y'de ~10 µm fark vardı); (b) enkoder açısının tur başına 1 ve 2 kezlik dalgasının
genliği (raporun `analiz.py` yöntemi; 18 Kasım'da 1/tur 0.9–1.4, 2/tur 1.5–2.0 yay dakikası, fazı sabit) hızla değişiyor
mu: değişiyorsa gerçek hız dalgası, sabitse enkoderin geometrik hatası. (c) Okuma saati artığının std'si (raporda 0.43
örnek ≈ 45 µs ek saçılım) hıza bağlı mı.

**T9. Dijital bucking ile merkez (yalnız ön kontrol olumluysa, ~20 dk).** A ve B'yi aynı zaman ekseninde kaydet; ağırlığı kuadrupolü
sıfırlayacak biçimde FFT'den bul (literatür: f = 1.008, bucking oranı ~100); merkezi bucked dipolden ve tek bobin C₂'sinden hesapla;
T1'deki tek bobin merkezleriyle karşılaştır. Fark, enkoder hatasının büyüklüğüdür. Mümkün değilse atla (analog bucking kablolama
değişikliği ister; ayrı onay).

**İsteğe bağlı (zaman ve kullanıcı uygunsa; her biri ayrı onay):**
- **T4. Polarite:** I0'da + ve − polaritede 5'er ölçüm (röleyi kullanıcı değiştirir, akımlar sıfırken). Merkezlerin farkı
  ve ½(C(+) − C(−)) ile arka plansız harmonikler; akımsız arka planla karşılaştır.
- **T7. Çelik kontrolü (donanım çalışmaz):** kullanıcıdan sigma profil somun/cıvatalarını mıknatısla kontrol etmesini
  iste; sonucu not et.
- **T5. Bilinen mekanik kaydırma:** mikrometre tablası varsa mıknatıs ya da bobin taşıyıcısı ±x, ±y yönünde 100–200 µm;
  merkezin büyüklük, işaret ve yönü. Yoksa atla.

**Kapanış.** 10 dk akımsız ortam ölçümü, akımları rampayla sıfırla, çıkışları kapat, motoru durdur.

## Sonunda

1. Analiz betiği (`raporlar/lab_testleri_<tarih>/analiz.py`) ve kısa bir rapor (`rapor.tex` → `rapor.pdf`): her test
   için soru, ne ölçüldü, sonuç, yorum; T1–T2'den A1 için bir karar (enkoder hatası var mı, ne büyüklükte).
2. `raporlar/sistematik_hatalar_2026-11-26/rapor.pdf`'teki ilgili maddeleri ve `planlar/YAPILACAKLAR.md`'yi güncelle;
   `gecikme_ms` değiştiyse README'ye not.
3. Kısa bir Telegram özeti (`~/bin/telegram-mesaj -h`, kısa, ilk satır başlık) ve PDF'i
   `~/bin/telegram-dosya-gonder` ile gönder.
4. Bellek notunu güncelle (ne yapıldı, ne kaldı).

---
