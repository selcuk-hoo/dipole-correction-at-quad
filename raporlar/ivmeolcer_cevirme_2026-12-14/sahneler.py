"""İvmeölçer raporu için Blender görselleri (ölçeğe yakın ama sadeleştirilmiş).

    ~/yz/blender/blender -b -P sahneler.py -- <cikti_klasoru> [hizli] [sahne,sahne...]

Her sahne için <ad>.png ve etiket konumları <ad>.json (piksel) yazılır; etiketler ayrıca
etiketle.py ile basılır. Birimler metre; şaft X ekseni boyunca, Z yukarı.
"""
import json
import math
import sys
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Euler, Matrix, Vector

arg = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
CIKTI = Path(arg[0] if arg else ".").resolve()
HIZLI = len(arg) > 1 and arg[1] == "hizli"
SECILI = set(arg[2].split(",")) if len(arg) > 2 else None
CIKTI.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------- temel
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = 24 if HIZLI else 96
sc.cycles.use_denoising = True
sc.render.threads_mode = "FIXED"
sc.render.threads = 10
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"
sc.render.film_transparent = False

dunya = bpy.data.worlds.new("dunya")
sc.world = dunya
dunya.use_nodes = True
bg = dunya.node_tree.nodes["Background"]
bg.inputs[0].default_value = (0.86, 0.88, 0.92, 1)
bg.inputs[1].default_value = 0.32
sc.view_settings.exposure = -0.2

MAT = {}


def mat(ad, renk, metal=0.0, puruz=0.45, alfa=1.0, isik=0.0, kaplama=0.0):
    if ad in MAT:
        return MAT[ad]
    m = bpy.data.materials.new(ad)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*renk, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = puruz
    p.inputs["Alpha"].default_value = alfa
    if kaplama:
        p.inputs["Coat Weight"].default_value = kaplama
    if isik:
        p.inputs["Emission Color"].default_value = (*renk, 1)
        p.inputs["Emission Strength"].default_value = isik
    MAT[ad] = m
    return m


M = dict(
    cf=mat("karbon", (0.025, 0.027, 0.03), puruz=0.32, kaplama=0.6),
    alu=mat("alu", (0.78, 0.79, 0.8), metal=1.0, puruz=0.32),
    yesil=mat("rulman", (0.28, 0.40, 0.27), puruz=0.55),
    bakir=mat("bakir", (0.93, 0.50, 0.30), metal=1.0, puruz=0.28),
    siyah=mat("siyah", (0.02, 0.02, 0.022), puruz=0.6),
    kayis=mat("kayis", (0.03, 0.03, 0.03), puruz=0.85),
    karkas=mat("karkas", (0.42, 0.50, 0.66), puruz=0.5),
    plaka=mat("plaka", (0.55, 0.56, 0.58), metal=0.6, puruz=0.55),
    kelepce_s=mat("kelepce_s", (0.92, 0.62, 0.15), puruz=0.5, alfa=0.22),
    kutu_s=mat("kutu_s", (0.16, 0.36, 0.78), puruz=0.5, alfa=0.22),
    kelepce=mat("kelepce", (0.92, 0.62, 0.15), puruz=0.45),
    kutu=mat("kutu", (0.16, 0.36, 0.78), puruz=0.4),
    pcb=mat("pcb", (0.05, 0.36, 0.14), puruz=0.45),
    cip=mat("cip", (0.03, 0.03, 0.03), puruz=0.3),
    pirinc=mat("pirinc", (0.86, 0.68, 0.32), metal=1.0, puruz=0.3),
    kilit=mat("kilit", (0.95, 0.25, 0.15), puruz=0.4),
    zemin=mat("zemin", (0.78, 0.78, 0.8), puruz=0.8),
    kirmizi=mat("ok_x", (0.85, 0.08, 0.06), puruz=0.4, isik=0.6),
    yesilok=mat("ok_y", (0.10, 0.62, 0.15), puruz=0.4, isik=0.6),
    mavi=mat("ok_z", (0.10, 0.30, 0.90), puruz=0.4, isik=0.6),
    yercekimi=mat("ok_g", (0.25, 0.25, 0.28), puruz=0.5),
    hayalet=mat("hayalet", (0.16, 0.36, 0.78), puruz=0.5, alfa=0.13),
    beyaz=mat("beyazkablo", (0.9, 0.9, 0.88), puruz=0.6),
    cizgi=mat("cizgi", (0.15, 0.15, 0.15), puruz=0.6, isik=0.3),
)


