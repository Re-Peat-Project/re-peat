"""Classify the 337 KHG end to end and summarise (reads recap337_end_to_end_raw.csv)."""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _paths import WS, RCLONE  # noqa: E402,F401
import ast, json, re
import pandas as pd

R = WS + "_data/run337_drive/"
d = pd.read_csv(R + "recap337_end_to_end_raw.csv")
L = lambda x: ast.literal_eval(x) if isinstance(x, str) and x.startswith("[") else []
for c in ["st_dem", "st_delineation", "st_prioritisation", "st_pump"]:
    d[c] = d[c].map(L)
d["ps_km"] = d.canal_primer_km.fillna(0) + d.canal_sekunder_km.fillna(0)
d["has_src"] = d.src.notna()
d["has_pump"] = d.st_pump.map(bool)
d["sekat_total"] = d.sekat_designed.fillna(0) + d.sekat_ipg_estimate.fillna(0)
print("sources:", d.src.value_counts(dropna=False).to_dict())
print("pump report:", int(d.has_pump.sum()))
print(pd.crosstab(d.Status, [d.has_src, d.has_pump]).to_string())
print("\nprice versions among pump runs:")
print(d[d.has_pump].groupby(["price_primary_block", "price_canal_closure"], dropna=False).size().to_string())
print("\npump runs with budget 0:", int((d.has_pump & (d.budget_idr.fillna(0) == 0)).sum()))
print("pump DEM:", d.pump_dem.value_counts(dropna=False).to_dict())
print("deficit available:", int(d.st_deficit.fillna(False).astype(bool).sum()))
nop = d[d.has_src & ~d.has_pump]
print("\nwith outputs but no pump report:", len(nop))
print(nop[["code", "Nama KHG", "Status", "ps_km", "canal_tersier_km", "pump_log_last"]].to_string(index=False, max_colwidth=90))
nos = d[~d.has_src]
print("\nno outputs at all:", len(nos))
print(nos[["code", "Nama KHG", "Status", "Keterangan"]].to_string(index=False, max_colwidth=80))
d.to_pickle(R + "recap337.pkl")
