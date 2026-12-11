"""Güç kaynağı kontrolü (ITECH IT-M3233, sabit akım kipi).

`eski-surumler/eski/guc_kaynagi_orijinal.py` dosyasındaki sınıf temel alınmıştır; kullanılan
SCPI komut kümesi AYNIDIR ve genişletilmemiştir:

    *CLS, *IDN?, SYST:REM, VOLT, CURR, SYST:ERR?, OUTP ON/OFF,
    MEAS:VOLT?, MEAS:CURR?

Eklenenler
-----------
* `olcumleri_oku()` float döndürür, ayrıştırma hatalarını yakalar.
* Her yazma işleminden sonra `SYST:ERR?` kontrol edilir; hata varsa işlem
  durdurulur ve kaydedilir.
* Sabit akım kipinde `VOLT` bir uyum (compliance) sınırdır; yapılandırmadan
  okunur ve akım ayarından ÖNCE yazılır.
* Akımlar asla tek adımda değiştirilmez: yazılımda rampa (A/s). Rampa sonunda
  `MEAS:CURR?` ile hedefe tolerans içinde oturduğu doğrulanır, ardından
  yapılandırılabilir bir bekleme uygulanır.
* Bobin endüktif olduğu için (~6.5 mH, 10 A) akım sıfır değilken `OUTP OFF`
  KULLANILMAZ; önce rampa ile sıfıra inilir.
* Dört kaynak `KaynakGrubu` ile birlikte yönetilir: eş zamanlı adımlarla
  rampalama, hepsini okuma, acil durumda hepsini rampa ile sıfırlama.
* Varsayılan kip KURU ÇALIŞMA: komutlar kaydedilir ama gönderilmez. Gerçek
  donanım için açık bir `--canli` bayrağı gerekir.
"""
from __future__ import annotations

import math
import re
import threading
import time
from pathlib import Path
from dataclasses import dataclass, field
from typing import Callable, Protocol

import numpy as np

from .yapilandirma import BOBIN_SAYISI, GucKaynaklariYapilandirmasi, GuvenlikYapilandirmasi


# `cikis_kapat` için varsayılan "akım sıfır sayılır" eşiği. Gerçekte
# `KaynakGrubu.guvenli_kapat`, yapılandırmadaki akim_tolerans_A değerini geçer;
# bu sabit yalnızca doğrudan çağrılar için bir taban sağlar.
SIFIR_AKIM_TOLERANSI_A = 0.02


def _sifir_akim_dogrula(adres: str, olculen_akim_A: float, tolerans_A: float) -> None:
    """Akım sıfır sayılacak kadar küçük mü? Değilse GuvenlikHatasi yükseltir."""
    if abs(olculen_akim_A) > tolerans_A:
        raise GuvenlikHatasi(
            f"{adres}: akım {olculen_akim_A:.3f} A iken OUTP OFF kullanılamaz "
            f"(eşik {tolerans_A:.3f} A); önce rampa ile sıfıra inilmelidir"
        )


class GucKaynagiHatasi(RuntimeError):
    """Güç kaynağı iletişimi ya da cihaz hatası."""


class GuvenlikHatasi(RuntimeError):
    """Güvenlik sınırı aşıldı; işlem uygulanmadı."""


@dataclass
class KomutKaydi:
    """Tek bir SCPI işlemi (kuru çalışmada da kaydedilir)."""

    zaman: float
    adres: str
    komut: str
    yanit: str | None = None
    gonderildi: bool = True

    def satir(self) -> str:
        yon = "->" if self.gonderildi else "(kuru)"
        yanit = f"  <= {self.yanit!r}" if self.yanit is not None else ""
        return f"{self.zaman:.3f}\t{self.adres}\t{yon} {self.komut}{yanit}"


