"""Canopy-cover model trained on GEDI, for the revegetation method rule (< 25% full planting, 25-50% enrichment, > 50% natural
succession; Perdirjen PPKL P.4/2018, Permen LHK P.6/2019). See README "Canopy-cover model".

    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/canopy_model.py train-data   # EE batch: GEDI shots + features
    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/canopy_model.py fit          # local: CV, temporal test, report
    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/canopy_model.py predict      # EE batch: 2026 canopy + method
    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/canopy_model.py collect      # areas, EECU, map
    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/canopy_model.py status

Training target: GEDI L2B canopy cover (25 m footprints), Jan 2023 - Jul 2025, whole KHG (forest, plantation, regrowth, open land),
quality: L2B quality flag 1, not degraded, sensitivity >= 0.95, L2A quality flag 1. Shots in a 500 m cell that MODIS MCD64A1 maps
as burned in the shot's year are dropped (the dry-season imagery would show the fire, the shot maybe not).
GEDI 2025 shots over the pilot KHG are almost absent (the instrument was largely off), so training uses 2023-2024.
Features: the same function feats(year) for training (year of the shot) and prediction (2026): Sentinel-2 L2A June-October,
Cloud Score+ cs_cdf >= 0.6, band medians, NDVI/NBR/NDMI percentiles, NDVI spread and 30 m texture, Dynamic World mean
probabilities, Sentinel-1 VV/VH medians. Model: random forest CLASSIFIER of the three canopy classes (< 25%, 25-50%, > 50% GEDI
cover), 200 trees, min leaf 5, trained on a class-balanced subsample (equal shots per class, seed 42): a regression forest or an
unbalanced one pulls open land towards the forest majority (spatial CV 2026-12-09: agreement where GEDI < 60% was 0,47 for
regression, 0,63 for the balanced classifier). Same settings locally (spatial-block CV, 2023 -> 2024 temporal test) and in EE.
Prediction: 2026 dry season, inside the burned area of the revegetation sub-KHG (landcover.py assets). Each 10 m pixel gets a class;
each 1-ha cell (100 m) takes the most common class of its pixels. Pixels burned in 2026 are reported apart ("burned 2026: assess after the next dry season").
"""
import argparse
import json
import sys
import time

import ee
import numpy as np
import pandas as pd
import pyogrio

import pilot as P
import landcover as L

ASSET = "projects/ee-danylaksono/assets/reveg_pilot"
YEARS = [2023, 2024, 2025]
SEED = 42
N_PER_YEAR = 4000
FEATS = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B11", "B12", "ndvi_p25", "ndvi_p75", "nbr_p75", "ndmi_p75", "ndmi_p10",
         "ndvi_sd", "ndvi_tex", "ndvi_m50", "dw_trees", "dw_grass", "dw_shrub", "dw_crops", "dw_flooded", "dw_bare", "VV", "VH", "VHVV"]
METHOD = {1: "Full planting (<25% canopy)", 2: "Enrichment planting (25-50%)", 3: "Natural succession (>50%)",
          9: "Burned 2026: assess after next dry season"}
TASKS = P.OUT + "canopy_model_tasks.json"


def sid(code):
    return code.replace(".", "_").replace("-", "_")


def khg_geom(code):
    k = pyogrio.read_dataframe(P.GPKG, layer="khg_337", where=f"khg_code = '{code}'")
    g = k.to_crs(k.estimate_utm_crs()).geometry.buffer(0).simplify(200).to_crs(4326).iloc[0]
    from shapely.geometry import mapping
    return ee.Geometry(mapping(g))


