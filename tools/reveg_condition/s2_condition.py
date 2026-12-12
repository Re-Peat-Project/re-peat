"""Condition of burned peat from open cloud-native Sentinel data, without Earth Engine or GEDI (user decision 2026-12-09).

    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/s2_condition.py features [--codes ...]   # resumable, per tile
    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/s2_condition.py classify [--codes ...]

Data (no login):
  Sentinel-2 L2A, Earth Search on AWS (Element84), collection sentinel-2-c1-l2a: green, red, nir, swir16, swir22, scl;
    reflectance = DN x 0.0001 - 0.1 (STAC raster:bands); clear = SCL 4 vegetation, 5 bare, 6 water; scenes with < 90% cloud.
  Sentinel-1 RTC gamma0 (VV, VH), Microsoft Planetary Computer, collection sentinel-1-rtc (anonymous URL signing).
Area: burned area 2015-2026 (KLH) inside the revegetation sub-KHG (pixel.local_vectors), plus tiles holding never-burned forest
  reference points of the pilot (pilot.py forest_ref) so the reference exists in every KHG.
Grid: UTM of the KHG, 20 m, 10 km tiles; tiles with no burned or reference pixels are skipped. Per tile a feature GeoTIFF is kept
  under _exports/reveg_condition_pilot/<code>/s2/tiles/ (resume: existing tiles are not read again).
Features per pixel, dry seasons June-October:
  ndvi75, nbr75, ndmi75   75th percentile of clear 2026 scenes (haze lowers values; the upper quartile is more robust)
  ndmi10                  10th percentile of NDMI over clear 2025+2026 scenes (fern and grass dry out more than trees)
  ndvisd                  NDVI standard deviation over 2025+2026 (clearing, harvest)
  ndwi75                  75th percentile of (green - nir)/(green + nir) in 2026 (open water)
  vh, vv                  median Sentinel-1 gamma0 in 2026, dB (woody volume scatters more in VH than fern or grass)
  n26                     clear 2026 scenes
Reference: medians over never-burned forest pixels (KLH PPEG 2022 forest classes, outside every KLH burn polygon + 100 m) in the
  processed tiles.
Classes (thresholds are stated assumptions, not calibrated; see README):
  4 water                 ndwi75 > 0 and ndvi75 < 0.3
  1 bare                  nbr75 < 0.15 or ndvi75 < 0.45
  3 forest-like           nbr75 >= 0.9 x ref, vh >= ref - 1.5 dB, ndmi10 >= ref - 0.05
  2 young or patchy trees nbr75 >= 0.7 x ref and vh >= ref - 3 dB (not forest-like)
  5 open vegetation       the rest (fern, grass, shrub)
  9 no clear 2026 view, or burned in 2026
Method per Perdirjen PPKL P.4/2018 (assumed mapping): bare + open -> full planting; young/patchy trees -> enrichment;
  forest-like -> natural succession.
Outputs: <code>/s2/condition_20m.tif, s2_condition_area.csv (all KHG), s2_reference.json.
"""
import argparse
import json
import os
import time
import warnings

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import rasterio
from rasterio.features import rasterize
from shapely.geometry import box
from shapely.ops import unary_union

import pilot as P
import pixel as X

warnings.filterwarnings("ignore")
ES = "https://earth-search.aws.element84.com/v1"
PCURL = "https://planetarycomputer.microsoft.com/api/stac/v1"
RES, TILE = 20, 10000
S1_MAX = 12          # Sentinel-1 scenes per tile, spread over the 2026 dry season (reading is the slow part)
SEASONS = {2025: "2025-06-01/2025-10-31", 2026: "2026-06-01/2026-10-31"}
FEATS = ["ndvi75", "nbr75", "ndmi75", "ndmi10", "ndvisd", "ndwi75", "vh", "vv", "n26", "burn_times", "burn_last", "licence", "forest_ref"]
CLASS = {1: "Bare", 2: "Young or patchy trees", 3: "Forest-like", 4: "Water", 5: "Open vegetation (fern, grass, shrub)",
         9: "No clear 2026 view / burned 2026"}