@dataclass
class KomutGunlugu:
    """SCPI komut günlüğü. kayit.py bunu düz metin olarak diske yazar."""

    kayitlar: list[KomutKaydi] = field(default_factory=list)

    def ekle(self, kayit: KomutKaydi) -> None:
        self.kayitlar.append(kayit)

    def satirlar(self) -> list[str]:
        return [k.satir() for k in self.kayitlar]


class GucKaynagiArayuzu(Protocol):
    """Gerçek ve sahte kaynakların ortak arayüzü."""

    adres: str

    def baslat(self, uyum_gerilimi_V: float, akim_A: float = 0.0) -> str: ...
    def akim_yaz(self, akim_A: float) -> None: ...
    def olcumleri_oku(self) -> tuple[float, float]: ...
    def akim_oku(self) -> float: ...
    def cikis_ac(self) -> None: ...
    def cikis_kapat(self, olculen_akim_A: float, tolerans_A: float = ...) -> None: ...
    def kapat(self) -> None: ...


_ORTAK_KILIT = threading.RLock()  # bütün gerçek kaynakların seri iletişimi
SORGU_ZAMAN_ASIMI_MS = 5000
GEC_YANIT_BEKLEMESI_S = 0.3
_SAYI = re.compile(r"^\s*[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?\s*$")
_HATA_KODU = re.compile(r"^\s*[+-]?\d+\s*,")


def yanit_bicimi_uygun(komut: str, yanit: str) -> bool:
    """Yanıtın biçimi sorguya uyuyor mu (yanıt kaymasını yakalamak için)."""
    k = komut.strip().upper()
    y = str(yanit).strip()
    if k.startswith("SYST:ERR"):
        return bool(_HATA_KODU.match(y))
    if k.startswith("*IDN"):
        return "," in y and not _HATA_KODU.match(y) and not _SAYI.match(y)
    if k.startswith(("MEAS:", "CURR?", "VOLT?")):
        return bool(_SAYI.match(y))
    return True


class _TemelKaynak:
    """Gerçek ve sahte kaynağın paylaştığı günlük/ayrıştırma mantığı."""

    def __init__(self, adres: str, gunluk: KomutGunlugu | None = None) -> None:
        self.adres = adres
        self.gunluk = gunluk if gunluk is not None else KomutGunlugu()

    def _kaydet(self, komut: str, yanit: str | None = None, gonderildi: bool = True) -> None:
        self.gunluk.ekle(
            KomutKaydi(
                zaman=time.time(), adres=self.adres, komut=komut, yanit=yanit, gonderildi=gonderildi
            )
        )

    @staticmethod
    def _float_ayristir(metin: str, ne: str) -> float:
        """Cihaz yanıtını float'a çevirir; başarısız olursa açıklayıcı hata verir."""
        try:
            return float(str(metin).strip().split(",")[0])
        except (TypeError, ValueError) as hata:
            raise GucKaynagiHatasi(f"{ne} yanıtı sayıya çevrilemedi: {metin!r}") from hata

    @staticmethod
    def _hata_yaniti_sorunlu_mu(yanit: str) -> tuple[bool, str]:
        """`SYST:ERR?` yanıtını yorumlar. (sorunlu_mu, açıklama)"""
        metin = str(yanit).strip()
        if not metin:
            return False, ""
        ilk = metin.split(",")[0].strip()
        try:
            kod = int(float(ilk))
        except ValueError:
            # Yorumlanamayan yanıt: hata saymayız ama günlükte durur.
            return False, metin
        return kod != 0, metin


YENIDEN_BAGLANMA_BEKLEMESI_S = 20.0


