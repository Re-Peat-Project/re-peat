"""Run the 337-KHG recap chain, in order, from any step.

    .venv/Scripts/python.exe re-peat/tools/recap337/run_all.py --list
    .venv/Scripts/python.exe re-peat/tools/recap337/run_all.py                 # every step from 'collect'
    .venv/Scripts/python.exe re-peat/tools/recap337/run_all.py --from sekat_fix  # after a KHG result changed
    .venv/Scripts/python.exe re-peat/tools/recap337/run_all.py --only excel excel_publik
Drive download and upload are separate (they need the network and a Google login): drive_list.py, drive_download.py,
upload_prepare.py, upload_run.py. One KHG with a new result: recap337_refresh.py <code> then --from classify.
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable
STEPS = [   # name, script and arguments, what it does
    ("collect", ["recap337_collect.py"], "read every KHG result (team zips + local folders) into recap337_end_to_end_raw.csv"),
    ("classify", ["recap337_classify.py"], "stage flags, canal km, sources -> recap337.pkl"),
    ("final", ["recap337_final.py"], "categories, national prioritisation, BPGMN, budget groups -> recap337_final.pkl"),
    ("sekat_fix", ["sekat_estimate_fix.py", "--workers", "2"], "estimated blocks with the 1 km canal slope (per KHG)"),
    ("sekat_place", ["sekat_estimate_place.py", "--workers", "2"], "estimated blocks placed per canal (0.4 m contour cascade) and repriced"),
    ("final2", ["recap337_final.py"], "recap again with the placed estimated blocks"),
    ("locations", ["sekat_locations.py", "--workers", "2"], "computed + estimated block points -> Sekat_337_KHG.gpkg/.csv"),
    ("outside", ["sekat_outside_khg.py"], "sekat terhitung outside their own KHG -> sekat_outside_khg.csv, layer sekat_di_luar_khg"),
    ("final3", ["recap337_final.py"], "recap again without the sekat outside their KHG (count and budget)"),
    ("spatial", ["bpgm_spatial.py", "--workers", "2"], "national GeoPackage RE-PEAT_337KHG_spasial.gpkg"),
    ("kamus", ["bpgm_kamus_style.py"], "data dictionary and QGIS styles in the GeoPackage"),
    ("details", ["recap337_details.py"], "per-KHG water balance, quantities and counts -> recap337_details.csv"),
    ("excel", ["recap337_excel.py"], "internal workbook"),
    ("excel_publik", ["recap337_excel.py", "--publik"], "partner workbook"),
    ("report", ["report/build_report.py"], "methodology report (docx)"),
    ("package", ["package.py"], "delivery folder in _exports/"),
]

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="start")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    names = [s[0] for s in STEPS]
    if a.list:
        for n, cmd, what in STEPS:
            print(f"{n:13s} {' '.join(cmd):45s} {what}")
        sys.exit()
    todo = [s for s in STEPS if (a.only and s[0] in a.only) or (not a.only and names.index(s[0]) >= names.index(a.start or names[0]))]
    for n, cmd, what in todo:
        t = time.time()
        print(f"=== {n}: {what}", flush=True)
        r = subprocess.run([PY, "-W", "ignore", str(HERE / cmd[0])] + cmd[1:], cwd=HERE)
        if r.returncode:
            sys.exit(f"step {n} failed (exit {r.returncode})")
        print(f"    done in {time.time() - t:.0f} s", flush=True)
