"""Sayısal sınama: tur başına enkoder hatası (eps*sin θ) iki bobinin dijital bucking'iyle merkezde ne kadar sahte kayma bırakır?

Tek teğet bobin A (projedeki BobinGeometrisi) ve aynı geometrili bobin B (milde A'dan fi kadar dönük). Saf kuadrupol alan, gerçek açıda;
enkoder θ_ölç = θ + eps·sin θ. Harmonikler ölçülen açıya göre uydurulur. Bucking: c_n^bk = c_n^A + w·c_n^B, w = -(K2_A / K2_B) (ideal 1).
Merkez: z = -r_ref · C1 / C2 ; C1 bucked birleşimden (duyarlılık K1_A·(1 + w·e^{iφ}) ile), C2 tek bobin A'dan.
B'nin etkin alanı (1+delta) çarpanıyla bozulursa bastırma oranı ~1/delta olur. Yalnızca sentetik veri; donanıma dokunmaz.
"""
import math, sys
from pathlib import Path
import numpy as np
KOK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KOK / "donen_bobin/host"))
from mgf.merkezleme_koprusu import parametreleri_yukle  # noqa: E402

p = parametreleri_yukle(); b = p.bobin; rr = p.r_ref_m
sps, f, T = 7200.0, 8.0, 10.0
t = np.arange(int(T * sps)) / sps
th = 2 * np.pi * f * t
C2 = 2.5e-3
N, L = b.sarim_sayisi, b.uzunluk_m
K = lambda n: b.duyarlilik(n, rr)


def harmonik(aki, thm, nmax=6):
    cols = [np.ones_like(thm), np.linspace(-1, 1, len(thm)), np.linspace(-1, 1, len(thm)) ** 2]
    for n in range(1, nmax + 1):
        cols += [np.cos(n * thm), np.sin(n * thm)]
    c, *_ = np.linalg.lstsq(np.column_stack(cols), aki, rcond=None)
    return {n: complex(c[3 + 2 * (n - 1)], -c[4 + 2 * (n - 1)]) for n in range(1, nmax + 1)}   # aki = Re[c_n e^{i n θm}]


def sahte_merkez_um(eps_yaydk, fi_derece, delta, bucking):
    eps = math.radians(eps_yaydk / 60); fi = math.radians(fi_derece)
    thm = th + eps * np.sin(th)
    aki_a = N * L * np.real(C2 * K(2) * np.exp(2j * th))
    aki_b = (1 + delta) * N * L * np.real(C2 * K(2) * np.exp(2j * (th + fi)))
    ca, cb = harmonik(aki_a, thm), harmonik(aki_b, thm)
    c2 = ca[2] / (N * L * K(2))
    if not bucking:
        c1 = ca[1] / (N * L * K(1))
    else:
        w = -1.0 / np.exp(2j * fi)            # K2 toplamı sıfırlayan ideal ağırlık
        c1 = (ca[1] + w * cb[1]) / (N * L * K(1) * (1 + w * np.exp(1j * fi)))
    return abs(-rr * c1 / c2) * 1e6


if __name__ == "__main__":
    print("eps = 1 yay dakikası, saf kuadrupol, 8 Hz, 10 s; sahte merkez (µm)")
    print(f"tek bobin A (bucking yok): {sahte_merkez_um(1, 0, 0, False):.2f}")
    for fi in (90, 180):
        for d in (0.0, 0.001, 0.005, 0.01, 0.05):
            print(f"B, A'ya göre {fi:3d}°, B alan hatası {d*100:4.1f}% : bucked {sahte_merkez_um(1, fi, d, True):6.3f}  (iyileşme ×{sahte_merkez_um(1,0,0,False)/max(sahte_merkez_um(1, fi, d, True),1e-9):.0f})")