def _baglanti_hatasi_mi(hata: BaseException) -> bool:
    """USB/seri bağlantının koptuğunu gösteren hata mı (zaman aşımı DEĞİL).

    11 Aralık 2026 16:18: güç kaynaklarının bağlı olduğu USB hub'ı, 2 dakikalık
    EPROTO (-71) hatalarından sonra sıfırlandı; dört kaynak yeni ttyACM
    numaralarıyla geri geldi, açık bağlantılar 'write failed: [Errno 5]' verdi.
    17 Kasım'daki "akım okuması 13-26 dk sonra kesiliyor" (rapor E1) büyük
    olasılıkla aynı olay."""
    metin = repr(hata)
    if isinstance(hata, TimeoutError) or "VI_ERROR_TMO" in metin or "Timeout" in type(hata).__name__:
        return False  # zaman aşımı: yanıt kayması mantığı ilgilenir
    if isinstance(hata, OSError):  # serial.SerialException de OSError'dır
        return True
    return any(k in metin for k in ("Errno 5", "Girdi/Çıktı", "Input/output", "No such file",
                                     "disconnected", "VI_ERROR_IO", "VI_ERROR_CONN_LOST",
                                     "VI_ERROR_RSRC_NFOUND", "SerialException"))


class GucKaynagi(_TemelKaynak):
    """Tek bir ITECH IT-M3233 (pyvisa, `@py` backend, seri port).

    Bağlantı koparsa (USB hub sıfırlanması) kendiliğinden yeniden bağlanır ve
    komutu bir kez tekrarlar; kaynak bu arada çıkışını ve akımını korur.
    """

    def __init__(self, adres: str, gunluk: KomutGunlugu | None = None) -> None:
        super().__init__(adres, gunluk)
        # pyvisa yalnızca canlı kipte gerekir; kuru çalışma ve testler
        # pyvisa kurulu olmadan da çalışır.
        try:
            import pyvisa
        except ImportError as hata:  # pragma: no cover - ortama bagli
            raise GucKaynagiHatasi(
                "pyvisa kurulu değil; canlı kip için 'pip install pyvisa pyvisa-py' gerekir"
            ) from hata
        self._rm = pyvisa.ResourceManager("@py")
        self._cihaz = self._rm.open_resource(adres)
        self.yeniden_baglanma_sayisi = 0
        # MEAS:CURR? ~0.7 s. 12 Kasım'daki yanıt kaymasında (*IDN? -> '0', SYST:ERR?
        # -> '6.74978') hiçbir sorgu 2 s'ye yaklaşmamıştı; neden eş zamanlı erişim
        # görünüyor (bkz. _ORTAK_KILIT). Daha uzun zaman aşımı yalnız ihtiyat.
        self._cihaz.timeout = SORGU_ZAMAN_ASIMI_MS
        # Kararlılık izlemesi akımları ayrı bir iş parçacığında okur. Kilit BÜTÜN
        # kaynaklar için ortaktır: aynı anda yalnızca bir sorgu. 12 Kasım'da iki
        # iş parçacığı FARKLI kaynaklara aynı anda sorgu gönderince yanıtlar kaydı
        # (yalnız okuma iş parçacığı konuşurken 30 dk hiç kayma yoktu; merkezleme
        # akışı da konuşmaya başlayınca hemen başladı). Cihaz başına kilit bunu
        # önlemiyordu.
        self._kilit = _ORTAK_KILIT

    # ------------------------------------------------------------------
    # Alt seviye
    # ------------------------------------------------------------------
    def _seri_yolu(self) -> Path | None:
        """ASRL/dev/serial/by-id/...::INSTR -> /dev/serial/by-id/... (yoksa None)."""
        if self.adres.startswith("ASRL/") and self.adres.endswith("::INSTR"):
            return Path(self.adres[len("ASRL"):-len("::INSTR")])
        return None

    def _yeniden_baglan(self, neden: BaseException) -> None:
        """Eski bağlantıyı kapatır, aynı (seri numaralı) adres yeniden görününce
        açar ve uzaktan kumandaya alır. Çıkışa ve akım ayarına dokunmaz."""
        self._kaydet(f"UYARI: bağlantı koptu ({neden!r}); yeniden bağlanılıyor", gonderildi=False)
        try:
            self._cihaz.close()
        except Exception:  # noqa: BLE001 - zaten kopuk
            pass
        yol = self._seri_yolu()
        bitis = time.monotonic() + YENIDEN_BAGLANMA_BEKLEMESI_S
        son_hata: BaseException = neden
        while time.monotonic() < bitis:
            if yol is not None and not yol.exists():
                time.sleep(0.5)
                continue
            try:
                self._cihaz = self._rm.open_resource(self.adres)
                self._cihaz.timeout = SORGU_ZAMAN_ASIMI_MS
                self._cihaz.write("SYST:REM")
                self.yeniden_baglanma_sayisi += 1
                self._kaydet(f"(yeniden bağlandı, {self.yeniden_baglanma_sayisi}. kez)", gonderildi=False)
                return
            except Exception as hata:  # noqa: BLE001
                son_hata = hata
                time.sleep(1.0)
        raise GucKaynagiHatasi(
            f"{self.adres}: bağlantı koptu, {YENIDEN_BAGLANMA_BEKLEMESI_S:g} s içinde yeniden bağlanılamadı "
            f"({son_hata!r})"
        ) from neden

    def _yaz(self, komut: str, hata_kontrolu: bool = False) -> None:
        with self._kilit:
            try:
                self._cihaz.write(komut)
            except Exception as hata:  # noqa: BLE001
                if not _baglanti_hatasi_mi(hata):
                    raise
                self._yeniden_baglan(hata)
                self._cihaz.write(komut)
            self._kaydet(komut)
            if hata_kontrolu:
                self.hatalari_kontrol_et(komut)

    def _okuma_tamponunu_bosalt(self) -> None:
        """Tamponda bekleyen (geç gelmiş) yanıtları atar."""
        try:
            from pyvisa import constants

            self._cihaz.flush(constants.BufferOperation.discard_read_buffer)
        except Exception:  # noqa: BLE001 - desteklenmiyorsa denetim yine kaymayı yakalar
            pass

    def _sorgula(self, komut: str) -> str:
        """Sorgu: önce bekleyen eski yanıtlar atılır; yanıtın biçimi komuta uymuyorsa
        (yanıt kayması) tampon boşaltılıp bir kez daha sorulur. Zaman aşımında da
        geç gelecek yanıt beklenip atılır."""
        with self._kilit:
            for deneme in range(1, 3):
                self._okuma_tamponunu_bosalt()
                try:
                    yanit = self._cihaz.query(komut)
                except Exception as hata:  # noqa: BLE001 - pyvisa zaman aşımı vb.
                    self._kaydet(komut, yanit=f"(sorgu hatası: {hata!r})")
                    if _baglanti_hatasi_mi(hata) and deneme == 1:
                        self._yeniden_baglan(hata)
                        continue
                    time.sleep(GEC_YANIT_BEKLEMESI_S)
                    self._okuma_tamponunu_bosalt()
                    if deneme == 2:
                        raise GucKaynagiHatasi(f"{self.adres}: sorgu başarısız ({komut}): {hata!r}") from hata
                    continue
                self._kaydet(komut, yanit=yanit)
                if yanit_bicimi_uygun(komut, yanit):
                    return yanit
                self._kaydet(f"UYARI: yanıt kayması ({komut} <= {yanit!r}); tampon boşaltılıp yeniden soruluyor",
                             gonderildi=False)
                time.sleep(GEC_YANIT_BEKLEMESI_S)
            raise GucKaynagiHatasi(f"{self.adres}: yanıt kayması sürüyor (komut: {komut}, son yanıt {yanit!r})")

    def hatalari_kontrol_et(self, baglam: str = "") -> None:
        """`SYST:ERR?` ile cihaz hatası var mı diye bakar; varsa yükseltir."""
        yanit = self._sorgula("SYST:ERR?")
        sorunlu, aciklama = self._hata_yaniti_sorunlu_mu(yanit)
        if sorunlu:
            raise GucKaynagiHatasi(
                f"{self.adres}: cihaz hatası {aciklama!r}"
                + (f" (komut: {baglam})" if baglam else "")
            )

    # ------------------------------------------------------------------
    # Üst seviye
    # ------------------------------------------------------------------
    def baslat(self, uyum_gerilimi_V: float, akim_A: float = 0.0) -> str:
        """Uzaktan kumandaya al, uyum gerilimini yaz, akım ayarını `akim_A`'ya
        getir (çıkış zaten akım veriyorsa o akım: tek adımda sıfırlanmasın)."""
        kimlik = self._sorgula("*IDN?").strip()
        # IT-M3233 *CLS'yi yerel kumandada reddeder (-200 Execution error) ve
        # o hata kuyrukta kalırdı; önce uzaktan kumandaya geç, sonra temizle.
        self._yaz("SYST:REM")
        self._yaz("*CLS", hata_kontrolu=True)
        # Sabit akım kipinde VOLT uyum sınırıdır ve akımdan ÖNCE yazılır.
        self._yaz(f"VOLT {uyum_gerilimi_V}", hata_kontrolu=True)
        self._yaz(f"CURR {akim_A:.4f}" if akim_A else "CURR 0", hata_kontrolu=True)
        return kimlik

    def akim_yaz(self, akim_A: float) -> None:
        self._yaz(f"CURR {akim_A:.4f}", hata_kontrolu=True)

    def olcumleri_oku(self) -> tuple[float, float]:
        """(gerilim_V, akim_A) olarak float döndürür."""
        gerilim = self._float_ayristir(self._sorgula("MEAS:VOLT?"), f"{self.adres} MEAS:VOLT?")
        akim = self._float_ayristir(self._sorgula("MEAS:CURR?"), f"{self.adres} MEAS:CURR?")
        return gerilim, akim

    def akim_oku(self) -> float:
        """Yalnızca MEAS:CURR? (oturma kontrolü için; gerilim okumasından hızlı)."""
        return self._float_ayristir(self._sorgula("MEAS:CURR?"), f"{self.adres} MEAS:CURR?")

    def cikis_ac(self) -> None:
        self._yaz("OUTP ON", hata_kontrolu=True)

    def cikis_kapat(self, olculen_akim_A: float, tolerans_A: float = SIFIR_AKIM_TOLERANSI_A) -> None:
        """Çıkışı kapatır. Akım sıfır değilse REDDEDER (endüktif bobin).

        Eşik, cihazın kendi ölçüm gürültüsünden büyük olmalıdır; bu yüzden
        yapılandırmadaki `akim_tolerans_A` değeri kullanılır (bkz.
        `KaynakGrubu.guvenli_kapat`).
        """
        _sifir_akim_dogrula(self.adres, olculen_akim_A, tolerans_A)
        self._yaz("OUTP OFF", hata_kontrolu=True)

    def kapat(self) -> None:
        try:
            self._cihaz.close()
        finally:
            self._kaydet("(bağlantı kapatıldı)")


