"""Place the estimated (KLH IPG) canal blocks along each canal by its own elevation profile, and recount and reprice them.

Method (the IPG rule applied locally, a block cascade):
  The KLH IPG rule spaces blocks so the land, and so the held water level, changes by dA (0.4 m) between consecutive
  blocks: js = dA / slope. Applied with one slope per KHG it ignores that some canal reaches are steeper than others.
  Here each canal (primary and secondary, the run's IPG classes, merged into continuous lines inside each sub-KHG) is
  walked from its downstream (low) end upstream on the DTM profile, smoothed over 1 km (on flat peat a 30 m DTM's
  point-to-point differences are mostly noise; see sekat_estimate_fix.py):
    - the first block sits at the canal outlet (the downstream end): blocking the outlet stops the canal draining the
      whole line, so it comes first in every canal-blocking design;
    - moving upstream, the next block goes where the land has risen dA above the last block, so each block holds water
      up to the foot of the next one (a cascade); the spacing is capped at js_max (2 km) on flat reaches and kept at
      least js_min (50 m), the same limits the run used (why flat canals get blocks and the basis of 2 km:
      re-peat/docs/03-prioritisation.md, "Metrik IPG");
    - existing blocks on the line (00_inputs blocks within 100 m) count as blocks already placed and reset the cascade.
  The block type follows the canal class: concrete on primary canals, wooden on secondary ones (the run's prices).
  These remain estimated positions for field design: the rule uses land elevation only, not the canal's water levels,
  flows or the optimisation of the computed blocks.

Output: sekat_estimate_place.csv (per KHG, same columns recap337_final.py reads), sekat_estimate_place_items.csv,
        sekat_perkiraan_points.gpkg (the points, EPSG:4326).
Usage: python sekat_estimate_place.py [--workers 3] [--only CODE ...]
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
SMOOTH_M = 1000.0
MIN_LINE_M = 60.0
OUTLET_MIN_M = 500.0
EXIST_TOL_M = 100.0
PRICE = {"sekat_ipg_estimate": (76495000.0, 81604500.0, 86714000.0),            # KSE-3L-P2 wooden, P.16/2022
         "sekat_ipg_estimate_primary": (119464000.0, 133042000.0, 146620000.0),  # KSE-PK-P-2 concrete, P.16/2022
         "sekat_ipg_estimate_tertiary": (41844000.0, 44268000.0, 46692000.0)}    # KSE-2L-P-4 narrow wooden, P.16/2022 (tertiary canals)


def _item(cls: str) -> tuple[str, str]:
    """Budget item and block type of an estimated block on a canal of class `cls` (KET_KANAL text)."""
    c = cls.lower()
    if "prim" in c:
        return "sekat_ipg_estimate_primary", "primary (beton)"
    if "ters" in c or "tert" in c:
        return "sekat_ipg_estimate_tertiary", "tertiary (kayu)"
    return "sekat_ipg_estimate", "standard (kayu)"


def cascade(z, step, dA, jmin, jmax, fixed, hyst=0.05):
    """Blocks on one canal line (z = land elevation smoothed over ~1 km, any direction). A block goes where the canal
    crosses a dA elevation contour, up or down (so between two blocks the land, and the held water level, changes by
    at most dA: the KLH IPG rule), with a hysteresis of `hyst` m so leftover noise around a contour does not count
    twice; or after jmax of flat canal. Never closer than jmin to the previous block. fixed: indices of existing blocks."""
    out, why = [], []
    lev, last = math.floor(z[0] / dA), 0
    fixed = set(fixed)
    for i in range(1, len(z)):
        if i in fixed:
            last, lev = i, math.floor(z[i] / dA)
            continue
        if z[i] >= (lev + 1) * dA + hyst or z[i] < lev * dA - hyst:
            lev = math.floor(z[i] / dA)
            if (i - last) * step >= jmin:
                out.append(i); why.append("contour"); last = i
            continue
        if (i - last) * step >= jmax:
            out.append(i); why.append("max_spacing"); last = i
    return out, why


def one(task):
    """task = (code, source folder or zip, dem[, opts]). opts (for method pilots, e.g. tools/canal_class_pilot): pump_rel = folder
    of the run's budget.csv (default 05_pump/<dem>); classes = canal classes (KET_KANAL values) to place blocks on, replacing the
    run's IPG classes; targets = "sekat_class" places blocks in every sub-KHG with a canal-blocking intervention that the run did
    not design, "designed" in the sub-KHGs the run designed (to check the estimate against the design) (default: the sub-KHGs the
    run's IPG estimate gave blocks to)."""
    code, src_path, dem = task[:3]
    opts = task[3] if len(task) > 3 else {}
    pump_rel = opts.get("pump_rel", f"05_pump/{dem}")
    import geopandas as gpd, rasterio, shapely
    from shapely.ops import linemerge
    res = {"code": code}
    try:
        s = Src(src_path)
        budget = pd.read_csv(io.BytesIO(s.read(f"{pump_rel}/budget.csv")))
        budget["subkhg_id"] = budget.subkhg_id.astype(str)
        est = budget.item.astype(str).str.startswith("sekat_ipg_estimate")
        pr = budget.priced.astype(str).str.lower().eq("true") if "priced" in budget else pd.Series(True, index=budget.index)
        # only sub-KHGs the IPG rule gave blocks to: where it gave none, the existing blocks already met the need
        q_unit = budget[est].groupby("subkhg_id").quantity.sum()
        tgt_units = sorted(q_unit[q_unit > 0].index)
        if opts.get("targets") in ("sekat_class", "designed"):
            iv = pd.read_csv(io.BytesIO(s.read(f"{pump_rel}/interventions.csv")))
            ana = iv.sekat_analysed.astype(str).str.lower().eq("true")
            sel = ana if opts["targets"] == "designed" else iv.intervention.isin(["block", "block_water", "block_wells"]) & ~ana
            tgt_units = sorted(iv.loc[sel, "subkhg_id"].astype(str))
        res["sekat_estimated_old"] = float(budget[est & pr].quantity.sum())
        for c, k in (("cost_low_idr", "low"), ("cost_idr", "mid"), ("cost_high_idr", "high")):
            res[f"budget_{k}_old"] = float(budget[pr][c].sum())
        # unit prices: the run's own (cost / quantity), else the P.16/2022 defaults
        price = dict(PRICE)
        for it in PRICE:
            r_ = budget[(budget.item == it) & (budget.quantity > 0)]
            if len(r_):
                q = r_.quantity.sum()
                price[it] = (r_.cost_low_idr.sum() / q, r_.cost_idr.sum() / q, r_.cost_high_idr.sum() / q)
        points = []
        stats = {"lines": 0, "km": 0.0, "outlet": 0, "contour": 0, "max_spacing": 0}
        if tgt_units:
            rep = json.loads(s.read(f"04_prioritisation/{dem}/laporan.json"))
            cfg, prm = rep["config"], rep["config"]["params"]
            fac = 2.0 if str(prm.get("ipg_category", "A")).upper() == "B" else 1.0
            dA = float(prm.get("ipg_dA_m", 0.4)) * fac
            jmin, jmax = float(prm.get("ipg_js_min_m", 50)) * fac, float(prm.get("ipg_js_max_m", 2000)) * fac
            fld, classes = prm.get("ipg_canal_class_field"), [c.lower() for c in (opts.get("classes") or prm.get("ipg_canal_classes") or [])]
            dtm_rel = rel_from_cfg((cfg.get("rasters") or {}).get("dtm")) or f"01_dem/processed/{dem}/dtm_smooth.tif"
            from rasterio.enums import Resampling
            with rasterio.open(s.gdal(dtm_rel)) as ds:
                tr, crs, res_m = ds.transform, ds.crs, ds.res[0]
                f = max(1, int(round(150.0 / res_m)))
                ny, nx = ds.height, ds.width
                # read straight at ~150 m (average of the 30 m pixels): only the ~1 km smoothed surface is used
                zc = ds.read(1, masked=True, out_shape=(max(1, ny // f), max(1, nx // f)),
                             resampling=Resampling.average).astype("float64").filled(np.nan)
            inv = ~tr
            units = gpd.read_file(io.BytesIO(s.read(f"04_prioritisation/{dem}/unit_prioritas.gpkg"))).to_crs(crs)
            units["unit_id"] = units.unit_id.astype(str)
            can = gpd.read_file(io.BytesIO(s.read(rel_from_cfg(cfg["vectors"]["canals"]) or "00_inputs/canals.gpkg"))).to_crs(crs)
            if fld and fld in can.columns:
                can = can[can[fld].astype(str).str.lower().isin(classes)]
            else:
                fld = None
            blk_rel = rel_from_cfg((cfg.get("vectors") or {}).get("blocks")) if (cfg.get("vectors") or {}).get("blocks") else None
            blocks = gpd.read_file(io.BytesIO(s.read(blk_rel))).to_crs(crs) if blk_rel and s.has(blk_rel) else None
            step = res_m
            # DTM smoothed over about 1 km as one surface: block-average to ~150 m, then a moving mean of ~1 km
            from scipy.ndimage import uniform_filter, map_coordinates
            k = max(1, int(round(SMOOTH_M / (f * res_m))))
            fin = np.isfinite(zc)
            num = uniform_filter(np.where(fin, zc, 0.0), k, mode="nearest")
            den = uniform_filter(fin.astype(float), k, mode="nearest")
            zsm = np.where(den > 0.2, num / np.where(den > 0, den, 1), np.nan)
            zfill = np.where(np.isfinite(zsm), zsm, np.nanmean(zsm))
            zok = np.isfinite(zsm).astype(float)
            zc_rows, zc_cols = zsm.shape
            del zc, num, den

            def zsample(rf, cf):
                # bilinear on the smoothed surface at fine-grid (row, col) floats; NaN where the surface has no data
                r_, c_ = rf * zc_rows / ny - 0.5, cf * zc_cols / nx - 0.5
                v = map_coordinates(zfill, [r_, c_], order=1, mode="nearest")
                m = map_coordinates(zok, [r_, c_], order=0, mode="nearest")
                return np.where(m > 0, v, np.nan)

            for uid in tgt_units:
                poly = units[units.unit_id == uid]
                if poly.empty:
                    continue
                seg = gpd.clip(can, poly)
                if seg.empty:
                    continue
                prof = []      # (line, class, xs, ys, zs) per merged line
                groups = seg.groupby(seg[fld].astype(str)) if fld else [("", seg)]
                for cls, g in groups:
                    u = shapely.unary_union(g.geometry.values)
                    u = shapely.line_merge(u) if u.geom_type == "MultiLineString" else u
                    for ln in [x for x in getattr(u, "geoms", [u]) if x.geom_type == "LineString"]:
                        if ln.is_empty or ln.length < MIN_LINE_M:
                            continue
                        dist = np.arange(0.0, ln.length + 1e-6, step)
                        pts = shapely.line_interpolate_point(ln, dist)
                        xs, ys = shapely.get_x(pts), shapely.get_y(pts)
                        cf, rf = inv * (xs, ys)
                        zs = zsample(np.asarray(rf, float), np.asarray(cf, float))
                        if np.isfinite(zs).sum() < 2:
                            continue
                        zs = pd.Series(zs).interpolate(limit_direction="both").values
                        prof.append((ln, cls, xs, ys, zs))
                placed = []    # (x, y) of new and existing blocks in this unit, for the outlet check
                for ln, cls, xs, ys, zs in prof:
                    order = np.arange(len(zs)) if zs[0] <= zs[-1] else np.arange(len(zs))[::-1]
                    fixed = []
                    if blocks is not None and len(blocks):
                        for bp in blocks[blocks.distance(ln) <= EXIST_TOL_M].geometry:
                            kk = min(max(int(round(ln.project(bp) / step)), 0), len(zs) - 1)
                            fixed.append(int(np.where(order == kk)[0][0]))
                            placed.append((xs[kk], ys[kk]))
                    idx, why = cascade(zs[order], step, dA, jmin, jmax, fixed)
                    stats["lines"] += 1; stats["km"] += ln.length / 1000
                    for j, wy in zip(idx, why):
                        kk = order[j]
                        stats[wy] += 1
                        placed.append((xs[kk], ys[kk]))
                        itn, typ = _item(cls)
                        points.append({"subkhg_id": uid, "canal_class": cls, "item": itn,
                                       "sekat_type": typ, "alasan": wy,
                                       "z_land_m": round(float(zs[kk]), 2), "x": xs[kk], "y": ys[kk]})
                # one outlet block per connected canal network in the unit: at its lowest point, unless a block is near
                if prof:
                    comp = shapely.unary_union([shapely.buffer(pr[0], 2.0) for pr in prof])
                    for cpoly in getattr(comp, "geoms", [comp]):
                        if sum(pr[0].length for pr in prof if cpoly.intersects(pr[0])) < OUTLET_MIN_M:
                            continue        # map fragments: too short to drain the peat measurably
                        best = None
                        for ln, cls, xs, ys, zs in prof:
                            if not cpoly.intersects(ln):
                                continue
                            kk = int(np.nanargmin(zs))
                            if best is None or zs[kk] < best[3]:
                                best = (cls, xs[kk], ys[kk], zs[kk])
                        if best is None:
                            continue
                        cls, bx, by, bz = best
                        if any((bx - px) ** 2 + (by - py) ** 2 < jmin ** 2 for px, py in placed):
                            continue
                        itn, typ = _item(cls)
                        stats["outlet"] += 1
                        placed.append((bx, by))
                        points.append({"subkhg_id": uid, "canal_class": cls, "item": itn,
                                       "sekat_type": typ, "alasan": "outlet",
                                       "z_land_m": round(float(bz), 2), "x": bx, "y": by})
        res.update({f"n_{k}": v for k, v in stats.items()})
        pts = pd.DataFrame(points)
        n_new = len(pts)
        res["sekat_estimated_new"] = float(n_new)
        # reprice: old totals minus the old estimated cost plus the new one
        old_est = budget[est & pr]
        add = {k: 0.0 for k in ("low", "mid", "high")}
        if n_new:
            for it, n in pts.item.value_counts().items():
                for j, k in enumerate(("low", "mid", "high")):
                    add[k] += n * price[it][j]
        for c, k in (("cost_low_idr", "low"), ("cost_idr", "mid"), ("cost_high_idr", "high")):
            res[f"budget_{k}_new"] = res[f"budget_{k}_old"] - float(old_est[c].sum()) + add[k]
        # items after the change
        it = budget[pr & ~est].groupby("item").agg(quantity=("quantity", "sum"), cost_low_idr=("cost_low_idr", "sum"),
                                                   cost_idr=("cost_idr", "sum"), cost_high_idr=("cost_high_idr", "sum")).reset_index()
        if n_new:
            for itn, n in pts.item.value_counts().items():
                it = pd.concat([it, pd.DataFrame([{"item": itn, "quantity": float(n), "cost_low_idr": n * price[itn][0],
                                                   "cost_idr": n * price[itn][1], "cost_high_idr": n * price[itn][2]}])])
        it.insert(0, "code", code)
        if n_new:
            g = gpd.GeoDataFrame(pts.drop(columns=["x", "y"]), geometry=gpd.points_from_xy(pts.x, pts.y), crs=crs).to_crs(4326)
            g.insert(0, "khg_code", code)
            # local spacing to the next block on the same sub-KHG and class, for information
            res["n_units"] = int(pts.subkhg_id.nunique())
        else:
            g = None
        return res, it, g
    except Exception as ex:  # noqa: BLE001
        import traceback
        res["error"] = f"{type(ex).__name__}: {str(ex)[:160]} @ {traceback.format_exc().splitlines()[-3][:120]}"
        return res, None, None


if __name__ == "__main__":
    import geopandas as gpd
    d = pd.read_pickle(R + "recap337_final.pkl")
    fx = pd.read_csv(R + "sekat_estimate_fix.csv", dtype={"code": str}).set_index("code")
    p = d[d.kat_id.isin(["1", "2"]) & d.pump_dem.notna()]
    only = "--only" in sys.argv
    if only:
        p = p[p.code.isin(sys.argv[sys.argv.index("--only") + 1:])]
    w = int(sys.argv[sys.argv.index("--workers") + 1]) if "--workers" in sys.argv else 3
    tasks = [(x.code, str(x.src_path), x.pump_dem) for _, x in p.iterrows()]
    rows, items, gs = [], [], []
    with ProcessPoolExecutor(w) as ex:
        for i, (r, it, g) in enumerate(ex.map(one, tasks), 1):
            rows.append(r)
            if it is not None:
                items.append(it)
            if g is not None:
                gs.append(g)
            print(f"{i}/{len(tasks)} {r['code']} est {r.get('sekat_estimated_old', '-')} -> {r.get('sekat_estimated_new', '-')}"
                  f" (uniform-slope fix {fx.sekat_estimated_new.get(r['code'], float('nan')):.0f}) {r.get('error', '')}", flush=True)
    out = pd.DataFrame(rows)
    for c in ("spacing_old_m", "spacing_new_m", "slope_pixel_stored", "slope_along_1km"):
        out[c] = out.code.map(fx[c])
    out["sekat_estimated_uniform"] = out.code.map(fx.sekat_estimated_new)
    tag = "_test" if only else ""
    out.to_csv(R + f"sekat_estimate_place{tag}.csv", index=False)
    if items:
        pd.concat(items).to_csv(R + f"sekat_estimate_place_items{tag}.csv", index=False)
    if gs:
        gp = R + f"sekat_perkiraan_points{tag}.gpkg"
        if os.path.exists(gp):
            os.remove(gp)
        gpd.GeoDataFrame(pd.concat(gs, ignore_index=True), crs=4326).to_file(gp, layer="sekat_perkiraan", driver="GPKG")
    ok = out[out.get("error", pd.Series(index=out.index, dtype=object)).isna()]
    print("KHG", len(out), "errors", len(out) - len(ok))
    print("estimated blocks: original", round(ok.sekat_estimated_old.sum()), "| uniform-slope fix", round(ok.sekat_estimated_uniform.sum()),
          "| local cascade", round(ok.sekat_estimated_new.sum()))
    print("budget Rp T: original", round(ok.budget_mid_old.sum() / 1e12, 2), "| local cascade", round(ok.budget_mid_new.sum() / 1e12, 2))
