"""150 m² cami (Benin) - cizimler/cami_mimari.pdf ölçülerinden.

Eksenler: x = 0..12 (önden bakınca soldan sağa), y = 0 veranda önü, y artınca arkaya,
z = kot (±0.00 zemin). Bütün ölçüler metre.
"""
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ortak import kaydet, malzeme, yeni_sahne

yeni_sahne()

SIVA = malzeme("Siva", "#C9AE82", puruz=0.92)
IC_SIVA = malzeme("Ic_Siva", "#EFE8DA", puruz=0.9)
BETON = malzeme("Beton", "#8E8B86", puruz=0.85)
SAP = malzeme("Cati_Sap", "#A89F90", puruz=0.95)
KARO = malzeme("Karo", "#E9E6E0", puruz=0.35)
AHSAP = malzeme("Ahsap_Koyu", "#3A2618", puruz=0.55)
KAPI_AHSAP = malzeme("Ahsap_Kapi", "#6B4226", puruz=0.45)
PVC = malzeme("Cerceve", "#F2F1EE", puruz=0.35)
CAM = malzeme("Cam", "#A9C4CC", puruz=0.05)
ACIK = malzeme("Desen_Acik", "#DDB07A", puruz=0.8)
ORTA = malzeme("Desen_Orta", "#BE8238", puruz=0.8)
KOYU = malzeme("Desen_Koyu", "#743A15", puruz=0.8)
HALI = malzeme("Hali", "#7E1F22", puruz=0.98)
HALI_CIZGI = malzeme("Hali_Cizgi", "#C99A4B", puruz=0.95)
CINI = malzeme("Cini", "#1E6E78", puruz=0.25)
PIRINC = malzeme("Pirinc", "#C8963C", metal=1.0, puruz=0.25)
AMPUL = malzeme("Ampul", "#FFE2B0", puruz=0.4)

_cam = next(n for n in CAM.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
_cam.inputs["Alpha"].default_value = 0.35
CAM.surface_render_method = "BLENDED"
_amp = next(n for n in AMPUL.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
_amp.inputs["Emission Color"].default_value = (1.0, 0.62, 0.28, 1)
_amp.inputs["Emission Strength"].default_value = 1.0


# --- küçük geometri yardımcıları ------------------------------------------------
class Parca:
    """Köşe ve yüzleri toplayıp tek nesne yapar. donusum: yerel (u, d, z) → dünya."""

    def __init__(self, ad, *mats):
        self.ad, self.mats, self.bm = ad, list(mats), bmesh.new()

    def yuzler(self, noktalar, yuzler, mat=0, donusum=None):
        v = [self.bm.verts.new(donusum @ Vector(p) if donusum else p) for p in noktalar]
        for y in yuzler:
            self.bm.faces.new([v[i] for i in y]).material_index = mat

    def kutu(self, a0, a1, b0, b1, c0, c1, mat=0, donusum=None):
        n = [(a, b, c) for c in (c0, c1) for b in (b0, b1) for a in (a0, a1)]
        self.yuzler(
            n, [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)], mat, donusum
        )

    def prizma(self, kesit, w0, w1, yer, mat=0, donusum=None):
        """2B kesiti w ekseninde uzatır. yer(p, w) → 3B nokta."""
        n = len(kesit)
        nokta = [yer(p, w) for w in (w0, w1) for p in kesit]
        yuz = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
        yuz += [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)]
        self.yuzler(nokta, yuz, mat, donusum)

    def halka(self, profil, merkez, kose=32, us=2.0, mat=0):
        """Profil [(yarıçap, z)] döndürülür. us>2 ise kesit yuvarlak köşeli kare olur."""
        cx, cy = merkez
        yon = []
        for i in range(kose):
            a = 2 * math.pi * i / kose
            c, s = math.cos(a), math.sin(a)
            r = (abs(c) ** us + abs(s) ** us) ** (-1 / us)
            yon.append((c * r, s * r))
        nokta = [(cx + r * dx, cy + r * dy, z) for r, z in profil for dx, dy in yon]
        k, m = kose, len(profil)
        yuz = [tuple(range(k - 1, -1, -1)), tuple(range((m - 1) * k, m * k))]
        for j in range(m - 1):
            yuz += [(j * k + i, j * k + (i + 1) % k, (j + 1) * k + (i + 1) % k, (j + 1) * k + i) for i in range(k)]
        self.yuzler(nokta, yuz, mat)

    def izgara(self, us, vs, dolu, w0, w1, yer, mat=0):
        """us × vs hücrelerinden dolu olanları w0..w1 arasında uzatır (ortak kenarda yüz açmaz)."""
        us, vs = sorted(set(us)), sorted(set(vs))
        hucre = {
            (i, j)
            for i in range(len(us) - 1)
            for j in range(len(vs) - 1)
            if dolu((us[i] + us[i + 1]) / 2, (vs[j] + vs[j + 1]) / 2)
        }
        kose = {}

        def k(i, j, w):
            if (i, j, w) not in kose:
                kose[i, j, w] = self.bm.verts.new(yer(us[i], vs[j], (w0, w1)[w]))
            return kose[i, j, w]

        def yuz(*n):
            self.bm.faces.new(n).material_index = mat

        for i, j in hucre:
            yuz(k(i, j, 0), k(i + 1, j, 0), k(i + 1, j + 1, 0), k(i, j + 1, 0))
            yuz(k(i, j, 1), k(i, j + 1, 1), k(i + 1, j + 1, 1), k(i + 1, j, 1))
            for di, dj, a, b in ((0, -1, (0, 0), (1, 0)), (0, 1, (1, 1), (0, 1)), (-1, 0, (0, 1), (0, 0)), (1, 0, (1, 0), (1, 1))):
                if (i + di, j + dj) not in hucre:
                    a, b = (i + a[0], j + a[1]), (i + b[0], j + b[1])
                    yuz(k(*a, 0), k(*a, 1), k(*b, 1), k(*b, 0))

    def bitir(self, yumusak=False):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        me = bpy.data.meshes.new(self.ad)
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        if yumusak:
            me.shade_smooth()
            me.set_sharp_from_angle(angle=math.radians(40))
        o = bpy.data.objects.new(self.ad, me)
        bpy.context.scene.collection.objects.link(o)
        return o


