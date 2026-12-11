"""11 Aralık 2026 lab ölçümlerinin ve yazılım doğrulamalarının analizi.

    ~/venvs/merkezleme/bin/python raporlar/lab_testleri_2026-12-11/analiz.py

Kaynaklar (git'te olmayan ham kayıtlar, bu bilgisayarda):
  kayitlar/lab_testleri_2026-12-11_153326_kisa   kısa deneme (her blok 1-2 ölçüm)
  kayitlar/lab_testleri_2026-12-11_160747        tam deneme: hazırlık, ısınma, T3, T6 (T1'de USB koptu)
  kayitlar/tani_testi_2026-11-18_153117.csv      18 Kasım, aynı akımlarla merkez
  kayitlar/**/ham_*.csv                          bütün ham ölçümler (Ö1 ölçüt karşılaştırması)
  calistirmalar/*/kalibrasyon.json               kayıtlı kalibrasyonlar (Ö4)
  usb_cekirdek_gunlugu.txt                       bu klasörde; journalctl -k, 15:00-18:00
Çıktılar bu klasöre: sonuclar.json, sekil1_isinma.pdf, sekil2_yon.pdf, sekil3_basamak.pdf
"""
from __future__ import annotations

import csv
import glob
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

BURASI = Path(__file__).resolve().parent
KOK = BURASI.parents[1]
sys.path.insert(0, str(KOK))
sys.path.insert(0, str(KOK / "donen_bobin/host"))
from mgf import merkezleme_koprusu as mk  # noqa: E402

R_REF = 0.025
KISA = KOK / "kayitlar/lab_testleri_2026-12-11_153326_kisa"
TAM = KOK / "kayitlar/lab_testleri_2026-12-11_160747"
S: dict = {}


def oku(klasor):
    return list(csv.DictReader(open(klasor / "olcumler.csv", encoding="utf-8")))


def C(s, n):
    return complex(float(s[f"b{n}_T"]), float(s[f"a{n}_T"]))


def arka_plan(satirlar, kanal="Düz bobin A", blok="hazirlik"):
    s = [x for x in satirlar if x["blok"] == blok and x["kanal"].startswith(kanal) and not x["saglik"]]
    return {n: np.mean([C(x, n) for x in s]) for n in (1, 2)}, s


def net(x, bg):
    c1, c2 = C(x, 1) - bg[1], C(x, 2) - bg[2]
    return -R_REF * c1 / c2 * 1e6, 0.5 * math.atan2(c2.imag, c2.real) * 1e3, abs(c2)


def yuvarla(v, k=2):
    return [round(float(a), k) for a in v] if np.ndim(v) else round(float(v), k)


# --- 1. Merkezin 18 Kasım'a göre konumu (kısa deneme + tam deneme) ---
tam = oku(TAM)
bgA, bgA_s = arka_plan(tam)
S["arka_plan_A_C1_uT"] = yuvarla([bgA[1].real * 1e6, bgA[1].imag * 1e6])
S["arka_plan_A_C1_sacilim_uT"] = yuvarla(np.std([C(x, 1) for x in bgA_s]) * 1e6)
ilk = [x for x in tam if x["blok"] == "isinma"][:30]
z_ilk = np.mean([net(x, bgA)[0] for x in ilk])
ham_ilk = np.mean([complex(float(x["x_um"]), float(x["y_um"])) for x in ilk])
S["merkez_ilk5dk_um"] = yuvarla([z_ilk.real, z_ilk.imag], 1)
S["merkez_ilk5dk_buyukluk_um"] = round(abs(z_ilk), 1)
S["merkez_ham_arka_plansiz_um"] = round(abs(ham_ilk), 1)
S["C2_mT"] = round(float(np.mean([net(x, bgA)[2] for x in ilk])) * 1e3, 4)
nov18 = [r for r in csv.DictReader(open(KOK / "kayitlar/tani_testi_2026-11-18_153117.csv")) if r["grup"] == "A"]
z18 = np.mean([complex(float(r["x_um"]), float(r["y_um"])) for r in nov18])
S["merkez_18kasim_um"] = yuvarla([z18.real, z18.imag], 1)
S["C2_18kasim_mT"] = round(float(np.mean([float(r["C2_mT"]) for r in nov18])), 4)
# Akımla gelen dipol: merkez sıfır olsaydı C1(net) = 0 olurdu; şimdiki C1(net) = -C2·z/r
S["akimla_gelen_dipol_uT"] = round(abs(z_ilk) * 1e-6 / R_REF * S["C2_mT"] * 1e3, 1)

