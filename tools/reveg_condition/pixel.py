"""Pixel version of the revegetation-condition pilot: Sentinel-2 dry-day scenes of 2025-2026 summarised per 10 m pixel in Earth Engine.

    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/pixel.py [--codes ...]

Area: the burned area (KLH burned-area map 2015-2026) inside the revegetation sub-KHG of each KHG, as in pilot.py (stratum reveg).
The vectors (burned area by fire history, KLH 2022 plantation/farm classes, licences) are built locally, simplified to 10 m and sent
to Earth Engine; everything else runs there and only small tables and PNG maps come back.

Scenes: Sentinel-2 L2A (Cloud Score+ cs_cdf >= 0.6) of the dry seasons June-October 2025 and 2026, kept only on dry days: 10-day rain
before the scene at most DRY_MM or the KHG's median 10-day rain over those scenes, whichever is higher (KHG centre (CHIRPS daily up to its last date, ERA5-Land after it). Per pixel, scenes from
before the last fire are dropped: a pixel last burned in 2025 uses 2026 scenes only; one burned in 2026 uses its post-fire scenes
(15 September - 7 December 2026, all days) for the current state and has no spread or trend.

Per-pixel features:
  ndvi, nbr, ndmi        75th percentile of the 2026 dry-day scenes (current state; the median was pulled down by 2026 haze)
  ndmi_p10               10th percentile of NDMI over the dry-day scenes kept: how dry the pixel gets (fern and grass dry most)
  ndvi_sd                standard deviation of NDVI over the scenes kept: plantations cut and replanted, forest stable
  nbr_slope              trend of NBR per year over the scenes kept: regrowth rises, recovered forest flat
  Dynamic World 2026 dry-season mean probabilities (2025-2026 mean where 2026 has none); Sentinel-1 VH 2026 dry-season median
Reference values come from never-burned peat forest of the same KHG (the pilot's forest_ref points).

Classes (provisional, same letters as pilot.py):
  E crops/plantation  KLH 2022 plantation/farm/built classes, or oil palm map, or Dynamic World crops/built highest
  F open water        Dynamic World water highest and NDVI < 0.3
  A bare              NBR < 0.15, or Dynamic World bare highest, or tree probability < 0.2 with NDVI < 0.45
  D recovered forest  tree prob >= 0.5, NBR >= 0.9 x ref, ndmi_p10 >= ref - 0.05, ndvi_sd <= max(0.06, 1.5 x ref), nbr_slope < 0.05
  C young regrowth    tree prob >= 0.3 (or trees highest) and NBR >= 0.7 x ref, not D
  B open fern/shrub/grass   the rest
Outputs: _exports/reveg_condition_pilot/<code>/pixel_area.csv, pixel_map.png, pixel_at_points.csv; pixel_summary.csv in the parent.
"""
import argparse
import io
import json
import os

import numpy as np
import pandas as pd
import geopandas as gpd
import pyogrio
import requests
from shapely.ops import unary_union

import pilot as P

DRY_MM = 20.0
SEASONS = [("2025-06-01", "2025-10-31"), ("2026-06-01", "2026-10-31")]
POST26 = ("2026-09-15", "2026-12-08")
CHIRPS_END = "2026-09-30"


def local_vectors(code):
    khg = pyogrio.read_dataframe(P.GPKG, layer="khg_337", where=f"khg_code = '{code}'")
    sub = pyogrio.read_dataframe(P.GPKG, layer="sub_khg", where=f"khg_code = '{code}'", columns=["intervention"])
    utm = khg.estimate_utm_crs()
    khg, sub = khg.to_crs(utm), sub.to_crs(utm)
    bb = tuple(khg.to_crs(4326).total_bounds)
    reveg = unary_union(sub[sub.intervention == "revegetate_fire"].geometry.values)
    b = pyogrio.read_dataframe(P.BURN, bbox=bb, columns=[f"BA_{y}" for y in P.YEARS]).to_crs(utm)
    b = gpd.clip(b, reveg).explode(index_parts=False)
    b = b[b.geometry.area > 1]
    yrs = np.array([[pd.notna(v) and str(v).strip() not in ("", "None") for v in row] for row in b[[f"BA_{y}" for y in P.YEARS]].values])
    b["times"] = np.minimum(yrs.sum(1), 3)
    b["last"] = np.where(yrs.any(1), np.array(P.YEARS)[np.argmax(np.cumsum(yrs, 1), 1)], 0)
    b = b[b.times > 0].dissolve(by=["times", "last"]).reset_index()[["times", "last", "geometry"]]
    area = unary_union(b.geometry.values)
    pp = pyogrio.read_dataframe(P.PPEG, bbox=bb, columns=["PL_2022", "IZIN_USAHA"]).to_crs(utm)
    pp = gpd.clip(pp, area)
    farm = unary_union(pp[pp.PL_2022.isin(P.FARM)].geometry.values)
    lic = unary_union(pp[pp.IZIN_USAHA.fillna("NON KONSESI") != "NON KONSESI"].geometry.values)
    simp = lambda g: gpd.GeoSeries([g], crs=utm).buffer(0).simplify(10).to_crs(4326).iloc[0]   # noqa: E731
    burned = gpd.GeoDataFrame(b[["times", "last"]], geometry=b.geometry.buffer(0).simplify(10), crs=utm).to_crs(4326)
    return burned, simp(farm), simp(lic), area.area / 1e4


