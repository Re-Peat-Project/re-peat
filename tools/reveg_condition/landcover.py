"""Version 2 of the pixel pilot: current land cover only, measured the same way everywhere (user request 2026-12-09).

    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/landcover.py export [--codes ...]   # start EE batch tasks
    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/landcover.py collect [--codes ...]  # when tasks are done

Same scenes and features as pixel.py (Sentinel-2 dry-day scenes 2025-2026, Dynamic World), but no KLH 2022 farmland/plantation
override and no oil-palm map: every pixel is classed only from what the satellites see now. Regrowth and forest-like are merged
(they could not be told apart reliably at 10 m). Plantations therefore show as tree cover or open land depending on age;
licences are kept as a separate attribute, not a class.

Classes:
  1 Bare or burned ground   NBR < 0.15, or Dynamic World bare highest, or tree probability < 0.2 with NDVI < 0.45
  2 Open vegetation         fern, grass, shrub: the rest
  3 Tree cover              tree probability >= 0.3 (or trees highest) and NBR >= 0.7 x never-burned forest of the KHG
  4 Water                   Dynamic World water highest and NDVI < 0.3
The class image (with times burned, last burn year, licence) is exported as an Earth Engine asset by a batch task, which reports
its compute use (EECU) and has more memory than live requests. collect: areas, EECU, 30 m GeoTIFF and a two-panel map
(KLH burned area | land cover now) with a bar chart per burn count.
Outputs: _exports/reveg_condition_pilot/<code>/lc_area.csv, lc_30m.tif, lc_map.png, lc_eecu.json; lc_area_all.csv.
"""
import argparse
import io
import json
import sys
import zipfile

import ee
import numpy as np
import pandas as pd
import geopandas as gpd
import requests

import pilot as P
import pixel as X

ASSET = "projects/ee-danylaksono/assets/reveg_pilot"
NAMES = {1: "Bare or burned ground", 2: "Open vegetation (fern, grass, shrub)", 3: "Tree cover", 4: "Water"}
COLS = {1: "#8c510a", 2: "#f4c542", 3: "#1a7a32", 4: "#2c7bb6"}
BURN = {1: ("#fdd49e", "Burned once"), 2: ("#fc8d59", "Burned twice"), 3: ("#b30000", "Burned 3 times or more")}


def aid(code):
    return f"{ASSET}/lc_{code.replace('.', '_').replace('-', '_')}"


def image(code):
    burned, farm, lic, _ = X.local_vectors(code)
    pts = gpd.read_file(P.OUT + code + "/points.gpkg")
    _, feat, region, _, refd = X.build(code, burned, farm, lic, pts[pts.stratum == "forest_ref"])
    dwc = ["water", "trees", "grass", "flooded_vegetation", "crops", "shrub_and_scrub", "built", "bare"]
    top = feat.select(dwc).toArray().arrayArgmax().arrayGet([0])
    is_top = lambda n: top.eq(dwc.index(n))  # noqa: E731
    tr, nbr, ndvi = feat.select("trees"), feat.select("nbr"), feat.select("ndvi")
    c = ee.Image.constant(2)
    c = c.where(tr.gte(0.3).Or(is_top("trees")).And(nbr.gte(0.7 * refd["nbr_ref"])), 3)
    c = c.where(nbr.lt(0.15).Or(is_top("bare")).Or(tr.lt(0.2).And(ndvi.lt(0.45))), 1)
    c = c.where(is_top("water").And(ndvi.lt(0.3)), 4)
    out = ee.Image.cat([c.rename("lc"), feat.select("times"), feat.select("last").subtract(2000), feat.select("licence")]) \
        .updateMask(feat.select("times").mask()).toByte()
    return out, region, burned, refd


def export(codes):
    try:
        ee.data.createAsset({"type": "FOLDER"}, ASSET)
    except ee.EEException:
        pass
    ids = {}
    for code in codes:
        img, region, _, refd = image(code)
        try:
            ee.data.deleteAsset(aid(code))
        except ee.EEException:
            pass
        t = ee.batch.Export.image.toAsset(img, description=f"lc_{code}"[:100], assetId=aid(code), region=region.bounds(),
                                          scale=10, crs="EPSG:4326", maxPixels=1e10)
        t.start()
        ids[code] = dict(task=t.id, refd={k: (v.getInfo() if hasattr(v, "getInfo") else v) for k, v in refd.items()})
        print(code, "task", t.id, flush=True)
    json.dump(ids, open(P.OUT + "lc_tasks.json", "w"), indent=1)


