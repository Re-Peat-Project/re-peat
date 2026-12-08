"""Prepare the canonical 337-KHG outputs that are not on the team Drive yet.

For every KHG whose recap figures come from a local folder (a local run, a repriced copy of a Drive run, or the outside-KHG
rerun of rerun_outside_khg.py, whose .yaml/.json get the container paths /khg/<folder> back), zip the
folder in the same layout as the team zips (one root folder named after the KHG folder) into upload/<drive name>.zip.
If the KHG already has a zip on the Drive, the new zip keeps that file's exact name, so it can be uploaded as a new
version of the same Drive file (same link, older version kept in the Drive version history and in zips/).

Writes upload_plan.csv: code, local_folder, zip_name, action (new_version | new_file), drive_file_id, size_mb.
"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _paths import WS, RCLONE  # noqa: E402,F401
from drive_ids import get as drive_id  # noqa: E402
import csv, os, zipfile
from concurrent.futures import ThreadPoolExecutor
import pandas as pd

R = WS + "_data/run337_drive/"
UP = R + "upload/"
os.makedirs(UP, exist_ok=True)

d = pd.read_csv(R + "recap337_final.csv", dtype=str)
inv = list(csv.DictReader(open(R + "inventory.csv", encoding="utf-8")))
by_name = {os.path.basename(r["path"].replace("\\", "/")): r["file_id"] for r in inv}
by_code = {}
for n in by_name:
    by_code.setdefault(n.split("_")[0], []).append(n)
rep = pd.read_csv(R + "reprice_list.csv", dtype=str).set_index("code")
first_upload = ({r["code"]: r["drive_file_id"] for r in csv.DictReader(open(R + "upload_done.csv", encoding="utf-8"))}
                if os.path.exists(R + "upload_done.csv") else {})

plan = []
rer = (pd.read_csv(R + "rerun_outside/rerun_sources.csv", dtype=str).set_index("code")
       if os.path.exists(R + "rerun_outside/rerun_sources.csv") else pd.DataFrame())
for _, r in d[d.src.isin(["local", "reprice", "rerun"])].iterrows():
    folder = r.src_path.replace("\\", "/")
    if r.src == "rerun":       # same Drive file as the run it was made from (rerun_outside_khg.py)
        name = rer.loc[r.code, "zip_name"]
    elif r.src == "reprice":
        name = os.path.basename(rep.loc[r.code, "src_path"].replace("\\", "/"))
    elif r.code in by_code:
        cands = by_code[r.code]
        name = cands[0] if len(cands) == 1 else None
        if name is None:
            raise SystemExit(f"{r.code}: several Drive zips {cands}; choose one")
    else:
        name = os.path.basename(folder) + ".zip"
    fid = by_name.get(name, "") or first_upload.get(r.code, "")   # a file we created on 28 Nov is now replaced in place
    if r.code == "14.08.04":   # two Drive files share this name; the recap used the 11.3 MB one (same size as zips/ copy)
        fid = drive_id("zip_14.08.04")
    plan.append(dict(code=r.code, src=r.src, local_folder=folder, zip_name=name,
                     action="new_version" if fid else "new_file", drive_file_id=fid))


def build(p):
    dst = UP + p["zip_name"]
    if p["src"] == "local" and os.path.exists(dst):       # local-run zips from the first pass are already complete
        p["size_mb"] = round(os.path.getsize(dst) / 1e6, 1)
        return p
    root = os.path.basename(p["local_folder"])
    tmp = dst + ".part"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        seen = set()
        for base, _, files in os.walk(p["local_folder"]):
            for f in sorted(files):
                full = os.path.join(base, f)
                rel = os.path.relpath(full, p["local_folder"]).replace("\\", "/")
                if p["src"] == "rerun" and f.endswith((".yaml", ".json")) and os.path.getsize(full) < 20e6:
                    # the rerun config and state hold this laptop's paths: write the container paths of the team zips
                    t = open(full, encoding="utf-8").read()
                    for k in (p["local_folder"], p["local_folder"].replace("/", "\\"), p["local_folder"].replace("/", "\\\\")):
                        t = t.replace(k, "/khg/" + root)
                    z.writestr(root + "/" + rel, t.encode("utf-8"), zipfile.ZIP_DEFLATED)
                else:
                    z.write(full, root + "/" + rel)
                seen.add(rel)
        # A repriced copy is the same run as the team zip: keep every team file the reprice did not rewrite (caches)
        if p["src"] in ("reprice", "rerun"):
            with zipfile.ZipFile(R + "zips/" + p["zip_name"]) as old:
                oroot = old.namelist()[0].split("/")[0]
                for i in old.infolist():
                    rel = i.filename[len(oroot) + 1:]
                    if i.is_dir() or not rel or rel in seen:
                        continue
                    z.writestr(root + "/" + rel, old.read(i.filename), zipfile.ZIP_DEFLATED)
    os.replace(tmp, dst)
    with zipfile.ZipFile(dst) as z:
        assert z.testzip() is None, dst
    p["size_mb"] = round(os.path.getsize(dst) / 1e6, 1)
    return p


with ThreadPoolExecutor(3) as ex:
    for i, p in enumerate(ex.map(build, plan), 1):
        print(f"{i}/{len(plan)} {p['action']} {p['zip_name']} {p['size_mb']} MB", flush=True)

pd.DataFrame(plan).to_csv(R + "upload_plan.csv", index=False)
print("DONE", len(plan), "zips,", round(sum(p["size_mb"] for p in plan) / 1e3, 1), "GB")
