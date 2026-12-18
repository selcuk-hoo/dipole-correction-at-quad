"""Karkasın içindeki ivmeölçer, karkası bir kez ters takarak kalibrasyon: benzetim ve hata bütçesi.

    python3 raporlar/ivmeolcer_cevirme_2026-12-14/benzetim.py

Model (laboratuvar çerçevesi; açılar radyan):
  x ekseni şaft boyunca, z yukarı. Enine düzlemde açı +y'den +z'ye doğru ölçülür; "tam yukarı" 90°.
  Şaft θ_s kadar dönmüşken enkoder e = θ_s + e0 okur; e0 o oturumun keyfi sıfırıdır.
  Karkas şafta φ açısıyla oturur (her takılışta başka). Ters takılışta karkas önce düşey eksen
  etrafında 180° çevrilir (gerçek döndürme matrisiyle). Karkasın içinde (gövde çerçevesi, u ekseni
  karkas boyunca):
    - bobin A'nın iki iletkeni ε ± 45°'de, r = 20 mm (ε: oyuk hatalarından gelen küçük sapma);
      ε + 45°'deki iletkende akım +u, ötekinde −u yönünde;
    - sensörün x ekseni σ'da (çipin eğikliği), y ekseni σ + 90°'de.
  Kuadrupol: A_x = −(G/2) r² cos 2(α − ψ); ψ kuadrupolün yerçekimine göre açısı (aranan).
  Bobin: Φ(e) = Σ (akımın x bileşeni) · A_x(iletken); Φ = K sin 2(e − θ_q) uydurulur, θ_q bulunur.
  Sensör (durağan): a_x = x̂_sensör · ẑ (yukarı +1 g); a_x(e) = A cos(e − θ_g) + c uydurulur.
  Fark D = θ_q − θ_g + 90° (180°'nin katları atılır). Beklenen: normal takılışta D = ψ + κ, ters
  takılışta D = ψ − κ, κ = σ − ε. Bu ilişki aşağıda döndürme matrisleriyle sayısal olarak denetlenir.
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
S: dict = {}
rng = np.random.default_rng(20261215)

R_TEL = 0.020                                              # m, A'nın iletkenleri
ACI_BOBIN = np.linspace(0, 2 * np.pi, 72, endpoint=False)  # bobin akısının örneklendiği açılar
DURAKLAR = np.radians(np.arange(0, 360, 30)) + 0.37         # 12 durak; başlangıç keyfi
T_DURAK = 1.0                                               # s, durak başına ortalama
SENSORLER = {"ADXL355 (25 µg/√Hz)": 25e-6, "ucuz MEMS, ör. MPU6050 (400 µg/√Hz)": 400e-6}
U = np.array([1.0, 0.0, 0.0])
MRAD = 1e3


def Rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def yon(alfa):
    """Gövde çerçevesinde enine birim vektör: +y'den +z'ye alfa."""
    return np.array([0.0, math.cos(alfa), math.sin(alfa)])


def enine_don(q, aci):
    """q vektörünü x ekseni etrafında aci (dizi) kadar döndür; (y, z) döner."""
    c, s = np.cos(aci), np.sin(aci)
    return c * q[1] - s * q[2], s * q[1] + c * q[2]


def sar(a, periyot=2 * math.pi):
    return (a + periyot / 2) % periyot - periyot / 2


def uydur1(e, a):
    """a = p cos e + q sin e + c  ->  A cos(e − e0) + c; e0 döner."""
    M = np.column_stack([np.cos(e), np.sin(e), np.ones_like(e)])
    p, q, c = np.linalg.lstsq(M, a, rcond=None)[0]
    return math.atan2(q, p), math.hypot(p, q), c


def bobin_theta_q(e0, phi, ters, psi, eps):
    """Bobinin ölçtüğü kuadrupol açısı (enkoder çerçevesinde, 180°'nin katları belirsiz)."""
    F = Rz(math.pi) if ters else np.eye(3)
    aci = ACI_BOBIN - e0 + phi            # şaftın açısı + karkasın oturma açısı
    Phi = np.zeros_like(aci)
    for alfa, akim in ((eps + math.pi / 4, 1.0), (eps - math.pi / 4, -1.0)):
        q = F @ (R_TEL * yon(alfa))
        y, z = enine_don(q, aci)
        jx = akim * (F @ U)[0]            # x etrafında dönme akımın x bileşenini değiştirmez
        Phi += jx * (-0.5 * (y ** 2 + z ** 2) * np.cos(2 * (np.arctan2(z, y) - psi)))
    M = np.column_stack([np.cos(2 * ACI_BOBIN), np.sin(2 * ACI_BOBIN), np.ones_like(ACI_BOBIN)])
    a, b, _ = np.linalg.lstsq(M, Phi, rcond=None)[0]
    # Φ = K sin 2(e − θq) = K (sin 2e cos 2θq − cos 2e sin 2θq): a = −K sin 2θq, b = K cos 2θq, K > 0
    return math.atan2(-a, b) / 2


def sensor_okuma(e0, phi, ters, sig, gurultu, ofset=(0.012, -0.020)):
    """Duraklardaki x ve y okumaları (g)."""
    F = Rz(math.pi) if ters else np.eye(3)
    aci = DURAKLAR - e0 + phi
    _, zx = enine_don(F @ yon(sig), aci)
    _, zy = enine_don(F @ yon(sig + math.pi / 2), aci)
    ax = zx + ofset[0] + rng.normal(0, gurultu, DURAKLAR.size)
    ay = zy + ofset[1] + rng.normal(0, gurultu, DURAKLAR.size)
    return ax, ay


def sensor_theta_g(ax, ay, ters):
    """x ekseninin tam yukarıyı gösterdiği enkoder açısı; x ve y'den ortalama."""
    tx = uydur1(DURAKLAR, ax)[0]
    ty = uydur1(DURAKLAR, ay)[0]
    tx_y = ty + (-math.pi / 2 if ters else math.pi / 2)   # ters takılışta y, x'in öbür yanına düşer
    return math.atan2(math.sin(tx) + math.sin(tx_y), math.cos(tx) + math.cos(tx_y))


def takilis(psi, sig, eps, ters, e0, phi, gurultu_s=0.0, sig_q=0.0, sistematik=0.0):
    """Bir takılışta yerçekimi + manyetik ölçüm. D = θq − θg + 90° (mod 180°)."""
    ax, ay = sensor_okuma(e0, phi, ters, sig, gurultu_s)
    tg = sensor_theta_g(ax, ay, ters)
    tq = bobin_theta_q(e0, phi, ters, psi, eps) + (rng.normal(0, sig_q) if sig_q else 0.0) + sistematik
    return sar(tq - tg + math.pi / 2, math.pi), tg, tq


# ---------------------------------------------------------------- 1) model denetimi
# Gürültüsüz: D normal takılışta ψ + κ, ters takılışta ψ − κ olmalı; φ ve e0'dan bağımsız olmalı.
en_buyuk = 0.0
for _ in range(500):
    psi, sig, eps = rng.normal(0, 0.01), rng.normal(0, 0.02), rng.normal(0, 0.003)
    kappa = sig - eps
    for ters, beklenen in ((False, psi + kappa), (True, psi - kappa)):
        D, _, _ = takilis(psi, sig, eps, ters, rng.uniform(0, 2 * math.pi), rng.uniform(0, 2 * math.pi))
        en_buyuk = max(en_buyuk, abs(sar(D - beklenen, math.pi)))
assert en_buyuk < 1e-9, en_buyuk
S["model_denetimi"] = {"deneme": 500, "en_buyuk_sapma_mrad": float(f"{en_buyuk * MRAD:.1e}"),
                       "aciklama": "rastgele ψ, σ, ε, oturma açısı ve enkoder sıfırıyla; D = ψ ± κ"}

# ---------------------------------------------------------------- 2) sayılarla örnek
S["durak_sayisi"], S["durak_suresi_s"] = int(DURAKLAR.size), T_DURAK
psi, sig, eps = 0.002, 0.015, 0.001          # κ = σ − ε = 14 mrad
gur = SENSORLER["ADXL355 (25 µg/√Hz)"] / math.sqrt(2 * T_DURAK)
ornek_takilis = {}
for ad, ters, e0, phi in (("normal", False, 1.234, 0.40), ("ters", True, 4.100, 2.10)):
    D, tg, tq = takilis(psi, sig, eps, ters, e0, phi, gur)
    ornek_takilis[ad] = dict(oturma_aci_derece=round(math.degrees(phi), 1), enkoder_sifiri_mrad=round(e0 * MRAD, 1),
                             theta_g_mrad=round((tg % (2 * math.pi)) * MRAD, 2),
                             theta_q_mrad=round((tq % math.pi) * MRAD, 2), D_mrad=round(D * MRAD, 2))
Dn, Dt = ornek_takilis["normal"]["D_mrad"], ornek_takilis["ters"]["D_mrad"]
S["ornek"] = dict(psi_gercek_mrad=psi * MRAD, sigma_cip_mrad=sig * MRAD, eps_oyuk_mrad=eps * MRAD,
                  kappa_gercek_mrad=round((sig - eps) * MRAD, 2), takilislar=ornek_takilis,
                  psi_bulunan_mrad=round((Dn + Dt) / 2, 2), kappa_bulunan_mrad=round((Dn - Dt) / 2, 2))

# ---------------------------------------------------------------- 3) Monte Carlo
SIG_Q = 0.15e-3        # 1 dakikalık kuadrupol açısı ölçümünün gürültüsü (17 Kasım: 0.1–0.2 mrad)
DRIFT = 0.05e-3        # iki takılış arasında (~1 sa) quad açısının kayması (ısınmış: 0.17 mrad / 3.4 sa)
KAYIS = 0.5e-3         # kayış: durağan ↔ 8 Hz farkı, ≈3 mrad'lık düzeltmeden sonra kalan (varsayım)
BURULMA = 0.28e-3      # şaftın burulması durağan ↔ 8 Hz, en kötü durum (14 Aralık raporu)


def monte_carlo(sig_q=0.0, nd=0.0, drift=0.0, sist=0.0, N=1000):
    """Kalibrasyon (iki takılış) ve sonraki bir günün ölçümü; hataların standart sapması (mrad)."""
    gurultu_s = nd / math.sqrt(2 * T_DURAK)
    h_psi_kal, h_kappa, h_psi_gun = [], [], []
    for _ in range(N):
        psi, sig, eps = rng.normal(0, 0.005), rng.normal(0, 0.017), rng.normal(0, 0.00177)
        kappa = sig - eps
        sistem = rng.normal(0, sist) if sist else 0.0      # her ölçümde aynı (durağan ↔ 8 Hz)
        kayma = rng.normal(0, drift) if drift else 0.0      # 2. takılışa kadar quad'ın kayması
        phi1 = rng.uniform(0, 2 * math.pi)
        D1, _, _ = takilis(psi, sig, eps, False, rng.uniform(0, 2 * math.pi), phi1, gurultu_s, sig_q, sistem)
        D2, _, _ = takilis(psi + kayma, sig, eps, True, rng.uniform(0, 2 * math.pi), rng.uniform(0, 2 * math.pi),
                           gurultu_s, sig_q, sistem)
        psi_k, kappa_k = (D1 + D2) / 2, (D1 - D2) / 2
        # Sonraki bir gün: karkas normal yönde yerinde, enkoderin sıfırı yeni.
        Dg, _, _ = takilis(psi, sig, eps, False, rng.uniform(0, 2 * math.pi), phi1, gurultu_s, sig_q, sistem)
        h_psi_kal.append(psi_k - psi)
        h_kappa.append(kappa_k - kappa)
        h_psi_gun.append(Dg - kappa_k - psi)
    f = lambda v: round(float(np.std(v)) * MRAD, 3)
    return dict(psi_kalibrasyon=f(h_psi_kal), kappa=f(h_kappa), psi_gunluk=f(h_psi_gun))


butce = {
    "kuadrupol açısının ölçüm gürültüsü (1 dk, σ = 0.15 mrad)": monte_carlo(sig_q=SIG_Q),
    "sensör gürültüsü (ADXL355)": monte_carlo(nd=25e-6),
    "sensör gürültüsü (ucuz MEMS)": monte_carlo(nd=400e-6),
    "iki takılış arasında quad'ın kayması (0.05 mrad)": monte_carlo(drift=DRIFT),
    "kayış: düzeltmeden sonra kalan (0.5 mrad)": monte_carlo(sist=KAYIS),
    "şaftın burulması: durağan ↔ 8 Hz (en çok 0.28 mrad)": monte_carlo(sist=BURULMA),
}
S["butce_mrad"] = butce
S["toplam_mrad"] = {
    "kayışla (bugünkü düzen)": monte_carlo(sig_q=SIG_Q, nd=25e-6, drift=DRIFT, sist=math.hypot(KAYIS, BURULMA)),
    "kayışsız (doğrudan motor)": monte_carlo(sig_q=SIG_Q, nd=25e-6, drift=DRIFT, sist=BURULMA),
}
S["toplam_aralik_mrad"] = {
    f"σ_q = {s * MRAD:.2f} mrad, kayışsız": monte_carlo(sig_q=s, nd=25e-6, drift=DRIFT, sist=BURULMA)
    for s in (0.10e-3, 0.20e-3)}
S["varsayimlar_mrad"] = dict(sig_q=SIG_Q * MRAD, drift=DRIFT * MRAD, kayis=KAYIS * MRAD, burulma=BURULMA * MRAD)

# Şaftın burulması (14 Aralık raporundaki hesap): θ = T L / (G J)
J = math.pi / 32 * (0.047 ** 4 - 0.043 ** 4)
S["burulma"] = dict(J_m4=float(f"{J:.3e}"), GJ_Nm2_G5GPa=round(5e9 * J), T_Nm=0.2, L_m=1.0,
                    aci_mrad=round(0.2 * 1.0 / (5e9 * J) * MRAD, 2))
# Masada çevirme (yedek yol): oyuk içindeki tel konumu sınırı
S["masa_oyuk_siniri_mrad"] = round(0.05e-3 / R_TEL / math.sqrt(2) * MRAD, 2)
S["cevirmesiz_cip_egikligi_mrad"] = 17.5   # ~1°, tipik kılıf hizalama hatası (veri sayfasında denetlenmeli)

(BURASI / "sonuclar.json").write_text(json.dumps(S, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(S, ensure_ascii=False, indent=1))

# ---------------------------------------------------------------- şekiller
plt.rcParams.update({"font.size": 9})

# (a) Bir takılışta 12 durağın x ve y okuması ve uydurulan sinüsler
ax_, ay_ = sensor_okuma(1.234, 0.40, False, 0.015, gur)
tx = uydur1(DURAKLAR, ax_)
ty = uydur1(DURAKLAR, ay_)
fig, e = plt.subplots(figsize=(7.2, 3.0))
th = np.linspace(0, 2 * np.pi, 2000)
for a, (t0, A, c), renk, ad in ((ax_, tx, "C3", "x ekseni"), (ay_, ty, "C2", "y ekseni")):
    e.plot(np.degrees(DURAKLAR % (2 * np.pi)), a, "o", color=renk, ms=5)
    e.plot(np.degrees(th), A * np.cos(th - t0) + c, "-", color=renk, lw=1.2, label=f"{ad}: okumalar ve uydurulan sinüs")
tg_derece = math.degrees(tx[0] % (2 * np.pi))
e.axvline(tg_derece, color="C3", lw=0.9, ls=":")
e.annotate(r"$\theta_g$: x ekseni tam yukarıda", xy=(tg_derece, 1.02), xytext=(tg_derece + 22, 1.32),
           fontsize=8, va="center", arrowprops=dict(arrowstyle="->", lw=0.8))
e.set_xlabel("enkoder açısı (°)")
e.set_ylabel("sensörün okuması (g)")
e.set_xlim(0, 360)
e.set_ylim(-1.25, 1.5)
e.set_yticks([-1.0, -0.5, 0.0, 0.5, 1.0])
e.set_xticks(range(0, 361, 60))
e.legend(frameon=False, loc="lower left", fontsize=8)
fig.tight_layout()
fig.savefig(BURASI / "sekil_sinus.pdf")
plt.close(fig)

# (b) Kalibrasyonun sayı doğrusu: D1 = ψ + κ, D2 = ψ − κ, ortalama ψ
p_b, k_b = (Dn + Dt) / 2, (Dn - Dt) / 2      # metindeki hesapla aynı: yuvarlanmış D'lerden
fig, e = plt.subplots(figsize=(7.2, 1.9))
e.axhline(0, color="0.3", lw=0.8)
for x, renk, metin, dy in ((Dn, "C0", f"1. takılış (normal)\n$D_1 = \\psi + \\kappa$ = {Dn:.2f}", 0.55),
                           (Dt, "C3", f"2. takılış (ters)\n$D_2 = \\psi - \\kappa$ = {Dt:.2f}", 0.55),
                           (p_b, "k", f"ortalama: $\\psi$ = {p_b:.3f}", -0.62)):
    e.plot([x], [0], "o", color=renk, ms=8, zorder=3)
    e.text(x, dy, metin, ha="center", va="center", fontsize=8.5, color=renk)
for x0, x1 in ((p_b, Dn), (p_b, Dt)):
    e.annotate("", xy=(x1, -0.12), xytext=(x0, -0.12), arrowprops=dict(arrowstyle="->", lw=0.9, color="0.35"))
e.text((p_b + Dn) / 2, -0.30, f"$\\kappa$ = {k_b:.3f}", ha="center", fontsize=8.5, color="0.25")
e.text((p_b + Dt) / 2, -0.30, f"$\\kappa$ = {k_b:.3f}", ha="center", fontsize=8.5, color="0.25")
e.set_xlim(-20, 24)
e.set_ylim(-1.0, 1.1)
e.set_yticks([])
e.set_xlabel("fark D (mrad)")
for k in ("left", "right", "top"):
    e.spines[k].set_visible(False)
fig.tight_layout()
fig.savefig(BURASI / "sekil_kalibrasyon.pdf")
plt.close(fig)