def cephe(yon, konum):
    """Duvar yüzünün yerel eksenleri: u = cephe boyunca, d = dışarı, z = yukarı."""
    if yon == "on":
        return Matrix(((1, 0, 0, 0), (0, -1, 0, konum), (0, 0, 1, 0), (0, 0, 0, 1)))
    if yon == "arka":
        return Matrix(((1, 0, 0, 0), (0, 1, 0, konum), (0, 0, 1, 0), (0, 0, 0, 1)))
    if yon == "sag":
        return Matrix(((0, 1, 0, konum), (1, 0, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))
    return Matrix(((0, -1, 0, konum), (1, 0, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))  # sol


def duvar(p, eksen, u0, u1, v0, v1, z0, z1, bosluk=(), mat=0):
    """eksen 'x' ya da 'y' boyunca duvar; bosluk = [(u0, u1, z0, z1)]."""
    us, zs = [u0, u1], [z0, z1]
    for b in bosluk:
        us += b[:2]
        zs += b[2:]
    dolu = lambda u, z: not any(b[0] < u < b[1] and b[2] < z < b[3] for b in bosluk)
    yer = (lambda u, z, v: (u, v, z)) if eksen == "x" else (lambda u, z, v: (v, u, z))
    p.izgara(us, zs, dolu, v0, v1, yer, mat)


# --- çizimden okunan ölçüler -----------------------------------------------------
T = 0.15  # duvar kalınlığı
ZEMIN, SOFFIT, DOSEME, PARAPET = 0.30, 3.98, 4.10, 4.30
UST_SOFFIT, UST_DOSEME, UST_PARAPET = 5.18, 5.30, 5.50
PEN = (1.10, 2.40)  # pencere alt-üst kotu
KAPI_UST = 2.40
YAN = [4.70, 7.25, 9.80]  # yan cephe açıklık eksenleri
ARKA = [1.15, 3.00, 9.00, 10.85]  # arka cephe pencere eksenleri
ON = [1.82, 10.18]  # ön kanat pencere eksenleri
KULE = [4.15 + 0.925 * i for i in range(5)]  # aydınlık kulesi pencereleri (50x50)

pen = lambda c, g=1.0: (c - g / 2, c + g / 2, *PEN)
sag_bosluk = [pen(c) for c in YAN]
sol_bosluk = [pen(YAN[0]), pen(YAN[2]), (YAN[1] - 0.5, YAN[1] + 0.5, ZEMIN, KAPI_UST)]
on_kapi = (5.20, 6.80, ZEMIN, KAPI_UST)
kule_bosluk = [(c - 0.25, c + 0.25, 4.55, 5.05) for c in KULE]

# --- subasman ve döşemeler -------------------------------------------------------
taban = lambda x, y: (-0.5 < x < 12.5 and -0.5 < y < 12.5) or (3.5 < x < 8.5 and y < 13.5 and y > 0) or (10 < x < 12.5 and 0 < y < 15)
basamak = lambda x, y: (5 < x < 7 and y < -0.25) or (x < -0.25 and 6.5 < y < 8.0)
xs, ys = [-0.5, -0.25, 3.5, 5, 7, 8.5, 10, 12.5], [-0.5, -0.25, 6.5, 8.0, 12.5, 13.5, 15]
duz = lambda x, y, z: (x, y, z)
p = Parca("Subasman", BETON)
p.izgara(xs, ys, taban, 0.0, 0.15, duz)
p.izgara(xs, ys, lambda x, y: taban(x, y) and not basamak(x, y), 0.15, ZEMIN, duz)
p.bitir()

p = Parca("Veranda_Karo", KARO)
p.izgara(
    [0, 3.65, 5, 7, 8.35, 12], [-0.25, 0, 2.5, 3.5],
    lambda x, y: (0 < y < 2.5) or (y > 2.5 and 3.65 < x < 8.35) or (y < 0 and 5 < x < 7),
    ZEMIN, ZEMIN + 0.008, duz,
)
p.kutu(5.0, 7.0, -0.5, -0.25, 0.15, 0.158)
p.kutu(-0.5, -0.25, 6.5, 8.0, 0.15, 0.158)
p.bitir()

# --- dış duvarlar ----------------------------------------------------------------
p = Parca("Duvarlar", SIVA)
duvar(p, "y", 2.5, 12, 0, T, ZEMIN, PARAPET, sol_bosluk)
duvar(p, "y", 2.5, 12, 12 - T, 12, ZEMIN, PARAPET, sag_bosluk)
duvar(p, "x", T, 4 + T, 12 - T, 12, ZEMIN, PARAPET, [pen(c) for c in ARKA[:2]])
duvar(p, "x", 8 - T, 12 - T, 12 - T, 12, ZEMIN, PARAPET, [pen(c) for c in ARKA[2:]])
duvar(p, "y", 12, 13, 4, 4 + T, ZEMIN, PARAPET)
duvar(p, "y", 12, 13, 8 - T, 8, ZEMIN, PARAPET)
duvar(p, "x", 4 + T, 8 - T, 13 - T, 13, ZEMIN, PARAPET)
duvar(p, "x", T, 3.65, 2.5, 2.5 + T, ZEMIN, SOFFIT, [pen(ON[0])])
duvar(p, "x", 8.35, 12 - T, 2.5, 2.5 + T, ZEMIN, SOFFIT, [pen(ON[1])])
duvar(p, "y", 2.5 + T, 3.5 + T, 3.5, 3.65, ZEMIN, SOFFIT)
duvar(p, "y", 2.5 + T, 3.5 + T, 8.35, 8.5, ZEMIN, SOFFIT)
duvar(p, "x", 3.65, 8.35, 3.5, 3.5 + T, ZEMIN, SOFFIT, [on_kapi])
# aydınlık kulesi
duvar(p, "x", 3.5, 8.5, 3.5, 3.5 + T, DOSEME, UST_PARAPET, kule_bosluk)
duvar(p, "x", 3.5, 8.5, 8.5 - T, 8.5, DOSEME, UST_PARAPET, kule_bosluk)
duvar(p, "y", 3.5 + T, 8.5 - T, 3.5, 3.5 + T, DOSEME, UST_PARAPET, kule_bosluk)
duvar(p, "y", 3.5 + T, 8.5 - T, 8.5 - T, 8.5, DOSEME, UST_PARAPET, kule_bosluk)
p.bitir()

# --- veranda kirişleri, pahlar, sütunlar -----------------------------------------
KOLON = [0.10, 4.05, 7.95, 11.90]
p = Parca("Veranda_Kiris", SIVA)
p.kutu(0, 12, 0, T, 3.80, PARAPET)
p.kutu(0, 12, T, 0.20, 3.80, SOFFIT)
p.kutu(0, T, T, 2.5, 3.80, PARAPET)
p.kutu(12 - T, 12, T, 2.5, 3.80, PARAPET)
p.kutu(T, 0.20, 0.20, 2.5, 3.80, SOFFIT)
p.kutu(11.80, 12 - T, 0.20, 2.5, 3.80, SOFFIT)
for x in KOLON[1:3]:
    p.kutu(x - 0.1, x + 0.1, 0.20, 3.5, 3.80, SOFFIT)
for x in KOLON:
    p.kutu(x - 0.1, x + 0.1, 0, 0.2, 3.55, 3.80)
    pah = [(0, 3.55), (0.25, 3.80), (0, 3.80)]
    for yon in (-1, 1):
        if 0.2 < x + yon * 0.35 < 11.8:
            p.prizma(pah, 0, 0.2, lambda q, w, x=x, yon=yon: (x + yon * (0.1 + q[0]), w, q[1]))
    p.prizma(pah, x - 0.1, x + 0.1, lambda q, w: (w, 0.2 + q[0], q[1]))
p.bitir()

p = Parca("Sutunlar", SIVA)
for x in KOLON:
    p.halka([(0.1, ZEMIN), (0.1, 3.55)], (x, 0.1), kose=48)
p.bitir(yumusak=True)

# --- çatı döşemeleri ve tavan ----------------------------------------------------
p = Parca("Cati", SAP)
p.izgara(
    [T, 3.65, 4 + T, 8 - T, 8.35, 12 - T], [T, 3.65, 8.35, 12 - T, 13 - T],
    lambda x, y: (4 + T < x < 8 - T) if y > 12 - T else not (3.65 < x < 8.35 and 3.65 < y < 8.35),
    SOFFIT, DOSEME, duz,
)
p.kutu(3.65, 8.35, 3.65, 8.35, UST_SOFFIT, UST_DOSEME)
p.bitir()

p = Parca("Tavan", IC_SIVA)
p.izgara(
    [0.2, 3.95, 4.15, 7.85, 8.05, 11.8, 3.65, 8.35], [0.2, 2.5, 3.5],
    lambda x, y: (y < 2.5 or 3.65 < x < 8.35) and not (3.95 < x < 4.15 or 7.85 < x < 8.05),
    3.968, SOFFIT, duz,
)
p.izgara(
    [T, 3.65, 4 + T, 8 - T, 8.35, 12 - T], [2.65, 3.65, 8.35, 12 - T, 13 - T],
    lambda x, y: (4 + T < x < 8 - T) if y > 12 - T else (not 3.65 < x < 8.35 or y > 8.35),
    3.968, SOFFIT, duz,
)
p.kutu(3.65, 8.35, 3.65, 8.35, 5.168, UST_SOFFIT)
p.bitir()

# --- iç sıva, halı, mihrap ------------------------------------------------------
E = 0.012
p = Parca("Ic_Duvar", IC_SIVA)
duvar(p, "y", 2.65, 11.85, T, T + E, ZEMIN, SOFFIT, sol_bosluk)
duvar(p, "y", 2.65, 11.85, 12 - T - E, 12 - T, ZEMIN, SOFFIT, sag_bosluk)
duvar(p, "x", T, 4 + T, 11.85 - E, 11.85, ZEMIN, SOFFIT, [pen(c) for c in ARKA[:2]])
duvar(p, "x", 8 - T, 12 - T, 11.85 - E, 11.85, ZEMIN, SOFFIT, [pen(c) for c in ARKA[2:]])
duvar(p, "y", 11.85, 12.85, 4 + T, 4 + T + E, ZEMIN, SOFFIT)
duvar(p, "y", 11.85, 12.85, 8 - T - E, 8 - T, ZEMIN, SOFFIT)
duvar(p, "x", 4 + T, 8 - T, 12.85 - E, 12.85, ZEMIN, SOFFIT)
duvar(p, "x", 3.5, 8.5, 3.65, 3.65 + E, ZEMIN, SOFFIT, [on_kapi])
duvar(p, "x", T, 3.5, 2.65, 2.65 + E, ZEMIN, SOFFIT, [pen(ON[0])])
duvar(p, "x", 8.5, 12 - T, 2.65, 2.65 + E, ZEMIN, SOFFIT, [pen(ON[1])])
for a, b in ((3.65, 3.65 + E), (8.35 - E, 8.35)):
    duvar(p, "x", 3.65, 8.35, a, b, SOFFIT, UST_SOFFIT, kule_bosluk)
    duvar(p, "y", 3.65, 8.35, a, b, SOFFIT, UST_SOFFIT, kule_bosluk)
p.bitir()

p = Parca("Hali", HALI, HALI_CIZGI)
p.izgara(
    [T, 3.65, 4 + T, 8 - T, 8.35, 12 - T], [2.65, 3.65, 11.85, 12.85],
    lambda x, y: (4 + T < x < 8 - T) if y > 11.85 else (y > 3.65 or not 3.65 < x < 8.35),
    ZEMIN, ZEMIN + 0.015, duz,
)
for i in range(7):  # saf çizgileri
    y = 11.6 - 1.2 * i
    p.kutu(T + 0.05, 12 - T - 0.05, y, y + 0.05, ZEMIN + 0.015, ZEMIN + 0.018, 1)
p.bitir()


def kemer(g, z0, z1, n=20, sivri=0.0):
    """Üstü yuvarlak (sivri>0 ise hafif sivri) kemerin kesiti: [(u, z)]."""
    r = g / 2
    ust = [(r * math.cos(math.pi * i / n), z1 - r + r * math.sin(math.pi * i / n) * (1 + sivri * math.sin(math.pi * i / n))) for i in range(n + 1)]
    return [(-r, z0), (r, z0)] + ust


p = Parca("Mihrap", CINI, PIRINC, IC_SIVA)
yer = lambda q, w: (6 + q[0], w, q[1])
p.prizma(kemer(1.9, ZEMIN, 3.05, sivri=0.12), 12.77, 12.84, yer, 0)
p.prizma(kemer(1.5, ZEMIN, 2.75, sivri=0.12), 12.74, 12.78, yer, 1)
p.prizma(kemer(1.4, ZEMIN, 2.69, sivri=0.12), 12.72, 12.75, yer, 0)
p.bitir()

# --- desenli bantlar ------------------------------------------------------------
p = Parca("Desen_Bant", ACIK, ORTA, KOYU)


def bant(m, u0, u1, z0, z1, d=0.010):
    p.kutu(u0 - d, u1 + d, 0.0, d - 0.004, z0, z1, 0, m)
    n = max(2, round((u1 - u0) / 0.12))
    a = (u1 - u0 + 2 * d) / n
    for i in range(n + 1):  # aşağı bakan üçgenler, sırayla koyu ve orta ton
        s = u0 - d + i * a
        sol, sag = max(s - a / 2, u0 - d), min(s + a / 2, u1 + d)
        p.yuzler([(sol, d, z1), (sag, d, z1), (min(max(s, u0 - d), u1 + d), d, z0)], [(0, 1, 2)], 2 if i % 2 == 0 else 1, m)


BANT = (4.00, 4.10)
bant(cephe("on", 0), 0, 12, *BANT)
bant(cephe("sag", 12), 0, 12, *BANT)
bant(cephe("sol", 0), 0, 12, *BANT)
bant(cephe("arka", 12), 0, 4, *BANT)
bant(cephe("arka", 12), 8, 12, *BANT)
bant(cephe("arka", 13), 4, 8, *BANT)
bant(cephe("sol", 4), 12.012, 13, *BANT)
bant(cephe("sag", 8), 12.012, 13, *BANT)
for yon, k in (("on", 3.5), ("arka", 8.5), ("sol", 3.5), ("sag", 8.5)):
    bant(cephe(yon, k), 3.5, 8.5, 5.20, 5.30)
MX, MY = 11.25, 13.75  # minare ekseni
MBANT = [4.545 + 0.65 * i for i in range(7)]
for z in MBANT:
    for yon, k, c in (("on", MY - 0.5, MX), ("arka", MY + 0.5, MX), ("sol", MX - 0.5, MY), ("sag", MX + 0.5, MY)):
        bant(cephe(yon, k), c - 0.5, c + 0.5, z - 0.05, z + 0.05)
p.bitir()

# --- köşe dikmeleri (yuvarlak başlı) ---------------------------------------------
p = Parca("Kose_Dikmeleri", SIVA)


def dikme(x, y, z0, ust, r=0.078):
    prof = [(r, z0), (r, ust - r)] + [(r * math.cos(a), ust - r + r * math.sin(a)) for a in [math.pi / 2 * i / 8 for i in range(1, 8)]]
    p.halka(prof + [(r * 0.05, ust)], (x, y), kose=40, us=4.0)


h = T / 2
for x, y in ((h, h), (12 - h, h), (h, 12 - h), (12 - h, 12 - h), (4 + h, 13 - h), (8 - h, 13 - h)):
    dikme(x, y, PARAPET - 0.02, 4.47)
for x in (3.5 + h, 8.5 - h):
    for y in (3.5 + h, 8.5 - h):
        dikme(x, y, UST_PARAPET - 0.02, 5.67)
p.bitir(yumusak=True)

# --- kafesler, pencereler, kapılar ------------------------------------------------
kafes = Parca("Ahsap_Kafes", AHSAP)
cerceve = Parca("Pencere_Cerceve", PVC)
cam = Parca("Cam", CAM)
kapi = Parca("Kapilar", KAPI_AHSAP, PIRINC)


def kafes_koy(m, u0, adet, uzat=0.025):
    """u0'dan başlayan, 15 cm arayla dikey çıtalar + üç yatay kuşak."""
    for i in range(adet):
        kafes.kutu(u0 + 0.15 * i, u0 + 0.15 * i + 0.05, 0.030, 0.080, ZEMIN + 0.008, 3.30, 0, m)
    son = u0 + 0.15 * (adet - 1) + 0.05
    for z in (0.70, 2.85, 3.25):
        kafes.kutu(u0 - uzat, son + uzat, 0.0, 0.095, z, z + 0.05, 0, m)


def pencere(m, c, g, z0, z1, kanat=2, kafesli=True):
    a, b, f = c - g / 2, c + g / 2, 0.05
    for r in ((a, a + f, z0, z1), (b - f, b, z0, z1), (a + f, b - f, z0, z0 + f), (a + f, b - f, z1 - f, z1)):
        cerceve.kutu(r[0], r[1], -0.10, -0.04, r[2], r[3], 0, m)
    if kanat == 2:
        cerceve.kutu(c - 0.035, c + 0.035, -0.095, -0.045, z0 + f, z1 - f, 0, m)
    cam.yuzler([(a + f, -0.07, z0 + f), (b - f, -0.07, z0 + f), (b - f, -0.07, z1 - f), (a + f, -0.07, z1 - f)], [(0, 1, 2, 3)], 0, m)
    if kafesli:
        kafes_koy(m, c - 0.55, 8)


def kapi_kanadi(m, mentese, yon, g, aci):
    """Menteşe etrafında içeri açılan, kabartma tablalı kanat."""
    d = m @ Matrix.Translation((mentese, -0.12, 0)) @ Matrix.Rotation(-yon * math.radians(aci), 4, "Z")
    u = lambda a, b: (min(yon * a, yon * b), max(yon * a, yon * b))
    z0, z1 = ZEMIN + 0.02, KAPI_UST - 0.05
    kapi.kutu(*u(0.0, g), -0.02, 0.02, z0, z1, 0, d)
    for sut in range(2):
        for sat in range(4):
            a = 0.08 + sut * (g - 0.06) / 2
            b = a + (g - 0.06) / 2 - 0.10
            t0 = z0 + 0.10 + sat * (z1 - z0 - 0.1) / 4
            kapi.kutu(*u(a, b), -0.032, 0.032, t0, t0 + (z1 - z0 - 0.1) / 4 - 0.1, 0, d)
    kapi.kutu(*u(g - 0.07, g - 0.045), -0.06, 0.06, 1.25, 1.50, 1, d)


SAG, SOL, ARK = cephe("sag", 12), cephe("sol", 0), cephe("arka", 12)
for c in YAN:
    pencere(SAG, c, 1.0, *PEN)
pencere(SOL, YAN[0], 1.0, *PEN)
pencere(SOL, YAN[2], 1.0, *PEN)
for c in ARKA:
    pencere(ARK, c, 1.0, *PEN)
for c in ON:
    pencere(cephe("on", 2.5), c, 1.0, *PEN)
for yon, k in (("on", 3.5), ("arka", 8.5), ("sol", 3.5), ("sag", 8.5)):
    for c in KULE:
        pencere(cephe(yon, k), c, 0.5, 4.55, 5.05, kanat=1, kafesli=False)

# yan kapı: kapalı, kafesiyle
c = YAN[1]
for r in ((c - 0.5, c - 0.45, ZEMIN, KAPI_UST), (c + 0.45, c + 0.5, ZEMIN, KAPI_UST), (c - 0.45, c + 0.45, KAPI_UST - 0.05, KAPI_UST)):
    kapi.kutu(r[0], r[1], -0.13, -0.05, r[2], r[3], 0, SOL)
kapi_kanadi(SOL, c - 0.45, 1, 0.90, 0)
kafes_koy(SOL, c - 0.55, 8)

# ana kapı: kanatlar içeri, kafes kanatları iki yana açık
ONK = cephe("on", 3.5)
for r in ((5.20, 5.25, ZEMIN, KAPI_UST), (6.75, 6.80, ZEMIN, KAPI_UST), (5.25, 6.75, KAPI_UST - 0.05, KAPI_UST)):
    kapi.kutu(r[0], r[1], -0.13, -0.02, r[2], r[3], 0, ONK)
kapi_kanadi(ONK, 5.26, 1, 0.74, 82)
kapi_kanadi(ONK, 6.74, -1, 0.74, 82)
for men, yon in ((5.15, -1), (6.85, 1)):
    d = ONK @ Matrix.Translation((men, 0.0, 0)) @ Matrix.Rotation(yon * math.radians(9), 4, "Z")
    kafes_koy(d, 0.02 if yon > 0 else -0.82, 6)
for q in (kafes, cerceve, cam, kapi):
    q.bitir()

# --- minare ----------------------------------------------------------------------
p = Parca("Minare_Kaide", SIVA)
p.kutu(MX - 0.75, MX + 0.75, MY - 0.75, MY + 0.75, ZEMIN, DOSEME)
p.bitir()


def oy(hedef, *kesiciler):
    """Kesicileri hedeften çıkarır, kesicileri siler."""
    for k in kesiciler:
        mod = hedef.modifiers.new("oy", "BOOLEAN")
        mod.operation, mod.solver, mod.object = "DIFFERENCE", "EXACT", k
    dg = bpy.context.evaluated_depsgraph_get()
    yeni = bpy.data.meshes.new_from_object(hedef.evaluated_get(dg))
    eski, ad = hedef.data, hedef.name
    hedef.modifiers.clear()
    hedef.data = yeni
    bpy.data.meshes.remove(eski)
    yeni.name = ad
    for k in kesiciler:
        bpy.data.meshes.remove(k.data)


p = Parca("Minare_Govde", SIVA)
p.kutu(MX - 0.5, MX + 0.5, MY - 0.5, MY + 0.5, DOSEME, 9.25)
govde = p.bitir()
yuzler4 = [cephe("on", MY - 0.5), cephe("arka", MY + 0.5), cephe("sol", MX - 0.5), cephe("sag", MX + 0.5)]
eks = [MX, MX, MY, MY]
k1, k2, k3 = Parca("k1", SIVA), Parca("k2", SIVA), Parca("k3", SIVA)
ks = kemer(0.25, 8.60, 9.12)
k1.prizma(ks, MX - 0.6, MX + 0.6, lambda q, w: (w, MY + q[0], q[1]))
k2.prizma(ks, MY - 0.6, MY + 0.6, lambda q, w: (MX + q[0], w, q[1]))
susleme = Parca("Minare_Sus", KOYU, AHSAP)
daire = [(0.05 * math.cos(2 * math.pi * i / 24), 0.05 * math.sin(2 * math.pi * i / 24)) for i in range(24)]
for m, e in zip(yuzler4, eks):
    for z in MBANT[:6]:
        for dz in (0.44, 0.33):
            k3.kutu(e - 0.3, e + 0.3, -0.022, 0.02, z + dz - 0.011, z + dz + 0.011, 0, m)
            susleme.kutu(e - 0.3, e + 0.3, -0.03, -0.012, z + dz - 0.012, z + dz + 0.012, 1, m)
        k3.prizma(daire, -0.06, 0.02, lambda q, w, z=z, e=e: (e + q[0], w, z + 0.17 + q[1]), 0, m)
        susleme.prizma(daire, -0.07, -0.035, lambda q, w, z=z, e=e: (e + q[0], w, z + 0.17 + q[1]), 1, m)
oy(govde, k1.bitir(), k2.bitir(), k3.bitir())
susleme.bitir()

p = Parca("Minare_Tac", SIVA)
for a in (-0.42, -0.23, 0.23, 0.42):
    for x, y in ((MX + a, MY - 0.42), (MX + a, MY + 0.42), (MX - 0.42, MY + a), (MX + 0.42, MY + a)):
        if abs(a) == 0.42 and abs(abs(x - MX) - 0.42) < 1e-6 and y == MY + a and x != MX + a:
            continue  # köşeler bir kez
        dikme(x, y, 9.24, 9.42, r=0.076)
r = 0.125
kubbe = [(r, 9.24), (r, 9.55)] + [(r * math.cos(t), 9.55 + r * math.sin(t)) for t in [math.pi / 2 * i / 10 for i in range(1, 10)]]
p.halka(kubbe + [(0.01, 9.675)], (MX, MY), kose=40)
p.bitir(yumusak=True)

p = Parca("Alem", PIRINC)
p.halka(
    [(0.05, 9.665), (0.045, 9.69), (0.015, 9.70), (0.015, 9.71), (0.035, 9.735), (0.015, 9.76), (0.012, 9.77), (0.027, 9.79), (0.012, 9.81), (0.008, 9.83)],
    (MX, MY), kose=24,
)
R, ri, kay = 0.088, 0.072, 0.030
aci = math.acos((R * R + kay * kay - ri * ri) / (2 * R * kay))  # iki dairenin kesiştiği açı
dis = [(R * math.sin(t), R * math.cos(t)) for t in [aci + (2 * math.pi - 2 * aci) * i / 40 for i in range(41)]]
b0 = math.atan2(R * math.sin(aci), R * math.cos(aci) - kay)
ic = [(ri * math.sin(t), kay + ri * math.cos(t)) for t in [2 * math.pi - b0 - (2 * math.pi - 2 * b0) * i / 40 for i in range(1, 40)]]
hz = 10.0 - R * math.cos(aci)
hilal = dis + ic
n = len(dis)
for i in range(40):  # hilal: dış ve iç yay arasında dilimler
    a, b = dis[i], dis[i + 1]
    ic_tam = [dis[0]] + ic[::-1] + [dis[-1]]
    c_, d_ = ic_tam[i + 1], ic_tam[i]
    p.prizma([a, b, c_, d_], -0.012, 0.012, lambda q, w: (MX + q[0], MY + w, hz + q[1]))
bmesh.ops.remove_doubles(p.bm, verts=p.bm.verts, dist=1e-5)
p.bitir()

# --- aydınlatma gövdeleri (projede veranda ve avize var; biçimi temsilîdir) ---------
p = Parca("Avize", PIRINC, AMPUL)
p.halka([(0.012, 3.55), (0.012, 5.17)], (6, 6), kose=12)
for R_ in (0.55, 0.95):
    for i in range(48):
        a, b = 2 * math.pi * i / 48, 2 * math.pi * (i + 1) / 48
        z = 3.55 if R_ < 0.8 else 3.40
        kesit = [(R_ - 0.015, z), (R_ + 0.015, z), (R_ + 0.015, z + 0.03), (R_ - 0.015, z + 0.03)]
        p.yuzler(
            [(6 + q[0] * math.cos(t), 6 + q[0] * math.sin(t), q[1]) for t in (a, b) for q in kesit],
            [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)],
        )
        if i % (6 if R_ < 0.8 else 4) == 0:
            p.halka([(0.012, z + 0.03), (0.03, z + 0.05), (0.038, z + 0.08), (0.03, z + 0.115), (0.008, z + 0.14)], (6 + R_ * math.cos(a), 6 + R_ * math.sin(a)), kose=12, mat=1)
for i in range(4):
    t = math.pi / 2 * i
    p.prizma([(-0.008, -0.008), (0.008, -0.008), (0.008, 0.008), (-0.008, 0.008)], 0, 1,
             lambda q, w, t=t: (6 + (0.95 * (1 - w) + 0.01) * math.cos(t) - q[0] * math.sin(t), 6 + (0.95 * (1 - w) + 0.01) * math.sin(t) + q[0] * math.cos(t), 3.42 + 0.75 * w + q[1]))
p.bitir()

p = Parca("Veranda_Fener", PIRINC, AMPUL)
for x, y in ((2.075, 1.3), (6.0, 1.5), (9.925, 1.3)):
    p.halka([(0.006, 3.42), (0.006, 3.97)], (x, y), kose=8)
    p.halka([(0.02, 3.42), (0.10, 3.36), (0.115, 3.34)], (x, y), kose=8)
    p.halka([(0.07, 3.03), (0.085, 3.06), (0.085, 3.33), (0.07, 3.34)], (x, y), kose=16, mat=1)
    p.halka([(0.03, 2.97), (0.11, 3.00), (0.11, 3.03)], (x, y), kose=8)
    for i in range(8):
        t = 2 * math.pi * i / 8
        cx, cy = x + 0.103 * math.cos(t), y + 0.103 * math.sin(t)
        p.kutu(cx - 0.006, cx + 0.006, cy - 0.006, cy + 0.006, 3.02, 3.35)
p.bitir()

kaydet("cami")
