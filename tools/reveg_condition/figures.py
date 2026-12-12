"""Figures of the pixel pilot: class map per KHG over the Google satellite basemap, with legend and areas; and the Earth Engine
compute (EECU) of one KHG, to size a national run.

    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/figures.py [--codes ...]
Downloads the class raster at 30 m (GeoTIFF) per KHG, writes _exports/reveg_condition_pilot/<code>/condition_map.png and eecu.json.
"""
import argparse
import io
import json
import re
import sys
import zipfile
from contextlib import redirect_stdout

import ee
import numpy as np
import pandas as pd
import requests
import rasterio
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

import pilot as P  # noqa: E402
import pixel as X  # noqa: E402

COL = {1: ("#8c510a", "Bare (full planting)"), 2: ("#f4c542", "Open fern, shrub, grass (full planting)"),
       3: ("#7fbf3f", "Tree cover: regrowth"), 4: ("#1a7a32", "Tree cover: forest-like"),
       5: ("#b07cc6", "Plantation or farmland (KLH 2022)"), 6: ("#2c7bb6", "Open water")}


def class_raster(code):
    burned, farm, lic, _ = X.local_vectors(code)
    pts = __import__("geopandas").read_file(P.OUT + code + "/points.gpkg")
    cls, feat, region, n_dry, refd = X.build(code, burned, farm, lic, pts[pts.stratum == "forest_ref"])
    buf = io.StringIO()
    with ee.profilePrinting(destination=buf):
        url = cls.addBands(feat.select("licence")).getDownloadURL({"region": region.bounds(), "scale": 30, "format": "GEO_TIFF",
                                                                    "crs": "EPSG:4326"})
        r = requests.get(url, timeout=600)
    prof = buf.getvalue()
    return r.content, burned, prof


def eecu_seconds(prof):
    # profile table: the EECU-s column of the summary lines
    vals = [float(x) for x in re.findall(r"^\s*([\d.]+)\s+[\d.]+\s+[\d.]+[KMG]?\s+\S", prof, re.M)]
    return sum(vals) if vals else None


def figure(code, tif, burned):
    from rasterio.io import MemoryFile
    with MemoryFile(tif) as m, m.open() as src:
        c = src.read(1).astype(float)
        lic = src.read(2) if src.count > 1 else None
        nod = src.nodata
        ext = (src.bounds.left, src.bounds.right, src.bounds.bottom, src.bounds.top)
        b = src.bounds
    c[(c == 0) | (c == nod) if nod is not None else (c == 0)] = np.nan
    f = json.load(open(f"{P.WS}_exports/atlas_337KHG/build/khg/{code}/facts.json", encoding="utf-8"))
    A = pd.read_csv(P.OUT + code + "/pixel_area.csv")
    fig, ax = plt.subplots(figsize=(11, 8.5), dpi=150)
    try:
        import contextily as cx
        img, e2 = cx.bounds2img(b.left, b.bottom, b.right, b.top, ll=True, source="https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}",
                                n_connections=1)
        from pyproj import Transformer
        t = Transformer.from_crs(3857, 4326, always_xy=True)
        x0, y0 = t.transform(e2[0], e2[2]); x1, y1 = t.transform(e2[1], e2[3])
        ax.imshow(img, extent=(x0, x1, y0, y1), zorder=0)
    except Exception as ex:  # noqa: BLE001
        print("basemap failed:", ex)
    cmap = ListedColormap([COL[k][0] for k in range(1, 7)])
    ax.imshow(c, extent=ext, cmap=cmap, vmin=0.5, vmax=6.5, interpolation="nearest", zorder=1)
    burned.boundary.plot(ax=ax, color="white", linewidth=.3, alpha=.6, zorder=2)
    ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3])
    ax.set_xticks([]); ax.set_yticks([])
    tot = A.ha.sum()
    h = [Patch(color=COL[k][0], label=f"{COL[k][1]}: {A[A.condition == 'ABCDEF'[k - 1]].ha.sum():,.0f} ha".replace(",", "."))
         for k in range(1, 7)]
    ax.legend(handles=h, loc="lower left", fontsize=8, framealpha=.92, title=f"Burned 2015-2026 in revegetation sub-KHG: "
              f"{tot:,.0f} ha".replace(",", "."), title_fontsize=8.5)
    ax.set_title(f"{f['name']} ({code}): condition of burned peat in the 2025-2026 dry seasons", fontsize=11, loc="left")
    ax.text(1, -0.02, "Sentinel-2 dry-day scenes 2025-2026, Dynamic World, KLH land cover 2022, KLH burned area 2015-2026. "
            "Pilot, provisional classes. Imagery © Google", transform=ax.transAxes, ha="right", va="top", fontsize=7, color="#555")
    out = P.OUT + code + "/condition_map.png"
    fig.savefig(out, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return out


def main():
    ee.Initialize(project="ee-danylaksono")
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes", nargs="+", default=P.CODES)
    a = ap.parse_args()
    for code in a.codes:
        tif, burned, prof = class_raster(code)
        if tif[:2] not in (b"II", b"MM"):
            if tif[:2] == b"PK":
                z = zipfile.ZipFile(io.BytesIO(tif)); tif = z.read([n for n in z.namelist() if n.endswith(".tif")][0])
            else:
                print(code, "download failed:", tif[:300]); continue
        open(P.OUT + code + "/condition_30m.tif", "wb").write(tif)
        json.dump({"eecu_seconds_download_30m": eecu_seconds(prof), "profile": prof[-3000:]}, open(P.OUT + code + "/eecu.json", "w"), indent=1)
        print(code, "EECU-s:", eecu_seconds(prof), "|", figure(code, tif, burned), flush=True)


if __name__ == "__main__":
    main()
