import sys
import ee
import pandas as pd
sys.path.insert(0, "D:/Github/_repeat-project/re-peat/tools/reveg_condition")
import canopy as C
ee.Initialize(project="ee-danylaksono")
out = []
for code in sys.argv[1:]:
    img, tree, cell10, method, win = C.layers(code)
    region = img.geometry()
    ours = ee.Image.cat([cell10, win, img.select(["lc", "last"])])
    b = ee.ImageCollection("LARSE/GEDI/GEDI02_B_002_MONTHLY").filterBounds(region).filterDate("2019-04-01", "2025-08-01")
    a = ee.ImageCollection("LARSE/GEDI/GEDI02_A_002_MONTHLY").filterBounds(region).filterDate("2019-04-01", "2025-08-01")
    j = ee.Join.inner().apply(b, a, ee.Filter.equals(leftField="system:index", rightField="system:index"))

    def per(f):
        ib, ia = ee.Image(f.get("primary")), ee.Image(f.get("secondary"))
        yr = ee.Date(ib.get("system:time_start")).get("year").subtract(2000)
        q = (ib.select("l2b_quality_flag").eq(1).And(ib.select("degrade_flag").eq(0)).And(ib.select("sensitivity").gte(0.95))
             .And(ia.select("quality_flag").eq(1)))
        g = ee.Image.cat([ib.select(["cover", "pai", "sensitivity"]), ia.select(["rh50", "rh98", "num_detectedmodes"])]).updateMask(q)
        g = g.updateMask(ours.select("last").lt(ee.Image.constant(yr)))
        return g.addBands(ours).sample(region=region, scale=25, geometries=True, dropNulls=True, tileScale=4) \
            .map(lambda s: s.set("month", ib.date().format("YYYY-MM")))
    fc = ee.FeatureCollection(j.map(per)).flatten()
    df = ee.data.computeFeatures({"expression": fc, "fileFormat": "PANDAS_DATAFRAME"})
    df["khg"] = code
    out.append(df)
D = pd.concat(out)
D.to_csv("D:/Github/_repeat-project/_exports/reveg_condition_pilot/gedi_diag.csv", index=False)
print(len(D), D.month.str[:4].value_counts().sort_index().to_dict())
print(D.groupby("lc")[["cover", "rh98", "rh50"]].median().round(2))
D["h_class"] = pd.cut(D.rh98, [-50, 3, 5, 10, 100], labels=["<3m", "3-5m", "5-10m", ">10m"])
print(pd.crosstab(D.h_class, D.lc, margins=True))
print("cover by height class:", D.groupby("h_class", observed=True).cover.median().round(2).to_dict())
D["ours_m"] = pd.cut(D.cover_ha, [-1, .25, .5, 2], labels=["full", "enrich", "natural"])
print(pd.crosstab(D.ours_m, D.h_class, margins=True))
