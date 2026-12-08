"""Re-estimate the formula (KLH IPG) canal blocks of the 337-KHG recap with a less noisy canal slope.

Background. Each KHG budget has two kinds of canal block (sekat):
  computed   - placed by the block design (repeat-pump stage 7) in the sub-KHGs analysed in detail;
  estimated  - for the other sub-KHGs, the KLH IPG rule: one block per 0.4 m head drop along the canal, spacing
               js = 0.4 m / canal slope (clipped to 50-2000 m), blocks = canal length / js - existing blocks.
The prioritisation step took the canal slope as the median pixel gradient of the 30 m DTM on canal pixels. On flat peat
that gradient is mostly DTM noise, so the slope comes out too steep and the spacing too short (too many blocks).

This script keeps everything else of each run and only recomputes the slope: the median elevation drop over 1 km
stretches along the canal lines (3x3-pixel mean at each end), with the same DTM, canal classes and parameters the run used
(04_prioritisation/<dem>/laporan.json). It first recomputes the run's own count with the old slope as a check.
The estimated-block quantities and costs in budget.csv are rescaled per sub-KHG (same unit prices, same primary/secondary
split). Computed blocks, infill, revegetation and wells are not touched.

Output: sekat_estimate_fix.csv (one row per KHG) and sekat_estimate_items.csv (cost per KHG and item, after the fix).
Usage: python sekat_estimate_fix.py [--workers 3] [--only CODE ...]
"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _paths import WS, RCLONE  # noqa: E402,F401
import io, json, math, os, sys, zipfile, tempfile, shutil
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd

R = WS + "_data/run337_drive/"
STRETCH_M = 1000.0


class Src:
    """Read files of one KHG run from a team zip or a local folder by their path under the KHG folder."""
    def __init__(self, path):
        self.path = path.replace("\\", "/")
        self.zip = self.path.endswith(".zip")
        if self.zip:
            self.z = zipfile.ZipFile(self.path)
            names = [n for n in self.z.namelist() if not n.endswith("/")]
            self.root = names[0].split("/")[0] + "/"
            self.names = {n[len(self.root):] for n in names}
        else:
            self.root = self.path.rstrip("/") + "/"

    def has(self, rel):
        return rel in self.names if self.zip else os.path.exists(self.root + rel)

    def read(self, rel):
        return self.z.read(self.root + rel) if self.zip else open(self.root + rel, "rb").read()

    def gdal(self, rel):
        return f"/vsizip/{self.path}/{self.root}{rel}" if self.zip else self.root + rel


def rel_from_cfg(p):
    """'/khg/<folder>/01_dem/...' or 'D:/.../_khg/<folder>/01_dem/...' -> '01_dem/...'"""
    p = str(p).replace("\\", "/")
    for key in ("/00_inputs/", "/01_dem/", "/02_delineation/", "/04_prioritisation/"):
        if key in p:
            return key[1:] + p.split(key, 1)[1]
    return None


def one(task):
    code, src_path, dem = task
    import geopandas as gpd, rasterio
    from rasterio.features import rasterize
    out = {"code": code}
    try:
        s = Src(src_path)
        rep = json.loads(s.read(f"04_prioritisation/{dem}/laporan.json"))
        cfg = rep.get("config", {})
        prm = cfg.get("params", {})
        dA, jmin, jmax = float(prm.get("ipg_dA_m", 0.4)), float(prm.get("ipg_js_min_m", 50)), float(prm.get("ipg_js_max_m", 2000))
        fac = 2.0 if str(prm.get("ipg_category", "A")).upper() == "B" else 1.0
        fld, classes = prm.get("ipg_canal_class_field"), [c.lower() for c in prm.get("ipg_canal_classes") or []]
        dtm_rel = rel_from_cfg((cfg.get("rasters") or {}).get("dtm")) or f"01_dem/processed/{dem}/dtm_smooth.tif"
        can_rel = rel_from_cfg((cfg.get("vectors") or {}).get("canals")) or "00_inputs/canals.gpkg"
        units = gpd.read_file(io.BytesIO(s.read(f"04_prioritisation/{dem}/unit_prioritas.gpkg")))
        uc = pd.read_csv(io.BytesIO(s.read(f"04_prioritisation/{dem}/unit_prioritas.csv")))
        budget = pd.read_csv(io.BytesIO(s.read(f"05_pump/{dem}/budget.csv")))
        out["dtm"] = dtm_rel
        with rasterio.open(s.gdal(dtm_rel)) as ds:
            z = ds.read(1, masked=True).astype("float64").filled(np.nan)
            tr, crs, res = ds.transform, ds.crs, ds.res[0]
        cg = gpd.read_file(io.BytesIO(s.read(can_rel))).to_crs(crs)
        if fld and fld in cg.columns:
            cg = cg[cg[fld].astype(str).str.lower().isin(classes)]
        units = units.to_crs(crs)
        if not len(cg) or uc.get("sekat_tambahan") is None:
            out["note"] = "no IPG canals"
            return out, None
        # --- old slope, as the prioritisation computed it (median gradient on canal pixels) ---
        gy, gx = np.gradient(z, res)
        slope = np.hypot(gx, gy)
        cm = rasterize(((g, 1) for g in cg.geometry if g is not None and not g.is_empty), out_shape=z.shape, transform=tr,
                       all_touched=True, dtype="uint8").astype(bool)
        s_old = float(np.nanmedian(np.where(cm, slope, np.nan)))
        stored = pd.to_numeric(uc.get("kemiringan_kanal"), errors="coerce").dropna()
        out["slope_pixel_stored"] = float(stored.iloc[0]) if len(stored) else np.nan
        out["slope_pixel"] = s_old
        # --- new slope: median |drop| over 1 km stretches along the canal lines ---
        inv = ~tr
        def zmean(x, y):
            c, r = inv * (x, y)
            r, c = int(r), int(c)
            w = z[max(r - 1, 0):r + 2, max(c - 1, 0):c + 2]
            return np.nanmean(w) if w.size and np.isfinite(w).any() else np.nan
        drops = []
        for g in cg.geometry.explode(index_parts=False):
            if g is None or g.is_empty:
                continue
            L = g.length
            for a in np.arange(0.0, L - STRETCH_M + 1e-6, STRETCH_M):
                p0, p1 = g.interpolate(a), g.interpolate(a + STRETCH_M)
                z0, z1 = zmean(p0.x, p0.y), zmean(p1.x, p1.y)
                if np.isfinite(z0) and np.isfinite(z1):
                    drops.append(abs(z1 - z0) / STRETCH_M)
        out["n_stretches"] = len(drops)
        s_new = float(np.median(drops)) if len(drops) >= 10 else s_old
        out["slope_along_1km"] = s_new if len(drops) >= 10 else np.nan
        js = lambda sl: float(np.clip(dA / sl, jmin, jmax) * fac) if sl and sl > 0 else jmax * fac
        js_old = js(out["slope_pixel_stored"] if np.isfinite(out["slope_pixel_stored"]) else s_old)
        js_new = js(s_new) if len(drops) >= 10 else js_old   # too few 1 km stretches: keep the run's estimate
        out.update(spacing_old_m=js_old, spacing_new_m=js_new)
        # --- canal length per unit, need and additional blocks ---
        inter = gpd.overlay(units[["unit_id", "geometry"]], cg[["geometry"]].assign(_c=1), how="intersection", keep_geom_type=False)
        Lu = inter.assign(L=inter.geometry.length).groupby("unit_id")["L"].sum()
        uc["unit_id"] = uc["unit_id"].astype(str)
        uc["L"] = uc.unit_id.map({str(k): v for k, v in Lu.items()}).fillna(0.0)
        uc["need_check"] = np.where(uc.L > 0, np.ceil(uc.L / js_old), 0)
        have = pd.to_numeric(uc.get("n_sekat_ada"), errors="coerce").fillna(0)
        need_stored = pd.to_numeric(uc.n_sekat_perlu, errors="coerce").fillna(0)
        # canal length as the run measured it (blocks needed x its spacing), so only the slope changes
        uc["need_new"] = np.ceil(np.round(need_stored * js_old / js_new, 6))
        uc["add_old"] = pd.to_numeric(uc.sekat_tambahan, errors="coerce")
        uc["add_new"] = np.where(uc.add_old.notna(), np.maximum(0, uc.need_new - have), np.nan)
        out["check_need_stored"] = float(need_stored.sum())
        out["check_need_recomputed"] = float(uc.need_check.sum())
        # --- rescale the estimated-block rows of budget.csv per sub-KHG ---
        b = budget.copy()
        b["subkhg_id"] = b.subkhg_id.astype(str)
        est = b.item.astype(str).str.startswith("sekat_ipg_estimate")
        ratio = {}
        for uid, g in b[est].groupby("subkhg_id"):
            q_old = g.quantity.sum()
            row = uc[uc.unit_id == uid]
            a_old = float(row.add_old.iloc[0]) if len(row) and pd.notna(row.add_old.iloc[0]) else q_old
            a_new = float(row.add_new.iloc[0]) if len(row) and pd.notna(row.add_new.iloc[0]) else q_old
            ratio[uid] = (a_new / a_old) if a_old > 0 else 1.0
        r = b.subkhg_id.map(ratio).where(est, 1.0).fillna(1.0)
        b["quantity_new"] = b.quantity * r
        for c in ("cost_low_idr", "cost_idr", "cost_high_idr"):
            b[c + "_new"] = b[c] * r
        pr = b.priced.astype(str).str.lower().eq("true") if "priced" in b else True
        bp = b[pr]
        out["sekat_estimated_old"] = float(bp[est[pr]].quantity.sum())
        out["sekat_estimated_new"] = float(bp[est[pr]].quantity_new.sum())
        for c, k in (("cost_low_idr", "low"), ("cost_idr", "mid"), ("cost_high_idr", "high")):
            out[f"budget_{k}_old"] = float(bp[c].sum())
            out[f"budget_{k}_new"] = float(bp[c + "_new"].sum())
        items = bp.groupby("item").agg(quantity=("quantity_new", "sum"), cost_low_idr=("cost_low_idr_new", "sum"),
                                       cost_idr=("cost_idr_new", "sum"), cost_high_idr=("cost_high_idr_new", "sum")).reset_index()
        items.insert(0, "code", code)
        return out, items
    except Exception as e:  # noqa: BLE001
        out["error"] = f"{type(e).__name__}: {str(e)[:200]}"
        return out, None


if __name__ == "__main__":
    d = pd.read_pickle(R + "recap337_final.pkl")
    p = d[d.kat_id.isin(["1", "2"]) & d.pump_dem.notna()]
    if "--only" in sys.argv:
        p = p[p.code.isin(sys.argv[sys.argv.index("--only") + 1:])]
    w = int(sys.argv[sys.argv.index("--workers") + 1]) if "--workers" in sys.argv else 3
    tasks = [(x.code, str(x.src_path), x.pump_dem) for _, x in p.iterrows()]
    rows, items = [], []
    with ProcessPoolExecutor(w) as ex:
        for i, (o, it) in enumerate(ex.map(one, tasks), 1):
            rows.append(o)
            if it is not None:
                items.append(it)
            print(f"{i}/{len(tasks)} {o['code']} est {o.get('sekat_estimated_old', '-')} -> {round(o['sekat_estimated_new']) if 'sekat_estimated_new' in o else '-'}"
                  f" spacing {round(o.get('spacing_old_m', 0))}->{round(o.get('spacing_new_m', 0))} m {o.get('error', o.get('note', ''))}", flush=True)
    out = pd.DataFrame(rows)
    only = "--only" in sys.argv
    out.to_csv(R + ("sekat_estimate_fix_test.csv" if only else "sekat_estimate_fix.csv"), index=False)
    if items:
        pd.concat(items).to_csv(R + ("sekat_estimate_items_test.csv" if only else "sekat_estimate_items.csv"), index=False)
    ok = out[out.get("error").isna()] if "error" in out else out
    print("KHG", len(out), "errors", int(out.get("error", pd.Series(dtype=str)).notna().sum()))
    print("estimated blocks", round(ok.sekat_estimated_old.sum()), "->", round(ok.sekat_estimated_new.sum()))
    print("budget Rp T", round(ok.budget_mid_old.sum() / 1e12, 2), "->", round(ok.budget_mid_new.sum() / 1e12, 2))
