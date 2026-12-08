"""Assemble the partner delivery folder from the current outputs.

_exports/BPGMN_337KHG_RE-PEAT_<date>/
  BACA_SAYA.txt
  1_Rekap/Rekap_337_KHG_RE-PEAT.xlsx              (recap337_excel.py --publik)
  2_Spasial/RE-PEAT_337KHG_spasial.gpkg, kamus_data.csv, Sekat_337_KHG.csv
  3_Laporan/Laporan_Metodologi_337_KHG_RE-PEAT.docx  (report/build_report.py), when it exists
Usage: python package.py [--date YYYYMMDD]
"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _paths import WS, RCLONE, VERSION  # noqa: E402,F401
import os, shutil, sys
from pathlib import Path
from datetime import date

D = sys.argv[sys.argv.index("--date") + 1] if "--date" in sys.argv else VERSION
E = WS + "_exports/"
P = E + f"BPGMN_337KHG_RE-PEAT_{D}/"
items = [
    (str(Path(__file__).resolve().parent / "BACA_SAYA.txt"), P + "BACA_SAYA.txt"),
    (E + "bpgm_337/Rekap_337_KHG_RE-PEAT.xlsx", P + "1_Rekap/Rekap_337_KHG_RE-PEAT.xlsx"),
    (E + "bpgm_337/RE-PEAT_337KHG_spasial.gpkg", P + "2_Spasial/RE-PEAT_337KHG_spasial.gpkg"),
    (E + "bpgm_337/kamus_data.csv", P + "2_Spasial/kamus_data.csv"),
    (E + "recap337/sekat_lokasi/Sekat_337_KHG.csv", P + "2_Spasial/Sekat_337_KHG.csv"),
    (E + "bpgm_337/laporan/Laporan_Metodologi_337_KHG_RE-PEAT.docx", P + "3_Laporan/Laporan_Metodologi_337_KHG_RE-PEAT.docx"),
]
for src, dst in items:
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.exists(src):
        shutil.copy2(src, dst)
        print(f"{os.path.getsize(dst) / 1e6:8.1f} MB  {dst[len(P):]}")
    else:
        print(f"   missing  {src}")
print(P)