def feats(year, geom):
    s, e = f"{year}-06-01", f"{year}-10-31"
    s2 = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(geom).filterDate(s, e)
          .linkCollection(ee.ImageCollection("GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED"), ["cs_cdf"]))

    def prep(i):
        i = i.updateMask(i.select("cs_cdf").gte(0.6))
        b = i.select(["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B11", "B12"]).divide(1e4)
        return b.addBands([i.normalizedDifference(["B8", "B4"]).rename("ndvi"), i.normalizedDifference(["B8", "B12"]).rename("nbr"),
                           i.normalizedDifference(["B8", "B11"]).rename("ndmi")])
    c = s2.map(prep)
    bands = c.select(["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B11", "B12"]).median()
    ndvi_p = c.select("ndvi").reduce(ee.Reducer.percentile([25, 75])).rename(["ndvi_p25", "ndvi_p75"])
    nbr_p = c.select("nbr").reduce(ee.Reducer.percentile([75])).rename("nbr_p75")
    ndmi_p = c.select("ndmi").reduce(ee.Reducer.percentile([10, 75])).rename(["ndmi_p10", "ndmi_p75"])
    sd = c.select("ndvi").reduce(ee.Reducer.stdDev()).rename("ndvi_sd")
    tex = ndvi_p.select("ndvi_p75").reduceNeighborhood(ee.Reducer.stdDev(), ee.Kernel.square(1)).rename("ndvi_tex")
    m50 = ndvi_p.select("ndvi_p75").focalMean(50, "circle", "meters").rename("ndvi_m50")
    dw = (ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1").filterBounds(geom).filterDate(s, e)
          .select(["trees", "grass", "shrub_and_scrub", "crops", "flooded_vegetation", "bare"]).mean()
          .rename(["dw_trees", "dw_grass", "dw_shrub", "dw_crops", "dw_flooded", "dw_bare"]))
    s1 = (ee.ImageCollection("COPERNICUS/S1_GRD").filterBounds(geom).filterDate(s, e)
          .filter(ee.Filter.eq("instrumentMode", "IW")).select(["VV", "VH"]).median())
    return ee.Image.cat([bands, ndvi_p, nbr_p, ndmi_p, sd, tex, m50, dw, s1, s1.select("VH").subtract(s1.select("VV")).rename("VHVV")]) \
        .select(FEATS).float()


def gedi_shots(year, geom):
    t0, t1 = f"{year}-01-01", (f"{year + 1}-01-01" if year < 2025 else "2025-08-01")
    b = ee.ImageCollection("LARSE/GEDI/GEDI02_B_002_MONTHLY").filterBounds(geom).filterDate(t0, t1)
    a = ee.ImageCollection("LARSE/GEDI/GEDI02_A_002_MONTHLY").filterBounds(geom).filterDate(t0, t1)
    j = ee.Join.inner().apply(b, a, ee.Filter.equals(leftField="system:index", rightField="system:index"))
    burned = (ee.ImageCollection("MODIS/061/MCD64A1").filterDate(t0, f"{year}-12-31").select("BurnDate").max().gt(0).unmask(0))

    def per(f):
        ib, ia = ee.Image(f.get("primary")), ee.Image(f.get("secondary"))
        q = (ib.select("l2b_quality_flag").eq(1).And(ib.select("degrade_flag").eq(0)).And(ib.select("sensitivity").gte(0.95))
             .And(ia.select("quality_flag").eq(1)).And(burned.Not()))
        g = ee.Image.cat([ib.select("cover"), ia.select("rh98")]).updateMask(q)
        return g.sample(region=geom, scale=25, geometries=True, dropNulls=True, tileScale=8)
    return ee.FeatureCollection(j.map(per)).flatten().randomColumn("r", SEED).sort("r").limit(N_PER_YEAR) \
        .map(lambda x: x.set("year", year))


def train_data(codes):
    tasks = {}
    for code in codes:
        geom = khg_geom(code)
        parts = []
        for y in YEARS:
            shots = gedi_shots(y, geom)
            parts.append(feats(y, geom).sampleRegions(collection=shots, properties=["cover", "rh98", "year"], scale=10,
                                                      geometries=True, tileScale=8))
        fc = ee.FeatureCollection(parts).flatten().map(lambda f: f.set("khg", code))
        aid = f"{ASSET}/train_{sid(code)}"
        try:
            ee.data.deleteAsset(aid)
        except ee.EEException:
            pass
        t = ee.batch.Export.table.toAsset(fc, description=f"train_{sid(code)}", assetId=aid)
        t.start()
        tasks[code] = dict(train=t.id)
        print(code, "train task", t.id, flush=True)
    save_tasks(tasks)


