"""Work list for the team: the KHG of the six target provinces in their division of the 337 KHG, per person, by KLH priority.

    python tools/peer_six_province_list.py [--xlsx "_data/pembagian khg (2).xlsx"] [--me DANY --mine 14.01-05.01 ...] [--take N]

Without --xlsx it reads the newest _data/pembagian khg*.xlsx. KHG marked PROSES are listed first (being worked on), then the
six-province KHG still to start. --take N moves N six-province KHG nobody has started, with water-table stations, from whoever
has the most still to start, to a sheet for --me: one at a time from the current heaviest list, highest priority first.
--mine lists KHG codes already taken (the team's file does not hold --me), so they stay on that sheet when the list is rebuilt
from a newer file; --take then adds N more. --take-from PERSON --last takes from the end of that person's list instead (lowest
priority first, the KHG they are least likely to reach soon, stations or not), skipping KHG under --min-ha and KHG with no DEM
variant the chain can run on (_khg/pipeline_status.csv: delineation n/a for every DEM).

Reads the team's division (sheet 'PEMBAGIAN 337 KHG': Orang, Kode KHG, Provinsi, Ranking prioritas, TMAT columns, PROGRES) and
writes _exports/pembagian_khg_6provinsi.xlsx: one sheet per person with their unfinished KHG in Riau, Jambi, Sumatera Selatan,
Kalimantan Barat, Kalimantan Tengah and Kalimantan Selatan first (by priority rank), then a summary sheet. A KHG counts as in
the six provinces when any of its provinces is one of them. Column 'RE-PEAT' says whether the project's own chain has run
(_khg/pipeline_status.csv: pump done for a DEM) or is under way (a work folder exists), so the team can skip it; the team's
file itself is not changed.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

WS = Path(__file__).resolve().parents[2]
SIX = ["Riau", "Jambi", "Sumatera Selatan", "Kalimantan Barat", "Kalimantan Tengah", "Kalimantan Selatan"]
SHEET = "PEMBAGIAN 337 KHG"


def repeat_status() -> dict[str, str]:
    """KHG code (without 'KHG.') -> 'selesai (<dems>)' or 'sedang berjalan', from the project's work folders."""
    out = {}
    st = WS / "_khg" / "pipeline_status.csv"
    if st.is_file():
        s = pd.read_csv(st, dtype=str)
        done = s[s["pump"].fillna("").str.startswith("done")]
        for code, g in done.groupby("khg"):
            out[code] = f"selesai ({', '.join(sorted(g['dem']))})"
    for d in (WS / "_khg").iterdir():
        code = d.name.split("_")[0]
        if d.is_dir() and code[:1].isdigit() and code not in out:
            out[code] = "sedang berjalan"
    return out


