"""Cami için çevreli, gerçekçi render.

  blender --background --factory-startup --python-exit-code 1 \
          --python araclar/cami_render.py -- <gun|aksam|kus> [yüzde] [örnek]   ya da   <ad> blend
  ... -- tur [yüzde] [örnek] [kareler]   akşam sahnesinin çevresinden 72 kare → tur/kareler/00..71.webp
      (yarım kalırsa aynı komut kaldığı yerden sürer; deneme: tur 40 48 0,9,18)

sahneler/cami.blend değişmez; toprak, bitki, gök ve ışık yalnızca render için kurulur.
"""
import math
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

KOK = Path(__file__).resolve().parent.parent
arg = sys.argv[sys.argv.index("--") + 1 :]
SAHNE = arg[0]
BLEND = "blend" in arg[1:]
YUZDE = int(arg[1]) if len(arg) > 1 and not BLEND else 100
ORNEK = int(arg[2]) if len(arg) > 2 else 320
TUR = SAHNE == "tur"  # caminin çevresinde dönen kamera, akşam ışığıyla
AKSAM = SAHNE == "aksam" or TUR
KARE, ORTA, YARICAP = 72, (6.0, 6.5), 29.0  # kare sayısı, dönüş merkezi, kameranın uzaklığı
rng = np.random.default_rng(7)
t0 = time.time()

bpy.ops.wm.open_mainfile(filepath=str(KOK / "sahneler" / "cami.blend"))
sc = bpy.context.scene
kol = bpy.data.collections.new("Cevre")  # toprak, bitki, ışık ve kamera; cami ayrı durur
sc.collection.children.link(kol)

# ======================================================== shader yardımcıları


def dug(t, tip, giris=None, **ozellik):
    n = t.nodes.new(tip)
    for k, v in ozellik.items():
        setattr(n, k, v)
    for k, v in (giris or {}).items():
        s = n.inputs[k]
        if isinstance(v, bpy.types.NodeSocket):
            t.links.new(v, s)
        else:
            s.default_value = v
    return n


def mix(t, f, a, b, mod="MIX"):
    rgb = lambda c: c if isinstance(c, bpy.types.NodeSocket) else (*c, 1.0)
    return dug(t, "ShaderNodeMix", {0: f, 6: rgb(a), 7: rgb(b)}, data_type="RGBA", blend_type=mod).outputs[2]


def mat_(t, op, a, b=0.0, sinir=False):
    return dug(t, "ShaderNodeMath", {0: a, 1: b}, operation=op, use_clamp=sinir).outputs[0]


def aralik(t, v, a, b, c=0.0, d=1.0):
    return dug(t, "ShaderNodeMapRange", {0: v, 1: a, 2: b, 3: c, 4: d}, interpolation_type="SMOOTHSTEP").outputs[0]


def gurultu(t, vek, olcek, detay=4.0, puruz=0.55, bozul=0.0):
    return dug(t, "ShaderNodeTexNoise", {"Vector": vek, "Scale": olcek, "Detail": detay, "Roughness": puruz, "Distortion": bozul}).outputs[0]


