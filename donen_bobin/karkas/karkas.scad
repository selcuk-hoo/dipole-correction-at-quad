// Dönen bobin karkası: A (90°), B (103°) ve bucking bobini C (53.13°)
// Hazırlayan: Claude (Anthropic), 14 Aralık 2026. Bütün ölçüler mm, açılar derece.
//
// Parçalar (parca değişkeniyle seçilir):
//   "kabuk"   : dış silindir. A ve B sargılarının oyukları r = 20 mm'de.
//   "cekirdek": kabuğun içine kamayla oturan iç silindir. Bucking bobini C'nin oyukları r = 15.81 mm'de.
//   "kapak"   : bir uca takılan disk; ivmeölçer kartı için cep. Cebin kenarı A'nın 0° yönüne paralel.
//   "hepsi"   : üçü yan yana (önizleme).
//
// Sargılar (teğet; iki eksenel iletken + uçlarda yay):
//   A: r = 20 mm, açıklık 90°,   merkez 0°,   5 sarım  (mevcut bobinle aynı; merkezleme bununla)
//   B: r = 20 mm, açıklık 103°,  merkez 180°, 5 sarım  (n = 1..6 hepsine duyarlı; n = 4 dahil)
//   C: r = 15.811 mm, açıklık 53.13°, merkez 0°, 10 sarım (bucking: A − C'de n = 1 ve n = 2 sıfırlanır)
// Bucking koşulu (aynı merkez açısı, teğet bobinler):
//   r_C / r_A = (sin α_A / sin(α_A/2)) / (2 cos(α_C/2)),   N_C / N_A = cot(α_C/2)
//   α_C = 2·atan(1/2) = 53.13° seçilince N_C/N_A = 2 tam sayı olur.
//
// "Etkin yarıçap" iletken demetinin ağırlık merkezidir: oyuk tabanı r − katman·tel/2'de.
// Basım sonrası oyuk konumları ölçülmeli; bucking oranı yarıçap hatasına duyarlıdır
// (C'de 0.1 mm hata → n = 1'de %0.6, n = 2'de %1.3 kalıntı).

parca = "hepsi";              // "kabuk" | "cekirdek" | "kapak" | "hepsi" | "montaj" (teller renkli, önizleme)
ivmeolcer_cebi = false;       // ivmeölçer kararı verilince true
$fn = 180;

// --- Genel ---
L        = 135;    // eksenel iletken boyu (mevcut bobin 135 mm)
uc_pay   = 12;     // her uçta yay oyukları ve tel çıkışı için pay
govde_L  = L + 2*uc_pay;
tel      = 0.15;   // emaye tel dış çapı (yalıtım dahil)
bosluk   = 0.10;   // oyuk genişliğine eklenen pay

// --- Sargılar: [yarıçap, açıklık, merkez açı, sıra başına tel, katman] ---
A = [20.0,   90.0,    0, 5, 1];
B = [20.0,   103.0, 180, 5, 1];
C = [15.811, 53.1301,  0, 5, 2];

// --- Kabuk ---
kabuk_R  = 21.0;   // dış yarıçap (Ø42; karbon fiber borunun iç çapı ~43 mm)
// O-ring (karkas borunun içinde O-ringlerle durur): her uçta bir oyuk
oring_kesit = 2.0;  // O-ring kesit çapı
oring_g  = 2.6;     // oyuk genişliği
oring_d  = 1.5;     // oyuk derinliği (O-ring ~0.5 mm sıkışır; boru iç çapına göre ayarlayın)
kabuk_r  = 16.80;  // iç yarıçap (çekirdek + C sargısı + boşluk)
// --- Çekirdek ---
cekirdek_R = 16.50;
cekirdek_r = 6.0;  // ortadan kablo kanalı
// --- Kama (çekirdeği A'ya göre açısal olarak kilitler) ---
kama_aci = 180;    // C'nin karşısında
kama_g   = 3.0;
kama_h   = 1.2;
// --- Kapak ve ivmeölçer cebi ---
kapak_t  = 6;
kart_en  = 21;     // ivmeölçer kartı (ör. ADXL355 kartı) ölçüleri: elinizdeki karta göre düzeltin
kart_boy = 21;
kart_t   = 1.8;    // cep derinliği
civata_d = 3.2;    // M3 naylon/pirinç (manyetik olmayan) cıvata
civata_r = 18.5;

function oyuk_g(s) = s[3]*tel + bosluk;            // oyuk genişliği
function oyuk_taban(s) = s[0] - s[4]*tel/2;        // oyuk tabanının yarıçapı

// Eksenel oyuk: yarıçap r_ust'ten oyuk tabanına kadar, açı a'da
module eksenel_oyuk(s, a, r_ust) {
    rotate([0, 0, a])
        translate([oyuk_taban(s), -oyuk_g(s)/2, -L/2 - 0.01])
            cube([r_ust - oyuk_taban(s) + 1, oyuk_g(s), L + 0.02]);
}

// Uçtaki yay oyuğu: iki iletkeni merkez açıdan geçerek bağlar (z = ±L/2)
module yay_oyugu(s, z, r_ust) {
    a1 = s[2] - s[1]/2;
    translate([0, 0, z - oyuk_g(s)/2])
        rotate([0, 0, a1])
            rotate_extrude(angle = s[1])
                translate([oyuk_taban(s), 0]) square([r_ust - oyuk_taban(s) + 1, oyuk_g(s)]);
}

