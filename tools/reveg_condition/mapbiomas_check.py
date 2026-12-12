"""MapBiomas Indonesia Collection 5.0 (1990-2025, 30 m) against the burned area and our condition classes (side question: did
burned land become oil palm, pulpwood or something else?).

    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/mapbiomas_check.py [--codes ...]

Asset: projects/mapbiomas-public/assets/indonesia/lulc/collection5/mapbiomas_indonesia_collection5_coverage_v1, bands
classification_YYYY. Areas inside the burned area of the revegetation sub-KHG (ee_condition.py assets cond_<code>), at 30 m:
class in 2014 (before the 2015 fires) x class in 2025, and class 2025 x our condition class.
Outputs: mapbiomas_transition.csv, mapbiomas_vs_condition.csv.
"""
import argparse

import ee
import pandas as pd

import pilot as P
import s2_condition as S
import ee_condition as E

MB = "projects/mapbiomas-public/assets/indonesia/lulc/collection5/mapbiomas_indonesia_collection5_coverage_v1"
NAMES = {3: "Forest formation", 5: "Mangrove", 76: "Peat swamp forest", 11: "Wetland", 12: "Savannah", 13: "Other natural vegetation",
         9: "Forest plantation", 80: "Timber (pulpwood) plantation", 35: "Oil palm", 40: "Rice paddy", 46: "Coffee", 49: "Rubber",
         64: "Sago", 48: "Other perennial crops", 21: "Other agriculture", 24: "Urban", 30: "Mining pit", 92: "Rocky surface",
         25: "Other non-vegetation", 31: "Aquaculture", 33: "River, lake, ocean", 27: "Not observed (cloud)"}


def areas(img, region):
    g = ee.Image.pixelArea().divide(1e4).addBands(img.rename("k")).reduceRegion(
        ee.Reducer.sum().group(1, "k"), region, 30, maxPixels=1e10, tileScale=4).getInfo()["groups"]
    return {int(x["k"]): x["sum"] for x in g}


def main(codes):
    mb = ee.Image(MB)
    T, V = [], []
    for code in codes:
        cond = ee.Image(f"{E.ASSET}/cond_{E.sid(code)}")
        region = cond.geometry()
        m = cond.select("cls").mask()
        a14, a25 = mb.select("classification_2014"), mb.select("classification_2025")
        for k, ha in areas(a14.multiply(1000).add(a25).updateMask(m), region).items():
            T.append(dict(khg=code, mb2014=NAMES.get(k // 1000, k // 1000), mb2025=NAMES.get(k % 1000, k % 1000), ha=ha))
        for k, ha in areas(a25.multiply(100).add(cond.select("cls")).updateMask(m), region).items():
            V.append(dict(khg=code, mb2025=NAMES.get(k // 100, k // 100), condition=S.CLASS.get(k % 100, k % 100), ha=ha))
        print(code, "done", flush=True)
    T, V = pd.DataFrame(T), pd.DataFrame(V)
    T.to_csv(P.OUT + "mapbiomas_transition.csv", index=False)
    V.to_csv(P.OUT + "mapbiomas_vs_condition.csv", index=False)
    pd.set_option("display.width", 250)
    for code in codes:
        print("\n==", code)
        t = T[T.khg == code].pivot_table(index="mb2014", columns="mb2025", values="ha", aggfunc="sum").fillna(0)
        print("MapBiomas 2025 class (ha):", T[T.khg == code].groupby("mb2025").ha.sum().round(0).sort_values(ascending=False).to_dict())
        print("MapBiomas 2014 class (ha):", T[T.khg == code].groupby("mb2014").ha.sum().round(0).sort_values(ascending=False).to_dict())
        v = V[V.khg == code].pivot_table(index="mb2025", columns="condition", values="ha", aggfunc="sum").fillna(0).round(0)
        print(v.to_string())


if __name__ == "__main__":
    ee.Initialize(project="ee-danylaksono")
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes", nargs="+", default=P.CODES)
    main(ap.parse_args().codes)
