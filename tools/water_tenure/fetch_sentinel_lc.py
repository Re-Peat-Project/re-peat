"""Download the Sentinel land-cover class of the revegetation whole-KHG run (asset full_<code>, 20 m) for the whole KHG, with the
MapBiomas 2025 plantation override used in the reveg maps (fullkhg_maps.rc_of): 1 bare, 2 young or patchy trees, 3 forest-like,
4 water, 5 open vegetation, 9 not assessed, 35 oil palm, 80 pulpwood / forest plantation; 0 outside the asset.
Read at level 0 (20 m, no pyramid blending), tiled 0,25 deg. Output _data/forest_type/s2lc_<code>.tif (uint8, EPSG:4326).
"""
import io
import math
import sys
import time
import zipfile

import ee
import numpy as np
import rasterio
import requests
from rasterio.io import MemoryFile
from rasterio.transform import from_origin

sys.path.insert(0, "D:/Github/_repeat-project/re-peat/tools/reveg_condition")
import ee_condition as E  # noqa: E402

ASSET = "projects/ee-danylaksono/assets/reveg_pilot"
OUT = "D:/Github/_repeat-project/_data/forest_type/s2lc_{}.tif"
ee.Initialize(project="ee-danylaksono")


def fetch(code):
    img = ee.Image(f"{ASSET}/full_{E.sid(code)}")
    mb = img.select("mb")
    rc = img.select("cls").where(mb.eq(35), 35).where(mb.eq(80).Or(mb.eq(9)), 80).unmask(0).toByte()
    bb = img.geometry().bounds().coordinates().get(0).getInfo()
    x0, x1 = min(p[0] for p in bb), max(p[0] for p in bb)
    y0, y1 = min(p[1] for p in bb), max(p[1] for p in bb)
    res = 20 / 111320
    step = 0.25
    W, H = math.ceil((x1 - x0) / res), math.ceil((y1 - y0) / res)
    A = np.zeros((H, W), np.uint8)
    for i in range(math.ceil((x1 - x0) / step)):
        for j in range(math.ceil((y1 - y0) / step)):
            tx0, ty1 = x0 + i * step, y1 - j * step
            tx1, ty0 = min(x1, tx0 + step), max(y0, ty1 - step)
            url = rc.getDownloadURL({"region": ee.Geometry.Rectangle([tx0, ty0, tx1, ty1]), "crs": "EPSG:4326",
                                     "crs_transform": [res, 0, tx0, 0, -res, ty1], "format": "GEO_TIFF"})
            tif = b""
            for attempt in range(5):
                try:
                    tif = requests.get(url, timeout=900).content
                    break
                except Exception as e:  # noqa: BLE001
                    print("retry", attempt, e, flush=True); time.sleep(60)
            if tif[:2] == b"PK":
                z = zipfile.ZipFile(io.BytesIO(tif)); tif = z.read([n for n in z.namelist() if n.endswith(".tif")][0])
            if tif[:1] == b"{":
                raise RuntimeError(tif[:300])
            with MemoryFile(tif) as m, m.open() as s:
                a = s.read(1)
                r0, c0 = round((y1 - s.bounds.top) / res), round((s.bounds.left - x0) / res)
                hh, ww = min(a.shape[0], H - r0), min(a.shape[1], W - c0)
                A[r0:r0 + hh, c0:c0 + ww] = a[:hh, :ww]
    with rasterio.open(OUT.format(code), "w", driver="GTiff", width=W, height=H, count=1, dtype="uint8", crs="EPSG:4326",
                       transform=from_origin(x0, y1, res, res), compress="deflate", nodata=0) as d:
        d.write(A, 1)
    v, n = np.unique(A, return_counts=True)
    print(code, OUT.format(code), dict(zip(v.tolist(), n.tolist())), flush=True)


if __name__ == "__main__":
    for c in sys.argv[1:]:
        fetch(c)