module sargi_oyuklari(s, r_ust) {
    for (k = [-1, 1]) eksenel_oyuk(s, s[2] + k*s[1]/2, r_ust);
    for (z = [-L/2, L/2]) yay_oyugu(s, z, r_ust);
    // tel çıkışı: +z ucundaki yayın ortasından (merkez açı) uç yüzeye kadar eksenel oyuk
    rotate([0, 0, s[2]]) translate([oyuk_taban(s), -oyuk_g(s)/2, L/2]) cube([r_ust, oyuk_g(s), uc_pay + 1]);
}

module civata_delikleri(h) {
    for (a = [60, 180, 300]) rotate([0, 0, a + 30]) translate([civata_r, 0, -1]) cylinder(d = civata_d, h = h + 2);
}

module kabuk() {
    difference() {
        translate([0, 0, -govde_L/2]) cylinder(r = kabuk_R, h = govde_L);
        translate([0, 0, -govde_L/2 - 1]) cylinder(r = kabuk_r, h = govde_L + 2);
        sargi_oyuklari(A, kabuk_R);
        sargi_oyuklari(B, kabuk_R);
        // kama yuvası (iç yüzeyde)
        rotate([0, 0, kama_aci]) translate([kabuk_r - 0.5, -(kama_g + 0.2)/2, -govde_L/2 - 1])
            cube([kama_h + 0.7, kama_g + 0.2, govde_L + 2]);
        // O-ring oyukları: iki uçta, sargı yaylarının dışında
        for (z = [-govde_L/2 + 4, govde_L/2 - 4 - oring_g])
            translate([0, 0, z]) difference() {
                cylinder(r = kabuk_R + 1, h = oring_g);
                translate([0, 0, -1]) cylinder(r = kabuk_R - oring_d, h = oring_g + 2);
            }
        // uç cıvata delikleri (kapak için; eksenel, kör)
        for (a = [90, 270]) rotate([0, 0, a]) translate([(kabuk_R + kabuk_r)/2, 0, govde_L/2 - 8])
            cylinder(d = 2.6, h = 9);   // M3 diş açmak ya da ısıl ek için
        // açı işaretleri: A merkezi (0°) için dış yüzeyde çentik
        rotate([0, 0, 0]) translate([kabuk_R - 0.4, -0.3, -govde_L/2 - 1]) cube([1, 0.6, 6]);
    }
}

module cekirdek() {
    difference() {
        union() {
            translate([0, 0, -govde_L/2]) cylinder(r = cekirdek_R, h = govde_L);
            rotate([0, 0, kama_aci]) translate([cekirdek_R - 0.3, -kama_g/2, -govde_L/2])
                cube([kama_h + 0.3, kama_g, govde_L]);
        }
        translate([0, 0, -govde_L/2 - 1]) cylinder(r = cekirdek_r, h = govde_L + 2);
        sargi_oyuklari(C, cekirdek_R);
    }
}

module kapak() {
    difference() {
        cylinder(r = kabuk_R, h = kapak_t);
        // kablo geçişleri (A/B ve C uçları; cebin dışında)
        for (a = [0, 180]) rotate([0, 0, a]) translate([16.5, 0, -1]) cylinder(d = 4, h = kapak_t + 2);
        // ivmeölçer cebi: eksende ortalı, kenarları A'nın 0° yönüne paralel/dik; kart düzlemi dönme
        // eksenine dik (dönerken yerçekimi kartın x-y düzleminde döner; γ iki eksenden uydurulur)
        if (ivmeolcer_cebi) translate([-kart_boy/2, -kart_en/2, kapak_t - kart_t]) cube([kart_boy, kart_en, kart_t + 1]);
        // kartın kablosu için cebin tabanında delik
        translate([0, 0, -1]) cylinder(d = 5, h = kapak_t + 2);
        // kabuğa bağlantı delikleri
        for (a = [90, 270]) rotate([0, 0, a]) translate([(kabuk_R + kabuk_r)/2, 0, -1]) cylinder(d = civata_d, h = kapak_t + 2);
        // A'nın 0° yönünü gösteren çentik
        translate([kabuk_R - 0.6, -0.4, -1]) cube([1, 0.8, kapak_t + 2]);
    }
}


// Önizleme için teller (renkli): A turuncu, B kırmızı, C mavi
module tel_yolu(s, renk) {
    color(renk) {
        for (k = [-1, 1]) rotate([0, 0, s[2] + k*s[1]/2]) translate([s[0], 0, -L/2]) cylinder(d = 0.8, h = L, $fn = 12);
        for (z = [-L/2, L/2]) translate([0, 0, z]) rotate([0, 0, s[2] - s[1]/2])
            rotate_extrude(angle = s[1], $fn = 120) translate([s[0], 0]) circle(d = 0.8, $fn = 12);
    }
}

if (parca == "kabuk") kabuk();
else if (parca == "cekirdek") cekirdek();
else if (parca == "kapak") kapak();
else if (parca == "montaj") {
    color("LightSteelBlue", 0.35) kabuk();
    color("SlateGray", 0.6) cekirdek();
    tel_yolu(A, "orange"); tel_yolu(B, "red"); tel_yolu(C, "blue");
}
else {
    kabuk();
    translate([55, 0, 0]) cekirdek();
    translate([105, 0, -kapak_t/2]) kapak();
}
