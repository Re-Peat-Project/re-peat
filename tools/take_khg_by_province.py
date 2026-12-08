"""Pick KHG to take over from teammates so that whole provinces get finished: provinces with the fewest unfinished KHG first,
N KHG from each person.

    python tools/take_khg_by_province.py [--recap ../_exports/progress_recap.csv] [--take 6] [--people AZKAL FADHIL PUTRI REVI]

Reads the per-KHG recap of tools/progress_recap.py. A KHG is open when it has no run in the Drive or here and its sheet row is
not SELESAI or PROSES. A KHG listed under several provinces counts for each of them, so a province is finished only when every
KHG touching it is done. Provinces are taken in order of open KHG (fewest first, then smallest open area); inside a province,
KHG with no sheet entry come before KHG marked BELUM, then smallest first. A KHG is taken when its owner still has quota.
Prints the picks and which provinces they finish, and writes <recap dir>/take_by_province.csv.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

WS = Path(__file__).resolve().parents[2]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("--recap", type=Path, default=WS / "_exports" / "progress_recap.csv")
    ap.add_argument("--take", type=int, default=6)
    ap.add_argument("--people", nargs="+", default=["AZKAL", "FADHIL", "PUTRI", "REVI"])
    a = ap.parse_args()

    d = pd.read_csv(a.recap, dtype={"code": str}, keep_default_na=False)
    d["area"] = pd.to_numeric(d.area_ha.astype(str).str.replace(",", ""), errors="coerce").fillna(0)
    d["provs"] = d.province.str.split(r"\s*,\s*")
    open_ = d[(d.done.astype(str) == "False") & ~d.sheet_progress.isin(["SELESAI", "PROSES"])
              & ~d.dany_progress.isin(["SELESAI", "PROSES"])].copy()
    rows = open_.explode("provs")
    order = rows.groupby("provs").agg(n=("code", "size"), ha=("area", "sum")).sort_values(["n", "ha"])
    quota = {p: a.take for p in a.people}
    picked: dict[str, str] = {}
    for prov in order.index:
        cand = rows[rows.provs == prov].assign(belum=lambda x: x.sheet_progress == "BELUM").sort_values(["belum", "area"])
        for _, r in cand.iterrows():
            if r.code not in picked and quota.get(r.sheet_person, 0) > 0:
                picked[r.code] = prov
                quota[r.sheet_person] -= 1
        if not any(quota.values()):
            break
    out = open_[open_.code.isin(picked)].copy()
    out["for_province"] = out.code.map(picked)
    out = out.sort_values(["sheet_person", "for_province", "area"])
    left = rows[~rows.code.isin(picked)].groupby("provs").size()
    order["left_after"] = left.reindex(order.index).fillna(0).astype(int)
    out[["code", "name", "province", "area_ha", "sheet_person", "sheet_progress", "for_province"]].to_csv(
        a.recap.parent / "take_by_province.csv", index=False, encoding="utf-8")
    print(out[["code", "name", "province", "area_ha", "sheet_person", "sheet_progress"]].to_string(index=False))
    print("\nOpen KHG per province, before and after:")
    print(order.rename(columns={"n": "open", "ha": "open_ha"}).to_string())
    print("\nQuota left:", quota)


if __name__ == "__main__":
    main()
