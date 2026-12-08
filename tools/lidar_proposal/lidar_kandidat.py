"""Candidate KHG for the UAV LiDAR extension: 5 provinces, 337 priority KHG, minus KHG already proposed or with LiDAR."""
import os
import numpy as np, pandas as pd, geopandas as gpd, pyogrio, rasterio
from rasterio import features
from scipy import ndimage
from shapely.geometry import Point

WS = "D:/Github/_repeat-project/"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_lidar_coverage.csv")
PROV = ["Riau", "Jambi", "Sumatera Selatan", "Kalimantan Barat", "Kalimantan Tengah"]
EXCL = {"15.05-07-10.01": "proposal 1 / LiDAR", "61.12-71.01": "proposal 1 / LiDAR", "61.02-08.01": "proposal 1 / LiDAR",
        "14.10.01": "LiDAR", "14.10.03": "LiDAR", "62.11-14.02": "LiDAR"}
EXCL_NAME = ["Air Hitam Laut", "Pulau Bengkalis", "Pulau Rangsang"]
AIRPORT = {"Riau": [("Pekanbaru", 101.4446, 0.4608), ("Dumai", 101.434, 1.609)],
           "Jambi": [("Jambi", 103.644, -1.638)],
           "Sumatera Selatan": [("Palembang", 104.700, -2.898)],
           "Kalimantan Barat": [("Pontianak", 109.404, -0.151), ("Ketapang", 109.963, -1.817)],
           "Kalimantan Tengah": [("Palangka Raya", 113.943, -2.225), ("Sampit", 112.975, -2.499),
                                 ("Pangkalan Bun", 111.673, -2.705)]}

k = gpd.read_file(WS + "_exports/BPGMN_337KHG_RE-PEAT_20261129/2_Spasial/RE-PEAT_337KHG_spasial.gpkg", layer="khg_337")
k["prov1"] = k.provinsi.str.split(",").str[0].str.strip()
k = k[k.prov1.isin(PROV)].copy()
k["exclude"] = k.khg_code.map(EXCL).fillna("")
for n in EXCL_NAME:
    k.loc[k.khg_nama.str.contains(n), "exclude"] = "proposal 1"
k = k.to_crs(6933)
print(len(k), "KHG in 5 provinces;", (k.exclude != "").sum(), "excluded")

# national profile (urgency rank, peat depth, burn, hotspots, villages)
p = pd.read_csv(WS + "re-peat/reports/national_profile/operational/profile.csv")
p["khg_code"] = p.khg_id.str.replace("KHG.", "", regex=False)
k = k.merge(p[["khg_code", "peringkat", "kelas", "peat_depth_mean_cm", "burned_ge2_peat_km2", "burned_ever_frac", "hs_now_kept",
               "n_desa_target", "n_dmpg", "n_infra_ada", "n_tma_stations", "kabupaten"]], on="khg_code", how="left")

# existing LiDAR-derived contours / DEMs: share of 1 km cells of the KHG that have data
cell = 1000
def coverage(lines_or_mask_geoms, name):
    out = []
    for _, r in k.iterrows():
        g = r.geometry
        x0, y0, x1, y1 = g.bounds
        w, h = max(1, int((x1 - x0) / cell) + 1), max(1, int((y1 - y0) / cell) + 1)
        tr = rasterio.transform.from_origin(x0, y1, cell, cell)
        inside = features.rasterize([(g, 1)], (h, w), transform=tr, all_touched=False).astype(bool)
        if inside.sum() == 0:
            inside = features.rasterize([(g, 1)], (h, w), transform=tr, all_touched=True).astype(bool)
        sub = lines_or_mask_geoms.cx[x0:x1, y0:y1]
        if len(sub) == 0:
            out.append(0.0); continue
        has = features.rasterize([(s, 1) for s in sub.geometry if s is not None], (h, w), transform=tr, all_touched=True).astype(bool)
        has = ndimage.binary_dilation(has, iterations=1)          # contours are sparse on flat ground
        out.append(round(float((has & inside).sum() / inside.sum()), 2))
    k[name] = out