def ee_feats(burned, farm, lic):
    import ee
    from shapely.geometry import mapping
    fc = ee.FeatureCollection([ee.Feature(ee.Geometry(mapping(g)), {"times": int(t), "last": int(l)})
                               for t, l, g in zip(burned.times, burned["last"], burned.geometry)])
    one = lambda g: ee.FeatureCollection([ee.Feature(ee.Geometry(mapping(g)), {"v": 1})]) if not g.is_empty else ee.FeatureCollection([])  # noqa: E731
    return fc, one(farm), one(lic)


def build(code, burned, farm, lic, ref_pts):
    import ee
    fc, farm_fc, lic_fc = ee_feats(burned, farm, lic)
    region = fc.geometry()
    # scenes must also cover the forest reference points, which can lie outside the burned area's bounding box
    rfc = ee.FeatureCollection([ee.Feature(ee.Geometry.Point([g.x, g.y])) for g in ref_pts.geometry])
    bbox = region.bounds().union(rfc.geometry().bounds(), 1).bounds()
    times = fc.reduceToImage(["times"], ee.Reducer.first()).rename("times")
    last = fc.reduceToImage(["last"], ee.Reducer.first()).rename("last")
    farm_m = farm_fc.reduceToImage(["v"], ee.Reducer.first()).unmask(0).rename("farm")
    lic_m = lic_fc.reduceToImage(["v"], ee.Reducer.first()).unmask(0).rename("licence")
    valid = times.mask()

    # rain over the 10 days before each scene, KHG mean: CHIRPS up to its last day, ERA5-Land after
    chirps = ee.ImageCollection("UCSB-CHG/CHIRPS/DAILY").select("precipitation")
    era = ee.ImageCollection("ECMWF/ERA5_LAND/DAILY_AGGR").select("total_precipitation_sum")

    def rain10(img):
        d = ee.Date(img.get("system:time_start"))
        s = d.advance(-10, "day")
        use_chirps = d.difference(ee.Date(CHIRPS_END), "day").lte(0)
        rc = chirps.filterDate(s, d).sum()
        re = era.filterDate(s, d).sum().multiply(1000)
        r = ee.Image(ee.Algorithms.If(use_chirps, rc, re)).reduceRegion(ee.Reducer.mean(), region.centroid(1).buffer(5000), 5000, bestEffort=True)
        return img.set("rain10", ee.Number(r.values().get(0)))

    def prep(i):
        i = i.updateMask(i.select("cs_cdf").gte(0.6))
        nbr = i.normalizedDifference(["B8", "B12"]).rename("nbr")
        t = ee.Image.constant(ee.Date(i.get("system:time_start")).difference(ee.Date("2025-01-01"), "year")).float().rename("t")
        yr = ee.Image.constant(ee.Date(i.get("system:time_start")).get("year")).rename("yr")
        return ee.Image.cat([i.normalizedDifference(["B8", "B4"]).rename("ndvi"), nbr, i.normalizedDifference(["B8", "B11"]).rename("ndmi"),
                             t.updateMask(nbr.mask()), yr.updateMask(nbr.mask())]).copyProperties(i, ["system:time_start", "rain10"])

    def s2(start, end):
        return (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(bbox).filterDate(start, end)
                .linkCollection(ee.ImageCollection("GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED"), ["cs_cdf"]))

    allsc = s2(*SEASONS[0]).merge(s2(*SEASONS[1])).map(rain10)
    # dry days relative to the KHG: Riau's 2025-2026 dry seasons were wet (median 64 mm in 10 days; only 7 scenes under 20 mm),
    # so keep scenes under 20 mm or under the KHG's median 10-day rain, whichever is higher
    thr = ee.Number(allsc.aggregate_array("rain10").reduce(ee.Reducer.median())).max(DRY_MM)
    dry = allsc.filter(ee.Filter.lte("rain10", thr)).map(prep)
    n_dry = dry.size()
    # drop scenes from before the last fire: burned 2025 -> 2026 only; burned 2026 -> no dry-season scene (post-fire window instead)
    keep = lambda i: i.updateMask(i.select("yr").gt(last))  # noqa: E731
    kept = dry.map(keep)
    # 75th percentile, not median: haze from the 2026 fire season and thin cloud left by the mask pull values down (seen in Sugihan)
    p75 = lambda c: c.reduce(ee.Reducer.percentile([75])).rename(["ndvi", "nbr", "ndmi"])  # noqa: E731
    cur26 = p75(dry.filter(ee.Filter.calendarRange(2026, 2026, "year")).map(keep).select(["ndvi", "nbr", "ndmi"]))
    post = s2(*POST26).map(prep).select(["ndvi", "nbr", "ndmi"]).median()
    cur = cur26.where(last.eq(2026), post).unmask(post)
    p10 = kept.select("ndmi").reduce(ee.Reducer.percentile([10])).rename("ndmi_p10")
    sd = kept.select("ndvi").reduce(ee.Reducer.stdDev()).rename("ndvi_sd")
    slope = kept.select(["t", "nbr"]).reduce(ee.Reducer.linearFit()).select("scale").rename("nbr_slope")
    nobs = kept.select("nbr").count().rename("n_scenes")
    dwb = ["water", "trees", "grass", "flooded_vegetation", "crops", "shrub_and_scrub", "built", "bare"]
    dwc_ = ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1").filterBounds(region).select(dwb)
    # Dynamic World 2026 has no value at many Sugihan pixels (cloud and haze): fall back to the 2025-2026 dry-season mean
    dw = dwc_.filterDate(*SEASONS[1]).mean().unmask(dwc_.filterDate(*SEASONS[0]).merge(dwc_.filterDate(*SEASONS[1])).mean())
    vh = ee.ImageCollection("COPERNICUS/S1_GRD").filterBounds(region).filterDate(*SEASONS[1]) \
        .filter(ee.Filter.eq("instrumentMode", "IW")).select("VH").median().rename("VH")
    palm = ee.ImageCollection("BIOPAMA/GlobalOilPalm/v1_2").select("classification").mosaic().rename("palm")
    feat = ee.Image.cat([cur, p10, sd, slope, nobs, dw, vh, palm, times, last, farm_m, lic_m])

    # reference: never-burned forest points of the pilot
    refimg = ee.Image.cat([p75(dry.select(["ndvi", "nbr", "ndmi"]).filter(ee.Filter.calendarRange(2026, 2026, "year"))),
                           dry.select("ndmi").reduce(ee.Reducer.percentile([10])).rename("ndmi_p10"),
                           dry.select("ndvi").reduce(ee.Reducer.stdDev()).rename("ndvi_sd")])
    ref = refimg.reduceRegions(rfc, ee.Reducer.first(), 10).reduceColumns(ee.Reducer.median().repeat(5),
                                                                          ["nbr", "ndmi_p10", "ndvi_sd", "ndvi", "ndmi"]).getInfo()["median"]
    nbr_ref, p10_ref, sd_ref = ref[0], ref[1], ref[2]

    dwc = ["water", "trees", "grass", "flooded_vegetation", "crops", "shrub_and_scrub", "built", "bare"]
    top = dw.select(dwc).toArray().arrayArgmax().arrayGet([0])          # index into dwc
    is_top = lambda name: top.eq(dwc.index(name))  # noqa: E731
    tr = dw.select("trees")
    nbr, ndvi = feat.select("nbr"), feat.select("ndvi")
    cls = ee.Image.constant(2)                                         # B
    treeish = tr.gte(0.3).Or(is_top("trees"))
    cls = cls.where(treeish.And(nbr.gte(0.7 * nbr_ref)), 3)           # C
    d_ok = (tr.gte(0.5).And(nbr.gte(0.9 * nbr_ref)).And(feat.select("ndmi_p10").gte(p10_ref - 0.05))
            .And(feat.select("ndvi_sd").lte(max(0.06, 1.5 * sd_ref))).And(feat.select("nbr_slope").unmask(0).lt(0.05)))
    cls = cls.where(d_ok, 4)                                           # D
    cls = cls.where(nbr.lt(0.15).Or(is_top("bare")).Or(tr.lt(0.2).And(ndvi.lt(0.45))), 1)    # A
    cls = cls.where(is_top("water").And(ndvi.lt(0.3)), 6)              # F
    cls = cls.where(farm_m.eq(1).Or(palm.eq(1)).Or(palm.eq(2)).Or(is_top("crops")).Or(is_top("built")), 5)   # E
    cls = cls.updateMask(valid).rename("cls").toByte()
    refd = dict(nbr_ref=nbr_ref, ndmi_p10_ref=p10_ref, ndvi_sd_ref=sd_ref)
    refd["rain10_threshold_mm"] = thr
    return cls, feat, region, n_dry, refd