def hexc(h):
    k = [int(h.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in k)


def temiz(m):
    """Malzemenin düğümlerini sıfırlar; (ağaç, principled, çıkış, dünya konumu) verir."""
    t = m.node_tree
    t.nodes.clear()
    b = t.nodes.new("ShaderNodeBsdfPrincipled")
    c = t.nodes.new("ShaderNodeOutputMaterial")
    t.links.new(b.outputs[0], c.inputs[0])
    return t, b, c, t.nodes.new("ShaderNodeNewGeometry").outputs["Position"]


def yeni_mat(ad):
    return temiz(bpy.data.materials.new(ad))


def bagla(t, b, **g):
    ad = {"renk": "Base Color", "puruz": "Roughness", "normal": "Normal"}
    for k, v in g.items():
        if isinstance(v, bpy.types.NodeSocket):
            t.links.new(v, b.inputs[ad[k]])
        else:
            b.inputs[ad[k]].default_value = (*v, 1.0) if isinstance(v, tuple) else v


PUS_RENK = (0.20, 0.13, 0.15) if AKSAM else (0.72, 0.56, 0.44)
PUS_BOY = 700.0 if AKSAM else 1100.0


def puslu(t, c):
    """Uzaklaştıkça havanın rengine karışır (derinlik hissi)."""
    kaynak = c.inputs[0].links[0].from_socket
    d = t.nodes.new("ShaderNodeCameraData").outputs["View Distance"]
    f = mat_(t, "SUBTRACT", 1.0, mat_(t, "EXPONENT", mat_(t, "DIVIDE", d, -PUS_BOY)))
    e = dug(t, "ShaderNodeEmission", {0: (*PUS_RENK, 1), 1: 1.0})
    m = dug(t, "ShaderNodeMixShader", {0: f, 1: kaynak, 2: e.outputs[0]})
    t.links.new(m.outputs[0], c.inputs[0])


# ======================================================== yapı malzemeleri
M = bpy.data.materials


def siva(ad, acik, koyu, doku=1.0, kir=(0.62, 0.02, 0.55)):
    t, b, c, p = temiz(M[ad])
    genis = gurultu(t, p, 0.55, 5, 0.6, 0.4)
    orta = gurultu(t, p, 5.0, 5, 0.6)
    ince = gurultu(t, p, 85.0, 3, 0.6)
    renk = mix(t, aralik(t, genis, 0.35, 0.68), koyu, acik)
    renk = mix(t, mat_(t, "MULTIPLY", aralik(t, orta, 0.45, 0.75), 0.30), renk, tuple(x * 1.12 for x in acik))
    renk = mix(t, mat_(t, "MULTIPLY", aralik(t, ince, 0.50, 0.72), 0.22), renk, tuple(x * 0.62 for x in koyu))
    # etekte toprak sıçraması, dikey hafif akıntı izleri
    z = dug(t, "ShaderNodeSeparateXYZ", {0: p}).outputs[2]
    etek = mat_(t, "MULTIPLY", aralik(t, mat_(t, "ADD", z, mat_(t, "MULTIPLY", orta, -0.55 if ad == "Siva" else -0.12)), kir[0], kir[1]), kir[2])
    renk = mix(t, etek, renk, hexc("#8A4A2A"))
    uzun = dug(t, "ShaderNodeMapping", {0: p, "Scale": (7.0, 7.0, 0.5)}).outputs[0]
    renk = mix(t, mat_(t, "MULTIPLY", aralik(t, gurultu(t, uzun, 1.0, 4), 0.55, 0.80), 0.20), renk, tuple(x * 0.7 for x in koyu))
    yuk = mat_(t, "ADD", mat_(t, "MULTIPLY", ince, 0.35), mat_(t, "MULTIPLY", orta, 1.0))
    pah = dug(t, "ShaderNodeBevel", {0: 0.022}, samples=4).outputs[0]
    n = dug(t, "ShaderNodeBump", {"Strength": 0.32 * doku, "Distance": 0.012, "Height": yuk, "Normal": pah}).outputs[0]
    bagla(t, b, renk=renk, puruz=0.93, normal=n)


siva("Siva", hexc("#D3B78B"), hexc("#B8976A"))
siva("Beton", hexc("#B0A798"), hexc("#8B8276"), 1.2, (0.10, -0.06, 0.6))
siva("Cati_Sap", hexc("#B9AD98"), hexc("#94866F"))

t, b, c, p = temiz(M["Karo"])
br = dug(t, "ShaderNodeTexBrick", {"Vector": p, "Color1": (*hexc("#EDE8DF"), 1), "Color2": (*hexc("#E2DACD"), 1), "Mortar": (*hexc("#9C8F80"), 1), "Scale": 1.0, "Mortar Size": 0.004, "Mortar Smooth": 0.2, "Brick Width": 0.4, "Row Height": 0.4}, offset=0.0)
toz = aralik(t, gurultu(t, p, 1.6, 6), 0.45, 0.8)
bagla(t, b, renk=mix(t, mat_(t, "MULTIPLY", toz, 0.35), br.outputs[0], hexc("#B98A66")), puruz=aralik(t, toz, 0.0, 1.0, 0.16, 0.5),
      normal=dug(t, "ShaderNodeBump", {"Strength": 0.35, "Distance": 0.003, "Height": mat_(t, "SUBTRACT", 1.0, br.outputs[1])}).outputs[0])


def ahsap(ad, acik, koyu, puruz):
    t, b, c, p = temiz(M[ad])
    d = dug(t, "ShaderNodeMapping", {0: p, "Scale": (22.0, 22.0, 1.3)}).outputs[0]
    damar = gurultu(t, d, 1.6, 7, 0.65, 0.8)
    pah = dug(t, "ShaderNodeBevel", {0: 0.005}, samples=4).outputs[0]
    bagla(t, b, renk=mix(t, aralik(t, damar, 0.35, 0.68), koyu, acik), puruz=puruz,
          normal=dug(t, "ShaderNodeBump", {"Strength": 0.25, "Distance": 0.004, "Height": damar, "Normal": pah}).outputs[0])


ahsap("Ahsap_Koyu", hexc("#7A4E2C"), hexc("#3E2616"), 0.45)
ahsap("Ahsap_Kapi", hexc("#94602F"), hexc("#54301A"), 0.38)
for ad, r in (("Desen_Acik", "#E2B67E"), ("Desen_Orta", "#C68334"), ("Desen_Koyu", "#7A3711")):
    t, b, c, p = temiz(M[ad])
    n = gurultu(t, p, 40.0, 4)
    bagla(t, b, renk=mix(t, mat_(t, "MULTIPLY", n, 0.5), hexc(r), tuple(x * 0.6 for x in hexc(r))), puruz=0.82,
          normal=dug(t, "ShaderNodeBump", {"Strength": 0.25, "Distance": 0.006, "Height": n}).outputs[0])
t, b, c, p = temiz(M["Hali"])
n = gurultu(t, p, 220.0, 2)
bagla(t, b, renk=mix(t, n, hexc("#5E1418"), hexc("#A02A2C")), puruz=1.0, normal=dug(t, "ShaderNodeBump", {"Strength": 0.5, "Distance": 0.004, "Height": n}).outputs[0])

t, b, c, p = temiz(M["Cam"])
seffaf = dug(t, "ShaderNodeBsdfTransparent", {0: (0.88, 0.94, 0.95, 1)})
ayna = dug(t, "ShaderNodeBsdfAnisotropic", {0: (1, 1, 1, 1), 1: 0.02})
fr = mat_(t, "ADD", dug(t, "ShaderNodeFresnel", {0: 1.5}).outputs[0], 0.06)
t.links.new(dug(t, "ShaderNodeMixShader", {0: fr, 1: seffaf.outputs[0], 2: ayna.outputs[0]}).outputs[0], c.inputs[0])

t, b, c, p = temiz(M["Ampul"])
t.links.new(dug(t, "ShaderNodeEmission", {0: (1.0, 0.56, 0.20, 1), 1: 16.0 if AKSAM else 3.0}).outputs[0], c.inputs[0])

# ======================================================== arazi


def karma(i, j, tohum):
    n = (i.astype(np.int64) * 374761393 + j.astype(np.int64) * 668265263 + tohum * 1274126177) & 0x7FFFFFFF
    n = ((n ^ (n >> 13)) * 1103515245 + 12345) & 0x7FFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0


def deger(x, y, tohum):
    i, j = np.floor(x), np.floor(y)
    fx, fy = x - i, y - j
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b_ = karma(i, j, tohum), karma(i + 1, j, tohum)
    c_, d = karma(i, j + 1, tohum), karma(i + 1, j + 1, tohum)
    return (a * (1 - fx) + b_ * fx) * (1 - fy) + (c_ * (1 - fx) + d * fx) * fy


def fbm(x, y, olcek, tohum=0, okt=4):
    s, g, top = 0.0, 1.0, 0.0
    for o in range(okt):
        s = s + g * deger(x * olcek * 2**o + 17.3 * o, y * olcek * 2**o - 9.1 * o, tohum + o)
        top += g
        g *= 0.5
    return s / top


yumusat = lambda a, b_, x: (lambda k: k * k * (3 - 2 * k))(np.clip((x - a) / (b_ - a), 0, 1))
yol_x = lambda y: 6.0 + 1.3 * np.sin((np.minimum(y, 0) + 0.5) * 0.13)


def taban_uzak(x, y):
    d = np.full(np.shape(x), 1e9)
    for a, b_, c_, e in ((-0.5, 12.5, -0.5, 12.5), (3.5, 8.5, 12.5, 13.5), (10, 12.5, 12.5, 15)):
        d = np.minimum(d, np.hypot(np.maximum(np.maximum(a - x, x - b_), 0), np.maximum(np.maximum(c_ - y, y - e), 0)))
    return d


def yol(x, y):
    return (1 - yumusat(0.75, 1.35, np.abs(x - yol_x(y)) + 0.35 * (fbm(x, y, 0.9, 40) - 0.5))) * (y < -0.3)


SU_KOT = -0.030
GOL = [(4.6, -14.6, 5.6, 2.9), (11.2, -11.4, 2.6, 1.0), (-2.6, -10.2, 2.6, 0.9), (6.2, -8.0, 1.8, 0.5), (0.4, -6.2, 1.4, 0.45)] if AKSAM else []
if TUR:  # her yönden yansıma görünsün
    GOL += [(5.4, -17.2, 6.4, 3.2), (21.4, -9.4, 4.4, 3.6), (26.6, 6.0, 3.8, 6.0), (21.4, 22.4, 4.2, 3.8), (7.0, 27.6, 6.4, 3.8), (-9.6, 21.8, 4.0, 3.8), (-14.8, 6.2, 3.8, 6.0), (-9.8, -9.2, 4.2, 3.6)]


def yukseklik(x, y):
    r = np.hypot(x - 6, y - 4)
    z = (fbm(x, y, 0.06, 3) - 0.5) * 2.2 * yumusat(24, 75, r)
    z = z + (fbm(x, y, 0.8, 11) - 0.5) * 0.05 + (fbm(x, y, 4.0, 21) - 0.5) * 0.022
    z = z * yumusat(-0.4, 1.8, taban_uzak(x, y)) - 0.012 * yol(x, y)
    for cx, cy, rx, ry in GOL:
        f = 1 - np.hypot((x - cx) / rx, (y - cy) / ry) + (fbm(x, y, 0.9, 71) - 0.5) * 1.1
        z = z - 0.075 * yumusat(0.0, 0.55, f)
    return z


def ag(ad, v, yuz, mat=None, puruzsuz=False):
    """v (n,3), yuz (m,k) dizilerinden hızlı mesh."""
    v, yuz = np.asarray(v, np.float32), np.asarray(yuz, np.int32)
    me = bpy.data.meshes.new(ad)
    me.vertices.add(len(v))
    me.vertices.foreach_set("co", v.ravel())
    me.loops.add(yuz.size)
    me.loops.foreach_set("vertex_index", yuz.ravel())
    me.polygons.add(len(yuz))
    me.polygons.foreach_set("loop_start", np.arange(0, yuz.size, yuz.shape[1], dtype=np.int32))
    me.update(calc_edges=True)
    if puruzsuz:
        me.shade_smooth()
    if mat:
        me.materials.append(mat)
    return me


def nesne(ad, me, konum=(0, 0, 0), don=0.0, olc=1.0):
    o = bpy.data.objects.new(ad, me)
    o.location, o.rotation_euler, o.scale = konum, (0, 0, don), (olc,) * 3
    kol.objects.link(o)
    return o


def izgara_ag(ad, ax, ay, mat):
    X, Y = np.meshgrid(ax, ay)
    v = np.stack([X, Y, yukseklik(X, Y)], -1).reshape(-1, 3)
    n, m = len(ax), len(ay)
    i = (np.arange(m - 1)[:, None] * n + np.arange(n - 1)[None]).ravel()
    return nesne(ad, ag(ad, v, np.stack([i, i + 1, i + n + 1, i + n], 1), mat, True)), X, Y


t, b, c, p = yeni_mat("Toprak")
xyz = dug(t, "ShaderNodeSeparateXYZ", {0: p})
n1, n2, n3 = gurultu(t, p, 0.22, 6, 0.6, 0.5), gurultu(t, p, 2.3, 7, 0.62), gurultu(t, p, 38.0, 4, 0.6)
renk = mix(t, aralik(t, n1, 0.32, 0.68), hexc("#8A4526"), hexc("#B4683C"))
renk = mix(t, mat_(t, "MULTIPLY", aralik(t, n2, 0.42, 0.70), 0.55), renk, hexc("#C98A58"))
renk = mix(t, mat_(t, "MULTIPLY", aralik(t, n3, 0.52, 0.72), 0.45), renk, hexc("#5E2A16"))
yl = dug(t, "ShaderNodeAttribute", attribute_name="yol").outputs["Fac"]
renk = mix(t, mat_(t, "MULTIPLY", yl, 0.55), renk, hexc("#CF9A6C"))
tas = dug(t, "ShaderNodeTexVoronoi", {"Vector": p, "Scale": 26.0, "Randomness": 1.0}).outputs[0]
yuk = mat_(t, "ADD", mat_(t, "MULTIPLY", n3, 0.5), mat_(t, "MULTIPLY", aralik(t, tas, 0.32, 0.05), mat_(t, "SUBTRACT", 0.8, mat_(t, "MULTIPLY", yl, 0.6))))
puruz = 0.96
guc = 0.75
if AKSAM:  # yağmur sonrası: su kenarı koyu ve parlak
    islak = aralik(t, mat_(t, "ADD", xyz.outputs[2], mat_(t, "MULTIPLY", n2, -0.02)), 0.012, -0.034)
    renk = mix(t, mat_(t, "ADD", mat_(t, "MULTIPLY", islak, 0.45), 0.30), renk, hexc("#3A170B"))
    puruz = aralik(t, islak, 0.0, 1.0, 0.72, 0.16)
    guc = 0.6
bagla(t, b, renk=renk, puruz=puruz, normal=dug(t, "ShaderNodeBump", {"Strength": guc, "Distance": 0.02, "Height": yuk}).outputs[0])
puslu(t, c)
TOPRAK = M["Toprak"]


def yol_yaz(o, X, Y):
    a = o.data.attributes.new("yol", "FLOAT", "POINT")
    a.data.foreach_set("value", yol(X, Y).astype(np.float32).ravel())


sik = lambda a, b_, ad: np.linspace(a, b_, ad)
yakin_x = np.concatenate([-14 - (sik(1, 0, 60)[:-1] ** 2) * 120, sik(-14, 28, 420), 28 + (sik(0, 1, 60)[1:] ** 2) * 120])
yakin_y = np.concatenate([-22 - (sik(1, 0, 60)[:-1] ** 2) * 110, sik(-22, 20, 420), 20 + (sik(0, 1, 60)[1:] ** 2) * 130])
if TUR:
    yakin_x = np.concatenate([-22 - (sik(1, 0, 60)[:-1] ** 2) * 120, sik(-22, 34, 560), 34 + (sik(0, 1, 60)[1:] ** 2) * 120])
    yakin_y = np.concatenate([-23 - (sik(1, 0, 60)[:-1] ** 2) * 110, sik(-23, 35, 580), 35 + (sik(0, 1, 60)[1:] ** 2) * 120])
yol_yaz(*izgara_ag("Arazi", yakin_x, yakin_y, TOPRAK))
uz = [[s * k, q * k, -2.2 if k > 200 else -0.9] for k in (110, 2500) for s, q in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
nesne("Ufuk", ag("Ufuk", uz, [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)], TOPRAK))

if AKSAM:
    t, b, c, p = yeni_mat("Su")
    bagla(t, b, renk=hexc("#2A140C"), puruz=0.015, normal=dug(t, "ShaderNodeBump", {"Strength": 0.05, "Distance": 0.01, "Height": gurultu(t, p, 3.0, 2)}).outputs[0])
    su_alan = [(-9, -19.5, SU_KOT), (15, -19.5, SU_KOT), (15, -4.5, SU_KOT), (-9, -4.5, SU_KOT)]
    if TUR:
        su_alan = [(ORTA[0] + 27.5 * math.cos(q), ORTA[1] + 27.5 * math.sin(q), SU_KOT) for q in np.arange(64) * math.pi / 32]
    nesne("Su", ag("Su", su_alan, [tuple(range(len(su_alan)))], M["Su"]))

# ======================================================== bitkiler


def yaprak_mat(ad, renkler, gecir=0.35, puruz=0.55, pus=True):
    t, b, c, p = yeni_mat(ad)
    r = t.nodes.new("ShaderNodeNewGeometry").outputs["Random Per Island"]
    o = t.nodes.new("ShaderNodeObjectInfo").outputs["Random"]
    renk = mix(t, r, hexc(renkler[0]), hexc(renkler[1]))
    renk = mix(t, mat_(t, "MULTIPLY", o, 0.45), renk, hexc(renkler[2]))
    bagla(t, b, renk=renk, puruz=puruz)
    tr = dug(t, "ShaderNodeBsdfTranslucent", {0: mix(t, 0.35, renk, (0.9, 0.85, 0.2))})
    t.links.new(dug(t, "ShaderNodeMixShader", {0: gecir, 1: b.outputs[0], 2: tr.outputs[0]}).outputs[0], c.inputs[0])
    if pus:
        puslu(t, c)
    return M[ad]


OT = yaprak_mat("Ot", ("#9A8740", "#CDB06A", "#6F7A34"), 0.30)
YAPRAK = yaprak_mat("Yaprak", ("#3F5E22", "#6C8433", "#2F4A1E"), 0.30)
PALMIYE = yaprak_mat("Palmiye", ("#3E6626", "#6F8E38", "#55702A"), 0.25, 0.38)
CICEK = yaprak_mat("Cicek", ("#B3125E", "#E0408C", "#8C1050"), 0.35)
t, b, c, p = yeni_mat("Govde")
n = gurultu(t, dug(t, "ShaderNodeMapping", {0: p, "Scale": (9, 9, 2.2)}).outputs[0], 1.0, 6, 0.65)
bagla(t, b, renk=mix(t, aralik(t, n, 0.35, 0.7), hexc("#4A3626"), hexc("#94795A")), puruz=0.95, normal=dug(t, "ShaderNodeBump", {"Strength": 0.8, "Distance": 0.03, "Height": n}).outputs[0])
puslu(t, c)
GOVDE = M["Govde"]
t, b, c, p = yeni_mat("Tas")
r = t.nodes.new("ShaderNodeObjectInfo").outputs["Random"]
bagla(t, b, renk=mix(t, r, hexc("#7A4A34"), hexc("#A98A72")), puruz=0.9, normal=dug(t, "ShaderNodeBump", {"Strength": 0.4, "Distance": 0.01, "Height": gurultu(t, p, 60.0, 4)}).outputs[0])
t, b, c, p = yeni_mat("Badana")
n = gurultu(t, p, 14.0, 5)
bagla(t, b, renk=mix(t, aralik(t, n, 0.5, 0.75), hexc("#EDE6D8"), hexc("#A8785A")), puruz=0.9)
t, b, c, p = yeni_mat("Comlek")
n = gurultu(t, p, 9.0, 5)
bagla(t, b, renk=mix(t, n, hexc("#8B4526"), hexc("#C27547")), puruz=0.7)


def tup(yol3, yari, kenar=8):
    """Kırık çizgi boyunca incelen boru: (köşeler, yüzler)."""
    yol3, yari = np.asarray(yol3, float), np.asarray(yari, float)
    tan = np.gradient(yol3, axis=0)
    tan /= np.linalg.norm(tan, axis=1, keepdims=True) + 1e-9
    ref = np.where(np.abs(tan[:, 2:3]) > 0.92, [[1.0, 0, 0]], [[0, 0, 1.0]])
    a = np.cross(tan, ref)
    a /= np.linalg.norm(a, axis=1, keepdims=True) + 1e-9
    b_ = np.cross(tan, a)
    f = np.arange(kenar) * 2 * np.pi / kenar
    v = yol3[:, None] + yari[:, None, None] * (np.cos(f)[None, :, None] * a[:, None] + np.sin(f)[None, :, None] * b_[:, None])
    i = (np.arange(len(yol3) - 1)[:, None] * kenar + np.arange(kenar)[None]).ravel()
    j = (np.arange(len(yol3) - 1)[:, None] * kenar + (np.arange(kenar)[None] + 1) % kenar).ravel()
    return v.reshape(-1, 3), np.stack([i, j, j + kenar, i + kenar], 1)


def birlestir(ad, gruplar):
    """[(köşe, yüz, malzeme)] → tek mesh."""
    vs, fs, mi, mats, kay = [], [], [], [], 0
    for v, f, m in gruplar:
        if m not in mats:
            mats.append(m)
        vs.append(v)
        fs.append(np.asarray(f) + kay)
        mi.append(np.full(len(f), mats.index(m), np.int32))
        kay += len(v)
    me = ag(ad, np.concatenate(vs), np.concatenate(fs), None, True)
    for m in mats:
        me.materials.append(m)
    me.polygons.foreach_set("material_index", np.concatenate(mi))
    return me


def yapraklar(r, merkez, boy, en, yukari=0.4):
    n = len(merkez)
    d = r.normal(size=(n, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    nrm = r.normal(size=(n, 3)) + [0, 0, yukari * 2]
    s = np.cross(nrm, d)
    s /= np.linalg.norm(s, axis=1, keepdims=True) + 1e-9
    L = (boy * r.uniform(0.7, 1.3, n))[:, None]
    W = (en * r.uniform(0.7, 1.3, n))[:, None]
    v = np.stack([merkez, merkez + d * L * 0.5 + s * W, merkez + d * L, merkez + d * L * 0.5 - s * W], 1).reshape(-1, 3)
    return v, np.arange(n * 4).reshape(-1, 4)


def agac(tohum, boy, yayvan, yaprak_say, derin=5, cicek=0.0, yb=0.13):
    r = np.random.default_rng(tohum)
    parca, uclar = [], []

    def dal(p0, yon, uzun, kalin, sev):
        k = 5
        pts, q, y = [p0], p0, yon
        for _ in range(k):
            y = y + r.normal(size=3) * 0.13 + np.array([0, 0, 0.05 if sev else 0.0])
            y /= np.linalg.norm(y)
            q = q + y * uzun / k
            pts.append(q)
        uc = kalin * 0.62
        parca.append((*tup(pts, np.linspace(kalin * (1.35 if sev == 0 else 1), uc, k + 1), 9 if sev < 2 else 5), GOVDE))
        if sev >= derin - 2:
            uclar.extend(pts[2:])
        if sev < derin:
            say = r.integers(3, 5) if sev == 0 else r.integers(2, 4)
            faz = r.uniform(0, 6.28)
            for i in range(say):
                f = faz + 6.28 * i / say + r.normal() * 0.3
                ac = r.uniform(0.45, 0.95) * yayvan
                eks = np.cross(y, [0.3, 0.9, 0.2])
                eks /= np.linalg.norm(eks)
                e2 = np.cross(y, eks)
                yy = y * math.cos(ac) + (eks * math.cos(f) + e2 * math.sin(f)) * math.sin(ac)
                dal(pts[-1] if i else pts[-2], yy, uzun * r.uniform(0.62, 0.82), uc * (0.8 if i else 0.7), sev + 1)

    dal(np.zeros(3), np.array([r.normal() * 0.06, r.normal() * 0.06, 1.0]), boy * 0.30, boy * 0.030, 0)
    u = np.array(uclar)
    m = u[r.integers(0, len(u), yaprak_say)] + r.normal(size=(yaprak_say, 3)) * boy * 0.035
    g = list(parca)
    k = int(yaprak_say * cicek)
    g.append((*yapraklar(r, m[k:], yb, yb * 0.27), YAPRAK))
    if k:
        g.append((*yapraklar(r, m[:k], yb * 0.8, yb * 0.42), CICEK))
    return birlestir(f"Agac{tohum}", g)


def palmiye(tohum, boy):
    r = np.random.default_rng(tohum)
    s = np.linspace(0, 1, 26)
    eg, yo = r.uniform(0.5, 1.4), r.uniform(0, 6.28)
    gov = np.stack([np.cos(yo) * eg * s**1.8, np.sin(yo) * eg * s**1.8, boy * s], 1)
    yar = 0.17 - 0.06 * s + 0.10 * np.exp(-s * 18) + 0.008 * np.sin(np.arange(26) * 2.6)
    g = [(*tup(gov, yar, 14), GOVDE)]
    tepe = gov[-1]
    for i in range(30):
        yuk = 1.25 - 1.75 * (i / 29) ** 0.9 + r.normal() * 0.06
        az = i * 2.39996 + r.normal() * 0.12
        L = r.uniform(2.7, 3.5) * (0.8 if i < 4 else 1)
        k = 34
        u = np.linspace(0, 1, k)
        eg_ = yuk - 1.55 * u**1.5
        adim = L / (k - 1)
        rr = np.concatenate([[0], np.cumsum(np.cos(eg_[:-1]) * adim)])
        zz = np.concatenate([[0], np.cumsum(np.sin(eg_[:-1]) * adim)])
        yon = np.array([math.cos(az), math.sin(az), 0])
        yan = np.array([-math.sin(az), math.cos(az), 0])
        om = tepe + rr[:, None] * yon + zz[:, None] * [0, 0, 1.0]
        g.append((*tup(om, 0.022 * (1 - 0.85 * u), 5), PALMIYE))
        tan = np.gradient(om, axis=0)
        tan /= np.linalg.norm(tan, axis=1, keepdims=True)
        for taraf in (-1, 1):
            sec = np.arange(4, k)
            uz = 0.62 * np.sin(np.pi * np.clip(u[sec], 0.06, 0.985)) ** 0.6 * r.uniform(0.85, 1.1, len(sec))
            d = yan * taraf * 0.80 + tan[sec] * 0.55 + np.array([0, 0, -0.18]) + r.normal(size=(len(sec), 3)) * 0.07
            d /= np.linalg.norm(d, axis=1, keepdims=True)
            en = tan[sec] * 0.022
            a = om[sec]
            o_ = a + d * uz[:, None] * 0.5
            e_ = a + d * uz[:, None] + np.array([0, 0, -1.0]) * uz[:, None] * 0.32
            v = np.stack([a - en, a + en, o_ + en, o_ - en, e_ + en * 0.15, e_ - en * 0.15], 1).reshape(-1, 3)
            b0 = np.arange(len(sec))[:, None] * 6
            g.append((v, np.concatenate([b0 + [0, 1, 2, 3], b0 + [3, 2, 4, 5]]), PALMIYE))
    return birlestir(f"Palmiye{tohum}", g)


def ot_kumesi(tohum, say=34, boy=0.34):
    r = np.random.default_rng(tohum)
    vs, fs = [], []
    for i in range(say):
        a, r0 = r.uniform(0, 6.28), 0.07 * math.sqrt(r.uniform())
        k = np.array([math.cos(a), math.sin(a), 0]) * r0
        yo = a + r.normal() * 0.7
        d, e = np.array([math.cos(yo), math.sin(yo), 0]), np.array([-math.sin(yo), math.cos(yo), 0])
        h, eg = boy * r.uniform(0.45, 1.25), r.uniform(0.10, 0.75)
        w = 0.0042 * r.uniform(0.7, 1.4)
        pts = [k + d * h * eg * s**2 + np.array([0, 0, h * s * (1 - 0.25 * eg * s)]) for s in (0, 0.4, 0.75, 1.0)]
        b0 = len(vs)
        for q, g_ in zip(pts, (1.0, 0.9, 0.6, 0.08)):
            vs += [q - e * w * g_, q + e * w * g_]
        fs += [(b0 + 2 * j, b0 + 2 * j + 1, b0 + 2 * j + 3, b0 + 2 * j + 2) for j in range(3)]
    return ag(f"Ot{tohum}", vs, fs, OT)


def serp(ad, me, x, y, olc, z=None):
    """Aynı mesh'i her noktaya rastgele dönüşle kopyalar (yüz üzerinden örnekleme)."""
    n = len(x)
    if n == 0:
        return
    z = yukseklik(x, y) - 0.005 if z is None else z
    a = rng.uniform(0, 2 * np.pi, n)
    kos = np.stack([a + np.pi / 4 + i * np.pi / 2 for i in range(4)], 1)
    rr = (olc / math.sqrt(2))[:, None]
    v = np.stack([x[:, None] + rr * np.cos(kos), y[:, None] + rr * np.sin(kos), np.repeat(z[:, None], 4, 1)], -1).reshape(-1, 3)
    tas = nesne(ad + "_yer", ag(ad + "_yer", v, np.arange(n * 4).reshape(-1, 4)))
    tas.instance_type = "FACES"
    tas.use_instance_faces_scale = True
    tas.show_instancer_for_render = False
    tas.show_instancer_for_viewport = False
    nesne(ad, me).parent = tas


# kameralar: (konum, hedef, odak, dikey kaydırma ya da None → serbest eğim)
KAMERA = {
    "gun": ((20.4, -13.4, 3.30), (6.5, 5.6), 34, 0.050),
    "aksam": ((5.05, -21.6, 1.00), (6.35, 6.0), 40, 0.045),
    "kus": ((27.5, -19.0, 16.0), (6.6, 6.6, 3.0), 39, None),
    "tur": ((ORTA[0], ORTA[1] - YARICAP, 1.50), ORTA, 33, 0.151),  # kare biçim: dik telefonda da ekranı doldurur
}
kam_yer = np.array(KAMERA[SAHNE][0][:2])


def hatta(x, y):
    """Kamera ile cami arasındaki hatta uzaklık (önü kapanmasın)."""
    if TUR:  # ağaç ve çalılar yalnızca kamera halkasının dışında
        r_ = np.hypot(x - ORTA[0], y - ORTA[1])
        return np.where(r_ < YARICAP + 4, 0.0, r_ - 23)
    a, b_ = kam_yer, np.array([6.0, 6.0])
    d = b_ - a
    s = np.clip(((x - a[0]) * d[0] + (y - a[1]) * d[1]) / (d @ d), 0, 1)
    return np.hypot(x - a[0] - s * d[0], y - a[1] - s * d[1])


# otlar
n = 60000
x, y = rng.uniform(-45, 55, n), rng.uniform(-40, 60, n)
yogun = yumusat(0.47, 0.66, fbm(x, y, 0.16, 90)) * 0.85 + 0.10
kenar = np.exp(-((taban_uzak(x, y) - 0.25) ** 2) / 0.05) * 0.55
sec = (rng.uniform(size=n) < np.maximum(yogun, kenar)) & (taban_uzak(x, y) > 0.10) & (yol(x, y) < 0.12) & (np.hypot(x - kam_yer[0], y - kam_yer[1]) > (3.2 if AKSAM else 1.6))
if AKSAM:
    sec &= yukseklik(x, y) > SU_KOT + 0.012
if TUR:
    sec &= np.abs(np.hypot(x - ORTA[0], y - ORTA[1]) - YARICAP) > 3.0
x, y = x[sec], y[sec]
tur = rng.integers(0, 3, len(x))
for i in range(3):
    k = tur == i
    serp(f"Ot_{i}", ot_kumesi(100 + i, boy=(0.20, 0.29, 0.40)[i]), x[k], y[k], rng.uniform(0.55, 1.35, k.sum()))


def cakil(tohum):
    import bmesh

    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=0.5)
    r = np.random.default_rng(tohum)
    k = r.normal(size=(5, 3)) * 2.2
    for v in bm.verts:
        s = 1 + 0.13 * sum(math.sin(v.co.dot(Vector(q)) * 1.6 + i) for i, q in enumerate(k)) / 2
        v.co = Vector((v.co.x * s * 1.15, v.co.y * s * 0.9, v.co.z * s * 0.62))
    me = bpy.data.meshes.new("Cakil")
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    return me


n = 9000
x, y = rng.uniform(-18, 32, n), rng.uniform(-24, 34 if TUR else 24, n)
sec = (taban_uzak(x, y) > 0.08) & (rng.uniform(size=n) > yol(x, y) * 0.8)
x, y = x[sec], y[sec]
for i in range(2):
    me = cakil(i)
    me.materials.append(M["Tas"])
    k = np.arange(len(x)) % 2 == i
    serp(f"Cakil_{i}", me, x[k], y[k], 0.018 + 0.075 * rng.uniform(size=k.sum()) ** 5)
# yol kenarı badanalı taşlar
yy = np.arange(-1.2, -9.6 if AKSAM else -15.0, -0.52)
for i, taraf in enumerate((-1, 1)):
    me = cakil(20 + i)
    me.materials.append(M["Badana"])
    y = yy + rng.normal(size=len(yy)) * 0.05
    x = yol_x(y) + taraf * 1.42 + rng.normal(size=len(yy)) * 0.04
    serp(f"Badana_{i}", me, x, y, rng.uniform(0.13, 0.20, len(yy)), np.maximum(yukseklik(x, y), -0.03) + 0.012)

# palmiyeler
PALMIYELER = [(-6.2, 9.5, 8.2, 0.4), (-8.6, 13.0, 9.6, 2.2), (17.8, 21.5, 9.4, 4.0), (-11.0, 4.0, 7.2, 1.0), (21.5, 26.0, 8.2, 5.2), (3.5, 27.0, 10.2, 3.1), (-15.5, 19.0, 8.8, 0.0)]
if TUR:  # yakındakiler camiye yanaşık, ötekiler kamera halkasının dışında
    PALMIYELER = [(-5.4, 15.4, 8.2, 0.4), (-7.2, 18.2, 9.6, 2.2), (20.5, 37.0, 9.6, 4.0), (0.5, 41.8, 9.0, 3.1), (-27.0, 33.0, 9.4, 1.0), (30.0, 38.0, 10.0, 5.2), (45.0, 10.0, 9.0, 0.0), (36.0, -20.0, 9.6, 2.0), (-31.0, -8.0, 9.0, 4.4), (-14.0, -30.0, 9.8, 0.7), (16.0, -34.0, 8.8, 3.6)]
for i, (px, py, b_, d) in enumerate(PALMIYELER):
    nesne(f"P{i}", palmiye(30 + i, b_), (px, py, float(yukseklik(np.array([px]), np.array([py]))[0]) - 0.05), d)
# savan ağaçları: arka plan kuşağı
turler = [agac(1, 8.5, 0.95, 42000), agac(2, 10.0, 0.85, 48000), agac(3, 7.0, 1.15, 36000)]
yer = [(-14.5, 27.0), (27.0, 36.0) if AKSAM else (12.0, 34.0), (29.0, 17.0)]
if TUR:
    yer = [(-30.0, 30.0), (24.0, 44.0), (46.0, 0.0)]
while len(yer) < 110:
    a, r_ = rng.uniform(0, 6.283), rng.uniform(30, 125) ** 1.0
    q = np.array([6 + r_ * math.cos(a), 4 + r_ * math.sin(a)])
    if hatta(*q) > 13 and np.hypot(*(q - kam_yer)) > 16 and all(np.hypot(q[0] - s[0], q[1] - s[1]) > 5.5 for s in yer):
        yer.append(tuple(q))
for i, (ax, ay) in enumerate(yer):
    zz = float(yukseklik(np.array([ax]), np.array([ay]))[0])
    nesne(f"A{i}", turler[i % 3], (ax, ay, zz - 0.1), rng.uniform(0, 6.28), rng.uniform(0.75, 1.25))
# begonviller: cami köşelerinde renk
for i, (ax, ay, o_) in enumerate([(-1.9, 0.9, 1.0), (-2.3, 3.2, 0.8), (14.4, 5.9, 0.85), (13.9, 11.0, 0.9)]):
    nesne(f"B{i}", agac(50 + i, 2.1, 1.1, 6500, derin=4, cicek=0.62, yb=0.075), (ax, ay, -0.03), i * 1.7, o_)

# çalılar: boş toprağı canlandırır
cali = [agac(70 + i, 1.5, 1.25, 4200, derin=3, yb=0.085) for i in range(2)]
say = 0
while say < 46:
    a, r_ = rng.uniform(0, 6.283), rng.uniform(13, 46)
    ax, ay = 6 + r_ * math.cos(a), 5 + r_ * math.sin(a)
    if taban_uzak(ax, ay) > 3 and abs(ax - yol_x(ay)) > 4 and np.hypot(ax - kam_yer[0], ay - kam_yer[1]) > 7 and hatta(ax, ay) > 6 and (not TUR or yukseklik(np.array([ax]), np.array([ay]))[0] > -0.02):
        nesne(f"C{say}", cali[say % 2], (ax, ay, -0.04), rng.uniform(0, 6.28), rng.uniform(0.45, 1.0))
        say += 1

# verandada iki toprak küp
prof = [(0.10, 0), (0.17, 0.05), (0.235, 0.20), (0.24, 0.30), (0.20, 0.42), (0.13, 0.50), (0.12, 0.53), (0.15, 0.56), (0.135, 0.56), (0.105, 0.52), (0.10, 0.45)]
k = 40
f = np.arange(k) * 2 * np.pi / k
v = np.concatenate([np.stack([r_ * np.cos(f), r_ * np.sin(f), np.full(k, z)], 1) for r_, z in prof])
i, j = np.meshgrid(np.arange(k), np.arange(len(prof) - 1))
i, j = i.ravel(), j.ravel()
kup = ag("Kup", v, np.stack([j * k + i, j * k + (i + 1) % k, (j + 1) * k + (i + 1) % k, (j + 1) * k + i], 1), M["Comlek"], True)
for px, py, o_ in ((3.92, 3.18, 1.0), (4.30, 3.22, 0.72), (8.05, 3.18, 1.05)):
    nesne("Kup", kup, (px, py, 0.308), 0, o_)

# ======================================================== gök
w = bpy.data.worlds.new("Gok")
sc.world = w
t = w.node_tree
t.nodes.clear()
yon = dug(t, "ShaderNodeVectorMath", {0: t.nodes.new("ShaderNodeTexCoord").outputs["Generated"]}, operation="NORMALIZE").outputs[0]
s_ = dug(t, "ShaderNodeSeparateXYZ", {0: yon})
zz = s_.outputs[2]


def rampa(duraklar):
    r = dug(t, "ShaderNodeValToRGB", {0: aralik(t, zz, 0, 1)})
    # MapRange doğrusal olsun ki duraklar sinüs(yükseklik) ile eşleşsin
    r.inputs[0].links[0].from_node.interpolation_type = "LINEAR"
    e = r.color_ramp.elements
    while len(e) < len(duraklar):
        e.new(0.5)
    for k_, (p_, c_) in zip(e, duraklar):
        k_.position, k_.color = p_, (*c_, 1)
    r.color_ramp.interpolation = "EASE"
    return r.outputs[0]


if AKSAM:
    G_AZ, G_YUK = math.radians(112), math.radians(2)  # gün batımı caminin arkasında, solda
    gunes_yani = rampa([(0.0, (1.35, 0.50, 0.13)), (0.045, (1.10, 0.36, 0.15)), (0.11, (0.52, 0.21, 0.24)), (0.21, (0.13, 0.13, 0.29)), (0.42, (0.030, 0.055, 0.17)), (1.0, (0.012, 0.026, 0.095))])
    karsi = rampa([(0.0, (0.40, 0.20, 0.19)), (0.065, (0.22, 0.14, 0.21)), (0.16, (0.080, 0.090, 0.21)), (0.33, (0.028, 0.050, 0.15)), (0.6, (0.014, 0.028, 0.10)), (1.0, (0.012, 0.026, 0.095))])
    bulut_isik, bulut_golge = (1.15, 0.38, 0.20), (0.10, 0.075, 0.14)
else:
    G_AZ, G_YUK = math.radians(-128), math.radians(17)  # güneş ön soldan, alçak
    gunes_yani = rampa([(0.0, (1.30, 0.86, 0.50)), (0.08, (1.02, 0.78, 0.55)), (0.22, (0.56, 0.66, 0.80)), (0.45, (0.20, 0.40, 0.78)), (0.75, (0.07, 0.21, 0.60)), (1.0, (0.04, 0.15, 0.50))])
    karsi = rampa([(0.0, (0.86, 0.64, 0.52)), (0.07, (0.70, 0.60, 0.60)), (0.20, (0.36, 0.50, 0.76)), (0.42, (0.12, 0.30, 0.70)), (0.75, (0.05, 0.17, 0.54)), (1.0, (0.035, 0.13, 0.46))])
    bulut_isik, bulut_golge = (1.75, 1.28, 0.90), (0.50, 0.47, 0.58)
gv = Vector((math.cos(G_AZ) * math.cos(G_YUK), math.sin(G_AZ) * math.cos(G_YUK), math.sin(G_YUK)))
yakin = dug(t, "ShaderNodeVectorMath", {0: yon, 1: gv}, operation="DOT_PRODUCT").outputs["Value"]
gok = mix(t, aralik(t, yakin, -0.55, 0.95), karsi, gunes_yani)
# bulutlar: göğe izdüşürülmüş gürültü; güneşe doğru kaydırılmış ikinci örnek ışık yönünü verir
payda = mat_(t, "ADD", mat_(t, "MAXIMUM", zz, 0.0), 0.16)
bx, by = mat_(t, "DIVIDE", s_.outputs[0], payda), mat_(t, "DIVIDE", s_.outputs[1], payda)
kay = (3.7, 1.2, 0.0) if AKSAM else (0.4, 5.1, 0.0)


def bulut(dx, dy):
    v = dug(t, "ShaderNodeCombineXYZ", {0: mat_(t, "ADD", bx, kay[0] + dx), 1: mat_(t, "MULTIPLY", mat_(t, "ADD", by, kay[1] + dy), 1.7)}).outputs[0]
    return gurultu(t, v, 0.62 if AKSAM else 0.80, 10, 0.58, 0.35)


b1, b2 = bulut(0, 0), bulut(gv.x * 0.16, gv.y * 0.16)
yog = mat_(t, "MULTIPLY", aralik(t, b1, 0.47 if AKSAM else 0.485, 0.66 if AKSAM else 0.64), mat_(t, "MULTIPLY", aralik(t, zz, 0.015, 0.12), 0.92))
isik = aralik(t, mat_(t, "SUBTRACT", b1, b2), -0.05, 0.09)
gok = mix(t, yog, gok, mix(t, isik, bulut_golge, bulut_isik))
if AKSAM:  # ilk yıldızlar
    yl = dug(t, "ShaderNodeTexVoronoi", {"Vector": yon, "Scale": 95.0}).outputs[0]
    yil = mat_(t, "MULTIPLY", aralik(t, yl, 0.055, 0.0), mat_(t, "MULTIPLY", aralik(t, zz, 0.30, 0.62), mat_(t, "SUBTRACT", 1.0, yog)))
    gok = mix(t, yil, gok, (1.0, 0.95, 0.85))
t.links.new(dug(t, "ShaderNodeBackground", {0: gok, 1: 0.85 if AKSAM else 0.72}).outputs[0], t.nodes.new("ShaderNodeOutputWorld").inputs[0])

# ======================================================== ışıklar
SICAK = (1.0, 0.60, 0.27)


def lamba(tip, yer_, guc_, renk_=SICAK, hedef=None, **k):
    d = bpy.data.lights.new("L", tip)
    d.energy, d.color = guc_, renk_
    for a, v in k.items():
        setattr(d, a, v)
    o = bpy.data.objects.new("L", d)
    o.location = yer_
    if tip == "POINT":  # lambanın kendisi suda ışık topu gibi yansımasın
        o.visible_glossy = False
    if hedef:
        o.rotation_euler = (Vector(hedef) - Vector(yer_)).to_track_quat("-Z", "Y").to_euler()
    kol.objects.link(o)
    return o


if not AKSAM:
    g = lamba("SUN", (0, 0, 30), 9.0, (1.0, 0.74, 0.46), angle=math.radians(0.7))
    g.rotation_euler = (-gv).to_track_quat("-Z", "Y").to_euler()
ic = 0.34 if AKSAM else 0.40
for x, y in ((6, 6), (2.6, 7.2), (9.4, 7.2), (6, 10.4)):
    lamba("POINT", (x, y, 3.25), 210 * ic, shadow_soft_size=0.25)
lamba("POINT", (6, 6, 4.75), 120 * ic, shadow_soft_size=0.3)
if AKSAM:
    for x, y in ((2.075, 1.3), (6.0, 1.5), (9.925, 1.3)):
        lamba("POINT", (x, y, 2.90), 62, shadow_soft_size=0.10)
        lamba("POINT", (x, y, 3.60), 14, shadow_soft_size=0.06)
    # minare: kaide üstünden ve yerden yalayan ışık
    for dx, dy in ((0, -0.68), (0.68, 0), (-0.68, 0), (0, 0.68)):
        lamba("SPOT", (11.25 + dx, 13.75 + dy, 4.16), 420, hedef=(11.25 + dx * 0.62, 13.75 + dy * 0.62, 9.2), spot_size=math.radians(62), spot_blend=0.9, shadow_soft_size=0.03)
    lamba("POINT", (11.25, 13.75, 8.80), 14, shadow_soft_size=0.05)
    for x, y, hx, hy in ((9.6, 12.7, 10.9, 13.6), (13.6, 12.6, 11.8, 13.6)):
        lamba("SPOT", (x, y, 0.42), 130, hedef=(hx, hy, 3.4), spot_size=math.radians(70), spot_blend=0.8, shadow_soft_size=0.05)
    for x in (1.2, 4.4, 7.6, 10.8):  # sacak bandini aydinlatan yer isiklari
        lamba("SPOT", (x, -2.6, 0.06), 150, hedef=(x, 0.0, 4.1), spot_size=math.radians(75), spot_blend=1.0, shadow_soft_size=0.05)
    # kule ve cephe köşeleri
    for x in (4.2, 7.8):
        lamba("SPOT", (x, 2.75, 4.2), 42, hedef=(x, 3.6, 5.6), spot_size=math.radians(110), spot_blend=1.0, shadow_soft_size=0.05)
    for y in (3.5, 6.0, 8.5):
        lamba("SPOT", (-0.42, y, 0.36), 75 if TUR else 46, hedef=(0.1, y, 3.9), spot_size=math.radians(85), spot_blend=0.9, shadow_soft_size=0.04)

if TUR:  # öteki cepheler de aydınlansın
    for y in (3.5, 6.0, 8.5):
        lamba("SPOT", (12.42, y, 0.36), 75, hedef=(11.9, y, 3.9), spot_size=math.radians(85), spot_blend=0.9, shadow_soft_size=0.04)
    for x, y in ((1.9, 12.0), (5.0, 13.0), (7.0, 13.0), (9.3, 12.0)):
        lamba("SPOT", (x, y + 0.42, 0.36), 75, hedef=(x, y - 0.1, 3.9), spot_size=math.radians(85), spot_blend=0.9, shadow_soft_size=0.04)
    for x, y, hx, hy in ((12.42, 13.75, 11.95, 13.75), (11.25, 14.92, 11.25, 14.45)):
        lamba("SPOT", (x, y, 0.36), 60, hedef=(hx, hy, 3.8), spot_size=math.radians(85), spot_blend=0.9, shadow_soft_size=0.04)

# ======================================================== kamera
yer_, hed, odak, kaydir = KAMERA[SAHNE]
kd = bpy.data.cameras.new("Kamera")
kd.lens, kd.clip_end = odak, 6000
ko = bpy.data.objects.new("Kamera", kd)
ko.location = yer_
if kaydir is None:
    ko.rotation_euler = (Vector(hed) - Vector(yer_)).to_track_quat("-Z", "Y").to_euler()
else:  # mimari fotoğraf gibi: kamera terazide, dikeyler dik
    ko.rotation_euler = (math.pi / 2, 0, math.atan2(-(hed[0] - yer_[0]), hed[1] - yer_[1]))
    kd.shift_y = kaydir
kol.objects.link(ko)
sc.camera = ko

if AKSAM:  # ince hilal: aydınlık yüzü batan güneşe bakar
    az = math.atan2(hed[1] - yer_[1], hed[0] - yer_[0]) + math.radians(1.6)
    yk = math.radians(14.3)
    u = Vector((math.cos(az) * math.cos(yk), math.sin(az) * math.cos(yk), math.sin(yk)))
    R, r2, kk = 1.0, 0.93, 0.20
    a0 = math.acos((R * R + kk * kk - r2 * r2) / (2 * R * kk))
    dis = [(R * math.cos(q), R * math.sin(q)) for q in np.linspace(a0, 2 * math.pi - a0, 60)]
    b0 = math.atan2(R * math.sin(a0), R * math.cos(a0) - kk)
    ic_ = [(kk + r2 * math.cos(q), r2 * math.sin(q)) for q in np.linspace(b0, 2 * math.pi - b0, 60)]
    v = [(p_[0], p_[1], 0) for p_ in dis] + [(p_[0], p_[1], 0) for p_ in ic_]
    t, b, c, p = yeni_mat("Ay")
    t.links.new(dug(t, "ShaderNodeEmission", {0: (1.0, 0.93, 0.78, 1), 1: 2.6}).outputs[0], c.inputs[0])
    ay = nesne("Ay", ag("Ay", v, [(i, i + 1, i + 61, i + 60) for i in range(59)], M["Ay"]), Vector(yer_) + u * 1500, 0, 1500 * math.radians(0.55))
    ay.rotation_euler = ((-u).to_track_quat("Z", "Y").to_matrix() @ __import__("mathutils").Matrix.Rotation(math.radians(52), 3, "Z")).to_euler()

# ======================================================== render
sc.render.engine = "CYCLES"
cy = sc.cycles
cy.samples, cy.use_adaptive_sampling, cy.adaptive_threshold = ORNEK, True, 0.012
cy.use_denoising, cy.denoiser = True, "OPENIMAGEDENOISE"
cy.denoising_use_gpu = True
cy.max_bounces, cy.diffuse_bounces, cy.glossy_bounces, cy.transparent_max_bounces = 9, 5, 4, 12
cy.sample_clamp_indirect = 6.0
cy.caustics_reflective = cy.caustics_refractive = False
tercih = bpy.context.preferences.addons["cycles"].preferences
aygit = "CPU"
for tur_ in ("OPTIX", "CUDA"):
    tercih.compute_device_type = tur_
    tercih.refresh_devices()
    if any(d.type == tur_ for d in tercih.devices):
        for d in tercih.devices:
            d.use = d.type == tur_
        cy.device, aygit = "GPU", tur_
        break
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = *((1920, 1920) if TUR else (2560, 1440)), YUZDE
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast" if AKSAM else "AgX - Punchy"
sc.view_settings.exposure = {"gun": 1.0, "kus": 1.05, "aksam": 0.75, "tur": 0.88}[SAHNE]
sc.render.image_settings.file_format = "PNG"
cikti = KOK / "render" / (f"cami_{SAHNE}.png" if YUZDE == 100 else f"_onizleme_{SAHNE}.png")
sc.render.filepath = str(cikti)
if BLEND:  # render almadan sahnenin tamamını Blender'da açılacak biçimde kaydet
    cy.preview_samples, cy.use_preview_denoising = 96, True
    for ekran in bpy.data.screens:
        for alan in ekran.areas:
            if alan.type != "VIEW_3D":
                continue
            v3 = alan.spaces.active
            v3.shading.type, v3.clip_end = "RENDERED", 6000
            v3.region_3d.view_perspective = "CAMERA"
            for o_ in ("show_extras", "show_floor", "show_axis_x", "show_axis_y", "show_cursor", "show_relationship_lines", "show_object_origins"):
                setattr(v3.overlay, o_, False)
    hedef = KOK / "sahneler" / f"cami_{SAHNE}.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(hedef), compress=True)
    print(f"RENDER_BILGI {hedef.name} kaydedildi, {hedef.stat().st_size / 1e6:.1f} MB, {len(sc.objects)} nesne")
    sys.exit(0)

def parilti(yol, hedef):
    """Işık halesi ve hafif kenar karartma; uzantıya göre PNG ya da WebP yazar."""
    im = bpy.data.images.load(str(yol))
    W, H = im.size
    a = np.empty(W * H * 4, np.float32)
    im.pixels.foreach_get(a)
    a = a.reshape(H, W, 4)
    rgb = a[..., :3].copy()
    parlak = rgb * np.clip((rgb.max(-1, keepdims=True) - 0.80) / 0.20, 0, 1) ** 1.5
    fy, fx = np.fft.fftfreq(H)[:, None], np.fft.rfftfreq(W)[None]
    hale = np.zeros_like(rgb)
    for sig, ag_ in ((0.004, 0.45), (0.013, 0.35), (0.040, 0.25)):
        suz = np.exp(-2 * (np.pi * sig * W) ** 2 * (fx**2 + fy**2))
        for k_ in range(3):
            hale[..., k_] += ag_ * np.fft.irfft2(np.fft.rfft2(parlak[..., k_]) * suz, s=(H, W))
    hale = np.clip(hale, 0, 1) * (0.55 if AKSAM else 0.22)
    rgb = 1 - (1 - rgb) * (1 - hale)
    yy_, xx_ = np.mgrid[-1 : 1 : H * 1j, -1 : 1 : W * 1j]
    rgb *= (1 - 0.16 * np.clip((xx_**2 * 0.75 + yy_**2 * 0.55) - 0.25, 0, 1))[..., None]
    a[..., :3] = np.clip(rgb, 0, 1)
    im.pixels.foreach_set(a.ravel())
    im.filepath_raw = str(hedef)
    if hedef.suffix == ".webp":
        im.file_format = "WEBP"
        im.save(quality=90)
    else:
        im.file_format = "PNG"
        im.save()
    bpy.data.images.remove(im)


boy = f"{sc.render.resolution_x * YUZDE // 100}x{sc.render.resolution_y * YUZDE // 100} | {ORNEK} örnek | {aygit}"
if TUR:
    secim = [int(k_) for k_ in arg[3].split(",")] if len(arg) > 3 else list(range(KARE))
    klasor = KOK / "tur" / "kareler" if YUZDE == 100 else KOK / "render"
    klasor.mkdir(parents=True, exist_ok=True)
    gecici = Path(bpy.app.tempdir) / "kare.png"
    sc.render.filepath = str(gecici)
    sc.render.use_persistent_data = True  # sahne kartta kalsın, karede yalnız kamera değişsin
    for i in secim:
        hedef = klasor / (f"{i:02d}.webp" if YUZDE == 100 else f"_tur_{i:02d}.png")
        if YUZDE == 100 and len(arg) < 4 and hedef.exists():
            continue
        t1 = time.time()
        aci = math.radians(-90 + 360 * i / KARE)  # 0 ön, 18 sağ, 36 arka, 54 sol
        ko.location = (ORTA[0] + YARICAP * math.cos(aci), ORTA[1] + YARICAP * math.sin(aci), yer_[2])
        ko.rotation_euler = (math.pi / 2, 0, aci + math.pi / 2)
        bpy.ops.render.render(write_still=True)
        t2 = time.time()
        parilti(gecici, hedef)
        print(f"RENDER_BILGI {hedef.name} | {boy} | render {t2 - t1:.0f} sn, son işlem {time.time() - t2:.0f} sn, {hedef.stat().st_size / 1024:.0f} KB", flush=True)
    sys.exit(0)
t1 = time.time()
bpy.ops.render.render(write_still=True)
parilti(cikti, cikti)
print(f"RENDER_BILGI {cikti.name} | {boy} | kurulum {t1 - t0:.0f} sn, render {time.time() - t1:.0f} sn")
