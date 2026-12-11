"""Çevirme (flip) yöntemiyle quad'ın manyetik ekseninin tabanına göre dönüklüğü.

    python3 -m merkezleme.cevirme_testi                       # ölçüm (donanımı sürer)
    python3 -m merkezleme.cevirme_testi --analiz KLASOR \\
        --seviye A=0.12,B=-0.31 --egim Ae=0.50                # yalnız analiz

Fikir (Walckiers 2011, §8.3.1): dönen bobine ve miline dokunmadan quad
düşey eksen etrafında 180° çevrilip aynı desteğe oturtulur. Kuadrupol açısı
ψ = ½·arg C₂ (bobin çerçevesinde):

    A (ilk duruş):  ψ_A = β + i·(τ + γ)
    B (çevrilmiş):  ψ_B = β + i·(τ − γ) (+ 90°)  (çevirme C₂'yi ∓C₂* yapar; 90°
                                                 alan konvansiyonuna bağlı)

β: enkoderin keyfi sıfırı, τ: desteğin enine eğikliği, γ: manyetik eksenin
quad'ın oturduğu ayaklara göre dönüklüğü, i = ±1: gövde eğikliğinin ψ'ye
işareti (yazılım konvansiyonlarına güvenmemek için ölçülür, aşağıda).
Yarı fark γ'yı verir; β ve τ düşer, yerçekimi referansı gerekmez. Açılar
90° periyotla karşılaştırılır (γ birkaç mrad; olası 90° işaret kayması düşer).

Yerçekimine bağlamak için bir su terazisi yeter: aynı yüzeyde (terazi
laboratuvarda hep aynı yönde) A'da L_A, B'de L_B okunursa τ = (L_A+L_B)/2,
yüzeyin ayaklara göre eğikliği ε = (L_A−L_B)/2. "Bilinen eğim" durumu (Ae: bir
yana şim) i'yi ve ölçeği verir: Δψ / ΔL ≈ ±1 olmalı.

Sıra varsayılanı A,B,A,B,A,Ae: A ve B'nin tekrarı aradaki sürüklenmeyi (ısınma)
doğrusal ayırmak ve yeniden oturtmanın tekrarlanabilirliğini görmek için; Ae,
quad'ı kaldırmadan yalnız şim eklenerek hemen önceki A ile karşılaştırılır.

Durum değişiminde betik akımları rampa ile sıfırlar, çıkışları kapatır, motoru
durdurur, Telegram'dan haber verir ve `KLASOR/devam` dosyası oluşana kadar
bekler (`touch KLASOR/devam`). Enkoder sıfırı ve faz ofseti tek süreç içinde
sabit kalır: stator'un gücü kesilmemeli, büyük arayüzde "pulse clear"e
basılmamalı, bobin desteği ve mili ellenmemeli.

Çıktı: `kayitlar/cevirme_<zaman>/olcumler.csv`, `gunluk.txt`, `ozet.json`.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import signal
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

import numpy as np

KOK = Path(__file__).resolve().parents[1]
HOST = KOK / "donen_bobin" / "host"

YARIM_PI = math.pi / 2


# ---------------------------------------------------------------------------
# Hesap (donanımsız; testleri tests/test_cevirme_testi.py)
# ---------------------------------------------------------------------------
def merkezdeki_c2(bilesenler: dict[int, complex], z_m: complex, r_ref_m: float, isaret: int = 1) -> complex:
    """C₂'yi manyetik merkeze taşır (feed-down). Seri B = Σ C_n (s·z/r)^(n−1),
    s = feed_down_isareti (merkez z_c = −s·r·C₁/C₂ ile aynı konvansiyon):
    C₂(z0) = Σ_{n≥2} (n−1)·C_n·(s·z0/r)^(n−2).
    Çevirmeden sonra quad mm'ler kadar kaymış olabilir; C₃'ün C₂'ye sızması
    açıyı kaydırmasın diye açı merkezde okunur."""
    u = isaret * z_m / r_ref_m
    return sum((n - 1) * c * u ** (n - 2) for n, c in bilesenler.items() if n >= 2)


def _sar(x: float | np.ndarray, periyot: float = math.pi):
    """(−periyot/2, periyot/2] aralığına sarar."""
    return (np.asarray(x) + periyot / 2) % periyot - periyot / 2


def yonelim(etiket: str) -> int:
    """'A...' -> +1, 'B...' -> −1."""
    if etiket[:1] == "A":
        return 1
    if etiket[:1] == "B":
        return -1
    raise ValueError(f"etiket A ya da B ile başlamalı: {etiket!r}")


def analiz(
    satirlar: list[dict],
    seviye_mrad: dict[str, float] | None = None,
    egim_mrad: dict[str, float] | None = None,
) -> dict:
    """Ölçüm satırlarından γ ve (verildiyse) terazi okumalarıyla yerçekimine
    göre manyetik roll.

    satır alanları: durum (int, sıra numarası), etiket ("A", "B", "Ae"...),
    t_s, psi_rad (merkezde, ½·arg C₂).
    `seviye_mrad`: {"A": L_A, "B": L_B} — aynı yüzeyde, terazi hep aynı yönde.
    `egim_mrad`: {"Ae": ΔL} — bilinen eğim durumunda terazideki DEĞİŞİM (o
    durumun eğimsiz hâline göre).
    """
    seviye_mrad = seviye_mrad or {}
    egim_mrad = egim_mrad or {}
    durumlar: dict[int, dict] = {}
    for s in satirlar:
        d = durumlar.setdefault(int(s["durum"]), {"etiket": s["etiket"], "t": [], "psi": []})
        d["t"].append(float(s["t_s"]))
        d["psi"].append(float(s["psi_rad"]))
    if not durumlar:
        raise ValueError("ölçüm yok")
    sira = sorted(durumlar)
    ilk_a = next((k for k in sira if durumlar[k]["etiket"] == "A"), None)
    if ilk_a is None:
        raise ValueError("eğimsiz bir A durumu yok")
    # Referans: ilk A'nın ortalama açısı. Bütün açılar 90° periyotla
    # karşılaştırılır (4ψ ile ortalama): çevirmenin konvansiyona bağlı 90°'si düşer.
    ref = float(np.angle(np.mean(np.exp(4j * np.asarray(durumlar[ilk_a]["psi"]))))) / 4

    ozet_durumlar = []
    for k in sira:
        d = durumlar[k]
        s = yonelim(d["etiket"])
        y = _sar(np.asarray(d["psi"]) - ref, YARIM_PI)
        n = len(y)
        ozet_durumlar.append({
            "durum": k, "etiket": d["etiket"], "yon": s, "n": n,
            "t_s": float(np.mean(d["t"])),
            "y_mrad": float(np.mean(y)) * 1e3,
            "std_mrad": float(np.std(y, ddof=1)) * 1e3 if n > 1 else math.nan,
            "sem_mrad": float(np.std(y, ddof=1) / math.sqrt(n)) * 1e3 if n > 1 else math.nan,
        })

    duz = [d for d in ozet_durumlar if len(d["etiket"]) == 1]
    yonler = {d["yon"] for d in duz}
    if yonler != {1, -1}:
        raise ValueError("γ için hem A hem B durumu gerekir")
    t0 = duz[0]["t_s"]
    y = np.array([d["y_mrad"] for d in duz])
    sem = np.array([d["sem_mrad"] for d in duz])
    sutunlar = [np.ones(len(duz)), np.array([d["yon"] for d in duz], float)]
    adlar = ["c", "gamma"]
    if len(duz) >= 4:  # sürüklenme ancak en az 4 durumla (A,B,A,B) ayrılır
        sutunlar.insert(1, np.array([(d["t_s"] - t0) / 3600 for d in duz]))
        adlar.insert(1, "surukleme_mrad_saat")
    X = np.column_stack(sutunlar)
    katsayi, *_ = np.linalg.lstsq(X, y, rcond=None)
    artik = y - X @ katsayi
    dof = len(y) - len(katsayi)
    # Belirsizlik: ölçüm gürültüsünden (sem) ve, serbestlik varsa, durum
    # ortalamalarının artığından (yeniden oturtma); büyük olanı.
    XtX_inv = np.linalg.pinv(X.T @ X)
    sem_d = np.where(np.isfinite(sem), sem, 0.0)
    kov_sem = XtX_inv @ X.T @ np.diag(sem_d**2) @ X @ XtX_inv
    sigma_artik = float(np.sqrt(np.sum(artik**2) / dof)) if dof > 0 else math.nan
    kov_artik = XtX_inv * sigma_artik**2 if dof > 0 else np.full_like(XtX_inv, math.nan)
    i_g = adlar.index("gamma")
    sonuc: dict = {
        "durumlar": ozet_durumlar,
        "model": dict(zip(adlar, map(float, katsayi))),
        "durum_artiklari_mrad": [float(a) for a in artik],
        "serbestlik": dof,
        "gamma_ham_mrad": float(katsayi[i_g]),
        "gamma_sigma_gurultu_mrad": float(math.sqrt(kov_sem[i_g, i_g])),
        "gamma_sigma_artik_mrad": float(math.sqrt(kov_artik[i_g, i_g])) if dof > 0 else math.nan,
        "uyarilar": [],
    }
    if dof <= 0:
        sonuc["uyarilar"].append("Serbestlik yok: yeniden oturtmanın tekrarlanabilirliği bilinmiyor (A,B,A,B önerilir).")

    # Bilinen eğim: işaret ve ölçek
    def ongoru(d: dict) -> float:
        m = sonuc["model"]
        return m["c"] + m.get("surukleme_mrad_saat", 0.0) * (d["t_s"] - t0) / 3600 + d["yon"] * m["gamma"]

    oranlar = []
    for j, d in enumerate(ozet_durumlar):
        if len(d["etiket"]) > 1:
            # Hemen önceki aynı yönelimli eğimsiz durumla (yalnız şim eklendi,
            # yeniden oturtma yok); aradaki sürüklenme çıkarılır. Yoksa modelden.
            onceki = [x for x in ozet_durumlar[:j] if x["etiket"] == d["etiket"][0]]
            if onceki:
                o = onceki[-1]
                dpsi = (d["y_mrad"] - o["y_mrad"]
                        - sonuc["model"].get("surukleme_mrad_saat", 0.0) * (d["t_s"] - o["t_s"]) / 3600)
            else:
                dpsi = d["y_mrad"] - ongoru(d)
            d["delta_psi_mrad"] = dpsi
            if d["etiket"] in egim_mrad and egim_mrad[d["etiket"]] != 0:
                oran = dpsi / egim_mrad[d["etiket"]]
                d["oran_dpsi_dL"] = oran
                oranlar.append(oran)
    isaret = None
    if oranlar:
        ort = float(np.mean(oranlar))
        sonuc["egim_orani"] = ort
        isaret = 1 if ort > 0 else -1
        if not 0.7 <= abs(ort) <= 1.3:
            sonuc["uyarilar"].append(
                f"Bilinen eğimde Δψ/ΔL = {ort:.2f}; ±1 olmalıydı (terazi okuması, şimin yeri ya da "
                "quad'ın desteğe oturuşu kontrol edilmeli)."
            )
    if isaret is not None:
        g = isaret * sonuc["gamma_ham_mrad"]
        sonuc["gamma_terazi_mrad"] = g
        if "A" in seviye_mrad and "B" in seviye_mrad:
            la, lb = seviye_mrad["A"], seviye_mrad["B"]
            tau, eps = (la + lb) / 2, (la - lb) / 2
            sonuc.update(
                destek_egimi_tau_mrad=tau,
                yuzey_ayak_farki_eps_mrad=eps,
                # A duruşunda manyetik eksenin yerçekimine göre roll'ü
                manyetik_roll_A_mrad=tau + g,
                # Manyetik eksen yatay olsun diye bu yüzeyde terazinin göstermesi gereken
                hedef_terazi_okumasi_mrad=eps - g,
            )
    else:
        sonuc["uyarilar"].append(
            "İşaret bilinmiyor: bilinen eğim (Ae) ve terazi değişimi (--egim) verilmedi; "
            "yalnızca |γ| anlamlı."
        )
    return sonuc


def analiz_ozeti(s: dict) -> str:
    satir = [f"γ (ham) = {s['gamma_ham_mrad']:+.3f} mrad  "
             f"(±{s['gamma_sigma_gurultu_mrad']:.3f} gürültü, ±{s['gamma_sigma_artik_mrad']:.3f} oturtma)"]
    for d in s["durumlar"]:
        satir.append(f"  {d['durum']}. {d['etiket']:<3} n={d['n']:>2}  y={d['y_mrad']:+8.3f} mrad  "
                     f"σ={d['std_mrad']:.3f}  sem={d['sem_mrad']:.3f}"
                     + (f"  Δψ={d['delta_psi_mrad']:+.3f}" if "delta_psi_mrad" in d else ""))
    if "surukleme_mrad_saat" in s["model"]:
        satir.append(f"sürüklenme {s['model']['surukleme_mrad_saat']:+.3f} mrad/saat; durum artıkları "
                     + ", ".join(f"{a:+.3f}" for a in s["durum_artiklari_mrad"]))
    if "egim_orani" in s:
        satir.append(f"bilinen eğim Δψ/ΔL = {s['egim_orani']:+.3f}")
    if "gamma_terazi_mrad" in s:
        satir.append(f"γ (terazi işaretiyle) = {s['gamma_terazi_mrad']:+.3f} mrad")
    if "manyetik_roll_A_mrad" in s:
        satir.append(f"A duruşunda manyetik roll (yerçekimine göre) = {s['manyetik_roll_A_mrad']:+.3f} mrad; "
                     f"yatay için o yüzeyde terazi {s['hedef_terazi_okumasi_mrad']:+.3f} mrad göstermeli")
    satir += [f"UYARI: {u}" for u in s["uyarilar"]]
    return "\n".join(satir)


def _sozluk_ayristir(metin: str | None) -> dict[str, float]:
    if not metin:
        return {}
    return {k.strip(): float(v) for k, v in (p.split("=") for p in metin.split(","))}


def csv_oku(yol: Path) -> list[dict]:
    with open(yol, encoding="utf-8") as f:
        return list(csv.DictReader(f))


# ---------------------------------------------------------------------------
# Donanım
# ---------------------------------------------------------------------------
def _son_merkezlenmis_akimlar() -> tuple[str, np.ndarray]:
    for d in sorted((KOK / "calistirmalar").iterdir(), reverse=True):
        try:
            I = np.asarray(json.loads((d / "durum.json").read_text(encoding="utf-8"))["mevcut_akimlar_A"], float)
        except (OSError, KeyError, ValueError):
            continue
        if np.all(I > 1.0):
            return d.name, I
    raise SystemExit("Akımı sıfırdan farklı bir çalıştırma bulunamadı; --akimlar verin.")


YONERGE = {
    "A": "Quad'ı İLK DURUŞUNA çevirin (düşey eksen etrafında 180°) ve aynı desteğe, aynı dayama noktalarına oturtun.",
    "B": "Quad'ı düşey eksen etrafında 180° ÇEVİRİN ve aynı desteğe, aynı dayama noktalarına oturtun.",
    "e": "Quad'ı kaldırmadan bir yanındaki ayak(lar)ın altına ince bir şim koyun (enine eğim ~1 mrad). "
         "Teraziyle eğimdeki DEĞİŞİMİ okuyup not edin.",
}


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--analiz", type=Path, help="yalnız analiz: ölçüm klasörü")
    a.add_argument("--seviye", help="terazi okumaları (mrad = mm/m), ör. A=0.12,B=-0.31")
    a.add_argument("--egim", help="bilinen eğimde terazideki değişim (mrad), ör. Ae=0.5")
    a.add_argument("--akimlar", help="I1,I2,I3,I4 (A); yoksa son merkezlenmiş çalıştırmanın akımları")
    a.add_argument("--sira", default="A,B,A,B,A,Ae", help="durumlar; A/B: yönelim, sonek: bilinen eğim")
    a.add_argument("--sayi", type=int, default=12, help="durum başına ölçüm")
    a.add_argument("--hiz", type=float, default=8.0)
    a.add_argument("--isinma-s", type=float, default=180.0, help="akım açıldıktan sonra ölçüme kadar")
    a.add_argument("--ilk-isinma-dk", type=float, default=0.0, help="ilk durumda ek ısınma")
    a.add_argument("--bekleme-dk", type=float, default=90.0, help="çevirme için en uzun bekleme")
    g = a.parse_args(argv)

    if g.analiz is not None:
        s = analiz(csv_oku(g.analiz / "olcumler.csv"), _sozluk_ayristir(g.seviye), _sozluk_ayristir(g.egim))
        (g.analiz / "analiz.json").write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
        print(analiz_ozeti(s))
        return 0

    sira = [x.strip() for x in g.sira.split(",") if x.strip()]
    for e in sira:
        yonelim(e)
    if g.akimlar:
        kaynak_adi, I0 = "--akimlar", np.array([float(x) for x in g.akimlar.split(",")])
    else:
        kaynak_adi, I0 = _son_merkezlenmis_akimlar()

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.chdir(KOK)
    sys.path.insert(0, str(HOST))
    from PySide6.QtWidgets import QApplication

    from mgf.connection import MgfConnection
    from mgf.data_engine import DataEngine
    from mgf.merkezleme_koprusu import parametreleri_yukle
    from mgf.merkezleme_penceresi import MerkezlemePenceresi
    from mgf.olcum_dongusu import Durum

    from .ana import _kaynak_grubu_kur
    from .arayuz import qt_bekle
    from .birlesik import bobin_durumu, telegram_bildir
    from .guc_kaynagi import KomutGunlugu
    from .harmonikler import HarmonikKonvansiyonu
    from .olcum_kaynagi import DosyaGirisi, OlcumIstegi
    from .yapilandirma import yapilandirma_yukle

    klasor = KOK / "kayitlar" / f"cevirme_{datetime.now():%Y-%m-%d_%H%M%S}"
    klasor.mkdir(parents=True)
    csv_yolu = klasor / "olcumler.csv"
    devam = klasor / "devam"

    def yaz(m: str) -> None:
        satir = f"{datetime.now():%H:%M:%S}  {m}"
        print(satir, flush=True)
        with (klasor / "gunluk.txt").open("a", encoding="utf-8") as f:
            f.write(satir + "\n")

    kfg = yapilandirma_yukle(KOK / "yapilandirma.yaml")
    konv = HarmonikKonvansiyonu(kfg.harmonikler)
    r_ref = kfg.harmonikler.r_ref_m
    yaz(f"Çevirme testi: sıra {sira}, I0 = {np.round(I0, 4).tolist()} A ({kaynak_adi}), klasör {klasor}")

    p = parametreleri_yukle(None)
    uygulama = QApplication(sys.argv[:1])
    bobin = MerkezlemePenceresi(p, MgfConnection(p.ip, p.port), DataEngine())
    bobin.show()
    iptal = {"neden": None}
    signal.signal(signal.SIGTERM, lambda *_: iptal.update(neden="SIGTERM"))

    def bekle(sure_s: float) -> None:
        bitis = time.monotonic() + sure_s
        while time.monotonic() < bitis:
            if iptal["neden"]:
                raise RuntimeError(f"iptal: {iptal['neden']}")
            qt_bekle(min(0.5, bitis - time.monotonic()))

    def bekle_kosul(kosul, en_fazla_s: float) -> bool:
        bitis = time.monotonic() + en_fazla_s
        while time.monotonic() < bitis:
            if iptal["neden"]:
                raise RuntimeError(f"iptal: {iptal['neden']}")
            if kosul():
                return True
            qt_bekle(0.2)
        return False

    def motoru_baslat() -> None:
        bobin.hiz.setValue(g.hiz)
        bobin._baslat()
        if not bekle_kosul(lambda: bobin_durumu(bobin.dongu)[0], 120):
            raise RuntimeError("dönen bobin hazır olmadı: " + bobin_durumu(bobin.dongu)[1])
        Path(kfg.dosya_girisi.kilit_dosyasi).unlink(missing_ok=True)
        yaz("Dönen bobin: " + bobin_durumu(bobin.dongu)[1])

    def motoru_durdur() -> None:
        if bobin.dongu.donuyor:
            bobin.dongu.durdur()
            bekle_kosul(lambda: not bobin.dongu.donuyor, 30)
            bekle(3)

    grup = None
    satirlar: list[dict] = []
    ozet: dict = {"I0_A": I0.tolist(), "I0_kaynagi": kaynak_adi, "sira": sira, "klasor": str(klasor)}
    alanlar = ["zaman", "t_s", "durum", "etiket", "olcum", "psi_rad", "psi_ham_rad", "x_um", "y_um", "C2_mT",
               *(f"{ad}{n}_T" for n in range(1, 7) for ad in ("b", "a")), "I1_A", "I2_A", "I3_A", "I4_A"]
    with csv_yolu.open("w", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=alanlar).writeheader()
    t_bas = time.monotonic()
    try:
        bobin.baglan()
        if not bekle_kosul(lambda: bobin.dongu.durum is not Durum.BAGLI_DEGIL, 20):
            raise RuntimeError("Pico'ya bağlanılamadı")
        motoru_baslat()
        kaynak = DosyaGirisi(kfg.dosya_girisi, konv, bekle=qt_bekle)
        sayac = {"n": 0}

        def olcum(tur: str, etiket: str, akimlar: np.ndarray):
            sayac["n"] += 1
            return kaynak.olcum_al(OlcumIstegi(tur=tur, etiket=etiket, akimlar_A=akimlar,
                                               adim_no=sayac["n"], toplam_adim=0))

        for k, etiket in enumerate(sira, start=1):
            if k > 1:
                onceki = sira[k - 2]
                yaz(f"Durum {k}/{len(sira)} ({etiket}) için durduruluyor: akımlar sıfıra, çıkışlar kapalı, motor duruyor.")
                grup.guvenli_kapat()
                grup = None
                motoru_durdur()
                yonerge = []
                if etiket[0] != onceki[0]:
                    yonerge.append(YONERGE[etiket[0]])
                if len(etiket) > 1 and len(onceki) == 1:
                    yonerge.append(YONERGE["e"])
                if len(onceki) > 1 and len(etiket) == 1:
                    yonerge.append("Şimi çıkarın.")
                yonerge.append("Dönen bobine, miline ve desteğine dokunmayın. Terazi okumasını (aynı yüzey, "
                               "terazi aynı yönde) not edin. Bitince: touch " + str(devam))
                metin = " ".join(yonerge)
                yaz("BEKLENİYOR: " + metin)
                telegram_bildir(f"Çevirme testi: durum {k}/{len(sira)} ({etiket})", metin)
                devam.unlink(missing_ok=True)
                if not bekle_kosul(devam.exists, g.bekleme_dk * 60):
                    raise RuntimeError(f"{g.bekleme_dk} dk içinde devam edilmedi")
                devam.unlink(missing_ok=True)
                yaz("Devam ediliyor.")
                motoru_baslat()
            grup = _kaynak_grubu_kur(kfg, canli=True, gunluk=KomutGunlugu(), bekle=qt_bekle)
            grup.baslat()
            arka = olcum("arka_plan", f"{etiket} arka plan", np.zeros(4))
            yaz(f"{etiket}: arka plan C1 = {arka.bilesen(1) * 1e6:.2f} µT")
            grup.rampala(I0)
            sure = g.isinma_s + (g.ilk_isinma_dk * 60 if k == 1 else 0.0)
            yaz(f"{etiket}: I0'da {sure:.0f} s bekleniyor.")
            bekle(sure)
            for i in range(1, g.sayi + 1):
                m = olcum("olcum", f"{etiket} {i}", I0)
                net = konv.arka_plan_cikar(m, arka)
                z = konv.merkez(net)
                c2m = merkezdeki_c2(net.bilesenler, z, r_ref, kfg.harmonikler.feed_down_isareti)
                akim = grup.akimlari_oku()
                satir = {
                    "zaman": datetime.now().isoformat(timespec="seconds"),
                    "t_s": round(time.monotonic() - t_bas, 1), "durum": k, "etiket": etiket, "olcum": i,
                    "psi_rad": 0.5 * math.atan2(c2m.imag, c2m.real),
                    "psi_ham_rad": 0.5 * math.atan2(net.bilesen(2).imag, net.bilesen(2).real),
                    "x_um": z.real * 1e6, "y_um": z.imag * 1e6, "C2_mT": abs(net.bilesen(2)) * 1e3,
                    **{f"{ad}{n}_T": (c.real if ad == "b" else c.imag)
                       for n in range(1, 7) for c in [net.bilesenler.get(n, complex("nan"))] for ad in ("b", "a")},
                    **{f"I{j + 1}_A": float(v) for j, v in enumerate(akim)},
                }
                satirlar.append(satir)
                with csv_yolu.open("a", newline="", encoding="utf-8") as f:
                    csv.DictWriter(f, fieldnames=alanlar).writerow(satir)
                yaz(f"{etiket} {i}/{g.sayi}: ψ = {math.degrees(satir['psi_rad']):+.4f}°, "
                    f"merkez ({satir['x_um']:+.1f}, {satir['y_um']:+.1f}) µm")
    except Exception as hata:  # noqa: BLE001
        ozet["hata"] = repr(hata)
        yaz("HATA: " + "".join(traceback.format_exception(hata)))
    finally:
        yaz("Kapanış: akımlar sıfırlanıyor, çıkışlar kapatılıyor, motor durduruluyor...")
        try:
            if grup is not None:
                grup.guvenli_kapat()
        except Exception as hata:  # noqa: BLE001
            yaz(f"Güç kaynağı kapanışında hata: {hata!r}")
            try:
                grup.acil_sifirla()
            except Exception:  # noqa: BLE001
                pass
        try:
            motoru_durdur()
            bobin.close()
        except Exception as hata:  # noqa: BLE001
            yaz(f"Bobin kapanışında hata: {hata!r}")
        try:
            s = analiz(satirlar)
            ozet["analiz"] = s
            yaz("Analiz (terazi okumaları olmadan):\n" + analiz_ozeti(s))
        except Exception as hata:  # noqa: BLE001
            yaz(f"Analiz yapılamadı: {hata}")
        (klasor / "ozet.json").write_text(json.dumps(ozet, ensure_ascii=False, indent=2), encoding="utf-8")
        g_ham = ozet.get("analiz", {}).get("gamma_ham_mrad")
        telegram_bildir("Çevirme testi bitti",
                        ozet.get("hata", "") or (f"γ ≈ {g_ham:+.3f} mrad (işaret terazi okumasıyla belirlenecek)"
                                                 if g_ham is not None else "analiz yok"))
        uygulama.quit()
    return 0 if "hata" not in ozet else 1


if __name__ == "__main__":
    raise SystemExit(main())
