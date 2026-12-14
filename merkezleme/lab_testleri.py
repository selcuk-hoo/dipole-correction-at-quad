"""Dönen bobin sistematiklerini ayıran lab testleri (yalnız ölçüm; mekanik iş yok).

    python3 -m merkezleme.lab_testleri                      # bütün bloklar
    python3 -m merkezleme.lab_testleri --bloklar T3,T6 --isinma-dk 0

Bloklar (raporlar/sistematik_hatalar_2026-11-26, Kısım III; planlar/LAB_TESTLERI_PROMPT.md):
  hazirlik  motor 8 Hz, akımsız arka plan (bobin A ve B, 3'er)
  isinma    I0'da, akımlar açıldıktan --isinma-dk dakika geçene kadar sürekli ölçüm (bobin A)
  T3        I0'da "gecikme ölç" ×3; sonra +8/−8 Hz dönüşümlü 3 çevrim × 2 ölçüm (ısınma
            kayması iki yöne eşit dağılsın: 11.12 kısa denemesinde ilk dakikalarda ~18 µm)
  T6        I0'da art arda 30 ölçüm (tekrarlanabilirlik, Allan)
  T1        I0'da A×10, B×10, A×10; I0 + %0.5 H'de A×6, B×6, A×6 (enkoder hatası)
  T2        I0'da 4, 6, 8, 10, 12 Hz (--t2-hizlar), her hızda 8 ölçüm (bobin A), sonra 8 Hz
  skew      H, V, Q, M modlarında ±%2: kuadrupol açısı akımla değişiyor mu
  kapanis   akımsız arka plan (A ve B, 3'er; son gecikmeyle), motor durur

Ölçümler ölçüm penceresinin "tek ölçüm"üyle alınır (merkezleme'ye yazma kapalı);
pencere her ölçümün ham verisini oturum klasörüne kendisi kaydeder. Bu betik
ham harmonikleri (arka plan çıkarılmadan) `kayitlar/lab_testleri_<zaman>/olcumler.csv`'ye
yazar; analiz ayrı yapılır. Hata, SIGTERM ya da zaman aşımında akımlar rampa ile
sıfırlanır, çıkışlar kapanır, motor durur.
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
KANAL_A = "Düz bobin A (AIN2-AIN3)"
KANAL_B = "Düz bobin B (AIN6-AIN7)"
TUM_BLOKLAR = ("hazirlik", "isinma", "T3", "T6", "T1", "T2", "skew", "kapanis")


def _son_merkezlenmis_akimlar() -> tuple[str, np.ndarray]:
    for d in sorted((KOK / "calistirmalar").iterdir(), reverse=True):
        try:
            I = np.asarray(json.loads((d / "durum.json").read_text(encoding="utf-8"))["mevcut_akimlar_A"], float)
        except (OSError, KeyError, ValueError):
            continue
        if np.all(I > 1.0):
            return d.name, I
    raise SystemExit("Akımı sıfırdan farklı bir çalıştırma bulunamadı; --akimlar verin.")


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--bloklar", default=",".join(TUM_BLOKLAR))
    a.add_argument("--akimlar", help="I1,I2,I3,I4 (A); yoksa son merkezlenmiş çalıştırmanın akımları")
    a.add_argument("--isinma-dk", type=float, default=60.0, help="akımlar açıldıktan sonra T3'e kadar")
    a.add_argument("--gecikme-ms", type=float, default=None,
                   help="bu çalışma için ADC-enkoder gecikmesi (yaml'a yazılmaz); 11.12 ölçümü 0.396")
    a.add_argument("--t2-hizlar", default="4,6,8,10,12,8", help="T2 hızları (Hz), virgülle")
    a.add_argument("--zaman-asimi-dk", type=float, default=240.0)
    a.add_argument("--kisa", action="store_true",
                   help="deneme: her blok 1-2 ölçüm, ısınma yok, T2 iki hız, skew yalnız H (~10-15 dk)")
    g = a.parse_args(argv)
    if g.kisa:
        g.isinma_dk = 0.0

    def say(n: int) -> int:
        return min(n, 2) if g.kisa else n
    bloklar = [b.strip() for b in g.bloklar.split(",") if b.strip()]
    for b in bloklar:
        if b not in TUM_BLOKLAR:
            raise SystemExit(f"bilinmeyen blok: {b}")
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
    from .birlesik import telegram_bildir
    from .guc_kaynagi import KomutGunlugu
    from .modlar import ModBazi
    from .yapilandirma import yapilandirma_yukle

    klasor = KOK / "kayitlar" / f"lab_testleri_{datetime.now():%Y-%m-%d_%H%M%S}{'_kisa' if g.kisa else ''}"
    klasor.mkdir(parents=True)
    csv_yolu = klasor / "olcumler.csv"

    def yaz(m: str) -> None:
        satir = f"{datetime.now():%H:%M:%S}  {m}"
        print(satir, flush=True)
        with (klasor / "gunluk.txt").open("a", encoding="utf-8") as f:
            f.write(satir + "\n")

    kfg = yapilandirma_yukle(KOK / "yapilandirma.yaml")
    mb = ModBazi(kfg.modlar, kfg.miknatis)
    max_A = kfg.guvenlik.bobin_basi_max_akim_A
    yaz(f"Lab testleri: bloklar {bloklar}, I0 = {np.round(I0, 4).tolist()} A ({kaynak_adi}), klasör {klasor}")

    p = parametreleri_yukle(None)
    uygulama = QApplication(sys.argv[:1])
    bobin = MerkezlemePenceresi(p, MgfConnection(p.ip, p.port), DataEngine())
    bobin.show()
    d = bobin.dongu
    # Pencere "merkezleme'ye yaz" kapalıyken kendi sürekli ölçümlerini de alır ve
    # aynı tick'te son_sonuc'un üzerine yazabilir: sonuçlar türüne göre yakalanır.
    yakalanan: dict[str, tuple] = {}
    _asil_olc = d._olc

    def _olc_sarmal(tur, ilk_yon=None):
        sonuc = _asil_olc(tur, ilk_yon)
        yakalanan[tur] = (sonuc, list(d.saglik))
        return sonuc

    d._olc = _olc_sarmal
    iptal = {"neden": None}
    signal.signal(signal.SIGTERM, lambda *_: iptal.update(neden="SIGTERM"))
    t_bas = time.monotonic()
    yokla = {"son": time.monotonic()}
    KAYNAK_YOKLAMA_S = 60.0

    def kontrol() -> None:
        # Güç kaynaklarını dakikada bir yokla: 11.12'de USB hub'ı 16:18'de
        # sıfırlandı ve bu ancak 17:20'deki ilk komutta fark edildi. Kopma
        # sürücüde yeniden bağlanmayla onarılır; akım ayardan saparsa durulur.
        if grup is not None and time.monotonic() - yokla["son"] > KAYNAK_YOKLAMA_S:
            yokla["son"] = time.monotonic()
            olculen = grup.akimlari_oku()
            if np.any(np.abs(olculen - akim_simdi["I"]) > 3 * kfg.guc_kaynaklari.akim_tolerans_A):
                raise RuntimeError(f"akımlar ayardan sapmış: ölçülen {np.round(olculen, 4).tolist()}, "
                                   f"ayar {np.round(akim_simdi['I'], 4).tolist()}")
        if iptal["neden"]:
            raise RuntimeError(f"iptal: {iptal['neden']}")
        if time.monotonic() - t_bas > g.zaman_asimi_dk * 60:
            raise RuntimeError("zaman aşımı")
        if d.durum is Durum.HATA:
            raise RuntimeError(f"ölçüm penceresi hata durumunda: {getattr(d, 'hata_metni', '')}")

    def bekle(sure_s: float) -> None:
        bitis = time.monotonic() + sure_s
        while time.monotonic() < bitis:
            kontrol()
            qt_bekle(min(0.5, max(0.01, bitis - time.monotonic())))

    def bekle_kosul(kosul, en_fazla_s: float, ne: str) -> None:
        bitis = time.monotonic() + en_fazla_s
        while time.monotonic() < bitis:
            kontrol()
            if kosul():
                return
            qt_bekle(0.2)
        raise RuntimeError(f"{ne}: {en_fazla_s:.0f} s içinde olmadı (durum: {d.durum.value})")

    def hazir() -> bool:
        return d.durum is Durum.DONUYOR

    def hiz(f_hz: float, yon: int = 1) -> None:
        if d.yon != yon:
            d._yonu_cevir()
        d.hiz_ayarla(f_hz)
        bekle_kosul(hazir, 120, f"hız {yon * f_hz:+g} Hz")
        yaz(f"Hız oturdu: {d.engine.motor_speed:+.3f} Hz")

    alanlar = ["zaman", "t_s", "blok", "etiket", "kanal", "hedef_hz", "hiz_hz", "gecikme_ms",
               "I1_A", "I2_A", "I3_A", "I4_A", "x_um", "y_um", "psi_mrad", "artik_orani", "saat_sicramasi",
               "saat_basamagi", "aci_yontemi", "saglik", *(f"{ad}{n}_T" for n in range(1, 7) for ad in ("b", "a"))]
    with csv_yolu.open("w", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=alanlar).writeheader()
    sayac = {"olcum": 0, "red": 0}
    akim_simdi = {"I": np.zeros(4)}

    def olc(blok: str, etiket: str, kanal: str = KANAL_A) -> dict | None:
        if d.kanal != kanal:
            if not d.kanal_sec(kanal):
                raise RuntimeError(f"kanal seçilemedi: {kanal}")
            # tek_olcum() başlangıcı "şimdi"ye çeker ve kanal_sec'in geçiş
            # atlamasını ezer: ADC'nin kanal geçişindeki örnekler karışmasın
            bekle(1.0)
        bekle_kosul(hazir, 120, "ölçüme hazır")
        yakalanan.pop("tek", None)
        d.tek_olcum()
        bekle_kosul(lambda: d._tek_istek is None, d.p.pencere_s * 3 + 30, f"ölçüm ({etiket})")
        sayac["olcum"] += 1
        s, saglik = yakalanan.pop("tek", (None, []))
        if s is None:
            sayac["red"] += 1
            yaz(f"{blok} {etiket}: ölçüm hesaplanamadı (günlüğe bakın)")
            return None
        c = list(s.harmonikler) + [complex("nan")] * 6
        z = s.merkez_m * 1e6
        satir = {
            "zaman": datetime.now().isoformat(timespec="seconds"), "t_s": round(time.monotonic() - t_bas, 1),
            "blok": blok, "etiket": etiket, "kanal": kanal, "hedef_hz": d.yon * d.hedef_hiz_hz,
            "hiz_hz": round(s.hiz_hz, 4), "gecikme_ms": round(d.gecikme_s * 1e3, 5),
            **{f"I{j + 1}_A": round(float(v), 5) for j, v in enumerate(akim_simdi["I"])},
            "x_um": round(z.real, 3), "y_um": round(z.imag, 3),
            "psi_mrad": round(0.5 * math.atan2(c[1].imag, c[1].real) * 1e3, 4),
            "artik_orani": f"{s.artik_orani:.3e}", "saat_sicramasi": f"{s.saat_sicramasi:.3f}",
            "saat_basamagi": f"{s.saat_basamagi:.3f}",
            "aci_yontemi": s.aci_yontemi, "saglik": "; ".join(saglik),
            **{f"{ad}{n}_T": f"{(c[n - 1].real if ad == 'b' else c[n - 1].imag):.6e}"
               for n in range(1, 7) for ad in ("b", "a")},
        }
        if saglik:
            sayac["red"] += 1
        with csv_yolu.open("a", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=alanlar).writerow(satir)
        yaz(f"{blok} {etiket} [{kanal[:11]}]: ({satir['x_um']:+.1f}, {satir['y_um']:+.1f}) µm, "
            f"ψ = {satir['psi_mrad']:+.2f} mrad, basamak {satir['saat_basamagi']}"
            + (f"  SAĞLIK: {satir['saglik']}" if saglik else ""))
        return satir

    grup = None
    kaynaklar_kayit: list = []
    ozet: dict = {"I0_A": I0.tolist(), "I0_kaynagi": kaynak_adi, "bloklar": bloklar, "klasor": str(klasor)}

    def akim(I: np.ndarray) -> None:
        I = np.asarray(I, dtype=float)
        if np.any(I > max_A) or np.any(I < 0):
            raise RuntimeError(f"akım sınır dışı: {I}")
        grup.rampala(I)
        akim_simdi["I"] = I.copy()
        bekle(2.0)

    try:
        bobin.baglan()
        bekle_kosul(lambda: d.durum is not Durum.BAGLI_DEGIL, 20, "Pico'ya bağlanma")
        d.otomatik_yaz_ayarla(False)
        if g.gecikme_ms is not None:
            d.gecikme_s = g.gecikme_ms * 1e-3
            d.gecikme_kaynagi = "lab_testleri --gecikme-ms"
        d.kanal_sec(KANAL_A)
        d.hiz_ayarla(8.0)
        d.baslat()
        bekle_kosul(hazir, 120, "motor 8 Hz")
        ozet["pencere_oturum_klasoru"] = str(d.oturum.klasor())
        ozet["gecikme_ms_baslangic"] = d.gecikme_s * 1e3
        yaz(f"Dönen bobin hazır: {d.engine.motor_speed:+.3f} Hz; pencere kayıtları {d.oturum.klasor()}")
        grup = _kaynak_grubu_kur(kfg, canli=True, gunluk=KomutGunlugu(), bekle=qt_bekle)
        kaynaklar_kayit = list(grup.kaynaklar)
        grup.baslat()
        telegram_bildir("Lab testleri başladı", f"bloklar: {', '.join(bloklar)}")
        t_akim = None

        def akim_ac() -> None:
            nonlocal t_akim
            if t_akim is None:
                akim(I0)
                t_akim = time.monotonic()
                yaz("Akımlar I0'da.")

        for blok in bloklar:
            yaz(f"=== {blok} ===")
            if blok == "hazirlik":
                akim(np.zeros(4))
                for k in (KANAL_A, KANAL_B):
                    for i in range(say(3)):
                        olc(blok, f"arka plan {i + 1}", k)
            elif blok == "T3":
                akim_ac()
                hiz(8.0)
                gecikmeler = []
                for i in range(1 if g.kisa else 3):
                    yakalanan.pop("gecikme", None)
                    d.gecikme_olc()
                    bekle_kosul(lambda: not d.gecikme_olculuyor and d._tek_istek is None, 180, "gecikme ölçümü")
                    s = yakalanan.pop("gecikme", (None, []))[0]
                    gecikmeler.append({"gecikme_ms": d.gecikme_s * 1e3,
                                       "olculen_ms": s.gecikme_s * 1e3 if s is not None else None,
                                       "sigma_us": s.gecikme_belirsizligi_s * 1e6 if s is not None else None})
                    yaz(f"T3 gecikme {i + 1}: {gecikmeler[-1]}")
                    hiz(8.0, 1)
                ozet["T3_gecikmeler"] = gecikmeler
                for cevrim in range(1 if g.kisa else 3):
                    for yon in (1, -1):
                        hiz(8.0, yon)
                        bekle(10)
                        for i in range(say(2)):
                            olc(blok, f"{yon * 8:+d} Hz c{cevrim + 1} {i + 1}")
                hiz(8.0, 1)
            elif blok == "isinma":
                akim_ac()
                hiz(8.0, 1)
                i = 0
                while time.monotonic() - t_akim < g.isinma_dk * 60:
                    i += 1
                    olc(blok, f"{(time.monotonic() - t_akim) / 60:.1f} dk")
            elif blok == "T6":
                akim_ac()
                hiz(8.0, 1)
                for i in range(say(30)):
                    olc(blok, f"{i + 1}")
            elif blok == "T1":
                akim_ac()
                hiz(8.0, 1)
                adim = mb.akimlar(mb.bagil_sapma(I0) + 0.005 * mb.mod_vektoru("H"))
                for ad, I in (("I0", I0), ("I0+H", adim)):
                    akim(I)
                    sayi = say(10 if ad == "I0" else 6)
                    for kanal, harf in ((KANAL_A, "A1"), (KANAL_B, "B"), (KANAL_A, "A2")):
                        for i in range(sayi):
                            olc(blok, f"{ad} {harf} {i + 1}", kanal)
                akim(I0)
                d.kanal_sec(KANAL_A)
            elif blok == "T2":
                akim_ac()
                for f in ((6.0, 10.0) if g.kisa else tuple(float(x) for x in g.t2_hizlar.split(","))):
                    hiz(f, 1)
                    bekle(10 if g.kisa else 60)
                    for i in range(say(8)):
                        olc(blok, f"{f:g} Hz {i + 1}")
                hiz(8.0, 1)
            elif blok == "skew":
                akim_ac()
                hiz(8.0, 1)
                x0 = mb.bagil_sapma(I0)
                for mod in (("H",) if g.kisa else ("H", "V", "Q", "M")):
                    for e in (0.02, -0.02):
                        I = mb.akimlar(x0 + e * mb.mod_vektoru(mod))
                        if np.any(I > max_A) or np.any(np.abs(mb.bagil_sapma(I)) > kfg.guvenlik.nominale_gore_max_asimetri):
                            yaz(f"skew {mod} {e:+.0%}: sınır dışı, atlandı ({np.round(I, 3).tolist()})")
                            continue
                        akim(I)
                        for i in range(say(3)):
                            olc(blok, f"{mod} {e:+.0%} {i + 1}")
                    akim(I0)
                    for i in range(say(2)):
                        olc(blok, f"{mod} I0 {i + 1}")
            elif blok == "kapanis":
                akim(np.zeros(4))
                hiz(8.0, 1)
                for k in (KANAL_A, KANAL_B):
                    for i in range(say(3)):
                        olc(blok, f"arka plan {i + 1}", k)
                d.kanal_sec(KANAL_A)
            telegram_bildir(f"Lab testleri: {blok} bitti",
                            f"{sayac['olcum']} ölçüm, {sayac['red']} sağlık uyarısı/ret; "
                            f"{(time.monotonic() - t_bas) / 60:.0f} dk")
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
            d.guvenli_durdur(qt_bekle)
            bobin.close()
        except Exception as hata:  # noqa: BLE001
            yaz(f"Bobin kapanışında hata: {hata!r}")
        ozet["kaynak_yeniden_baglanma"] = [getattr(k, "yeniden_baglanma_sayisi", 0) for k in kaynaklar_kayit]
        ozet.update(olcum_sayisi=sayac["olcum"], saglik_uyarisi_ya_da_ret=sayac["red"],
                    gecikme_ms_son=d.gecikme_s * 1e3, sure_dk=round((time.monotonic() - t_bas) / 60, 1))
        (klasor / "ozet.json").write_text(json.dumps(ozet, ensure_ascii=False, indent=2), encoding="utf-8")
        yaz("Özet: " + json.dumps({k: v for k, v in ozet.items() if k != "T3_gecikmeler"}, ensure_ascii=False))
        telegram_bildir("Lab testleri bitti" if "hata" not in ozet else "Lab testleri HATA ile durdu",
                        ozet.get("hata", f"{sayac['olcum']} ölçüm, {ozet['sure_dk']} dk"))
        uygulama.quit()
    return 0 if "hata" not in ozet else 1


if __name__ == "__main__":
    raise SystemExit(main())
