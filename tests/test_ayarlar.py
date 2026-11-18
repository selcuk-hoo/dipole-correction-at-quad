"""Ayarlar sekmesi: YAML'a yorumları koruyarak yazma, oturum içi değişiklik, kilit, kalıcı yapma."""
from __future__ import annotations

import dataclasses
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QMessageBox, QSpinBox  # noqa: E402

from merkezleme.ayarlar import AyarlarSekmesi, yaml_degeri_yaz  # noqa: E402
from merkezleme.birlesik import MerkezlemeSekmesi  # noqa: E402
from merkezleme.olcum_kaynagi import SimulatorGirisi  # noqa: E402
from merkezleme.simulator import Simulator  # noqa: E402
from merkezleme.yapilandirma import yapilandirma_yukle  # noqa: E402

KOK = Path(__file__).resolve().parents[1]


def test_yaml_yorum_ve_bicim_korunur(tmp_path):
    f = tmp_path / "a.yaml"
    f.write_text("x:\n  pencere_s: 2.0               # her ölçümde veri\n  sayi: 5\n  tema: acik  # acik | koyu\n",
                 encoding="utf-8")
    yaml_degeri_yaz(f, "pencere_s", 10.0)
    yaml_degeri_yaz(f, "sayi", 8)
    yaml_degeri_yaz(f, "tema", "koyu")
    assert f.read_text(encoding="utf-8") == (
        "x:\n  pencere_s: 10.0               # her ölçümde veri\n  sayi: 8\n  tema: koyu  # acik | koyu\n")


def test_yaml_belirsiz_ya_da_yoksa_yazilmaz(tmp_path):
    f = tmp_path / "a.yaml"
    f.write_text("a:\n  n: 1\nb:\n  n: 2\n", encoding="utf-8")
    with pytest.raises(ValueError):
        yaml_degeri_yaz(f, "n", 3)   # iki satır
    with pytest.raises(ValueError):
        yaml_degeri_yaz(f, "yok", 3)  # hiç yok
    assert f.read_text(encoding="utf-8") == "a:\n  n: 1\nb:\n  n: 2\n"


@pytest.fixture
def ayarlar(qt_uygulama, kfg, tmp_path):
    yol = tmp_path / "yapilandirma.yaml"
    shutil.copy(KOK / "yapilandirma.yaml", yol)
    kfg = dataclasses.replace(
        yapilandirma_yukle(yol), genel=dataclasses.replace(kfg.genel, calistirma_kok_dizini=str(tmp_path)))
    sim = lambda k, c: SimulatorGirisi(Simulator(k.simulator, k.miknatis, k.harmonikler))  # noqa: E731
    sekme = MerkezlemeSekmesi(kfg, False, lambda: (True, "dönüyor"), olcum_kaynagi_uret=sim)
    sekme.otomatik_zamanlayici.stop()
    aralik = QSpinBox()
    aralik.setRange(1, 3600)
    aralik.setValue(30)
    izleme = SimpleNamespace(aralik=aralik, bekci_esigi_s=60.0)
    return AyarlarSekmesi(SimpleNamespace(), sekme, yol, izleme), sekme, yol, izleme


def _satir(a, ad):
    return next(s for s in a.satirlar if s.ad == ad)


def test_degisiklik_oturuma_uygulanir_dosyaya_degil(ayarlar):
    a, sekme, yol, izleme = ayarlar
    dosya_oncesi = yol.read_text(encoding="utf-8")
    s = _satir(a, "En fazla yineleme")
    s.widget.setValue(12)
    assert sekme.kfg.duzeltme.max_iterasyon == 12 and s.degisti_mi()
    a.yenile()
    assert "oturumda değişti" in s.durum.text() and a.kalici_dugmesi.isEnabled()
    assert yol.read_text(encoding="utf-8") == dosya_oncesi  # dosya değişmedi
    _satir(a, "Kalibrasyon adımı").widget.setValue(1.0)
    assert sekme.kfg.kalibrasyon.delta_bagil == pytest.approx(0.01)
    _satir(a, "Bekçi süresi").widget.setValue(90)
    assert izleme.bekci_esigi_s == 90.0
    _satir(a, "Kayıt aralığı").widget.setValue(45)
    assert izleme.aralik.value() == 45


def test_kalici_yap_yaml_gunceller_ve_yuklenebilir_kalir(ayarlar, monkeypatch):
    a, sekme, yol, _ = ayarlar
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *x, **k: QMessageBox.StandardButton.Yes))
    _satir(a, "En fazla yineleme").widget.setValue(11)
    _satir(a, "Kalibrasyon adımı").widget.setValue(1.5)
    _satir(a, "Bekçi süresi").widget.setValue(120)  # kalıcı yapılamaz (yalnız oturum)
    yazilan = a.kalici_yap()
    assert set(yazilan) == {"En fazla yineleme", "Kalibrasyon adımı"}
    yeni = yapilandirma_yukle(yol)
    assert yeni.duzeltme.max_iterasyon == 11 and yeni.kalibrasyon.delta_bagil == pytest.approx(0.015)
    metin = yol.read_text(encoding="utf-8")
    assert "# 18.11.2026: 5 -> 8" in metin  # satır yorumu korundu
    assert not _satir(a, "En fazla yineleme").degisti_mi()  # artık dosya değeri


def test_dosya_degerlerine_don_ve_kilit(ayarlar):
    a, sekme, yol, _ = ayarlar
    s = _satir(a, "Arka plan her … noktada")
    dosya = s.dosya_degeri
    s.widget.setValue(dosya + 4)
    assert sekme.kfg.kalibrasyon.arka_plan_her_n_noktada == dosya + 4
    a.dosya_degerlerine_don()
    assert sekme.kfg.kalibrasyon.arka_plan_her_n_noktada == dosya and not s.degisti_mi()
    # Merkezleme sürerken ölçüm ayarları kilitli
    assert s.widget.isEnabled() and not a.kilitli_mi()
    sekme.baslat()
    a.yenile()
    assert a.kilitli_mi() and not s.widget.isEnabled() and a.kilit_notu.isVisibleTo(a)
    sekme.kapat()
    a.yenile()
    assert not a.kilitli_mi() and s.widget.isEnabled()
