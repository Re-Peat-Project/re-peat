"""Reprice old-price pump runs (before 19 Nov 2026) at the current prices, from the team Drive zips.

For each run in reprice_list.csv: unpack the KHG folder (without cache/) into _data/run337_drive/reprice/<folder>/, rewrite the
container paths (/khg/<folder>) to that copy, set the budget section to the current repeat-pump/configs/proposed_defaults.yaml
budget (concrete primary blocks, 50 m infill every 500 m, ...), keep the old budget files as *_oldprice.*, and rerun only stage 12
(interventions, budget, report) with `repeat-pump run --resume-from 12`. Results: reprice/reprice_20261127.json.
Earlier stages (sekat placement, canal network) are not rerun: only the prices and the budget items change.
"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _paths import WS, RCLONE  # noqa: E402,F401
import json, os, re, shutil, subprocess, sys, time, zipfile
import pandas as pd, yaml

W = WS + ""
R = W + "_data/run337_drive/"
OUTD = R + "reprice/"
PY = W + "repeat-pump/.venv/Scripts/python.exe"
BUDGET = yaml.safe_load(open(W + "repeat-pump/configs/proposed_defaults.yaml", encoding="utf-8"))["budget"]
lst = pd.read_csv(R + "reprice_list.csv")
if len(sys.argv) > 1:
    lst = lst[lst.code.isin(sys.argv[1:])]
logf = OUTD + "reprice_20261127.json"
os.makedirs(OUTD, exist_ok=True)
done = json.load(open(logf)) if os.path.exists(logf) else []
have = {d["code"] for d in done if d.get("ok")}
for _, r in lst.iterrows():
    if r.code in have:
        continue
    t0 = time.time()
    rec = {"code": r.code, "dem": r.pump_dem, "old_bn": round(r.budget_idr / 1e9, 2), "ok": False}
    try:
        z = zipfile.ZipFile(r.src_path)
        folder = z.namelist()[0].split("/")[0]
        dst = OUTD + folder
        if not os.path.exists(dst + f"/05_pump/{r.pump_dem}/run_config.yaml"):
            for n in z.namelist():
                if n.startswith(folder + "/cache/") or n.endswith("/"):
                    continue
                z.extract(n, OUTD)
        pd_ = f"{dst}/05_pump/{r.pump_dem}/"
        cfg = yaml.safe_load(open(pd_ + "run_config.yaml", encoding="utf-8"))
        txt = yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True).replace(f"/khg/{folder}", dst)
        cfg = yaml.safe_load(txt)
        cfg["budget"] = BUDGET
        out = pd_ + "run_config_reprice.yaml"
        yaml.safe_dump(cfg, open(out, "w", encoding="utf-8"), sort_keys=False, allow_unicode=True)
        for f in ("budget.csv", "run_report.json", "run_report.md", "budget_sources.csv"):
            if os.path.exists(pd_ + f) and not os.path.exists(pd_ + f.replace(".", "_oldprice.", 1)):
                shutil.copy2(pd_ + f, pd_ + f.replace(".", "_oldprice.", 1))
        p = subprocess.run([PY, "-m", "repeat_pump.cli", "run", "--config", out, "--resume-from", "12"], capture_output=True, text=True,
                           cwd=pd_, timeout=1800)
        rec["log_tail"] = (p.stdout + p.stderr).strip().splitlines()[-3:]
        rep = json.load(open(pd_ + "run_report.json", encoding="utf-8"))
        b = rep.get("budget") or {}
        rec.update(ok=p.returncode == 0 and b.get("primary_block") == "concrete", new_bn=round((b.get("total_idr") or 0) / 1e9, 2),
                   new_low_bn=round((b.get("total_low_idr") or 0) / 1e9, 2), new_high_bn=round((b.get("total_high_idr") or 0) / 1e9, 2),
                   primary_block=b.get("primary_block"), closure=b.get("canal_closure"), folder=folder)
    except Exception as e:  # noqa: BLE001
        rec["err"] = str(e)[:300]
    rec["s"] = round(time.time() - t0)
    done = [d for d in done if d["code"] != r.code] + [rec]
    json.dump(done, open(logf, "w"), indent=1)
    print(r.code, rec.get("ok"), rec.get("old_bn"), "->", rec.get("new_bn"), rec.get("err", "") or rec.get("log_tail", [""])[-1][:150], f"{rec['s']} s", flush=True)
print("DONE", sum(d.get("ok", False) for d in done), "of", len(done))
