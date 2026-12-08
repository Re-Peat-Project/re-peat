"""List the Drive folder tree (no download) with gdown; writes the inventory to _data/run337_drive/inventory.csv."""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _paths import WS, RCLONE  # noqa: E402,F401
from drive_ids import get as drive_id  # noqa: E402
import csv, sys
from pathlib import Path
import gdown

URL = "https://drive.google.com/drive/folders/" + drive_id("finished_run")
OUT = Path(WS + "_data/run337_drive")
OUT.mkdir(parents=True, exist_ok=True)
files = gdown.download_folder(url=URL, skip_download=True, quiet=True)
print("files listed:", len(files))
with open(OUT / "inventory.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["file_id", "path"])
    for x in files:
        w.writerow([x.id, x.path])
tops = {}
for x in files:
    t = x.path.replace("\\", "/").split("/")[0]
    tops[t] = tops.get(t, 0) + 1
for k, v in sorted(tops.items())[:60]:
    print(v, k)
print(len(tops), "top-level entries")
