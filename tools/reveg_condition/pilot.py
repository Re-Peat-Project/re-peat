"""Pilot: current condition of burned peat (2015-2026) for the revegetation (R2) need.

    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/pilot.py [--codes C1 C2 ...] [--n-reveg 3000] [--n-other 1500]

Question (team proposal "terbakar berulang vs kondisi sekarang"): the R2 budget plants all the area burned in 2015-2026 inside the
sub-KHG marked for revegetation, but part of it has regrown or been converted since. This pilot estimates, per KHG, how that area
splits into condition classes today, crossed with how often it burned.

Method (sample-based, so it runs from the laptop with Earth Engine doing the image work):
1. Local. Burned polygons (KLH burned-area map 2015-2026, one polygon per fire history) clipped to the KHG. Random points are drawn
   inside the burned area: n_reveg inside revegetation sub-KHG (intervention revegetate_fire), n_other in the rest of the burned area.
   Each point gets: times burned, last fire year, its sub-KHG intervention, KLH land cover 2022 (PL_2022), peat damage 2024 (SKEG),
   licence (PPEG). Each stratum's points carry weight = stratum area / points, so class areas are unbiased estimates with a 95% range.
2. Earth Engine, at each point: Dynamic World 2025 dry season (mean class probabilities), Sentinel-2 2025 dry-season median NDVI, NBR,
   NDMI (Cloud Score+ masked), Sentinel-1 2025 VH/VV median (dB), canopy height ~2020 (Meta 1 m, ETH 10 m), oil palm 2019 (BIOPAMA).
   Reference: the same values at points in unburned peat forest of the same KHG (PPEG Hutan Rawa Primer/Sekunder, never burned).
3. Classes (provisional thresholds, to be checked on imagery and by peat practitioners):
   E  crops / plantation   KLH land cover 2022 a plantation, farm or built class (Perkebunan, Hutan Tanaman, ...), or the oil palm map,
                           or Dynamic World crops/built highest. Image products alone cannot: oil palm and acacia look like forest
   F  open water           Dynamic World water highest and NDVI < 0.3
   A  bare                 Dynamic World bare highest, or NBR < 0.15, or tree probability < 0.2 with NDVI < 0.45 (cleared or burned
                           ground). A fire in 2023 or later is flagged (recent_fire) but the class follows what grows there in 2025
   D  recovered forest     trees probability >= 0.5 and NBR >= 0.9 x forest reference and VH >= forest reference - 1.5 dB
   C  young regrowth       trees probability >= 0.3 (or trees highest) and NBR >= 0.7 x forest reference
   B  open fern / shrub / grass   the rest
Outputs in _exports/reveg_condition_pilot/<code>/: points.gpkg (all attributes and class), and the summary tables in the parent folder.
"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd
import geopandas as gpd
import pyogrio
from shapely.ops import unary_union

WS = "D:/Github/_repeat-project/"
DATA = WS + "_data/"
GPKG = WS + "_exports/KLH_kawasan_hutan_337KHG_20261207/RE-PEAT_337KHG_spasial_kawasan_hutan.gpkg"
BURN = DATA + "burnt_area_2015_2026_Indonesia.gpkg"
PPEG = DATA + "ALL_Analysis_Integrasi_Tematik__PPEG_Indonesia__April_2026.gpkg"
OUT = WS + "_exports/reveg_condition_pilot/"
YEARS = list(range(2015, 2027))
CODES = ["62.06-11-14.01", "16.02.01", "14.03-07-12.01"]
DRY = ("2025-06-01", "2025-10-31")
FOREST = {"Hutan Rawa Primer", "Hutan Rawa Sekunder"}
FARM = {"Perkebunan", "Perkebunan / Kebun", "Hutan Tanaman", "Pertanian Lahan Kering", "Pertanian Lahan Kering Campur", "Sawah",
        "Pertanian Lahan Kering Campur Semak / kebun campur", "Permukiman", "Permukiman Transmigrasi", "Permukiman / Lahan terbangun",
        "Pertambangan", "Tambak", "Bandara/ Pelabuhan"}
CLASSES = {"A": "Bare or recently burned", "B": "Open fern, shrub or grass", "C": "Young regrowth", "D": "Recovered forest",
           "E": "Crops or plantation", "F": "Water or flooded"}


def polygons(g):
    """Polygonal part of a geometry: a difference can return a GeometryCollection with lines, where sample_points draws nothing."""
    from shapely.geometry import MultiPolygon, Polygon
    if isinstance(g, (Polygon, MultiPolygon)):
        return g
    parts = [x for x in getattr(g, "geoms", []) for x in (getattr(x, "geoms", [x])) if isinstance(x, Polygon)]
    return MultiPolygon(parts)


def forest_ref_points(code, n=400, seed=11):
    """Reference points in never-burned peat forest of the KHG (for a KHG whose first sampling drew none)."""
    khg = pyogrio.read_dataframe(GPKG, layer="khg_337", where=f"khg_code = '{code}'")
    utm = khg.estimate_utm_crs()
    khg = khg.to_crs(utm)
    bb = tuple(khg.to_crs(4326).total_bounds)
    b = gpd.clip(pyogrio.read_dataframe(BURN, bbox=bb, columns=[]).to_crs(utm), khg.geometry.iloc[0])
    f = gpd.clip(pyogrio.read_dataframe(PPEG, bbox=bb, columns=["PL_2022"]).to_crs(utm), khg.geometry.iloc[0])
    fg = polygons(unary_union(f[f.PL_2022.isin(FOREST)].geometry.values).difference(unary_union(b.geometry.values).buffer(100)))
    rs = gpd.GeoSeries([fg], crs=utm).sample_points(n, rng=np.random.default_rng(seed)).explode(index_parts=False).values
    return gpd.GeoDataFrame({"stratum": ["forest_ref"] * len(rs), "weight_ha": [0.0] * len(rs)}, geometry=rs, crs=utm).to_crs(4326)


def local_points(code, n_reveg, n_other, seed=7):
    khg = pyogrio.read_dataframe(GPKG, layer="khg_337", where=f"khg_code = '{code}'")
    sub = pyogrio.read_dataframe(GPKG, layer="sub_khg", where=f"khg_code = '{code}'", columns=["unit_id", "intervention"])
    utm = khg.estimate_utm_crs()
    khg, sub = khg.to_crs(utm), sub.to_crs(utm)
    bb = tuple(khg.to_crs(4326).total_bounds)
    b = pyogrio.read_dataframe(BURN, bbox=bb, columns=[f"BA_{y}" for y in YEARS]).to_crs(utm)
    b = gpd.clip(b, khg.geometry.iloc[0]).explode(index_parts=False)
    b = b[b.geometry.area > 1]
    yrs = np.array([[pd.notna(v) and str(v).strip() not in ("", "None") for v in row] for row in b[[f"BA_{y}" for y in YEARS]].values])
    b["times_burned"] = yrs.sum(1)
    b["last_fire"] = np.where(yrs.any(1), np.array(YEARS)[np.argmax(np.cumsum(yrs, 1), 1)], 0)
    b = b[b.times_burned > 0][["times_burned", "last_fire", "geometry"]].reset_index(drop=True)
    reveg = unary_union(sub[sub.intervention == "revegetate_fire"].geometry.values)
    burned = unary_union(b.geometry.values)
    strata = {"reveg": burned.intersection(reveg), "other": burned.difference(reveg)}
    pts = []
    rng = np.random.default_rng(seed)
    for name, geom, n in (("reveg", strata["reveg"], n_reveg), ("other", strata["other"], n_other)):
        area = geom.area / 1e4
        if area < 1 or n == 0:
            continue
        s = gpd.GeoSeries([geom], crs=utm).sample_points(n, rng=rng).explode(index_parts=False)
        g = gpd.GeoDataFrame({"stratum": [name] * len(s), "weight_ha": [area / len(s)] * len(s)}, geometry=s.values, crs=utm)
        pts.append(g)
    p = pd.concat(pts, ignore_index=True)
    p = gpd.sjoin(p, b, how="left", predicate="within").drop(columns="index_right")
    p = p[~p.index.duplicated()]
    p = gpd.sjoin(p, sub[["intervention", "geometry"]], how="left", predicate="within").drop(columns="index_right")
    p = p[~p.index.duplicated()]
    pp = pyogrio.read_dataframe(PPEG, bbox=bb, columns=["PL_2022", "SKEG_2024", "IZIN_USAHA", "PERUSAHAAN"]).to_crs(utm)
    p = gpd.sjoin(p, pp, how="left", predicate="within").drop(columns="index_right")
    p = p[~p.index.duplicated()].reset_index(drop=True)
    # forest reference: never-burned peat forest of the same KHG
    f = pp[pp.PL_2022.isin(FOREST)]
    f = gpd.clip(f, khg.geometry.iloc[0])
    fg = polygons(unary_union(f.geometry.values).difference(burned.buffer(100)))
    if fg.area > 1e6:
        rs = gpd.GeoSeries([fg], crs=utm).sample_points(400, rng=rng).explode(index_parts=False).values
        ref = gpd.GeoDataFrame({"stratum": ["forest_ref"] * len(rs), "weight_ha": [0.0] * len(rs)}, geometry=rs, crs=utm)
    else:
        ref = gpd.GeoDataFrame({"stratum": [], "weight_ha": []}, geometry=[], crs=utm)
    areas = {k: v.area / 1e4 for k, v in strata.items()}
    return pd.concat([p, ref], ignore_index=True).to_crs(4326), areas, khg.area.iloc[0] / 1e4


def ee_values(pts):
    import ee
    ee.Initialize(project="ee-danylaksono")
    s2 = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterDate(*DRY)
          .linkCollection(ee.ImageCollection("GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED"), ["cs_cdf"])
          .map(lambda i: i.updateMask(i.select("cs_cdf").gte(0.6))))
    s2m = s2.median()
    idx = ee.Image.cat([s2m.normalizedDifference(["B8", "B4"]).rename("ndvi"), s2m.normalizedDifference(["B8", "B12"]).rename("nbr"),
                        s2m.normalizedDifference(["B8", "B11"]).rename("ndmi")])
    dw = ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1").filterDate(*DRY) \
        .select(["water", "trees", "grass", "flooded_vegetation", "crops", "shrub_and_scrub", "built", "bare"]).mean()
    s1 = ee.ImageCollection("COPERNICUS/S1_GRD").filterDate(*DRY).filter(ee.Filter.eq("instrumentMode", "IW")) \
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH")).select(["VH", "VV"]).median()
    meta = ee.ImageCollection("projects/meta-forest-monitoring-okw37/assets/CanopyHeight").mosaic().rename("h_meta")
    eth = ee.Image("users/nlang/ETH_GlobalCanopyHeight_2020_10m_v1").rename("h_eth")
    palm = ee.ImageCollection("BIOPAMA/GlobalOilPalm/v1_2").select("classification").mosaic().rename("palm")
    img = ee.Image.cat([idx, dw, s1, meta, eth, palm]).unmask(-9999)
    rows = []
    for i in range(0, len(pts), 1500):
        chunk = pts.iloc[i:i + 1500]
        fc = ee.FeatureCollection([ee.Feature(ee.Geometry.Point([g.x, g.y]), {"pid": int(k)}) for k, g in chunk.geometry.items()])
        res = img.reduceRegions(fc, ee.Reducer.first(), scale=10, tileScale=4).getInfo()
        rows += [f["properties"] for f in res["features"]]
        print(f"  EE {min(i + 1500, len(pts))}/{len(pts)}", flush=True)
    v = pd.DataFrame(rows).set_index("pid").replace(-9999, np.nan)
    return v


def classify(p):
    ref = p[p.stratum == "forest_ref"]
    nbr_ref = ref.nbr.median() if len(ref) > 30 else 0.55
    vh_ref = ref.VH.median() if len(ref) > 30 else -14.0
    dwc = ["water", "trees", "grass", "flooded_vegetation", "crops", "shrub_and_scrub", "built", "bare"]
    top = p[dwc].fillna(-1).idxmax(axis=1).where(p[dwc].notna().any(axis=1), "none")   # no Dynamic World value: decided by the rest
    treeish = (p.trees >= 0.3) | (top == "trees")
    c = np.full(len(p), "B", dtype=object)
    c[(treeish & (p.nbr >= 0.7 * nbr_ref)).values] = "C"
    c[((p.trees >= 0.5) & (p.nbr >= 0.9 * nbr_ref) & (p.VH >= vh_ref - 1.5)).values] = "D"
    # bare now, whatever the fire year (a 2023 fire that is green again in 2025 is classed by its vegetation; recent_fire flags it)
    c[((top == "bare") | (p.nbr < 0.15) | ((p.trees < 0.2) & (p.ndvi < 0.45))).values] = "A"
    c[((top == "water") & (p.ndvi < 0.3)).values] = "F"      # open water only; Dynamic World 'flooded' on cleared peat was bare land
    p["recent_fire"] = p.last_fire >= 2023
    # KLH land cover 2022 is the authority for plantations: oil palm and acacia look like trees in every image product
    farm = p.PL_2022.isin(FARM) | p.palm.isin([1, 2]) | (top == "crops") | (top == "built")
    c[farm.values] = "E"
    p["condition"] = c
    p.loc[p.stratum == "forest_ref", "condition"] = "ref"
    return p, {"nbr_forest_ref": float(nbr_ref), "vh_forest_ref": float(vh_ref)}


def summarise(code, p, areas):
    rows = []
    q = p[p.stratum != "forest_ref"].copy()
    q["burned"] = np.where(q.times_burned >= 2, "2+ times", "once")
    for st, g in q.groupby("stratum"):
        n, A = len(g), areas[st]
        for (cl, bu), h in g.groupby(["condition", "burned"]):
            share = len(h) / n
            se = np.sqrt(share * (1 - share) / n)
            rows.append(dict(khg=code, stratum=st, condition=cl, label=CLASSES[cl], burned=bu, points=len(h), ha=share * A,
                             in_licence_share=float((h.IZIN_USAHA.fillna("NON KONSESI") != "NON KONSESI").mean()),
                             ha_low=max(share - 1.96 * se, 0) * A, ha_high=(share + 1.96 * se) * A, share_of_stratum=share))
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes", nargs="+", default=CODES)
    ap.add_argument("--n-reveg", type=int, default=3000)
    ap.add_argument("--n-other", type=int, default=1500)
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    allsum, meta = [], {}
    for code in a.codes:
        d = OUT + code + "/"
        os.makedirs(d, exist_ok=True)
        if os.path.exists(d + "points_raw.gpkg"):
            p = gpd.read_file(d + "points_raw.gpkg")
            info = json.load(open(d + "areas.json"))
            areas, khg_ha = info["areas"], info["khg_ha"]
        else:
            print(code, "local sampling", flush=True)
            p, areas, khg_ha = local_points(code, a.n_reveg, a.n_other)
            p.to_file(d + "points_raw.gpkg", driver="GPKG")
            json.dump({"areas": areas, "khg_ha": khg_ha}, open(d + "areas.json", "w"))
        if not (p.stratum == "forest_ref").any():            # first sampling drew no reference (GeometryCollection): add them
            print(code, "adding forest reference points", flush=True)
            r = forest_ref_points(code)
            r.index = range(len(p), len(p) + len(r))
            if os.path.exists(d + "ee_values.csv"):
                v0 = pd.read_csv(d + "ee_values.csv", index_col=0)
                pd.concat([v0, ee_values(r)]).to_csv(d + "ee_values.csv")
            p = pd.concat([p, r])
            p.to_file(d + "points_raw.gpkg", driver="GPKG")
        if os.path.exists(d + "ee_values.csv"):
            v = pd.read_csv(d + "ee_values.csv", index_col=0)
        else:
            print(code, "Earth Engine values for", len(p), "points", flush=True)
            v = ee_values(p)
            v.to_csv(d + "ee_values.csv")
        p = p.join(v)
        p, ref = classify(p)
        p.to_file(d + "points.gpkg", driver="GPKG")
        s = summarise(code, p, areas)
        allsum.append(s)
        meta[code] = dict(ref, khg_ha=khg_ha, burned_reveg_ha=areas.get("reveg", 0), burned_other_ha=areas.get("other", 0),
                          points=int((p.stratum != "forest_ref").sum()), ref_points=int((p.stratum == "forest_ref").sum()))
        print(code, json.dumps(meta[code]), flush=True)
    S = pd.concat(allsum, ignore_index=True)
    S.to_csv(OUT + "condition_by_class.csv", index=False)
    json.dump(meta, open(OUT + "pilot_meta.json", "w"), indent=1)
    print(S.groupby(["khg", "stratum", "condition"]).ha.sum().round(0).unstack("condition").fillna(0).to_string())


if __name__ == "__main__":
    main()
