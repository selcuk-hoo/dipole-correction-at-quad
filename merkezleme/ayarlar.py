"""Ayarlar sekmesi: geçerli değerler, hangi dosyadan geldikleri ve oturum içi değişiklikler.

Ayarlar iki gruba ayrılır:
  * Çalıştırmaya özel olanlar (nominal akım, tolerans, kalibrasyon seçimi) "Merkezleme"
    sekmesindeki "Yeni merkezleme" kartında kalır: "Merkezlemeyi başlat"tan hemen önce
    verilen kararlardır.
  * Kalıcı sistem ayarları burada. Değişiklik varsayılan olarak yalnız bu oturum için
    geçerlidir; "Kalıcı yap" ilgili YAML satırını yorumlarını koruyarak günceller.
    Güvenlik sınırları ve donanım adresleri yalnızca gösterilir (dosyadan değişir).
"""
from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)


def yaml_degeri_yaz(dosya: Path, anahtar: str, deger: Any) -> None:
    """`anahtar: eski  # yorum` satırındaki değeri `deger` ile değiştirir; yorum ve girinti kalır.

    Anahtar dosyada tam olarak bir satırda geçmiyorsa ValueError (belirsiz yazılmaz)."""
    metin = dosya.read_text(encoding="utf-8")
    desen = re.compile(
        r"^(?P<bas>[ \t]*" + re.escape(anahtar) + r"[ \t]*:[ \t]*)(?P<deger>[^#\s][^#\n]*?)"
        r"(?P<bosluk>[ \t]*)(?P<yorum>#[^\n]*)?$", re.MULTILINE)
    eslesme = list(desen.finditer(metin))
    if len(eslesme) != 1:
        raise ValueError(f"'{anahtar}' {dosya.name} içinde {len(eslesme)} satırda geçiyor (1 olmalı)")
    m = eslesme[0]
    if isinstance(deger, bool):
        yeni = "true" if deger else "false"
    elif isinstance(deger, int):
        yeni = str(deger)
    elif isinstance(deger, float):
        yeni = repr(deger)
    else:
        yeni = str(deger)
    bosluk = m["bosluk"] or ("  " if m["yorum"] else "")
    satir = m["bas"] + yeni + (bosluk + m["yorum"] if m["yorum"] else "")
    dosya.write_text(metin[:m.start()] + satir + metin[m.end():], encoding="utf-8")


@dataclass
class AyarSatiri:
    """Arayüzde değiştirilebilen bir ayar."""

    ad: str
    widget: QWidget
    oku: Callable[[], Any]
    yaz: Callable[[Any], None]            # widget'a değer yazar (sinyalsiz)
    dosya_degeri: Any
    kaynak: str                            # "dosya · anahtar" ya da "yalnız oturum"
    kalici: Callable[[Any], None] | None   # YAML'a yazar; None: kalıcı yapılamaz
    durum: QLabel | None = None
    kilitli_olabilir: bool = False

    def degisti_mi(self) -> bool:
        a, b = self.oku(), self.dosya_degeri
        return abs(float(a) - float(b)) > 1e-9 if isinstance(a, (int, float)) and not isinstance(a, bool) \
            else a != b


