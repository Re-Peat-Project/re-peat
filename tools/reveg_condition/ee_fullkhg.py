"""Whole-KHG run of the condition classes plus detection of recent burns that are not in the KLH burned-area layer
(user request 2026-12-09; first sample: 16.02.01 Sungai Sugihan - Sungai Lumpur). Earth Engine batch export; cost is measured.

    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/ee_fullkhg.py export --codes 16.02.01
    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/ee_fullkhg.py status
    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/ee_fullkhg.py collect --codes 16.02.01

Area: the whole KHG (KLH 337-KHG boundary). Uploaded vectors (simplified to 20 m): KLH burned area 2015-2026 inside the KHG by
times burned and last year; sub-KHG intervention classes; licences (PPEG IZIN_USAHA).
Bands of the exported asset full_<code> (20 m):
  cls       condition class as ee_condition.py (1 bare, 5 open, 2 young/patchy trees, 3 forest-like, 4 water, 9 not assessed);
            the forest reference = pilot forest_ref points, as ee_condition.py
  mb        MapBiomas Indonesia Collection 5.0 class 2025
  times     KLH times burned 2015-2026 (0 = never), last = last KLH burn year - 2000
  sub       sub-KHG intervention: 1 revegetate_fire, 2 block, 3 block_water, 4 block_wells, 5 close_canals, 6 maintain, 0 none
  licence   1 inside a licence
  nb        new-burn flag 2025-2026: 1 burn confirmed by a fire record, 2 sharp drop without a fire record (clearing, harvest or
            unconfirmed burn), 0 none; nbm = month of the first low observation (months since 2025-01, 1-24)
New-burn rule (Sentinel-2 L2A, SCL clear 4/5/6): pre = 75th percentile NBR of 2024; post = 2nd lowest clear NBR in
  2025-01-01..2026-12-07 (one low value can be cloud shadow); dNBR = pre - post >= 0.27 (USGS/Key & Benson "moderate severity")
  and post <= 0.10, at least 2 clear observations below pre - 0.27; patches >= 0.5 ha (connected pixels >= 13 at 20 m).
  Fire record: MODIS MCD64A1 burned 2025-01..2026-09 at the pixel, or a FIRMS active-fire pixel (MODIS, 1 km) in 2025-2026
  within 1 km. "Not in KLH" = outside every KLH 2025/2026 burn polygon.
Outputs: asset full_<code>, _exports/reveg_condition_pilot/<code>/full_area.csv, full_newburn.csv; EECU in status.
"""
import argparse
import json
import socket
import time

import ee
import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
from shapely.geometry import mapping

import pilot as P
import ee_condition as E

ASSET = "projects/ee-danylaksono/assets/reveg_pilot"
TASKS = P.OUT + "fullkhg_tasks.json"
SUB = {"revegetate_fire": 1, "block": 2, "block_water": 3, "block_wells": 4, "close_canals": 5, "maintain": 6}


def wait_dns(host="oauth2.googleapis.com", tries=30):
    """This laptop loses DNS for minutes at a time: wait for it rather than fail."""
    for _ in range(tries):
        try:
            socket.getaddrinfo(host, 443)
            return
        except OSError:
            time.sleep(20)


def fc_from(gdf, props):
    return ee.FeatureCollection([ee.Feature(ee.Geometry(mapping(g)), {p: int(v) for p, v in zip(props, vals)})
                                 for g, *vals in zip(gdf.geometry, *[gdf[p] for p in props])])


