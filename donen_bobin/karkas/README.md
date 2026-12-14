# Dönen bobin karkası (taslak, 14 Aralık 2026)

`karkas.scad` (OpenSCAD) üç parça üretir: `kabuk.stl`, `cekirdek.stl` ve `kapak.stl`. Sargıların uçtan görünüşte nerede durduğu `sargi_yerlesimi.png` dosyasında, parçaların görünüşü `onizleme.png` dosyasında.

Karkas, mevcut karkas gibi karbon fiber şaftın içine girer ve her iki ucundaki O-ringlerle yerinde durur. Morgan sargıları kaldırıldı; onların yerine bucking sargısı (C) eklendi. Bir parçayı yeniden üretmek için:

    openscad -D 'parca="kabuk"' -o kabuk.stl karkas.scad

## Sargılar

| Sargı | Yarıçap | Açıklık | Merkez | Sarım | Amaç |
|---|---|---|---|---|---|
| A | 20 mm | 90° | 0° | 5 | merkezleme (mevcut bobinle aynı geometri) |
| B | 20 mm | 103° | 180° | 5 | n = 1..6'nın hepsine duyarlı (90°'lik sargı n = 4'e kör) |
| C | 15.811 mm | 53.13° | 0° | 10 | bucking: A − C'de n = 1 ve n = 2 sıfırlanır |

Teğet bir sargının n'inci mertebeye duyarlılığı N·rⁿ·sin(n·α/2) ile orantılı. A − C kombinasyonunun n = 1 ve n = 2'yi sıfırlaması için iki koşul gerekir: r_C/r_A = (sin α_A / sin(α_A/2)) / (2·cos(α_C/2)) ve N_C/N_A = cot(α_C/2). α_C = 2·atan(1/2) = 53.13° seçildi, çünkü bu açıyla N_C/N_A tam 2 çıkıyor. A − C kombinasyonunun mertebe başına duyarlılığı (A'nın n = 2 duyarlılığına göre) şöyle:

| n | 3 | 4 | 5 | 6 |
|---|---|---|---|---|
| A − C | 0.27 | 0.75 | 1.16 | 1.17 |

Yani bucking'li sinyal 4. mertebeyi de görüyor.

Toleranslar:
- C'nin yarıçapında 0.1 mm'lik bir hata, n = 1'de %0.6, n = 2'de %1.3 kalıntı bırakır. Bu, bucking oranının yaklaşık 100 olması demek.
- C ile A arasındaki 1 mrad'lık açısal kayma, n = 2'de %0.2 kalıntı bırakır.
- Basımdan sonra oyuk konumlarının ölçülmesi gerekir.

## Bucking'i bağlamanın iki yolu

1. **Analog:** A ve C seri ve ters yönde bağlanıp tek kanala verilir. Bu yol mevcut firmware ile çalışır. Kalıntı, geometri hatasıyla sınırlıdır.
2. **Dijital:** A ve C ayrı kanallardan okunur. Katsayı, mıknatısta ölçülerek yazılımda ayarlanır ve kalıntı daha küçük olur. Bunun için iki kanalın aynı anda örneklenmesi gerekir. ADS1263'teki ADC1 ve ADC2 bunu yapabilir mi, henüz denetlenmedi (T9).

Sargıların uçları ayrı ayrı dışarı çıkıyor; iki yol da açık.

## Basım ve montaj

- Malzeme olarak manyetik olmayan PETG ya da PLA kullanılmalı. Bağlantı elemanları metal olmamalı: naylon ya da pirinç M3. Oyukların çevresinde %100 doluluk önerilir.
- Parçalar dik basılmalı (155 mm). Tel çapı 0.15 mm (yalıtım dahil). Oyuk genişliği şu formülle hesaplanıyor: tel × sıra başına tel + 0.10 mm.
- Çekirdek, kabuğa 180°'deki kamayla tek bir açıda oturur. Kapak, 0° çentiği kabuktaki çentikle hizalanarak takılır.
- İvmeölçer cebi kapakta, eksende ortalanmış. Kart düzlemi dönme eksenine dik, cebin kenarları A'nın 0° yönüne paralel.

## Açık sorular (tasarımı kesinleştirmeden önce)

1. Kabloların karkastan rotor kartına nasıl gittiği (uçtaki çıkış oyukları buna göre düzenlenir).
2. Karbon fiber borunun gerçek iç çapı ve O-ring ölçüsü (şu an iç çap ~43 mm, O-ring kesiti 2 mm varsayıldı).
3. İvmeölçer cebi şimdilik kapalı (`ivmeolcer_cebi = false`); sensör seçilince kartın ölçüleri girilir.