# H adımına tepki (kısa deneme, skew bloğu): µm / %1
kisa = oku(KISA)
bgK = {n: np.mean([C(x, n) for x in kisa if x["blok"] == "kapanis" and x["kanal"].startswith("Düz bobin A")
                   and not x["saglik"]]) for n in (1, 2)}
grup = {e: [x for x in kisa if x["blok"] == "skew" and x["etiket"].startswith(e)] for e in ("H +2%", "H -2%", "H I0")}
zH = {e: np.mean([net(x, bgK)[0] for x in v]) for e, v in grup.items()}
psiH = {e: np.mean([net(x, bgK)[1] for x in v]) for e, v in grup.items()}
S["H_tepkisi_um_yuzde"] = round(abs(zH["H +2%"] - zH["H -2%"]) / 4, 0)
S["H_tepkisi_18kasim_um_yuzde"] = round(math.hypot(-2.85, -15.54) / 0.03, 0)  # tani_testi json, %0.03 adım
S["skew_H_pm2_psi_degisimi_mrad"] = yuvarla([psiH["H +2%"] - psiH["H I0"], psiH["H -2%"] - psiH["H I0"]], 3)

# Bobin B'nin A'ya göre konumu (kısa deneme, T1, sağlıklı ölçümler)
A = [x for x in kisa if x["blok"] == "T1" and x["etiket"].startswith("I0 A") and not x["saglik"]]
B = [x for x in kisa if x["blok"] == "T1" and x["etiket"].startswith("I0 B") and not x["saglik"]]
psiA, psiB = np.mean([float(x["psi_mrad"]) for x in A]), np.mean([float(x["psi_mrad"]) for x in B])
zA = np.mean([complex(float(x["x_um"]), float(x["y_um"])) for x in A])
zB = np.mean([complex(float(x["x_um"]), float(x["y_um"])) for x in B])
S["bobin_B_psi_farki_mrad"] = round(psiB - psiA, 1)
S["bobin_B_ham_merkez_acisi_farki_derece"] = round(math.degrees(np.angle(zB / zA)), 1)

# --- 2. Isınma ---
iz = [x for x in tam if x["blok"] == "isinma"]
t = np.array([float(x["t_s"]) for x in iz])
t = (t - t[0]) / 60
z = np.array([net(x, bgA)[0] for x in iz])
p = np.array([net(x, bgA)[1] for x in iz])
S["isinma_olcum_sayisi"] = len(iz)
S["isinma_saglik_uyarisi"] = sum(1 for x in iz if x["saglik"])
bas, son = (t < 5), (t > t[-1] - 5)
dz = z[son].mean() - z[bas].mean()
S["isinma_kayma_um"] = yuvarla([dz.real, dz.imag], 1)
S["isinma_kayma_buyukluk_um"] = round(abs(dz), 1)
S["isinma_sure_dk"] = round(float(t[-1]), 1)
pencere = [(a, a + 10) for a in range(0, 60, 10)]
S["isinma_10dk_kayma_um"] = [round(abs(z[(t >= b) & (t < b + 10)].mean() - z[(t >= a) & (t < a + 10)].mean()), 1)
                             for (a, _), (b, _) in zip(pencere[:-1], pencere[1:])]
S["isinma_psi_degisimi_mrad"] = round(float(p[son].mean() - p[bas].mean()), 3)
# üstel uydurma: |z - z_son| zayıf; x ve y'ye ayrı a + b·exp(-t/τ), τ ızgarada
def ustel(t, y):
    en = None
    for tau in np.arange(5, 300, 1.0):
        X = np.column_stack([np.ones_like(t), np.exp(-t / tau)])
        k, res, *_ = np.linalg.lstsq(X, y, rcond=None)
        r = float(np.sum((X @ k - y) ** 2))
        if en is None or r < en[0]:
            en = (r, tau, k)
    return en
ux, uy = ustel(t, z.real), ustel(t, z.imag)
S["isinma_tau_dk_x_y"] = [ux[1], uy[1]]
S["isinma_kalan_kayma_um_x_y"] = yuvarla([-ux[2][1] * math.exp(-t[-1] / ux[1]), -uy[2][1] * math.exp(-t[-1] / uy[1])], 1)

