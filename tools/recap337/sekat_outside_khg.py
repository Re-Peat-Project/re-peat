"""Sekat terhitung outside their own KHG: list them, keep them out of the recap (counts, budget), and keep their points visible.

Why: repeat-pump clips the canals to the sub-KHG plus a 600 m margin (run.clip_margin_m), so the block design could place
blocks on canal stretches beyond the KHG boundary. Those blocks are not on the KHG's land. Of the 8,834 sekat terhitung of the
29 Nov 2026 recap, 166 lay outside their own KHG: 65 outside every KHG and 101 inside a neighbouring KHG of the 337, all of
which have their own design. They are left out, not moved to the neighbour, so no canal is counted twice.

Two kinds of rows (column tindakan):
  "disisihkan oleh model desain"  runs made with repeat-pump sekat.outside_khg: separate (since 7 Dec 2026: the 58 KHG rerun by
      rerun_outside_khg.py). The run itself set the proposals beyond its KHG outline apart before ranking (layer
      sekat_outside_khg); its count and budget already exclude them, so nothing is subtracted. The run's outline is the union of
      its sub-KHG units, which can differ from khg_priority_v2 by a few metres; the run decides.
  "dikeluarkan dari rekap"  older runs without that layer (version 20261206): a sekat terhitung farther than TOL_M from its own
      KHG boundary (khg_priority_v2) is outside; recap337_final.py subtracts it at the KHG's own unit price.
Sekat perkiraan are not touched: they are placed on canals inside the sub-KHG units (the few beyond the KHG boundary lie within
18 m of it, the difference between the unit and KHG outlines).

Writes
  _data/run337_drive/sekat_outside_khg.csv   one row per sekat (khg_code, sekat_pro_id, sekat_type, tindakan, class, distance)
and rewrites _exports/recap337/sekat_lokasi/Sekat_337_KHG.gpkg / .csv: layer sekat_di_luar_khg (jenis "di luar KHG") holds both
kinds; removed points of older runs move out of layer sekat_terhitung. Idempotent.
Used by recap337_final.py (count and cost per KHG) and bpgm_spatial.py (points, ruas_terbasahi). Step "outside" in run_all.py,
between "locations" and "final3".
"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _paths import WS  # noqa: E402
import os
import numpy as np, pandas as pd

R = WS + "_data/run337_drive/"
LOC = WS + "_exports/recap337/sekat_lokasi/"
KHG = WS + "_exports/qgis/repeat_prioritisation_layers.gpkg"
NAT = WS + "_data/batas_khg_indonesia.gpkg"
OUT = R + "sekat_outside_khg.csv"
TOL_M = 1.0                       # as repeat-pump sekat.outside_khg_tol_m
CRS = "EPSG:6933"                 # equal-area metres, national


DESIGN, RECAP = "disisihkan oleh model desain", "dikeluarkan dari rekap"


def run_set_apart(d):
    """Layer sekat_outside_khg of every KHG source that has it -> (GeoDataFrame EPSG:4326, set of KHG codes with the layer)."""
    import geopandas as gpd, pyogrio
    from sekat_estimate_fix import Src
    parts, have = [], set()
    for x in d[d.kat_id.isin(["1", "2"]) & d.src_path.notna()].itertuples():
        s = Src(str(x.src_path))
        dem = x.pump_dem
        gp = [n for n in (s.names if s.zip else [os.path.relpath(os.path.join(b_, f), s.root).replace("\\", "/")
               for b_, _, fs in os.walk(s.root + f"05_pump/{dem}") for f in fs])
              if n.startswith(f"05_pump/{dem}/") and n.endswith(".gpkg") and n.count("/") == 2]
        for g in gp:
            lay = [l for l, _ in pyogrio.list_layers(s.gdal(g))]
            if "sekat_outside_khg" not in lay:
                continue
            have.add(x.code)
            o = gpd.read_file(s.gdal(g), layer="sekat_outside_khg")
            if not len(o):
                continue
            if "canal_class" not in o and "canals_clean" in lay and "canal_id" in o:
                cc = pyogrio.read_dataframe(s.gdal(g), layer="canals_clean", columns=["canal_id", "canal_class"], read_geometry=False)
                o["canal_class"] = o.canal_id.map(cc.drop_duplicates("canal_id").set_index("canal_id").canal_class)
            cl = o.get("canal_class", pd.Series("", index=o.index)).astype(str).str.lower()
            base = o.sekat_type.astype(str) if "sekat_type" in o else pd.Series("standard", index=o.index)
            o["sekat_type"] = np.where(base.eq("standard") & cl.str.contains("prim"), "primary (beton)",
                              np.where(base.eq("standard") & cl.str.contains("tersier|tertiary"), "tertiary (kayu)",
                              np.where(base.eq("standard"), "standard (kayu)", base)))
            o = o[[c for c in ("sekat_pro_id", "canal_id", "canal_class", "sekat_type", "z_land_m", "js_m", "benefit_rank") if c in o]
                  + ["geometry"]].to_crs(4326)
            r = d.loc[d.code == x.code].iloc[0]
            o.insert(0, "dem", dem)
            o.insert(0, "provinsi", r.get("Provinsi"))
            o.insert(0, "khg_nama", r["Nama KHG"])
            o.insert(0, "khg_code", x.code)
            parts.append(o)
    g = gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), geometry="geometry", crs=4326) if parts else None
    return g, have


def main():
    import geopandas as gpd, pyogrio
    gpk = LOC + "Sekat_337_KHG.gpkg"
    layers = [l for l, _ in pyogrio.list_layers(gpk)]
    th = gpd.read_file(gpk, layer="sekat_terhitung")
    if "sekat_di_luar_khg" in layers:   # points this script removed earlier (older runs only) are checked again
        prev = gpd.read_file(gpk, layer="sekat_di_luar_khg")
        if "tindakan" in prev:
            prev = prev[prev.tindakan == RECAP]
        th = pd.concat([th, prev.drop(columns=[c for c in prev.columns if c not in th.columns])], ignore_index=True)
    th = gpd.GeoDataFrame(th, geometry="geometry", crs=4326)
    th["jenis"] = "terhitung"
    d = pd.read_pickle(R + "recap337_final.pkl")
    sa, have = run_set_apart(d)
    k = gpd.read_file(KHG, layer="khg_priority_v2")[["khg_code", "geometry"]]
    k["khg_code"] = k.khg_code.str.replace(r"^KHG\.", "", regex=True)
    k = k.to_crs(CRS)
    kb = k.set_index("khg_code").geometry
    p = th.to_crs(CRS)
    own = kb.reindex(p.khg_code.astype(str)).values
    dist = np.array([g.distance(o) if o is not None else np.nan for g, o in zip(p.geometry, own)])
    out = (dist > TOL_M) & ~p.khg_code.astype(str).isin(have).values     # runs with the layer decided themselves
    o = p[out].copy()
    o["jarak_dari_khg_m"] = dist[out].round(1)
    o["tindakan"] = RECAP
    if sa is not None:
        q = sa.to_crs(CRS)
        qd = np.array([g.distance(b_) if b_ is not None else np.nan for g, b_ in zip(q.geometry, kb.reindex(q.khg_code.astype(str)).values)])
        q["jarak_dari_khg_m"] = qd.round(1)
        q["tindakan"] = DESIGN
        o = gpd.GeoDataFrame(pd.concat([o, q], ignore_index=True), geometry="geometry", crs=CRS)
    j = gpd.sjoin(o[["geometry"]], k.rename(columns={"khg_code": "di_khg"}), how="left", predicate="within")
    o["di_khg"] = j[~j.index.duplicated()].di_khg.values
    nat = gpd.read_file(NAT).to_crs(CRS).geometry.union_all()
    o["kelas"] = np.where(o.di_khg.astype(str) == o.khg_code.astype(str), "di tepi KHG sendiri (beda garis batas)",
                 np.where(o.di_khg.notna(), "di KHG tetangga", np.where(o.geometry.within(nat), "di KHG lain (di luar 337)", "di luar semua KHG")))
    o["jenis"] = "di luar KHG"
    cols = ["khg_code", "khg_nama", "sekat_pro_id", "canal_id", "canal_class", "sekat_type", "tindakan", "jarak_dari_khg_m", "kelas", "di_khg"]
    o[[c for c in cols if c in o]].to_csv(OUT, index=False)
    keep = p[~out].to_crs(4326)
    o4 = o.to_crs(4326)
    # rewrite the location files: kept points stay in sekat_terhitung, removed ones go to sekat_di_luar_khg
    pk = gpd.read_file(gpk, layer="sekat_perkiraan")
    tmp = gpk + ".tmp.gpkg"
    if os.path.exists(tmp):
        os.remove(tmp)
    keep.drop(columns=[c for c in ("jarak_dari_khg_m", "kelas", "di_khg") if c in keep]).to_file(tmp, layer="sekat_terhitung", driver="GPKG")
    pk.to_file(tmp, layer="sekat_perkiraan", driver="GPKG")
    o4.to_file(tmp, layer="sekat_di_luar_khg", driver="GPKG")
    os.replace(tmp, gpk)
    csv = pd.concat([keep, pk, o4], ignore_index=True)
    csv = csv.assign(lon=csv.geometry.x.round(6), lat=csv.geometry.y.round(6)).drop(columns="geometry")
    csv.to_csv(LOC + "Sekat_337_KHG.csv", index=False)
    print(f"sekat terhitung {len(p)}: {int(out.sum())} removed from the recap (older runs, > {TOL_M:g} m), kept {len(keep)} | "
          f"set apart by the design itself: {int((o.tindakan == DESIGN).sum())} in {len(have)} runs with the layer")
    print(o.kelas.value_counts().to_dict(), "| distance median", round(float(np.median(o.jarak_dari_khg_m)), 0), "m, max",
          round(float(o.jarak_dari_khg_m.max()), 0), "m | KHG affected", o.khg_code.nunique())
    print(OUT)


if __name__ == "__main__":
    main()