def save_tasks(new):
    try:
        old = json.load(open(TASKS))
    except FileNotFoundError:
        old = {}
    for k, v in new.items():
        old.setdefault(k, {}).update(v)
    json.dump(old, open(TASKS, "w"), indent=1)


def op(tid):
    return ee.data.getOperation(f"projects/ee-danylaksono/operations/{tid}")


def status():
    for code, t in json.load(open(TASKS)).items():
        for k, tid in t.items():
            md = op(tid).get("metadata", {})
            print(code, k, md.get("state"), round(md.get("batchEecuUsageSeconds", 0) / 3600, 2), "EECU-h")


def load_train(codes):
    dfs = []
    for code in codes:
        d = ee.data.computeFeatures({"expression": ee.FeatureCollection(f"{ASSET}/train_{sid(code)}"), "fileFormat": "PANDAS_DATAFRAME"})
        dfs.append(d)
    D = pd.concat(dfs, ignore_index=True)
    xy = D["geo"].apply(lambda g: g["coordinates"] if isinstance(g, dict) else [np.nan, np.nan])
    D["lon"], D["lat"] = [v[0] for v in xy], [v[1] for v in xy]
    D = D.dropna(subset=FEATS + ["cover"])
    D.drop(columns="geo").to_csv(P.OUT + "canopy_train.csv", index=False)
    return D


def three(v):
    return np.digitize(v, [0.25, 0.5])          # 0 <25%, 1 25-50%, 2 >50%


def fit(codes):
    from sklearn.model_selection import GroupKFold
    D = load_train(codes)
    X, y = D[FEATS].values, D.cover.values
    # spatial blocks of about 5 km, so neighbouring shots are not split between training and test
    D["block"] = (np.floor(D.lon / 0.045)).astype(int).astype(str) + "_" + (np.floor(D.lat / 0.045)).astype(int).astype(str)
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import balanced_accuracy_score
    c = three(y)
    rf = lambda: RandomForestClassifier(n_estimators=200, min_samples_leaf=5, max_features="sqrt", n_jobs=3, random_state=SEED)  # noqa: E731

    def bal(idx):                                   # equal number of shots per class, fixed seed
        r = np.random.default_rng(SEED)
        n = min(np.sum(c[idx] == k) for k in (0, 1, 2))
        return np.concatenate([r.choice(idx[c[idx] == k], n, replace=False) for k in (0, 1, 2)])
    pred = np.zeros(len(D), int)
    for tr, te in GroupKFold(5).split(X, y, D.block):
        t = bal(tr)
        pred[te] = rf().fit(X[t], c[t]).predict(X[te])
    D["cv_class"] = pred

    def scores(o, p):
        return dict(n=int(len(o)), agreement=round(float(np.mean(o == p)), 3), balanced_accuracy=round(float(balanced_accuracy_score(o, p)), 3),
                    recall={k: round(float(np.mean(p[o == k] == k)), 3) for k in (0, 1, 2) if np.any(o == k)})
    rep = {"spatial_cv_all": scores(c, pred)}
    for code in codes:
        m = (D.khg == code).values
        rep[f"spatial_cv_{code}"] = scores(c[m], pred[m])
    low = y < 0.6
    rep["spatial_cv_gedi_below_60pct"] = scores(c[low], pred[low])
    tr, te = np.where(D.year == 2023)[0], np.where(D.year == 2024)[0]
    t = bal(tr)
    rep["temporal_2023_to_2024"] = scores(c[te], rf().fit(X[t], c[t]).predict(X[te]))
    full = rf().fit(X[bal(np.arange(len(D)))], c[bal(np.arange(len(D)))])
    rep["importance"] = {k: round(float(v), 3) for k, v in sorted(zip(FEATS, full.feature_importances_), key=lambda t: -t[1])[:10]}
    rep["confusion_3class_cv"] = pd.crosstab(pd.Series(c, name="gedi"), pd.Series(pred, name="model")).to_dict()
    D.drop(columns=[c for c in ["geo"] if c in D]).to_csv(P.OUT + "canopy_train_cv.csv", index=False)
    json.dump(rep, open(P.OUT + "canopy_model_report.json", "w"), indent=1, default=str)
    print(json.dumps({k: v for k, v in rep.items() if k != "confusion_3class_cv"}, indent=1))
    print(pd.crosstab(pd.Series(c, name="gedi (0 <25, 1 25-50, 2 >50)"), pd.Series(pred, name="model"), margins=True))


