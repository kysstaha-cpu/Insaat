"""sahneler/<ad>.blend dosyasından stüdyo ışıklı render alır, render/<ad>.png yazar.

  blender --background --factory-startup --python-exit-code 1 \
          --python araclar/render_al.py -- <ad> [örnek_sayısı] [genişlik] [yükseklik]

Zemin, ışık ve kamera yalnızca render için eklenir; .blend dosyası değişmez.
"""
import math
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector

KOK = Path(__file__).resolve().parent.parent
arg = sys.argv[sys.argv.index("--") + 1 :]
ad = arg[0]
ornek, genislik, yukseklik = (int(v) for v in (arg[1:] + ["128", "1600", "1200"][len(arg) - 1 :]))

bpy.ops.wm.open_mainfile(filepath=str(KOK / "sahneler" / f"{ad}.blend"))
sahne = bpy.context.scene
bpy.context.view_layer.update()

koseler = [
    o.matrix_world @ Vector(k) for o in sahne.objects if o.type == "MESH" for k in o.bound_box
]
alt = Vector([min(k[i] for k in koseler) for i in range(3)])
ust = Vector([max(k[i] for k in koseler) for i in range(3)])
merkez = (alt + ust) / 2
boy = (ust - alt).length


def duz_malzeme(isim, renk, puruz):
    m = bpy.data.materials.new(isim)
    if m.node_tree is None:
        m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*renk, 1)
    b.inputs["Roughness"].default_value = puruz
    return m


# Zemin
bpy.ops.mesh.primitive_plane_add(size=boy * 200, location=(merkez.x, merkez.y, alt.z))
bpy.context.object.data.materials.append(duz_malzeme("Render_Zemin", (0.6, 0.6, 0.6), 0.7))

# Işık: yumuşak güneş + ortam ışığı (model boyundan bağımsız)
gunes = bpy.data.objects.new("Render_Gunes", bpy.data.lights.new("Render_Gunes", "SUN"))
gunes.data.energy = 3.0
gunes.data.angle = math.radians(12)
gunes.rotation_euler = Vector((0.6, 0.45, -1.1)).to_track_quat("-Z", "Y").to_euler()
sahne.collection.objects.link(gunes)
dunya = bpy.data.worlds.new("Render_Dunya")
if dunya.node_tree is None:
    dunya.use_nodes = True
arka = next(n for n in dunya.node_tree.nodes if n.type == "BACKGROUND")
arka.inputs["Color"].default_value = (0.85, 0.92, 1.0, 1)
arka.inputs["Strength"].default_value = 0.6
sahne.world = dunya

# Kamera: modelin tamamı kadraja girecek uzaklık
sahne.render.resolution_x, sahne.render.resolution_y = genislik, yukseklik
sahne.render.resolution_percentage = 100
kam = bpy.data.objects.new("Render_Kamera", bpy.data.cameras.new("Render_Kamera"))
kam.data.lens = 60
kam.data.clip_start, kam.data.clip_end = boy / 1000, boy * 500
kam.rotation_euler = Vector((-0.7, 0.9, -0.5)).to_track_quat("-Z", "Y").to_euler()
sahne.collection.objects.link(kam)
sahne.camera = kam
bpy.context.view_layer.update()
paylı = [c for k in koseler for c in (merkez + (k - merkez) * 1.2)]
kam.location, _ = kam.camera_fit_coords(bpy.context.evaluated_depsgraph_get(), paylı)

# Cycles: varsa ekran kartı, yoksa işlemci
sahne.render.engine = "CYCLES"
sahne.cycles.samples = ornek
sahne.cycles.use_denoising = True
aygit = "CPU"
tercih = bpy.context.preferences.addons["cycles"].preferences
for tur in ("OPTIX", "CUDA"):
    try:
        tercih.compute_device_type = tur
    except TypeError:
        continue
    tercih.refresh_devices()
    kartlar = [d for d in tercih.devices if d.type == tur]
    if kartlar:
        for d in tercih.devices:
            d.use = d.type == tur
        sahne.cycles.device = "GPU"
        aygit = f"{tur} {kartlar[0].name}"
        break

cikti = KOK / "render" / f"{ad}.png"
cikti.parent.mkdir(exist_ok=True)
sahne.render.image_settings.file_format = "PNG"
sahne.render.filepath = str(cikti)
basla = time.time()
bpy.ops.render.render(write_still=True)
print(f"RENDER_BILGI {cikti.name} | {genislik}x{yukseklik} | {ornek} örnek | {aygit} | {time.time() - basla:.1f} sn")
