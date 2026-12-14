"""İvmeölçerle yerçekimi açısı ve 180° çevirme: benzetim ve hata bütçesi.

    python3 raporlar/ivmeolcer_cevirme_2026-12-14/benzetim.py

Model (şaft çerçevesi; açılar radyan):
  Enkoder θ okurken laboratuvarın "yukarı" yönü şaft çerçevesinde (U0 − θ) açısında durur.
  Sensörün x ekseni şaft çerçevesinde β açısında: 1. konumda β = ρ + δ, 2. konumda (kelepçe
  uçtan uca çevrilmiş) β = ρ − δ. ρ: kelepçenin referansının (pim) şafttaki açısı; δ: sensörün
  kelepçeye göre eğikliği (çipin kılıfta, kartın cepte eğikliği). y ekseni 1. konumda β + 90°,
  2. konumda β − 90° (çevirme ayna görüntüsü yapar).
  Duran ivmeölçer yukarı doğru +1 g okur: a_x = g cos((U0 − θ) − β) + ofset + gürültü.
  Uydurma a_x(θ) = A cos(θ − θ_x) + c, θ_x = U0 − β ("x ekseninin tam yukarıyı gösterdiği enkoder açısı").
  Çevirmeden: δ = (θ_x2 − θ_x1)/2 ve U0 − ρ = (θ_x1 + θ_x2)/2 (referansın tam yukarıyı gösterdiği açı).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

BURASI = Path(__file__).resolve().parent
G = 1.0  # g
S: dict = {}
rng = np.random.default_rng(20261214)


def olc(U0, beta, beta_y, duraklar, sigma, ofset=(0.012, -0.020)):
    """Duraklardaki x ve y okumaları (g)."""
    yukari = U0 - duraklar
    ax = G * np.cos(yukari - beta) + ofset[0] + rng.normal(0, sigma, duraklar.size)
    ay = G * np.cos(yukari - beta_y) + ofset[1] + rng.normal(0, sigma, duraklar.size)
    return ax, ay


def uydur(duraklar, a):
    """a = p cosθ + q sinθ + c  ->  A cos(θ − θ0) + c; θ0 döner."""
    M = np.column_stack([np.cos(duraklar), np.sin(duraklar), np.ones_like(duraklar)])
    p, q, c = np.linalg.lstsq(M, a, rcond=None)[0]
    return math.atan2(q, p), math.hypot(p, q), c


def konum_olc(U0, rho, delta, konum, duraklar, sigma):
    if konum == 1:
        b, by = rho + delta, rho + delta + math.pi / 2
    else:
        b, by = rho - delta, rho - delta - math.pi / 2
    ax, ay = olc(U0, b, by, duraklar, sigma)
    tx = uydur(duraklar, ax)[0]
    ty = uydur(duraklar, ay)[0]
    # y'den x açısı: θ_y = U0 − β_y = θ_x ∓ 90°
    tx_y = ty + (math.pi / 2 if konum == 1 else -math.pi / 2)
    ort = math.atan2(math.sin(tx) + math.sin(tx_y), math.cos(tx) + math.cos(tx_y))
    return ort, (ax, ay)


def sar(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


duraklar = np.radians(np.arange(0, 360, 30)) + 0.37  # 12 durak; başlangıç keyfi
T_durak = 1.0  # s, durak başına ortalama
SENSORLER = {"ADXL355 (25 µg/√Hz)": 25e-6, "ucuz MEMS, ör. MPU6050 (400 µg/√Hz)": 400e-6}
S["durak_sayisi"], S["durak_suresi_s"] = int(duraklar.size), T_durak

# --- Örnek: δ = 15 mrad (0.86°) abartısız tipik çip eğikliği ---
U0, rho, delta = 1.234, 0.40, 0.015
sigma = 25e-6 / math.sqrt(2 * T_durak)
t1, (ax1, _) = konum_olc(U0, rho, delta, 1, duraklar, sigma)
t2, (ax2, _) = konum_olc(U0, rho, delta, 2, duraklar, sigma)
S["ornek"] = dict(delta_gercek_mrad=delta * 1e3, theta1_mrad=round(sar(t1) * 1e3, 2), theta2_mrad=round(sar(t2) * 1e3, 2),
                  delta_bulunan_mrad=round(sar(t2 - t1) / 2 * 1e3, 3),
                  referans_yukari_gercek_mrad=round(sar(U0 - rho) * 1e3, 2),
                  referans_yukari_bulunan_mrad=round(sar((t1 + t2) / 2) * 1e3, 3))

# --- Monte Carlo: sensör gürültüsü ve kelepçenin yerine oturma tekrarlanabilirliği ---
R_kelepce = 30.0  # mm, pimin eksene uzaklığı (kabaca)
MC = {}
for ad, nd in SENSORLER.items():
    for oturma_mm in (0.0, 0.02, 0.05):
        sig = nd / math.sqrt(2 * T_durak)
        s_eps = oturma_mm / R_kelepce
        dd, rr = [], []
        for _ in range(1000):
            d = rng.normal(0, 0.017)
            e1, e2 = rng.normal(0, s_eps), rng.normal(0, s_eps)
            a1, _ = konum_olc(U0, rho + e1, d, 1, duraklar, sig)
            a2, _ = konum_olc(U0, rho + e2, d, 2, duraklar, sig)
            dd.append(sar(a2 - a1) / 2 - d)
            rr.append(sar((a1 + a2) / 2 - (U0 - rho)))
        MC[f"{ad} | oturma {oturma_mm} mm"] = dict(delta_hata_mrad=round(float(np.std(dd)) * 1e3, 3),
                                                   referans_hata_mrad=round(float(np.std(rr)) * 1e3, 3))
S["monte_carlo"] = MC
S["oturma_aci_mrad"] = {f"{m} mm": round(m / R_kelepce * 1e3, 2) for m in (0.02, 0.05)}

# --- Hata bütçesi (mrad): bobinin 0° yönünün tam yukarıyı gösterdiği enkoder açısı ---
butce = {
    "sensör gürültüsü + kelepçe oturması (ADXL355, 0.02 mm; çevirmeden sonra)":
        MC["ADXL355 (25 µg/√Hz) | oturma 0.02 mm"]["referans_hata_mrad"],
    "şafttaki referans → karkas kilidi (0.05 mm, r = 21 mm)": round(0.05 / 21 * 1e3, 2),
    "karkas kilidi → oyuklar (her tel 0.05 mm, r = 20 mm; iki telin ortalaması)": round(0.05 / 20 / math.sqrt(2) * 1e3, 2),
    "kayış: durağan ↔ dönerken fark (≈3 mrad, düzeltildikten sonra kalan)": 0.5,
}
S["butce_mrad"] = butce
S["butce_toplam_mrad"] = round(math.sqrt(sum(v ** 2 for v in butce.values())), 2)
S["cevirmesiz_cip_egikligi_mrad"] = 17.5  # ~1°, tipik kılıf hizalama hatası (veri sayfasında denetlenmeli)

(BURASI / "sonuclar.json").write_text(json.dumps(S, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(S, ensure_ascii=False, indent=1))

# --- Şekil: iki konumda x okumaları ve uydurma; sağda tepe büyütülmüş ---
plt.rcParams.update({"font.size": 9})
fig, (ax, ic) = plt.subplots(1, 2, figsize=(7.6, 3.1), gridspec_kw={"width_ratios": [2.6, 1]})
th = np.linspace(0, 2 * np.pi, 4000)
tepe = []
for a, t, renk, ad in ((ax1, t1, "C0", "1. konum (kart mıknatısa bakıyor)"), (ax2, t2, "C3", "2. konum (çevrilmiş)")):
    _, A, c = uydur(duraklar, a)
    tepe.append(A + c)
    ax.plot(np.degrees(duraklar % (2 * np.pi)), a, "o", color=renk, ms=5)
    ax.plot(np.degrees(th), A * np.cos(th - t) + c, "-", color=renk, lw=1.2, label=ad)
    ic.plot(np.degrees(th), A * np.cos(th - t) + c, "-", color=renk, lw=1.4)
    for e in (ax, ic):
        e.axvline(math.degrees(t % (2 * np.pi)), color=renk, lw=0.9, ls=":")
ax.set_xlabel("enkoder açısı θ (°)")
ax.set_ylabel("sensörün x okuması (g)")
ax.set_xlim(0, 360)
ax.set_xticks(range(0, 361, 60))
ax.legend(frameon=False, loc="lower left", fontsize=8)
ax.set_title("12 durakta okuma ve uydurulan sinüs (δ = 15 mrad)", fontsize=9)
ic.set_xlim(43, 52)
ic.set_ylim(max(tepe) - 0.0012, max(tepe) + 0.0002)
ic.set_yticks([])
ic.set_xlabel("θ (°)")
ic.set_title("tepe, büyütülmüş:\n2δ = 30 mrad = 1.7°", fontsize=8)
fig.tight_layout()
fig.savefig(BURASI / "sekil_sinus.pdf")
