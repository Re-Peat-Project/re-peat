"""Cross-tab of the Sentinel condition class (reveg full-KHG asset, 20 m) with MapBiomas 2025 for the three water-tenure pilots."""
import sys
import ee
import pandas as pd
sys.path.insert(0, "D:/Github/_repeat-project/re-peat/tools/reveg_condition")
import ee_condition as E  # noqa: E402
import mapbiomas_check as M  # noqa: E402

ee.Initialize(project="ee-danylaksono")
CLS = {1: "Bare", 2: "Young or patchy trees", 3: "Forest-like", 4: "Water", 5: "Open vegetation", 9: "Not assessed"}
rows = []
for code in ["16.02.01", "15.05-07-10.01", "14.10.01"]:
    img = ee.Image(f"projects/ee-danylaksono/assets/reveg_pilot/full_{E.sid(code)}")
    k = img.select("cls").multiply(100).add(img.select("mb")).rename("k")
    g = ee.Image.pixelArea().divide(1e6).addBands(k).reduceRegion(ee.Reducer.sum().group(1, "k"), img.geometry(), 20, maxPixels=1e10,
                                                                  tileScale=4).getInfo()["groups"]
    for x in g:
        kk = int(x["k"])
        rows.append(dict(khg=code, sentinel=CLS.get(kk // 100, kk // 100), mapbiomas=M.NAMES.get(kk % 100, kk % 100), km2=x["sum"]))
    print(code, flush=True)
pd.DataFrame(rows).to_csv("D:/Github/_repeat-project/_exports/water_tenure_pilot/sentinel_vs_mapbiomas.csv", index=False)
