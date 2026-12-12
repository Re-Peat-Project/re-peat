"""Earth Engine port of s2_condition.py: same data types, same features, same class rules (user decision 2026-12-09: use GEE
after all, because reading Sentinel from this laptop takes 30+ hours nationally). No GEDI, no Dynamic World.

    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/ee_condition.py export [--codes ...]
    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/ee_condition.py status
    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/ee_condition.py collect [--codes ...]

Equivalence with the open-data script (s2_condition.py, kept as the reference implementation outside Earth Engine):
  Sentinel-2 L2A: COPERNICUS/S2_SR_HARMONIZED (offset already removed) = Earth Search sentinel-2-c1-l2a x 0.0001 - 0.1;
    clear = SCL 4, 5, 6 in both; scenes with < 90% cloud; same seasons, percentiles and indices; 20 m.
  Sentinel-1: COPERNICUS/S1_GRD (sigma0, dB, IW, VV+VH) instead of Planetary Computer RTC gamma0. On flat peat the two differ by a
    near-constant offset; the rules use differences from the KHG's own forest reference, so the offset cancels. All 2026 dry-season
    scenes (no 12-scene cap: the cap only existed to save download time).
  Reference: never-burned forest = the pilot's forest_ref points (pilot.py) instead of PPEG forest polygons, median of the features.
  Burned area, burn count, last burn year and licence: the landcover.py assets (projects/ee-danylaksono/assets/reveg_pilot/lc_<code>).
Class rules: exactly as s2_condition.py (water, bare, forest-like, young or patchy trees, open vegetation, not assessed).
Outputs: asset cond_<code> (band cls), _exports/reveg_condition_pilot/ee_condition_area.csv, ee_reference.json, <code>/ee_condition.png.
"""
import argparse
import json

import ee
import geopandas as gpd
import pandas as pd

import pilot as P
import landcover as L
import s2_condition as S

ASSET = "projects/ee-danylaksono/assets/reveg_pilot"
TASKS = P.OUT + "ee_condition_tasks.json"
FEATS = ["ndvi75", "nbr75", "ndmi75", "ndmi10", "ndvisd", "ndwi75", "n26", "vh", "vv"]


def sid(code):
    return code.replace(".", "_").replace("-", "_")


