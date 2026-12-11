"""Protokol 3 (zaman damgalı örnekler): açı, kayıp sayımı, saat eşleme.

Model, test_olcum_fizigi'nin bağımsız fizik modelini kullanır; enkoder ve
ADC zamanlaması firmware'in yeni hâline göre modellenir:
- stator enkoderi ~1 ms'de bir okur; ana döngü beklemesi yüzünden okuma anı
  üstel dağılımla gecikir (ölçülen saçılım ~45 µs) ve okuma anı stator
  saatiyle damgalanır;
- stator saati rotor saatinden farklı başlar ve 30 ppm farklı işler;
- değer rotora iletim + bekleme sonra ulaşır (rotor saatiyle damgalanır);
- ADC DRDY kesmesi sayılır ve damgalanır; rotor ana döngüsü örneği biraz
  sonra okur ve o ana kadar gelmiş son enkoder değerini yapıştırır;
- 32 bitlik µs sayaçları ve 16 bitlik örnek sayacı pencere içinde taşar.
"""
from __future__ import annotations

import math
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from mgf import merkezleme_koprusu as mk
from mgf import protocol
from mgf.data_engine import ZAMANLAMA_DTYPE as MOTOR_DTYPE, DataEngine

from test_olcum_fizigi import ADC_GECIKMESI_S, SPS, BagimsizModel, bobin

ILETIM_S = 20e-6  # RS485 iletiminin en kısa hâli (zarfın sabiti)
KESME_S = 1e-6  # DRDY kesmesinin ortalama gecikmesi
NET_GECIKME_S = ADC_GECIKMESI_S - ILETIM_S + KESME_S
R0_US = 2**32 - 1_500_000  # rotor sayacı ~1.5 s sonra taşar (pencere içinde)
S0_US = 2**32 - 700_000  # stator sayacı da
NO0 = 65536 - 5000  # örnek sayacı da


def veri_zamanli(model, b, f_hz=8.0, sure_s=3.0, dalga_derece=0.5, tohum=0, bekleme_s=45e-6,
                 kayip=(), belirsiz=(), dipol_T=None):
    """(açı °, gerilim V, zamanlama) — protokol 3 firmware'inin gönderdiği gibi.
    `kayip`: silinen örnek indeksleri; `belirsiz`: RDATA1 sırasında yeni
    dönüşüm gelen örnekler (bir sonrakinin verisini taşır, bayrak 4)."""
    rng = np.random.default_rng(tohum)
    w = 2 * math.pi * f_hz
    d = math.radians(dalga_derece)

    def teta(t):
        th = w * t + 0.4
        return th + d * np.sin(th + 0.3) + 0.5 * d * np.sin(2 * th + 1.1)

    z1, z2 = b.iletken_konumlari()
    nl = b.sarim_sayisi * b.uzunluk_m

    def aki(t):
        e = np.exp(1j * teta(t))
        return nl * model._aki_birim(z1 * e, z2 * e, dipol_T)

    n = int(sure_s * SPS)
    t = 0.2 + np.arange(n) / SPS  # gerçek zaman = rotor saati (s)
    ta, h = t - ADC_GECIKMESI_S, 1e-7
    v = -(aki(ta + h) - aki(ta - h)) / (2 * h)

    # Enkoder okumaları: stator ms saatine bağlı, bekleme kadar geç
    okuma = np.arange(t[0] - 0.02, t[-1] + 0.02, 1e-3) + 0.37e-3
    okuma = np.unique(np.maximum.accumulate(okuma + rng.exponential(bekleme_s, len(okuma))))
    stator_us = (np.floor((okuma - 0.05) * (1 + 30e-6) * 1e6).astype(np.int64) + S0_US) % 2**32
    # RS485 sıralı iletir: sonra okunan değer önce varamaz
    varis = np.maximum.accumulate(okuma + ILETIM_S + rng.exponential(bekleme_s, len(okuma)))
    # Rotor örneği DRDY'den biraz sonra okur; o ana kadar gelmiş son değeri yapıştırır
    oku = t + rng.uniform(5e-6, 40e-6, n)
    k = np.searchsorted(varis, oku, side="right") - 1
    aci = np.degrees(teta(okuma[k])) % 360

    def rotor_us(x):
        return (np.floor(x * 1e6).astype(np.int64) + R0_US) % 2**32

    z = np.zeros(n, dtype=mk.ZAMANLAMA_DTYPE)
    z["ornek_no"] = (np.arange(n) + NO0) % 65536
    z["t_drdy_us"] = rotor_us(t + rng.uniform(0.5e-6, 1.5e-6, n))
    z["enc_t_us"] = stator_us[k]
    z["enc_rx_us"] = rotor_us(varis[k])
    for j in belirsiz:  # bir sonraki dönüşümün verisi; j'nin kendi dönüşümü kayıp
        v[j] = v[j + 1]
        z["bayrak"][j] |= 0x04
    tut = np.ones(n, bool)
    tut[list(kayip)] = False
    return aci[tut].astype(np.float32), v[tut].astype(np.float32), z[tut]


