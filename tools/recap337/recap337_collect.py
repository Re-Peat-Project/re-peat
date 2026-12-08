"""RE-PEAT 337-KHG end-to-end recap from the team Drive zips (+ local _khg folders).

Reads each KHG's outputs straight from its zip (no unpacking): stage outputs, the pump run report (blocks, budget,
price version, interventions) and the canal layer (km by class). KHG with no outputs are diagnosed from the national
canal layer clipped to the KHG boundary and from the team recap note.

Writes _data/run337_drive/recap337_end_to_end.csv (one row per KHG) and recap337_end_to_end.json (totals).
"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _paths import WS, RCLONE  # noqa: E402,F401
import glob, io, json, os, re, sys, zipfile
from concurrent.futures import ProcessPoolExecutor
import pandas as pd

W = WS + ""
R = W + "_data/run337_drive/"
DEM_ORDER = ["lidar", "deltadtm", "demnas"]


def zinfo(path, prefer_dem=None):
    """Collect evidence from one KHG zip or folder."""
    out = {"src_path": path}
    if path.endswith(".zip"):
        z = zipfile.ZipFile(path)
        names = [n for n in z.namelist() if not n.endswith("/")]
        root = names[0].split("/")[0] + "/"
        rd = lambda n: z.read(root + n)
        has = lambda n: (root + n) in set(names)
        lst = [n[len(root):] for n in names]
        out["src"] = "drive"
        out["src_time"] = max((z.getinfo(root + n).date_time for n in lst if n.endswith("run_report.json")), default=None)
        vsi = lambda n: f"/vsizip/{path}/{root}{n}"
    else:
        root = path.rstrip("/") + "/"
        lst = [os.path.relpath(p, root).replace("\\", "/") for p in glob.glob(root + "**/*", recursive=True) if os.path.isfile(p)]
        rd = lambda n: open(root + n, "rb").read()
        has = lambda n: os.path.exists(root + n)
        pp = path.replace("\\", "/")
        out["src"] = "rerun" if "/rerun_outside/" in pp else "reprice" if "/reprice/" in pp else "local"
        out["src_time"] = None
        vsi = lambda n: root + n
    s = set(lst)
    out["st_inputs"] = "00_inputs/khg.gpkg" in s
    out["st_dem"] = sorted({n.split("/")[2] for n in lst if n.startswith("01_dem/processed/") and n.endswith("dtm_smooth.tif")})
    out["st_delineation"] = sorted({n.split("/")[1] for n in lst if n.startswith("02_delineation/") and n.endswith("subkhg_units.gpkg")})
    out["st_neraca"] = any(n.endswith("runs/balance/neraca_balance_unit.csv") for n in lst)
    defi = [n for n in lst if n.startswith("03_neraca/runs/deficit/")]
    out["st_deficit"] = bool(defi) and not any(n.endswith("NOT_AVAILABLE.txt") for n in defi)
    out["st_prioritisation"] = sorted({n.split("/")[1] for n in lst if n.startswith("04_prioritisation/") and n.endswith("subkhg_priority.csv")})
    pumps = sorted({n.split("/")[1] for n in lst if n.startswith("05_pump/") and n.endswith("/run_report.json") and n.count("/") == 2},
                   key=lambda d: (d != prefer_dem, DEM_ORDER.index(d) if d in DEM_ORDER else 9))
    out["st_pump"] = pumps
    # canals
    try:
        import pyogrio
        import geopandas as gpd
        c = pyogrio.read_dataframe(vsi("00_inputs/canals.gpkg"))
        if len(c):
            # the layer holds the KHG plus a 5 km margin: count only the canals inside the KHG boundary
            b = pyogrio.read_dataframe(vsi("00_inputs/khg.gpkg"))
            utm = b.estimate_utm_crs()
            c = gpd.clip(c.to_crs(utm), b.to_crs(utm))
        if len(c):
            km = c.assign(km=c.length / 1000).groupby("KET_KANAL").km.sum()
            out.update({"canal_primer_km": km.get("Kanal Primer", 0.0), "canal_sekunder_km": km.get("Kanal Sekunder", 0.0),
                        "canal_tersier_km": km.get("Kanal Tersier", 0.0)})
        else:
            out.update({"canal_primer_km": 0.0, "canal_sekunder_km": 0.0, "canal_tersier_km": 0.0})
    except Exception as e:  # noqa: BLE001
        out["canal_err"] = str(e)[:120]
    if pumps:
        d = pumps[0]
        out["pump_dem"] = d
        try:
            r = json.loads(rd(f"05_pump/{d}/run_report.json"))
            b = r.get("budget") or {}
            out["price_primary_block"] = b.get("primary_block")
            out["price_canal_closure"] = b.get("canal_closure")
            out["budget_low_idr"] = b.get("total_low_idr")
            out["budget_idr"] = b.get("total_idr")
            out["budget_high_idr"] = b.get("total_high_idr")
            bi = b.get("by_item") or {}
            q = lambda pred: sum(v.get("quantity") or 0 for k, v in bi.items() if pred(k))
            out["sekat_designed"] = q(lambda k: k.startswith("sekat_") and "ipg" not in k)
            out["sekat_ipg_estimate"] = q(lambda k: k.startswith("sekat_") and "ipg" in k)
            out["canal_closure_qty"] = q(lambda k: "clos" in k or "infill" in k or "timbun" in k or "kti" in k.lower())
            out["wells_qty"] = q(lambda k: "well" in k or "sumur" in k)
            out["budget_items"] = ";".join(sorted(k for k, v in bi.items() if (v.get("quantity") or 0) > 0))
            out["interventions"] = json.dumps((r.get("interventions") or {}).get("counts", {}))
            v = r.get("validation") or {}
            out["dtm_coverage"] = (v.get("coverage") or {}).get("dtm")
            out["accuracy_warning"] = v.get("accuracy_warning")
            out["canals_in_extent"] = (v.get("features_in_extent") or {}).get("canals")
        except Exception as e:  # noqa: BLE001
            out["pump_err"] = str(e)[:150]
    else:
        # last pump log line, if any
        logs = [n for n in lst if n.startswith("logs/pipeline_pump")]
        if logs:
            t = rd(logs[0]).decode("utf-8", "replace").strip().splitlines()
            err = [x for x in t if "Error" in x or "error" in x]
            out["pump_log_last"] = (err[-1] if err else (t[-1] if t else ""))[:200]
    return out


def main():
    """Every source of every KHG: the team zips, the local _khg folder, and the repriced copy (reprice/, made by
    reprice_old_runs.py), and the outside-KHG rerun (rerun_outside/, made by rerun_outside_khg.py). One source is kept per KHG:
    the owner's choice in source_overrides.csv if any, else a run with a pump report, a rerun before a repriced copy before
    the Drive zip it came from, then the newest. Same rule as recap337_refresh.py."""
    rc = pd.read_excel(W + "_data/recap337_20261127.xlsx", sheet_name="Rincian 337 KHG")
    rc = rc[rc["Kode KHG"].notna()].copy()
    rc["code"] = rc["Kode KHG"].astype(str).str.strip()
    ovr = pd.read_csv(R + "source_overrides.csv").set_index("code") if os.path.exists(R + "source_overrides.csv") else pd.DataFrame()
    bycode = {}
    for z in glob.glob(R + "zips/*.zip"):
        bycode.setdefault(os.path.basename(z).split("_")[0], []).append(z)
    # rerun_outside/: repeat-pump rerun from stage 7 with sekat.outside_khg: separate (rerun_outside_khg.py, 7 Dec 2026)
    for d in glob.glob(W + "_khg/*_*") + glob.glob(R + "reprice/*_*") + glob.glob(R + "rerun_outside/*_*"):
        if os.path.isdir(d):
            bycode.setdefault(os.path.basename(d).split("_")[0], []).append(d)
    flat, prefer = [], []
    for c in rc.code:
        if c in ovr.index:
            flat.append((c, ovr.loc[c, "src_path"])); prefer.append(ovr.loc[c, "dem"])
        else:
            for p in bycode.get(c, []):
                flat.append((c, p)); prefer.append(None)
    print("KHG with any source:", len({c for c, _ in flat}), "| sources:", len(flat), "| overrides:", len(ovr), flush=True)
    with ProcessPoolExecutor(2) as ex:
        res = list(ex.map(zinfo, [p for _, p in flat], prefer, chunksize=4))
    allsrc = pd.DataFrame([dict(code=c, **r) for (c, _), r in zip(flat, res)])
    if len(ovr):
        allsrc["override"] = allsrc.code.map(ovr["reason"])
    allsrc.to_csv(R + "recap337_all_sources.csv", index=False)
    allsrc["has_pump"] = allsrc.st_pump.map(bool)
    allsrc["t"] = allsrc.src_time.astype(str)
    allsrc["is_reprice"] = allsrc.src.eq("reprice")
    allsrc["is_rerun"] = allsrc.src.eq("rerun")
    best = allsrc.sort_values(["code", "has_pump", "is_rerun", "is_reprice", "t"], ascending=[True, False, False, False, False]).drop_duplicates("code")
    best["n_sources"] = best.code.map(allsrc.groupby("code").size())
    df = rc.merge(best, on="code", how="left")
    df.to_csv(R + "recap337_end_to_end_raw.csv", index=False)
    print("done", len(df), "| sources used:", df.src.value_counts().to_dict())


if __name__ == "__main__":
    main()