def features(region):
    def s2(season):
        c = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(region).filterDate(*season.split("/"))
             .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 90)))

        def prep(i):
            clear = i.select("SCL").eq(4).Or(i.select("SCL").eq(5)).Or(i.select("SCL").eq(6))
            r = i.select(["B3", "B4", "B8", "B11", "B12"]).multiply(1e-4).updateMask(clear)
            return ee.Image.cat([r.normalizedDifference(["B8", "B4"]).rename("ndvi"), r.normalizedDifference(["B8", "B12"]).rename("nbr"),
                                 r.normalizedDifference(["B8", "B11"]).rename("ndmi"), r.normalizedDifference(["B3", "B8"]).rename("ndwi")])
        return c.map(prep)
    a25, a26 = s2(S.SEASONS[2025]), s2(S.SEASONS[2026])
    both = a25.merge(a26)
    p = lambda col, b, q: col.select(b).reduce(ee.Reducer.percentile([q])).rename(f"{b}{q}")  # noqa: E731
    s1 = (ee.ImageCollection("COPERNICUS/S1_GRD").filterBounds(region).filterDate(*S.SEASONS[2026].split("/"))
          .filter(ee.Filter.eq("instrumentMode", "IW"))
          .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH"))
          .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV")))
    # median in linear power, then dB, as in s2_condition.py
    lin = s1.select(["VH", "VV"]).map(lambda i: ee.Image(10).pow(i.divide(10)))
    s1m = lin.median().log10().multiply(10).rename(["vh", "vv"])
    return ee.Image.cat([p(a26, "ndvi", 75), p(a26, "nbr", 75), p(a26, "ndmi", 75), p(both, "ndmi", 10).rename("ndmi10"),
                         both.select("ndvi").reduce(ee.Reducer.stdDev()).rename("ndvisd"), p(a26, "ndwi", 75),
                         a26.select("ndvi").count().rename("n26"), s1m]).select(FEATS)


def classify(f, ref, lc):
    g = f.select
    c = ee.Image(5)
    c = c.where(g("nbr75").gte(0.7 * ref["nbr75"]).And(g("vh").gte(ref["vh"] - 3)), 2)
    c = c.where(g("nbr75").gte(0.9 * ref["nbr75"]).And(g("vh").gte(ref["vh"] - 1.5)).And(g("ndmi10").gte(ref["ndmi10"] - 0.05)), 3)
    c = c.where(g("nbr75").lt(0.15).Or(g("ndvi75").lt(0.45)), 1)
    c = c.where(g("ndwi75").gt(0).And(g("ndvi75").lt(0.3)), 4)
    c = c.where(g("n26").lt(1).Or(g("nbr75").mask().Not()).Or(lc.select("last").eq(26)), 9)
    return c.updateMask(lc.select("lc").mask()).rename("cls").toByte()


def save(new):
    try:
        old = json.load(open(TASKS))
    except FileNotFoundError:
        old = {}
    old.update(new)
    json.dump(old, open(TASKS, "w"), indent=1)


def export(codes):
    tasks, refs = {}, {}
    for code in codes:
        lc = ee.Image(L.aid(code))
        pts = gpd.read_file(P.OUT + code + "/points.gpkg")
        rp = pts[pts.stratum == "forest_ref"]
        rfc = ee.FeatureCollection([ee.Feature(ee.Geometry.Point([q.x, q.y])) for q in rp.geometry])
        region = lc.geometry().bounds().union(rfc.geometry().bounds(), 1).bounds()
        f = features(region)
        vals = f.reduceRegions(rfc, ee.Reducer.first(), 20, tileScale=4) \
            .reduceColumns(ee.Reducer.median().repeat(len(FEATS)), FEATS).getInfo()["median"]
        ref = dict(zip(FEATS, vals))
        refs[code] = ref
        cls = classify(f, ref, lc)
        out = ee.Image.cat([cls, lc.select(["times", "last", "licence"])]).toByte()
        aid = f"{ASSET}/cond_{sid(code)}"
        try:
            ee.data.deleteAsset(aid)
        except ee.EEException:
            pass
        t = ee.batch.Export.image.toAsset(out, description=f"cond_{sid(code)}", assetId=aid, region=lc.geometry().bounds(),
                                          scale=20, crs="EPSG:4326", maxPixels=1e10)
        t.start()
        tasks[code] = t.id
        print(code, "task", t.id, "| reference", {k: round(v, 3) for k, v in ref.items() if v is not None}, flush=True)
    save(tasks)
    json.dump(refs, open(P.OUT + "ee_reference.json", "w"), indent=1)


def status():
    for code, tid in json.load(open(TASKS)).items():
        md = ee.data.getOperation(f"projects/ee-danylaksono/operations/{tid}").get("metadata", {})
        print(code, md.get("state"), round(md.get("batchEecuUsageSeconds", 0) / 3600, 2), "EECU-h")


def collect(codes):
    rows = []
    for code in codes:
        img = ee.Image(f"{ASSET}/cond_{sid(code)}")
        key = img.select("cls").multiply(100).add(img.select("times").multiply(10)).add(img.select("licence"))
        g = ee.Image.pixelArea().divide(1e4).addBands(key.rename("k")).reduceRegion(
            ee.Reducer.sum().group(1, "k"), img.geometry(), 20, maxPixels=1e10, tileScale=4).getInfo()["groups"]
        for x in g:
            k = int(x["k"])
            rows.append(dict(khg=code, condition=S.CLASS[k // 100], method=S.METHOD[k // 100], times_burned=k // 10 % 10,
                             in_licence=k % 10, ha=x["sum"]))
    A = pd.DataFrame(rows)
    A.to_csv(P.OUT + "ee_condition_area.csv", index=False)
    print(A.pivot_table(index="khg", columns="condition", values="ha", aggfunc="sum").round(0).to_string())
    T = A.pivot_table(index="khg", columns="method", values="ha", aggfunc="sum").fillna(0)
    print((T.div(T.sum(1), axis=0) * 100).round(1).to_string())


COLS = {1: ("#8c510a", "Bare (full planting)"), 5: ("#f4c542", "Open fern, grass, shrub (full planting)"),
        2: ("#7fbf3f", "Young or patchy trees (enrichment)"), 3: ("#1a7a32", "Forest-like (natural regeneration)"),
        4: ("#2c7bb6", "Water"), 9: ("#9e9e9e", "Not assessed (no clear 2026 view, burned 2026)")}
ORDER = [1, 5, 2, 3, 4, 9]


def maps(codes):
    import io
    import zipfile
    import numpy as np
    import requests
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch
    from rasterio.io import MemoryFile
    A = pd.read_csv(P.OUT + "ee_condition_area.csv")
    inv = {v: k for k, v in S.CLASS.items()}
    A["cls"] = A.condition.map(inv)
    for code in codes:
        img = ee.Image(f"{ASSET}/cond_{sid(code)}")
        url = img.select(["cls", "times"]).getDownloadURL({"region": img.geometry().bounds(), "scale": 30, "format": "GEO_TIFF"})
        tif = requests.get(url, timeout=600).content
        if tif[:2] == b"PK":
            z = zipfile.ZipFile(io.BytesIO(tif)); tif = z.read([n for n in z.namelist() if n.endswith(".tif")][0])
        with MemoryFile(tif) as m, m.open() as s:
            c, tm, b = s.read(1).astype(float), s.read(2).astype(float), s.bounds
        c[c == 0] = np.nan
        tm[tm == 0] = np.nan
        ext = (b.left, b.right, b.bottom, b.top)
        base = None
        try:
            import contextily as cx
            from pyproj import Transformer
            im, e2 = cx.bounds2img(b.left, b.bottom, b.right, b.top, ll=True, n_connections=1,
                                   source="https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}")
            t = Transformer.from_crs(3857, 4326, always_xy=True)
            x0, y0 = t.transform(e2[0], e2[2]); x1, y1 = t.transform(e2[1], e2[3])
            base = (im, (x0, x1, y0, y1))
        except Exception as ex:  # noqa: BLE001
            print("basemap failed:", ex)
        name = json.load(open(f"{P.WS}_exports/atlas_337KHG/build/khg/{code}/facts.json", encoding="utf-8"))["name"]
        a = A[A.khg == code]
        fig = plt.figure(figsize=(15, 10.5), dpi=140)
        gs = fig.add_gridspec(2, 2, height_ratios=[3.2, 1], hspace=.3, wspace=.04)
        burn = {1: ("#fdd49e", "Burned once"), 2: ("#fc8d59", "Burned twice"), 3: ("#b30000", "Burned 3 times or more")}
        # remap class codes to 1..6 in ORDER for a contiguous colour map
        cm = np.full(c.shape, np.nan)
        for i, k in enumerate(ORDER, 1):
            cm[c == k] = i
        panels = [(tm, [burn[k] for k in (1, 2, 3)], [a[a.times_burned == k].ha.sum() for k in (1, 2, 3)],
                   "1. KLH burned-area layer: how many times each place burned, 2015-2026"),
                  (cm, [COLS[k] for k in ORDER], [a[a.cls == k].ha.sum() for k in ORDER],
                   "2. The same places now (2025-2026 dry seasons) and the planting method")]
        for j, (arr, leg, ha, title) in enumerate(panels):
            ax = fig.add_subplot(gs[0, j])
            if base:
                ax.imshow(base[0], extent=base[1], zorder=0)
            ax.imshow(arr, extent=ext, cmap=ListedColormap([l[0] for l in leg]), vmin=.5, vmax=len(leg) + .5, interpolation="nearest", zorder=1)
            ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3]); ax.set_xticks([]); ax.set_yticks([])
            h = [Patch(color=l[0], label=f"{l[1]}: {v:,.0f} ha".replace(",", ".")) for l, v in zip(leg, ha) if v > 0]
            ax.legend(handles=h, loc="upper left", bbox_to_anchor=(0, -0.01), ncol=2, fontsize=8.5, frameon=False)
            ax.set_title(title, fontsize=10.5, loc="left")
        ax = fig.add_subplot(gs[1, :])
        T = a.pivot_table(index="times_burned", columns="cls", values="ha", aggfunc="sum").reindex(columns=ORDER).fillna(0)
        left = np.zeros(len(T))
        tot = T.values.sum()
        for k in ORDER:
            v = T[k].values
            ax.barh([burn[i][1] for i in T.index], v, left=left, color=COLS[k][0])
            for yy, (l, w) in enumerate(zip(left, v)):
                if w > tot * .045:
                    ax.text(l + w / 2, yy, f"{w:,.0f} ha\n{w / T.values.sum(1)[yy]:.0%}".replace(",", "."), ha="center", va="center",
                            fontsize=7.5, color="white" if k in (1, 3, 4, 9) else "black")
            left += v
        ax.invert_yaxis(); ax.set_xlabel("hectares"); ax.spines[["top", "right"]].set_visible(False)
        ax.set_title("3. Reading 1 and 2 together: what each burn group looks like now", fontsize=10.5, loc="left")
        fig.suptitle(f"{name} ({code}): burned peat inside the revegetation sub-KHG, then and now", x=.125, ha="left", fontsize=13)
        fig.text(.9, .015, "Sources: KLH burned area 2015-2026; Sentinel-2 L2A and Sentinel-1 (Copernicus), dry seasons Jun-Oct "
                 "2025-2026. Method classes per Perdirjen PPKL P.4/2018. Pilot, provisional. Imagery © Google", ha="right", fontsize=7.5, color="#555")
        out = P.OUT + code + "/condition_map_s2.png"
        fig.savefig(out, bbox_inches="tight", facecolor="white")
        plt.close(fig)
        print(out, flush=True)


