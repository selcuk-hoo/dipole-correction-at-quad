"""PySide6 masaüstü arayüzü.

Ekranda her zaman bulunanlar:
  * mevcut adım / toplam adım ve adım etiketi
  * dört kaynağın AYAR ve ÖLÇÜLEN akımları, nominale göre asimetrileri
  * son hesaplanan merkez (µm) ve g
  * son arka plan değeri ve tazeliği
  * sonraki eylem

Düğmeler: Onayla, Bu noktayı tekrarla, Arka planı atla, Duraklat/Devam,
DURDUR ve akımları sıfırla; ayrıca rutin düğmeleri.

Donanım işlemleri (rampa + oturma beklemesi) bloklayıcı olabildiği için
bekleme, `qt_bekle` ile Qt olay döngüsünü işleterek yapılır; işlem süresince
düğmeler devre dışı kalır. Böylece arayüz donmaz, thread karmaşası da olmaz.

Pencere kapanırsa ya da beklenmeyen bir hata olursa akımlar rampa ile sıfıra
indirilir.

Not: tanımlayıcılar (değişken/fonksiyon adları) ve yapılandırma değerleri
bilinçli olarak ASCII'dir; yalnızca insanın okuduğu metinler tam Türkçedir.
"""
from __future__ import annotations

import math
import time
import traceback
from typing import Any, Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .harmonikler import HarmonikOlcumu
from .is_akisi import Bekleme, Faz, IsAkisi
from .olcum_kaynagi import (
    AlanGirisi,
    AlanHatasi,
    DosyaGirisi,
    SimulatorGirisi,
    alanlardan_olcum,
    olcumden_alanlar,
)
from .tema import TEMALAR, Tema, tema_al
from .yapilandirma import BOBIN_SAYISI, Yapilandirma

UYARI_RENGI = "#c0392b"  # iki temada da okunur kırmızı (birleşik pencerenin kip etiketiyle aynı)
# Anlamsal renkler (iyi / uyarı / kötü / soluk / yazı / vurgu). Birleşik pencerede dönen bobin
# sekmesinin renkleri `renk_kaynagi` ile gelir; tek başına çalışırken bunlar kullanılır.
VARSAYILAN_RENKLER = {"iyi": "#188038", "uyari": "#b06000", "kotu": "#c5221f",
                      "soluk": "#5f6368", "yazi": "#202124", "vurgu": "#1a73e8"}

BICIM_ETIKETLERI = {
    "genlik_faz": "Genlik + faz",
    "normal_skew": "Normal + skew (B_n, A_n)",
}


class KatlanirBolum(QWidget):
    """Başlığa tıklayınca açılıp kapanan bölüm. İçerik gizliyken de widget'lar canlıdır
    (etkin/değer okuma çalışır); `QGroupBox.setCheckable` gibi içeriği devre dışı bırakmaz."""

    def __init__(self, baslik: str, icerik: QWidget, acik: bool = False) -> None:
        super().__init__()
        self.icerik = icerik
        self.dugme = QToolButton()
        self.dugme.setCheckable(True)
        self.dugme.setAutoRaise(True)
        self.dugme.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.dugme.setText(baslik)
        self.dugme.setStyleSheet("QToolButton { border: none; font-weight: bold; padding: 4px 2px; "
                                 "text-align: left; }")
        duzen = QVBoxLayout(self)
        duzen.setContentsMargins(0, 0, 0, 0)
        duzen.setSpacing(2)
        duzen.addWidget(self.dugme, 0, Qt.AlignLeft)
        duzen.addWidget(icerik)
        self.dugme.toggled.connect(self._degisti)
        self.dugme.setChecked(acik)
        self._degisti(acik)

    def _degisti(self, acik: bool) -> None:
        self.icerik.setVisible(acik)
        self.dugme.setArrowType(Qt.DownArrow if acik else Qt.RightArrow)

    def ac(self, acik: bool = True) -> None:
        self.dugme.setChecked(acik)

    def acik_mi(self) -> bool:
        return self.dugme.isChecked()


def qt_bekle(saniye: float) -> None:
    """Qt olay döngüsünü işleterek bekler (arayüz donmasın diye).

    `KaynakGrubu`'na `bekle` olarak verilir; rampa adımları arasındaki
    beklemeler bu fonksiyondan geçer.
    """
    bitis = time.monotonic() + max(0.0, saniye)
    uygulama = QApplication.instance()
    while True:
        kalan = bitis - time.monotonic()
        if kalan <= 0:
            break
        if uygulama is not None:
            uygulama.processEvents()
        time.sleep(min(0.02, kalan))


