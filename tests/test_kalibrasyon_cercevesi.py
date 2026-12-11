"""Kalibrasyonun kuadrupol çerçevesinde denetimi (26 Kasım raporu Ö4)."""
from __future__ import annotations

import dataclasses
import math

import numpy as np
import pytest

from merkezleme.harmonikler import HarmonikKonvansiyonu, HarmonikOlcumu
from merkezleme.kalibrasyon import (
    BEKLENEN_V_EKSI_H_DERECE, cerceve_denetimi, cerceve_tepkileri, kuadrupol_acisi,
)
from merkezleme.modlar import ModBazi
from merkezleme.simulator import Simulator
from merkezleme.yapilandirma import yapilandirma_yukle

EPS = 0.005


@pytest.fixture(scope="module")
def kfg():
    from pathlib import Path

    return yapilandirma_yukle(Path(__file__).resolve().parents[1] / "yapilandirma.yaml")


def sim_kalibrasyonu(kfg, cerceve_derece=0.0, isaret=1.0, ayna=False):
    """Simülatörden (R, ψ): her mod için dy/dε, ölçüm zincirindeki gibi."""
    sim = Simulator(kfg.simulator, kfg.miknatis, kfg.harmonikler)
    sim.ayar = dataclasses.replace(sim.ayar, olcum_cercevesi_acisi_derece=cerceve_derece)
    konv = HarmonikKonvansiyonu(kfg.harmonikler)
    mb = ModBazi(kfg.modlar, kfg.miknatis)
    I0 = np.full(4, 9.5)

    def olc(I):
        m = sim.olc(I, gurultu=False)
        return HarmonikOlcumu({n: isaret * c for n, c in m.bilesenler.items()}, mutlak_gradyen_T_m=m.mutlak_gradyen_T_m)

    m0 = olc(I0)
    z0, g0 = konv.merkez(m0), konv.gradyen_T_m(m0)
    egimler = {}
    for mod in ("Q", "H", "V", "M"):
        m = olc(mb.akimlar(mb.bagil_sapma(I0) + EPS * mb.mod_vektoru(mod)))
        dz = (konv.merkez(m) - z0) / EPS
        if ayna and mod == "V":
            dz = -dz  # V'nin tepkisi H'ye göre öbür yanda: bobin sırası ayna
        egimler[mod] = np.array([dz.real, dz.imag, (konv.gradyen_T_m(m) - g0) / g0 / EPS])
    return mb.response_matrisi(egimler), kuadrupol_acisi(m0.bilesen(2)), mb


def test_simulatorde_v_h_nin_arti_90_derecesi(kfg):
    R, psi, mb = sim_kalibrasyonu(kfg)
    u = cerceve_tepkileri(R, mb, psi)
    fark = math.degrees(math.atan2(u["V"].imag, u["V"].real) - math.atan2(u["H"].imag, u["H"].real)) % 360
    assert fark == pytest.approx(BEKLENEN_V_EKSI_H_DERECE, abs=1.0)


@pytest.mark.parametrize("cerceve", [0.0, 37.0, -128.0])
@pytest.mark.parametrize("isaret", [1.0, -1.0])
def test_simulator_kalibrasyonu_her_cercevede_temiz(kfg, cerceve, isaret):
    """Enkoder sıfırı (çerçeve) ve C₂'nin işareti (ör. ölçüm bobini kutupları) denetimi etkilemez."""
    R, psi, mb = sim_kalibrasyonu(kfg, cerceve, isaret)
    assert cerceve_denetimi(R, mb, psi) == []


def test_ayna_bobin_sirasi_yakalanir(kfg):
    R, psi, mb = sim_kalibrasyonu(kfg, 21.0, ayna=True)
    assert any("ayna" in n for n in cerceve_denetimi(R, mb, psi))


def test_dik_olmayan_tepki_yakalanir(kfg):
    R, psi, mb = sim_kalibrasyonu(kfg)
    # V sütun tepkisini H'ye doğru 40° döndür
    zH = (R[0] + 1j * R[1]) @ mb.mod_vektoru("H")
    zV = (R[0] + 1j * R[1]) @ mb.mod_vektoru("V")
    yeni_zV = zV * np.exp(-1j * math.radians(40))
    z = R[0] + 1j * R[1] + (yeni_zV - zV) * mb.mod_vektoru("V") / 4
    R2 = R.copy()
    R2[0], R2[1] = z.real, z.imag
    nedenler = cerceve_denetimi(R2, mb, psi)
    assert any("dik değil" in n or "eksen" in n for n in nedenler), nedenler
    assert abs(zH) > 0


def test_aci_bilinmiyorsa_denetlenmez(kfg):
    R, _, mb = sim_kalibrasyonu(kfg, ayna=True)
    assert cerceve_denetimi(R, mb, None) == []


def _fit(mod, egimler, lineer):
    from merkezleme.kalibrasyon import BilesenFiti, ModFiti

    return ModFiti(mod=mod, epsilonlar=(-0.01, 0.0, 0.01), bilesenler={
        ad: BilesenFiti(bilesen=ad, egim=e, kesisim=0.0, artiklar=(0.0,), artik_rms=0.0,
                        r2=1.0 if ad not in lineer else 0.8, tepki=abs(e) * 0.01, tepki_veriyor=True,
                        lineer_mi=ad not in lineer)
        for ad, e in zip(("x_c", "y_c", "g"), egimler)})


def test_dogrusallik_yalniz_asil_tepkide(kfg):
    """H'nin g'ye etkisi ikinci derecedendir (R² düşük beklenir); Q'nun g'si asıl tepkidir."""
    from merkezleme.kalibrasyon import supheli_nedenleri

    R, psi, mb = sim_kalibrasyonu(kfg)
    fitler = {"H": _fit("H", (-0.04, 0.001, 0.01), {"g", "y_c"}), "V": _fit("V", (0.0, -0.04, 0.0), set()),
              "Q": _fit("Q", (0.0, 0.0, 1.0), set()), "M": _fit("M", (0.002, 0.001, 0.0), {"x_c"})}
    n = supheli_nedenleri(R, fitler, 1.0, None, mb, kfg.kalibrasyon, kfg.duzeltme, psi)
    assert not any("lineer" in x for x in n), n
    fitler["H"] = _fit("H", (-0.04, 0.001, 0.01), {"x_c"})
    fitler["Q"] = _fit("Q", (0.0, 0.0, 1.0), {"g"})
    n = supheli_nedenleri(R, fitler, 1.0, None, mb, kfg.kalibrasyon, kfg.duzeltme, psi)
    assert any(x.startswith("H modu fiti lineer değil: x_c") for x in n)
    assert any(x.startswith("Q modu fiti lineer değil: g") for x in n)
