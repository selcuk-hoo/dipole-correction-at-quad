"""14 Aralık 2026 lab ölçümlerinin analizi: T1 (bobin A/B), T2 (hız), skew (modlar), USB.

    python3 raporlar/lab_testleri_2026-12-14/analiz.py

Girdi: bu klasördeki olcumler_1.csv (09:55 çalıştırması), olcumler_2.csv (11:16 çalıştırması),
olcumler_11aralik.csv (11 Aralık tam çalıştırma, ±8 Hz karşılaştırması için) ve
usb_cekirdek_gunlugu.txt. Çıktı: sonuclar.json ve şekiller.
"""
from __future__ import annotations

import csv
import json
import math
import re
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

BURASI = Path(__file__).resolve().parent
R_REF = 0.025  # m
ESIK_BASAMAK = 0.5
S: dict = {}


def oku(ad):
    return list(csv.DictReader(open(BURASI / ad, encoding="utf-8")))


def C(s, n):
    return complex(float(s[f"b{n}_T"]), float(s[f"a{n}_T"]))


def saglam(x):
    return float(x["saat_basamagi"]) < ESIK_BASAMAK


def net(x, bg):
    """Arka plan çıkarılmış merkez (µm, karmaşık), ψ (mrad), |C2| (mT)."""
    c1, c2 = C(x, 1) - bg[1], C(x, 2) - bg[2]
    return -R_REF * c1 / c2 * 1e6, 0.5 * math.atan2(c2.imag, c2.real) * 1e3, abs(c2) * 1e3


def ort(satirlar, bg):
    v = [net(x, bg) for x in satirlar]
    z = np.array([a[0] for a in v])
    return dict(n=len(v), z=z.mean(), z_sem=float(np.std(z) / math.sqrt(len(z))),
                z_sd=(float(np.std(z.real)), float(np.std(z.imag))),
                psi=float(np.mean([a[1] for a in v])), psi_sd=float(np.std([a[1] for a in v])),
                C2=float(np.mean([a[2] for a in v])))


def k(z, d=1):
    return [round(float(z.real), d), round(float(z.imag), d)]


r1, r2, r11 = oku("olcumler_1.csv"), oku("olcumler_2.csv"), oku("olcumler_11aralik.csv")

# --- Arka plan (akımsız ortam alanı) ---
def arka(rs, blok, kanal):
    s = [x for x in rs if x["blok"] == blok and x["kanal"].startswith(kanal)]
    return s, {n: np.mean([C(x, n) for x in s if not x["saglik"]]) if any(not x["saglik"] for x in s) else None
               for n in (1, 2)}


s1, _ = arka(r1, "hazirlik", "Düz bobin A")
S["sabah_arka_plan_basamak"] = [round(float(x["saat_basamagi"]), 2) for x in s1]
S["sabah_arka_plan_C1_uT"] = [round(abs(C(x, 1)) * 1e6, 2) for x in s1]
_, bA = arka(r2, "kapanis", "Düz bobin A")
_, bB = arka(r2, "kapanis", "Düz bobin B")
S["arka_plan_A_C1_uT"] = k(bA[1] * 1e6, 2)
S["arka_plan_B_C1_uT"] = k(bB[1] * 1e6, 2)

# --- T2: hız taraması ---
# Her çalıştırmanın kendi 8 Hz ölçümü çapa: 1. çalıştırmada T1'in I0 A ölçümleri (10:42-10:45, 8 Hz),
# 2. çalıştırmada T2'nin iki 8 Hz grubu. Çalıştırmalar arasında yeniden ısınma farkı var (~26 µm).
capa1 = ort([x for x in r1 if x["blok"] == "T1" and x["etiket"].startswith("I0 A") and saglam(x) and not x["saglik"]], bA)
t2_2 = [x for x in r2 if x["blok"] == "T2"]
capa2 = ort([x for x in t2_2 if x["etiket"].startswith("8 Hz") and saglam(x)], bA)
S["capa_8Hz_1_um"], S["capa_8Hz_2_um"] = k(capa1["z"]), k(capa2["z"])
S["capa_8Hz_psi_mrad"] = [round(capa1["psi"], 2), round(capa2["psi"], 2)]
S["calistirmalar_arasi_fark_um"] = round(abs(capa2["z"] - capa1["z"]), 1)
ilk8, son8 = ort([x for x in t2_2[:8] if saglam(x)], bA), ort([x for x in t2_2[-8:] if saglam(x)], bA)
S["T2_8Hz_ilk_son_fark_um"] = round(abs(son8["z"] - ilk8["z"]), 1)