@pytest.fixture(scope="module")
def model():
    return BagimsizModel()


def olc(model, b, **kw):
    """Referans dipolle faz ofseti, sonra ölçüm (lab akışı)."""
    a, v, z = veri_zamanli(model, b, dipol_T=1e-3, **{k: x for k, x in kw.items() if k not in ("kayip", "belirsiz")})
    ref = mk.olcum_hesapla(a, v, SPS, b, model.r_ref, gecikme_s=NET_GECIKME_S, zamanlama=z)
    ofset = mk.referans_faz_ofseti(ref, 0.0)
    a, v, z = veri_zamanli(model, b, **kw)
    return mk.olcum_hesapla(a, v, SPS, b, model.r_ref, ofset, gecikme_s=NET_GECIKME_S, zamanlama=z)


@pytest.mark.parametrize("f_hz", [8.0, -8.0, 23.0])
def test_merkez_zaman_damgasiyla(model, f_hz):
    s = olc(model, bobin(), f_hz=f_hz)
    assert s.aci_yontemi == "zaman damgası"
    assert abs(s.merkez_m - model.merkez) < 0.2e-6
    assert s.c2 == pytest.approx(model.gercek[1], rel=5e-5)
    assert s.kayip_ornek == 0 and s.en_uzun_bosluk == 0
    assert s.olculen_ornek_periyodu_s == pytest.approx(1 / SPS, rel=1e-6)
    assert mk.saglik_sorunlari(s, mk.parametreleri_yukle()) == []


@pytest.mark.parametrize("bekleme_s", [45e-6, 150e-6])
def test_okuma_beklemesi_eski_yontemde_hata_yeni_yontemde_yok(model, bekleme_s):
    """Aynı veride eski yöntem (düzenli okuma saati varsayımı) ile yeni yöntem,
    ikisi de referans mıknatısla faz ofseti alınarak (lab akışı). Eski yöntem
    okuma beklemesinin saçılımını taşır; yeni yöntem okuma anını bilir."""
    b = bobin()
    sonuc = {}
    for ad, zamanli in (("eski", False), ("yeni", True)):
        a, v, z = veri_zamanli(model, b, dipol_T=1e-3, bekleme_s=bekleme_s, tohum=3)
        ref = mk.olcum_hesapla(a, v, SPS, b, model.r_ref, gecikme_s=NET_GECIKME_S, zamanlama=z if zamanli else None)
        a, v, z = veri_zamanli(model, b, bekleme_s=bekleme_s, tohum=4)
        sonuc[ad] = mk.olcum_hesapla(
            a, v, SPS, b, model.r_ref, mk.referans_faz_ofseti(ref, 0.0), gecikme_s=NET_GECIKME_S,
            zamanlama=z if zamanli else None,
        )
    hata = {ad: abs(x.merkez_m - model.merkez) * 1e6 for ad, x in sonuc.items()}
    ust = {ad: max(abs(x.harmonikler[k] - model.gercek[k]) for k in range(2, 6)) / abs(model.gercek[1])
           for ad, x in sonuc.items()}
    print(f"bekleme {bekleme_s * 1e6:.0f} µs: merkez hatası eski {hata['eski']:.3f} µm, yeni {hata['yeni']:.3f} µm; "
          f"n=3..6 hatası eski {ust['eski']:.1e}, yeni {ust['yeni']:.1e} (|C2|'ye göre)")
    assert hata["yeni"] < 0.2
    assert ust["yeni"] < 3e-5
    assert sonuc["yeni"].artik_orani < sonuc["eski"].artik_orani


def test_tek_tuk_kayip_sayilir_ve_doldurulur(model):
    s = olc(model, bobin(), kayip=(3000, 7001, 15000))
    assert s.kayip_ornek == 3 and s.en_uzun_bosluk == 1
    assert abs(s.merkez_m - model.merkez) < 0.3e-6
    assert mk.saglik_sorunlari(s, mk.parametreleri_yukle()) == []


def test_uzun_bosluk_olcumu_reddettirir(model):
    s = olc(model, bobin(), kayip=tuple(range(5000, 5005)))
    assert s.kayip_ornek == 5 and s.en_uzun_bosluk == 5
    assert any("kayboldu" in x for x in mk.saglik_sorunlari(s, mk.parametreleri_yukle()))


def test_drdy_belirsizligi_cift_ornegi_atar(model):
    s = olc(model, bobin(), belirsiz=(4000,))
    assert s.kayip_ornek == 1  # 4000'in kendi dönüşümü kayboldu, verisi 4001'inki
    assert abs(s.merkez_m - model.merkez) < 0.3e-6