class SahteGucKaynagi(_TemelKaynak):
    """Kuru çalışma ve testler için sahte kaynak.

    Komutları kaydeder, cihaza hiçbir şey göndermez. Ölçülen akım, ayarlanan
    akımı küçük bir hatayla izler; böylece oturma doğrulaması gerçekçi çalışır.
    """

    def __init__(
        self,
        adres: str,
        gunluk: KomutGunlugu | None = None,
        olcum_hatasi_A: float = 0.001,
        rng: np.random.Generator | None = None,
    ) -> None:
        super().__init__(adres, gunluk)
        self.ayar_akimi_A = 0.0
        self.cikis_acik = False
        self.olcum_hatasi_A = olcum_hatasi_A
        self.rng = rng if rng is not None else np.random.default_rng(0)

    def baslat(self, uyum_gerilimi_V: float, akim_A: float = 0.0) -> str:
        curr = f"CURR {akim_A:.4f}" if akim_A else "CURR 0"
        for komut in ("*IDN?", "SYST:REM", "*CLS", f"VOLT {uyum_gerilimi_V}", curr):
            self._kaydet(komut, gonderildi=False)
        self.ayar_akimi_A = float(akim_A)
        return f"SAHTE,IT-M3233,{self.adres},kuru"

    def akim_yaz(self, akim_A: float) -> None:
        self._kaydet(f"CURR {akim_A:.4f}", gonderildi=False)
        self.ayar_akimi_A = float(akim_A)

    def olcumleri_oku(self) -> tuple[float, float]:
        self._kaydet("MEAS:VOLT?", gonderildi=False)
        self._kaydet("MEAS:CURR?", gonderildi=False)
        if not self.cikis_acik:
            return 0.0, 0.0
        akim = self.ayar_akimi_A + float(self.rng.normal(0.0, self.olcum_hatasi_A))
        gerilim = 0.05 * akim  # bobin direnci ~50 mOhm mertebesinde
        return gerilim, akim

    def akim_oku(self) -> float:
        self._kaydet("MEAS:CURR?", gonderildi=False)
        if not self.cikis_acik:
            return 0.0
        return self.ayar_akimi_A + float(self.rng.normal(0.0, self.olcum_hatasi_A))

    def cikis_ac(self) -> None:
        self._kaydet("OUTP ON", gonderildi=False)
        self.cikis_acik = True

    def cikis_kapat(self, olculen_akim_A: float, tolerans_A: float = SIFIR_AKIM_TOLERANSI_A) -> None:
        _sifir_akim_dogrula(self.adres, olculen_akim_A, tolerans_A)
        self._kaydet("OUTP OFF", gonderildi=False)
        self.cikis_acik = False

    def kapat(self) -> None:
        self._kaydet("(bağlantı kapatıldı)", gonderildi=False)


