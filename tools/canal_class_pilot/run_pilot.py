"""Canal-class pilot (pilot.yaml): repeat-pump runs per KHG x DEM x setting, the IPG estimate on the same classes, and the comparison.

    # 1. configs (needs the workspace .venv for the chain's own plan of each pump step, then repeat-pump's config builder)
    python run_pilot.py config  [--khg CODE ...] [--dem lidar deltadtm] [--settings S0 S1 S2 S3]
    # 2. pump runs, one at a time (repeat-pump/.venv), skipped when finished; log in <run>/pilot_run.log
    python run_pilot.py run     [same filters]
    # 3. estimated blocks (IPG cascade of recap337/sekat_estimate_place.py) in the undesigned and, as a check, the designed sub-KHG
    python run_pilot.py estimate [same filters]
    # 4. one table: results/canal_pilot_runs.csv (+ _items.csv, _check_estimate.csv) and results/canal_pilot.md
    python run_pilot.py collect

Runs go to $REPEAT_KHG/<folder>/05_pump/canal_pilot/<dem>/<setting>/ ; nothing in 05_pump/<dem>/ or _data/run337_drive is written.
Run every subcommand with repeat-pump/.venv/Scripts/python.exe (config calls the workspace .venv itself for the plan).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
WS = HERE.parents[2]
KHG = Path(os.environ.get("REPEAT_KHG", WS / "_khg"))
PUMP = WS / "repeat-pump"
PUMP_PY = PUMP / ".venv" / "Scripts" / "python.exe"
MAIN_PY = WS / ".venv" / "Scripts" / "python.exe"
CFG = yaml.safe_load(open(HERE / "pilot.yaml", encoding="utf-8"))
RESULTS = HERE / "results"


def code_of(folder: str) -> str:
    return folder.split("_")[0]


def run_dir(folder: str, dem: str, s: str) -> Path:
    return KHG / folder / "05_pump" / "canal_pilot" / dem / s


def units(a):
    ks = [k for k in CFG["khg"] if not a.khg or code_of(k) in a.khg or k in a.khg]
    for k in ks:
        for dem in (a.dem or CFG["dems"]):
            for s in (a.settings or list(CFG["settings"])):
                yield k, dem, s


def plan_args(folder: str, dem: str) -> tuple[str, list[str]]:
    """The --dtm and --set arguments the chain's pump step would use (khg_pipeline.py plan --force), so the pilot runs on the same
    surface and national settings as a chain run."""
    env = dict(os.environ, REPEAT_DATA=os.environ.get("REPEAT_DATA", str(WS / "_data")), REPEAT_KHG=str(KHG))
    out = subprocess.run([str(MAIN_PY), "tools/khg_pipeline.py", "plan", "--khg", code_of(folder), "--steps", "pump", "--dem", dem, "--force"],
                         cwd=WS / "re-peat", env=env, capture_output=True, text=True)
    line = next((ln for ln in out.stdout.splitlines() if "khg_run_config.py" in ln), None)
    if not line:
        raise SystemExit(f"{folder} {dem}: the chain plans no pump step ({out.stdout.strip()[-300:]} {out.stderr.strip()[-300:]})")
    argv = shlex.split(line.split("&&", 1)[1].replace("\\", "/"), posix=True)
    dtm = argv[argv.index("--dtm") + 1]
    sets = [argv[i + 1] for i, x in enumerate(argv) if x == "--set"]
    return dtm, sets


def cmd_config(a):
    sys.path.insert(0, str(PUMP / "scripts"))
    sys.path.insert(0, str(PUMP / "qgis_plugin"))
    import khg_run_config as krc                                     # repeat-pump/scripts
    from repeat_pump_qgis import runconfig
    cache = {}
    for folder, dem, s in units(a):
        st = CFG["settings"][s]
        out = run_dir(folder, dem, s)
        if (out / "run_config.yaml").exists() and not a.force:
            print(f"{folder} {dem} {s}: kept the existing run_config.yaml (--force rewrites it, and the run then repeats)")
            continue
        if (folder, dem) not in cache:
            cache[(folder, dem)] = plan_args(folder, dem)
        dtm, sets = cache[(folder, dem)]
        out.mkdir(parents=True, exist_ok=True)
        data, missing = krc.run_config(KHG / folder, False, dem, dtm)
        name = Path(data["run"]["output_gpkg"]).name
        runconfig.attach_preset(data, out, krc.PRESET)
        extra = [f"run.output_gpkg={(out / name).as_posix()}", f"topology.canal_classes={json.dumps(st['canal_classes'])}",
                 f"sekat.block_classes={json.dumps(st['block_classes'])}"]
        krc.apply_sets(data, sets + extra)
        runconfig.write_run_config(data, out / "run_config.yaml")
        print(f"{folder} {dem} {s}: {out / 'run_config.yaml'} dtm={Path(dtm).name}" + (f" (not found: {', '.join(missing)})" if missing else ""))


def cmd_run(a):
    for folder, dem, s in units(a):
        d = run_dir(folder, dem, s)
        cfg = d / "run_config.yaml"
        if not cfg.exists():
            print(f"{folder} {dem} {s}: no run_config.yaml (run `config` first)")
            continue
        done = d / "run_report.json"
        if done.exists() and done.stat().st_mtime > cfg.stat().st_mtime and not a.force:
            print(f"{folder} {dem} {s}: done")
            continue
        t0 = time.time()
        with open(d / "pilot_run.log", "w", encoding="utf-8") as log:
            r = subprocess.run([str(PUMP_PY), "-m", "repeat_pump.cli", "run", "--config", str(cfg), "--accept", "2", "--accept", "6",
                                "--accept", "9"], cwd=PUMP, stdout=log, stderr=subprocess.STDOUT, env={k: v for k, v in os.environ.items()
                                                                                                      if k != "PYTHONPATH"})
        print(f"{folder} {dem} {s}: exit {r.returncode} in {time.time() - t0:.0f} s", flush=True)


def cmd_estimate(a):
    sys.path.insert(0, str(WS / "re-peat" / "tools" / "recap337"))
    import pandas as pd
    import sekat_estimate_place as sep
    rows, pts = [], []
    RESULTS.mkdir(exist_ok=True)
    for folder, dem, s in units(a):
        d = run_dir(folder, dem, s)
        if not (d / "budget.csv").exists():
            print(f"{folder} {dem} {s}: no budget.csv")
            continue
        rel = d.relative_to(KHG / folder).as_posix()
        for tgt in ("sekat_class", "designed"):
            res, items, g = sep.one((code_of(folder), str(KHG / folder), dem,
                                     {"pump_rel": rel, "classes": CFG["estimate_classes"][s], "targets": tgt}))
            res.update(folder=folder, dem=dem, setting=s, targets=tgt)
            if g is not None:
                res.update({f"est_{k}": int(v) for k, v in g["item"].value_counts().items()})
                g = g.assign(folder=folder, dem=dem, setting=s, targets=tgt)
                pts.append(g)
            rows.append(res)
            print(f"{folder} {dem} {s} {tgt}: {res.get('sekat_estimated_new', '-')} estimated {res.get('error', '')}", flush=True)
    out = RESULTS / "canal_pilot_estimate.csv"
    new = pd.DataFrame(rows)
    if out.exists():                                   # keep rows of runs not redone in this call
        old = pd.read_csv(out, dtype={"code": str})
        key = ["folder", "dem", "setting", "targets"]
        old = old[~old.set_index(key).index.isin(new.set_index(key).index)]
        new = pd.concat([old, new], ignore_index=True)
    new.to_csv(out, index=False)
    if pts:
        import geopandas as gpd
        gp = RESULTS / "canal_pilot_estimate_points.gpkg"
        gpd.GeoDataFrame(pd.concat(pts, ignore_index=True), crs=4326).to_file(gp, layer="estimate_" + time.strftime("%Y%m%d_%H%M%S"),
                                                                             driver="GPKG")
    print(f"wrote {out}")


def canal_km(folder: str) -> dict:
    """Canal km by class inside the KHG (00_inputs canals clipped to 00_inputs/khg.gpkg; the inputs carry a 5 km margin)."""
    import geopandas as gpd
    k = gpd.read_file(KHG / folder / "00_inputs" / "khg.gpkg").to_crs(6933)
    c = gpd.read_file(KHG / folder / "00_inputs" / "canals.gpkg").to_crs(6933)
    c = gpd.clip(c, k.union_all())
    return (c.assign(km=c.length / 1000).groupby("KET_KANAL")["km"].sum()).round(1).to_dict()


def cmd_collect(a):
    import geopandas as gpd
    import pandas as pd
    est = pd.read_csv(RESULTS / "canal_pilot_estimate.csv") if (RESULTS / "canal_pilot_estimate.csv").exists() else pd.DataFrame()
    rows, items = [], []
    kmc = {}
    for folder, dem, s in units(a):
        d = run_dir(folder, dem, s)
        rep = d / "run_report.json"
        r = dict(folder=folder, code=code_of(folder), dem=dem, setting=s)
        if not rep.exists():
            rows.append(r | {"status": "not run"})
            continue
        j = json.load(open(rep, encoding="utf-8"))
        if folder not in kmc:
            kmc[folder] = canal_km(folder)
        km = kmc[folder]
        r.update(km_primer=km.get("Kanal Primer", 0.0), km_sekunder=km.get("Kanal Sekunder", 0.0), km_tersier=km.get("Kanal Tersier", 0.0))
        sb = j.get("sekat_balance") or {}
        r.update(head_rule=sb.get("head_rule"), designed=sb.get("kept"), water_held_m2=sb.get("rise_m2_kept"),
                 canals_open=(j.get("sekat_block_classes") or {}).get("canals_kept_open", 0))
        gp = next(d.glob("*.gpkg"))
        kept = gpd.read_file(gp, layer="sekat_proposed")
        cc = gpd.read_file(gp, layer="canals_clean", columns=["canal_id", "canal_class"], ignore_geometry=True).set_index("canal_id")["canal_class"]
        cls = kept["canal_id"].map(cc).fillna("?") if len(kept) else pd.Series(dtype=str)
        for c_, n in cls.value_counts().items():
            r[f"designed_{c_.split()[-1].lower()}"] = int(n)
        b = pd.read_csv(d / "budget.csv")
        pr = b.priced.astype(str).str.lower().eq("true")
        r["n_subkhg_designed"] = int(pd.read_csv(d / "interventions.csv").sekat_analysed.astype(str).str.lower().eq("true").sum())
        r["closure_km"] = float(b.loc[b["item"] == "canal_closure_km", "quantity"].sum())
        r["budget_run_mid"] = float(b.loc[pr, "cost_idr"].sum())
        e = est[(est.folder == folder) & (est.dem == dem) & (est.setting == s) & (est.targets == "sekat_class")] if len(est) else est
        if len(e):
            e = e.iloc[0]
            r["estimated"] = e.get("sekat_estimated_new")
            for k_ in ("est_sekat_ipg_estimate", "est_sekat_ipg_estimate_primary", "est_sekat_ipg_estimate_tertiary"):
                r[k_] = e.get(k_, 0)
            r["budget_mid"] = e.get("budget_mid_new")
            r["budget_low"], r["budget_high"] = e.get("budget_low_new"), e.get("budget_high_new")
        ib = b[pr & ~b["item"].astype(str).str.startswith("sekat_ipg_estimate")].groupby("item")["cost_idr"].sum()
        items.append(ib.rename(None).to_frame("cost_idr").reset_index().assign(folder=folder, dem=dem, setting=s))
        rows.append(r)
    df = pd.DataFrame(rows)
    RESULTS.mkdir(exist_ok=True)
    df.to_csv(RESULTS / "canal_pilot_runs.csv", index=False)
    if items:
        pd.concat(items).to_csv(RESULTS / "canal_pilot_items.csv", index=False)
    print(df.to_string())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["config", "run", "estimate", "collect"])
    ap.add_argument("--khg", nargs="*")
    ap.add_argument("--dem", nargs="*")
    ap.add_argument("--settings", nargs="*")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    {"config": cmd_config, "run": cmd_run, "estimate": cmd_estimate, "collect": cmd_collect}[a.cmd](a)
