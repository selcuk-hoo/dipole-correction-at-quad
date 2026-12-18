"""İvmeölçer planı raporu için Blender görselleri (ölçeğe yakın ama sadeleştirilmiş).

    ~/yz/blender/blender -b -P sahneler.py -- <cikti_klasoru> [hizli] [sahne,sahne...]

Her sahne için <ad>.png ve etiket konumları <ad>.json (piksel) yazılır; etiketler ayrıca
etiketle.py ile basılır. Birimler metre; şaft X ekseni boyunca, Z yukarı. Karkasın ölçüleri
donen_bobin/karkas/karkas.scad'den (kabuk Ø42 × 159 mm, A ve B r = 20 mm'de, kapak 6 mm).
"""
import json
import math
import sys
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Euler, Matrix, Vector
import numpy as np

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
    bakir2=mat("bakir2", (0.72, 0.30, 0.20), metal=1.0, puruz=0.32),
    kapak=mat("kapak", (0.82, 0.76, 0.60), puruz=0.5),
    kapak_s=mat("kapak_s", (0.82, 0.76, 0.60), puruz=0.5, alfa=0.35),
    turuncu=mat("ok_a", (0.98, 0.55, 0.05), puruz=0.4, isik=0.8),
    hayalet_x=mat("hayalet_x", (0.85, 0.08, 0.06), puruz=0.4, alfa=0.18, isik=0.12),
    gri=mat("gri", (0.45, 0.45, 0.48), puruz=0.5, isik=0.2),
    bilezik=mat("bilezik", (0.70, 0.72, 0.75), puruz=0.6),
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

# ---------------------------------------------------------------- karkas
L2 = 0.0795                      # karkasın yarı boyu (159 mm)
SIGMA_GOR = math.radians(14)     # çizimde abartıldı: sensörün x ekseni ile A'nın 0° yönü arasındaki açı (κ)


def d(a):
    """Gövde açısı a'da (radyan) enine birim yön; a = 0 yukarı (A sargısının merkezi)."""
    return Vector((0.0, -math.sin(a), math.cos(a)))


def karkas_kur(c, ad, kabuk=True, kapak_m=None, sensor=True, b_teli=True, ok_boy=0.026):
    """Karkas: ekseni +X, kapak −X ucunda (normal takılışta motora bakar).
    Döner: parçalar (liste), oklar (sözlük: x, y, z), noktalar (sözlük; etiket uçları)."""
    c = Vector(c)
    P, oklar, N = [], {}, {}
    if kabuk:
        P.append(boru(0.021, 0.006, 2 * L2, tuple(c), m=M["karkas"], ad=ad + "_kabuk"))
        for sx in (-1, 1):
            bpy.ops.mesh.primitive_torus_add(major_radius=0.0204, minor_radius=0.00115, major_segments=96,
                                             minor_segments=16, location=tuple(c + Vector((sx * 0.0742, 0, 0))),
                                             rotation=(0, math.pi / 2, 0))
            o = bpy.context.object
            o.name = ad + "_oring"
            bpy.ops.object.shade_smooth()
            P.append(ata(o, M["siyah"]))
    sargilar = [(0.0, 90.0, M["bakir"], "A")] + ([(180.0, 103.0, M["bakir2"], "B")] if b_teli else [])
    for merkez, aciklik, m, harf in sargilar:
        for k in (-1, 1):
            a = math.radians(merkez + k * aciklik / 2)
            P.append(silindir(0.0007, 0.135, tuple(c + 0.0207 * d(a)), "x", m, f"{ad}_tel{harf}", 16))
        for sx in (-1, 1):
            pts = [tuple(c + Vector((sx * 0.0675, 0, 0)) + 0.0207 * d(math.radians(merkez + t)))
                   for t in np.linspace(-aciklik / 2, aciklik / 2, 40)]
            P.append(egri(pts, kapali=False, kalinlik=0.0007, m=m, ad=f"{ad}_yay{harf}"))
    xk = c.x - L2 - 0.003
    P.append(silindir(0.021, 0.006, (xk, c.y, c.z), "x", kapak_m or M["kapak"], ad + "_kapak"))
    N["kapak"] = Vector((xk - 0.003, c.y, c.z)) + 0.0165 * d(math.radians(80))
    N["A"] = c + Vector((0.035, 0, 0)) + 0.0207 * d(math.radians(45))
    N["oring"] = c + Vector((0.0742, 0, 0)) + 0.0212 * d(math.radians(70))
    if sensor:
        xb = c.x - L2 - 0.0058
        P.append(kutu((0.0016, 0.021, 0.021), (xb, c.y, c.z), M["pcb"], ad + "_kart"))
        cip = kutu((0.0012, 0.006, 0.006), (xb - 0.0012, c.y, c.z), M["cip"], ad + "_cip")
        cip.rotation_euler = (SIGMA_GOR, 0, 0)
        P.append(cip)
        m0 = Vector((xb - 0.0022, c.y, c.z))
        ex, ey = d(SIGMA_GOR), d(SIGMA_GOR - math.pi / 2)
        oklar["x"] = ok(m0, m0 + ex * ok_boy, 0.0008, M["kirmizi"], ad + "_x")
        oklar["y"] = ok(m0, m0 + ey * 0.02, 0.0008, M["yesilok"], ad + "_y")
        oklar["z"] = ok(m0, m0 + Vector((-0.02, 0, 0)), 0.0008, M["mavi"], ad + "_z")
        N.update(x=m0 + ex * ok_boy, y=m0 + ey * 0.02, z=m0 + Vector((-0.02, 0, 0)), merkez=m0,
                 kart=Vector((xb - 0.0009, c.y, c.z)) + 0.0085 * d(math.radians(125)))
    return P, oklar, N