def ata(o, m):
    o.data.materials.clear()
    o.data.materials.append(m)
    return o


def silindir(r, boy, konum, eksen="x", m=None, ad="silindir", kose=64):
    rot = {"x": (0, math.pi / 2, 0), "y": (math.pi / 2, 0, 0), "z": (0, 0, 0)}[eksen]
    bpy.ops.mesh.primitive_cylinder_add(vertices=kose, radius=r, depth=boy, location=konum, rotation=rot)
    o = bpy.context.object
    o.name = ad
    bpy.ops.object.shade_smooth()
    return ata(o, m) if m else o


def kutu(boyut, konum, m=None, ad="kutu", rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=konum, rotation=rot)
    o = bpy.context.object
    o.name = ad
    o.scale = boyut
    bpy.ops.object.transform_apply(scale=True)
    bev = o.modifiers.new("pah", "BEVEL")
    bev.width = min(boyut) * 0.08
    bev.segments = 3
    return ata(o, m) if m else o


def fark(o, kesici):
    mod = o.modifiers.new("fark", "BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.object = kesici
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.data.objects.remove(kesici, do_unlink=True)
    return o


def boru(r_dis, r_ic, boy, konum, eksen="x", m=None, ad="boru"):
    o = silindir(r_dis, boy, konum, eksen, ad=ad, kose=96)
    k = silindir(r_ic, boy + 0.01, konum, eksen, ad="kesici", kose=96)
    fark(o, k)
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.shade_smooth()
    return ata(o, m) if m else o


def egri(noktalar, kapali=True, kalinlik=0.0, m=None, ad="egri", seritgen=0.0):
    cu = bpy.data.curves.new(ad, "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("POLY")
    sp.points.add(len(noktalar) - 1)
    for i, p in enumerate(noktalar):
        sp.points[i].co = (*p, 1)
    sp.use_cyclic_u = kapali
    cu.bevel_depth = kalinlik
    cu.bevel_resolution = 4
    cu.extrude = seritgen
    o = bpy.data.objects.new(ad, cu)
    bpy.context.collection.objects.link(o)
    if m:
        o.data.materials.append(m)
    return o


def ok(bas, son, r, m, ad="ok"):
    bas, son = Vector(bas), Vector(son)
    d = son - bas
    L = d.length
    uc = min(0.35 * L, 6 * r)
    yon = d.normalized()
    q = yon.to_track_quat("Z", "Y")
    govde = silindir(r, L - uc, bas + yon * (L - uc) / 2, "z", m, ad + "_govde", kose=24)
    govde.rotation_mode = "QUATERNION"
    govde.rotation_quaternion = q
    bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=2.4 * r, depth=uc, location=bas + yon * (L - uc / 2))
    kon = bpy.context.object
    kon.name = ad + "_uc"
    kon.rotation_mode = "QUATERNION"
    kon.rotation_quaternion = q
    ata(kon, m)
    return [govde, kon]


def yuvarlak_dikdortgen(x0, x1, y0, y1, rk, n=10):
    """XY düzleminde köşeleri yuvarlatılmış dikdörtgenin noktaları."""
    pts = []
    for (cx, cy, a0) in ((x1 - rk, y1 - rk, 0), (x0 + rk, y1 - rk, 90), (x0 + rk, y0 + rk, 180), (x1 - rk, y0 + rk, 270)):
        for i in range(n + 1):
            a = math.radians(a0 + 90 * i / n)
            pts.append((cx + rk * math.cos(a), cy + rk * math.sin(a), 0))
    return pts


def grupla(nesneler, ad):
    kol = bpy.data.collections.new(ad)
    sc.collection.children.link(kol)
    for o in nesneler:
        for c in o.users_collection:
            c.objects.unlink(o)
        kol.objects.link(o)
    return kol


# ---------------------------------------------------------------- düzenek
R_S, R_SI = 0.0235, 0.0215          # şaft dış/iç yarıçap
ZEMIN = -0.45
duzenek = []
duzenek.append(boru(R_S, R_SI, 2.0, (0, 0, 0), m=M["cf"], ad="saft"))
# zemin
bpy.ops.mesh.primitive_plane_add(size=8, location=(0, 0, ZEMIN))
zemin = ata(bpy.context.object, M["zemin"])
zemin.name = "zemin"
# rulmanlar ve plakalar
for sx in (-1, 1):
    x = sx * 0.93
    duzenek.append(kutu((0.035, 0.14, 0.14), (x, 0, 0), M["yesil"], "rulman"))
    duzenek.append(silindir(0.033, 0.05, (x, 0, 0), "x", M["alu"], "rulman_bilezik"))
    duzenek.append(kutu((0.008, 0.34, 0.75), (x + sx * 0.024, 0, ZEMIN + 0.375), M["plaka"], "plaka"))
# kuadrupol: çerçeve + dört yarış pisti bobin
for y in (-0.18, 0.18):
    for z in (-0.18, 0.18):
        duzenek.append(kutu((0.6, 0.035, 0.035), (0, y, z), M["alu"], "profil"))
for x in (-0.3, 0.3):
    for y in (-0.18, 0.18):
        duzenek.append(kutu((0.035, 0.035, 0.395), (x, y, 0), M["alu"], "profil_d"))
    for z in (-0.18, 0.18):
        duzenek.append(kutu((0.035, 0.395, 0.035), (x, 0, z), M["alu"], "profil_y"))
for k in range(4):
    a = math.radians(45 + 90 * k)
    b = egri(yuvarlak_dikdortgen(-0.28, 0.28, 0.06, 0.155, 0.035), kalinlik=0.016, m=M["bakir"], ad=f"bobin{k}")
    b.rotation_euler = (a, 0, 0)
    duzenek.append(b)
for y in (-0.15, 0.15):
    duzenek.append(kutu((0.5, 0.035, -ZEMIN - 0.2), (0, y, (ZEMIN - 0.2) / 2), M["alu"], "ayak"))
# motor tarafı: büyük kasnak, kayar halka, motor, küçük kasnak, kayış
duzenek.append(silindir(0.055, 0.028, (-1.0, 0, 0), "x", M["siyah"], "buyuk_kasnak"))
duzenek.append(silindir(0.03, 0.03, (-1.0, 0, 0), "x", M["alu"], "gobek"))
duzenek.append(silindir(0.02, 0.05, (-1.06, 0, 0), "x", M["alu"], "kayar_halka"))
duzenek.append(egri([(-1.085, 0, 0), (-1.15, 0, -0.05), (-1.2, 0.05, -0.3), (-1.25, 0.1, ZEMIN + 0.01)], kapali=False,
                    kalinlik=0.004, m=M["beyaz"], ad="kablo"))
MZ = 0.21
duzenek.append(silindir(0.025, 0.022, (-1.0, 0, MZ), "x", M["siyah"], "kucuk_kasnak"))
duzenek.append(kutu((0.15, 0.07, 0.07), (-1.095, 0, MZ), M["siyah"], "motor"))
duzenek.append(kutu((0.03, 0.055, 0.03), (-1.17, 0, MZ + 0.045), M["siyah"], "enkoder_kapak"))
# kayış: iki kasnağı saran dış teğet hattı (YZ düzleminde), X boyunca 20 mm şerit
R1, R2 = 0.0565, 0.0265
d = MZ
fi = math.asin((R1 - R2) / d)
pts = []
for i in range(41):  # büyük kasnağın alt yayı
    a = math.pi / 2 + fi + (math.pi - 2 * fi) * 0 + i / 40 * (math.pi - 2 * fi + math.pi) * 0
for i in range(61):
    a = (math.pi - fi) + i / 60 * (math.pi + 2 * fi)          # büyük kasnak: sol üstten alta, sağ üste
    pts.append((0, R1 * math.cos(a), R1 * math.sin(a)))
for i in range(31):
    a = fi + i / 30 * (math.pi - 2 * fi)                       # küçük kasnak: sağdan üstten sola
    pts.append((0, R2 * math.cos(a), MZ + R2 * math.sin(a)))
kys = egri([(p[1], p[2], 0) for p in pts], kalinlik=0, m=M["kayis"], ad="kayis", seritgen=0.011)
kys.rotation_euler = (math.pi / 2, 0, math.pi / 2)
kys.location = (-1.0, 0, 0)
sol = kys.modifiers.new("kalinlik", "SOLIDIFY")
sol.thickness = 0.004
duzenek.append(kys)

# ---------------------------------------------------------------- kelepçe grubu
XK = -0.72         # kelepçenin ortası (motor tarafında, mıknatısla rulman arasında)
DELTA_GOR = math.radians(12)   # çizimde abartılmış çip eğikliği


def kelepce_kur(x0, z0=0.0, y0=0.0, ad="k"):
    """Kelepçe + kutu + kart + çip + eksen okları. Kartın yüzü +X'e bakar."""
    p = []
    p.append(boru(0.040, R_S + 0.0003, 0.035, (x0, y0, z0), m=M["kelepce"], ad=ad + "_govde"))
    for sy in (-1, 1):
        p.append(kutu((0.03, 0.016, 0.02), (x0, y0 + sy * 0.046, z0), M["kelepce"], ad + "_kulak"))
        p.append(silindir(0.0035, 0.024, (x0, y0 + sy * 0.046, z0), "z", M["beyaz"], ad + "_naylon_vida", 24))
    p.append(kutu((0.035, 0.06, 0.032), (x0, y0, z0 + 0.056), M["kutu"], ad + "_kutu"))
    p.append(silindir(0.0085, 0.05, (x0, y0, z0 + 0.0795), "y", M["siyah"], ad + "_pil"))
    xb = x0 + 0.0175 + 0.0009
    kart = kutu((0.0016, 0.026, 0.026), (xb, y0, z0 + 0.056), M["pcb"], ad + "_kart")
    p.append(kart)
    cip = kutu((0.0012, 0.006, 0.006), (xb + 0.0012, y0, z0 + 0.056), M["cip"], ad + "_cip")
    cip.rotation_euler = (DELTA_GOR, 0, 0)
    p.append(cip)
    merkez = Vector((xb + 0.002, y0, z0 + 0.056))
    ex = Vector((0, -math.sin(DELTA_GOR), math.cos(DELTA_GOR)))
    ey = Vector((0, math.cos(DELTA_GOR), math.sin(DELTA_GOR)))
    oklar = ok(merkez, merkez + ex * 0.042, 0.0012, M["kirmizi"], ad + "_x")
    oklar += ok(merkez, merkez + ey * 0.032, 0.0012, M["yesilok"], ad + "_y")
    oklar += ok(merkez, merkez + Vector((0.032, 0, 0)), 0.0012, M["mavi"], ad + "_z")
    return p, oklar, merkez


def referans_kur(x0, y0=0.0, z0=0.0, ad="ref"):
    """Şafta yapıştırılmış bilezik + eksenel pim (tepede)."""
    b = boru(0.031, R_S, 0.012, (x0, y0, z0), m=M["alu"], ad=ad + "_bilezik")
    pim = silindir(0.0025, 0.020, (x0 - 0.010, y0, z0 + 0.027), "x", M["pirinc"], ad + "_pim", 32)
    return [b, pim]


kel_par, kel_ok, kel_merkez = kelepce_kur(XK)
ref = referans_kur(XK + 0.035)
kelepce_hepsi = kel_par + kel_ok

# ---------------------------------------------------------------- yerçekimi oku
g_ok = ok((-0.62, 0.42, 0.66), (-0.62, 0.42, 0.40), 0.007, M["yercekimi"], "g")
quad = [o for o in duzenek if o.name.startswith(("profil", "bobin", "ayak"))]

# ---------------------------------------------------------------- ışık ve kamera
bpy.ops.object.light_add(type="SUN", location=(0, 0, 5), rotation=(math.radians(38), math.radians(-18), math.radians(25)))
gunes = bpy.context.object
gunes.data.energy = 2.4
gunes.data.angle = math.radians(8)
bpy.ops.object.light_add(type="AREA", location=(1.5, -2.5, 2.5))
alan = bpy.context.object
alan.data.energy = 160
alan.data.size = 3
alan.rotation_euler = (math.radians(50), 0, math.radians(30))

bpy.ops.object.camera_add()
kam = bpy.context.object
sc.camera = kam


def kamera(konum, hedef, odak=50, orto=None):
    kam.location = konum
    yon = Vector(hedef) - Vector(konum)
    kam.rotation_euler = yon.to_track_quat("-Z", "Y").to_euler()
    if orto:
        kam.data.type = "ORTHO"
        kam.data.ortho_scale = orto
    else:
        kam.data.type = "PERSP"
        kam.data.lens = odak
    kam.data.clip_start = 0.005


def gizle(nesneler, gizli=True):
    for o in nesneler:
        o.hide_render = gizli
        o.hide_viewport = gizli


def piksel(nokta):
    v = world_to_camera_view(sc, kam, Vector(nokta))
    W, H = sc.render.resolution_x, sc.render.resolution_y
    return [round(v.x * W, 1), round((1 - v.y) * H, 1)]


def ciz(ad, boyut, etiketler):
    if SECILI and ad not in SECILI:
        return
    sc.render.resolution_x, sc.render.resolution_y = boyut
    sc.render.resolution_percentage = 100
    sc.render.filepath = str(CIKTI / f"{ad}.png")
    bpy.ops.render.render(write_still=True)
    (CIKTI / f"{ad}.json").write_text(json.dumps({k: piksel(v) for k, v in etiketler.items()}, ensure_ascii=False))
    print("çizildi:", ad, flush=True)


hepsi_duzenek = duzenek + [zemin]
pil = [o for o in kel_par if o.name.endswith("_pil")]

# 1) Genel görünüş (motor tarafından)
kamera((-2.15, -1.95, 1.0), (-0.2, 0, -0.07), odak=33)
ciz("genel", (1500, 860), {
    "motor": (-1.1, -0.035, MZ), "enkoder (motorun arkasında)": (-1.17, 0, MZ + 0.06),
    "kayış": (-1.0, -0.035, 0.12), "kayar halka": (-1.07, 0, -0.02),
    "rulman": (-0.93, -0.07, -0.06), "karbon fiber şaft (2 m)": (-0.45, 0, 0.0),
    "kuadrupol": (0.0, -0.18, 0.18), "karkas ve bobin (şaftın içinde)": (0.05, 0, 0.0),
    "ivmeölçer kelepçesi": (XK, -0.02, 0.07), "yerçekimi": (-0.62, 0.42, 0.53)})

# 2) Kelepçe yakın
gizle(g_ok + quad)
kamera((XK + 0.30, -0.27, 0.19), (XK, 0, 0.03), odak=50)
ciz("kelepce", (1300, 900), {
    "şafta yapıştırılmış bilezik": (XK + 0.035, -0.024, -0.018), "pim (referans)": (XK + 0.024, 0, 0.0295),
    "kelepçe (iki yarım, naylon vida)": (XK, -0.046, -0.012), "kutu: Arduino + SD kart": (XK - 0.005, -0.03, 0.06),
    "pil": (XK, -0.02, 0.088), "sensör kartı": (XK + 0.0185, 0.011, 0.045),
    "x ekseni": tuple(kel_merkez + Vector((0, -math.sin(DELTA_GOR), math.cos(DELTA_GOR))) * 0.042),
    "y ekseni": tuple(kel_merkez + Vector((0, math.cos(DELTA_GOR), math.sin(DELTA_GOR))) * 0.032),
    "z ekseni (şaft boyunca)": tuple(kel_merkez + Vector((0.032, 0, 0)))})

# 3) Çevirme: aynı kameradan iki konum; kelepçe ve kutu yarı saydam
kart = [o for o in kel_par if o.name.endswith("_kart")][0]
eski = {o: o.data.materials[0] for o in kel_par}
for o in kel_par:
    if o.name.endswith(("_govde", "_kulak")):
        ata(o, M["kelepce_s"])
    elif o.name.endswith("_kutu"):
        ata(o, M["kutu_s"])
    elif o.name.endswith("_kart"):
        ata(o, mat("pcb_s", (0.05, 0.36, 0.14), puruz=0.45, alfa=0.35))
gizle(pil)
saft_c = boru(R_S, R_SI, 0.20, (XK - 0.055, 0, 0), m=M["cf"], ad="saft_c")
gizle(hepsi_duzenek)
dikey = egri([(XK + 0.045, 0, 0.0), (XK + 0.045, 0, 0.118)], kapali=False, kalinlik=0.0006, m=M["cizgi"], ad="dikey")
kamera((XK + 0.50, 0.0, 0.10), (XK, 0, 0.045), odak=80)
ucx1 = kel_merkez + Vector((0, -math.sin(DELTA_GOR), math.cos(DELTA_GOR))) * 0.042
ciz("cevirme1", (900, 900), {"pim": (XK + 0.024, 0, 0.027), "x ekseni": tuple(ucx1), "pimin doğrultusu": (XK + 0.045, 0, 0.116)})
R = Matrix.Translation((XK, 0, 0)) @ Matrix.Rotation(math.pi, 4, "Z") @ Matrix.Translation((-XK, 0, 0))
for o in kelepce_hepsi:
    o.matrix_world = R @ o.matrix_world
ucx2 = R @ ucx1
ciz("cevirme2", (900, 900), {"pim": (XK + 0.024, 0, 0.027), "x ekseni": tuple(ucx2), "pimin doğrultusu": (XK + 0.045, 0, 0.116)})
for o in kelepce_hepsi:
    o.matrix_world = R.inverted() @ o.matrix_world
for o, m in eski.items():
    ata(o, m)
gizle(pil, False)
gizle([dikey, saft_c])
gizle(hepsi_duzenek, False)

# 4) Duraklar: şaft ekseni boyunca bakış; kutu+kart 12 açıda (biri dolu, ötekiler hayalet)
gizle(hepsi_duzenek + ref)
saft_kisa = boru(R_S, R_SI, 0.30, (XK - 0.1, 0, 0), m=M["cf"], ad="saft_kisa")
hayaletler = []
for k in range(1, 12):
    Rk = Matrix.Rotation(math.radians(30 * k), 4, "X")
    for o in kel_par:
        if not o.name.endswith(("_kutu", "_kart")):
            continue
        c = o.copy()
        c.data = o.data.copy()
        sc.collection.objects.link(c)
        c.matrix_world = Rk @ o.matrix_world
        ata(c, M["hayalet"])
        hayaletler.append(c)
g2 = ok((XK + 0.06, 0.15, 0.06), (XK + 0.06, 0.15, -0.06), 0.003, M["yercekimi"], "g2")
yay = egri([(XK + 0.06, 0.112 * math.cos(math.radians(a)), 0.112 * math.sin(math.radians(a)))
            for a in range(205, 300, 2)], kapali=False, kalinlik=0.0016, m=M["cizgi"], ad="donus_yayi")
yay_uc = ok((XK + 0.06, 0.112 * math.cos(math.radians(298)), 0.112 * math.sin(math.radians(298))),
            (XK + 0.06, 0.112 * math.cos(math.radians(312)), 0.112 * math.sin(math.radians(312))), 0.0016, M["cizgi"], "yay_uc")
kamera((XK + 1.2, 0, 0.0), (XK, 0, 0.0), orto=0.34)
ciz("duraklar", (1000, 1000), {"yerçekimi": (XK + 0.06, 0.15, 0.0), "şaft": (XK + 0.05, 0.0, -0.016),
                               "1. durak": (XK + 0.05, 0, 0.098), "dönüş: 30° adım, 12 durak": (XK + 0.06, 0.0, -0.112)})
gizle(hayaletler + g2 + [yay] + yay_uc + [saft_kisa])

# 5) Hata zinciri: şaftın içi (pencere), karkas + teller + kilit, bilezik + pim, kelepçe (yukarı ayrılmış)
Y5 = 3.0
seg = boru(R_S, R_SI, 0.40, (0.20, Y5, 0), m=M["cf"], ad="seg")
pencere = kutu((0.15, 0.06, 0.03), (0.10, Y5 - 0.02, 0.019), ad="pencere")
fark(seg, pencere)
krk = silindir(0.0212, 0.16, (0.10, Y5, 0), "x", M["karkas"], "karkas")
for a in (45, -45, 128.5, 231.5):
    yy, zz = 0.0206 * math.cos(math.radians(a)), 0.0206 * math.sin(math.radians(a))
    silindir(0.0009, 0.135, (0.10, Y5 + yy, zz), "x", M["bakir"], "tel", 16)
kutu((0.03, 0.005, 0.0035), (0.10, Y5, 0.0215), M["kilit"], "kilit")
XS = 0.30
referans_kur(XS + 0.035, Y5, 0, "ref5")
k5, k5ok, k5m = kelepce_kur(XS, 0.085, Y5, "k5")
gizle(kelepce_hepsi)
kamera((0.56, Y5 - 0.42, 0.27), (0.21, Y5, 0.035), odak=40)
ciz("zincir", (1500, 950), {
    "1  çip, kartın üstünde": tuple(k5m + Vector((0.0, 0.004, -0.004))),
    "2  kart, kelepçenin kutusunda": (XS + 0.0185, Y5 + 0.013, 0.085 + 0.066),
    "3  kelepçe ↔ pim (her takılışta)": (XS + 0.0175, Y5 - 0.02, 0.085 + 0.025),
    "4  bilezik ve pim ↔ şaft": (XS + 0.035, Y5 - 0.026, -0.012),
    "5  şaft ↔ karkas (kilit)": (0.115, Y5, 0.0235),
    "6  karkas ↔ teller (oyuklar)": (0.06, Y5 + 0.0206 * math.cos(math.radians(45)), 0.0206 * math.sin(math.radians(45)))})
print("bitti", flush=True)
