"""Ölçüm analizinin BAĞIMSIZ bir fizik modeline karşı sınanması.

Buradaki model `merkezleme_koprusu`'nun formüllerini (K_n, çok kutup serisi)
kullanmaz: alan, merkezleme simülatörünün iletkenlerinden doğrudan
B_y + i·B_x = μ0/2π · Σ I_j / (z - z_j) ile; akı, bobin kesiti boyunca alanın
Gauss-Legendre integraliyle; gerilim, akının zamana göre türeviyle bulunur.
Enkoder firmware'deki gibi modellenir: stator ~1 ms'de bir okur, değer
gecikmeyle rotora ulaşır, her ADC örneği son gelen değeri taşır (merdiven).
ADC örneği ayrıca filtre gecikmesi kadar eskidir.

Gerçek değerler simülatörün kendi harmonikleri ve gerçek manyetik merkezidir.
"""
from __future__ import annotations

import math

import numpy as np
import pytest

from mgf import merkezleme_koprusu as mk

SPS = 7200.0
ADC_GECIKMESI_S = 2.8e-4  # örnek, açıya göre bu kadar eski
ENKODER_ILETIMI_S = 1.0e-4  # okunan açı rotora bu kadar geç ulaşır
NET_GECIKME_S = ADC_GECIKMESI_S - ENKODER_ILETIMI_S


class BagimsizModel:
    def __init__(self) -> None:
        from merkezleme.simulator import MU0_2PI, Simulator
        from merkezleme.yapilandirma import yapilandirma_yukle

        kfg = yapilandirma_yukle(mk.REPO_KOKU / "yapilandirma.yaml")
        self.sim = Simulator(kfg.simulator, kfg.miknatis, kfg.harmonikler)
        self.sim.ofset_m = complex(150e-6, -80e-6)
        self.akimlar = np.array([9.5, 9.45, 9.55, 9.5])
        polarite = np.array(kfg.miknatis.nominal_polarite, float)
        iletkenler = self.sim.iletkenler()
        self.z0 = np.array([i.konum for i in iletkenler])
        self.akim = np.array([self.akimlar[i.bobin] * polarite[i.bobin] * i.sarim for i in iletkenler])
        self.mu0_2pi = MU0_2PI
        self.gx, self.gw = np.polynomial.legendre.leggauss(24)
        self.gercek = [self.sim.harmonik_ham_T(self.akimlar, n) for n in range(1, 7)]
        self.merkez = self.sim.gercek_merkez_m(self.akimlar)
        self.r_ref = mk.parametreleri_yukle().r_ref_m

    def _alan(self, z):
        z = np.asarray(z)[..., None]
        return self.mu0_2pi * np.sum(self.akim / (z - self.z0), axis=-1)

    def _aki_birim(self, z1, z2, dipol_T=None):
        """Birim uzunluk başına akı, z1 -> z2 kesiti boyunca ∫(B_y dx - B_x dy)."""
        dz = z2 - z1
        if dipol_T is not None:  # düzgün düşey alan (referans mıknatıs)
            return dipol_T * dz.real
        s, w = (self.gx + 1) / 2, self.gw / 2
        f = self._alan(z1[..., None] + s * dz[..., None])
        return np.sum(w * (f.real * dz.real[..., None] - f.imag * dz.imag[..., None]), axis=-1)

    def veri(self, bobin, f_hz=23.0, sure_s=2.0, dalga_derece=0.0, tohum=0,
             titresim_s=0.0, atla=0.0, kayip=0, gurultu_V=0.0, dipol_T=None, bozuk=0, cift_bozuk=0):
        """(enkoder açısı °, bobin gerilimi V) — firmware'in gönderdiği gibi."""
        rng = np.random.default_rng(tohum)
        w = 2 * math.pi * f_hz
        d = math.radians(dalga_derece)

        def teta(t):  # tur başına 1 ve 2 periyotlu hız dalgalanması
            th = w * t + 0.4
            return th + d * np.sin(th + 0.3) + 0.5 * d * np.sin(2 * th + 1.1)

        z1, z2 = bobin.iletken_konumlari()
        nl = bobin.sarim_sayisi * bobin.uzunluk_m

        def aki(t):
            e = np.exp(1j * teta(t))
            return nl * self._aki_birim(z1 * e, z2 * e, dipol_T)

        t = np.arange(int(sure_s * SPS)) / SPS
        ta, h = t - ADC_GECIKMESI_S, 1e-7
        v = -(aki(ta + h) - aki(ta - h)) / (2 * h)
        if gurultu_V:
            v = v + rng.normal(0.0, gurultu_V, len(v))
        okuma = (np.arange(-2, int(t[-1] / 1e-3) + 4) + 0.31) * 1e-3 * (1 + 40e-6)
        okuma = okuma[rng.random(len(okuma)) >= atla]
        okuma = np.sort(okuma + rng.normal(0.0, titresim_s, len(okuma)) if titresim_s else okuma)
        k = np.searchsorted(okuma + ENKODER_ILETIMI_S, t, side="right") - 1
        okuma_aci = np.degrees(teta(okuma)) % 360
        if bozuk or cift_bozuk:  # RS485'te bozulmuş okumalar: anlamsız açı (11 Kasım)
            secilen = rng.choice(np.arange(20, len(okuma) - 20, 5), bozuk + cift_bozuk, replace=False)
            for j, i in enumerate(secilen):
                for m in range(2 if j >= bozuk else 1):
                    okuma_aci[i + m] = (okuma_aci[i + m] + rng.uniform(30, 330)) % 360
        aci = okuma_aci[k].astype(np.float32)
        v = v.astype(np.float32)
        if kayip:
            sil = rng.choice(np.arange(1000, len(t) - 1000), kayip, replace=False)
            aci, v = np.delete(aci, sil), np.delete(v, sil)
        return aci, v