def kablo_kur(c, ad):
    """Kapaktaki alt delikten (180°) çıkıp motor tarafına giden kablo; karttan ince bir tel."""
    c = Vector(c)
    bas = Vector((c.x - L2 - 0.0065, c.y, c.z)) + 0.0165 * d(math.pi)
    pts = [bas, bas + Vector((-0.02, 0, 0.002)), bas + Vector((-0.06, 0, 0.008)), bas + Vector((-0.24, 0, 0.011))]
    k = egri([tuple(p) for p in pts], kapali=False, kalinlik=0.0017, m=M["beyaz"], ad=ad + "_kablo")
    ince = egri([tuple(Vector((c.x - L2 - 0.0067, c.y, c.z)) + 0.0105 * d(math.pi)), tuple(bas)], kapali=False,
                kalinlik=0.0005, m=M["beyaz"], ad=ad + "_kablo_ince")
    return [k, ince], {"kablo": bas + Vector((-0.05, 0, 0.0075))}


def don_x(aci, c):
    c = Vector(c)
    return Matrix.Translation(c) @ Matrix.Rotation(aci, 4, "X") @ Matrix.Translation(-c)


def cevir_z(c):
    c = Vector(c)
    return Matrix.Translation(c) @ Matrix.Rotation(math.pi, 4, "Z") @ Matrix.Translation(-c)


def uygula(nesneler, T):
    for o in nesneler:
        o.matrix_world = T @ o.matrix_world


def hepsi(oklar):
    return [o for v in oklar.values() for o in v]


# ---------------------------------------------------------------- şaftın dışındaki bir işaret (dış referans çizimi için)
def referans_kur(x0, y0=0.0, z0=0.0, ad="ref"):
    """Şafta yapıştırılmış bilezik + eksenel pim (tepede)."""
    b = boru(0.031, R_S, 0.012, (x0, y0, z0), m=M["alu"], ad=ad + "_bilezik")
    pim = silindir(0.0025, 0.020, (x0 - 0.010, y0, z0 + 0.027), "x", M["pirinc"], ad + "_pim", 32)
    return [b, pim]