fig, ax = plt.subplots(2, 1, figsize=(7, 4.6), sharex=True)
for a, d, ad, u in ((ax[0], z.real, "x", ux), (ax[1], z.imag, "y", uy)):
    a.plot(t, d - d[bas].mean(), ".", ms=3, color="#3b6ea5")
    tt = np.linspace(0, t[-1], 200)
    a.plot(tt, u[2][0] + u[2][1] * np.exp(-tt / u[1]) - d[bas].mean(), "-", color="#c0392b", lw=1,
           label=f"üstel uydurma, τ = {u[1]:.0f} dk")
    a.set_ylabel(f"Δ{ad} (µm)")
    a.legend(fontsize=8, loc="best")
    a.grid(alpha=0.3)
ax[1].set_xlabel("akımlar açıldıktan sonra (dk)")
fig.tight_layout()
fig.savefig(BURASI / "sekil1_isinma.pdf")

# --- 3. T3: gecikme ve dönüş yönü ---
oz = json.load(open(TAM / "ozet.json", encoding="utf-8"))
S["T3_gecikmeler_ms"] = [round(g["gecikme_ms"], 4) for g in oz["T3_gecikmeler"]]
S["T3_gecikme_belirsizlikleri_us"] = [round(g["sigma_us"], 2) for g in oz["T3_gecikmeler"]]
S["kisa_deneme_gecikme_ms"] = 0.3962
t3 = [x for x in tam if x["blok"] == "T3" and not x["saglik"]]
ileri = np.array([net(x, bgA)[0] for x in t3 if x["etiket"].startswith("+8")])
geri = np.array([net(x, bgA)[0] for x in t3 if x["etiket"].startswith("-8")])
fark = geri.mean() - ileri.mean()
sem = math.hypot(np.std(ileri.real, ddof=1) / math.sqrt(len(ileri)), np.std(geri.real, ddof=1) / math.sqrt(len(geri)))
S["T3_ileri_n_geri_n"] = [len(ileri), len(geri)]
S["T3_yon_farki_um"] = yuvarla([fark.real, fark.imag], 1)
S["T3_yon_farki_buyukluk_um"] = round(abs(fark), 1)
S["T3_yon_farki_sem_um"] = round(sem, 1)
cevrim = []
for c in ("c1", "c2", "c3"):
    i = [net(x, bgA)[0] for x in t3 if x["etiket"].startswith("+8") and f" {c} " in x["etiket"]]
    g = [net(x, bgA)[0] for x in t3 if x["etiket"].startswith("-8") and f" {c} " in x["etiket"]]
    if i and g:
        cevrim.append(round(abs(np.mean(g) - np.mean(i)), 1))
S["T3_cevrim_farklari_um"] = cevrim

fig, ax = plt.subplots(figsize=(4.6, 4.0))
o = ileri.mean()
ax.plot((ileri - o).real, (ileri - o).imag, "o", color="#3b6ea5", label="+8 Hz")
ax.plot((geri - o).real, (geri - o).imag, "s", color="#c0392b", label="−8 Hz")
ax.set_xlabel("Δx (µm)")
ax.set_ylabel("Δy (µm)")
ax.set_aspect("equal")
ax.grid(alpha=0.3)
ax.legend(fontsize=8)
fig.tight_layout()
fig.savefig(BURASI / "sekil2_yon.pdf")

# --- 4. T6: tekrarlanabilirlik ---
t6 = [x for x in tam if x["blok"] == "T6" and not x["saglik"]]
z6 = np.array([net(x, bgA)[0] for x in t6])
p6 = np.array([net(x, bgA)[1] for x in t6])
S["T6_n"] = len(z6)
S["T6_saglik_uyarisi"] = sum(1 for x in tam if x["blok"] == "T6" and x["saglik"])
S["T6_sigma_um"] = yuvarla([np.std(z6.real, ddof=1), np.std(z6.imag, ddof=1)])
S["T6_sem_um"] = yuvarla([np.std(z6.real, ddof=1) / math.sqrt(len(z6)), np.std(z6.imag, ddof=1) / math.sqrt(len(z6))])
S["T6_sigma_psi_mrad"] = round(float(np.std(p6, ddof=1)), 3)


def allan(d, m):
    k = len(d) // m
    o = d[: k * m].reshape(k, m).mean(axis=1)
    return float(np.sqrt(0.5 * np.mean(np.diff(o) ** 2))) if k >= 3 else math.nan


S["T6_allan_um"] = {f"{10 * m} s": yuvarla([allan(z6.real, m), allan(z6.imag, m)]) for m in (1, 2, 3, 5)}

