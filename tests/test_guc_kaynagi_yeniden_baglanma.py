"""Güç kaynağı USB bağlantısı koparsa yeniden bağlanma (11 Aralık 2026 hub sıfırlanması)."""
from __future__ import annotations

import pytest

pyvisa = pytest.importorskip("pyvisa")

from merkezleme import guc_kaynagi as gk  # noqa: E402


class SahteCihaz:
    def __init__(self, dunya, no):
        self.d, self.no, self.timeout, self.acik = dunya, no, None, True

    def _kontrol(self):
        if self.no in self.d.olu:
            raise OSError(5, "Girdi/Çıktı hatası")

    def write(self, komut):
        self._kontrol()
        self.d.yazilan.append((self.no, komut))

    def query(self, komut):
        self._kontrol()
        if self.d.zaman_asimi:
            raise pyvisa.errors.VisaIOError(pyvisa.constants.StatusCode.error_timeout)
        self.d.yazilan.append((self.no, komut))
        return {"MEAS:CURR?": "9.78149", "SYST:ERR?": "0,\"No error\"", "*IDN?": "ITECH,IT-M3233,1,1"}[komut]

    def flush(self, *a):
        pass

    def close(self):
        self.acik = False


class SahteDunya:
    def __init__(self):
        self.acilan, self.olu, self.yazilan = [], set(), []
        self.zaman_asimi = False
        self.acilamaz = False

    def open_resource(self, adres):
        if self.acilamaz:
            raise OSError(2, "No such file or directory")
        c = SahteCihaz(self, len(self.acilan))
        self.acilan.append(c)
        return c


@pytest.fixture
def dunya(monkeypatch):
    d = SahteDunya()
    monkeypatch.setattr(pyvisa, "ResourceManager", lambda *a, **k: d)
    monkeypatch.setattr(gk, "YENIDEN_BAGLANMA_BEKLEMESI_S", 0.3)
    monkeypatch.setattr(gk, "GEC_YANIT_BEKLEMESI_S", 0.0, raising=False)
    return d


def test_yazarken_kopunca_yeniden_baglanir_ve_tekrarlar(dunya):
    k = gk.GucKaynagi("SAHTE::INSTR")
    dunya.olu.add(0)  # hub sıfırlandı: ilk bağlantı ölü
    k.akim_yaz(9.781)
    assert k.yeniden_baglanma_sayisi == 1 and len(dunya.acilan) == 2
    assert (1, "SYST:REM") in dunya.yazilan and (1, "CURR 9.7810") in dunya.yazilan
    assert not dunya.acilan[0].acik


def test_sorguda_kopunca_yeniden_baglanir(dunya):
    k = gk.GucKaynagi("SAHTE::INSTR")
    dunya.olu.add(0)
    assert k.akim_oku() == pytest.approx(9.78149)
    assert k.yeniden_baglanma_sayisi == 1


def test_zaman_asiminda_yeniden_baglanmaz(dunya):
    k = gk.GucKaynagi("SAHTE::INSTR")
    dunya.zaman_asimi = True
    with pytest.raises(gk.GucKaynagiHatasi, match="sorgu başarısız"):
        k.akim_oku()
    assert k.yeniden_baglanma_sayisi == 0 and len(dunya.acilan) == 1


def test_geri_gelmezse_acik_hata(dunya):
    k = gk.GucKaynagi("SAHTE::INSTR")
    dunya.olu.add(0)
    dunya.acilamaz = True
    with pytest.raises(gk.GucKaynagiHatasi, match="yeniden bağlanılamadı"):
        k.akim_yaz(1.0)


def test_baglanti_hatasi_ayrimi():
    import serial

    assert gk._baglanti_hatasi_mi(serial.SerialException("write failed: [Errno 5] Girdi/Çıktı hatası"))
    assert gk._baglanti_hatasi_mi(OSError(5, "x"))
    assert not gk._baglanti_hatasi_mi(pyvisa.errors.VisaIOError(pyvisa.constants.StatusCode.error_timeout))
    assert not gk._baglanti_hatasi_mi(ValueError("yanıt"))
    assert not gk._baglanti_hatasi_mi(TimeoutError("VI_ERROR_TMO"))