METHOD = {1: "Full planting", 5: "Full planting", 2: "Enrichment planting", 3: "Natural succession", 4: "Water", 9: "Not assessed"}


def vectors(code):
    burned, farm, lic, _ = X.local_vectors(code)
    utm = gpd.GeoSeries([box(*burned.total_bounds)], crs=4326).estimate_utm_crs()
    burned = burned.to_crs(utm)
    lic = gpd.GeoSeries([lic], crs=4326).to_crs(utm).iloc[0]
    pts = gpd.read_file(P.OUT + code + "/points.gpkg")
    ref = pts[pts.stratum == "forest_ref"].to_crs(utm)
    return burned, lic, ref, utm


def forest_mask_geom(code, utm, bounds):
    """Never-burned forest (KLH PPEG 2022 forest classes) outside every KLH burn polygon (+100 m), clipped to bounds (UTM)."""
    bb = tuple(gpd.GeoSeries([box(*bounds)], crs=utm).to_crs(4326).total_bounds)
    f = pyogrio.read_dataframe(P.PPEG, bbox=bb, columns=["PL_2022"])
    f = f[f.PL_2022.isin(P.FOREST)].to_crs(utm)
    b = pyogrio.read_dataframe(P.BURN, bbox=bb, columns=[]).to_crs(utm)
    if f.empty:
        return None
    g = unary_union(f.geometry.values).intersection(box(*bounds))
    if not b.empty:
        g = g.difference(unary_union(b.geometry.values).buffer(100))
    return g if not g.is_empty else None


def tiles(burned, ref):
    x0, y0, x1, y1 = burned.total_bounds
    x0, y0 = np.floor(x0 / TILE) * TILE, np.floor(y0 / TILE) * TILE
    out = []
    area = unary_union(burned.geometry.values)
    for x in np.arange(x0, x1, TILE):
        for y in np.arange(y0, y1, TILE):
            if box(x, y, x + TILE, y + TILE).intersects(area):
                out.append((x, y))
    # reference tiles: the tiles holding the most forest reference points (up to 4), wherever they are
    rx = (np.floor(ref.geometry.x / TILE) * TILE).astype(int)
    ry = (np.floor(ref.geometry.y / TILE) * TILE).astype(int)
    for (x, y), _ in pd.Series(1, index=pd.MultiIndex.from_arrays([rx, ry])).groupby(level=[0, 1]).size().sort_values(ascending=False).head(4).items():
        if (x, y) not in out:
            out.append((float(x), float(y)))
    return out


def search(bounds_ll):
    import pystac_client
    import planetary_computer as pc
    es = pystac_client.Client.open(ES)
    s2 = {y: list(es.search(collections=["sentinel-2-c1-l2a"], bbox=bounds_ll, datetime=d,
                            query={"eo:cloud_cover": {"lt": 90}}).items()) for y, d in SEASONS.items()}
    pcc = pystac_client.Client.open(PCURL, modifier=pc.sign_inplace)
    s1 = [i for i in pcc.search(collections=["sentinel-1-rtc"], bbox=bounds_ll, datetime=SEASONS[2026]).items() if {"vh", "vv"} <= set(i.assets)]   # dual-pol only
    return s2, s1


