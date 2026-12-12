"""Side-by-side Sentinel-2 chips, dry season 2025 vs 2026, for points where the point method (2025) and the pixel method (2026) disagree.
    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/check_change.py <code> <point_class> <pixel_class> [--n 8]
Writes _exports/reveg_condition_pilot/<code>/change_<p>_to_<q>.png and prints 2025/2026 NBR and Dynamic World tree probability."""
import io
import sys

import ee
import pandas as pd
import geopandas as gpd
import requests
from PIL import Image, ImageDraw

code, pc, qc = sys.argv[1:4]
n = int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 8
D = f"D:/Github/_repeat-project/_exports/reveg_condition_pilot/{code}/"
ee.Initialize(project="ee-danylaksono")


def comp(y):
    c = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterDate(f"{y}-06-01", f"{y}-10-31")
         .linkCollection(ee.ImageCollection("GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED"), ["cs_cdf"])
         .map(lambda i: i.updateMask(i.select("cs_cdf").gte(0.6))).median())
    dw = ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1").filterDate(f"{y}-06-01", f"{y}-10-31").select("trees").mean().rename(f"trees{y}")
    return c, c.normalizedDifference(["B8", "B12"]).rename(f"nbr{y}").addBands(dw)


c25, v25 = comp(2025)
c26, v26 = comp(2026)
q = pd.read_csv(D + "pixel_at_points.csv")
g = gpd.read_file(D + "points.gpkg")
g = g[g.stratum == "reveg"].reset_index(drop=True)
q["geometry"] = g.geometry.values
m = q[(q.condition == pc) & (q.pixel_condition == qc)].sample(n, random_state=5)
S = 170
sheet = Image.new("RGB", (2 * (S + 4) + 4, n * (S + 4)), "white")
rows = []
for r, (_, x) in enumerate(m.iterrows()):
    pt = ee.Geometry.Point([x.geometry.x, x.geometry.y])
    vals = v25.addBands(v26).reduceRegion(ee.Reducer.first(), pt, 10).getInfo()
    rows.append(dict(last_fire=x.last_fire, times=x.times_burned, PL_2022=x.PL_2022, licence=x.IZIN_USAHA, **{k: round(v, 2) if v is not None else None for k, v in vals.items()}))
    for c, img in enumerate((c25, c26)):
        url = img.visualize(bands=["B4", "B3", "B2"], min=0, max=1800, gamma=1.3).getThumbURL(
            {"region": pt.buffer(600).bounds(), "dimensions": S, "format": "png"})
        im = Image.open(io.BytesIO(requests.get(url, timeout=120).content)).convert("RGB").resize((S, S))
        d2 = ImageDraw.Draw(im)
        d2.line([(S / 2 - 6, S / 2), (S / 2 + 6, S / 2)], fill="red", width=2)
        d2.line([(S / 2, S / 2 - 6), (S / 2, S / 2 + 6)], fill="red", width=2)
        d2.text((3, 3), ("2025" if c == 0 else "2026") + f"  burned {int(x.times_burned)}x last {int(x.last_fire)}", fill="yellow")
        sheet.paste(im, (c * (S + 4), r * (S + 4)))
out = D + f"change_{pc}_to_{qc}.png"
sheet.save(out)
print(pd.DataFrame(rows).to_string())
print(out)