class AyarlarSekmesi(QWidget):
    """Geçerli değerler, kaynakları ve oturum içi değişiklikler."""

    def __init__(self, bobin: Any, merkezleme: Any, kfg_yolu: Path | None = None,
                 kararlilik: Any = None) -> None:
        super().__init__()
        self.bobin, self.merkezleme, self.kararlilik = bobin, merkezleme, kararlilik
        self.kfg_yolu = Path(kfg_yolu) if kfg_yolu else None
        self.satirlar: list[AyarSatiri] = []
        self._kaynak_etiketleri: list[QLabel] = []

        kok = QVBoxLayout(self)
        kok.setContentsMargins(0, 0, 0, 0)
        kaydirma = QScrollArea()
        kaydirma.setWidgetResizable(True)
        kaydirma.setFrameShape(QFrame.NoFrame)
        kok.addWidget(kaydirma)
        sayfa = QWidget()
        kaydirma.setWidget(sayfa)
        dis = QHBoxLayout(sayfa)
        dis.setContentsMargins(8, 20, 8, 8)
        sutun = QVBoxLayout()
        sutun.setSpacing(12)
        icerik = QWidget()
        icerik.setMaximumWidth(860)
        icerik.setMinimumWidth(640)
        icerik.setLayout(sutun)
        dis.addStretch(1)
        dis.addWidget(icerik, 0, Qt.AlignTop)
        dis.addStretch(1)

        self.kilit_notu = QLabel("Merkezleme sürerken ölçüm ayarları kilitli; bitince ya da "
                                 "'Yeni çalıştırma'dan sonra değiştirilebilir.")
        self.kilit_notu.setWordWrap(True)
        self.kilit_notu.setVisible(False)
        sutun.addWidget(self.kilit_notu)

        self._ayarlari_kur(sutun)
        self._salt_okunur_kur(sutun)

        alt = QHBoxLayout()
        self.kalici_dugmesi = QPushButton("Kalıcı yap")
        self.kalici_dugmesi.setObjectName("birincil")
        self.kalici_dugmesi.setToolTip("Değişen ayarları ilgili YAML dosyasına yazar (yorumlar korunur).")
        self.kalici_dugmesi.clicked.connect(self.kalici_yap)
        self.geri_dugmesi = QPushButton("Dosya değerlerine dön")
        self.geri_dugmesi.clicked.connect(self.dosya_degerlerine_don)
        self.durum_etiketi = QLabel("")
        alt.addWidget(self.kalici_dugmesi)
        alt.addWidget(self.geri_dugmesi)
        alt.addWidget(self.durum_etiketi, 1)
        sutun.addLayout(alt)
        sutun.addStretch(1)

        self.zamanlayici = QTimer(self)
        self.zamanlayici.timeout.connect(self.yenile)
        self.zamanlayici.start(500)
        self.yenile()

    # ------------------------------------------------------------------
    def _kart(self, baslik: str, sutun: QVBoxLayout) -> QGridLayout:
        kutu = QGroupBox(baslik)
        izgara = QGridLayout(kutu)
        izgara.setHorizontalSpacing(14)
        izgara.setVerticalSpacing(8)
        izgara.setColumnMinimumWidth(0, 210)  # kartlar arasında sütunlar hizalı
        izgara.setColumnMinimumWidth(1, 170)
        izgara.setColumnMinimumWidth(2, 140)
        izgara.setColumnStretch(3, 1)
        sutun.addWidget(kutu)
        return izgara

    def _satir_ekle(self, izgara: QGridLayout, satir: AyarSatiri) -> None:
        n = izgara.rowCount()
        izgara.addWidget(QLabel(satir.ad), n, 0)
        if isinstance(satir.widget, QCheckBox):  # uzun yazı: durum sütununa taşar, işaret gösterilmez
            izgara.addWidget(satir.widget, n, 1, 1, 2)
        else:
            if isinstance(satir.widget, (QSpinBox, QDoubleSpinBox, QComboBox)):
                satir.widget.setFixedWidth(150)
            izgara.addWidget(satir.widget, n, 1)
            satir.durum = QLabel("")
            izgara.addWidget(satir.durum, n, 2)
        kaynak = QLabel(satir.kaynak)
        kaynak.setStyleSheet("color: gray; font-size: 9pt;")
        self._kaynak_etiketleri.append(kaynak)
        izgara.addWidget(kaynak, n, 3)
        self.satirlar.append(satir)

    def _sayi(self, ondalik: int, aralik: tuple[float, float], son: str, adim: float,
              deger: float) -> QDoubleSpinBox:
        s = QDoubleSpinBox()
        s.setDecimals(ondalik)
        s.setRange(*aralik)
        s.setSingleStep(adim)
        s.setSuffix(son)
        s.setValue(deger)
        s.setMinimumWidth(120)
        return s

    def _ayarlari_kur(self, sutun: QVBoxLayout) -> None:
        sekme = self.merkezleme
        kfg_dosyasi = self.kfg_yolu.name if self.kfg_yolu else "yapilandirma.yaml"
        kfg_yaz = (lambda anahtar: (lambda v: yaml_degeri_yaz(self.kfg_yolu, anahtar, v))) \
            if self.kfg_yolu else (lambda anahtar: None)

        def kfg_guncelle(alan: str, **degisim: Any) -> None:
            parca = dataclasses.replace(getattr(sekme.kfg, alan), **degisim)
            sekme.kfg = dataclasses.replace(sekme.kfg, **{alan: parca})

        # --- Ölçüm
        olcum = self._kart("Ölçüm", sutun)
        p = getattr(self.bobin, "p", None)
        if p is not None and hasattr(self.bobin, "sure"):
            sure = self._sayi(1, (0.5, 600.0), " s", 1.0, float(self.bobin.sure.value()))

            def sureyi_uygula(v: float) -> None:
                self.bobin.sure.setValue(v)
                dongu = getattr(self.bobin, "dongu", None)
                if dongu is not None:
                    dongu.pencere_ayarla(v)

            sure.valueChanged.connect(sureyi_uygula)
            self.bobin.sure.valueChanged.connect(  # dönen bobin sekmesindeki kutu da burayı günceller
                lambda v: (sure.blockSignals(True), sure.setValue(v), sure.blockSignals(False)))
            kaynak = Path(p.kaynak)
            self._satir_ekle(olcum, AyarSatiri(
                "Ölçüm süresi", sure, sure.value, lambda v: sure.setValue(v), float(p.pencere_s),
                f"{kaynak.name} · pencere_s",
                (lambda v, k=kaynak: yaml_degeri_yaz(k, "pencere_s", float(v))),
            ))
        it = QSpinBox()
        it.setRange(1, 50)
        it.setValue(sekme.kfg.duzeltme.max_iterasyon)
        it.valueChanged.connect(lambda v: kfg_guncelle("duzeltme", max_iterasyon=int(v)))
        self._satir_ekle(olcum, AyarSatiri(
            "En fazla yineleme", it, it.value, it.setValue, sekme.kfg.duzeltme.max_iterasyon,
            f"{kfg_dosyasi} · max_iterasyon", self._yaz_ya_da_yok(kfg_yaz("max_iterasyon"), int),
            kilitli_olabilir=True))
        ap = QSpinBox()
        ap.setRange(1, 50)
        ap.setValue(sekme.kfg.kalibrasyon.arka_plan_her_n_noktada)
        ap.setToolTip("Her kaç noktada bir akımlar sıfıra inip arka plan ölçülür.\n"
                      "Daha seyrek = mıknatıs daha az soğur (ısıl döngü azalır).")
        ap.valueChanged.connect(lambda v: kfg_guncelle("kalibrasyon", arka_plan_her_n_noktada=int(v)))
        self._satir_ekle(olcum, AyarSatiri(
            "Arka plan her … noktada", ap, ap.value, ap.setValue, sekme.kfg.kalibrasyon.arka_plan_her_n_noktada,
            f"{kfg_dosyasi} · arka_plan_her_n_noktada", self._yaz_ya_da_yok(kfg_yaz("arka_plan_her_n_noktada"), int),
            kilitli_olabilir=True))
        dl = self._sayi(2, (0.05, 5.0), " %", 0.1, sekme.kfg.kalibrasyon.delta_bagil * 100)
        dl.valueChanged.connect(lambda v: kfg_guncelle("kalibrasyon", delta_bagil=v / 100))
        self._satir_ekle(olcum, AyarSatiri(
            "Kalibrasyon adımı", dl, dl.value, dl.setValue, sekme.kfg.kalibrasyon.delta_bagil * 100,
            f"{kfg_dosyasi} · delta_bagil",
            self._yaz_ya_da_yok(kfg_yaz("delta_bagil"), lambda v: float(v) / 100), kilitli_olabilir=True))

        # --- İzleme (kayıt yalnız oturum: kodda varsayılan)
        izleme = self._kart("İzleme", sutun)
        if self.kararlilik is not None:
            ar = QSpinBox()
            ar.setRange(1, 3600)
            ar.setSuffix(" s")
            ar.setValue(self.kararlilik.aralik.value())
            ar.valueChanged.connect(lambda v: self.kararlilik.aralik.setValue(v))
            self.kararlilik.aralik.valueChanged.connect(
                lambda v: (ar.blockSignals(True), ar.setValue(v), ar.blockSignals(False)))
            self._satir_ekle(izleme, AyarSatiri(
                "Kayıt aralığı", ar, ar.value, ar.setValue, self.kararlilik.aralik.value(),
                "yalnız bu oturum", None))
            bk = QSpinBox()
            bk.setRange(10, 3600)
            bk.setSuffix(" s")
            bk.setValue(int(self.kararlilik.bekci_esigi_s))
            bk.valueChanged.connect(lambda v: setattr(self.kararlilik, "bekci_esigi_s", float(v)))
            bk.setToolTip("Bu kadar süre yeni ölçüm gelmezse uyarı verilir.")
            self._satir_ekle(izleme, AyarSatiri(
                "Bekçi süresi", bk, bk.value, bk.setValue, int(self.kararlilik.bekci_esigi_s),
                "yalnız bu oturum", None))
        from . import birlesik

        tg = QCheckBox("Ölçüm durunca telefona Telegram bildirimi gönder")
        tg.setChecked(birlesik.TELEGRAM["acik"])
        tg.toggled.connect(lambda acik: birlesik.TELEGRAM.__setitem__("acik", bool(acik)))
        self._satir_ekle(izleme, AyarSatiri(
            "Bildirim", tg, tg.isChecked, tg.setChecked, birlesik.TELEGRAM["acik"],
            "yalnız bu oturum (MERKEZLE_TELEGRAM=0 ile kapalı başlar)", None))

        # --- Görünüm
        gorunum = self._kart("Görünüm", sutun)
        if hasattr(self.bobin, "cb_tema"):
            tema = QComboBox()
            for i in range(self.bobin.cb_tema.count()):
                tema.addItem(self.bobin.cb_tema.itemText(i), self.bobin.cb_tema.itemData(i))
            tema.setCurrentIndex(self.bobin.cb_tema.currentIndex())
            tema.currentIndexChanged.connect(lambda i: self.bobin.cb_tema.setCurrentIndex(i))
            self.bobin.cb_tema.currentIndexChanged.connect(
                lambda i: (tema.blockSignals(True), tema.setCurrentIndex(i), tema.blockSignals(False)))
            kaynak = Path(self.bobin.p.kaynak) if p is not None else None
            self._satir_ekle(gorunum, AyarSatiri(
                "Tema", tema, tema.currentData, lambda v: tema.setCurrentIndex(max(tema.findData(v), 0)),
                self.bobin.tema if hasattr(self.bobin, "tema") else tema.currentData(),
                f"{kaynak.name if kaynak else 'merkezleme_olcer.yaml'} · tema",
                (lambda v, k=kaynak: yaml_degeri_yaz(k, "tema", v)) if kaynak else None))

    @staticmethod
    def _yaz_ya_da_yok(yazici: Callable | None, donustur: Callable[[Any], Any]) -> Callable | None:
        return None if yazici is None else (lambda v: yazici(donustur(v)))

    def _salt_okunur_kur(self, sutun: QVBoxLayout) -> None:
        kfg = self.merkezleme.kfg
        donanim = self._kart("Donanım (yalnızca gösterilir)", sutun)
        p = getattr(self.bobin, "p", None)
        satirlar: list[tuple[str, str]] = []
        if p is not None:
            satirlar.append(("Pico (dönen bobin)", f"{p.ip}:{p.port}"))
            satirlar.append(("Kanal", str(getattr(p, "varsayilan_kanal", "-"))))
            satirlar.append(("Dönüş hızı", f"{p.hiz_hz:g} Hz"))
        adresler = [a.split("_")[-1].split("-")[0] if "_" in a else a for a in kfg.guc_kaynaklari.visa_adresleri]
        satirlar.append(("Güç kaynakları", "  ".join(f"I{i + 1}: …{a[-4:]}" for i, a in enumerate(adresler))))
        satirlar.append(("Uyum gerilimi / rampa",
                         f"{kfg.guc_kaynaklari.uyum_gerilimi_V:g} V  /  {kfg.guc_kaynaklari.rampa_hizi_A_s:g} A/s"))
        self._salt_okunur_ekle(donanim, satirlar)
        guvenlik = self._kart("Güvenlik sınırları (yalnızca gösterilir; dosyadan değişir)", sutun)
        g = kfg.guvenlik
        self._salt_okunur_ekle(guvenlik, [
            ("Bobin başı en fazla akım", f"{g.bobin_basi_max_akim_A:g} A"),
            ("Nominale göre en fazla asimetri", f"%{g.nominale_gore_max_asimetri * 100:g}"),
            ("Adım başına en fazla değişim", f"%{g.adim_basi_max_bagil_degisim * 100:g}"),
        ])

    def _salt_okunur_ekle(self, izgara: QGridLayout, satirlar: list[tuple[str, str]]) -> None:
        for ad, deger in satirlar:
            n = izgara.rowCount()
            izgara.addWidget(QLabel(ad), n, 0)
            d = QLabel(deger)
            d.setTextInteractionFlags(Qt.TextSelectableByMouse)
            izgara.addWidget(d, n, 1, 1, 3)

    # ------------------------------------------------------------------
    def kilitli_mi(self) -> bool:
        p = self.merkezleme.pencere
        return p is not None and not p.akis.bitti_mi()

    def degisenler(self) -> list[AyarSatiri]:
        return [s for s in self.satirlar if s.degisti_mi()]

    def yenile(self) -> None:
        """Kilit, "oturumda değişti" işaretleri ve düğmelerin durumu."""
        kilitli = self.kilitli_mi()
        self.kilit_notu.setVisible(kilitli)
        self.kilit_notu.setStyleSheet(f"color: {self.merkezleme.renk('uyari')};")
        for s in self.satirlar:
            if s.kilitli_olabilir:
                s.widget.setEnabled(not kilitli)
            if s.durum is not None:
                degisti = s.degisti_mi()
                s.durum.setText("● oturumda değişti" if degisti else "")
                s.durum.setStyleSheet(f"color: {self.merkezleme.renk('uyari')};")
        for etiket in getattr(self, "_kaynak_etiketleri", []):
            etiket.setStyleSheet(f"color: {self.merkezleme.renk('soluk')}; font-size: 9pt;")
        kalicilar = [s for s in self.degisenler() if s.kalici is not None]
        self.kalici_dugmesi.setEnabled(bool(kalicilar) and self.kfg_yolu is not None)
        self.geri_dugmesi.setEnabled(bool(self.degisenler()))
        self.durum_etiketi.setStyleSheet(f"color: {self.merkezleme.renk('soluk')};")

    def dosya_degerlerine_don(self) -> None:
        for s in self.satirlar:  # sinyaller açık: ayarın yan etkileri (kfg, bobin, izleme) de uygulanır
            s.yaz(s.dosya_degeri)
        self.durum_etiketi.setText("Dosya değerlerine dönüldü.")
        self.yenile()

    def kalici_yap(self, sor: bool = True) -> list[str]:
        """Değişen ve kalıcı yapılabilir ayarları YAML'a yazar; yazılan ayar adlarını döner."""
        degisen = [s for s in self.degisenler() if s.kalici is not None]
        if not degisen:
            return []
        if sor:
            soru = "Şu ayarlar dosyalara yazılacak:\n" + "\n".join(
                f"  • {s.ad}: {s.dosya_degeri} → {s.oku()}   ({s.kaynak})" for s in degisen
            ) + "\n\nYorumlar korunur. Devam edilsin mi?"
            if QMessageBox.question(self, "Kalıcı yap", soru) != QMessageBox.StandardButton.Yes:
                return []
        yazilan: list[str] = []
        for s in degisen:
            try:
                s.kalici(s.oku())
            except (ValueError, OSError) as hata:
                QMessageBox.warning(self, "Kalıcı yap", f"{s.ad} yazılamadı: {hata}")
                continue
            s.dosya_degeri = s.oku()
            yazilan.append(s.ad)
        self.durum_etiketi.setText("Dosyaya yazıldı: " + ", ".join(yazilan) if yazilan else "")
        self.yenile()
        return yazilan
