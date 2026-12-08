"""Paths shared by the recap337 scripts.

WS is the workspace root (the folder holding re-peat/, repeat-*/, _data/, _khg/, _exports/). By default it is three levels
above this file (re-peat/tools/recap337/_paths.py); set REPEAT_WORKSPACE to run against another copy of the workspace.
RCLONE is only used by upload_run.py to refresh nothing now (uploads use the Earth Engine login); kept for drive tools.
"""
import os
from pathlib import Path

WS = (os.environ.get("REPEAT_WORKSPACE") or str(Path(__file__).resolve().parents[3])).replace("\\", "/").rstrip("/") + "/"
RCLONE = os.environ.get("RCLONE", "rclone")

# Version of the partner deliverables. A new version writes new dated folders; delivered folders are never overwritten.
#   20261129  BPGMN package;  20261201  KLH forest-area package
#   20261206  sekat terhitung outside their own KHG removed (sekat_outside_khg.py)
#   20261207  the 58 KHG concerned rerun by repeat-pump with sekat.outside_khg: separate (rerun_outside_khg.py)
VERSION = os.environ.get("RECAP_VERSION", "20261207")
_BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]
VERSION_TEXT = f"{int(VERSION[6:])} {_BULAN[int(VERSION[4:6]) - 1]} {VERSION[:4]}"     # "7 Desember 2026"
PKG = WS + f"_exports/BPGMN_337KHG_RE-PEAT_{VERSION}/"
PKG_GPKG = PKG + "2_Spasial/RE-PEAT_337KHG_spasial.gpkg"
KLH = WS + f"_exports/KLH_kawasan_hutan_337KHG_{VERSION}/"
KLH_BASE = KLH + f"_sumber/Rekap_337_KHG_edit_Dany_{VERSION}.xlsx"   # internal recap in the owner's sheet order (his only edit of 1 Dec)
