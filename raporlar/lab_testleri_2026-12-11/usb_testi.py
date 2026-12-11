import os, sys, time, subprocess
from datetime import datetime
KOK = "/home/selcuk/projeler/dipole-correction-at-quad"
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen"); os.chdir(KOK)
sys.path.insert(0, KOK); sys.path.insert(0, KOK + "/donen_bobin/host")
from PySide6.QtWidgets import QApplication
from mgf.connection import MgfConnection
from mgf.data_engine import DataEngine
from mgf.merkezleme_koprusu import parametreleri_yukle
from mgf.merkezleme_penceresi import MerkezlemePenceresi
from merkezleme.arayuz import qt_bekle
from merkezleme.guc_kaynagi import GucKaynagi
from merkezleme.yapilandirma import yapilandirma_yukle
k = yapilandirma_yukle("yapilandirma.yaml")
p = parametreleri_yukle(None); app = QApplication([])
b = MerkezlemePenceresi(p, MgfConnection(p.ip, p.port), DataEngine()); b.show(); d = b.dongu
def say():
    out = subprocess.run(["journalctl", "-k", "--since", bas, "--no-pager"], capture_output=True, text=True).stdout
    return out.count("clear tt"), out.count("USB disconnect")
bas = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
kaynaklar = [GucKaynagi(a) for a in k.guc_kaynaklari.visa_adresleri]
try:
    b.baglan(); t = time.time()
    while d.durum.name == "BAGLI_DEGIL" and time.time() - t < 20: qt_bekle(0.2)
    d.otomatik_yaz_ayarla(False); d.hiz_ayarla(8.0); d.baslat()
    t0 = time.time(); plan = [(0, 8.0), (180, 4.0), (360, 12.0), (540, 8.0)]; i = 0; son = 0
    while time.time() - t0 < 720:
        gecen = time.time() - t0
        if i < len(plan) and gecen >= plan[i][0]:
            d.hiz_ayarla(plan[i][1]); print(f"{gecen:5.0f} s  hız {plan[i][1]} Hz", flush=True); i += 1
        if gecen - son >= 20:
            son = gecen
            try:
                akim = [round(x.akim_oku(), 4) for x in kaynaklar]
            except Exception as e:
                akim = f"HATA {e!r}"[:90]
            h, kop = say()
            print(f"{gecen:5.0f} s  motor {d.engine.motor_speed:+.2f} Hz  akımlar {akim}  hub hatası {h}  kopma {kop}  yeniden bağlanma {[x.yeniden_baglanma_sayisi for x in kaynaklar]}", flush=True)
        qt_bekle(0.5)
finally:
    d.guvenli_durdur(qt_bekle); b.close()
    for x in kaynaklar: x.kapat()
    print("BİTTİ; toplam hub hatası, kopma:", say(), flush=True)
