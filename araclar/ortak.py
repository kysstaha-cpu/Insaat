"""Model betiklerinin ortak parçaları. Ölçüler metre, renkler "#RRGGBB"."""
import json
from pathlib import Path

import bpy

KOK = Path(__file__).resolve().parent.parent


def yeni_sahne():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    birim = bpy.context.scene.unit_settings
    birim.system = "METRIC"
    birim.scale_length = 1.0


def _dogrusal(hex_renk):
    """Ekran rengini (sRGB) Blender'ın kullandığı doğrusal renge çevirir."""
    kanallar = [int(hex_renk.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    return [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in kanallar]


def malzeme(ad, renk, metal=0.0, puruz=0.5):
    m = bpy.data.materials.new(ad)
    if m.node_tree is None:
        m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*_dogrusal(renk), 1.0)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = puruz
    return m


def kutu(ad, boyut, konum, mat):
    bpy.ops.mesh.primitive_cube_add(size=1, location=konum)
    o = bpy.context.object
    o.scale = boyut
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.name = ad
    o.data.name = ad
    o.data.materials.append(mat)
    return o


def kaydet(ad):
    """sahneler/<ad>.blend kaydeder, aktarim/<ad>.glb yazar, parça bilgisini yazdırır."""
    blend = KOK / "sahneler" / f"{ad}.blend"
    glb = KOK / "aktarim" / f"{ad}.glb"
    blend.parent.mkdir(exist_ok=True)
    glb.parent.mkdir(exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB", export_yup=True, export_apply=True)
    bilgi = [
        {
            "ad": o.name,
            "boyut": [round(v, 3) for v in o.dimensions],
            "malzeme": [m.name for m in o.data.materials if m],
        }
        for o in bpy.context.scene.objects
        if o.type == "MESH"
    ]
    print("MODEL_BILGI " + json.dumps(bilgi, ensure_ascii=False))