def maps_overlay(codes):
    """One map per KHG: condition/method as colour, KLH burn count as hatching on top, so both read at the same place."""
    import io
    import zipfile
    import numpy as np
    import requests
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch
    from rasterio.io import MemoryFile
    import pixel as X
    plt.rcParams["hatch.linewidth"] = 0.6
    A = pd.read_csv(P.OUT + "ee_condition_area.csv")
    A["cls"] = A.condition.map({v: k for k, v in S.CLASS.items()})
    HATCH = {1: ("///", "Burned once"), 2: ("xxx", "Burned twice"), 3: ("++++", "Burned 3 times or more")}
    for code in codes:
        img = ee.Image(f"{ASSET}/cond_{sid(code)}")
        url = img.select(["cls"]).getDownloadURL({"region": img.geometry().bounds(), "scale": 30, "format": "GEO_TIFF"})
        tif = requests.get(url, timeout=600).content
        if tif[:2] == b"PK":
            z = zipfile.ZipFile(io.BytesIO(tif)); tif = z.read([n for n in z.namelist() if n.endswith(".tif")][0])
        with MemoryFile(tif) as m, m.open() as s:
            c, b = s.read(1).astype(float), s.bounds
        cm = np.full(c.shape, np.nan)
        for i, k in enumerate(ORDER, 1):
            cm[c == k] = i
        ext = (b.left, b.right, b.bottom, b.top)
        burned, *_ = X.local_vectors(code)
        name = json.load(open(f"{P.WS}_exports/atlas_337KHG/build/khg/{code}/facts.json", encoding="utf-8"))["name"]
        a = A[A.khg == code]
        w, h = b.right - b.left, b.top - b.bottom
        mh = 10 * min(1.4, max(.6, h / w))
        fig = plt.figure(figsize=(12, mh + 4.6), dpi=150)
        gs = fig.add_gridspec(3, 1, height_ratios=[mh, 1.5, 2.4], hspace=.08)
        ax = fig.add_subplot(gs[0])
        try:
            import contextily as cx
            from pyproj import Transformer
            im, e2 = cx.bounds2img(b.left, b.bottom, b.right, b.top, ll=True, n_connections=1,
                                   source="https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}")
            t = Transformer.from_crs(3857, 4326, always_xy=True)
            x0, y0 = t.transform(e2[0], e2[2]); x1, y1 = t.transform(e2[1], e2[3])
            ax.imshow(im, extent=(x0, x1, y0, y1), zorder=0, alpha=.85)
        except Exception as ex:  # noqa: BLE001
            print("basemap failed:", ex)
        ax.imshow(cm, extent=ext, cmap=ListedColormap([COLS[k][0] for k in ORDER]), vmin=.5, vmax=len(ORDER) + .5,
                  interpolation="nearest", zorder=1)
        for t_, (hp, _) in HATCH.items():
            sub = burned[burned.times == t_]
            if len(sub):
                sub.plot(ax=ax, facecolor="none", edgecolor="#222222", hatch=hp, linewidth=0, zorder=2, alpha=.75)
        burned.dissolve().boundary.plot(ax=ax, color="#222222", linewidth=.5, zorder=3)
        ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3]); ax.set_xticks([]); ax.set_yticks([])
        ax.set_xlabel(""); ax.set_ylabel("")
        lx = fig.add_subplot(gs[1]); lx.axis("off")          # legends get their own row, clear of the map and the bars
        h1 = [Patch(color=COLS[k][0], label=f"{COLS[k][1]}: {a[a.cls == k].ha.sum():,.0f} ha".replace(",", "."))
              for k in ORDER if a[a.cls == k].ha.sum() > 0]
        h2 = [Patch(facecolor="white", edgecolor="#222222", hatch=hp, label=f"{lab}: {a[a.times_burned == t_].ha.sum():,.0f} ha".replace(",", "."))
              for t_, (hp, lab) in HATCH.items() if a[a.times_burned == t_].ha.sum() > 0]
        l1 = lx.legend(handles=h1, title="Colour: condition now (2025-2026) and planting method", title_fontsize=9, fontsize=8.5,
                       loc="upper left", bbox_to_anchor=(0, 1), frameon=False, alignment="left")
        lx.add_artist(l1)
        lx.legend(handles=h2, title="Hatching: KLH burned-area layer 2015-2026", title_fontsize=9, fontsize=8.5,
                  loc="upper right", bbox_to_anchor=(1, 1), frameon=False, alignment="left", handleheight=1.6, handlelength=2.6)
        bx = fig.add_subplot(gs[2])
        T = a.pivot_table(index="times_burned", columns="cls", values="ha", aggfunc="sum").reindex(columns=ORDER).fillna(0)
        left = np.zeros(len(T))
        tot = T.values.sum()
        for k in ORDER:
            v = T[k].values
            bx.barh([HATCH[i][1] for i in T.index], v, left=left, color=COLS[k][0])
            for yy, (l, wd) in enumerate(zip(left, v)):
                if wd > tot * .045:
                    bx.text(l + wd / 2, yy, f"{wd:,.0f} ha\n{wd / T.values.sum(1)[yy]:.0%}".replace(",", "."), ha="center",
                            va="center", fontsize=7.5, color="white" if k in (1, 3, 4, 9) else "black")
            left += v
        bx.invert_yaxis(); bx.set_xlabel("hectares"); bx.spines[["top", "right"]].set_visible(False)
        bx.set_title("Each burn group by its condition now", fontsize=10, loc="left")
        ax.set_title(f"{name} ({code}): burned peat in the revegetation sub-KHG, condition now under the burn history",
                     fontsize=12, loc="left")
        fig.text(.9, .005, "Sources: KLH burned area 2015-2026; Sentinel-2 L2A and Sentinel-1 (Copernicus), dry seasons Jun-Oct "
                 "2025-2026. Method classes per Perdirjen PPKL P.4/2018. Pilot, provisional. Imagery © Google", ha="right",
                 fontsize=7.5, color="#555")
        out = P.OUT + code + "/condition_overlay.png"
        fig.savefig(out, bbox_inches="tight", facecolor="white")
        plt.close(fig)
        print(out, flush=True)


