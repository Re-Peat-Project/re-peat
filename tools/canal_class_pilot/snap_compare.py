"""Same trough measure as canal_alignment.py, at fixed points every 100 m along every line (>= 60 m from its ends), for the KLH lines,
the moved lines before joining and the final lines. No clearance filter, so the three layers are measured at the same places."""
import geopandas as gpd, numpy as np, pandas as pd, rasterio, sys
from shapely import wkt
sys.path.insert(0, "D:/Github/_repeat-project/re-peat/tools/canal_class_pilot")
from canal_alignment import measure, DTM
K = "61.02-08.01_mempawah_peniti"
f = f"D:/Github/_repeat-project/_khg/{K}/00_inputs/canals_snapped_lidar2m.gpkg"
src = rasterio.open(DTM[K])
u = gpd.read_file(f, layer="canals_unjoined").to_crs(src.crs)
j = gpd.read_file(f, layer="canals").to_crs(src.crs)
o = gpd.GeoSeries(u.orig_wkt.map(wkt.loads), crs=src.crs)
rng = np.random.default_rng(3)
idx = [i for i in u.index if u.at[i, "snap_flag"] in ("snapped", "not_visible")]
idx = list(rng.choice(idx, 1500, replace=False))
rows = []
for i in idx:
    for name, g in (("klh", o[i]), ("moved", u.geometry[i]), ("final", j.geometry[i])):
        L = g.length
        for s in np.arange(60, L - 60, 100)[:5]:
            # the same along-line fraction on each version
            frac = s / L
            p = g.interpolate(frac, normalized=True)
            a, b = g.interpolate(max(frac * L - 5, 0)), g.interpolate(min(frac * L + 5, L))
            m = measure(src, p.x, p.y, np.arctan2(b.y - a.y, b.x - a.x))
            if m:
                rows.append(dict(line=i, cls=u.at[i, "KET_KANAL"], flag=u.at[i, "snap_flag"], ver=name, k=round(frac, 3), **m))
d = pd.DataFrame(rows)
d["found"] = d.depth_m >= 0.3
d["near"] = d.found & (d.offset_m <= 6)
print(d.groupby(["flag", "cls", "ver"]).agg(n=("found", "size"), found=("found", "mean"), on_line=("near", "mean")).round(2).unstack("ver").to_string())
