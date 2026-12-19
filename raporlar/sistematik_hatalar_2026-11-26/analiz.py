"""Sistematik hatalar raporu (26 Kasım 2026) için sayılar ve şekiller.

Depo kökünden çalıştırın:  python3 raporlar/sistematik_hatalar_2026-11-26/analiz.py
Çıktılar bu klasöre: sonuclar.json, sekil1_sicrama.pdf, sekil2_aci_dalgasi.pdf
Yalnızca kayıtlı ham veriyi okur; donanıma dokunmaz.
"""
import glob, json, math, sys
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

KOK = Path(__file__).resolve().parents[2]
BURASI = Path(__file__).resolve().parent
sys.path.insert(0, str(KOK / "donen_bobin/host"))
from mgf.merkezleme_koprusu import bozuk_acilari_ayikla, olcum_hesapla, parametreleri_yukle  # noqa: E402

SPS = 7200.0
W = 41    # mevcut ölçütün kayan medyan penceresi (merkezleme_koprusu._SICRAMA_PENCERESI)
B = 400   # basamak ölçütünde iki yandaki okuma sayısı
sonuc = {}


def aci_oku(f):
    s = [l for l in open(f) if not l.startswith("#")][1:]
    return np.array([float(l.split(",")[1]) for l in s])


def okuma_artigi(aci):
    """Okuma saati uydurmasının artığı (örnek): merkezleme_koprusu.aci_merdivenini_duzelt ile aynı."""
    aci, _ = bozuk_acilari_ayikla(aci)
    a = np.unwrap(np.radians(aci))
    taze = np.flatnonzero(np.diff(a) != 0) + 1
    d = np.diff(taze)
    adim = np.mean(d)
    adim = np.sum(d) / np.sum(np.maximum(1, np.rint(d / adim)))
    j = np.concatenate(([0], np.cumsum(np.maximum(1, np.rint(d / adim)))))
    k = np.polyfit(j, taze, 1)
    return taze - np.polyval(k, j), a, taze


def mevcut_olcut(r):
    return float(np.ptp(np.median(np.lib.stride_tricks.sliding_window_view(r, W), axis=1)))


def basamak_olcutu(r, b=B):
    """Her aday noktada, iki yanındaki b okumanın medyan farkı; en büyüğü. Kenarlarda b küçültülür."""
    en = 0.0
    for i in range(50, len(r) - 50, 25):
        bb = min(b, i, len(r) - i)
        en = max(en, abs(np.median(r[i:i + bb]) - np.median(r[i - bb:i])))
    return float(en)


# --- 1. Sıçrama ölçütleri, gerçek veri (18 Kasım iki oturum) ---
sicrama = {}
for oturum in ("2026-11-18_153724", "2026-11-18_163044"):
    satir = []
    for f in sorted(glob.glob(str(KOK / f"kayitlar/{oturum}/ham_*_merkezleme.csv"))):
        r, _, _ = okuma_artigi(aci_oku(f))
        satir.append((Path(f).name, mevcut_olcut(r), basamak_olcutu(r), basamak_olcutu(r, b=10**9)))
    sicrama[oturum] = satir
f_kayip = KOK / "kayitlar/2026-11-18_153724/ham_153724_hiz_oturdu.csv"   # içinde gerçek bir örnek kaybı var
r, _, _ = okuma_artigi(aci_oku(f_kayip))
kayip_ornegi = (mevcut_olcut(r), basamak_olcutu(r))
saglikli = [s for o in sicrama.values() for s in o if s[1] < 2]
sonuc["sicrama"] = {
    "saglikli_olcum_sayisi": len(saglikli),
    "mevcut_saglikli_aralik": [round(min(s[1] for s in saglikli), 2), round(max(s[1] for s in saglikli), 2)],
    "basamak_saglikli_aralik": [round(min(s[2] for s in saglikli), 2), round(max(s[2] for s in saglikli), 2)],
    "kayip_dosyasi_mevcut_basamak": [round(v, 2) for v in kayip_ornegi],
    "ilk_olcum_163044_mevcut_basamak": [round(sicrama["2026-11-18_163044"][0][1], 2), round(sicrama["2026-11-18_163044"][0][2], 2)],
    "mevcut_esigi_06_asan_1630": sum(1 for s in sicrama["2026-11-18_163044"] if s[1] > 0.6),
    "olcum_sayisi_1630": len(sicrama["2026-11-18_163044"]),
}
# kenardaki kaybın yeri (16:30 ilk ölçüm)
r, _, _ = okuma_artigi(aci_oku(KOK / "kayitlar/2026-11-18_163044/ham_163044_olcum001_merkezleme.csv"))
med = np.median(np.lib.stride_tricks.sliding_window_view(r, W), axis=1)
sonuc["sicrama"]["ilk_olcum_kayip_yeri_okuma"] = [int(np.argmax(np.abs(np.diff(med)))), len(r)]

