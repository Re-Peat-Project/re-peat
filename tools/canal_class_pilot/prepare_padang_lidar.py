"""Pulau Padang LiDAR for the canal-class pilot: the 2016 airborne LiDAR DTM (2 m) averaged to 10 m over the KHG plus 5 km.

The full chain has no LiDAR variant at Pulau Padang (sites/14.10.01_pulau_padang/overrides.yaml left the 2 m DTM out on 2026-10-27,
too large for the laptop at 2 m). 10 m keeps primary canals visible (about 5-10 m wide) and runs within memory; the other pilot KHG
use the KLHK 25 m LiDAR DEMs. The average ignores the DTM's nodata (-32767). Datum not stated in the delivery: compare only within
this DEM (block counts and ratios), not heights against DeltaDTM.

Writes $REPEAT_KHG/14.10.01_pulau_padang/01_dem/inputs/lidar_padang2016_10m.tif and prints the cover of the KHG.
Usage: python prepare_padang_lidar.py
"""
import os
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.features import geometry_mask
from rasterio.windows import from_bounds

DATA = Path(os.environ.get("REPEAT_DATA", "D:/Github/_repeat-project/_data"))
KHG = Path(os.environ.get("REPEAT_KHG", "D:/Github/_repeat-project/_khg"))
SRC = DATA / "lidar_pulau_padang_2016" / "DTM_2mFloat.tif"
FOLDER = KHG / "14.10.01_pulau_padang"
OUT = FOLDER / "01_dem" / "inputs" / "lidar_padang2016_10m.tif"
RES, MARGIN = 10.0, 5000.0

if __name__ == "__main__":
    with rasterio.open(SRC) as s:
        khg = gpd.read_file(FOLDER / "00_inputs" / "khg.gpkg").to_crs(s.crs)
        x0, y0, x1, y1 = khg.total_bounds
        x0, y0 = max(x0 - MARGIN, s.bounds.left), max(y0 - MARGIN, s.bounds.bottom)
        x1, y1 = min(x1 + MARGIN, s.bounds.right), min(y1 + MARGIN, s.bounds.top)
        f = int(RES / s.res[0])
        # snap the window to whole 10 m blocks of the source grid
        win = from_bounds(x0, y0, x1, y1, s.transform).round_offsets().round_lengths()
        h, w = int(win.height // f), int(win.width // f)
        win = rasterio.windows.Window(win.col_off, win.row_off, w * f, h * f)
        a = s.read(1, window=win, out_shape=(h, w), resampling=Resampling.average, masked=True).astype("float32").filled(np.nan)
        tr = rasterio.windows.transform(win, s.transform) * rasterio.Affine.scale(f)
        prof = dict(driver="GTiff", crs=s.crs, transform=tr, width=w, height=h, count=1, dtype="float32", nodata=np.nan,
                    compress="deflate", tiled=True, blockxsize=512, blockysize=512)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(OUT, "w", **prof) as d:
        d.write(a, 1)
    inside = ~geometry_mask(khg.geometry, (h, w), tr)
    cov = float(np.isfinite(a[inside]).mean()) * 100
    print(f"{OUT} {w}x{h} at {RES:g} m; KHG cover {cov:.1f} %; z p2-p98 {np.nanpercentile(a, 2):.2f}-{np.nanpercentile(a, 98):.2f}")