def vectors(code):
    k = pyogrio.read_dataframe(P.GPKG, layer="khg_337", where=f"khg_code = '{code}'")
    utm = k.estimate_utm_crs()
    k = k.to_crs(utm)
    bb = tuple(k.to_crs(4326).total_bounds)
    b = gpd.clip(pyogrio.read_dataframe(P.BURN, bbox=bb, columns=[f"BA_{y}" for y in P.YEARS]).to_crs(utm), k).explode(index_parts=False)
    yrs = np.array([[pd.notna(v) and str(v).strip() not in ("", "None") for v in r] for r in b[[f"BA_{y}" for y in P.YEARS]].values])
    b["times"] = np.minimum(yrs.sum(1), 3)
    b["last"] = np.where(yrs.any(1), np.array(P.YEARS)[np.argmax(np.cumsum(yrs, 1), 1)], 0) - 2000
    b["klh2526"] = (yrs[:, P.YEARS.index(2025)] | yrs[:, P.YEARS.index(2026)]).astype(int)
    b = b[b.times > 0].dissolve(by=["times", "last", "klh2526"]).reset_index()
    b["geometry"] = b.geometry.buffer(0).simplify(20)
    s = pyogrio.read_dataframe(P.GPKG, layer="sub_khg", where=f"khg_code = '{code}'", columns=["intervention"]).to_crs(utm)
    s["sub"] = s.intervention.map(SUB).fillna(0).astype(int)
    s = s.dissolve(by="sub").reset_index()
    s["geometry"] = s.geometry.buffer(0).simplify(20)
    pp = gpd.clip(pyogrio.read_dataframe(P.PPEG, bbox=bb, columns=["IZIN_USAHA"]).to_crs(utm), k)
    lic = pp[pp.IZIN_USAHA.fillna("NON KONSESI") != "NON KONSESI"].dissolve()
    lic["v"] = 1
    lic["geometry"] = lic.geometry.buffer(0).simplify(20)
    kg = k.geometry.buffer(0).simplify(50)
    to = lambda g: g.to_crs(4326)  # noqa: E731
    return to(gpd.GeoDataFrame(geometry=kg, crs=utm)), to(b), to(s), to(lic)


REFS = P.OUT + "fullkhg_refs.json"


def reference(code, f):
    """Median features at never-burned peat-forest points of the KHG (KLH 2022 primary/secondary swamp forest minus burned + 100 m):
    the pilot points.gpkg if present, else pilot.forest_ref_points(). With fewer than 30 valid points (little forest left, e.g.
    small Riau islands) the nearest pilot KHG's reference is borrowed; the source is logged in fullkhg_refs.json."""
    try:
        refs = json.load(open(REFS))
    except FileNotFoundError:
        refs = {}
    if code in refs:
        return refs[code]["ref"]
    try:
        pts = gpd.read_file(P.OUT + code + "/points.gpkg")
        rp = pts[pts.stratum == "forest_ref"]
    except Exception:  # noqa: BLE001
        rp = P.forest_ref_points(code)
    rp = rp[~rp.geometry.is_empty]
    src = "own forest"
    ref = None
    if len(rp) >= 30:
        rfc = ee.FeatureCollection([ee.Feature(ee.Geometry.Point([q.x, q.y])) for q in rp.geometry])
        r = f.reduceRegions(rfc, ee.Reducer.first(), 20, tileScale=4).filter(ee.Filter.notNull(E.FEATS))
        n = r.size().getInfo()
        if n >= 30:
            ref = dict(zip(E.FEATS, r.reduceColumns(ee.Reducer.median().repeat(len(E.FEATS)), E.FEATS).getInfo()["median"]))
    if ref is None:
        pilot = {"14": "14.03-07-12.01", "15": "14.03-07-12.01", "16": "16.02.01", "61": "62.06-11-14.01", "62": "62.06-11-14.01",
                 "63": "62.06-11-14.01"}[code[:2]]
        ref, src = refs[pilot]["ref"] if pilot in refs else None, f"borrowed from {pilot}"
        if ref is None:
            raise RuntimeError(f"{code}: no forest reference and pilot {pilot} not done yet")
    refs[code] = {"ref": ref, "source": src, "points": int(len(rp))}
    json.dump(refs, open(REFS, "w"), indent=1)
    print(code, "reference:", src, len(rp), "points", flush=True)
    return ref