# ---------------------------------------------------------------- 0) düzenekteki karkas (şaftta pencere)
# Rotor kartı çizilmedi: şaft boyunca yeri belgelerde yok.
saft = duzenek[0]
fark(saft, kutu((0.24, 0.07, 0.045), (0.0, -0.03, 0.0175), ad="pencere0"))
k0, k0ok, N0 = karkas_kur((0.0, 0.0, 0.0), "k0")
duzenek += k0 + hepsi(k0ok)
g_ok = ok((-0.62, 0.42, 0.66), (-0.62, 0.42, 0.40), 0.007, M["yercekimi"], "g")

# ---------------------------------------------------------------- 1) karkas yakından (Y = 3)
C3 = Vector((0.0, 3.0, 0.0))
seg3 = boru(R_S, R_SI, 0.42, (C3.x - 0.07, C3.y, 0), m=M["cf"], ad="seg3")
fark(seg3, kutu((0.31, 0.07, 0.045), (C3.x - 0.05, C3.y - 0.03, 0.0175), ad="pencere3"))
k3, k3ok, N3 = karkas_kur(C3, "k3")
kb3, NK3 = kablo_kur(C3, "k3")
G3 = [seg3] + k3 + hepsi(k3ok) + kb3

# ---------------------------------------------------------------- 2) uçtan bakışlar (Y = 6)
C6 = Vector((0.0, 6.0, 0.0))
k6, k6ok, N6 = karkas_kur(C6, "k6", kabuk=False, kapak_m=M["kapak_s"], b_teli=False, ok_boy=0.0185)
halka6 = boru(R_S, R_SI, 0.004, (C6.x - L2 - 0.03, C6.y, 0), m=M["cf"], ad="halka6")
m6 = N6["merkez"]
a_gost = silindir(0.0007, 0.0185, tuple(m6 + Vector((-0.0006, 0, 0)) + 0.00925 * d(0.0)), "z", M["turuncu"], "a_gosterge", 16)
R_YAY = 0.0155
yay6 = egri([tuple(m6 + Vector((-0.0012, 0, 0)) + R_YAY * d(t)) for t in np.linspace(0, SIGMA_GOR, 32)],
            kapali=False, kalinlik=0.00028, m=M["cizgi"], ad="kappa_yayi")
yukari6 = [silindir(0.00035, 0.0022, tuple(m6 + Vector((-0.001, 0, 0.0016 + 0.0034 * i))), "z", M["gri"], "yukari", 12)
           for i in range(8)]
k6_don = k6 + hepsi(k6ok) + [a_gost, yay6]          # karkasla birlikte dönenler
tel6 = [o for o in k6 if "_tel" in o.name or "_yay" in o.name]
# duraklar için hayalet x okları ve yerçekimi, dönüş yayı
hayaletler = []
for k in range(1, 12):
    Rk = don_x(math.radians(30 * k), C6)
    for o in k6ok["x"]:
        cpy = o.copy()
        cpy.data = o.data.copy()
        sc.collection.objects.link(cpy)
        cpy.matrix_world = Rk @ o.matrix_world
        ata(cpy, M["hayalet_x"])
        hayaletler.append(cpy)
XG = C6.x - L2 - 0.03
g6 = ok((XG, C6.y - 0.040, 0.022), (XG, C6.y - 0.040, -0.022), 0.0011, M["yercekimi"], "g6")
yay_d = egri([(XG, C6.y - 0.031 * math.sin(math.radians(a)), 0.031 * math.cos(math.radians(a)))
              for a in range(150, 236, 2)], kapali=False, kalinlik=0.0005, m=M["cizgi"], ad="donus_yayi")
yay_d_uc = ok((XG, C6.y - 0.031 * math.sin(math.radians(234)), 0.031 * math.cos(math.radians(234))),
              (XG, C6.y - 0.031 * math.sin(math.radians(246)), 0.031 * math.cos(math.radians(246))), 0.0005,
              M["cizgi"], "yay_uc")
