"""Download every zip of _data/run337_drive/inventory.csv into _data/run337_drive/zips/, resumable, 3 at a time; tests each zip."""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _paths import WS, RCLONE  # noqa: E402,F401
import csv, time, zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import gdown

ROOT = Path(WS + "_data/run337_drive")
Z = ROOT / "zips"
Z.mkdir(parents=True, exist_ok=True)
rows = list(csv.DictReader(open(ROOT / "inventory.csv", encoding="utf-8")))


def ok(p):
    try:
        with zipfile.ZipFile(p) as z:
            return z.testzip() is None
    except Exception:  # noqa: BLE001
        return False


def get(r):
    dst = Z / Path(r["path"]).name
    if dst.exists() and ok(dst):
        return "have", dst.name, dst.stat().st_size
    for k in range(4):
        try:
            gdown.download(id=r["file_id"], output=str(dst), quiet=True, resume=True)
            if ok(dst):
                return "ok", dst.name, dst.stat().st_size
            dst.unlink(missing_ok=True)
        except Exception as e:  # noqa: BLE001
            print("retry", dst.name, str(e)[:150], flush=True)
        time.sleep(20 * (k + 1))
    return "FAIL", dst.name, 0


tot = 0
with ThreadPoolExecutor(3) as ex:
    for i, (st, name, size) in enumerate(ex.map(get, rows), 1):
        tot += size
        print(f"{i}/{len(rows)} {st} {name} {size / 1e6:.0f} MB (total {tot / 1e9:.1f} GB)", flush=True)
print("DONE", tot / 1e9, "GB")