MB_ASSET = "projects/mapbiomas-public/assets/indonesia/lulc/collection5/mapbiomas_indonesia_collection5_coverage_v1"
# report classes: planting method outside plantations; plantations (MapBiomas 2025) in MapBiomas colours
RCLS = {1: ("#d6604d", "Bare: full planting"), 5: ("#f4c542", "Open fern, grass, shrub: full planting"),
        2: ("#9ccf5a", "Young or patchy trees: enrichment planting"), 3: ("#1a7a32", "Forest-like: natural regeneration"),
        35: ("#9065d0", "Oil palm (MapBiomas 2025)"), 80: ("#7a5900", "Pulpwood / acacia (MapBiomas 2025)"),
        4: ("#2c7bb6", "Water"), 9: ("#bdbdbd", "Not assessed (no clear 2026 view, burned 2026)")}
RORDER = [1, 5, 2, 3, 35, 80, 4, 9]


def report_image(code):
    cond = ee.Image(f"{ASSET}/cond_{sid(code)}")
    mb = ee.Image(MB_ASSET).select("classification_2025")
    c = cond.select("cls")
    r = c.where(mb.eq(35), 35).where(mb.eq(80).Or(mb.eq(9)), 80)      # plantations override the method classes
    return ee.Image.cat([r.rename("rc"), cond.select(["times", "licence"])]).updateMask(c.mask()), cond.geometry()


