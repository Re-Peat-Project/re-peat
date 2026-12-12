"""Data for the JavaScript glyph maps (water_tenure.py web).

Per KHG, in _exports/water_tenure_pilot/web/<code>/:
  subkhg.geojson   sub-KHG polygons (simplified ~15 m) with unit_id, no, kelas, u_wb_mean (mm/month), u_deficit_months,
                   area_km2, the share of the unit held as licence / forest area without licence / other land (APL), the
                   share inside DMPG villages (overlaps the three), wb_class (0-4) and the label point (lab_lon, lab_lat)
  points.json      the 100/200 m holder grid inside sub-KHG: [lon, lat, holder, dmpg], holder 0 licence, 1 forest area,
                   2 other land; dmpg 0/1. Equal-area points, so counts are areas.
  khg.geojson      KHG outline
  meta.json        name, class breaks, cell size, totals
Shares come from the same grid as water_tenure_unit.csv (build step).
"""
import json

import numpy as np
import pandas as pd
import shapely
from shapely.ops import polylabel

import water_tenure as W

NAMES = {"16.02.01": "Sugihan – Lumpur", "14.10.01": "Pulau Padang", "15.05-07-10.01": "Mendahara – Batanghari"}
HC = {"Licence": 0, "Forest area (no licence)": 1, "Other land (APL)": 2}


def breaks(v, n=5):
    """Quantile class breaks of the sub-KHG balance, rounded to whole mm (classes are set per KHG)."""
    q = np.unique(np.round(np.quantile(v, np.linspace(0, 1, n + 1))))
    return [float(x) for x in q]


def export(code):
    out = W.OUT / "web" / code
    out.mkdir(parents=True, exist_ok=True)
    g = pd.read_parquet(W.OUT / code / "water_tenure_grid.parquet")
    g = g[g.unit_id.notna()]
    u = W.units(code)
    sh = (g.assign(h=g.holder.map(HC)).groupby("unit_id")
          .agg(n=("h", "size"), lic=("h", lambda s: (s == 0).mean()), forest=("h", lambda s: (s == 1).mean()),
               apl=("h", lambda s: (s == 2).mean()), dmpg=("dmpg", "mean"), km2=("cell_km2", "sum")))
    u = u.merge(sh, left_on="unit_id", right_index=True, how="left")
    br = breaks(u.u_wb_mean.dropna().to_numpy())
    u["wb_class"] = np.clip(np.searchsorted(br[1:-1], u.u_wb_mean, side="right"), 0, len(br) - 2)
    utm = u.estimate_utm_crs()
    uu = u.to_crs(utm)
    lab = [polylabel(shapely.make_valid(geom).geoms[np.argmax([p.area for p in shapely.make_valid(geom).geoms])]
                     if geom.geom_type != "Polygon" else geom, tolerance=20) for geom in uu.geometry]
    labs = pd.Series(lab).set_axis(uu.index)
    import geopandas as gpd
    lp = gpd.GeoSeries(labs, crs=utm).to_crs(4326)
    u["lab_lon"], u["lab_lat"] = lp.x.round(5), lp.y.round(5)
    u["no"] = u.unit_id.str.split("_S").str[-1].astype(int)
    u["geometry"] = uu.geometry.simplify(15).to_crs(4326)
    keep = ["unit_id", "no", "kelas", "u_wb_mean", "u_deficit_months", "km2", "lic", "forest", "apl", "dmpg", "wb_class",
            "lab_lon", "lab_lat", "geometry"]
    v = u[keep].copy()
    for c in ["u_wb_mean", "u_deficit_months", "km2", "lic", "forest", "apl", "dmpg"]:
        v[c] = v[c].astype(float).round(4)
    (out / "subkhg.geojson").write_text(v.to_json(drop_id=True), encoding="utf-8")
    v.drop(columns="geometry").to_csv(out / "subkhg_shares.csv", index=False)
    k = gpd.GeoDataFrame(geometry=[W.khg_geom(code)], crs=4326).to_crs(utm).simplify(30).to_crs(4326)
    (out / "khg.geojson").write_text(gpd.GeoDataFrame(geometry=k).to_json(drop_id=True), encoding="utf-8")
    pts = np.column_stack([g.lon.round(5), g.lat.round(5), g.holder.map(HC), g.dmpg.astype(int)])
    (out / "points.json").write_text(json.dumps([[float(a), float(b), int(c), int(d)] for a, b, c, d in pts],
                                                separators=(",", ":")), encoding="utf-8")
    tot = g.assign(h=g.holder.map(HC))
    meta = dict(code=code, name=NAMES[code], breaks=br, cell_m=round(float(np.sqrt(g.cell_km2.iloc[0]) * 1000)),
                n_points=len(g), n_units=len(u), area_km2=round(float(g.cell_km2.sum()), 1),
                share=dict(lic=float((tot.h == 0).mean()), forest=float((tot.h == 1).mean()), apl=float((tot.h == 2).mean()),
                           dmpg=float(g.dmpg.mean())),
                balance_stable=int(u.balance_stable_ok.fillna(0).max()))
    (out / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(code, "units", len(u), "points", len(g), "breaks", br, "stable", meta["balance_stable"], flush=True)


def main(codes):
    for c in codes:
        export(c)
