"""Refresh recap337_end_to_end_raw.csv for the given KHG codes only (new zips or new local outputs), then rerun classify/final/excel separately."""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _paths import WS, RCLONE  # noqa: E402,F401
import glob, os, sys
import pandas as pd
from recap337_collect import zinfo, W, R

codes = sys.argv[1:]
ovr = pd.read_csv(R + "source_overrides.csv") if os.path.exists(R + "source_overrides.csv") else pd.DataFrame(columns=["code"])
ovr = ovr.set_index("code")
raw = pd.read_csv(R + "recap337_end_to_end_raw.csv")
allsrc = pd.read_csv(R + "recap337_all_sources.csv")
allsrc = allsrc[~allsrc.code.isin(codes)]
rows = []
for c in codes:
    if c in ovr.index:      # owner's choice of run for this KHG (source_overrides.csv, with the reason)
        rows.append(dict(code=c, **zinfo(ovr.loc[c, "src_path"], prefer_dem=ovr.loc[c, "dem"]), override=ovr.loc[c, "reason"]))
        continue
    paths = glob.glob(R + f"zips/{c}_*.zip") + [d for d in glob.glob(W + f"_khg/{c}_*") + glob.glob(R + f"reprice/{c}_*") if os.path.isdir(d)]
    for p in paths:
        rows.append(dict(code=c, **zinfo(p)))
new = pd.DataFrame(rows)
allsrc = pd.concat([allsrc, new], ignore_index=True)
allsrc.to_csv(R + "recap337_all_sources.csv", index=False)
new["has_pump"] = new.st_pump.map(bool)
new["t"] = new.src_time.astype(str)
new["is_reprice"] = new.src.eq("reprice")     # a repriced copy of a Drive run wins over the Drive zip it came from
best = new.sort_values(["code", "has_pump", "is_reprice", "t"], ascending=[True, False, False, False]).drop_duplicates("code")
best["n_sources"] = best.code.map(new.groupby("code").size())
keep = [c for c in raw.columns if c in pd.read_excel(W + "_data/recap337_20261127.xlsx", sheet_name="Rincian 337 KHG", nrows=1).columns] + ["code"]
base = raw[raw.code.isin(codes)][keep]
upd = base.merge(best, on="code", how="left")
raw = pd.concat([raw[~raw.code.isin(codes)], upd], ignore_index=True)
raw.to_csv(R + "recap337_end_to_end_raw.csv", index=False)
print(best[["code", "src", "st_dem", "st_pump", "budget_idr", "sekat_designed", "canal_primer_km", "canal_sekunder_km"]].to_string(index=False))
