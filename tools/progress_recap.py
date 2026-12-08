"""Recap of the 337-KHG work list: the team sheet's progress against the run zips in the Drive folder "Finished Run" and
the work folders in _khg.

    python tools/progress_recap.py --sheet ../_exports/pembagian_khg_tim_<date>.xlsx --listing <drive json pages> \
        [--mine ../_exports/pembagian_khg_6provinsi.xlsx] [--out ../_exports/progress_recap]

--sheet is the team sheet "pembagian khg" exported as xlsx (tab "PEMBAGIAN 337 KHG"). --listing takes the Drive folder
listing as saved JSON ({"files": [{"title": ...}]}); a KHG is in the Drive when a zip title starts with its code and an
underscore. --mine is the local work list whose DANY tab holds the KHG taken here. Writes <out>.csv (one row per KHG) and
<out>.md (counts by province and the mismatches between the sheet, the Drive and the local runs).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

WS = Path(__file__).resolve().parents[2]
SIX = ["Riau", "Jambi", "Sumatera Selatan", "Kalimantan Barat", "Kalimantan Tengah", "Kalimantan Selatan"]


def drive_codes(pages: list[Path]) -> set[str]:
    out = set()
    for p in pages:
        for f in json.loads(p.read_text(encoding="utf-8")).get("files", []):
            t = f.get("title", "")
            if t.lower().endswith(".zip") and "_" in t:
                out.add(t.split("_", 1)[0])
    return out


def local_state(root: Path) -> dict[str, dict]:
    st = {}
    for p in root.glob("[0-9]*_*"):
        if not p.is_dir():
            continue
        st[p.name.split("_", 1)[0]] = {
            "folder": p.name,
            "ranking": any((p / "04_prioritisation").rglob("*.csv")),
            "pump": any((p / "05_pump").glob("*/run_report.json")) or (p / "05_pump" / "run_report.json").is_file(),
        }
    return st


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("--sheet", required=True, type=Path)
    ap.add_argument("--listing", nargs="+", required=True, type=Path)
    ap.add_argument("--mine", type=Path, default=WS / "_exports" / "pembagian_khg_6provinsi.xlsx")
    ap.add_argument("--khg-root", type=Path, default=WS / "_khg")
    ap.add_argument("--upload-dir", type=Path, default=WS / "_exports" / "drive_upload")
    ap.add_argument("--out", type=Path, default=WS / "_exports" / "progress_recap")
    a = ap.parse_args()

    t = pd.read_excel(a.sheet, sheet_name="PEMBAGIAN 337 KHG")
    t = t[t["Kode KHG"].astype(str).str.startswith("KHG.")].copy()
    note_cols = [c for c in t.columns[14:]]
    t["code"] = t["Kode KHG"].str.removeprefix("KHG.")
    t["sheet_note"] = t[note_cols].apply(lambda r: "; ".join(str(v) for v in r if pd.notna(v)), axis=1)
    # rows added under DANY for KHG taken over from a teammate: a second status for a KHG already listed
    dany = t[t["Orang"] == "DANY"].drop_duplicates("code").set_index("code")["PROGRES"].fillna("")
    t = t[t["Orang"] != "DANY"].drop_duplicates("code")
    mine = set(dany.index)
    if a.mine.is_file():
        mine |= set(pd.read_excel(a.mine, sheet_name="DANY")["Kode KHG"].astype(str).str.removeprefix("KHG."))
    drv = drive_codes(a.listing)
    loc = local_state(a.khg_root)
    up = a.upload_dir
    uploaded = set()
    if (up / "uploaded.csv").is_file():
        uploaded = {z.split("_", 1)[0] for z in pd.read_csv(up / "uploaded.csv", header=None)[0]}
    pending = {z.name.split("_", 1)[0] for z in up.glob("*.zip")}

    rows = []
    for _, r in t.iterrows():
        c, L = r["code"], loc.get(r["code"], {})
        rows.append({
            "code": c, "name": r["Nama KHG"], "province": r["Provinsi"], "area_ha": r["Luas (ha)"],
            "six_provinces": any(p in str(r["Provinsi"]) for p in SIX),
            "sheet_person": r["Orang"], "sheet_progress": r["PROGRES"] if pd.notna(r["PROGRES"]) else "", "sheet_note": r["sheet_note"],
            "taken_by_dany": c in mine, "dany_progress": dany.get(c, ""), "in_drive": c in drv,
            "local_ranking": bool(L.get("ranking")), "local_pump": bool(L.get("pump")),
            "our_zip": "uploaded" if c in uploaded else ("pending" if c in pending else ""),
        })
    d = pd.DataFrame(rows)
    d["done"] = d.in_drive | d.local_ranking
    d["sheet_selesai"] = (d.sheet_progress == "SELESAI") | (d.dany_progress == "SELESAI")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    d.to_csv(a.out.with_suffix(".csv"), index=False, encoding="utf-8")

    sel = lambda m: d.loc[m, ["code", "name", "province", "sheet_person", "sheet_progress", "dany_progress"]]
    checks = {
        "Sheet says SELESAI, no zip in the Drive and no local run": sel(d.sheet_selesai & ~d.done),
        "Done (Drive or local run), not SELESAI in any row of the sheet": sel(d.done & ~d.sheet_selesai),
        "Run here, DANY row not SELESAI": sel(d.local_ranking & d.taken_by_dany & (d.dany_progress != "SELESAI")),
        "Run here, not in the Drive": sel(d.local_ranking & ~d.in_drive),
        "Our zip waiting for upload, already in the Drive (do not upload)": sel((d.our_zip == "pending") & d.in_drive),
        "Our local run done, not in the Drive and no zip": sel(d.local_ranking & ~d.in_drive & (d.our_zip == "")),
        "Taken by DANY, no local run and not in the Drive": sel(d.taken_by_dany & ~d.done),
    }
    six = d[d.six_provinces].copy()
    six["prov"] = six.province.map(lambda s: next((p for p in SIX if p in str(s)), s))
    byp = six.groupby("prov").agg(khg=("code", "size"), done=("done", "sum"), in_drive=("in_drive", "sum"),
                                  ours_local=("local_ranking", "sum"), sheet_selesai=("sheet_selesai", "sum"))
    byp["remaining"] = byp.khg - byp.done
    lines = [f"# Progress recap, 337 KHG", "",
             f"Sources: team sheet `{a.sheet.name}`, Drive listing ({len(drv)} KHG codes), `_khg` work folders.", "",
             f"All 337: {int(d.done.sum())} done (Drive or local ranking), {int(d.in_drive.sum())} in the Drive, "
             f"{int(d.sheet_selesai.sum())} marked SELESAI on the sheet (own row or DANY row).", "",
             "## Six provinces", "", byp.reset_index().to_markdown(index=False), ""]
    for k, v in checks.items():
        lines += [f"## {k} ({len(v)})", ""] + ([v.to_markdown(index=False), ""] if len(v) else ["None.", ""])
    other = sorted(drv - set(d.code))
    lines += [f"## Drive zips whose code is not in the 337 list ({len(other)})", "", ", ".join(other) or "None.", ""]
    a.out.with_suffix(".md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