# okuma zamanı saçılımı: artığın std'si, salt nicemleme ≈ 1/sqrt(12) = 0.29 örnek
std = []
for oturum in ("2026-11-18_153724", "2026-11-18_163044", "2026-11-12_150645", "2026-11-17_103703"):
    for f in sorted(glob.glob(str(KOK / f"kayitlar/{oturum}/ham_*.csv")))[1:6]:
        r, _, _ = okuma_artigi(aci_oku(f))
        if mevcut_olcut(r) < 2:
            std.append(float(np.std(r)))
s_ort = float(np.median(std))
sonuc["okuma_zamani"] = {
    "artik_std_ornek_medyan": round(s_ort, 3),
    "artik_std_aralik": [round(min(std), 3), round(max(std), 3)],
    "ek_titresim_us": round(math.sqrt(max(s_ort**2 - 1 / 12, 0)) / SPS * 1e6, 1),
}

# --- 2. Benzetim: titreşimin ölçütlere etkisi ---
rng = np.random.default_rng(2)


def benzet(n, jit_us, kayip=None):
    t = np.arange(n) * 7.2 * (1 + 30e-6) + rng.normal(0, jit_us * SPS * 1e-6, n)
    taze = np.ceil(t)
    if kayip is not None:
        taze[kayip:] -= 1
    j = np.arange(n)
    return taze - np.polyval(np.polyfit(j, taze, 1), j)


benz = {}
for jit in (0, 30, 45):
    for T in (2, 10):
        n = T * 1000
        sag = [mevcut_olcut(benzet(n, jit)) for _ in range(20)]
        benz[f"{jit}us_{T}s"] = round(float(np.median(sag)), 2)
sonuc["benzetim_mevcut_olcut_medyan"] = benz

# --- 3. Tur içi açı dalgası (enkoder açısının düzgün dönmeden sapması), faz kararlılığı ---
dalga = {}
for oturum in ("2026-11-12_150645", "2026-11-18_153724"):
    z1s, z2s = [], []
    for f in sorted(glob.glob(str(KOK / f"kayitlar/{oturum}/ham_*.csv")))[1:9]:
        _, a, taze = okuma_artigi(aci_oku(f))
        th, t = a[taze], taze / SPS
        A = np.column_stack([np.ones_like(t), t, t**2] + [g(m * th) for m in (1, 2) for g in (np.cos, np.sin)])
        c, *_ = np.linalg.lstsq(A, th, rcond=None)
        z1s.append(complex(c[3], c[4]))
        z2s.append(complex(c[5], c[6]))
    z1s, z2s = np.array(z1s), np.array(z2s)
    dalga[oturum] = {
        "bir_tur_yaydk": [round(float(np.degrees(abs(z)) * 60), 2) for z in z1s],
        "bir_tur_faz_derece": [int(round(float(np.degrees(np.angle(z))))) for z in z1s],
        "iki_tur_yaydk": [round(float(np.degrees(abs(z)) * 60), 2) for z in z2s],
        "iki_tur_faz_derece": [int(round(float(np.degrees(np.angle(z))))) for z in z2s],
    }
sonuc["aci_dalgasi"] = dalga