class KaynakGrubu:
    """Dört kaynağı birlikte yöneten katman.

    * `rampala()`: dört akımı eş zamanlı adımlarla hedefe götürür, oturmayı
      `MEAS:CURR?` ile doğrular, ardından bekleme uygular.
    * `olcumleri_oku()`: dört kanalın gerilim/akım ölçümleri.
    * `acil_sifirla()`: her durumda akımları rampa ile sıfıra indirir.
    """

    def __init__(
        self,
        kaynaklar: list[GucKaynagiArayuzu],
        ayar: GucKaynaklariYapilandirmasi,
        guvenlik: GuvenlikYapilandirmasi,
        gunluk: KomutGunlugu | None = None,
        bekle: Callable[[float], None] = time.sleep,
    ) -> None:
        if len(kaynaklar) != BOBIN_SAYISI:
            raise ValueError(f"{BOBIN_SAYISI} kaynak bekleniyor, {len(kaynaklar)} verildi")
        self.kaynaklar = kaynaklar
        self.ayar = ayar
        self.guvenlik = guvenlik
        self.gunluk = gunluk if gunluk is not None else KomutGunlugu()
        self.bekle = bekle
        self.ayar_akimlari_A = np.zeros(BOBIN_SAYISI, dtype=float)
        self.baslatildi = False
        self.kimlikler: list[str] = []

    # ------------------------------------------------------------------
    @classmethod
    def olustur(
        cls,
        ayar: GucKaynaklariYapilandirmasi,
        guvenlik: GuvenlikYapilandirmasi,
        canli: bool,
        gunluk: KomutGunlugu | None = None,
        bekle: Callable[[float], None] = time.sleep,
    ) -> "KaynakGrubu":
        """Kip'e göre gerçek ya da sahte kaynaklarla grup kurar."""
        gunluk = gunluk if gunluk is not None else KomutGunlugu()
        kaynaklar: list[GucKaynagiArayuzu] = []
        for adres in ayar.visa_adresleri:
            if canli:
                kaynaklar.append(GucKaynagi(adres, gunluk=gunluk))
            else:
                kaynaklar.append(SahteGucKaynagi(adres, gunluk=gunluk))
        return cls(kaynaklar, ayar, guvenlik, gunluk=gunluk, bekle=bekle)

    # ------------------------------------------------------------------
    def baslat(self) -> list[str]:
        """Dört kaynağı uzaktan kumandaya alır, uyum gerilimini yazar, çıkışı açar.

        Bir kaynak bağlanırken zaten akım veriyorsa (ör. ön panelden çıkış
        açık bırakılmış), akım ayarı tek adımda sıfıra YAZILMAZ: ölçülen akımda
        tutulur ve buradan rampa ile sıfıra inilir."""
        self.kimlikler = []
        mevcut = np.zeros(BOBIN_SAYISI, dtype=float)
        for i, kaynak in enumerate(self.kaynaklar):
            _, akim = kaynak.olcumleri_oku()
            if akim > self.ayar.akim_tolerans_A:
                mevcut[i] = min(akim, self.guvenlik.bobin_basi_max_akim_A)
        for i, kaynak in enumerate(self.kaynaklar):
            self.kimlikler.append(kaynak.baslat(self.ayar.uyum_gerilimi_V, float(mevcut[i])))
        for kaynak in self.kaynaklar:
            kaynak.cikis_ac()
        self.ayar_akimlari_A = mevcut.copy()
        self.baslatildi = True
        if np.any(mevcut > 0):
            self.sifira_rampala()
        return self.kimlikler

    def olcumleri_oku(self) -> tuple[np.ndarray, np.ndarray]:
        """(gerilimler, akımlar) - her biri 4 elemanlı."""
        gerilimler = np.zeros(BOBIN_SAYISI, dtype=float)
        akimlar = np.zeros(BOBIN_SAYISI, dtype=float)
        for i, kaynak in enumerate(self.kaynaklar):
            gerilimler[i], akimlar[i] = kaynak.olcumleri_oku()
        return gerilimler, akimlar

    # ------------------------------------------------------------------
    def _hedefleri_dogrula(self, hedefler: np.ndarray) -> np.ndarray:
        hedefler = np.asarray(hedefler, dtype=float)
        if hedefler.shape != (BOBIN_SAYISI,):
            raise ValueError(f"{BOBIN_SAYISI} elemanlı hedef vektörü bekleniyor")
        if np.any(hedefler < 0):
            raise GuvenlikHatasi(
                f"Negatif akım istendi ({hedefler}); polarite röle donanımıyla değiştirilir, "
                "güç kaynakları yalnızca pozitif akım sürer"
            )
        asim = hedefler > self.guvenlik.bobin_basi_max_akim_A
        if np.any(asim):
            raise GuvenlikHatasi(
                f"Bobin başı max akım {self.guvenlik.bobin_basi_max_akim_A} A aşıldı: {hedefler}"
            )
        return hedefler

    def rampala(self, hedefler: np.ndarray) -> np.ndarray:
        """Dört akımı eş zamanlı adımlarla hedefe götürür.

        Adım sayısı en büyük değişime göre hesaplanır; her kanal aynı adım
        sayısında ilerlediği için dördü aynı anda hedefe varır. Rampa sonunda
        oturma `MEAS:CURR?` ile doğrulanır, ardından `oturma_suresi_s` beklenir.

        Ölçülen akımları döndürür.
        """
        if not self.baslatildi:
            raise GucKaynagiHatasi("Kaynak grubu başlatılmadı (baslat() çağrılmalı)")
        hedefler = self._hedefleri_dogrula(hedefler)
        baslangic = self.ayar_akimlari_A.copy()
        en_buyuk_degisim = float(np.max(np.abs(hedefler - baslangic)))

        if en_buyuk_degisim > 0:
            adim_basi_A = self.ayar.rampa_hizi_A_s * self.ayar.rampa_adim_suresi_s
            adim_sayisi = max(1, math.ceil(en_buyuk_degisim / adim_basi_A))
            for adim in range(1, adim_sayisi + 1):
                oran = adim / adim_sayisi
                ara = baslangic + (hedefler - baslangic) * oran
                for i, kaynak in enumerate(self.kaynaklar):
                    kaynak.akim_yaz(float(ara[i]))
                self.ayar_akimlari_A = ara
                self.bekle(self.ayar.rampa_adim_suresi_s)

        self.ayar_akimlari_A = hedefler.copy()
        olculen = self._oturmayi_dogrula(hedefler)
        self.bekle(self.ayar.oturma_suresi_s)
        return olculen

    def akimlari_oku(self) -> np.ndarray:
        """Dört kaynağın yalnızca akımı (MEAS:CURR?)."""
        return np.array([k.akim_oku() for k in self.kaynaklar], dtype=float)

    def _oturmayi_dogrula(self, hedefler: np.ndarray) -> np.ndarray:
        """`MEAS:CURR?` ile akımların hedefe tolerans içinde oturduğunu doğrular;
        oturmadıysa `oturma_kontrol_periyodu_s` arayla en fazla
        `oturma_dogrulama_denemesi` kez yeniden bakar."""
        son_akimlar = np.zeros(BOBIN_SAYISI, dtype=float)
        for deneme in range(1, self.ayar.oturma_dogrulama_denemesi + 1):
            son_akimlar = self.akimlari_oku()
            sapma = np.abs(son_akimlar - hedefler)
            if np.all(sapma <= self.ayar.akim_tolerans_A):
                return son_akimlar
            if deneme < self.ayar.oturma_dogrulama_denemesi:
                self.bekle(self.ayar.oturma_kontrol_periyodu_s)
        sapma = np.abs(son_akimlar - hedefler)
        raise GucKaynagiHatasi(
            "Akımlar hedefe oturmadı: hedef="
            + np.array2string(hedefler, precision=3)
            + " ölçülen="
            + np.array2string(son_akimlar, precision=3)
            + f" sapma={np.array2string(sapma, precision=3)} "
            + f"(tolerans {self.ayar.akim_tolerans_A} A)"
        )

    # ------------------------------------------------------------------
    def sifira_rampala(self) -> np.ndarray:
        """Dört akımı rampa ile sıfıra indirir (çıkış kapatılmaz)."""
        return self.rampala(np.zeros(BOBIN_SAYISI, dtype=float))

    def acil_sifirla(self) -> None:
        """Her durumda akımları sıfıra indirmeyi dener; hataları yutar ama kaydeder.

        Beklenmeyen hata, iletişim kopması, pencerenin kapatılması ya da
        kullanıcı kesintisinde çağrılır.
        """
        try:
            self.sifira_rampala()
        except Exception as hata:  # pragma: no cover - acil durum yolu
            self.gunluk.ekle(
                KomutKaydi(
                    zaman=time.time(),
                    adres="(grup)",
                    komut=f"ACİL: sıfıra rampalama başarısız: {hata}",
                    gonderildi=False,
                )
            )
            # Yine de kanal kanal denenir.
            for kaynak in self.kaynaklar:
                try:
                    kaynak.akim_yaz(0.0)
                except Exception:  # pragma: no cover
                    pass

    def guvenli_kapat(self) -> None:
        """Akımları sıfırlar, çıkışları kapatır, bağlantıları kapatır."""
        try:
            self.sifira_rampala()
        except Exception:  # pragma: no cover - acil durum yolu
            self.acil_sifirla()
        _, akimlar = self.olcumleri_oku()
        for i, kaynak in enumerate(self.kaynaklar):
            try:
                kaynak.cikis_kapat(float(akimlar[i]), self.ayar.akim_tolerans_A)
            except GuvenlikHatasi as hata:
                self.gunluk.ekle(
                    KomutKaydi(
                        zaman=time.time(),
                        adres=kaynak.adres,
                        komut=f"UYARI: çıkış kapatılamadı: {hata}",
                        gonderildi=False,
                    )
                )
        for kaynak in self.kaynaklar:
            kaynak.kapat()
        self.baslatildi = False
