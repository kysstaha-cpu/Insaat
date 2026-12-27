"""Blender penceresi açılırken çalışır: ekran kartını seçer, kameraya oturtur.

  blender sahneler/<ad>.blend --python araclar/ekranda_ac.py [-- <ekran görüntüsü.png>]

Ekran kartı seçimi yalnızca o pencere için geçerlidir. Dosya yolu verilirse
görünümün netleşmesi için bekleyip pencerenin görüntüsünü oraya yazar (kontrol için).
"""
import sys

import bpy

tercih = bpy.context.preferences.addons["cycles"].preferences
for tur in ("OPTIX", "CUDA"):
    try:
        tercih.compute_device_type = tur
    except TypeError:
        continue
    tercih.refresh_devices()
    if any(d.type == tur for d in tercih.devices):
        for d in tercih.devices:
            d.use = d.type == tur
        break

goruntu = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else None


def gorunum():
    for pencere in bpy.context.window_manager.windows:
        for alan in pencere.screen.areas:
            if alan.type == "VIEW_3D":
                bolge = next(b for b in alan.regions if b.type == "WINDOW")
                return pencere, alan, bolge


def kameraya_otur():
    pencere, alan, bolge = gorunum()
    if alan.spaces.active.region_3d.view_perspective == "CAMERA":
        with bpy.context.temp_override(window=pencere, area=alan, region=bolge):
            bpy.ops.view3d.view_center_camera()
        # Blender dosya açarken renkli görünümü griye çevirir, burada geri açılır
        alan.spaces.active.shading.type = "RENDERED"


def cek():
    pencere, alan, bolge = gorunum()
    with bpy.context.temp_override(window=pencere, area=alan, region=bolge):
        bpy.ops.screen.screenshot(filepath=goruntu)


bpy.app.timers.register(kameraya_otur, first_interval=1.0)
if goruntu:
    bpy.app.timers.register(cek, first_interval=30.0)