u_rad = capa2["z"] / abs(capa2["z"])  # merkezin yönü (birim)
T2 = []
for rs, capa, hizlar in ((r1, capa1, (4, 6)), (r2, capa2, (8, 10, 12))):
    for f in hizlar:
        g = [x for x in rs if x["blok"] == "T2" and x["etiket"].startswith(f"{f} Hz")]
        ok = [x for x in g if saglam(x)]
        o = ort(ok, bA)
        dz = o["z"] - capa["z"]
        art = [float(x["artik_orani"]) for x in ok]
        T2.append(dict(f=f, n=len(g), n_kayip=len(g) - len(ok), n_uyari=sum(1 for x in g if x["saglik"]),
                       dz_um=k(dz), dz_buyukluk_um=round(abs(dz), 1),
                       dz_radyal_um=round(float((dz * u_rad.conjugate()).real), 1),
                       dz_tegetsel_um=round(float((dz * u_rad.conjugate()).imag), 1),
                       sd_um=[round(a, 1) for a in o["z_sd"]],
                       psi_mrad=round(o["psi"], 2), dpsi_mrad=round(o["psi"] - capa["psi"], 2),
                       C2_mT=round(o["C2"], 4), artik_min=round(min(art), 4), artik_max=round(max(art), 4),
                       hiz_hz=round(float(np.mean([float(x["hiz_hz"]) for x in ok])), 3)))
S["T2"] = T2
S["merkez_8Hz_buyukluk_um"] = round(abs(capa2["z"]), 1)

# ψ'nin hızla değişimi: çapaya göre (8 Hz'de 0) doğru uydurma
f_ = np.array([t["f"] for t in T2], float)
dpsi = np.array([t["dpsi_mrad"] for t in T2])
egim, kesisim = np.polyfit(f_, dpsi, 1)
S["psi_egim_mrad_Hz"] = round(float(egim), 3)
S["psi_dogru_kesisim_mrad"] = round(float(kesisim), 2)
S["psi_dogru_artik_mrad"] = round(float(np.std(dpsi - np.polyval([egim, kesisim], f_))), 2)
# Gecikme olsaydı: ψ kayması = 2π f τ  ->  τ = eğim / 2π
S["egime_karsilik_gecikme_ms"] = round(float(egim) / (2 * math.pi), 3)
# Yönle işaret değiştiren sabit açı a, 8 Hz'de gecikmeye katılınca artık ψ(f) = a (1 - f/8): eğim = -a/8
S["sabit_aci_a_mrad"] = round(float(-egim * 8), 1)
S["sabit_aci_a_derece"] = round(math.degrees(-egim * 8e-3), 2)
S["sabit_aci_a_enkoder_sayimi"] = round(abs(egim * 8e-3) / (2 * math.pi / 3600), 1)
# Bu açı dönmesinin merkeze etkisi: |z| × Δψ (teğet yönde)
S["aci_kaynakli_tegetsel_8_12Hz_um"] = round(abs(capa2["z"]) * abs(egim) * 4e-3, 1)

# 11 Aralık ±8 Hz: ψ ve merkez
for e in ("+8", "-8"):
    g = [x for x in r11 if x["blok"] == "T3" and x["etiket"].startswith(e)]
    S[f"aralik11_{e}Hz_psi_mrad"] = round(float(np.mean([float(x["psi_mrad"]) for x in g])), 2)
S["aralik11_yon_psi_farki_mrad"] = round(S["aralik11_+8Hz_psi_mrad"] - S["aralik11_-8Hz_psi_mrad"], 2)

# --- T1: bobin A ve B ---
t1 = [x for x in r1 if x["blok"] == "T1"]


def t1g(et):
    g = [x for x in t1 if x["etiket"].startswith(et + " ")]
    ok = [x for x in g if saglam(x) and not x["saglik"]]
    return ort(ok, bA if " A" in " " + et.split()[1][:1] else bB), len(g)


