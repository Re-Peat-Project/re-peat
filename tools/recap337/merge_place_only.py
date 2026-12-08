"""Merge a partial sekat_estimate_place.py run (--only, *_test files) into the full outputs, for the KHG it covered.

Used for the 7 Dec 2026 version: the outside-KHG rerun (rerun_outside_khg.py) changes only the computed sekat of 58 KHG, but
sekat_estimate_place.csv/_items.csv carry each run's full budget (old totals - old estimate + new estimate), so those KHG are
placed again from their new sources and their rows replaced. The estimated points must come out identical (same canals, same
DTM, same IPG units): checked here per KHG; the points file is replaced too if they differ. Backups: *_before_<tag>.
Usage: python merge_place_only.py <backup tag>
"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _paths import WS  # noqa: E402
import shutil, sys
import pandas as pd

R = WS + "_data/run337_drive/"
tag = sys.argv[1]
new = pd.read_csv(R + "sekat_estimate_place_test.csv", dtype={"code": str})
if "error" in new and new.error.notna().any():
    raise SystemExit(f"errors in the partial run: {new[new.error.notna()][['code', 'error']].values.tolist()}")
codes = set(new.code)
old = pd.read_csv(R + "sekat_estimate_place.csv", dtype={"code": str})
o = old.set_index("code").loc[sorted(codes)]
n = new.set_index("code").loc[sorted(codes)]
same_pts = (o.sekat_estimated_new == n.sekat_estimated_new)
print("KHG", len(codes), "| estimated points unchanged:", int(same_pts.sum()), "| budget mid old -> new (Rp miliar):",
      round(o.budget_mid_new.sum() / 1e9, 2), "->", round(n.budget_mid_new.sum() / 1e9, 2))
if not same_pts.all():
    print("estimated points differ:", o[~same_pts].index.tolist())
for f in ("sekat_estimate_place.csv", "sekat_estimate_place_items.csv"):
    b = R + f.replace(".csv", f"_before_{tag}.csv")
    if not _os.path.exists(b):
        shutil.copy2(R + f, b)
m = pd.concat([old[~old.code.isin(codes)], new], ignore_index=True)
m.to_csv(R + "sekat_estimate_place.csv", index=False)
it_old = pd.read_csv(R + "sekat_estimate_place_items.csv", dtype={"code": str})
it_new = pd.read_csv(R + "sekat_estimate_place_items_test.csv", dtype={"code": str})
pd.concat([it_old[~it_old.code.isin(codes)], it_new], ignore_index=True).to_csv(R + "sekat_estimate_place_items.csv", index=False)
if not same_pts.all() and _os.path.exists(R + "sekat_perkiraan_points_test.gpkg"):
    import geopandas as gpd
    b = R + f"sekat_perkiraan_points_before_{tag}.gpkg"
    if not _os.path.exists(b):
        shutil.copy2(R + "sekat_perkiraan_points.gpkg", b)
    p_old = gpd.read_file(R + "sekat_perkiraan_points.gpkg")
    p_new = gpd.read_file(R + "sekat_perkiraan_points_test.gpkg")
    gpd.GeoDataFrame(pd.concat([p_old[~p_old.khg_code.astype(str).isin(codes)], p_new], ignore_index=True), crs=4326).to_file(
        R + "sekat_perkiraan_points.gpkg", layer="sekat_perkiraan", driver="GPKG")
    print("points file merged")
print("rows:", len(old), "->", len(m))
