"""Locations of all canal blocks (sekat) of the 337-KHG recap, in one national GeoPackage + CSV.

Two kinds, kept apart (field `jenis`):
  terhitung (computed)  - the blocks the block design placed (05_pump/<dem>/<name>.gpkg, layer sekat_optimised).
  perkiraan (estimated) - the KLH IPG blocks of the sub-KHGs not designed in detail, after the slope correction
                          (sekat_estimate_fix.py). Each sub-KHG's count is placed evenly along its primary and secondary
                          canals (the IPG canal classes of the run), so the map count equals the budget count and the
                          spacing is close to the IPG spacing. These are indicative positions for field design, not a
                          hydraulic design: the rule gives a number per canal length, not a site.

Output: _exports/recap337/sekat_lokasi/Sekat_337_KHG.gpkg (layers sekat_terhitung, sekat_perkiraan),
        Sekat_337_KHG.csv (both, with lon/lat), and _data/run337_drive/sekat_locations_check.csv (counts vs budget).
Usage: python sekat_locations.py [--workers 3] [--only CODE ...]
"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _paths import WS, RCLONE  # noqa: E402,F401
import io, json, math, os, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sekat_estimate_fix import Src, rel_from_cfg  # noqa: E402

R = WS + "_data/run337_drive/"
OUT = WS + "_exports/recap337/sekat_lokasi/"
_PTS = R + "sekat_perkiraan_points.gpkg"
if os.path.exists(_PTS):
    import geopandas as _gpd
    PLACED = _gpd.read_file(_PTS)
    PLACED["khg_code"] = PLACED.khg_code.astype(str)
else:
    PLACED = None


def one(task):
    code, src_path, dem, js_old, js_new, name, prov = task
    import geopandas as gpd, pyogrio
    res = {"code": code}
    comp = est = None
    try:
        s = Src(src_path)
        # ---- computed blocks
        gp = [n for n in (s.names if s.zip else [os.path.relpath(os.path.join(b, f), s.root).replace("\\", "/")
               for b, _, fs in os.walk(s.root + f"05_pump/{dem}") for f in fs])
              if n.startswith(f"05_pump/{dem}/") and n.endswith(".gpkg") and n.count("/") == 2]
        if gp:
            layers = [l for l, _ in pyogrio.list_layers(s.gdal(gp[0]))]
            if "sekat_optimised" in layers:
                comp = gpd.read_file(s.gdal(gp[0]), layer="sekat_optimised")
            elif "sekat_proposed" in layers:   # runs without the optimisation step keep the proposed blocks
                comp = gpd.read_file(s.gdal(gp[0]), layer="sekat_proposed")
        budget = pd.read_csv(io.BytesIO(s.read(f"05_pump/{dem}/budget.csv")))
        b_comp = budget[budget.item.isin(["sekat_standard", "sekat_tertiary", "sekat_primary", "sekat_reinforced"])].quantity.sum()
        res["computed_budget"] = float(b_comp)
        res["computed_points"] = 0 if comp is None else len(comp)
        if comp is not None and len(comp):
            # canal class from the run's cleaned canals: the budget prices blocks on primary canals as concrete
            if "canal_class" not in comp and "canals_clean" in layers and "canal_id" in comp:
                cc = pyogrio.read_dataframe(s.gdal(gp[0]), layer="canals_clean", columns=["canal_id", "canal_class"], read_geometry=False)
                comp["canal_class"] = comp.canal_id.map(cc.drop_duplicates("canal_id").set_index("canal_id").canal_class)
            cl = comp.get("canal_class", pd.Series("", index=comp.index)).astype(str).str.lower()
            base = comp.sekat_type.astype(str) if "sekat_type" in comp else pd.Series("standard", index=comp.index)
            comp["sekat_type"] = np.where(base.eq("standard") & cl.str.contains("prim"), "primary (beton)",
                                 np.where(base.eq("standard") & cl.str.contains("tersier|tertiary"), "tertiary (kayu)",
                                 np.where(base.eq("standard"), "standard (kayu)", base)))
            keep = [c for c in ("subkhg_id", "sekat_pro_id", "canal_id", "canal_class", "sekat_type", "z_land_m", "js_m", "benefit_rank") if c in comp]
            comp = comp[keep + ["geometry"]].copy()
            comp.insert(0, "jenis", "terhitung")
        # ---- estimated blocks: the per-canal placement when present (sekat_estimate_place.py)
        if PLACED is not None:
            est = PLACED[PLACED.khg_code == code].drop(columns="khg_code")
            est = est.to_crs(4326) if len(est) else None
            if est is not None:
                est.insert(0, "jenis", "perkiraan")
            res["estimated_old"] = float(budget[budget.item.astype(str).str.startswith("sekat_ipg_estimate")].quantity.sum())
            res["estimated_points"] = 0 if est is None else len(est)
            out = []
            for g in (comp, est):
                if g is not None and len(g):
                    g = g.to_crs(4326)
                    g.insert(0, "khg_code", code)
                    g.insert(1, "khg_nama", name)
                    g.insert(2, "provinsi", prov)
                    g.insert(3, "dem", dem)
                    out.append(g)
            return res, out
        # ---- estimated blocks (fallback: even spacing)
        e = budget[budget.item.astype(str).str.startswith("sekat_ipg_estimate")].copy()
        e["subkhg_id"] = e.subkhg_id.astype(str)
        q_old = e.groupby("subkhg_id").quantity.sum()
        q_old = q_old[q_old > 0]
        res["estimated_old"] = float(q_old.sum())
        if len(q_old):
            rep = json.loads(s.read(f"04_prioritisation/{dem}/laporan.json"))
            prm, cfg = rep["config"]["params"], rep["config"]
            uc = pd.read_csv(io.BytesIO(s.read(f"04_prioritisation/{dem}/unit_prioritas.csv")))
            uc["unit_id"] = uc.unit_id.astype(str)
            uc = uc.set_index("unit_id")
            units = gpd.read_file(io.BytesIO(s.read(f"04_prioritisation/{dem}/unit_prioritas.gpkg")))
            units["unit_id"] = units.unit_id.astype(str)
            can = gpd.read_file(io.BytesIO(s.read(rel_from_cfg(cfg["vectors"]["canals"]) or "00_inputs/canals.gpkg")))
            fld, classes = prm.get("ipg_canal_class_field"), [c.lower() for c in prm.get("ipg_canal_classes") or []]
            if fld and fld in can.columns:
                can = can[can[fld].astype(str).str.lower().isin(classes)]
            crs = units.estimate_utm_crs() if units.crs is None or units.crs.is_geographic else units.crs
            units, can = units.to_crs(crs), can.to_crs(crs)
            rows = []
            for uid, qo in q_old.items():
                if uid not in uc.index:
                    continue
                u = uc.loc[uid]
                need = float(u.n_sekat_perlu or 0)
                have = float(u.n_sekat_ada) if pd.notna(u.get("n_sekat_ada")) else 0.0
                add_old = float(u.sekat_tambahan) if pd.notna(u.get("sekat_tambahan")) else qo
                add_new = max(0.0, math.ceil(round(need * js_old / js_new, 6)) - have)
                n = int(round(qo * (add_new / add_old if add_old > 0 else 1.0)))
                if n <= 0:
                    continue
                poly = units[units.unit_id == uid]
                seg = gpd.overlay(can, poly[["geometry"]], how="intersection", keep_geom_type=True).explode(index_parts=False)
                seg = seg[seg.length > 0]
                L = float(seg.length.sum())
                if L <= 0:
                    res["unplaced"] = res.get("unplaced", 0) + n
                    continue
                step = L / n
                cum = np.concatenate([[0], np.cumsum(seg.length.values)])
                cls = seg[fld].astype(str).values if fld and fld in seg else np.array([""] * len(seg))
                for i in range(n):
                    t = (i + 0.5) * step
                    k = min(int(np.searchsorted(cum, t, side="right") - 1), len(seg) - 1)
                    g = seg.geometry.iloc[k]
                    rows.append({"jenis": "perkiraan", "subkhg_id": uid, "canal_class": cls[k],
                                 "sekat_type": "primary (beton)" if "prim" in cls[k].lower() else "standard (kayu)",
                                 "spacing_m": round(step, 1), "geometry": g.interpolate(t - cum[k])})
            est = gpd.GeoDataFrame(rows, geometry="geometry", crs=crs) if rows else None
        res["estimated_points"] = 0 if est is None else len(est)
        out = []
        for g in (comp, est):
            if g is not None and len(g):
                g = g.to_crs(4326)
                g.insert(0, "khg_code", code)
                g.insert(1, "khg_nama", name)
                g.insert(2, "provinsi", prov)
                g.insert(3, "dem", dem)
                out.append(g)
        return res, out
    except Exception as ex:  # noqa: BLE001
        res["error"] = f"{type(ex).__name__}: {str(ex)[:200]}"
        return res, []


if __name__ == "__main__":
    import geopandas as gpd
    d = pd.read_pickle(R + "recap337_final.pkl")
    fx = pd.read_csv(R + "sekat_estimate_fix.csv", dtype={"code": str}).set_index("code")
    p = d[d.kat_id.isin(["1", "2"]) & d.pump_dem.notna() & d.code.isin(fx.index)]
    only = "--only" in sys.argv
    if only:
        p = p[p.code.isin(sys.argv[sys.argv.index("--only") + 1:])]
    w = int(sys.argv[sys.argv.index("--workers") + 1]) if "--workers" in sys.argv else 3
    tasks = [(x.code, str(x.src_path), x.pump_dem, float(fx.loc[x.code, "spacing_old_m"]), float(fx.loc[x.code, "spacing_new_m"]),
              x["Nama KHG"], x.Provinsi) for _, x in p.iterrows()]
    checks, parts = [], []
    with ProcessPoolExecutor(w) as ex:
        for i, (r, gs) in enumerate(ex.map(one, tasks), 1):
            checks.append(r)
            parts += gs
            print(f"{i}/{len(tasks)} {r['code']} computed {r.get('computed_points')}/{r.get('computed_budget')} "
                  f"estimated {r.get('estimated_points')} {r.get('error', '')} {('unplaced ' + str(r['unplaced'])) if r.get('unplaced') else ''}", flush=True)
    ck = pd.DataFrame(checks)
    ck["estimated_excel"] = ck.code.map(d.set_index("code").sekat_perkiraan)
    ck.to_csv(R + ("sekat_locations_check_test.csv" if only else "sekat_locations_check.csv"), index=False)
    allp = pd.concat(parts, ignore_index=True) if parts else None
    os.makedirs(OUT, exist_ok=True)
    tag = "_test" if only else ""
    if allp is not None:
        allp = gpd.GeoDataFrame(allp, geometry="geometry", crs=4326)
        gpk = OUT + f"Sekat_337_KHG{tag}.gpkg"
        if os.path.exists(gpk):
            os.remove(gpk)
        for j, lyr in (("terhitung", "sekat_terhitung"), ("perkiraan", "sekat_perkiraan")):
            sub = allp[allp.jenis == j].dropna(axis=1, how="all")
            if len(sub):
                sub.to_file(gpk, layer=lyr, driver="GPKG")
        csv = allp.assign(lon=allp.geometry.x.round(6), lat=allp.geometry.y.round(6)).drop(columns="geometry")
        csv.to_csv(OUT + f"Sekat_337_KHG{tag}.csv", index=False)
        print("points:", allp.jenis.value_counts().to_dict())
    print("errors:", int(ck.get("error", pd.Series(dtype=str)).notna().sum()),
          "| computed points vs budget:", int(ck.computed_points.sum()), "/", int(ck.computed_budget.sum()),
          "| estimated points vs Excel:", int(ck.estimated_points.fillna(0).sum()), "/", int(round(ck.estimated_excel.fillna(0).sum())),
          "| unplaced:", int(ck.get("unplaced", pd.Series(dtype=float)).fillna(0).sum()))