def test_belirsiz_ama_kayipsiz_ornek_dokunulmaz(model):
    b = bobin()
    a, v, z = veri_zamanli(model, b)
    z["bayrak"][4000] |= 0x04  # DRDY komuttan sonra geldi: veri doğru, sayaç doğru
    s = mk.olcum_hesapla(a, v, SPS, b, model.r_ref, gecikme_s=NET_GECIKME_S, zamanlama=z)
    assert s.kayip_ornek == 0


def test_adc_durup_baslarsa_olcum_hesaplanmaz(model):
    b = bobin()
    a, v, z = veri_zamanli(model, b)
    z["t_drdy_us"][9000:] += 20_000  # sayaç kesintisiz, zaman 20 ms atlıyor
    with pytest.raises(ValueError, match="DRDY"):
        mk.olcum_hesapla(a, v, SPS, b, model.r_ref, zamanlama=z)


def test_cift_yon_zamanli(model):
    b = bobin()
    ileri = veri_zamanli(model, b, f_hz=8.0)
    geri = veri_zamanli(model, b, f_hz=-8.0, tohum=1)
    s = mk.cift_yon_hesapla(ileri, geri, SPS, b, model.r_ref)
    assert s.aci_yontemi == "zaman damgası" and s.kayip_ornek == 0
    assert s.gecikme_s == pytest.approx(NET_GECIKME_S, abs=3e-6)


def test_ham_kayit_zaman_sutunlari(tmp_path, model):
    a, v, z = veri_zamanli(model, bobin(), sure_s=0.1)
    yol = mk.ham_veriyi_kaydet(tmp_path / "ham.csv", a, v, SPS, {"etiket": "test"}, zamanlama=z)
    satirlar = [x for x in yol.read_text(encoding="utf-8").splitlines() if not x.startswith("#")]
    baslik = satirlar[0].split(",")
    assert baslik[3:] == list(mk.ZAMANLAMA_DTYPE.names)
    rx = [int(x.split(",")[baslik.index("enc_rx_us")]) for x in satirlar[1:]]
    assert rx == [int(x) for x in z["enc_rx_us"]]


def test_veri_motoru_v3_paketini_cozer():
    import queue

    assert MOTOR_DTYPE == mk.ZAMANLAMA_DTYPE
    motor = DataEngine(max_points=100)
    q = queue.Queue()
    for i in range(5):
        q.put((protocol.TCP_TYPE_FUSED_SAMPLE,
               protocol.STRUCT_FUSED_SAMPLE_V3.pack(1000 + i, 10 * i, 0, 0, 1, 0x05, (65534 + i) % 65536, 7 + i, 4294967290, 99)))
    motor.process_queue(q)
    _, _, z = motor.get_latest_data_zamanli(5)
    assert z is not None
    assert list(z["ornek_no"]) == [65534, 65535, 0, 1, 2]
    assert list(z["bayrak"]) == [5] * 5 and z["enc_t_us"][0] == 4294967290
    # Eski firmware'in paketi araya girerse pencere zaman damgasız sayılır
    q.put((protocol.TCP_TYPE_FUSED_SAMPLE, protocol.STRUCT_FUSED_SAMPLE.pack(1, 2, 0, 0, 1, 0)))
    motor.process_queue(q)
    assert motor.get_latest_data_zamanli(3)[2] is None
    assert motor.get_latest_data_zamanli(1)[2] is None


@pytest.mark.skipif(shutil.which("g++") is None, reason="g++ yok")
def test_python_paketi_c_yapisiyla_ayni(tmp_path):
    """protocol.STRUCT_FUSED_SAMPLE_V3, mgf_protocol.h'deki TcpFusedSample ile
    bayt bayt aynı yerleşimde mi."""
    include = Path(__file__).resolve().parents[2] / "include"
    kaynak = tmp_path / "yerlesim.cpp"
    kaynak.write_text(
        '#include <cstdio>\n#include <cstddef>\n#include <cstring>\n#include "mgf_protocol.h"\n'
        "int main(){std::printf(\"%zu %zu %zu %zu %zu %zu\\n\", sizeof(TcpFusedSample),"
        " offsetof(TcpFusedSample, flags), offsetof(TcpFusedSample, sample_idx),"
        " offsetof(TcpFusedSample, t_drdy_us), offsetof(TcpFusedSample, enc_t_us),"
        " offsetof(TcpFusedSample, enc_rx_us));}\n"
    )
    cikti = tmp_path / "yerlesim"
    subprocess.run(["g++", "-std=c++17", f"-I{include}", str(kaynak), "-o", str(cikti)], check=True)
    boy, *konum = map(int, subprocess.run([str(cikti)], capture_output=True, text=True, check=True).stdout.split())
    assert boy == protocol.STRUCT_FUSED_SAMPLE_V3.size
    assert konum == [14, 15, 17, 21, 25]