def read_s1(items, gb):
    """Median Sentinel-1 RTC gamma0 (dB) per band on the tile grid. Read with rasterio + WarpedVRT: odc-stac does not see the
    'vh' asset of the Planetary Computer sentinel-1-rtc items (its band list comes from the collection metadata)."""
    from rasterio.vrt import WarpedVRT
    from rasterio.enums import Resampling
    from shapely.geometry import shape
    from concurrent.futures import ThreadPoolExecutor
    tb = gpd.GeoSeries([box(*gb.boundingbox)], crs=str(gb.crs)).to_crs(4326).iloc[0]
    res = {"vh": [], "vv": []}
    its = sorted([it for it in items if shape(it.geometry).intersects(tb)], key=lambda i: i.datetime)
    its = [its[int(k)] for k in np.linspace(0, len(its) - 1, min(S1_MAX, len(its)))] if its else []   # spread over the season

    def one(job):
        import planetary_computer as pc
        it, b = job
        for attempt in range(3):            # signed URLs expire (about an hour): sign at read time; retry transient errors
            try:
                with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES", VSI_CACHE="TRUE"), \
                        rasterio.open(pc.sign(it.assets[b].href), overview_level=0) as src, \
                        WarpedVRT(src, crs=str(gb.crs), transform=gb.affine, width=gb.shape[1], height=gb.shape[0],
                                  resampling=Resampling.average, src_nodata=src.nodata) as v:
                    a = v.read(1, masked=True).astype("float32").filled(np.nan)
                break
            except rasterio.errors.RasterioIOError:
                if attempt == 2:
                    raise                   # never fill a failed read with NaN: the tile is retried as a whole
                time.sleep(20)
        a[~(a > 0)] = np.nan
        return b, a
    with ThreadPoolExecutor(16) as ex:
        for b, a in ex.map(one, [(it, b) for it in its for b in res]):
            res[b].append(a)
    if not res["vh"]:
        n = np.full(gb.shape, np.nan, "float32")
        return n, n
    return tuple(10 * np.log10(np.nanmedian(np.stack(res[b]), axis=0)) for b in ("vh", "vv"))


def tile_features(x, y, utm, s2, s1, burned, lic, fgeom):
    import odc.stac
    import dask
    from shapely.geometry import shape as _shape
    # speed: cloud GDAL defaults (no directory listing, unsigned S3) and many I/O threads; reads are network-bound
    odc.stac.configure_rio(cloud_defaults=True, aws={"aws_unsigned": True})
    dask.config.set(scheduler="threads", num_workers=16)
    from odc.geo.geobox import GeoBox
    from odc.geo.geom import BoundingBox
    gb = GeoBox.from_bbox(BoundingBox(x, y, x + TILE, y + TILE, crs=utm), resolution=RES)
    tr, shape = gb.affine, gb.shape
    times = rasterize(((g, t) for g, t in zip(burned.geometry, burned.times)), out_shape=shape, transform=tr, fill=0, dtype="uint8")
    last = rasterize(((g, int(l) - 2000) for g, l in zip(burned.geometry, burned["last"])), out_shape=shape, transform=tr, fill=0, dtype="uint8")
    licm = rasterize([(lic, 1)], out_shape=shape, transform=tr, fill=0, dtype="uint8") if lic and not lic.is_empty else np.zeros(shape, "uint8")
    fr = np.zeros(shape, "uint8")
    if fgeom is not None:
        g = fgeom.intersection(box(x, y, x + TILE, y + TILE))
        if not g.is_empty:
            fr = rasterize([(g, 1)], out_shape=shape, transform=tr, fill=0, dtype="uint8")
    if times.max() == 0 and fr.max() == 0:
        return None, gb

    def load(items):
        if not items:
            return None
        ds = odc.stac.load(items, bands=["green", "red", "nir", "swir16", "swir22", "scl"], geobox=gb, groupby="solar_day",
                           chunks={"x": 512, "y": 512}, resampling={"scl": "nearest", "*": "average"}, pool=16, fail_on_error=True)
        ds = ds.compute()
        clear = ds.scl.isin([4, 5, 6])
        r = {b: (ds[b].astype("float32") * 1e-4 - 0.1).where(clear & (ds[b] > 0)) for b in ["green", "red", "nir", "swir16", "swir22"]}
        nd = lambda a, b: (a - b) / (a + b)  # noqa: E731
        return dict(ndvi=nd(r["nir"], r["red"]), nbr=nd(r["nir"], r["swir22"]), ndmi=nd(r["nir"], r["swir16"]), ndwi=nd(r["green"], r["nir"]))
    tb = gpd.GeoSeries([box(x, y, x + TILE, y + TILE)], crs=utm).to_crs(4326).iloc[0]
    over = lambda its: [i for i in its if _shape(i.geometry).intersects(tb)]  # noqa: E731
    a25, a26 = load(over(s2[2025])), load(over(s2[2026]))
    import xarray as xr
    q = lambda d, p: d.quantile(p, dim="time", skipna=True).values  # noqa: E731
    both_ndmi = xr.concat([a25["ndmi"], a26["ndmi"]], "time") if a25 else a26["ndmi"]
    both_ndvi = xr.concat([a25["ndvi"], a26["ndvi"]], "time") if a25 else a26["ndvi"]
    out = {"ndvi75": q(a26["ndvi"], .75), "nbr75": q(a26["nbr"], .75), "ndmi75": q(a26["ndmi"], .75), "ndmi10": q(both_ndmi, .10),
           "ndvisd": both_ndvi.std("time", skipna=True).values, "ndwi75": q(a26["ndwi"], .75), "n26": a26["ndvi"].notnull().sum("time").values}
    if s1:
        out["vh"], out["vv"] = read_s1(s1, gb)
    else:
        out["vh"] = out["vv"] = np.full(shape, np.nan, "float32")
    out.update(burn_times=times, burn_last=last, licence=licm, forest_ref=fr)
    return np.stack([np.asarray(out[k], "float32") for k in FEATS]), gb