def build(code):
    kg, b, s, lic = vectors(code)
    region = ee.Geometry(mapping(kg.geometry.iloc[0]))
    bfc = fc_from(b, ["times", "last", "klh2526"])
    times = bfc.reduceToImage(["times"], ee.Reducer.max()).unmask(0).rename("times")
    last = bfc.reduceToImage(["last"], ee.Reducer.max()).unmask(0).rename("last")
    klh2526 = bfc.reduceToImage(["klh2526"], ee.Reducer.max()).unmask(0)
    sub = fc_from(s, ["sub"]).reduceToImage(["sub"], ee.Reducer.first()).unmask(0).rename("sub")
    licm = fc_from(lic, ["v"]).reduceToImage(["v"], ee.Reducer.first()).unmask(0).rename("licence") if len(lic) else ee.Image(0).rename("licence")
    # condition classes, reference from the pilot forest points (as ee_condition.py)
    f = E.features(region)
    ref = reference(code, f)
    fake_lc = ee.Image.cat([ee.Image(1).rename("lc"), last])            # classify() needs lc mask and last year
    cls = E.classify(f, ref, fake_lc).rename("cls")
    mb = ee.Image(E.MB_ASSET).select("classification_2025").rename("mb")
    # new burns 2025-2026
    s2 = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(region).filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 90)))

    def nbr(i):
        scl = i.select("SCL")
        clear = scl.eq(4).Or(scl.eq(5)).Or(scl.eq(6))
        t = ee.Date(i.get("system:time_start")).difference(ee.Date("2025-01-01"), "month").floor().add(1)
        return i.normalizedDifference(["B8", "B12"]).rename("nbr").updateMask(clear) \
            .addBands(ee.Image.constant(t).float().rename("m").updateMask(clear))
    pre = s2.filterDate("2024-01-01", "2025-01-01").map(nbr).select("nbr").reduce(ee.Reducer.percentile([75])).rename("pre")
    post_c = s2.filterDate("2025-01-01", "2026-12-08").map(nbr)
    post = post_c.select("nbr").reduce(ee.Reducer.percentile([5])).rename("post")       # ~2nd lowest of 20-40 clear views
    low = post_c.map(lambda i: i.select("nbr").lt(pre.subtract(0.27)).rename("low").addBands(i.select("m")))
    nlow = low.select("low").sum()
    first_m = low.map(lambda i: i.select("m").updateMask(i.select("low"))).min().rename("nbm")
    drop = pre.subtract(post).gte(0.27).And(post.lte(0.10)).And(nlow.gte(2))
    size = drop.selfMask().connectedPixelCount(64, True)
    drop = drop.And(size.gte(13)).unmask(0)
    mcd = ee.ImageCollection("MODIS/061/MCD64A1").filterDate("2025-01-01", "2026-12-31").select("BurnDate").max().gt(0).unmask(0)
    firms = ee.ImageCollection("FIRMS").filterDate("2025-01-01", "2026-12-31").select("T21").max().gt(0).unmask(0) \
        .focalMax(1000, "circle", "meters")
    confirmed = mcd.Or(firms)
    nb = ee.Image(0).where(drop.And(confirmed), 1).where(drop.And(confirmed.Not()), 2).rename("nb")
    out = ee.Image.cat([cls, mb, times, last, sub, licm, nb, first_m.unmask(0).rename("nbm"), klh2526.rename("klh2526")]).toByte().clip(region)
    return out, region, ref


def export(codes):
    wait_dns()
    tasks = {}
    for code in codes:
        try:
            wait_dns()
            out, region, ref = build(code)
        except Exception as ex:  # noqa: BLE001
            print(code, "BUILD FAILED:", str(ex)[:300], flush=True)
            continue
        aid = f"{ASSET}/full_{E.sid(code)}"
        try:
            ee.data.deleteAsset(aid)
        except ee.EEException:
            pass
        t = ee.batch.Export.image.toAsset(out, description=f"full_{E.sid(code)}", assetId=aid, region=region.bounds(), scale=20,
                                          crs="EPSG:4326", maxPixels=1e11)
        t.start()
        tasks[code] = t.id
        print(code, "task", t.id, "| reference", {k: round(v, 3) for k, v in ref.items()}, flush=True)
    try:
        old = json.load(open(TASKS))
    except FileNotFoundError:
        old = {}
    old.update(tasks)
    json.dump(old, open(TASKS, "w"), indent=1)