@pytest.fixture(scope="module")
def model():
    return BagimsizModel()


def bobin(tip="teget"):
    p = mk.parametreleri_yukle()
    return mk.BobinGeometrisi(
        p.bobin.sarim_sayisi, p.bobin.uzunluk_m, p.bobin.genislik_m, p.bobin.eksene_uzaklik_m, tip
    )


def olc(model, b, gecikme_s=0.0, **kw):
    """Referans dipolle faz ofseti bulunup ölçülür (lab akışı)."""
    ref = mk.olcum_hesapla(*model.veri(b, dipol_T=1e-3, **kw), SPS, b, model.r_ref, gecikme_s=gecikme_s)
    ofset = mk.referans_faz_ofseti(ref, 0.0)
    return mk.olcum_hesapla(*model.veri(b, **kw), SPS, b, model.r_ref, ofset, gecikme_s=gecikme_s)


def ust_hata(model, s):
    """n = 3..6 hatası, |C2|'nin 1e-4'ü biriminde."""
    return max(abs(s.harmonikler[n] - model.gercek[n]) for n in range(2, 6)) / abs(model.gercek[1]) * 1e4


@pytest.mark.parametrize("tip", ["teget", "radyal"])
@pytest.mark.parametrize("f_hz", [23.0, -23.0, 10.0])
def test_merkez_ve_harmonikler_gercekci_enkoderle(model, tip, f_hz):
    """Merdivenli, gecikmeli enkoder; iki yön; iki bobin tipi."""
    s = olc(model, bobin(tip), f_hz=f_hz, gecikme_s=NET_GECIKME_S)
    assert abs(s.merkez_m - model.merkez) < 0.2e-6
    assert s.c2 == pytest.approx(model.gercek[1], rel=5e-5)
    assert ust_hata(model, s) < 0.3
    assert s.artik_orani < 1e-3 and s.aci_yontemi == "okuma saati"
    assert s.saat_sicramasi < 0.4 and mk.saglik_sorunlari(s, mk.parametreleri_yukle()) == []
    assert math.copysign(1, s.hiz_hz) == math.copysign(1, f_hz)


def test_hiz_dalgalanmasi_aki_integrasyonuyla_etkisiz(model):
    """Tur içi 2° açı dalgalanması (~%4 hız dalgası): akı uzayında hız hiç
    kullanılmadığı için merkez etkilenmez (gecikme biliniyorsa)."""
    s = olc(model, bobin(), dalga_derece=2.0, gecikme_s=NET_GECIKME_S)
    assert abs(s.merkez_m - model.merkez) < 0.3e-6
    assert ust_hata(model, s) < 0.3