def features(codes):
    for code in codes:
        d = P.OUT + code + "/s2/tiles/"
        os.makedirs(d, exist_ok=True)
        burned, lic, ref, utm = vectors(code)
        T = tiles(burned, ref)
        allb = gpd.GeoSeries([box(*b) for b in [(x, y, x + TILE, y + TILE) for x, y in T]], crs=utm)
        fgeom = forest_mask_geom(code, utm, allb.total_bounds)
        s2, s1 = search(tuple(allb.to_crs(4326).total_bounds))
        print(code, len(T), "tiles;", {k: len(v) for k, v in s2.items()}, "S2 scenes;", len(s1), "S1 scenes", flush=True)
        for i, (x, y) in enumerate(T):
            f = d + f"t_{int(x)}_{int(y)}.tif"
            if os.path.exists(f) or os.path.exists(f + ".empty"):
                continue
            arr = None
            for attempt in range(5):        # network reads fail now and then (DNS drops on this laptop): wait, retry, then skip (logged)
                try:
                    arr, gb = tile_features(x, y, utm, s2, s1, burned, lic, fgeom)
                    break
                except Exception as e:  # noqa: BLE001
                    print(f"  {code} tile {i + 1} attempt {attempt + 1} failed: {str(e)[:120]}", flush=True)
                    time.sleep(60)
                    gb = None
            if arr is None and gb is not None:
                open(f + ".empty", "w").close()
                continue
            if arr is None:
                continue
            with rasterio.open(f, "w", driver="GTiff", height=arr.shape[1], width=arr.shape[2], count=arr.shape[0], dtype="float32",
                               crs=str(utm), transform=gb.affine, compress="deflate", predictor=3, nodata=np.nan) as o:
                o.write(arr)
                o.descriptions = tuple(FEATS)
            print(f"  {code} tile {i + 1}/{len(T)} done", flush=True)