# Uçtan bakışlarda gölge lekesi olmasın: bu nesneler gölge düşürmesin
for o in k6 + hepsi(k6ok) + [a_gost, yay6, halka6] + hayaletler + yukari6:
    o.visible_shadow = False

# ---------------------------------------------------------------- 3) dış referans neden yetmez (Y = 9): şaft ekseni boyunca bakış
# Dışta: şafta yapıştırılmış bir işaret (bilezik ve pim); şaftın dışındaki bir sensör bunun yönünü ölçer.
# İçte: karkas (gövdesi çizilmedi, kapak saydam), A sargısı, sargının 0° yönü, O-ring. Karkas şafta kilitli değil;
# pimin yönü ile A'nın 0° yönü arasındaki açı bilinmiyor (çizimde 38° alındı).
C9 = Vector((0.0, 9.0, 0.0))
ACI9 = math.radians(38)
halka9 = boru(R_S, R_SI, 0.004, (C9.x - L2 - 0.03, C9.y, 0), m=M["cf"], ad="halka9")
X_REF9 = C9.x - 0.30                                       # bilezik motor tarafında, karkastan uzakta
ref9 = referans_kur(X_REF9, C9.y, 0, "ref9")              # pim tepede (0°)
ata(ref9[0], M["bilezik"])                                 # uçtan bakışta yansımasız, mat
for p in ref9[0].data.polygons:                            # düz ön yüzde köşeli gölge olmasın
    p.use_smooth = False
k9, _, N9 = karkas_kur(C9, "k9", kabuk=False, kapak_m=M["kapak_s"], sensor=False, b_teli=False)
X_ON9 = C9.x - L2 - 0.0075                                 # kapağın hemen önü
a9 = silindir(0.0007, 0.0185, (X_ON9, C9.y, 0.00925), "z", M["turuncu"], "a9_gosterge", 16)
uygula(k9 + [a9], don_x(ACI9, C9))                         # karkas bilinmeyen bir açıda oturmuş
pim_yonu = [silindir(0.00045, 0.0022, (X_REF9 - 0.02, C9.y, 0.0016 + 0.0034 * i), "z", M["cizgi"], "pim_yonu", 12)
            for i in range(7)]                             # pimin yönü: kesikli koyu çizgi
R_SORU = 0.0125
yay9 = egri([(X_ON9 - 0.001, C9.y - R_SORU * math.sin(t), R_SORU * math.cos(t)) for t in np.linspace(0, ACI9, 40)],
            kapali=False, kalinlik=0.0003, m=M["cizgi"], ad="soru_yayi")
G9 = [halka9] + ref9 + k9 + [a9, yay9] + pim_yonu
for o in G9:
    o.visible_shadow = False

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
    yon_ = Vector(hedef) - Vector(konum)
    kam.rotation_euler = yon_.to_track_quat("-Z", "Y").to_euler()
    if orto:
        kam.data.type = "ORTHO"
        kam.data.ortho_scale = orto
    else:
        kam.data.type = "PERSP"
        kam.data.lens = odak
    kam.data.clip_start = 0.005


def goster(nesneler):
    """Yalnız verilen nesneleri çiz; ötekileri gizle."""
    acik = {o.name for o in nesneler}
    for o in sc.objects:
        if o.type in ("MESH", "CURVE"):
            o.hide_render = o.hide_viewport = o.name not in acik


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


# 1) Genel görünüş (motor tarafından)
goster(duzenek + [zemin] + g_ok)
kamera((-2.15, -1.95, 1.0), (-0.2, 0, -0.07), odak=33)
ciz("genel", (1500, 860), {
    "motor": (-1.1, -0.035, MZ), "enkoder (motorun arkasında)": (-1.17, 0, MZ + 0.06),
    "kayış": (-1.0, -0.035, 0.12), "kayar halka": (-1.07, 0, -0.02),
    "rulman": (-0.93, -0.07, -0.06), "karbon fiber şaft (2 m)": (-0.55, 0, 0.0),
    "kuadrupol": (0.0, -0.18, 0.18), "karkas: bobin + ivmeölçer (şaftın içinde)": tuple(N0["A"]),
    "yerçekimi": (-0.62, 0.42, 0.53)})

