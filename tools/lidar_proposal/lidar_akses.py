"""Fast access metrics for the LiDAR candidates: road km, share within 2 km of a road (1 km raster), airport distance, edge-to-centre."""
import os
import numpy as np, pandas as pd, geopandas as gpd, pyogrio, rasterio
from rasterio import features
from scipy import ndimage
from shapely.geometry import Point

WS = "D:/Github/_repeat-project/"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_akses.csv")
PROV = ["Riau", "Jambi", "Sumatera Selatan", "Kalimantan Barat", "Kalimantan Tengah"]
AIRPORT = {"Riau": [("Pekanbaru", 101.4446, 0.4608), ("Dumai", 101.434, 1.609)],
           "Jambi": [("Jambi", 103.644, -1.638)],
           "Sumatera Selatan": [("Palembang", 104.700, -2.898)],
           "Kalimantan Barat": [("Pontianak", 109.404, -0.151), ("Ketapang", 109.963, -1.817)],
           "Kalimantan Tengah": [("Palangka Raya", 113.943, -2.225), ("Sampit", 112.975, -2.499),
                                 ("Pangkalan Bun", 111.673, -2.705)]}
k = gpd.read_file(WS + "_exports/BPGMN_337KHG_RE-PEAT_20261129/2_Spasial/RE-PEAT_337KHG_spasial.gpkg", layer="khg_337")
k["prov1"] = k.provinsi.str.split(",").str[0].str.strip()
k = k[k.prov1.isin(PROV)].to_crs(6933).reset_index(drop=True)
tb = k.to_crs(4326).total_bounds
rd = pyogrio.read_dataframe(WS + "_data/Transportasi_Jalan_Detil.gpkg", bbox=tuple(tb), columns=["KODE_UNSUR"]).to_crs(6933)
print(len(rd), "roads", flush=True)
sidx = rd.sindex
rows = []
for i, r in k.iterrows():
    g = r.geometry
    x0, y0, x1, y1 = g.bounds; c = 250
    w, h = int((x1 - x0) / c) + 3, int((y1 - y0) / c) + 3
    tr = rasterio.transform.from_origin(x0 - c, y1 + c, c, c)
    m = features.rasterize([(g, 1)], (h, w), transform=tr).astype(bool)
    edge = float(ndimage.distance_transform_edt(m).max() * c / 1000)
    cand = rd.iloc[sidx.query(g.buffer(3000))]
    L = cand.intersection(g).length.sum() / 1000 if len(cand) else 0
    if len(cand):
        rr = features.rasterize([(s, 1) for s in cand.geometry], (h, w), transform=tr, all_touched=True).astype(bool)
        dist = ndimage.distance_transform_edt(~rr) * c / 1000
        near = float((dist[m] <= 2).mean())
    else:
        near = 0.0
    ap = AIRPORT[r.prov1]
    pts = gpd.GeoSeries([Point(lo, la) for _, lo, la in ap], crs=4326).to_crs(6933)
    d = [g.distance(q) / 1000 for q in pts]; j = int(np.argmin(d))
    rows.append(dict(khg_code=r.khg_code, jalan_km=round(L), luas_dekat_jalan_2km=round(near, 2),
                     bandara=ap[j][0], jarak_bandara_km=round(d[j]), tepi_ke_tengah_km=round(edge, 1)))
    if i % 25 == 0:
        print(i, flush=True)
pd.DataFrame(rows).to_csv(OUT, index=False)
print("wrote", OUT)