# --- 4. Enkoderin tur başına açı hatası -> sahte merkez (projenin olcum_hesapla'sı) ---
p = parametreleri_yukle()
b, rr = p.bobin, p.r_ref_m
t = np.arange(int(10 * SPS)) / SPS
th = 2 * np.pi * 8.0 * t
C2 = 2.5e-3
aki = b.sarim_sayisi * b.uzunluk_m * np.real(C2 * b.duyarlilik(2, rr) * np.exp(2j * th))
v = -np.gradient(aki, 1 / SPS)
enk = {}
for eps in (1, 5):
    s = olcum_hesapla(np.degrees(th + math.radians(eps / 60) * np.sin(th)) % 360, v, SPS, b, rr, aci_duzelt=False)
    enk[f"{eps}_yaydk_um"] = round(abs(-rr * s.c1 / s.c2) * 1e6, 2)
sonuc["enkoder_hatasi_sahte_merkez"] = enk
sonuc["enkoder_hatasi_analitik_um_per_yaydk"] = round(20e-3 / math.sqrt(2) * math.radians(1 / 60) * 1e6, 2)

(BURASI / "sonuclar.json").write_text(json.dumps(sonuc, indent=1, ensure_ascii=False))

# --- Şekiller ---
plt.rcParams.update({"font.size": 9})
fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.9))
for oturum, renk, ad in (("2026-11-18_153724", "#1f77b4", "15:37"), ("2026-11-18_163044", "#d62728", "16:30")):
    s = [x for x in sicrama[oturum] if x[1] < 2]
    ax[0].plot(range(len(s)), [x[1] for x in s], "o", ms=3.5, color=renk, label=f"{ad} oturumu")
    ax[1].plot(range(len(s)), [x[2] for x in s], "o", ms=3.5, color=renk, label=f"{ad} oturumu")
ax[0].axhline(0.6, ls="--", c="k", lw=0.8, label="eşik 0.6"); ax[0].axhline(0.9, ls=":", c="k", lw=0.8, label="eşik 0.9")
ax[0].set_ylim(0, 1.4); ax[1].set_ylim(0, 1.4)
ax[1].axhline(kayip_ornegi[1], ls="-", c="0.5", lw=0.8)
ax[1].text(0.3, kayip_ornegi[1] + 0.03, f"gerçek örnek kaybı ({kayip_ornegi[1]:.2f})", fontsize=7)
ax[0].set_title("mevcut ölçüt (kayan medyanın tepe-tepesi)", fontsize=8)
ax[1].set_title("basamak ölçütü (iki yanın medyan farkı)", fontsize=8)
for a in ax:
    a.set_xlabel("ölçüm sırası (10 s)"); a.set_ylabel("örnek")
ax[0].legend(fontsize=7, loc="upper right", ncol=2)
fig.tight_layout(); fig.savefig(BURASI / "sekil1_sicrama.pdf")

fig, ax = plt.subplots(1, 1, figsize=(3.6, 3.2), subplot_kw={"projection": "polar"})
for oturum, renk, ad in (("2026-11-12_150645", "#2ca02c", "12 Kasım"), ("2026-11-18_153724", "#1f77b4", "18 Kasım 15:37")):
    d = dalga[oturum]
    ax.plot(np.radians(d["bir_tur_faz_derece"]), d["bir_tur_yaydk"], "o", ms=4, color=renk, label=f"{ad}, 1/tur")
    ax.plot(np.radians(d["iki_tur_faz_derece"]), d["iki_tur_yaydk"], "^", ms=4, color=renk, mfc="none", label=f"{ad}, 2/tur")
ax.set_rmax(2.5); ax.set_rlabel_position(100)
ax.set_title("tur içi açı dalgası: genlik (yay dk) ve faz", fontsize=8)
ax.legend(fontsize=6, loc="lower left", bbox_to_anchor=(-0.25, -0.25))
fig.tight_layout(); fig.savefig(BURASI / "sekil2_aci_dalgasi.pdf")
print(json.dumps(sonuc, indent=1, ensure_ascii=False))
