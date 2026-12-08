"""Zip the KHG work folders that are not yet in the shared Drive folder "Finished Run", one zip per folder, laid out as the
team's zips: <code>_<name>.zip holding the folder <code>_<name>/ at its root.

    python tools/zip_khg_for_drive.py --listing drive_page1.json drive_page2.json [--khg 61.05.16 ...] [--out ../_exports/drive_upload]

--listing takes the Drive folder listing as saved JSON (the Drive connector's search result, {"files": [{"title": ...}]}); a KHG
counts as uploaded when any zip title starts with its code and an underscore. Only folders with a sub-KHG ranking
(04_prioritisation) are zipped. cache/ is left out (regenerable intermediates). Writes <out>/upload_plan.csv with the zip name,
size and sha256 of each zip, the input of the upload. A zip already in <out> with the same entries is not rewritten.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import zipfile
from pathlib import Path

WS = Path(__file__).resolve().parents[2]
SKIP_DIRS = {"cache"}


def uploaded_codes(listings: list[Path]) -> set[str]:
    codes = set()
    for p in listings:
        for f in json.loads(p.read_text(encoding="utf-8")).get("files", []):
            t = f.get("title", "")
            if t.lower().endswith(".zip") and "_" in t:
                codes.add(t.split("_", 1)[0])
    return codes


def files_of(folder: Path):
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not (Path(root) == folder and d in SKIP_DIRS))
        for f in sorted(files):
            yield Path(root) / f


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("--listing", nargs="+", required=True, type=Path)
    ap.add_argument("--khg", nargs="*", help="limit to these codes (without KHG.)")
    ap.add_argument("--khg-root", type=Path, default=WS / "_khg")
    ap.add_argument("--out", type=Path, default=WS / "_exports" / "drive_upload")
    a = ap.parse_args()
    done = uploaded_codes(a.listing)
    folders = [p for p in sorted(a.khg_root.glob("[0-9]*_*")) if p.is_dir() and any((p / "04_prioritisation").rglob("*.csv"))]
    todo = [p for p in folders if p.name.split("_", 1)[0] not in done and (not a.khg or p.name.split("_", 1)[0] in a.khg)]
    a.out.mkdir(parents=True, exist_ok=True)
    rows = []
    for p in todo:
        z = a.out / f"{p.name}.zip"
        members = [(f, f"{p.name}/{f.relative_to(p).as_posix()}") for f in files_of(p)]
        same = False
        if z.is_file():
            try:
                with zipfile.ZipFile(z) as zz:
                    same = sorted(zz.namelist()) == sorted(n for _, n in members)
            except zipfile.BadZipFile:
                same = False
        if not same:
            tmp = z.with_suffix(".zip.part")
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as zz:
                for f, n in members:
                    zz.write(f, n)
            tmp.replace(z)
        rows.append({"zip": z.name, "path": z.as_posix(), "files": len(members), "mb": round(z.stat().st_size / 1e6, 1), "sha256": sha256(z)})
        print(f"{z.name}: {len(members)} files, {rows[-1]['mb']} MB{' (kept)' if same else ''}", flush=True)
    with open(a.out / "upload_plan.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["zip", "path", "files", "mb", "sha256"])
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} zip(s); {len(done)} KHG already in the Drive listing; plan: {a.out / 'upload_plan.csv'}")


if __name__ == "__main__":
    main()
