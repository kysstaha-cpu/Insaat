"""tur/kareler içindeki büyük karelerden telefon için hafif kopya üretir: tur/hafif/00..71.webp

Kullanım: blender.exe --background --factory-startup --python-exit-code 1 --python araclar/tur_kucult.py -- [boy] [kalite] [kareler] [hedef klasör]
Büyük karelere dokunmaz.
"""
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import OpenImageIO as oiio

KOK = Path(__file__).resolve().parent.parent
ek = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
BOY = int(ek[0]) if len(ek) > 0 else 1200
KALITE = int(ek[1]) if len(ek) > 1 else 78
KARELER = [int(k) for k in ek[2].split(",")] if len(ek) > 2 and ek[2] != "hepsi" else range(72)
HEDEF = Path(ek[3]) if len(ek) > 3 else KOK / "tur" / "hafif"
HEDEF.mkdir(parents=True, exist_ok=True)


def kucult(i):
    kaynak = oiio.ImageBuf(str(KOK / "tur" / "kareler" / f"{i:02d}.webp"))
    if kaynak.has_error:
        raise RuntimeError(f"{i:02d} okunamadı: {kaynak.geterror()}")
    kaynak = oiio.ImageBufAlgo.channels(kaynak, (0, 1, 2))
    kucuk = oiio.ImageBufAlgo.resize(kaynak, filtername="lanczos3", roi=oiio.ROI(0, BOY, 0, BOY, 0, 1, 0, 3))
    kucuk.specmod().attribute("Compression", f"webp:{KALITE}")
    yol = HEDEF / f"{i:02d}.webp"
    if not kucuk.write(str(yol), "uint8"):
        raise RuntimeError(f"{i:02d} yazılamadı: {kucuk.geterror()}")
    return yol.stat().st_size


with ThreadPoolExecutor(4) as havuz:
    boyut = list(havuz.map(kucult, KARELER))
print(f"KUCULT_BILGI {len(boyut)} kare | {BOY}x{BOY} | kalite {KALITE} | ortalama {sum(boyut) / len(boyut) / 1024:.0f} KB | 72 kare icin {sum(boyut) / len(boyut) * 72 / 1048576:.1f} MB")
