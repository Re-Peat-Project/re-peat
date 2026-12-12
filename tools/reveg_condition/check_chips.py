"""Visual check of the condition classes: Sentinel-2 2025 dry-season chips (1.2 km) around random points of each class.

    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/check_chips.py <code> [--per-class 6]
Writes _exports/reveg_condition_pilot/<code>/check_chips.png (rows = classes A-F, point at the centre, red cross).
"""
import io
import sys

import ee
import geopandas as gpd
import requests
from PIL import Image, ImageDraw

code = sys.argv[1]
per = int(sys.argv[sys.argv.index("--per-class") + 1]) if "--per-class" in sys.argv else 6
D = f"D:/Github/_repeat-project/_exports/reveg_condition_pilot/{code}/"
ee.Initialize(project="ee-danylaksono")
s2 = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterDate("2025-06-01", "2025-10-31")
      .linkCollection(ee.ImageCollection("GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED"), ["cs_cdf"])
      .map(lambda i: i.updateMask(i.select("cs_cdf").gte(0.6))).median())
vis = s2.visualize(bands=["B4", "B3", "B2"], min=0, max=1800, gamma=1.3)
p = gpd.read_file(D + "points.gpkg")
p = p[p.stratum == "reveg"]
S = 160
labels = {"A": "A bare/recent fire", "B": "B open fern/shrub/grass", "C": "C young regrowth", "D": "D recovered forest",
          "E": "E crops/plantation", "F": "F water/flooded"}
sheet = Image.new("RGB", (170 + per * (S + 4), 6 * (S + 4)), "white")
dr = ImageDraw.Draw(sheet)
for r, cl in enumerate("ABCDEF"):
    dr.text((4, r * (S + 4) + S // 2), labels[cl], fill="black")
    g = p[p.condition == cl]
    if not len(g):
        continue
    for c, (_, x) in enumerate(g.sample(min(per, len(g)), random_state=3).iterrows()):
        reg = ee.Geometry.Point([x.geometry.x, x.geometry.y]).buffer(600).bounds()
        url = vis.getThumbURL({"region": reg, "dimensions": S, "format": "png"})
        im = Image.open(io.BytesIO(requests.get(url, timeout=120).content)).convert("RGB").resize((S, S))
        d2 = ImageDraw.Draw(im)
        d2.line([(S / 2 - 6, S / 2), (S / 2 + 6, S / 2)], fill="red", width=2)
        d2.line([(S / 2, S / 2 - 6), (S / 2, S / 2 + 6)], fill="red", width=2)
        d2.text((3, 3), f"burned {int(x.times_burned)}x, last {int(x.last_fire)}", fill="yellow")
        d2.text((3, S - 13), f"tree {x.trees:.2f} nbr {x.nbr:.2f}", fill="yellow")
        sheet.paste(im, (170 + c * (S + 4), r * (S + 4)))
sheet.save(D + "check_chips.png")
print(D + "check_chips.png")