G = {et: t1g(et)[0] for et in ("I0 A1", "I0 B", "I0 A2", "I0+H A1", "I0+H B", "I0+H A2")}
zA0 = (G["I0 A1"]["z"] + G["I0 A2"]["z"]) / 2
zAH = (G["I0+H A1"]["z"] + G["I0+H A2"]["z"]) / 2
dA, dB = zAH - G["I0 A1"]["z"] * 0 - zA0, G["I0+H B"]["z"] - G["I0 B"]["z"]
don = dA / dB
zB_A = G["I0 B"]["z"] * don / abs(don)
S["T1"] = dict(
    n={et: g["n"] for et, g in G.items()},
    zA_um=k(zA0), zB_ham_um=k(G["I0 B"]["z"]), zB_A_cercevesinde_um=k(zB_A),
    fark_um=k(zB_A - zA0), fark_buyukluk_um=round(abs(zB_A - zA0), 1),
    fark_radyal_um=round(float(((zB_A - zA0) * (zA0 / abs(zA0)).conjugate()).real), 1),
    olcek_B_A=round(abs(G["I0 B"]["z"]) / abs(zA0), 4),
    H_tepkisi_A_um=round(abs(dA), 1), H_tepkisi_B_um=round(abs(dB), 1),
    H_tepki_orani_B_A=round(abs(dB) / abs(dA), 4),
    cerceve_donmesi_derece=round(math.degrees(np.angle(don)), 2),
    psi_A_mrad=round((G["I0 A1"]["psi"] + G["I0 A2"]["psi"]) / 2, 2), psi_B_mrad=round(G["I0 B"]["psi"], 2),
    psi_B_eksi_A_mrad=round(G["I0 B"]["psi"] - (G["I0 A1"]["psi"] + G["I0 A2"]["psi"]) / 2, 2),
    C2_B_A=round(G["I0 B"]["C2"] / G["I0 A1"]["C2"], 4),
    A_kaymasi_A1_A2_um=round(abs(G["I0 A2"]["z"] - G["I0 A1"]["z"]), 1),
    sem_um=round(max(g["z_sem"] for g in G.values()), 1),
)
S["H_adimi_yuzde"] = 0.5

# --- skew: dört modda ±%2 ---
sk = [x for x in r2 if x["blok"] == "skew"]
ref = ort([x for x in t2_2[-8:] if saglam(x)], bA)
MOD = {}
for m in "HVQM":
    d = {}
    for e in ("+2%", "-2%"):
        g = [x for x in sk if x["etiket"].startswith(f"{m} {e}") and saglam(x)]
        o = ort(g, bA)
        d[e] = dict(n=o["n"], dpsi_mrad=round(o["psi"] - ref["psi"], 3), psi_sd=round(o["psi_sd"], 3),
                    dz_um=k(o["z"] - ref["z"]), dz_buyukluk_um=round(abs(o["z"] - ref["z"]), 1),
                    dC2_yuzde=round((o["C2"] / ref["C2"] - 1) * 100, 3), _z=o["z"])
    yarim = (d["+2%"]["_z"] - d["-2%"]["_z"]) / 2
    MOD[m] = dict(arti=d["+2%"], eksi=d["-2%"],
                  tepki_um_yuzde=round(abs(yarim) / 2, 1),
                  tepki_yonu_derece=round(math.degrees(np.angle(yarim)), 1),
                  dpsi_yuzde_basina_mrad=round((d["+2%"]["dpsi_mrad"] - d["-2%"]["dpsi_mrad"]) / 4, 3),
                  dC2_yuzde_basina=round((d["+2%"]["dC2_yuzde"] - d["-2%"]["dC2_yuzde"]) / 4, 3))
    for e in ("arti", "eksi"):
        MOD[m][e].pop("_z")
S["modlar"] = MOD
S["HV_aci_farki_derece"] = round((MOD["V"]["tepki_yonu_derece"] - MOD["H"]["tepki_yonu_derece"]) % 360, 1)
S["V_H_oran"] = round(MOD["V"]["tepki_um_yuzde"] / MOD["H"]["tepki_um_yuzde"], 3)
S["skew_ref_psi_sd_mrad"] = round(ref["psi_sd"], 3)
I0 = np.array([9.780912477337889, 9.61849827116793, 9.28116571475548, 9.443579920925439])
S["I0_A"] = [round(float(a), 3) for a in I0]

# --- USB: dakikalık hata sayısı ve olaylar ---
hata = Counter()
for satir in open(BURASI / "usb_cekirdek_gunlugu.txt", encoding="utf-8"):
    if "error -71" in satir:
        m_ = re.search(r"T?(\d\d:\d\d):\d\d", satir)
        hata[m_.group(1)] += 1