def status():
    wait_dns()
    for code, tid in json.load(open(TASKS)).items():
        md = ee.data.getOperation(f"projects/ee-danylaksono/operations/{tid}").get("metadata", {})
        print(code, md.get("state"), round(md.get("batchEecuUsageSeconds", 0) / 3600, 2), "EECU-h", flush=True)


def collect(codes):
    wait_dns()
    for code in codes:
        img = ee.Image(f"{ASSET}/full_{E.sid(code)}")
        reg = img.geometry()

        def groups(key, scale=20):
            g = ee.Image.pixelArea().divide(1e4).addBands(key.rename("k")).reduceRegion(
                ee.Reducer.sum().group(1, "k"), reg, scale, maxPixels=1e11, tileScale=8).getInfo()["groups"]
            return {int(x["k"]): x["sum"] for x in g}
        # condition x KLH times burned (0 = never) x new burn x sub-KHG reveg x plantation (MapBiomas)
        # new burn = burned 2025-2026 by Sentinel-2 with a fire record and NOT in the KLH 2025/2026 polygons; it can lie on land
        # KLH mapped as burned in earlier years (re-burn), so new_2526 overlaps times_burned > 0
        plant = img.select("mb").eq(35).multiply(1).add(img.select("mb").eq(80).Or(img.select("mb").eq(9)).multiply(2))
        new = img.select("nb").eq(1).And(img.select("klh2526").eq(0))
        key = (img.select("cls").multiply(10000).add(new.multiply(1000)).add(img.select("times").multiply(100))
               .add(img.select("sub").eq(1).multiply(10)).add(plant))
        A = pd.DataFrame([dict(khg=code, cls=k // 10000, new_2526=k // 1000 % 10, times_burned=k // 100 % 10,
                               klh_burned=int(k // 100 % 10 > 0), reveg_sub=k // 10 % 10,
                               plantation={0: "none", 1: "oil palm", 2: "pulpwood"}[k % 10], ha=v) for k, v in groups(key).items()])
        A["condition"] = A.cls.map(E.S.CLASS)
        A.to_csv(P.OUT + code + "/full_area.csv", index=False)
        # new burns: flag x inside KLH 2025/2026 x KLH ever x reveg sub x plantation
        key2 = img.select("nb").multiply(1000).add(img.select("klh2526").multiply(100)).add(img.select("times").gt(0).multiply(10)).add(plant)
        N = pd.DataFrame([dict(khg=code, nb={1: "burn, fire record", 2: "sharp drop, no fire record"}[k // 1000],
                               in_klh_2025_2026=k // 100 % 10, in_klh_ever=k // 10 % 10,
                               plantation={0: "none", 1: "oil palm", 2: "pulpwood"}[k % 10], ha=v)
                          for k, v in groups(key2.updateMask(img.select("nb").gt(0))).items()])
        N.to_csv(P.OUT + code + "/full_newburn.csv", index=False)
        pd.set_option("display.width", 220)
        print("== condition, whole KHG (ha):")
        print(A.pivot_table(index="condition", columns="klh_burned", values="ha", aggfunc="sum").round(0).to_string())
        print("== new burns 2025-2026 (ha):")
        print(N.pivot_table(index=["nb", "plantation"], columns="in_klh_2025_2026", values="ha", aggfunc="sum").round(0).to_string())


if __name__ == "__main__":
    wait_dns()
    ee.Initialize(project="ee-danylaksono")
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["export", "status", "collect"])
    ap.add_argument("--codes", nargs="+", default=["16.02.01"])
    a = ap.parse_args()
    {"export": export, "collect": collect}.get(a.step, lambda c: status())(a.codes)