def test_bilinmeyen_gecikme_dalgalanmayla_hata_yapar(model):
    """Gecikme 0 sanılırsa hız dalgalanması n = 2'yi n = 1'e karıştırır:
    bu test, gecikme ölçümünün neden gerektiğini belgeler."""
    s = olc(model, bobin(), dalga_derece=2.0, gecikme_s=0.0)
    assert abs(s.merkez_m - model.merkez) > 5e-6


@pytest.mark.parametrize("dipol", [False, True])
def test_cift_yon_gecikmeyi_olcer(model, dipol):
    """İki yönlü ölçüm net gecikmeyi bulur; referans dipolde (C2 = 0) de
    (faz n = 1'den ölçülür)."""
    b = bobin()
    kw = dict(dalga_derece=1.0, dipol_T=1e-3 if dipol else None)
    s = mk.cift_yon_hesapla(
        model.veri(b, f_hz=23.0, **kw), model.veri(b, f_hz=-23.0, tohum=7, **kw), SPS, b, model.r_ref
    )
    assert s.cift_yon
    assert s.gecikme_s == pytest.approx(NET_GECIKME_S, abs=3e-6)
    assert s.gecikme_belirsizligi_s < 1e-7  # güçlü sinyal: belirsizlik µs'nin çok altında


def test_cift_yon_birlesik_olcum_dogru(model):
    b = bobin()
    kw = dict(dalga_derece=2.0)
    ref = mk.cift_yon_hesapla(
        model.veri(b, f_hz=23.0, dipol_T=1e-3, **kw), model.veri(b, f_hz=-23.0, dipol_T=1e-3, **kw),
        SPS, b, model.r_ref,
    )
    ofset = mk.referans_faz_ofseti(ref, 0.0)
    s = mk.cift_yon_hesapla(
        model.veri(b, f_hz=23.0, **kw), model.veri(b, f_hz=-23.0, tohum=3, **kw), SPS, b, model.r_ref, ofset
    )
    assert abs(s.merkez_m - model.merkez) < 0.3e-6
    assert ust_hata(model, s) < 0.3


def test_enkoder_atlama_ve_titresimi(model):
    s = olc(model, bobin(), atla=0.01, titresim_s=5e-6, gecikme_s=NET_GECIKME_S)
    assert abs(s.merkez_m - model.merkez) < 2e-6
    assert s.saat_sicramasi < 0.4  # atlanan okumalar ve titreşim kayıp sanılmaz
    assert s.ayiklanan_aci == 0  # atlanan okuma bozuk sanılmaz


@pytest.mark.parametrize("tohum", range(4))
def test_tek_ornek_kaybi_okuma_saatinden_yakalanir(model, tohum):
    """Tek bir kayıp örnek artığı eşiğin altında bırakabilir; ama enkoder
    okumalarının düzenli saatine göre bir örneklik kalıcı kayma yaratır."""
    p = mk.parametreleri_yukle()
    b = bobin()
    s = mk.olcum_hesapla(*model.veri(b, kayip=1, tohum=tohum), SPS, b, model.r_ref)
    assert s.saat_sicramasi > 0.8
    assert s.saat_basamagi > 0.6  # eşik 0.5
    assert any("basamağı" in m for m in mk.saglik_sorunlari(s, p))


@pytest.mark.parametrize("sure_s", [2.0, 10.0])
def test_basamak_olcutu_saglikli_saciliamda_esigin_altinda(model, sure_s):
    """26 Kasım raporu A2: okuma anında ~45 µs saçılım varken eski ölçüt 10 s'de
    eşiğe yaklaşıyordu (benzetimde 0.57); basamak ölçütü sağlıklı veride küçük
    kalır, tek kayıpta ~1 olur."""
    p = mk.parametreleri_yukle()
    b = bobin()
    for tohum in range(3):
        s = mk.olcum_hesapla(*model.veri(b, f_hz=8.0, sure_s=sure_s, titresim_s=45e-6, tohum=tohum),
                             SPS, b, model.r_ref)
        assert s.saat_basamagi < 0.3, (sure_s, tohum, s.saat_basamagi, s.saat_sicramasi)
        assert not any("basamağı" in m for m in mk.saglik_sorunlari(s, p))
        k = mk.olcum_hesapla(*model.veri(b, f_hz=8.0, sure_s=sure_s, titresim_s=45e-6, tohum=tohum, kayip=1),
                             SPS, b, model.r_ref)
        assert k.saat_basamagi > 0.7, (sure_s, tohum, k.saat_basamagi)