# --- 5. Ö1: basamak ölçütü, bütün ham kayıtlar ---
p_ = mk.parametreleri_yukle()
kayit = []
for f in sorted(glob.glob(str(KOK / "kayitlar/**/ham_*.csv"), recursive=True)):
    sps, sat = 7200.0, []
    for satir in open(f, encoding="utf-8"):
        if satir.startswith("#"):
            if "ornekleme_sps:" in satir:
                sps = float(satir.split(":")[1])
            continue
        sat.append(satir)
    try:
        v = np.loadtxt(sat[1:], delimiter=",", usecols=(1, 2))
        s = mk.olcum_hesapla(v[:, 0], v[:, 1], sps, p_.bobin, p_.r_ref_m)
    except Exception:  # noqa: BLE001
        continue
    if abs(s.hiz_hz) < 1:
        continue
    kayit.append((len(v) / sps, s.saat_sicramasi, s.saat_basamagi))
k = np.array(kayit)
saglikli = k[:, 2] < 0.5
S["O1_dosya"] = len(k)
S["O1_saglikli"] = int(saglikli.sum())
S["O1_basamak_saglikli_medyan_max"] = yuvarla([np.median(k[saglikli, 2]), k[saglikli, 2].max()])
S["O1_basamak_saglikli_max_10s"] = round(float(k[saglikli & (k[:, 0] > 9), 2].max()), 2)
S["O1_eski_saglikli_medyan"] = round(float(np.median(k[saglikli, 1])), 2)
S["O1_eski_saglikli_06_ustu"] = int(np.sum(k[saglikli, 1] > 0.6))
S["O1_kayipli_basamak_aralik"] = yuvarla([k[~saglikli, 2].min(), k[~saglikli, 2].max()])

fig, ax = plt.subplots(figsize=(7, 3.0))
kutu = np.linspace(0, 1.5, 61)
ax.hist(np.clip(k[:, 1], 0, 1.49), kutu, alpha=0.55, color="#7f8c8d", label="eski ölçüt (kayan medyan tepe-tepe)")
ax.hist(np.clip(k[:, 2], 0, 1.49), kutu, alpha=0.65, color="#3b6ea5", label="basamak ölçütü")
ax.axvline(0.5, color="#3b6ea5", ls="--", lw=1)
ax.axvline(0.9, color="#7f8c8d", ls="--", lw=1)
ax.set_yscale("log")
ax.set_xlabel("örnek (1.5 ve üstü son kutuda)")
ax.set_ylabel("ölçüm sayısı")
ax.legend(fontsize=8)
fig.tight_layout()
fig.savefig(BURASI / "sekil3_basamak.pdf")

# --- 6. Ö4: kayıtlı kalibrasyonlar ---
from merkezleme.kalibrasyon import kalibrasyonu_yeniden_denetle, kayitli_kalibrasyonu_yukle  # noqa: E402
from merkezleme.modlar import ModBazi  # noqa: E402
from merkezleme.yapilandirma import yapilandirma_yukle  # noqa: E402

kfg = yapilandirma_yukle(KOK / "yapilandirma.yaml")
mb = ModBazi(kfg.modlar, kfg.miknatis)
eski = yeni = 0
nedenler = Counter()
dosyalar = sorted(glob.glob(str(KOK / "calistirmalar/*/kalibrasyon.json")))[2:]  # ilk ikisi simülatör
for f in dosyalar:
    kal = kayitli_kalibrasyonu_yukle(f)
    n = kalibrasyonu_yeniden_denetle(kal, mb, kfg.kalibrasyon, kfg.duzeltme)
    eski += bool(kal.supheli_nedenleri)
    yeni += bool(n)
    nedenler.update(re.sub(r"\(.*", "", x).strip()[:40] for x in n)
S["O4_kalibrasyon"] = len(dosyalar)
S["O4_supheli_eski_yeni"] = [eski, yeni]
S["O4_kalan_nedenler"] = dict(nedenler)

# --- 7. USB hub hataları ---
satirlar = (BURASI / "usb_cekirdek_gunlugu.txt").read_text(encoding="utf-8").splitlines()
dakika = Counter(s.split()[2][:5] for s in satirlar if "clear tt" in s)
S["usb_hata_dakika"] = dict(sorted(dakika.items()))
S["usb_kopma_zamanlari"] = sorted({s.split()[2][:8] for s in satirlar if "USB disconnect" in s})

(BURASI / "sonuclar.json").write_text(json.dumps(S, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(S, ensure_ascii=False, indent=1))
