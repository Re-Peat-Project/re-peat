import sys
import ee
import geopandas as gpd
import pandas as pd
ee.Initialize(project="ee-danylaksono")
OUT = "D:/Github/_repeat-project/_exports/reveg_condition_pilot/"
rows = []
for code in ["16.02.01", "62.06-11-14.01", "14.03-07-12.01"]:
    p = gpd.read_file(OUT + code + "/points.gpkg")
    p = p[p.stratum == "forest_ref"]
    fc = ee.FeatureCollection([ee.Feature(ee.Geometry.Point([g.x, g.y]).buffer(300)) for g in p.geometry])
    reg = fc.geometry()
    b = ee.ImageCollection("LARSE/GEDI/GEDI02_B_002_MONTHLY").filterBounds(reg).filterDate("2023-01-01", "2025-08-01")
    a = ee.ImageCollection("LARSE/GEDI/GEDI02_A_002_MONTHLY").filterBounds(reg).filterDate("2023-01-01", "2025-08-01")
    j = ee.Join.inner().apply(b, a, ee.Filter.equals(leftField="system:index", rightField="system:index"))

    def per(f):
        ib, ia = ee.Image(f.get("primary")), ee.Image(f.get("secondary"))
        q = (ib.select("l2b_quality_flag").eq(1).And(ib.select("degrade_flag").eq(0)).And(ib.select("sensitivity").gte(0.95))
             .And(ia.select("quality_flag").eq(1)))
        g = ee.Image.cat([ib.select(["cover"]), ia.select(["rh98"])]).updateMask(q)
        return g.sample(region=reg, scale=25, dropNulls=True, tileScale=4)
    df = ee.data.computeFeatures({"expression": ee.FeatureCollection(j.map(per)).flatten(), "fileFormat": "PANDAS_DATAFRAME"})
    df["khg"] = code
    rows.append(df)
D = pd.concat(rows)
D.to_csv(OUT + "gedi_forest_ref.csv", index=False)
print(D.groupby("khg").agg(n=("cover", "size"), cover_med=("cover", "median"), cover_p25=("cover", lambda s: s.quantile(.25)),
                           rh98_med=("rh98", "median")).round(2))
print("share cover>0.5:", round((D.cover > .5).mean(), 2), "| share rh98>15m:", round((D.rh98 > 15).mean(), 2))
