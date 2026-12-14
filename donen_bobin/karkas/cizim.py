"""Sargı yerleşimi çizimi (uçtan görünüş): sargi_yerlesimi.pdf / .png"""
import numpy as np, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
fig, ax = plt.subplots(figsize=(7, 7))
t = np.linspace(0, 2*np.pi, 400)
ax.plot(20*np.cos(t), 20*np.sin(t), ":", color="0.55", lw=0.8)
ax.plot(15.811*np.cos(t), 15.811*np.sin(t), ":", color="0.55", lw=0.8)
ax.axhline(0, color="0.8", lw=0.6); ax.axvline(0, color="0.8", lw=0.6)
ax.plot([14.142, 14.142], [-14.142, 14.142], color="0.6", lw=0.7, ls="-.")
def sargi(r, acik, merkez, renk, ad, yaz_r):
    a = np.radians([merkez-acik/2, merkez+acik/2])
    for x in a:
        ax.plot(r*np.cos(x), r*np.sin(x), "o", ms=10, color=renk, mec="k", zorder=5)
        ax.plot([0, yaz_r*np.cos(x)], [0, yaz_r*np.sin(x)], color=renk, lw=0.7, ls="--")
    tt = np.linspace(a[0], a[1], 100)
    ax.plot(yaz_r*np.cos(tt), yaz_r*np.sin(tt), color=renk, lw=1.5)
    m = np.radians(merkez)
    ax.text((yaz_r+3.5)*np.cos(m), (yaz_r+3.5)*np.sin(m), ad, color=renk, ha="center", va="center",
            fontsize=10, fontweight="bold")
sargi(20, 90, 0, "darkorange", "A\n90°", 25)
sargi(20, 103, 180, "crimson", "B\n103°", 25)
sargi(15.811, 53.13, 0, "royalblue", "C\n53.13°", 9)
for (x, y, s, c) in [(14.142, 14.142, "A1 (14.14, 14.14)", "darkorange"), (14.142, -14.142, "A2 (14.14, −14.14)", "darkorange"),
                     (14.142, 7.071, "C1 (14.14, 7.07)", "royalblue"), (14.142, -7.071, "C2 (14.14, −7.07)", "royalblue"),
                     (-12.450, 15.652, "B1 (−12.45, 15.65)", "crimson"), (-12.450, -15.652, "B2 (−12.45, −15.65)", "crimson")]:
    ax.annotate(s, (x, y), (x + (2 if x > 0 else -2), y + (1.6 if y > 0 else -2.4)), fontsize=7.5, color=c,
                ha="left" if x > 0 else "right")
ax.annotate("", xy=(33, 0), xytext=(21.5, 0), arrowprops=dict(arrowstyle="->"))
ax.text(33, 1.2, "x (0°)", fontsize=9)
ax.text(0.8, 31, "y", fontsize=9)
ax.text(0, -31, "Uçtan görünüş. Noktalar eksen boyunca uzanan tel demetleri (mm).\n"
        "A ve B: r = 20 mm; C: r = 15.81 mm. C'nin telleri A'nın tellerini birleştiren çizginin üstünde (x = 14.14).",
        ha="center", fontsize=8.5)
ax.set_xlim(-36, 38); ax.set_ylim(-35, 34); ax.set_aspect("equal"); ax.axis("off")
fig.tight_layout()
fig.savefig("sargi_yerlesimi.pdf"); fig.savefig("sargi_yerlesimi.png", dpi=130)
