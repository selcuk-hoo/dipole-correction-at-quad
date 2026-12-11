"""Çevirme testi analizinin sentetik veriyle sınanması (donanım gerekmez)."""
from __future__ import annotations

import math

import numpy as np
import pytest

from merkezleme.cevirme_testi import analiz, merkezdeki_c2


def sentetik(beta=0.7, tau=0.4e-3, gamma=0.8e-3, eps=0.15e-3, i=-1, surukleme=0.3e-3, gurultu=0.2e-3,
             doksan=True, sira=("A", "B", "A", "B", "A", "Ae"), egim=1.0e-3, oturtma=0.0, sayi=12, tohum=0):
    """Fizik modeli (cevirme_testi docstring'i): ψ_A = β + i(τ + γ), ψ_B = β + i(τ − γ) (+90°)."""
    rng = np.random.default_rng(tohum)
    satirlar, seviye = [], {}
    t = 0.0
    for k, e in enumerate(sira, start=1):
        s = 1 if e[0] == "A" else -1
        t_k = tau + (egim if len(e) > 1 else 0.0) + rng.normal(0, oturtma)
        for j in range(sayi):
            t += 15.0
            psi = beta + i * (t_k + s * gamma) + surukleme * t / 3600 + rng.normal(0, gurultu)
            if s < 0 and doksan:
                psi += math.pi / 2
            psi = 0.5 * math.atan2(math.sin(2 * psi), math.cos(2 * psi))  # ½·arg C₂ aralığı
            satirlar.append({"durum": k, "etiket": e, "t_s": t, "psi_rad": psi})
        t += 600.0 if k < len(sira) and sira[k][0] != e[0] else 60.0  # çevirme ya da yalnız şim
        if len(e) == 1:
            seviye.setdefault(e, (tau + s * eps) * 1e3)  # aynı yüzey: A'da τ+ε, B'de τ−ε
    return satirlar, seviye


@pytest.mark.parametrize("doksan", [True, False])
@pytest.mark.parametrize("i", [1, -1])
def test_gamma_isaret_ve_yercekimi_roll(doksan, i):
    satirlar, seviye = sentetik(i=i, doksan=doksan)
    s = analiz(satirlar, seviye, {"Ae": 1.0})
    assert s["egim_orani"] == pytest.approx(i, abs=0.15)
    assert s["gamma_terazi_mrad"] == pytest.approx(0.8, abs=0.06)
    assert s["manyetik_roll_A_mrad"] == pytest.approx(0.4 + 0.8, abs=0.06)
    assert s["hedef_terazi_okumasi_mrad"] == pytest.approx(0.15 - 0.8, abs=0.06)
    assert s["model"]["surukleme_mrad_saat"] == pytest.approx(0.3, abs=0.15)
    assert s["gamma_sigma_gurultu_mrad"] < 0.05
    assert not [u for u in s["uyarilar"] if "Δψ/ΔL" in u]


def test_isaret_yoksa_uyarir_ve_yalniz_ham_gamma():
    satirlar, _ = sentetik(sira=("A", "B", "A", "B"))
    s = analiz(satirlar)
    assert abs(s["gamma_ham_mrad"]) == pytest.approx(0.8, abs=0.06)
    assert "gamma_terazi_mrad" not in s and any("İşaret bilinmiyor" in u for u in s["uyarilar"])


def test_aci_45_derece_sinirinda():
    satirlar, seviye = sentetik(beta=math.pi / 4 - 2e-4)
    s = analiz(satirlar, seviye, {"Ae": 1.0})
    assert s["gamma_terazi_mrad"] == pytest.approx(0.8, abs=0.06)


def test_oturtma_sacilimi_artiktan_gorunur():
    satirlar, seviye = sentetik(oturtma=0.3e-3, gurultu=0.05e-3, tohum=2)
    s = analiz(satirlar, seviye, {"Ae": 1.0})
    assert s["serbestlik"] == 2  # 5 eğimsiz durum, 3 parametre
    assert s["gamma_sigma_artik_mrad"] > s["gamma_sigma_gurultu_mrad"]


def test_iki_durumla_suruklenmesiz():
    satirlar, _ = sentetik(sira=("A", "B"), surukleme=0.0)
    s = analiz(satirlar)
    assert "surukleme_mrad_saat" not in s["model"] and s["serbestlik"] == 0
    assert abs(s["gamma_ham_mrad"]) == pytest.approx(0.8, abs=0.06)


@pytest.mark.parametrize("isaret", [1, -1])
def test_merkeze_tasima(isaret):
    """Merkezi z0'da olan kuadrupol + sekstupol: orijindeki harmonikler
    merkeze taşınınca C₂ geri gelmeli."""
    r = 0.025
    z0 = complex(1.2e-3, -0.7e-3)
    q, sx = 0.9 * np.exp(0.3j), 2e-3 * np.exp(1.1j)
    # B(z) = q·(s(z−z0)/r) + sx·(s(z−z0)/r)² = Σ C_n (s z / r)^(n−1)
    u0 = isaret * z0 / r
    c = {1: -q * u0 + sx * u0**2, 2: q - 2 * sx * u0, 3: sx}
    assert merkezdeki_c2(c, z0, r, isaret) == pytest.approx(q, abs=1e-12)
    # Taşımasız açı farkı ~ sekstupolün sızması kadar
    assert abs(np.angle(c[2] / q)) > 1e-5