def classify(codes):
    from rasterio.merge import merge
    rows, refs = [], {}
    for code in codes:
        d = P.OUT + code + "/s2/"
        fs = sorted(f for f in os.listdir(d + "tiles") if f.endswith(".tif"))
        stacks = []
        for f in fs:
            with rasterio.open(d + "tiles/" + f) as s:
                stacks.append((s.read(), s.transform, s.crs))
        R = np.concatenate([a[:, a[FEATS.index("forest_ref")] == 1] for a, _, _ in stacks], axis=1)
        ref = {k: float(np.nanmedian(R[FEATS.index(k)])) for k in ["nbr75", "ndvi75", "ndmi10", "vh", "vv", "ndvisd"]}
        ref["n_pixels"] = int(R.shape[1])
        refs[code] = ref
        outs = []
        for a, tr, crs in stacks:
            g = lambda k: a[FEATS.index(k)]  # noqa: E731
            c = np.full(a.shape[1:], 5, "uint8")
            c[(g("nbr75") >= 0.7 * ref["nbr75"]) & (g("vh") >= ref["vh"] - 3)] = 2
            c[(g("nbr75") >= 0.9 * ref["nbr75"]) & (g("vh") >= ref["vh"] - 1.5) & (g("ndmi10") >= ref["ndmi10"] - 0.05)] = 3
            c[(g("nbr75") < 0.15) | (g("ndvi75") < 0.45)] = 1
            c[(g("ndwi75") > 0) & (g("ndvi75") < 0.3)] = 4
            c[(g("n26") < 1) | np.isnan(g("nbr75")) | np.isnan(g("vh")) | (g("burn_last") == 26)] = 9
            c[g("burn_times") == 0] = 0
            for cl in CLASS:
                for t in (1, 2, 3):
                    for li in (0, 1):
                        n = int(np.sum((c == cl) & (g("burn_times") == t) & (g("licence") == li)))
                        if n:
                            rows.append(dict(khg=code, condition=CLASS[cl], method=METHOD[cl], times_burned=t, in_licence=li, ha=n * RES * RES / 1e4))
            mem = rasterio.MemoryFile()
            with mem.open(driver="GTiff", height=c.shape[0], width=c.shape[1], count=1, dtype="uint8", crs=crs, transform=tr, nodata=0) as m:
                m.write(c, 1)
            outs.append(mem)
        srcs = [m.open() for m in outs]
        mos, tr = merge(srcs, nodata=0)
        with rasterio.open(d + "condition_20m.tif", "w", driver="GTiff", height=mos.shape[1], width=mos.shape[2], count=1, dtype="uint8",
                           crs=srcs[0].crs, transform=tr, compress="deflate", nodata=0) as o:
            o.write(mos[0], 1)
        print(code, "reference", {k: round(v, 3) for k, v in ref.items()}, flush=True)
    A = pd.DataFrame(rows).groupby(["khg", "condition", "method", "times_burned", "in_licence"], as_index=False).ha.sum()
    A.to_csv(P.OUT + "s2_condition_area.csv", index=False)
    json.dump(refs, open(P.OUT + "s2_reference.json", "w"), indent=1)
    print(A.pivot_table(index="khg", columns="condition", values="ha", aggfunc="sum").round(0).to_string())
    print(A.pivot_table(index="khg", columns="method", values="ha", aggfunc="sum").round(0).to_string())


def s1_fix(codes):
    """Re-read Sentinel-1 for tiles where VH is missing on more than 10% of burned/reference pixels (an earlier version filled
    failed reads with NaN)."""
    from odc.geo.geobox import GeoBox
    from odc.geo.geom import BoundingBox
    for code in codes:
        d = P.OUT + code + "/s2/tiles/"
        burned, lic, ref, utm = vectors(code)
        T = tiles(burned, ref)
        allb = gpd.GeoSeries([box(x, y, x + TILE, y + TILE) for x, y in T], crs=utm)
        _, s1 = search(tuple(allb.to_crs(4326).total_bounds))
        for f in sorted(x for x in os.listdir(d) if x.endswith(".tif")):
            with rasterio.open(d + f) as s:
                a, prof = s.read(), s.profile
            m = (a[FEATS.index("burn_times")] > 0) | (a[FEATS.index("forest_ref")] > 0)
            if m.sum() == 0 or np.isnan(a[FEATS.index("vh")][m]).mean() <= 0.1:
                continue
            x, y = (float(v) for v in f[2:-4].split("_"))
            gb = GeoBox.from_bbox(BoundingBox(x, y, x + TILE, y + TILE, crs=utm), resolution=RES)
            for attempt in range(5):
                try:
                    a[FEATS.index("vh")], a[FEATS.index("vv")] = read_s1(s1, gb)
                    break
                except Exception as e:  # noqa: BLE001
                    print(f"  {code} {f} attempt {attempt + 1} failed: {str(e)[:100]}", flush=True)
                    time.sleep(60)
            else:
                continue
            with rasterio.open(d + f, "w", **prof) as o:
                o.write(a)
                o.descriptions = tuple(FEATS)
            print(f"  {code} {f} S1 re-read, VH missing now {np.isnan(a[FEATS.index('vh')][m]).mean():.1%}", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["features", "classify", "s1-fix"])
    ap.add_argument("--codes", nargs="+", default=P.CODES)
    a = ap.parse_args()
    {"features": features, "classify": classify, "s1-fix": s1_fix}[a.step](a.codes)
