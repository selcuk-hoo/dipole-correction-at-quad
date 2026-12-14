Dönen bobin düzeneği: 14 Aralık ölçümlerinden mekanik ve bobin notları

Merhaba,

14 Aralık'taki ölçümlerde düzeneğin mekaniğiyle ve ölçüm bobinleriyle ilgili birkaç şey çıktı. Ayrıntılar ve hesaplar raporda (lab_testleri_2026-12-14/rapor_v2.pdf, 4. ve 5. bölümler). Kısaca:

MEKANİK

1. Motor–şaft bağlantısı (en önemlisi). Motor şafta triger kayışıyla bağlı ve tek enkoder motorun üzerinde. Bu yüzden ölçtüğümüz açı şaftın değil motorun açısı. Ölçümde dönüş yönüyle işaret değiştiren yaklaşık 0.35°'lik (6 mrad) bir açı farkı görüyoruz. Bu, büyük kasnağın çevresinde yaklaşık 0.34 mm'lik bir kayış/diş boşluğuna denk geliyor. Kasnak kaçıklığı ve kayış gerginliği gibi kusurlar da doğrudan ölçülen açıya giriyor. Planlanan doğrudan bağlantı (boşluksuz ve burulmaya sert bir kaplinle) ya da enkoderin doğrudan şafta takılması, ölçüm açısından yapılabilecek en faydalı iş.

2. Rulman–şaft oturması. Uçlardaki UC210 rulmanların deliği 50 mm, şaftın dış çapı yaklaşık 47 mm ölçüldü. Rica:
   - Arada burç var mı? Yoksa şaftı yalnızca sıkma vidaları mı ortalıyor?
   - Rulmanlardaki ve büyük kasnak göbeğindeki sıkma vidaları tam ve sıkı mı? Fotoğrafta bir vida deliği boş görünüyor.
   Bunu sormamızın nedeni şu: merkez, 8 Hz dışındaki hızlarda 11–22 µm kayıyor. Şaftın rulman içindeki boşlukta hıza göre yer değiştirmesi buna aday nedenlerden biri.

3. Eğilme rezonansı. 2 m'lik karbon fiber şaftın ilk eğilme rezonansını kaba hesapla 22–36 Hz buluyoruz (yalnız şaft için; 47/43 mm ve 20–50 GPa varsayımıyla). Ortadaki bobin düzeneği bu frekansı düşürür; kütlesi 1 kg ise 12–20 Hz'e iner. 10 Hz'de ölçümde titreşim izi görüyoruz. Rica: bobin düzeneğinin yaklaşık kütlesi. Gerekirse ara destek ya da daha kısa/sert bir şaft düşünülebilir.

4. Şaftın burulması sorun değil. Hesaba göre ölçtüğümüz açının yirmide birinden azını açıklayabiliyor.

5. Diş sayıları. Kasnakların diş sayılarını ayrıca alacağız; kesin aktarma oranını bilmemiz gerekiyor.

ÖLÇÜM BOBİNLERİ

6. Her iki sargı (A ve B) 90° açıklıkla sarılmış. Teğet bir sargının n'inci mertebeye duyarlılığı sin(n·açıklık/2) ile orantılı. 90°'de bu 4. mertebe (oktupol) için sıfır, yani iki bobin de oktupolü göremiyor.

7. Öneri: A sargısı 90°'de kalsın; merkezleme ve kalibrasyon onunla yapılıyor. B sargısı yaklaşık 103° (100–105° arası) açıklıkla yeniden sarılsın. 103°'de 1'den 6'ya kadar her mertebeye duyarlılık en az 0.43 olur (90°'de n = 4 için 0). Dikkat edilecekler:
   - Sargı, aynı yarıçapta yaklaşık %11 daha geniş olur: 2r·sin(51.5°) = 1.57r, 90°'de 1.41r. Taşıyıcıya sığıyor mu?
   - n = 3 ve 4 bu açıda açı hatasına duyarlı: 0.5°'lik bir sargı hatası n = 4'ün ölçeğini yaklaşık %4 bozar. Sargı açısının mümkün olduğunca doğru yapılması ve gerçekleşen açının ölçülüp not edilmesi önemli.

8. Mevcut B sargısı, A'ya göre merkezi %3.9 uzakta ve kuadrupolü %4 zayıf görüyor. Bu, programa girilen geometri değerlerinin (yarıçap, açıklık, sarım sayısı, uzunluk) B için gerçeğinden farklı olduğunu düşündürüyor. Rica: yeni sargının (ve mümkünse A'nın) gerçek yarıçapı, açıklık açısı, sarım sayısı ve sargı uzunluğu ölçülüp bize iletilsin.

Teşekkürler.