def test_basamak_olcutu_kenardaki_kaybi_yakalar():
    """16:30'un kaybı pencerenin son 0.1 s'sindeydi (10 000 okumanın 9 889.'u)."""
    rng = np.random.default_rng(0)
    r = rng.uniform(-0.5, 0.5, 10_000) + rng.normal(0, 0.3, 10_000)
    assert mk.basamak_olcutu(r) < 0.3
    r[9_889:] -= 1.0
    assert mk.basamak_olcutu(r) > 0.7


def test_ornek_kaybi_artikla_yakalanir(model):
    """Akı integrali örneklerin zamanda düzgün olduğunu varsayar; kaybolan
    örnekler merkezi bozar ve bunu artık oranı eşiği yakalar."""
    p = mk.parametreleri_yukle()
    saglam = olc(model, bobin(), gecikme_s=NET_GECIKME_S)
    kayipli = olc(model, bobin(), kayip=3, gecikme_s=NET_GECIKME_S)
    assert saglam.artik_orani < p.artik_esigi / 10
    assert kayipli.artik_orani > 30 * saglam.artik_orani
    assert mk.saglik_sorunlari(saglam, p) == [] and mk.saglik_sorunlari(kayipli, p)


def test_gurultu_ve_sure(model):
    """1 µV gürültü (ADC 32x tabanının birkaç katı) merkezde µm altı hata."""
    s = olc(model, bobin(), gurultu_V=1e-6, gecikme_s=NET_GECIKME_S)
    assert abs(s.merkez_m - model.merkez) < 1e-6


@pytest.mark.parametrize("f_hz", [8.0, 13.0, 23.0])
def test_bozuk_enkoder_okumalari_onarilir(model, f_hz):
    """11 Kasım: RS485'te bozulan tek ya da iki ardışık okuma anlamsız açı taşır
    ve onarılmazsa artığı eşiğin üstüne çıkarıp ölçümü reddettirir."""
    p = mk.parametreleri_yukle()
    b = bobin()
    kw = dict(f_hz=f_hz, bozuk=6, cift_bozuk=2, gecikme_s=NET_GECIKME_S)
    s = olc(model, b, **kw)
    assert s.ayiklanan_aci == 6 + 2 * 2
    assert abs(s.merkez_m - model.merkez) < 0.5e-6
    assert s.artik_orani < p.artik_esigi / 10 and mk.saglik_sorunlari(s, p) == []
    with pytest.MonkeyPatch.context() as mp:  # onarım olmasa reddedilirdi
        mp.setattr(mk, "bozuk_acilari_ayikla", lambda a: (np.asarray(a, dtype=np.float64), 0))
        assert olc(model, b, **kw).artik_orani > p.artik_esigi


def test_karsi_aciya_dusen_bozuk_okuma_turu_kaydirmaz():
    """Bozuk değer gerçek açının ~180° karşısına düşerse unwrap bütün sonraki
    açıyı bir tur kaydırabilir; onarım unwrap'tan önce yapıldığı için olmaz."""
    okumalar = (np.arange(400) * 2.9) % 360
    okumalar[100] = (okumalar[99] + 181.5) % 360
    aci = np.repeat(okumalar, 3)
    duz, sayi = mk.bozuk_acilari_ayikla(aci)
    assert sayi == 1
    acilmis = np.degrees(np.unwrap(np.radians(duz)))
    assert acilmis[-1] - acilmis[0] == pytest.approx(399 * 2.9, abs=1e-6)


def test_motor_dururken_ve_saglam_veride_onarim_yok():
    durgun = np.full(1000, 123.4)
    durgun[::7] += 0.1  # enkoder titreşimi (1 adım)
    assert mk.bozuk_acilari_ayikla(durgun)[1] == 0
    duzgun = np.repeat((np.arange(500) * 2.9 + np.random.default_rng(1).normal(0, 0.2, 500)) % 360, 3)
    assert mk.bozuk_acilari_ayikla(duzgun)[1] == 0
