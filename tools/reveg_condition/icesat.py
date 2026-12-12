"""ICESat-2 canopy height check of the land-cover classes (SlideRule public servers, PhoREAL on ATL03 photons classed by ATL08).

    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/icesat.py [--codes ...]

20 m along-track segments, 2025-01-01 to today, inside the burned area of the revegetation sub-KHG. Each segment gets our class
(landcover.py asset), the 1-ha canopy cover and the method (canopy.py). h_canopy = 98th percentile canopy photon height above ground.
Output: _exports/reveg_condition_pilot/<code>/icesat_check.csv; icesat_check_all.csv.
"""
import argparse

import ee
import geopandas as gpd
import pandas as pd
from shapely.geometry import mapping

import pilot as P
import pixel as X
import canopy as C
from sliderule import sliderule, icesat2


def run(code):
    burned, *_ = X.local_vectors(code)
    area = burned.geometry.union_all() if hasattr(burned.geometry, "union_all") else burned.unary_union
    hull = area.convex_hull.buffer(0.002).simplify(0.001)
    poly = [{"lon": x, "lat": y} for x, y in list(hull.exterior.coords)]
    parms = {"poly": poly, "t0": "2025-01-01T00:00:00Z", "t1": "2026-12-08T00:00:00Z", "srt": icesat2.SRT_LAND,
             "len": 20, "res": 20, "pass_invalid": True, "cnf": 0,
             "atl08_class": ["atl08_ground", "atl08_canopy", "atl08_top_of_canopy"],
             "phoreal": {"binsize": 1.0, "geoloc": "center", "use_abs_h": False, "send_waveform": False}}
    g = icesat2.atl08p(parms)
    if g is None or len(g) == 0:
        return pd.DataFrame()
    g = g.to_crs(4326) if g.crs else g.set_crs(4326)
    g = gpd.sjoin(g.reset_index(), gpd.GeoDataFrame(geometry=[area], crs=4326), predicate="within").drop(columns="index_right")
    img, tree, cell10, method, win = C.layers(code)
    ours = ee.Image.cat([img.select(["lc", "times", "last", "licence"]), cell10, method, win])
    rows = []
    for i in range(0, len(g), 3000):
        c = g.iloc[i:i + 3000]
        fc = ee.FeatureCollection([ee.Feature(ee.Geometry.Point([p.x, p.y]), {"i": int(k)}) for k, p in zip(c.index, c.geometry)])
        rows += [f["properties"] for f in ours.reduceRegions(fc, ee.Reducer.first(), 10, tileScale=4).getInfo()["features"]]
    V = pd.DataFrame(rows).set_index("i")
    keep = [c for c in ["time", "h_canopy", "h_max_canopy", "h_mean_canopy", "canopy_openness", "h_te_median", "ground_photon_count",
                        "vegetation_photon_count", "gt", "rgt", "cycle", "solar_elevation"] if c in g.columns]
    out = g[keep].join(V)
    out["lon"], out["lat"] = g.geometry.x, g.geometry.y
    out["khg"] = code
    return out.reset_index()


def main():
    ee.Initialize(project="ee-danylaksono")
    # the public cluster needs a GitHub login since v5.9: SLIDERULE_GITHUB_TOKEN (same login as repeat_common.fetch_icesat2)
    import os
    import sys
    if not os.environ.get("SLIDERULE_GITHUB_TOKEN"):
        sys.exit("set SLIDERULE_GITHUB_TOKEN (e.g. SLIDERULE_GITHUB_TOKEN=$(gh auth token))")
    s = sliderule.create_session(verbose=False)
    s.authenticate()
    if not s.ps_access_token:
        sys.exit("SlideRule login failed")
    setattr(sys.modules["sliderule.sliderule"], "slideruleSession", s)
    s.throw_exceptions = True
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes", nargs="+", default=P.CODES)
    a = ap.parse_args()
    allg = []
    for code in a.codes:
        d = run(code)
        d.to_csv(P.OUT + code + "/icesat_check.csv", index=False)
        print(code, "segments:", len(d), flush=True)
        allg.append(d)
    pd.concat(allg).to_csv(P.OUT + "icesat_check_all.csv", index=False)


if __name__ == "__main__":
    main()
