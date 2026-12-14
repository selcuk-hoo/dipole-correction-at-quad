"""Blender çizimlerine etiket basar: gorsel_ham/<ad>.png + <ad>.json -> gorsel/<ad>.png

    python3 etiketle.py
Etiketin yeri elle seçildi (piksel, kutunun ortası); çizgi, Blender'ın hesapladığı noktaya gider.
"""
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

B = Path(__file__).resolve().parent
HAM, CIK = B / "gorsel_ham", B / "gorsel"
CIK.mkdir(exist_ok=True)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_K = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

YER = {
    "genel": {"enkoder (motorun arkasında)": (215, 300), "motor": (380, 200), "kayış": (150, 470),
              "kayar halka": (240, 660), "rulman": (1190, 200), "karbon fiber şaft (2 m)": (650, 610),
              "kuadrupol": (900, 140), "karkas ve bobin (şaftın içinde)": (1190, 560),
              "ivmeölçer kelepçesi": (600, 300), "yerçekimi": (620, 110)},
    "kelepce": {"x ekseni": (560, 80), "pil": (360, 160), "kutu: Arduino + SD kart": (250, 330),
                "sensör kartı": (1010, 480), "y ekseni": (1010, 250), "z ekseni (şaft boyunca)": (1080, 370),
                "pim (referans)": (1010, 590), "şafta yapıştırılmış bilezik": (930, 830),
                "kelepçe (iki yarım, naylon vida)": (290, 790)},
    "cevirme1": {"pim": (700, 650), "x ekseni": (210, 120), "pimin doğrultusu": (640, 70)},
    "cevirme2": {"pim": (700, 650), "x ekseni": (720, 150), "pimin doğrultusu": (250, 70)},
    "duraklar": {"yerçekimi": (880, 330), "şaft": (190, 560), "1. durak": (740, 110),
                 "dönüş: 30° adım, 12 durak": (500, 950)},
    "zincir": {"1  çip, kartın üstünde": (1300, 300), "2  kart, kelepçenin kutusunda": (1280, 150),
               "3  kelepçe ↔ pim (her takılışta)": (1270, 450), "4  bilezik ve pim ↔ şaft": (1240, 870),
               "5  şaft ↔ karkas (kilit)": (470, 660), "6  karkas ↔ teller (oyuklar)": (300, 170)},
}
# Blender noktası yerine elle verilen (görünen) nokta
ELLE = {"genel": {"rulman": (1042, 285)}}
BASLIK = {"cevirme1": "1. konum: sensör kartı mıknatısa bakıyor", "cevirme2": "2. konum: kelepçe uçtan uca çevrildi"}
EK_YAZI = {"cevirme1": [("δ", (392, 300))], "cevirme2": [("−δ", (478, 300))]}


def etiketle(ad, boyut=26):
    im = Image.open(HAM / f"{ad}.png").convert("RGB")
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(FONT, boyut)
    noktalar = json.loads((HAM / f"{ad}.json").read_text(encoding="utf-8"))
    noktalar.update(ELLE.get(ad, {}))
    kutular = []
    for metin, (cx, cy) in YER[ad].items():
        ax, ay = noktalar[metin]
        sol, ust, sag, alt = d.textbbox((0, 0), metin, font=f)
        w, h = sag - sol + 20, alt - ust + 14
        kutu = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
        d.line([(ax, ay), (cx, cy)], fill=(40, 40, 45), width=3)
        d.ellipse((ax - 6, ay - 6, ax + 6, ay + 6), fill=(40, 40, 45))
        kutular.append((kutu, metin, sol, ust))
    for kutu, metin, sol, ust in kutular:
        d.rounded_rectangle(kutu, radius=10, fill=(255, 255, 255), outline=(40, 40, 45), width=2)
        d.text((kutu[0] + 10 - sol, kutu[1] + 7 - ust), metin, font=f, fill=(20, 20, 25))
    if ad in BASLIK:
        fk = ImageFont.truetype(FONT_K, 30)
        d.text((24, 840), BASLIK[ad], font=fk, fill=(20, 20, 25))
    for metin, xy in EK_YAZI.get(ad, []):
        d.text(xy, metin, font=ImageFont.truetype(FONT_K, 40), fill=(200, 30, 20))
    im.save(CIK / f"{ad}.png")
    return im


for ad in YER:
    etiketle(ad)
a, b = Image.open(CIK / "cevirme1.png"), Image.open(CIK / "cevirme2.png")
c = Image.new("RGB", (a.width + b.width + 20, a.height), "white")
c.paste(a, (0, 0))
c.paste(b, (a.width + 20, 0))
c.save(CIK / "cevirme.png")
print("tamam")