def figure(code, tif, burned, A):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch
    from rasterio.io import MemoryFile
    with MemoryFile(tif) as m, m.open() as s:
        lc, tm = s.read(1).astype(float), s.read(2).astype(float)
        b = s.bounds
    lc[lc == 0] = np.nan
    tm[tm == 0] = np.nan
    ext = (b.left, b.right, b.bottom, b.top)
    name = json.load(open(f"{P.WS}_exports/atlas_337KHG/build/khg/{code}/facts.json", encoding="utf-8"))["name"]
    base = None
    try:
        import contextily as cx
        from pyproj import Transformer
        img, e2 = cx.bounds2img(b.left, b.bottom, b.right, b.top, ll=True, n_connections=1,
                                source="https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}")
        t = Transformer.from_crs(3857, 4326, always_xy=True)
        x0, y0 = t.transform(e2[0], e2[2]); x1, y1 = t.transform(e2[1], e2[3])
        base = (img, (x0, x1, y0, y1))
    except Exception as ex:  # noqa: BLE001
        print("basemap failed:", ex)
    fig = plt.figure(figsize=(15, 10.5), dpi=140)
    gs = fig.add_gridspec(2, 2, height_ratios=[3.2, 1], hspace=.28, wspace=.04)
    panels = [(tm, BURN, "1. KLH burned-area layer: how many times each place burned, 2015-2026"),
              (lc, {k: (COLS[k], NAMES[k]) for k in NAMES}, "2. The same places now: land cover in the 2025-2026 dry seasons")]
    for j, (arr, leg, title) in enumerate(panels):
        ax = fig.add_subplot(gs[0, j])
        if base:
            ax.imshow(base[0], extent=base[1], zorder=0)
        ks = sorted(leg)
        ax.imshow(arr, extent=ext, cmap=ListedColormap([leg[k][0] for k in ks]), vmin=ks[0] - .5, vmax=ks[-1] + .5,
                  interpolation="nearest", zorder=1)
        ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3]); ax.set_xticks([]); ax.set_yticks([])
        col = "times_burned" if j == 0 else "lc"
        h = [Patch(color=leg[k][0], label=f"{leg[k][1]}: {A[A[col] == k].ha.sum():,.0f} ha".replace(",", ".")) for k in ks]
        ax.legend(handles=h, loc="upper left", bbox_to_anchor=(0, -0.01), ncol=2, fontsize=8.5, frameon=False)   # below the map
        ax.set_title(title, fontsize=10.5, loc="left")
    ax = fig.add_subplot(gs[1, :])
    T = A.pivot_table(index="times_burned", columns="lc", values="ha", aggfunc="sum").reindex(columns=list(NAMES)).fillna(0)
    left = np.zeros(len(T))
    for k in NAMES:
        v = T[k].values
        ax.barh([BURN[i][1] for i in T.index], v, left=left, color=COLS[k], label=NAMES[k])
        for y, (l, w) in enumerate(zip(left, v)):
            if w > T.values.sum() * .045:                    # label only bars wide enough to hold it
                ax.text(l + w / 2, y, f"{w:,.0f} ha\n{w / T.values.sum(1)[y]:.0%}".replace(",", "."), ha="center", va="center",
                        fontsize=7.5, color="white" if k in (1, 3, 4) else "black")
        left += v
    ax.invert_yaxis(); ax.set_xlabel("hectares"); ax.spines[["top", "right"]].set_visible(False)
    ax.set_title("3. Reading 1 and 2 together: what each burn group looks like now", fontsize=10.5, loc="left")
    fig.suptitle(f"{name} ({code}): burned peat inside the revegetation sub-KHG, then and now", x=.125, ha="left", fontsize=13)
    fig.text(.9, .015, "Sources: KLH burned area 2015-2026; Sentinel-2 dry-day scenes Jun-Oct 2025-2026; Dynamic World. "
             "Pilot, provisional. Imagery © Google", ha="right", fontsize=7.5, color="#555")
    out = P.OUT + code + "/lc_map.png"
    fig.savefig(out, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return out


def collect(codes):
    tasks = json.load(open(P.OUT + "lc_tasks.json"))
    allA = []
    for code in codes:
        op = ee.data.getOperation(f"projects/ee-danylaksono/operations/{tasks[code]['task']}")
        md = op.get("metadata", {})
        if md.get("state") != "SUCCEEDED":
            print(code, md.get("state"), op.get("error")); continue
        eecu = md.get("batchEecuUsageSeconds")
        img = ee.Image(aid(code))
        key = img.select("lc").multiply(100).add(img.select("times").multiply(10)).add(img.select("licence"))
        g = ee.Image.pixelArea().divide(1e4).addBands(key).reduceRegion(ee.Reducer.sum().group(1, "k"), img.geometry(), 10,
                                                                         maxPixels=1e10, tileScale=4).getInfo()["groups"]
        A = pd.DataFrame([dict(khg=code, lc=int(x["k"]) // 100, times_burned=int(x["k"]) // 10 % 10, in_licence=int(x["k"]) % 10,
                               ha=x["sum"]) for x in g])
        A["land_cover"] = A.lc.map(NAMES)
        A.to_csv(P.OUT + code + "/lc_area.csv", index=False)
        url = img.select(["lc", "times"]).getDownloadURL({"region": img.geometry().bounds(), "scale": 30, "format": "GEO_TIFF"})
        tif = requests.get(url, timeout=600).content
        if tif[:2] == b"PK":
            z = zipfile.ZipFile(io.BytesIO(tif)); tif = z.read([n for n in z.namelist() if n.endswith(".tif")][0])
        open(P.OUT + code + "/lc_30m.tif", "wb").write(tif)
        burned, *_ = X.local_vectors(code)
        json.dump(dict(eecu_seconds=eecu, eecu_hours=(eecu or 0) / 3600, burned_ha=A.ha.sum()), open(P.OUT + code + "/lc_eecu.json", "w"))
        print(code, f"EECU-h {(eecu or 0) / 3600:.2f}", figure(code, tif, burned, A), flush=True)
        allA.append(A)
    if allA:
        A = pd.concat(allA)
        A.to_csv(P.OUT + "lc_area_all.csv", index=False)
        print(A.pivot_table(index="khg", columns="land_cover", values="ha", aggfunc="sum").round(0).to_string())


if __name__ == "__main__":
    ee.Initialize(project="ee-danylaksono")
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["export", "collect"])
    ap.add_argument("--codes", nargs="+", default=P.CODES)
    a = ap.parse_args()
    (export if a.step == "export" else collect)(a.codes)