def run(code):
    import ee
    d = P.OUT + code + "/"
    burned, farm, lic, area_ha = local_vectors(code)
    pts = gpd.read_file(d + "points.gpkg")
    ref_pts = pts[pts.stratum == "forest_ref"]
    cls, feat, region, n_dry, refd = build(code, burned, farm, lic, ref_pts)
    refd["rain10_threshold_mm"] = refd["rain10_threshold_mm"].getInfo()
    print(code, "dry-day scenes kept:", n_dry.getInfo(), "| reference", {k: round(v, 3) for k, v in refd.items()}, flush=True)
    # areas by class x times burned x licence
    key = cls.multiply(100).add(feat.select("times").multiply(10)).add(feat.select("licence"))
    res = ee.Image.pixelArea().divide(1e4).addBands(key.rename("key")).reduceRegion(
        ee.Reducer.sum().group(1, "key"), region, 10, maxPixels=1e10, tileScale=8).getInfo()["groups"]
    rows = [dict(khg=code, condition="_ABCDEF"[int(g["key"]) // 100], times_burned=int(g["key"]) // 10 % 10,
                 in_licence=int(g["key"]) % 10, ha=g["sum"]) for g in res]
    A = pd.DataFrame(rows)
    A.to_csv(d + "pixel_area.csv", index=False)
    # median scene count, so we know the summaries rest on enough scenes
    ns = feat.select("n_scenes").reduceRegion(ee.Reducer.percentile([10, 50]), region, 30, maxPixels=1e10, tileScale=8).getInfo()
    # class at the pilot points (agreement with the point method)
    q = pts[pts.stratum == "reveg"].reset_index(drop=True)
    vals = []
    for i in range(0, len(q), 400):          # small chunks and tileScale 16: the percentile reducers ran out of memory at 1,500
        c = q.iloc[i:i + 400]
        fcp = ee.FeatureCollection([ee.Feature(ee.Geometry.Point([g.x, g.y]), {"pid": int(k)}) for k, g in c.geometry.items()])
        vals += [f["properties"] for f in cls.addBands(feat).reduceRegions(fcp, ee.Reducer.first(), 10, tileScale=16).getInfo()["features"]]
    V = pd.DataFrame(vals).set_index("pid")
    q = q.join(V[["cls", "ndmi_p10", "ndvi_sd", "nbr_slope", "n_scenes"]])
    q["pixel_condition"] = q.cls.map(lambda v: "_ABCDEF"[int(v)] if pd.notna(v) else None)
    q.drop(columns="geometry").to_csv(d + "pixel_at_points.csv", index=False)
    # map
    pal = ["000000", "8c510a", "f6e8c3", "a6d96a", "1a9641", "b2abd2", "2c7bb6"]
    url = cls.visualize(min=0, max=6, palette=pal).getThumbURL({"region": region.bounds(), "dimensions": 1600, "format": "png"})
    open(d + "pixel_map.png", "wb").write(requests.get(url, timeout=300).content)
    return A, dict(refd, khg=code, area_ha_vectors=area_ha, scenes_p10=ns.get("n_scenes_p10"), scenes_p50=ns.get("n_scenes_p50"),
                   agreement_with_points=float((q.pixel_condition == q.condition).mean()))


def main():
    import ee
    ee.Initialize(project="ee-danylaksono")
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes", nargs="+", default=P.CODES)
    a = ap.parse_args()
    allA, meta = [], {}
    for code in a.codes:
        A, m = run(code)
        allA.append(A)
        meta[code] = m
        print(code, json.dumps({k: (round(v, 3) if isinstance(v, float) else v) for k, v in m.items()}), flush=True)
    A = pd.concat(allA)
    A.to_csv(P.OUT + "pixel_area_all.csv", index=False)
    json.dump(meta, open(P.OUT + "pixel_meta.json", "w"), indent=1)
    print(A.groupby(["khg", "condition"]).ha.sum().round(0).unstack().fillna(0).to_string())


if __name__ == "__main__":
    main()