S["usb_hata_dakika"] = dict(sorted(hata.items()))
S["usb_hata_toplam"] = sum(hata.values())

# --- Yüksek mertebeli bileşenler: |C_n| / |C2| × 10^4 (birim), r_ref = 25 mm ---
# Bobin A n = 4'e kör (duyarlılık ∝ sin(n·45°) = 0): C4 ölçülmez (NaN).
bAn = {n: np.mean([C(x, n) for x in r2 if x["blok"] == "kapanis" and x["kanal"].startswith("Düz bobin A")
                   and not x["saglik"]]) for n in (1, 2, 3, 5, 6)}
bBn = {n: np.mean([C(x, n) for x in r2 if x["blok"] == "kapanis" and x["kanal"].startswith("Düz bobin B")
                   and not x["saglik"]]) for n in (1, 2, 3, 5, 6)}


def birim(g, b):
    c2 = np.array([C(x, 2) - b[2] for x in g])
    d = {}
    for n in (1, 3, 5, 6):
        v = np.abs(np.array([C(x, n) - b[n] for x in g])) / np.abs(c2) * 1e4
        d[n] = [round(float(v.mean()), 1), round(float(v.std()), 1)]
    vort = {n: np.mean([C(x, n) - b[n] for x in g]) / np.mean(c2) * 1e4 for n in (1, 3, 5, 6)}
    return d, vort


CK = {}
VORT = {}
for rs, f in ((r1, 4), (r1, 6), (r2, 8), (r2, 10), (r2, 12)):
    g = [x for x in rs if x["blok"] == "T2" and x["etiket"].startswith(f"{f} Hz") and saglam(x)]
    CK[f"A {f} Hz"], VORT[f] = birim(g, bAn)
CK["B 8 Hz (T1)"], _ = birim([x for x in t1 if x["etiket"].startswith("I0 B ") and saglam(x)], bBn)
CK["A 8 Hz (T1)"], _ = birim([x for x in t1 if x["etiket"].startswith("I0 A") and saglam(x)], bAn)
S["cok_kutup_birim"] = CK
S["arka_plan_A_Cn_uT"] = {n: round(abs(v) * 1e6, 3) for n, v in bAn.items()}
S["dC1_dC3_12Hz_birim"] = [round(float(abs(VORT[12][1] - VORT[8][1])), 1), round(float(abs(VORT[12][3] - VORT[8][3])), 1)]

# --- Mekanik: gerçek ölçülerle kaba hesap (47 mm dış çap, 2 mm et varsayımı) ---
dd, di = 47e-3, 43e-3
I_ = math.pi / 64 * (dd ** 4 - di ** 4)
J_ = 2 * I_
A_ = math.pi / 4 * (dd ** 2 - di ** 2)
rhoA = 1550 * A_
S["saft"] = dict(I_m4=I_, J_m4=J_, kutle_kg_m=round(rhoA, 3), kutle_2m_kg=round(2 * rhoA, 2),
                 burulma_tork_Nm=[round(6.1e-3 * G * J_ / 1.0, 1) for G in (5e9, 30e9)],
                 burulma_0p2Nm_mrad=round(0.2 / (5e9 * J_) * 1e3, 2),
                 f1_Hz=[round(math.pi / (2 * 2.0 ** 2) * math.sqrt(E * I_ / rhoA), 1) for E in (20e9, 50e9)])
m_eff = 0.49 * 2 * rhoA
S["saft"]["f1_1kg_bobin_Hz"] = [round(f * math.sqrt(m_eff / (m_eff + 1.0)), 1) for f in S["saft"]["f1_Hz"]]
S["kayis_boslugu_mm"] = round(abs(S["sabit_aci_a_mrad"]) * 1e-3 * 55, 2)  # büyük kasnak yarıçapı ~55 mm
S["kasnak_orani"] = round(11 / 5, 2)

(BURASI / "sonuclar.json").write_text(json.dumps(S, ensure_ascii=False, indent=1), encoding="utf-8")