def predict(codes):
    train = ee.FeatureCollection([ee.FeatureCollection(f"{ASSET}/train_{sid(c)}") for c in codes]).flatten() \
        .map(lambda f: f.set("cls", ee.Number(f.get("cover")).gte(0.25).add(ee.Number(f.get("cover")).gt(0.5))))
    n = ee.List([0, 1, 2]).map(lambda k: train.filter(ee.Filter.eq("cls", k)).size()).reduce(ee.Reducer.min())
    bal = ee.FeatureCollection([train.filter(ee.Filter.eq("cls", k)).randomColumn("b", SEED).sort("b").limit(n) for k in (0, 1, 2)]).flatten()
    rf = ee.Classifier.smileRandomForest(numberOfTrees=200, minLeafPopulation=5, seed=SEED).train(bal, "cls", FEATS)
    tasks = {}
    for code in codes:
        lc = ee.Image(L.aid(code))
        region = lc.geometry()
        px = feats(2026, region.bounds().buffer(200)).classify(rf).add(1).rename("px_method")      # 1 full, 2 enrichment, 3 natural
        px = px.updateMask(lc.select("lc").mask()).reproject(lc.projection())     # classify output has no default projection
        proj = lc.projection()
        cell = px.reduceResolution(ee.Reducer.mode(), maxPixels=1024).reproject(proj.atScale(100)).reproject(proj)
        method = cell.where(lc.select("last").eq(26), 9).updateMask(lc.select("lc").mask()).rename("method")
        out = ee.Image.cat([px, method, lc.select(["times", "last", "licence"])]).toByte()
        aid = f"{ASSET}/canopy_{sid(code)}"
        try:
            ee.data.deleteAsset(aid)
        except ee.EEException:
            pass
        t = ee.batch.Export.image.toAsset(out, description=f"canopy_{sid(code)}", assetId=aid, region=region.bounds(), scale=10,
                                          crs="EPSG:4326", maxPixels=1e10)
        t.start()
        tasks[code] = dict(predict=t.id)
        print(code, "predict task", t.id, flush=True)
    save_tasks(tasks)


def collect(codes):
    rows = []
    for code in codes:
        img = ee.Image(f"{ASSET}/canopy_{sid(code)}")
        key = img.select("method").multiply(100).add(img.select("times").multiply(10)).add(img.select("licence"))
        g = ee.Image.pixelArea().divide(1e4).addBands(key.rename("k")).reduceRegion(
            ee.Reducer.sum().group(1, "k"), img.geometry(), 10, maxPixels=1e10, tileScale=4).getInfo()["groups"]
        rows += [dict(khg=code, method=int(x["k"]) // 100, times_burned=int(x["k"]) // 10 % 10, in_licence=int(x["k"]) % 10,
                      ha=x["sum"]) for x in g]
    A = pd.DataFrame(rows)
    A["method_name"] = A.method.map(METHOD)
    A.to_csv(P.OUT + "canopy_model_area.csv", index=False)
    print(A.pivot_table(index="khg", columns="method_name", values="ha", aggfunc="sum").round(0).to_string())


if __name__ == "__main__":
    ee.Initialize(project="ee-danylaksono")
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["train-data", "fit", "predict", "collect", "status"])
    ap.add_argument("--codes", nargs="+", default=P.CODES)
    a = ap.parse_args()
    {"train-data": train_data, "fit": fit, "predict": predict, "collect": collect}.get(a.step, lambda c: status())(a.codes)
