import io
import sys
import zipfile
import ee
import numpy as np
import requests
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch
from rasterio.io import MemoryFile
sys.path.insert(0, "D:/Github/_repeat-project/re-peat/tools/reveg_condition")
import ee_fullkhg as F
import pilot as P
code = sys.argv[1] if len(sys.argv) > 1 else "16.02.01"
ee.Initialize(project="ee-danylaksono")
img = ee.Image(f"{F.ASSET}/full_{F.E.sid(code)}")
proj = img.select("nb").projection()
# level-0 max to 60 m (the asset pyramid is MEAN, which would blend class codes)
mb = img.select("mb")
plant = mb.eq(35).Or(mb.eq(80)).Or(mb.eq(9))
v = (img.select("nb").eq(1).And(plant.Not()).multiply(1).max(img.select("nb").eq(2).And(plant.Not()).multiply(2))
     .max(img.select("nb").gt(0).And(plant).multiply(3)))
v = v.where(v.eq(0).And(img.select("times").gt(0)), 4)                     # KLH burned 2015-2026, no new burn: grey
low = v.reduceResolution(ee.Reducer.max(), maxPixels=16).reproject(proj.atScale(60))
url = low.rename("v").toByte().getDownloadURL({"region": img.geometry().bounds(), "scale": 60, "format": "GEO_TIFF"})
tif = requests.get(url, timeout=600).content
if tif[:2] == b"PK":
    z = zipfile.ZipFile(io.BytesIO(tif)); tif = z.read([n for n in z.namelist() if n.endswith(".tif")][0])
with MemoryFile(tif) as m, m.open() as s:
    a, b = s.read(1).astype(float), s.bounds
a[a == 0] = np.nan
cols = ["#d7301f", "#fdae6b", "#7a5900", "#cfcfcf"]
labs = ["New burn 2025-2026, fire record (not plantation)", "Sharp drop, no fire record (not plantation)",
        "Drop inside plantation (harvest, replanting or fire)", "KLH burned 2015-2026, no new drop"]
fig, ax = plt.subplots(figsize=(10, 10.5), dpi=150)
import contextily as cx
from pyproj import Transformer
im, e2 = cx.bounds2img(b.left, b.bottom, b.right, b.top, ll=True, n_connections=1, source="https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}")
t = Transformer.from_crs(3857, 4326, always_xy=True)
x0, y0 = t.transform(e2[0], e2[2]); x1, y1 = t.transform(e2[1], e2[3])
ax.imshow(im, extent=(x0, x1, y0, y1)); ax.imshow(np.ones((2, 2, 3)), extent=(x0, x1, y0, y1), alpha=.4)
ax.imshow(a, extent=(b.left, b.right, b.bottom, b.top), cmap=ListedColormap(cols), vmin=.5, vmax=4.5, interpolation="nearest")
ax.set_xlim(b.left, b.right); ax.set_ylim(b.bottom, b.top); ax.set_xticks([]); ax.set_yticks([])
ax.legend(handles=[Patch(color=c, label=l) for c, l in zip(cols, labs)], loc="upper left", bbox_to_anchor=(0, -0.01), frameon=False, fontsize=8.5)
ax.set_title(f"{code}: Sentinel-2 burn-index drops 2025-2026 (first test, not yet filtered for flooding)", loc="left", fontsize=11)
out = P.OUT + code + "/newburn_test.png"
fig.savefig(out, bbox_inches="tight", facecolor="white")
print(out)