tb = k.to_crs(4326).total_bounds
bb = pyogrio.read_dataframe(WS + "_data/sekat_kanal_bluebook_2026/lidar/Sekat Kanal LIDAR_Riau Jambi Sumsel.shp", columns=[]).to_crs(6933)
print("bluebook", flush=True); coverage(bb, "lidar_kontur_bluebook")
kb = pyogrio.read_dataframe(WS + "_data/kontur_108khg_BRGM.gpkg", columns=[], bbox=tuple(tb)) if True else None
kb = kb.to_crs(6933)
print("brgm", flush=True); coverage(kb, "kontur_brgm_108")
# LiDAR KLHK DEM rasters: footprint of valid data
import glob
fps = []
for f in glob.glob(WS + "_data/lidar_klhk/dem_25m/*.tif") + glob.glob(WS + "_data/lidar_klhk/dem_25m/DEM25M/*.tif"):
    with rasterio.open(f) as src:
        f8 = max(1, int(1000 / abs(src.res[0])))
        a = src.read(1, out_shape=(src.height // f8, src.width // f8), resampling=rasterio.enums.Resampling.nearest)
        tr = src.transform * src.transform.scale(src.width / a.shape[1], src.height / a.shape[0])
        nd = src.nodata
        m = np.isfinite(a) & (a != nd if nd is not None else True) & (a > -100)
        shp = [s for s, v in features.shapes(m.astype("uint8"), mask=m, transform=tr)]
        fps.append(gpd.GeoDataFrame(geometry=[__import__("shapely").geometry.shape(s) for s in shp], crs=src.crs))
lk = pd.concat([f.to_crs(6933) for f in fps])
print("klhk", flush=True); coverage(lk, "lidar_klhk_dem")

# access: roads
print("roads", flush=True); rd = pyogrio.read_dataframe(WS + "_data/Transportasi_Jalan_Detil.gpkg", bbox=tuple(tb), columns=["KODE_UNSUR"]).to_crs(6933)
sidx = rd.sindex
res = []
for _, r in k.iterrows():
    g = r.geometry
    cand = rd.iloc[sidx.query(g.buffer(2000))]
    L = cand.intersection(g).length.sum() / 1000
    near = cand.buffer(2000).union_all() if len(cand) else None
    share = (near.intersection(g).area / g.area) if near is not None else 0
    res.append((L, share))
k["jalan_km"] = [a for a, _ in res]
k["jalan_km_per_100km2"] = k.jalan_km / (k.geometry.area / 1e8)
k["luas_dekat_jalan_2km"] = [round(b, 2) for _, b in res]
# airport distance (to KHG edge)
print("airport", flush=True); best = []
for _, r in k.iterrows():
    ap = [(nm, Point(lon, lat)) for nm, lon, lat in AIRPORT[r.prov1]]
    pts = gpd.GeoSeries([p for _, p in ap], crs=4326).to_crs(6933)
    d = [r.geometry.distance(q) / 1000 for q in pts]
    i = int(np.argmin(d)); best.append((ap[i][0], round(d[i])))
k["bandara"] = [a for a, _ in best]; k["jarak_bandara_km"] = [b for _, b in best]
# edge-to-dome: largest distance from the KHG boundary (250 m raster)
dd = []
for _, r in k.iterrows():
    g = r.geometry; x0, y0, x1, y1 = g.bounds; c = 250
    w, h = int((x1 - x0) / c) + 3, int((y1 - y0) / c) + 3
    tr = rasterio.transform.from_origin(x0 - c, y1 + c, c, c)
    m = features.rasterize([(g, 1)], (h, w), transform=tr).astype(bool)
    dd.append(round(float(ndimage.distance_transform_edt(m).max() * c / 1000), 1))
k["tepi_ke_tengah_km"] = dd
k["luas_km2"] = k.geometry.area / 1e6
k["kanal_ps_km"] = k.kanal_primer_km + k.kanal_sekunder_km
k["kanal_ps_per_km2"] = k.kanal_ps_km / k.luas_km2
k.drop(columns="geometry").to_csv(OUT, index=False)
print("wrote", OUT)