class MerkezlemePencere(QWidget):
    """Elektriksel merkezleme arayüzü."""

    def __init__(
        self,
        yapilandirma: Yapilandirma,
        akis: IsAkisi,
        deneme_kipi: bool = False,
        otomatik_kaynak_etiketi: str | None = None,
        devam: bool = False,
        tema_yonet: bool = True,
        renk_kaynagi: Callable[[str], str] | None = None,
    ) -> None:
        """`devam=True` ise akış `basla()` yerine `devam_ettir()` ile kurulur
        (durum dosyasından geri yüklenmiş bir akış için).

        `otomatik_kaynak_etiketi`: `deneme_kipi` DIŞINDA, alanların
        `akis.olcum_kaynagi`'ndan (örn. `DosyaGirisi`) otomatik doldurulmasını
        istiyorsanız üst şeritte gösterilecek etiketi verin (örn.
        "OTOMATİK ÖLÇÜM (dosya)"); yarı otomatik çalışma içindir - onay
        düğmelerine yine kullanıcı basar.

        `tema_yonet=False`: pencere uygulamanın stil sayfasına dokunmaz ve tema
        seçicisini göstermez (birleşik pencerede tema dönen bobin sekmesinden
        gelir; iki tema sistemi birbirini eziyordu). `renk_kaynagi(ad)`: anlamsal renk
        adını ("iyi", "uyari", "kotu", "soluk", "yazi", "vurgu") renge çevirir."""
        super().__init__()
        self.kfg = yapilandirma
        self.akis = akis
        self.deneme_kipi = deneme_kipi
        self.otomatik_kaynak_etiketi = otomatik_kaynak_etiketi
        self._otomatik_doldur = deneme_kipi or otomatik_kaynak_etiketi is not None
        self.bicim = yapilandirma.harmonikler.giris_bicimi
        self.tema: Tema = tema_al(yapilandirma.genel.tema)
        self.tema_yonet = tema_yonet
        self.renk_kaynagi = renk_kaynagi
        # Otomatik onay açıksa (birleşik pencerede sekme verir) onay metni kendiliğinden açılmaz
        self.otomatik_onay_mi: Callable[[], bool] | None = None
        self._ayrinti_otomatik_acildi = False
        self._seviyeler: dict[str, str] = {}  # anahtar -> "iyi" | "uyari" | "kotu" | "soluk"
        self._mesgul = False
        self._merkez_gecmisi: list[tuple[str, float, float]] = []  # (etiket, x_um, y_um)
        self._son_y_kimligi: int | None = None

        baslik = "pEDM Kuadrupol - Elektriksel Merkezleme"
        self.setWindowTitle(baslik + (" (devam)" if devam else ""))
        self._arayuzu_kur()
        self._temayi_uygula()
        if devam:
            self.akis.devam_ettir()
        else:
            self.akis.basla()
        self._paneli_yenile()

    # ==================================================================
    # Arayüz kurulumu
    # ==================================================================
    def _arayuzu_kur(self) -> None:
        duzen = QVBoxLayout()
        duzen.setSpacing(10)
        duzen.addWidget(self._baslik_kartini_kur())
        orta = QHBoxLayout()
        orta.setSpacing(10)
        orta.addWidget(self._sonuc_kartini_kur(), 5)
        gecmis = self._gecmis_grafigini_kur()
        if gecmis is not None:
            orta.addWidget(gecmis, 6)
        duzen.addLayout(orta, 1)
        duzen.addWidget(self._ayrintilari_kur())
        duzen.addWidget(self._giris_panelini_kur())
        duzen.addWidget(self._dugmeleri_kur())
        duzen.addWidget(self._rutin_dugmelerini_kur())
        self.setLayout(duzen)

    def _baslik_kartini_kur(self) -> QWidget:
        """Adım başlığı, ilerleme çubuğu ve sonraki eylem: bir bakışta "neredeyim, ne bekleniyor"."""
        kutu = QFrame()
        kutu.setObjectName("baslikKarti")
        kutu.setFrameShape(QFrame.StyledPanel)
        duzen = QVBoxLayout(kutu)
        duzen.setSpacing(6)
        ust = QHBoxLayout()
        self.adim_etiketi = QLabel("-")
        yazi = QFont()
        yazi.setBold(True)
        yazi.setPointSize(13)
        self.adim_etiketi.setFont(yazi)
        self.adim_etiketi.setWordWrap(True)
        ust.addWidget(self.adim_etiketi, 1)
        # Tek başına çalışırken kip/deneme/tema burada; birleşik pencerede kip alt çubukta,
        # tema dönen bobin sekmesinde olduğu için bu üçü gizlenir.
        self.kip_etiketi = QLabel(f"Kip: {self.kfg.genel.kip.upper()}")
        self.kip_etiketi.setVisible(self.tema_yonet)
        ust.addWidget(self.kip_etiketi)
        self.deneme_etiketi = QLabel(
            "DENEME KİPİ (simülatör)" if self.deneme_kipi else (self.otomatik_kaynak_etiketi or "")
        )
        self.deneme_etiketi.setVisible(self._otomatik_doldur and self.tema_yonet)
        ust.addWidget(self.deneme_etiketi)
        tema_etiketi = QLabel("Tema:")
        tema_etiketi.setVisible(self.tema_yonet)
        ust.addWidget(tema_etiketi)
        self.tema_secici = QComboBox()
        for ad, tema in TEMALAR.items():
            self.tema_secici.addItem(tema.baslik, ad)
        self.tema_secici.setCurrentIndex(list(TEMALAR).index(self.tema.ad))
        self.tema_secici.setSizeAdjustPolicy(QComboBox.AdjustToContents)  # tema adları kesilmesin
        self.tema_secici.currentIndexChanged.connect(self._tema_degisti)
        self.tema_secici.setVisible(self.tema_yonet)
        ust.addWidget(self.tema_secici)
        duzen.addLayout(ust)
        self.ilerleme = QProgressBar()
        self.ilerleme.setTextVisible(False)
        self.ilerleme.setFixedHeight(8)
        self.ilerleme.setRange(0, 1)
        duzen.addWidget(self.ilerleme)
        self.eylem_etiketi = QLabel("-")
        self.eylem_etiketi.setWordWrap(True)
        duzen.addWidget(self.eylem_etiketi)
        self.kunye_etiketi = QLabel(
            f"Çalıştırma {self.akis.calistirma.etiket}   ·   "
            f"Modülatör {'açık' if self.kfg.genel.modulator_acik else 'kapalı'}"
            + (f"   ·   Ölçüm kaynağı: {self.otomatik_kaynak_etiketi}" if self.otomatik_kaynak_etiketi else "")
        )
        duzen.addWidget(self.kunye_etiketi)
        return kutu

    def _sonuc_kartini_kur(self) -> QWidget:
        """Sol sütun: büyük merkez göstergeleri, karar satırı, uyarılar, akımlar."""
        kutu = QGroupBox("Merkez ve akımlar")
        duzen = QVBoxLayout(kutu)
        duzen.setSpacing(8)
        metrik = QHBoxLayout()
        self.metrik_degerleri: dict[str, QLabel] = {}
        self.metrik_basliklari: list[QLabel] = []
        for anahtar, baslik in (("x", "x_c"), ("y", "y_c"), ("g", "g  (gradyen sapması)")):
            sutun = QVBoxLayout()
            sutun.setSpacing(0)
            b = QLabel(baslik)
            d = QLabel("—")
            sutun.addWidget(b)
            sutun.addWidget(d)
            metrik.addLayout(sutun, 1)
            self.metrik_degerleri[anahtar] = d
            self.metrik_basliklari.append(b)
        duzen.addLayout(metrik)
        self.sonuc_etiketi = QLabel("Henüz işlenmiş bir ölçüm yok.")
        self.sonuc_etiketi.setWordWrap(True)
        duzen.addWidget(self.sonuc_etiketi)
        # Kalibrasyon şüpheliyse kalıcı uyarı (17 Kasım'da dört neden vardı ve yalnızca notlardaydı)
        self.kalibrasyon_uyari_etiketi = QLabel("")
        self.kalibrasyon_uyari_etiketi.setWordWrap(True)
        self.kalibrasyon_uyari_etiketi.setVisible(False)
        duzen.addWidget(self.kalibrasyon_uyari_etiketi)
        duzen.addWidget(self._akim_panelini_kur())
        self.izleme_etiketi = QLabel("-")
        self.izleme_etiketi.setWordWrap(True)
        duzen.addWidget(self.izleme_etiketi)
        duzen.addStretch(1)
        return kutu

    def _akim_panelini_kur(self) -> QWidget:
        kutu = QWidget()
        dis = QVBoxLayout(kutu)
        dis.setContentsMargins(0, 0, 0, 0)
        dis.setSpacing(2)
        self.akim_baslik = QLabel("Akımlar")
        dis.addWidget(self.akim_baslik)
        izgara = QGridLayout()
        izgara.setHorizontalSpacing(18)
        self.sutun_basliklari: list[QLabel] = []
        for sutun, baslik in enumerate(("Bobin", "ayar (A)", "ölçülen (A)", "nominale göre")):
            etiket = QLabel(baslik)
            if sutun:
                etiket.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            izgara.addWidget(etiket, 0, sutun)
            self.sutun_basliklari.append(etiket)
        self.akim_etiketleri: list[tuple[QLabel, QLabel, QLabel]] = []
        sabit = QFont("monospace")
        for i in range(BOBIN_SAYISI):
            izgara.addWidget(QLabel(f"I{i + 1}"), i + 1, 0)
            ayar, olculen, asimetri = QLabel("-"), QLabel("-"), QLabel("-")
            for sutun, etiket in enumerate((ayar, olculen, asimetri), start=1):
                etiket.setFont(sabit)
                etiket.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                izgara.addWidget(etiket, i + 1, sutun)
            self.akim_etiketleri.append((ayar, olculen, asimetri))
        dis.addLayout(izgara)
        return kutu

    def _ayrintilari_kur(self) -> QWidget:
        """Onay kararının dayandığı metin (önerilen akımlar, mod genlikleri, güvenlik satırı),
        kalibrasyon özeti ve arka plan. Düzeltme onayı beklenirken kendiliğinden açılır."""
        icerik = QWidget()
        duzen = QVBoxLayout(icerik)
        duzen.setContentsMargins(0, 0, 0, 0)
        self.arka_plan_etiketi = QLabel("-")
        duzen.addWidget(self.arka_plan_etiketi)
        self.oneri_metni = QPlainTextEdit()
        self.oneri_metni.setReadOnly(True)
        self.oneri_metni.setMinimumHeight(220)  # 12 satırlık öneri kaydırmadan görünsün
        self.oneri_metni.setFont(QFont("monospace"))
        self.oneri_metni.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.oneri_metni.setVisible(False)
        duzen.addWidget(self.oneri_metni)
        self.ayrinti_bolumu = KatlanirBolum("Ayrıntılar: öneri, kalibrasyon özeti, arka plan", icerik)
        return self.ayrinti_bolumu

    def _giris_panelini_kur(self) -> QWidget:
        harm = self.kfg.harmonikler
        otomatik = self.otomatik_kaynak_etiketi is not None and not self.deneme_kipi
        kutu = QGroupBox(f"Harmonik girişi   (r_ref = {harm.r_ref_mm:g} mm, birim: {harm.birim})")
        dis = QVBoxLayout(kutu)
        dis.setContentsMargins(4, 4, 4, 4)
        self.giris_icerigi = QWidget()
        dis.addWidget(self.giris_icerigi)
        duzen = QVBoxLayout()
        duzen.setContentsMargins(0, 0, 0, 0)

        ust = QHBoxLayout()
        ust.addWidget(QLabel("Giriş biçimi:"))
        self.bicim_secici = QComboBox()
        for anahtar, etiket in BICIM_ETIKETLERI.items():
            self.bicim_secici.addItem(etiket, anahtar)
        self.bicim_secici.setCurrentIndex(list(BICIM_ETIKETLERI).index(self.bicim))
        self.bicim_secici.currentIndexChanged.connect(self._bicim_degisti)
        ust.addWidget(self.bicim_secici)
        ust.addStretch(1)
        if self._otomatik_doldur:
            etiket = "Simülatörden doldur" if self.deneme_kipi else "Kaynaktan doldur"
            self.doldur_dugmesi = QPushButton(etiket)
            self.doldur_dugmesi.clicked.connect(self._simulatorden_doldur)
            ust.addWidget(self.doldur_dugmesi)
        duzen.addLayout(ust)

        izgara = QGridLayout()
        self.alan_kutulari: dict[int, tuple[QLineEdit, QLineEdit]] = {}
        self.satir_basliklari: dict[int, tuple[QLabel, bool]] = {}
        self.alan_basliklari: dict[int, tuple[QLabel, QLabel]] = {}
        self.turetilen_etiketleri: dict[int, QLabel] = {}
        satir = 0
        for n in self.kfg.harmonikler.tum_harmonikler:
            zorunlu = n in self.kfg.harmonikler.zorunlu_harmonikler
            baslik = QLabel(f"n = {n}" + ("  (zorunlu)" if zorunlu else "  (isteğe bağlı)"))
            izgara.addWidget(baslik, satir, 0)
            self.satir_basliklari[n] = (baslik, zorunlu)

            birinci_baslik, ikinci_baslik = QLabel("-"), QLabel("-")
            birinci, ikinci = QLineEdit(), QLineEdit()
            for kutu_alani in (birinci, ikinci):
                kutu_alani.setFixedWidth(120)
                kutu_alani.textChanged.connect(self._turetilenleri_yenile)
            izgara.addWidget(birinci_baslik, satir, 1)
            izgara.addWidget(birinci, satir, 2)
            izgara.addWidget(ikinci_baslik, satir, 3)
            izgara.addWidget(ikinci, satir, 4)
            turetilen = QLabel("")
            izgara.addWidget(turetilen, satir, 5)

            self.alan_kutulari[n] = (birinci, ikinci)
            self.alan_basliklari[n] = (birinci_baslik, ikinci_baslik)
            self.turetilen_etiketleri[n] = turetilen
            satir += 1

        self.mutlak_gradyen_kutusu = QLineEdit()
        self.mutlak_gradyen_kutusu.setFixedWidth(120)
        self.mutlak_gradyen_etiketi = QLabel("Mutlak gradyen (T/m):")
        izgara.addWidget(self.mutlak_gradyen_etiketi, satir, 0, 1, 2)
        izgara.addWidget(self.mutlak_gradyen_kutusu, satir, 2)
        gorunur = self.kfg.harmonikler.birim == "units"
        self.mutlak_gradyen_etiketi.setVisible(gorunur)
        self.mutlak_gradyen_kutusu.setVisible(gorunur)

        duzen.addLayout(izgara)

        # Girişin FİZİKSEL KARŞILIĞI, yazarken canlı gösterilir: yanlış yazılan
        # bir rakam, Onayla'ya basmadan önce burada görülür. (Modal onay
        # yalnızca "beklenenden sapma" uyarısında çıkar.)
        self.yorum_etiketi = QLabel("")
        self.yorum_etiketi.setWordWrap(True)
        duzen.addWidget(self.yorum_etiketi)

        self.giris_icerigi.setLayout(duzen)
        self._alan_basliklarini_yenile()
        if otomatik:
            # Otomatik kaynakta alanlar kendiliğinden dolar; ekranın yarısını kaplamasın
            # (kapalıyken de dolu ve işlevseldir)
            kutu.setTitle("")
            kutu.setFlat(True)
            self.giris_kutusu = KatlanirBolum(
                f"Harmonik girişi (elle)   r_ref = {harm.r_ref_mm:g} mm, birim: {harm.birim}"
                "   —   dönen bobinden kendiliğinden dolar", kutu)
            return self.giris_kutusu
        self.giris_kutusu = kutu
        return kutu

    def _gecmis_grafigini_kur(self) -> QWidget | None:
        """Ölçülen merkezin adım adım küçük grafiği (|x_c|, |y_c|, log eksen) ve tolerans
        çizgisi: yakınsama ve son yinelemelerdeki salınım bir bakışta görünür."""
        try:
            import pyqtgraph as pg
        except ImportError:  # pragma: no cover - pyqtgraph yoksa grafik yok
            self.gecmis_grafigi = None
            return None
        kutu = QGroupBox("Merkezin seyri (her ölçüm; log eksen)")
        duzen = QVBoxLayout(kutu)
        grafik = pg.PlotWidget()
        grafik.setMinimumHeight(200)
        grafik.showGrid(x=False, y=True, alpha=0.25)
        grafik.setLabel("left", "µm (log)")
        grafik.setLabel("bottom", "ölçüm (kalibrasyon sonrası)")
        # Log eksen elle: pyqtgraph'ın log modu küçük alanda üst üste binen "10^1" etiketleri çiziyordu
        grafik.getAxis("left").setTicks(
            [[(math.log10(v), f"{v:g}") for v in (0.1, 1, 10, 100, 1000, 10000)]])
        grafik.getAxis("left").setWidth(48)
        grafik.addLegend(offset=(-10, 5))
        self.gecmis_x = grafik.plot(pen=pg.mkPen("#2a78d6", width=2), symbol="o", symbolSize=8,
                                    symbolBrush="#2a78d6", symbolPen=None, name="|x_c|")
        self.gecmis_y = grafik.plot(pen=pg.mkPen("#eb6834", width=2), symbol="s", symbolSize=8,
                                    symbolBrush="#eb6834", symbolPen=None, name="|y_c|")
        tol = self.kfg.duzeltme.merkez_toleransi_um
        self.gecmis_tolerans = pg.InfiniteLine(pos=math.log10(tol), angle=0,
                                               pen=pg.mkPen("#888888", width=1, style=Qt.DashLine),
                                               label=f"tolerans {tol:g} µm",
                                               labelOpts={"position": 0.14, "color": "#888888"})
        grafik.addItem(self.gecmis_tolerans)
        grafik.getAxis("bottom").setTickSpacing(5, 1)  # ölçüm numaraları tam sayı
        grafik.setBackground(None)
        duzen.addWidget(grafik)
        self.gecmis_grafigi = grafik
        return kutu

    def _gecmisi_guncelle(self) -> None:
        """Yeni bir merkez ölçümü varsa (düzeltme ya da yön doğrulama) geçmişe ekler."""
        y = self.akis.son_y
        if y is None or id(y) == self._son_y_kimligi or self.akis.faz is Faz.KALIBRASYON:
            return
        self._son_y_kimligi = id(y)
        self._merkez_gecmisi.append((self.akis.faz.value, y.x_c * 1e6, y.y_c * 1e6))
        if getattr(self, "gecmis_grafigi", None) is None:
            return
        n = list(range(1, len(self._merkez_gecmisi) + 1))
        taban = 0.01  # log eksende sıfır gösterilemez
        self.gecmis_x.setData(n, [math.log10(max(abs(x), taban)) for _, x, _ in self._merkez_gecmisi])
        self.gecmis_y.setData(n, [math.log10(max(abs(v), taban)) for _, _, v in self._merkez_gecmisi])
        self.gecmis_grafigi.setToolTip("\n".join(
            f"{i}. ({faz}) x_c = {x:+.1f} µm, y_c = {v:+.1f} µm"
            for i, (faz, x, v) in enumerate(self._merkez_gecmisi, 1)))

    # ==================================================================
    # Tema
    # ==================================================================
    def _tema_degisti(self) -> None:
        ad = self.tema_secici.currentData()
        if ad == self.tema.ad:
            return
        self.tema = tema_al(ad)
        self._temayi_uygula()

    def _temayi_uygula(self) -> None:
        """Tema stil sayfasını ve rol bazlı stilleri uygular (yalnız `tema_yonet` iken).

        Stil sayfası UYGULAMA genelinde verilir; böylece QMessageBox gibi ayrı
        üst seviye pencereler de temalı görünür. Birleşik pencerede tema dönen
        bobin sekmesinden gelir; renkler `renkleri_uygula` ile boyanır.
        """
        self.kip_etiketi.setStyleSheet(self.tema.kip_stili(self.kfg.genel.kip == "canli"))
        if self.tema_yonet:
            uygulama = QApplication.instance()
            if uygulama is not None:
                uygulama.setStyleSheet(self.tema.stil_sayfasi())
            self.deneme_etiketi.setStyleSheet(self.tema.deneme_stili())
            self.eylem_etiketi.setStyleSheet(self.tema.eylem_stili())
            self.yorum_etiketi.setStyleSheet(self.tema.yorum_stili())
            self.izleme_etiketi.setStyleSheet(self.tema.sonuk_stili())
            self.durdur_dugmesi.setStyleSheet(self.tema.durdur_stili())
            for etiket in (*self.sutun_basliklari, *self.metrik_basliklari):
                etiket.setStyleSheet(self.tema.sonuk_stili())
            for baslik, zorunlu in self.satir_basliklari.values():
                baslik.setStyleSheet(
                    self.tema.zorunlu_stili() if zorunlu else self.tema.sonuk_stili()
                )
            for etiket in self.turetilen_etiketleri.values():
                etiket.setStyleSheet(self.tema.sonuk_stili())
        self.renkleri_uygula()

    def _dugmeleri_kur(self) -> QWidget:
        """Çalışma düğmeleri: sol tarafta iş akışı, en sağda (ayrık) DURDUR."""
        kutu = QWidget()
        duzen = QHBoxLayout(kutu)
        duzen.setContentsMargins(0, 0, 0, 0)
        self.onayla_dugmesi = QPushButton("Onayla")
        self.onayla_dugmesi.setObjectName("birincil")
        self.onayla_dugmesi.setMinimumHeight(40)
        self.onayla_dugmesi.setMinimumWidth(180)
        self.onayla_dugmesi.clicked.connect(self._onayla)
        self.tekrarla_dugmesi = QPushButton("Bu noktayı tekrarla")
        self.tekrarla_dugmesi.clicked.connect(self._noktayi_tekrarla)
        self.arka_plan_atla_dugmesi = QPushButton("Arka planı atla")
        self.arka_plan_atla_dugmesi.clicked.connect(self._arka_plani_atla)
        self.duraklat_dugmesi = QPushButton("Duraklat")
        self.duraklat_dugmesi.clicked.connect(self._duraklat_devam)
        self.durdur_dugmesi = QPushButton("DURDUR ve akımları sıfırla")
        self.durdur_dugmesi.setObjectName("tehlike")
        self.durdur_dugmesi.setMinimumHeight(40)
        self.durdur_dugmesi.clicked.connect(self._durdur)
        for dugme in (self.onayla_dugmesi, self.tekrarla_dugmesi, self.arka_plan_atla_dugmesi,
                      self.duraklat_dugmesi):
            duzen.addWidget(dugme)
        duzen.addStretch(1)
        duzen.addWidget(self.durdur_dugmesi)
        return kutu

    def _rutin_dugmelerini_kur(self) -> QWidget:
        """Kalite kontrol rutinleri: ender kullanıldığı için katlanır bölümde."""
        icerik = QWidget()
        duzen = QHBoxLayout(icerik)
        duzen.setContentsMargins(0, 0, 0, 0)
        self.tekrarlanabilirlik_dugmesi = QPushButton("Tekrarlanabilirlik")
        self.tekrarlanabilirlik_dugmesi.clicked.connect(
            lambda: self._rutin_calistir(self.akis.tekrarlanabilirlik_rutinini_kuyrukla)
        )
        self.polarite_dugmesi = QPushButton("Polarite doğrulaması")
        self.polarite_dugmesi.clicked.connect(
            lambda: self._rutin_calistir(self.akis.polarite_rutinini_kuyrukla)
        )
        self.modulator_dugmesi = QPushButton("Modülatör karşılaştırması")
        self.modulator_dugmesi.clicked.connect(
            lambda: self._rutin_calistir(self.akis.modulator_rutinini_kuyrukla)
        )
        self.ozet_dugmesi = QPushButton("Özeti yaz")
        self.ozet_dugmesi.clicked.connect(self._ozeti_yaz)
        for dugme in (self.tekrarlanabilirlik_dugmesi, self.polarite_dugmesi,
                      self.modulator_dugmesi, self.ozet_dugmesi):
            duzen.addWidget(dugme)
        self.rutin_bolumu = KatlanirBolum("Rutinler (kalite kontrol) ve özet", icerik)
        return self.rutin_bolumu

    # ------------------------------------------------------------------
    # Renkler
    # ------------------------------------------------------------------
    def _renk(self, ad: str) -> str:
        if self.tema_yonet and self.tema.monokrom:
            return self.tema.parlak  # monokrom temada renk yok; parlaklık kademesi
        if self.renk_kaynagi is not None:
            try:
                return self.renk_kaynagi(ad)
            except Exception:  # noqa: BLE001 - renk alınamazsa varsayılan
                pass
        return VARSAYILAN_RENKLER.get(ad, VARSAYILAN_RENKLER["yazi"])

    def renkleri_uygula(self) -> None:
        """Duruma bağlı renkleri (iyi/uyarı/kötü) güncel temaya göre boyar. Dönen bobin
        sekmesinde tema değişince birleşik pencere bunu çağırır."""
        for anahtar, etiket in self.metrik_degerleri.items():
            renk = self._renk(self._seviyeler.get(anahtar, "yazi"))
            etiket.setStyleSheet(f"font-size: 22pt; font-weight: bold; font-family: monospace; color: {renk};")
        genel = self._seviyeler.get("genel", "yazi")
        self.sonuc_etiketi.setStyleSheet(f"color: {self._renk(genel)}; font-weight: bold;")
        self.adim_etiketi.setStyleSheet(
            f"color: {self._renk('kotu')};" if self._seviyeler.get("baslik") == "kotu" else "")
        self.kalibrasyon_uyari_etiketi.setStyleSheet(f"color: {self._renk('uyari')};")
        if not self.tema_yonet:
            soluk = f"color: {self._renk('soluk')};"
            for etiket in (*self.sutun_basliklari, *self.metrik_basliklari, self.akim_baslik,
                           self.kunye_etiketi, self.izleme_etiketi, self.arka_plan_etiketi):
                etiket.setStyleSheet(soluk)
            for etiket in self.turetilen_etiketleri.values():
                etiket.setStyleSheet(soluk)
            for baslik, _ in self.satir_basliklari.values():
                baslik.setStyleSheet(soluk)
            self.yorum_etiketi.setStyleSheet(f"color: {self._renk('uyari')};")
            self.eylem_etiketi.setStyleSheet(f"color: {self._renk('vurgu')}; font-size: 11pt;")

    # ==================================================================
    # Alanlar
    # ==================================================================
    def _alan_basliklarini_yenile(self) -> None:
        for n, (birinci, ikinci) in self.alan_basliklari.items():
            if self.bicim == "genlik_faz":
                birim = self.kfg.harmonikler.birim
                faz_birimi = "derece" if self.kfg.harmonikler.faz_birimi == "derece" else "rad"
                birinci.setText(f"|C{n}| ({birim}):")
                ikinci.setText(f"faz ({faz_birimi}):")
            else:
                birim = self.kfg.harmonikler.birim
                birinci.setText(f"B{n} ({birim}):")
                ikinci.setText(f"A{n} ({birim}):")

    def _bicim_degisti(self) -> None:
        yeni = self.bicim_secici.currentData()
        if yeni == self.bicim:
            return
        # Alanlar doluysa biçimi değiştirirken değerleri çevir.
        mevcut = self._alanlari_oku()
        cevrilebilir = True
        try:
            olcum = alanlardan_olcum(
                mevcut,
                self.akis.konvansiyon,
                self.bicim,
                zorunlu=self.kfg.harmonikler.zorunlu_harmonikler,
                opsiyonel=self.kfg.harmonikler.opsiyonel_harmonikler,
            )
        except ValueError:
            # AlanHatasi (boş/sayı değil) ya da HarmonikHatasi (örneğin negatif
            # genlik): ikisi de ValueError türevidir.
            cevrilebilir = False
        self.bicim = yeni
        self._alan_basliklarini_yenile()
        if cevrilebilir:
            self._alanlari_doldur(olcumden_alanlar(olcum, self.akis.konvansiyon, self.bicim))
        else:
            self._turetilenleri_yenile()

    def _alanlari_oku(self) -> AlanGirisi:
        alanlar: dict[str, str] = {}
        for n, (birinci, ikinci) in self.alan_kutulari.items():
            if self.bicim == "genlik_faz":
                alanlar[f"C{n}_genlik"] = birinci.text()
                alanlar[f"C{n}_faz"] = ikinci.text()
            else:
                alanlar[f"B{n}"] = birinci.text()
                alanlar[f"A{n}"] = ikinci.text()
        return AlanGirisi(alanlar=alanlar, mutlak_gradyen_T_m=self.mutlak_gradyen_kutusu.text())

    def _alanlari_doldur(self, giris: AlanGirisi) -> None:
        """Alanları doldurur.

        Doldurma sırasında sinyaller BLOKLANIR: aksi halde yarım doldurulmuş
        alanlar (örneğin biçim değişiminde hâlâ eski biçimdeki değerler) yeni
        biçimde yorumlanmaya çalışılır ve geçici, anlamsız hatalar üretir.
        """
        kutular = [k for cift in self.alan_kutulari.values() for k in cift]
        kutular.append(self.mutlak_gradyen_kutusu)
        for kutu in kutular:
            kutu.blockSignals(True)
        try:
            for n, (birinci, ikinci) in self.alan_kutulari.items():
                if self.bicim == "genlik_faz":
                    birinci.setText(giris.alanlar.get(f"C{n}_genlik", ""))
                    ikinci.setText(giris.alanlar.get(f"C{n}_faz", ""))
                else:
                    birinci.setText(giris.alanlar.get(f"B{n}", ""))
                    ikinci.setText(giris.alanlar.get(f"A{n}", ""))
            if giris.mutlak_gradyen_T_m:
                self.mutlak_gradyen_kutusu.setText(giris.mutlak_gradyen_T_m)
        finally:
            for kutu in kutular:
                kutu.blockSignals(False)
        self._turetilenleri_yenile()

    def _alanlari_temizle(self) -> None:
        for birinci, ikinci in self.alan_kutulari.values():
            birinci.clear()
            ikinci.clear()
        for etiket in self.turetilen_etiketleri.values():
            etiket.setText("")

    def _turetilenleri_yenile(self) -> None:
        """Girilen değerlerin türetilmiş B_n/A_n (ya da genlik/faz) karşılığını gösterir."""
        giris = self._alanlari_oku()
        for n in self.alan_kutulari:
            etiket = self.turetilen_etiketleri[n]
            if not giris.doldurulmus_mu(n, self.bicim):
                etiket.setText("")
                continue
            try:
                tek_alan = AlanGirisi(alanlar=giris.alanlar)
                olcum = alanlardan_olcum(
                    tek_alan, self.akis.konvansiyon, self.bicim, zorunlu=(n,), opsiyonel=()
                )
            except ValueError:
                etiket.setText("(geçersiz)")
                continue
            c_n = olcum.bilesen(n)
            if self.bicim == "genlik_faz":
                b_n, a_n = self.akis.konvansiyon.normal_skewe(c_n)
                etiket.setText(f"->  B{n} = {b_n:.6g}   A{n} = {a_n:.6g}")
            else:
                genlik, faz = self.akis.konvansiyon.genlik_faza(c_n, n)
                etiket.setText(f"->  |C{n}| = {genlik:.6g}   faz = {faz:.4f}")

        self._yorumu_yenile(giris)

    def _yorumu_yenile(self, giris: AlanGirisi) -> None:
        """Girişin fiziksel karşılığını (merkez ve g) canlı gösterir."""
        if self.akis.bekleme is Bekleme.ARKA_PLAN_GIRISI:
            self.yorum_etiketi.setVisible(True)
            self.yorum_etiketi.setText(
                "Bu giriş ARKA PLAN olarak kaydedilecek (akımlar sıfırda, "
                "ölçümlerden kompleks olarak çıkarılacak)."
            )
            return
        if self.akis.bekleme is not Bekleme.OLCUM_GIRISI:
            self.yorum_etiketi.setText("")
            self.yorum_etiketi.setVisible(False)
            return
        self.yorum_etiketi.setVisible(True)
        eksikler = [
            n for n in self.kfg.harmonikler.zorunlu_harmonikler
            if not giris.doldurulmus_mu(n, self.bicim)
        ]
        if eksikler:
            self.yorum_etiketi.setText(
                "Zorunlu alanlar bekleniyor: " + ", ".join(f"n = {n}" for n in eksikler)
            )
            return
        try:
            olcum = alanlardan_olcum(
                giris,
                self.akis.konvansiyon,
                self.bicim,
                zorunlu=self.kfg.harmonikler.zorunlu_harmonikler,
                opsiyonel=self.kfg.harmonikler.opsiyonel_harmonikler,
            )
            net = self.akis.konvansiyon.arka_plan_cikar(olcum, self.akis.son_arka_plan)
            y = self.akis.konvansiyon.kontrol_vektoru(net, self.akis.gradyen_hedefi())
        except Exception as hata:
            self.yorum_etiketi.setText(f"Bu giriş yorumlanamıyor: {hata}")
            return
        self.yorum_etiketi.setText(f"Bu giriş şu anlama geliyor:   {y}")

    # ==================================================================
    # Panel yenileme
    # ==================================================================
    @staticmethod
    def _um_metni(deger_um: float) -> str:
        """Mikrometre; 1 mm'yi aşan (kalibrasyon noktaları) değerler mm olarak."""
        return f"{deger_um / 1000:+.2f} mm" if abs(deger_um) >= 1000 else f"{deger_um:+.1f} µm"

    def _paneli_yenile(self) -> None:
        panel = self.akis.durum_paneli()
        # "Adım n / toplam" yalnızca kalibrasyonda doğru: toplam kalibrasyon
        # noktalarının tahminidir, düzeltme iterasyonları onu aşar (12/14 gibi
        # görünüp bitmemiş sanılırdı). Düzeltmede iterasyon sayısı, bitince açık bir sonuç gösterilir.
        max_it = self.kfg.duzeltme.max_iterasyon
        baslik_kotu = False
        if self.akis.bitti_mi():
            if self.akis.faz is not Faz.TAMAMLANDI:
                durum = "DURDURULDU"
            elif self.akis.yakinsadi is False:
                durum = "TOLERANS DIŞINDA BİTTİ"
            else:
                durum = "TAMAMLANDI (tolerans içinde)"
            baslik_kotu = self.akis.faz is not Faz.TAMAMLANDI or self.akis.yakinsadi is False
            self.adim_etiketi.setText(
                f"{durum} — {panel['iterasyon']} düzeltme iterasyonu, toplam {panel['adim_no']} ölçüm noktası"
            )
            self.ilerleme.setRange(0, 1)
            self.ilerleme.setValue(1)
        elif self.akis.faz is Faz.KALIBRASYON:
            self.adim_etiketi.setText(
                f"Kalibrasyon: nokta {panel['adim_no']} / {panel['toplam_adim']}"
                + (f"  -  {panel['etiket']}" if panel["etiket"] else "")
            )
            self.ilerleme.setRange(0, max(panel["toplam_adim"], 1))
            self.ilerleme.setValue(min(panel["adim_no"], max(panel["toplam_adim"], 1)))
        elif self.akis.faz is Faz.YON_DOGRULAMA:
            self.adim_etiketi.setText(
                "Yön doğrulama (kayıtlı kalibrasyon bu oturuma uyarlanıyor)"
                + (f"  -  {panel['etiket']}" if panel["etiket"] else "")
            )
            self.ilerleme.setRange(0, 2 + max_it)
            self.ilerleme.setValue(min(panel["adim_no"], 2 + max_it))
        else:
            self.adim_etiketi.setText(
                f"Düzeltme: iterasyon {panel['iterasyon']} / en fazla {max_it}"
                + (f"  -  {panel['etiket']}" if panel["etiket"] else "")
                + f"   (faz: {panel['faz']})"
            )
            self.ilerleme.setRange(0, max(max_it, 1))
            self.ilerleme.setValue(min(panel["iterasyon"], max(max_it, 1)))
        self._seviyeler["baslik"] = "kotu" if baslik_kotu else "yazi"

        # Ölçüm dönen bobinden kendiliğinden geliyorsa "ölçümü alın ve girin" yanıltıcı
        otomatik_olcum = self.otomatik_kaynak_etiketi is not None and not self.deneme_kipi
        if otomatik_olcum and self.akis.bekleme is Bekleme.ARKA_PLAN_GIRISI:
            self.eylem_etiketi.setText("Arka plan ölçülüyor (akımlar sıfırda)…")
        elif otomatik_olcum and self.akis.bekleme is Bekleme.OLCUM_GIRISI:
            self.eylem_etiketi.setText("Ölçülüyor…")
        else:
            self.eylem_etiketi.setText("Sonraki eylem: " + panel["sonraki_eylem"])
        self._gecmisi_guncelle()

        nominal = self.kfg.miknatis.nominal_akim_A
        for i, (ayar_e, olculen_e, asimetri_e) in enumerate(self.akim_etiketleri):
            ayar = panel["ayar_akimlari_A"][i]
            olculen = panel["olculen_akimlar_A"][i]
            ayar_e.setText(f"{ayar:.4f}")
            olculen_e.setText(f"{olculen:.4f}")
            if abs(ayar) < 1e-9:
                asimetri_e.setText("(sıfır)")
            else:
                asimetri_e.setText(f"{(ayar - nominal) / nominal * 100:+.3f} %")

        y = self.akis.son_y
        tol = self.kfg.duzeltme.merkez_toleransi_um
        g_tol = self.kfg.duzeltme.g_toleransi
        if y is None:
            for etiket in self.metrik_degerleri.values():
                etiket.setText("—")
            self.sonuc_etiketi.setText("Henüz işlenmiş bir ölçüm yok.")
            self._seviyeler.update(x="soluk", y="soluk", g="soluk", genel="soluk")
        else:
            x_um, y_um = y.x_c * 1e6, y.y_c * 1e6
            x_ok, y_ok, g_ok = abs(x_um) <= tol, abs(y_um) <= tol, abs(y.g) <= g_tol
            self.metrik_degerleri["x"].setText(self._um_metni(x_um))
            self.metrik_degerleri["y"].setText(self._um_metni(y_um))
            self.metrik_degerleri["g"].setText(f"{y.g:+.5f}")
            self._seviyeler.update(x="iyi" if x_ok else "uyari", y="iyi" if y_ok else "uyari",
                                   g="iyi" if g_ok else "uyari")
            self._seviyeler["genel"] = "iyi" if (x_ok and y_ok and g_ok) else "uyari"
            isaret = lambda ok: "✓" if ok else "✗"  # noqa: E731
            self.sonuc_etiketi.setText(
                f"x_c {isaret(x_ok)}   y_c {isaret(y_ok)}   g {isaret(g_ok)}"
                f"     tolerans: merkez {tol:g} µm, g {g_tol:g}")
        if self.akis.son_arka_plan is not None:
            c1 = self.akis.son_arka_plan.bilesenler.get(1, 0j)
            tazelik = "bu adımda taze" if panel["arka_plan_taze"] else "önceki adımdan"
            self.arka_plan_etiketi.setText(
                f"Son arka plan: B_1 = {c1.real:.4g}, A_1 = {c1.imag:.4g} "
                f"({self.kfg.harmonikler.birim}) - {tazelik}"
            )
        izleme = getattr(self.akis, "son_izleme", None)
        if izleme is None:
            self.izleme_etiketi.setVisible(False)
        else:
            self.izleme_etiketi.setVisible(True)
            parcalar = []
            # Bobin çerçevesinde: enkoder sıfırı her oturumda keyfi olduğu için
            # bunlar yerçekimine göre skew/roll DEĞİL (18 Kasım).
            if izleme.sq_over_g is not None:
                parcalar.append(f"a2/b2 = {izleme.sq_over_g:+.5f}")
            if izleme.roll_mrad is not None:
                parcalar.append(f"kuadrupol açısı = {izleme.roll_mrad:+.3f} mrad")
            for ad in ("b3", "a3", "b4", "a4"):
                deger = getattr(izleme, ad)
                if deger is not None:
                    parcalar.append(f"{ad} = {deger:.4g}")
            self.izleme_etiketi.setText("İzleme (bobin çerçevesinde, yerçekimine göre değil):  "
                                        + "   ".join(parcalar))
        if self.akis.son_arka_plan is None:
            self.arka_plan_etiketi.setText("Henüz arka plan ölçümü girilmedi.")

        kal = self.akis.kalibrasyon
        if kal is not None and kal.supheli:
            self.kalibrasyon_uyari_etiketi.setText(
                "⚠ Kalibrasyon şüpheli: düzeltme adımları hedefi aşabilir"
                f" ({len(kal.supheli_nedenleri)} neden; ayrıntı için üzerine gelin)")
            self.kalibrasyon_uyari_etiketi.setToolTip("\n".join("• " + n for n in kal.supheli_nedenleri))
            self.kalibrasyon_uyari_etiketi.setVisible(True)
        else:
            self.kalibrasyon_uyari_etiketi.setVisible(False)

        if self.akis.bekleyen_oneri is not None:
            self.oneri_metni.setPlainText(self.akis.bekleyen_oneri.ozet_metni(nominal))
            # Onay beklenirken karar metni görünür olmalı (otomatik onayda gerek yok)
            otomatik = self.otomatik_onay_mi is not None and self.otomatik_onay_mi()
            if self.akis.bekleme is Bekleme.DUZELTME_ONAYI and not otomatik \
                    and not self.ayrinti_bolumu.acik_mi():
                self.ayrinti_bolumu.ac(True)
                self._ayrinti_otomatik_acildi = True
        elif self.akis.rutin_sonuclari:
            son = self.akis.rutin_sonuclari[-1]
            self.oneri_metni.setPlainText(f"[{son.ad}]\n{son.metin}")
        elif self.akis.kalibrasyon is not None and self.akis.faz is not Faz.KALIBRASYON:
            self.oneri_metni.setPlainText(self.akis.kalibrasyon.ozet_metni())
        self.oneri_metni.setVisible(bool(self.oneri_metni.toPlainText().strip()))
        # Onay verildi: kendiliğinden açılan bölüm yeniden kapanır (kullanıcının açtığına dokunulmaz)
        if self._ayrinti_otomatik_acildi and self.akis.bekleme is not Bekleme.DUZELTME_ONAYI:
            self.ayrinti_bolumu.ac(False)
            self._ayrinti_otomatik_acildi = False

        self.renkleri_uygula()
        self._dugmeleri_guncelle()
        if self._otomatik_doldur and self.akis.bekleme in (
            Bekleme.ARKA_PLAN_GIRISI,
            Bekleme.OLCUM_GIRISI,
        ):
            self._simulatorden_doldur()

    def _dugmeleri_guncelle(self) -> None:
        bekleme = self.akis.bekleme
        bitti = self.akis.bitti_mi()
        olcum_bekleniyor = bekleme in (Bekleme.ARKA_PLAN_GIRISI, Bekleme.OLCUM_GIRISI)
        self.onayla_dugmesi.setEnabled(
            not self._mesgul
            and not bitti
            and bekleme
            in (
                Bekleme.ARKA_PLAN_GIRISI,
                Bekleme.OLCUM_GIRISI,
                Bekleme.DUZELTME_ONAYI,
                Bekleme.KULLANICI_EYLEMI,
            )
        )
        if bekleme is Bekleme.DUZELTME_ONAYI:
            self.onayla_dugmesi.setText("Önerilen akımları UYGULA")
        elif bekleme is Bekleme.KULLANICI_EYLEMI:
            self.onayla_dugmesi.setText("Eylemi yaptım, devam")
        else:
            self.onayla_dugmesi.setText("Onayla")
        self.tekrarla_dugmesi.setEnabled(not self._mesgul and olcum_bekleniyor)
        self.arka_plan_atla_dugmesi.setEnabled(
            not self._mesgul
            and bekleme is Bekleme.ARKA_PLAN_GIRISI
            and self.akis.son_arka_plan is not None
        )
        self.duraklat_dugmesi.setEnabled(not self._mesgul and not bitti)
        self.duraklat_dugmesi.setText(
            "Devam" if bekleme is Bekleme.DURAKLATILDI else "Duraklat"
        )
        self.durdur_dugmesi.setEnabled(not self._mesgul and not bitti)
        for dugme in (
            self.tekrarlanabilirlik_dugmesi,
            self.polarite_dugmesi,
            self.modulator_dugmesi,
        ):
            dugme.setEnabled(not self._mesgul and bekleme is Bekleme.YOK)

    # ==================================================================
    # Eylemler
    # ==================================================================
    def _mesgul_calistir(self, islev: Any, *args: Any) -> None:
        """Donanım işlemi içeren bir eylemi meşgul bayrağıyla çalıştırır."""
        if self._mesgul:
            return
        self._mesgul = True
        self._dugmeleri_guncelle()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            islev(*args)
        except Exception as hata:  # pragma: no cover - arayüz hata yolu
            self._hatayi_isle(hata)
        finally:
            QApplication.restoreOverrideCursor()
            self._mesgul = False
            self._paneli_yenile()

    def _onayla(self) -> None:
        bekleme = self.akis.bekleme
        if bekleme is Bekleme.DUZELTME_ONAYI:
            self._mesgul_calistir(self.akis.duzeltmeyi_onayla)
            return
        if bekleme is Bekleme.KULLANICI_EYLEMI:
            self._mesgul_calistir(self.akis.kullanici_eylemini_onayla)
            return
        if bekleme not in (Bekleme.ARKA_PLAN_GIRISI, Bekleme.OLCUM_GIRISI):
            return

        try:
            olcum = alanlardan_olcum(
                self._alanlari_oku(),
                self.akis.konvansiyon,
                self.bicim,
                zorunlu=self.kfg.harmonikler.zorunlu_harmonikler,
                opsiyonel=self.kfg.harmonikler.opsiyonel_harmonikler,
            )
        except AlanHatasi as hata:
            QMessageBox.warning(self, "Geçersiz giriş", str(hata))
            return

        dogrulama = self.akis.olcum_dogrula(olcum)
        if dogrulama.onay_gerekli:
            if self.otomatik_kaynak_etiketi is not None:
                # Ölçüm dönen bobinden geldi: yazım hatası olamaz
                soru = (
                    "\n\nÖlçüm otomatik geldiği için bu bir yazım hatası değil: kalibrasyon bu adımı "
                    "iyi öngöremedi (düzeltme hedefi aşmış, kalibrasyon bu bölgede geçersiz ya da düzen "
                    "sürükleniyor olabilir). Tekrar ederse yeniden kalibrasyon düşünün.\n\n"
                    "Ölçüm kabul edilsin mi? (Hayır: uygulanmaz; 'Bu noktayı tekrarla' ile yeniden ölçülebilir.)"
                )
            else:
                soru = "\n\nGirdiğiniz değer doğru mu? (Elle girişte en olası neden yazım hatasıdır.)"
            yanit = QMessageBox.question(
                self,
                "Ölçüm beklenenden sapıyor",
                dogrulama.metin() + soru,
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if yanit != QMessageBox.Yes:
                return

        self._mesgul_calistir(self._olcumu_gonder, olcum)

    def otomatik_adim(self) -> bool:
        """Otomatik kip (birleşik pencere): bekleyen adımı onaylar, pencere AÇMADAN.

        Ölçüm alanları otomatik kaynaktan doluysa ölçümü gönderir; düzeltme
        önerisini uygular. Ölçümler elle yazılmadığı için "olası yazım hatası"
        uyarısı (`./merkezle otomatik`'teki gibi) kabul edilir ve nota yazılır.
        Kullanıcı eylemi (röle, modülatör) ve duraklatma kullanıcıya bırakılır.
        Döner: bir adım atıldı mı."""
        if self._mesgul or self.akis.bitti_mi():
            return False
        bekleme = self.akis.bekleme
        if bekleme is Bekleme.DUZELTME_ONAYI:
            self._mesgul_calistir(self.akis.duzeltmeyi_onayla)
            return True
        if bekleme not in (Bekleme.ARKA_PLAN_GIRISI, Bekleme.OLCUM_GIRISI):
            return False
        try:
            olcum = alanlardan_olcum(
                self._alanlari_oku(),
                self.akis.konvansiyon,
                self.bicim,
                zorunlu=self.kfg.harmonikler.zorunlu_harmonikler,
                opsiyonel=self.kfg.harmonikler.opsiyonel_harmonikler,
            )
        except AlanHatasi:
            return False  # alanlar henüz dolmadı (ölçüm bekleniyor)
        dogrulama = self.akis.olcum_dogrula(olcum)
        if dogrulama.onay_gerekli:
            self.akis.notlar.append("Otomatik kip, doğrulama uyarısı kabul edildi: " + dogrulama.metin())
        self._mesgul_calistir(self._olcumu_gonder, olcum)
        return True

    def _olcumu_gonder(self, olcum: HarmonikOlcumu) -> None:
        self.akis.olcum_gonder(olcum)
        self._alanlari_temizle()

    def _noktayi_tekrarla(self) -> None:
        self._alanlari_temizle()
        self._mesgul_calistir(self.akis.noktayi_tekrarla)

    def _arka_plani_atla(self) -> None:
        self._mesgul_calistir(self.akis.arka_plani_atla)

    def _duraklat_devam(self) -> None:
        if self.akis.bekleme is Bekleme.DURAKLATILDI:
            self.akis.devam_et()
        else:
            self.akis.duraklat()
        self._paneli_yenile()

    def _durdur(self) -> None:
        yanit = QMessageBox.question(
            self,
            "Durdur",
            "Akış durdurulacak ve dört akım rampa ile sıfıra indirilecek. Emin misiniz?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if yanit != QMessageBox.Yes:
            return
        self._mesgul_calistir(self.akis.durdur, "kullanıcı durdurdu")

    def _rutin_calistir(self, kuyruklayici: Any) -> None:
        self._mesgul_calistir(kuyruklayici)

    def _ozeti_yaz(self) -> None:
        try:
            yol = self.akis.ozeti_yaz()
        except Exception as hata:  # pragma: no cover
            self._hatayi_isle(hata)
            return
        QMessageBox.information(self, "Özet yazıldı", f"Özet dosyası:\n{yol}")

    def _simulatorden_doldur(self) -> None:
        """Alanları otomatik kaynaktan (simülatör ya da `DosyaGirisi`) doldurur.

        Kaynak `DosyaGirisi` ise bu çağrı, veri gelene kadar (yoklama +
        zaman aşımı ile) BLOKE olabilir; bu yüzden yalnızca kullanıcı
        düğmeye bastığında ya da bekleme başladığında çağrılır.
        """
        kaynak = self.akis.olcum_kaynagi
        istek = self.akis.mevcut_istek
        if not isinstance(kaynak, (SimulatorGirisi, DosyaGirisi)) or istek is None:
            return
        try:
            olcum = kaynak.olcum_al(istek)
        except Exception as hata:  # pragma: no cover - dosya kaynağı hata yolu
            self._hatayi_isle(hata)
            return
        self._alanlari_doldur(olcumden_alanlar(olcum, self.akis.konvansiyon, self.bicim))

    # ==================================================================
    # Güvenlik: hata ve kapanış
    # ==================================================================
    def _hatayi_isle(self, hata: BaseException) -> None:
        """Beklenmeyen hatada akımları rampa ile sıfıra indirir ve bildirir."""
        izleme = "".join(traceback.format_exception_only(type(hata), hata)).strip()
        try:
            self.akis.kaynaklar.acil_sifirla()
        finally:
            QMessageBox.critical(
                self,
                "Hata",
                f"Beklenmeyen hata oluştu; akımlar rampa ile sıfıra indirildi.\n\n{izleme}",
            )

    def closeEvent(self, olay: Any) -> None:  # noqa: N802 (Qt adlandırması)
        """Pencere kapanırsa akımları güvenli biçimde sıfıra indirir."""
        try:
            if not self.akis.bitti_mi():
                self.akis.durdur("pencere kapatıldı")
            self.akis.kaynaklar.guvenli_kapat()
            self.akis.ozeti_yaz()
        except Exception:  # pragma: no cover - kapanış yolu
            try:
                self.akis.kaynaklar.acil_sifirla()
            except Exception:
                pass
        olay.accept()