# 2) Karkas yakından
goster(G3)
kamera((C3.x - 0.30, C3.y - 0.21, 0.135), (C3.x - 0.04, C3.y, -0.004), odak=47)
ciz("karkas", (1500, 950), {
    "karbon fiber şaft (pencere açıldı)": (C3.x + 0.115, C3.y - 0.017, -0.016),
    "O-ring (iki uçta)": tuple(N3["oring"]), "A sargısının telleri": tuple(N3["A"]),
    "kapak": tuple(N3["kapak"]), "ivmeölçer kartı (kapaktaki cepte)": tuple(N3["kart"]),
    "x ekseni": tuple(N3["x"]), "y ekseni": tuple(N3["y"]),
    "kablo: güç ve veri, rotor kartına": tuple(NK3["kablo"])})

# 3) Duraklar: şaft ekseni boyunca bakış; x ekseni 12 açıda (biri dolu, ötekiler hayalet)
goster([halka6] + [o for o in k6 if o not in tel6] + k6ok["x"] + hayaletler + g6 + [yay_d] + yay_d_uc)
kamera((C6.x - 0.8, C6.y, 0.0), (C6.x, C6.y, 0.0), orto=0.105)
ciz("duraklar", (1000, 1000), {
    "yerçekimi": (XG, C6.y - 0.040, 0.0), "şaft (kesit)": tuple(Vector((XG, C6.y, 0)) + 0.0225 * d(math.radians(-130))),
    "sensörün x ekseni: 1. durak": tuple(N6["x"]),
    "dönüş: 30° adım, 12 durak": (XG, C6.y - 0.031 * math.sin(math.radians(195)), 0.031 * math.cos(math.radians(195)))})

# 4) Ters takma: aynı yerden (motor tarafından) bakış, iki takılış
uc6 = [halka6] + k6 + k6ok["x"] + [a_gost, yay6] + yukari6
goster(uc6)
kamera((C6.x - 0.8, C6.y, 0.0), (C6.x, C6.y, 0.0), orto=0.068)
for ad, T in (("terstakma1", don_x(math.radians(25), C6)),
              ("terstakma2", don_x(math.radians(-40), C6) @ cevir_z(C6))):
    uygula(k6_don, T)
    ciz(ad, (900, 900), {
        "A sargısının 0° yönü": tuple(T @ (m6 + 0.0185 * d(0.0))), "sensörün x ekseni": tuple(T @ N6["x"]),
        "yukarı": tuple(m6 + Vector((0, 0, 0.026))),
        "κ": tuple(T @ (m6 + R_YAY * d(SIGMA_GOR / 2)))})
    uygula(k6_don, T.inverted())

# 5) Dış referans neden yetmez: şaft ekseni boyunca, motor tarafından bakış
goster(G9)
kamera((C9.x - 0.8, C9.y, 0.0), (C9.x, C9.y, 0.0), orto=0.10)
M9 = Vector((X_ON9, C9.y, 0.0))
ciz("dis_referans", (1000, 1000), {
    "bilezik ve pim (şaftın dışında)": (X_REF9 - 0.02, C9.y, 0.027),
    "pimin yönü: dışarıdaki sensör bunu ölçer": tuple(M9 + 0.0172 * d(0.0)),
    "A sargısının 0° yönü: bize lazım olan": tuple(M9 + 0.0185 * d(ACI9)),
    "karkas: şaftın içinde, yalnız O-ringlerle duruyor": tuple(M9 + 0.012 * d(math.radians(215))),
    "şaft (kesit)": tuple(M9 + 0.0225 * d(math.radians(140))),
    "_soru": tuple(M9 + 0.0165 * d(ACI9 / 2))})
print("bitti", flush=True)
