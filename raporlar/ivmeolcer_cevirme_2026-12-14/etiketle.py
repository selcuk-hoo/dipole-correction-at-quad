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
    "genel": {"enkoder (motorun arkasında)": (215, 300), "motor": (390, 215), "kayış": (150, 470),
              "kayar halka": (240, 660), "rulman": (1190, 200), "karbon fiber şaft (2 m)": (720, 640),
              "kuadrupol": (900, 140), "karkas: bobin + ivmeölçer (şaftın içinde)": (1160, 590),
              "yerçekimi": (620, 110)},
    "karkas": {"karbon fiber şaft (pencere açıldı)": (1220, 560), "O-ring (iki uçta)": (1230, 110),
               "A sargısının telleri": (900, 150), "kapak": (960, 690),
               "ivmeölçer kartı (kapaktaki cepte)": (620, 700), "x ekseni": (640, 200), "y ekseni": (260, 400),
               "kablo: güç ve veri, rotor kartına": (420, 880)},
    "duraklar": {"yerçekimi": (760, 790), "şaft (kesit)": (160, 560), "sensörün x ekseni: 1. durak": (560, 110),
                 "dönüş: 30° adım, 12 durak": (500, 935)},
    "terstakma1": {"yukarı": (300, 55), "A sargısının 0° yönü": (640, 40), "sensörün x ekseni": (750, 340),
                   "κ": (700, 130)},
    "terstakma2": {"yukarı": (600, 55), "A sargısının 0° yönü": (250, 40), "sensörün x ekseni": (160, 420),
                   "κ": (120, 210)},
    "dis_referans": {"bilezik ve pim (şaftın dışında)": (260, 80),
                     "pimin yönü: dışarıdaki sensör bunu ölçer": (215, 330),
                     "A sargısının 0° yönü: bize lazım olan": (720, 160),
                     "karkas: şaftın içinde, yalnız O-ringlerle duruyor": (420, 880),
                     "şaft (kesit)": (830, 800)},
}
# Blender noktası yerine elle verilen (görünen) nokta: yakındaki rulman levhanın arkasında kalıyor
ELLE = {"genel": {"rulman": (1042, 285)}}
# Etiketin anahtarı ile basılan yazı farklıysa
GORUNEN = {"terstakma2": {"κ": "−κ"},
           "dis_referans": {"pimin yönü: dışarıdaki sensör bunu ölçer": "pimin yönü: dışarıdaki\nsensör bunu ölçer"}}
BASLIK = {"terstakma1": "1. takılış: normal (kapak motora bakıyor)",
          "terstakma2": "2. takılış: ters (aynı yerden bakış)"}
# Büyük kırmızı yazı: (metin, json'daki nokta adı, kaydırma)
EK_YAZI = {"dis_referans": [("?", "_soru", (-20, -40))]}


def etiketle(ad, boyut=26):
    im = Image.open(HAM / f"{ad}.png").convert("RGB")
    d = ImageDraw.Draw(im)
    f = ImageFont.truetype(FONT, boyut)
    noktalar = json.loads((HAM / f"{ad}.json").read_text(encoding="utf-8"))
    noktalar.update(ELLE.get(ad, {}))
    kutular = []
    for anahtar, (cx, cy) in YER[ad].items():
        metin = GORUNEN.get(ad, {}).get(anahtar, anahtar)
        ax, ay = noktalar[anahtar]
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
    for metin, nokta, (dx, dy) in EK_YAZI.get(ad, []):
        x, y = noktalar[nokta]
        d.text((x + dx, y + dy), metin, font=ImageFont.truetype(FONT_K, 72), fill=(200, 30, 20))
    im.save(CIK / f"{ad}.png")
    return im


for ad in YER:
    etiketle(ad)
a, b = Image.open(CIK / "terstakma1.png"), Image.open(CIK / "terstakma2.png")
c = Image.new("RGB", (a.width + b.width + 20, a.height), "white")
c.paste(a, (0, 0))
c.paste(b, (a.width + 20, 0))
c.save(CIK / "terstakma.png")
print("tamam")
