"""Step 1 of the revegetation method: canopy cover per hectare from the land-cover assets, method per KLHK rule, and a check
against GEDI canopy cover (L2B).

    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/canopy.py [--codes ...]

Canopy cover of a 1-ha cell (100 m grid) = share of its 10 m pixels classed "Tree cover" by landcover.py. Method per Perdirjen
PPKL P.4/2018 and Permen LHK P.6/2019: < 25% full planting (pola maksimal), 25-50% enrichment (pengkayaan), > 50% natural
succession. Every 10 m pixel takes the method of its cell; areas by method x times burned x licence.

GEDI check: GEDI L2B monthly rasters (25 m footprints) Jan 2023 - Jul 2025, quality flag 1, not degraded, sensitivity >= 0.98,
taken after the pixel's last fire year. Compared with our tree share in a 30 m window around the footprint and with the 1-ha cell.
Outputs: _exports/reveg_condition_pilot/<code>/canopy_area.csv, gedi_check.csv; canopy_area_all.csv, gedi_check_all.csv.
"""
import argparse

import ee
import pandas as pd

import pilot as P
import landcover as L

METHOD = {1: "Full planting (<25% canopy)", 2: "Enrichment planting (25-50%)", 3: "Natural succession (>50%)"}
GEDI_START, GEDI_END = "2023-01-01", "2025-08-01"


def layers(code):
    img = ee.Image(L.aid(code))
    tree = img.select("lc").eq(3).rename("tree")
    proj = img.projection()
    cell = tree.reduceResolution(ee.Reducer.mean(), maxPixels=1024).reproject(proj.atScale(100)).rename("cover_ha")
    cell10 = cell.reproject(proj)                                   # back to 10 m, nearest: every pixel gets its cell's cover
    method = ee.Image(1).where(cell10.gte(0.25), 2).where(cell10.gt(0.5), 3).updateMask(img.select("lc").mask()).rename("method")
    win = tree.unmask(0).focalMean(15, "circle", "meters").rename("tree_30m")
    return img, tree, cell10, method, win


def areas(code, img, method):
    key = method.multiply(100).add(img.select("times").multiply(10)).add(img.select("licence"))
    g = ee.Image.pixelArea().divide(1e4).addBands(key.rename("k")).reduceRegion(
        ee.Reducer.sum().group(1, "k"), img.geometry(), 10, maxPixels=1e10, tileScale=4).getInfo()["groups"]
    A = pd.DataFrame([dict(khg=code, method=int(x["k"]) // 100, times_burned=int(x["k"]) // 10 % 10,
                           in_licence=int(x["k"]) % 10, ha=x["sum"]) for x in g])
    A["method_name"] = A.method.map(METHOD)
    return A


def gedi(code, img, cell10, win):
    region = img.geometry()
    ours = ee.Image.cat([cell10, win, img.select(["lc", "times", "last", "licence"])])

    def per(im):
        yr = ee.Date(im.get("system:time_start")).get("year").subtract(2000)
        q = (im.select("l2b_quality_flag").eq(1).And(im.select("degrade_flag").eq(0))
             .And(im.select("sensitivity").gte(0.98)).And(im.select("algorithmrun_flag").eq(1)))
        g = im.select(["cover", "pai"]).updateMask(q).rename(["gedi_cover", "gedi_pai"])
        g = g.updateMask(ours.select("last").lt(ee.Image.constant(yr)))     # shot after the last fire year
        return g.addBands(ours).sample(region=region, scale=25, geometries=False, dropNulls=True, tileScale=4) \
            .map(lambda f: f.set("month", im.date().format("YYYY-MM")))

    col = ee.ImageCollection("LARSE/GEDI/GEDI02_B_002_MONTHLY").filterBounds(region).filterDate(GEDI_START, GEDI_END)
    fc = col.map(per).flatten()
    df = ee.data.computeFeatures({"expression": fc, "fileFormat": "PANDAS_DATAFRAME"})
    df["khg"] = code
    return df


def main():
    ee.Initialize(project="ee-danylaksono")
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes", nargs="+", default=P.CODES)
    a = ap.parse_args()
    AA, GG = [], []
    for code in a.codes:
        img, tree, cell10, method, win = layers(code)
        A = areas(code, img, method)
        A.to_csv(P.OUT + code + "/canopy_area.csv", index=False)
        G = gedi(code, img, cell10, win)
        G.to_csv(P.OUT + code + "/gedi_check.csv", index=False)
        print(code, "| areas:", A.groupby("method_name").ha.sum().round(0).to_dict(), "| GEDI shots:", len(G), flush=True)
        AA.append(A); GG.append(G)
    pd.concat(AA).to_csv(P.OUT + "canopy_area_all.csv", index=False)
    pd.concat(GG).to_csv(P.OUT + "gedi_check_all.csv", index=False)


if __name__ == "__main__":
    main()
