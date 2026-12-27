"""Deneme masası (1,6 × 0,8 × 0,75 m). Yeni modeller için örnek betik."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ortak import kaydet, kutu, malzeme, yeni_sahne

EN, DERINLIK, YUKSEKLIK = 1.6, 0.8, 0.75
TABLA, AYAK, PAY = 0.04, 0.06, 0.05

yeni_sahne()
ahsap = malzeme("Ahsap", "#A0734B", puruz=0.55)
metal = malzeme("Metal", "#3F3F42", metal=1.0, puruz=0.4)

kutu("Masa_Tabla", (EN, DERINLIK, TABLA), (0, 0, YUKSEKLIK - TABLA / 2), ahsap)
ayak_boyu = YUKSEKLIK - TABLA
x = EN / 2 - PAY - AYAK / 2
y = DERINLIK / 2 - PAY - AYAK / 2
for i, (sx, sy) in enumerate([(-1, -1), (1, -1), (-1, 1), (1, 1)], start=1):
    kutu(f"Masa_Ayak_{i}", (AYAK, AYAK, ayak_boyu), (sx * x, sy * y, ayak_boyu / 2), metal)

kaydet("masa")