def runnable_dems() -> dict[str, str]:
    """KHG code -> DEM variants the chain can run on ('' when none), from _khg/pipeline_status.csv."""
    st = WS / "_khg" / "pipeline_status.csv"
    if not st.is_file():
        return {}
    s = pd.read_csv(st, dtype=str).fillna("")
    s = s[s["dem"].isin(["lidar", "deltadtm", "demnas"]) & ~s["delineation"].str.startswith("n/a")]
    return s.groupby("khg")["dem"].apply(lambda v: ",".join(v)).to_dict()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("--xlsx", default=None)
    ap.add_argument("--me", default="DANY", help="sheet name for the KHG taken over with --take")
    ap.add_argument("--take", type=int, default=0)
    ap.add_argument("--mine", nargs="*", default=[], help="KHG codes (without KHG.) already assigned to --me")
    ap.add_argument("--take-from", default=None, help="take from this person instead of the heaviest list")
    ap.add_argument("--last", action="store_true", help="take the lowest-priority KHG first (stations not required)")
    ap.add_argument("--min-ha", type=float, default=0, help="with --take: skip KHG smaller than this")
    ap.add_argument("--out", default=str(WS / "_exports" / "pembagian_khg_6provinsi.xlsx"))
    a = ap.parse_args()
    xlsx = a.xlsx or str(max((WS / "_data").glob("pembagian khg*.xlsx"), key=lambda f: f.stat().st_mtime))
    print("reading", xlsx)
    d = pd.read_excel(xlsx, SHEET)
    d = d[d["Kode KHG"].notna()].copy()
    d["code"] = d["Kode KHG"].str.replace("KHG.", "", regex=False).str.strip()
    d["6 provinsi"] = d["Provinsi"].fillna("").map(lambda s: any(p.strip() in SIX for p in s.split(",")))
    prog = d["PROGRES"].fillna("").astype(str).str.strip().str.upper()
    d["selesai"], d["proses"] = prog.eq("SELESAI"), prog.eq("PROSES")
    rs = repeat_status()
    d["RE-PEAT"] = d["code"].map(rs).fillna("")
    d["TMAT total"] = d[["TMAT konsesi", "TMAT masyarakat"]].fillna(0).sum(axis=1).astype(int)
    no_tmat = d["Ada TMAT (pipeline)"].eq(0) if "Ada TMAT (pipeline)" in d else d["TMAT total"].eq(0)
    d["catatan"] = ""
    d.loc[no_tmat, "catatan"] = "tanpa stasiun TMAT: defisit tidak dapat dihitung"
    d["ada TMAT"] = ~no_tmat
    notes = [c for c in d.columns if str(c).startswith("Unnamed")] + [c for c in ("water balance", "hotspot 2026") if c in d]
    d["catatan tim"] = d[notes].apply(lambda r: "; ".join(str(v).strip() for v in r if pd.notna(v) and str(v).strip()), axis=1)
    d["start"] = ~d["selesai"] & ~d["proses"] & d["6 provinsi"] & d["RE-PEAT"].eq("")
    for code in a.mine:                                       # KHG taken earlier keep their place on --me
        hit = d.index[d["code"].eq(code)]
        if hit.empty:
            raise SystemExit(f"--mine {code}: not in {xlsx}")
        was = d.loc[hit[0], "Orang"]
        if was != a.me:
            d.loc[hit[0], "catatan tim"] = f"dari {was}" + (f"; {d.loc[hit[0], 'catatan tim']}" if d.loc[hit[0], "catatan tim"] else "")
            d.loc[hit[0], "Orang"] = a.me
    d["DEM"] = d["code"].map(runnable_dems())
    for _ in range(a.take):                                   # take from the heaviest list (or --take-from) still to start
        ok = d["start"] & d["Orang"].ne(a.me) & d["Luas (ha)"].fillna(0).ge(a.min_ha) & d["DEM"].ne("")
        left = d[ok] if a.last else d[ok & d["ada TMAT"]]
        heavy = a.take_from or d[d["start"] & d["Orang"].ne(a.me)].groupby("Orang").size().idxmax()
        cand = left[left["Orang"].eq(heavy)].sort_values("Ranking prioritas", ascending=not a.last, na_position="first" if a.last else "last")
        if a.last:
            cand = cand[cand["Ranking prioritas"].notna()]                  # unranked KHG are not in KLH's order: left out
        if cand.empty:
            raise SystemExit(f"--take: nothing left to take from {heavy}")
        pick = cand.index[0]
        d.loc[pick, "catatan tim"] = f"dari {heavy}" + (f"; {d.loc[pick, 'catatan tim']}" if d.loc[pick, "catatan tim"] else "")
        d.loc[pick, "Orang"] = a.me
    d["urutan"] = None
    cols = ["urutan", "Kode KHG", "Nama KHG", "Provinsi", "Luas (ha)", "Ranking prioritas", "Tim KLH", "TMAT konsesi",
            "TMAT masyarakat", "DEM", "PROGRES", "RE-PEAT", "catatan", "catatan tim"]
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    summary = []
    with pd.ExcelWriter(out) as xw:
        for person, g in d.groupby("Orang"):
            todo = g[~g["selesai"]]
            busy = todo[todo["proses"]].sort_values("Ranking prioritas", na_position="last")
            todo = todo[~todo["proses"]]
            six = todo[todo["6 provinsi"] & todo["RE-PEAT"].eq("")].sort_values("Ranking prioritas", na_position="last")
            six_rp = todo[todo["6 provinsi"] & todo["RE-PEAT"].ne("")].sort_values("Ranking prioritas", na_position="last")
            rest = todo[~todo["6 provinsi"]].sort_values("Ranking prioritas", na_position="last")
            lst = pd.concat([busy.assign(kelompok="0. sedang dikerjakan (PROSES)"), six.assign(kelompok="1. enam provinsi"), six_rp.assign(kelompok="2. enam provinsi, sudah dijalankan RE-PEAT"),
                             rest.assign(kelompok="3. provinsi lain (ditunda)")])
            lst["urutan"] = range(1, len(lst) + 1)
            lst[["kelompok", *cols]].to_excel(xw, sheet_name=str(person)[:31], index=False)
            summary.append({"Orang": person, "KHG dibagi": len(g), "selesai": int(g["selesai"].sum()), "proses": len(busy),
                            "6 provinsi, belum selesai": len(six) + len(six_rp), "  di antaranya sudah RE-PEAT": len(six_rp),
                            "6 provinsi, untuk dikerjakan": len(six), "  luas (ha)": int(six["Luas (ha)"].sum()),
                            "  tanpa stasiun TMAT": int(six["TMAT total"].eq(0).sum()),
                            "provinsi lain, belum selesai": len(rest)})
        s = pd.DataFrame(summary)
        s.loc[len(s)] = {"Orang": "TOTAL", **{c: s[c].sum() for c in s.columns if c != "Orang"}}
        s.to_excel(xw, sheet_name="ringkasan", index=False)
    print(s.to_string(index=False))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