def report_map(codes):
    """Report/atlas map: one map per KHG. Colour = planting method (outside plantations) or plantation type; hatching = KLH burn
    count; dashed line = licences. Plus the burn-group bar chart and the area table (report_area.csv)."""
    import io
    import zipfile
    import numpy as np
    import requests
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch
    from matplotlib.lines import Line2D
    from rasterio.io import MemoryFile
    import geopandas as gpd
    import pixel as X
    plt.rcParams.update({"hatch.linewidth": 0.5, "font.family": "DejaVu Sans"})
    HATCH = {1: ("////", "Burned once"), 2: ("xxxx", "Burned twice"), 3: ("++++++", "Burned 3 times or more")}
    rows = []
    for code in codes:
        img, region = report_image(code)
        key = img.select("rc").multiply(100).add(img.select("times").multiply(10)).add(img.select("licence"))
        g = ee.Image.pixelArea().divide(1e4).addBands(key.rename("k")).reduceRegion(
            ee.Reducer.sum().group(1, "k"), region, 20, maxPixels=1e10, tileScale=4).getInfo()["groups"]
        A = pd.DataFrame([dict(khg=code, rc=int(x["k"]) // 100, times_burned=int(x["k"]) // 10 % 10, in_licence=int(x["k"]) % 10,
                               ha=x["sum"]) for x in g])
        A["class"] = A.rc.map(lambda k: RCLS[k][1])
        rows.append(A)
        url = img.select(["rc"]).getDownloadURL({"region": region.bounds(), "scale": 30, "format": "GEO_TIFF"})
        tif = requests.get(url, timeout=600).content
        if tif[:2] == b"PK":
            z = zipfile.ZipFile(io.BytesIO(tif)); tif = z.read([n for n in z.namelist() if n.endswith(".tif")][0])
        with MemoryFile(tif) as m, m.open() as s:
            c, b = s.read(1).astype(float), s.bounds
        cm = np.full(c.shape, np.nan)
        for i, k in enumerate(RORDER, 1):
            cm[c == k] = i
        ext = (b.left, b.right, b.bottom, b.top)
        burned, _, lic, _ = X.local_vectors(code)
        name = json.load(open(f"{P.WS}_exports/atlas_337KHG/build/khg/{code}/facts.json", encoding="utf-8"))["name"]
        w, h = b.right - b.left, b.top - b.bottom
        mh = min(12.5, max(3.2, 10.6 * h / w))                       # map axes keep equal aspect: size the row to the extent
        fig = plt.figure(figsize=(11.7, mh + 5.4), dpi=160)        # A4 landscape width
        gs = fig.add_gridspec(3, 2, height_ratios=[mh, 2.1, 2.3], width_ratios=[1, 1], hspace=.1, wspace=.05)
        ax = fig.add_subplot(gs[0, :])
        try:
            import contextily as cx
            from pyproj import Transformer
            im, e2 = cx.bounds2img(b.left, b.bottom, b.right, b.top, ll=True, n_connections=1,
                                   source="https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}")
            t = Transformer.from_crs(3857, 4326, always_xy=True)
            x0, y0 = t.transform(e2[0], e2[2]); x1, y1 = t.transform(e2[1], e2[3])
            ax.imshow(im, extent=(x0, x1, y0, y1), zorder=0)
            ax.imshow(np.ones((2, 2, 3)), extent=(x0, x1, y0, y1), alpha=.35, zorder=0.5)   # soften the basemap
        except Exception as ex:  # noqa: BLE001
            print("basemap failed:", ex)
        ax.imshow(cm, extent=ext, cmap=ListedColormap([RCLS[k][0] for k in RORDER]), vmin=.5, vmax=len(RORDER) + .5,
                  interpolation="nearest", zorder=1)
        for t_, (hp, _) in HATCH.items():
            sub = burned[burned.times == t_]
            if len(sub):
                sub.plot(ax=ax, facecolor="none", edgecolor="#1b1b1b", hatch=hp, linewidth=0, zorder=2, alpha=.55)
        burned.dissolve().boundary.plot(ax=ax, color="#1b1b1b", linewidth=.45, zorder=3)
        if lic is not None and not lic.is_empty:
            lb = gpd.GeoSeries([lic], crs=4326).boundary
            lb.plot(ax=ax, color="white", linewidth=2.6, zorder=4)                       # halo so the line shows on any fill
            lb.plot(ax=ax, color="#c51b7d", linewidth=1.3, linestyle=(0, (5, 2.5)), zorder=4.1)
        ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3]); ax.set_xticks([]); ax.set_yticks([])
        ax.set_xlabel(""); ax.set_ylabel("")
        # scale bar (km) at the bottom left
        import math
        kmdeg = 111.32 * math.cos(math.radians((b.top + b.bottom) / 2))
        L_ = [v for v in (1, 2, 5, 10, 20) if v / kmdeg < w * .25][-1]
        sx, sy = b.left + w * .03, b.bottom + h * .04
        ax.plot([sx, sx + L_ / kmdeg], [sy, sy], color="black", lw=3, solid_capstyle="butt", zorder=5)
        ax.text(sx + L_ / kmdeg / 2, sy + h * .012, f"{L_} km", ha="center", fontsize=8, zorder=5,
                bbox=dict(fc="white", ec="none", alpha=.7, pad=1))
        ax.set_title(f"{name} ({code})\nBurned peat in the revegetation sub-KHG: condition now, plantations and burn history",
                     fontsize=12, loc="left")
        a = A
        lx = fig.add_subplot(gs[1, 0]); lx.axis("off")
        hx = fig.add_subplot(gs[1, 1]); hx.axis("off")
        fmt = lambda v: f"{v:,.0f}".replace(",", ".")  # noqa: E731
        h1 = [Patch(color=RCLS[k][0], label=f"{RCLS[k][1]}  ({fmt(a[a.rc == k].ha.sum())} ha)")
              for k in RORDER if a[a.rc == k].ha.sum() >= 1]
        lx.legend(handles=h1, title="Colour: condition 2025-2026 and planting method", title_fontsize=9, fontsize=8.3,
                  loc="upper left", frameon=False, alignment="left")
        h2 = [Patch(facecolor="white", edgecolor="#1b1b1b", hatch=hp, label=f"{lab}  ({fmt(a[a.times_burned == t_].ha.sum())} ha)")
              for t_, (hp, lab) in HATCH.items() if a[a.times_burned == t_].ha.sum() >= 1]
        h2.append(Line2D([0], [0], color="#c51b7d", lw=1.4, linestyle=(0, (5, 2.5)), label="Licence boundary (PBPH / HGU)"))
        hx.legend(handles=h2, title="Hatching: KLH burned-area layer 2015-2026", title_fontsize=9, fontsize=8.3, loc="upper left",
                  frameon=False, alignment="left", handleheight=1.7, handlelength=2.8)
        bx = fig.add_subplot(gs[2, :])
        T = a.pivot_table(index="times_burned", columns="rc", values="ha", aggfunc="sum").reindex(columns=RORDER).fillna(0)
        left = np.zeros(len(T))
        tot = T.values.sum()
        for k in RORDER:
            v = T[k].values
            bx.barh([HATCH[i][1] for i in T.index], v, left=left, color=RCLS[k][0], edgecolor="white", linewidth=.4)
            for yy, (l, wd) in enumerate(zip(left, v)):
                if wd > tot * .05:
                    bx.text(l + wd / 2, yy, f"{wd / T.values.sum(1)[yy]:.0%}", ha="center", va="center", fontsize=8,
                            color="white" if k in (3, 35, 80, 4) else "black")
            left += v
        from matplotlib.ticker import FuncFormatter
        bx.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}".replace(",", ".")))
        bx.invert_yaxis(); bx.set_xlabel("hectares"); bx.spines[["top", "right"]].set_visible(False)
        bx.set_title("Each burn group by its condition now (share of the group)", fontsize=9.5, loc="left")
        fig.text(.125, .01, "Sources: KLH burned area 2015-2026; Sentinel-2 L2A and Sentinel-1 (Copernicus), dry seasons June-October\n"
                 "2025-2026 (RE-PEAT classification, pilot); MapBiomas Indonesia Collection 5.0 (2025, CC BY-SA); KLH licence map.\n"
                 "Method classes after Perdirjen PPKL P.4/2018. Imagery © Google", ha="left", va="top", fontsize=7, color="#555")
        out = P.OUT + code + "/report_map.png"
        fig.savefig(out, bbox_inches="tight", facecolor="white")
        plt.close(fig)
        print(out, flush=True)
    pd.concat(rows).to_csv(P.OUT + "report_area.csv", index=False)


if __name__ == "__main__":
    ee.Initialize(project="ee-danylaksono")
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["export", "status", "collect", "maps", "overlay", "report-map"])
    ap.add_argument("--codes", nargs="+", default=P.CODES)
    a = ap.parse_args()
    {"export": export, "collect": collect, "maps": maps, "overlay": maps_overlay, "report-map": report_map}.get(a.step, lambda c: status())(a.codes)