# --- Şekil 1: hız taraması ---
plt.rcParams.update({"font.size": 9})
fig, ax = plt.subplots(1, 3, figsize=(10, 3.1))
f_ = [t["f"] for t in T2]
ax[0].plot(f_, [t["dz_radyal_um"] for t in T2], "o-", label="radyal")
ax[0].plot(f_, [t["dz_tegetsel_um"] for t in T2], "s-", label="teğetsel")
ax[0].axhline(0, color="0.6", lw=0.6)
ax[0].set(xlabel="hız (Hz)", ylabel="merkez farkı, 8 Hz'e göre (µm)", title="Merkez")
ax[0].legend(frameon=False)
ax[1].plot(f_, [t["dpsi_mrad"] for t in T2], "o", color="C2")
ff = np.linspace(3.5, 12.5, 10)
ax[1].plot(ff, np.polyval([egim, kesisim], ff), "--", color="C2", lw=0.8)
ax[1].set(xlabel="hız (Hz)", ylabel="ψ farkı, 8 Hz'e göre (mrad)", title="Kuadrupol açısı ψ")
ax[1].axhline(0, color="0.6", lw=0.6)
ax[2].vlines(f_, [t["artik_min"] for t in T2], [t["artik_max"] for t in T2], color="C3", lw=3)
ax[2].axhline(0.02, color="0.4", ls=":", lw=0.8)
ax[2].text(3.6, 0.0205, "sağlık eşiği", fontsize=7, color="0.3")
ax[2].set(xlabel="hız (Hz)", ylabel="uydurma artığı (en az – en çok)", title="Uydurma artığı")
for a in ax:
    a.set_xticks([4, 6, 8, 10, 12])
fig.tight_layout()
fig.savefig(BURASI / "sekil1_hiz.pdf")

# --- Şekil 2: mod desenleri ---
fig, ax = plt.subplots(1, 4, figsize=(10, 2.8))
konum = {1: (1, 1), 2: (-1, 1), 3: (-1, -1), 4: (1, -1)}
desen = {"Q": (1, 1, 1, 1), "H": (1, -1, -1, 1), "V": (1, 1, -1, -1), "M": (1, -1, 1, -1)}
ad = {"Q": "Q: gradyen", "H": "H: yatay kaydırma", "V": "V: düşey kaydırma", "M": "M: etkisiz yön"}
for a, m in zip(ax, "QHVM"):
    a.add_patch(plt.Circle((0, 0), 0.35, fill=False, ls="--", color="0.5"))
    a.text(0, 0, "bobin\n(ölçer)", ha="center", va="center", fontsize=6.5, color="0.4")
    for i, (x, y) in konum.items():
        s = desen[m][i - 1]
        a.add_patch(plt.Circle((x, y), 0.42, color="C3" if s > 0 else "C0", alpha=0.8))
        a.text(x, y, f"{i}\n{'+' if s > 0 else '−'}", ha="center", va="center", color="white", fontsize=9,
               fontweight="bold")
    a.set_xlim(-1.7, 1.7)
    a.set_ylim(-1.7, 1.7)
    a.set_aspect("equal")
    a.axis("off")
    a.set_title(ad[m], fontsize=9)
fig.tight_layout()
fig.savefig(BURASI / "sekil2_modlar.pdf")

# --- Şekil 3: USB hata zaman çizelgesi ---
fig, ax = plt.subplots(figsize=(10, 2.6))
dk = [f"{h:02d}:{m:02d}" for h in (9, 10, 11) for m in range(60)]
dk = [d for d in dk if "09:50" <= d <= "11:46"]
x = np.arange(len(dk))
y = [hata.get(d, 0) for d in dk]
ax.bar(x, [max(v, 0.5) if v else 0 for v in y], color="C3", width=0.9)
ax.set_yscale("symlog", linthresh=1)
ax.set_ylabel("USB hatası / dakika")
olay = {"09:57": "ısınma (8 Hz)", "10:42": "T1", "10:51": "T2: 8→4 Hz", "10:54": "4→6", "10:57": "6→8",
        "10:58": "kopma", "11:01": "akım açık,\nmotor duruk", "11:16": "2. çalıştırma", "11:28": "8→10 Hz",
        "11:31": "10→12", "11:33": "12→8", "11:36": "skew", "11:43": "kapanış"}
for d, t in olay.items():
    if d in dk:
        i = dk.index(d)
        ax.axvline(i, color="0.6", lw=0.5)
        ax.text(i + 0.3, 600, t, fontsize=6.3, rotation=90, va="top")
ax.set_xticks(x[::10])
ax.set_xticklabels(dk[::10])
ax.set_ylim(0, 1000)
fig.tight_layout()
fig.savefig(BURASI / "sekil3_usb.pdf")

print(json.dumps({a: b for a, b in S.items() if a not in ("usb_hata_dakika",)}, ensure_ascii=False, indent=1))
