"""Upload the prepared canonical zips (upload_plan.csv) to the team Drive folder 'Finished Run', touching nothing else.

Uses the Drive API directly with the Earth Engine login (rclone's shared Google app is rate-limited for everyone).
Per KHG:
  new_version: replace the content of the planned Drive file ID in place (same name, ID and link). Checks first that
               the file still has the same name and the same size as our downloaded copy in zips/ (never overwrite a
               teammate's newer upload), and marks the current version "keep forever" so it can always be restored
               from Drive's "Manage versions" (a copy also stays in zips/ on D:).
  new_file:    create the file in the folder, only if no file of that name exists.
After each upload the Drive md5 is compared with the local zip. Results are appended to upload_done.csv.
Usage: python upload_run.py [--dry-run] [--round TAG] [--only CODE ...]   (--only last)
"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _paths import WS, RCLONE  # noqa: E402,F401
from drive_ids import get as drive_id  # noqa: E402
import csv, hashlib, json, os, re, subprocess, sys, time
from datetime import datetime
import pandas as pd
import requests

RC = RCLONE
FOLDER = drive_id("finished_run")
R = WS + "_data/run337_drive/"
API, UPL = "https://www.googleapis.com/drive/v3", "https://www.googleapis.com/upload/drive/v3"
DRY = "--dry-run" in sys.argv
ONLY = sys.argv[sys.argv.index("--only") + 1:] if "--only" in sys.argv else None
CHUNK = 32 * 1024 * 1024
FAILS = [0]
_tok = {}


def token():
    """Access token from the Earth Engine login (danylaksono@ugm.ac.id; includes the Drive scope and its own API quota)."""
    if _tok.get("exp", 0) - time.time() < 300:
        import ee.oauth as o
        c = json.load(open(os.path.expanduser("~/.config/earthengine/credentials")))
        t = requests.post("https://oauth2.googleapis.com/token", data=dict(
            client_id=c.get("client_id", o.CLIENT_ID), client_secret=c.get("client_secret", o.CLIENT_SECRET),
            refresh_token=c["refresh_token"], grant_type="refresh_token"), timeout=60).json()
        _tok.update(v=t["access_token"], exp=time.time() + int(t.get("expires_in", 3600)))
    return _tok["v"]


def call(method, url, retry_on=(403, 429, 500, 502, 503, 504), tries=80, **kw):
    """HTTP call with backoff on rate limits (403/429 rateLimitExceeded) and server errors."""
    extra = kw.pop("headers", {})
    for k in range(tries):
        h = extra | {"Authorization": "Bearer " + token()}
        try:
            r = requests.request(method, url, headers=h, timeout=600, **kw)
        except requests.RequestException as e:
            print("   net error, retry:", str(e)[:100], flush=True)
            time.sleep(min(60, 2 ** min(k, 6)))
            continue
        rate = r.status_code == 429 or (r.status_code == 403 and re.search(r"rate|quota", r.text, re.I))
        if r.status_code in retry_on and (r.status_code != 403 or rate):
            time.sleep(min(60, 2 ** min(k, 6)))
            continue
        return r
    raise RuntimeError(f"gave up {method} {url}")


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def upload(path, file_id=None, name=None):
    size = os.path.getsize(path)
    hdr = {"X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "application/zip"}
    if file_id:
        init = call("PATCH", f"{UPL}/files/{file_id}?uploadType=resumable&supportsAllDrives=true", json={}, headers=hdr)
    else:
        init = call("POST", f"{UPL}/files?uploadType=resumable&supportsAllDrives=true", json={"name": name, "parents": [FOLDER]}, headers=hdr)
    init.raise_for_status()
    sess, off = init.headers["Location"], 0
    with open(path, "rb") as f:
        while off < size:
            f.seek(off)
            data = f.read(CHUNK)
            end = off + len(data) - 1
            r = call("PUT", sess, data=data, headers={"Content-Range": f"bytes {off}-{end}/{size}"}, retry_on=(500, 502, 503, 504))
            if r.status_code in (200, 201):
                return r.json()
            if r.status_code != 308:   # rate-limited or failed chunk: back off, ask the session how much arrived, continue
                FAILS[0] += 1
                time.sleep(min(60, 3 * 2 ** min(FAILS[0] % 6, 5)))
                r = call("PUT", sess, headers={"Content-Range": f"bytes */{size}"}, retry_on=(500, 502, 503, 504))
                if r.status_code in (200, 201):
                    return r.json()
            rng = r.headers.get("Range")
            off = int(rng.split("-")[1]) + 1 if rng else 0
            if r.status_code == 308 and data and off > end:
                FAILS[0] = 0
    raise RuntimeError("upload ended without a final response")


def meta(fid):
    r = call("GET", f"{API}/files/{fid}?fields=id,name,size,md5Checksum,parents,trashed&supportsAllDrives=true")
    return r.json() if r.ok else None


def names_in_folder():
    out, page = [], None
    while True:
        q = {"q": f"'{FOLDER}' in parents and trashed=false", "fields": "nextPageToken,files(id,name,size)", "pageSize": 1000,
             "supportsAllDrives": "true", "includeItemsFromAllDrives": "true"} | ({"pageToken": page} if page else {})
        j = call("GET", f"{API}/files", params=q).json()
        out += j["files"]
        page = j.get("nextPageToken")
        if not page:
            return out


plan = pd.read_csv(R + "upload_plan.csv", dtype=str).fillna("")
# --round TAG: a later round of uploads (20261207: the outside-KHG rerun) keeps its own done list. A file we uploaded in the
# first round (upload_done.csv) is expected on the Drive at that upload's size, not at the size of the downloaded team zip.
ROUND = sys.argv[sys.argv.index("--round") + 1] if "--round" in sys.argv else ""
prev_size = {}
if ROUND and os.path.exists(R + "upload_done.csv"):
    for r in csv.DictReader(open(R + "upload_done.csv", encoding="utf-8")):
        prev_size[r["code"]] = int(r["size"])
done_path = R + (f"upload_done_{ROUND}.csv" if ROUND else "upload_done.csv")
done = set(pd.read_csv(done_path, dtype=str).code) if os.path.exists(done_path) else set()
files = names_in_folder()
print("Drive files:", len(files), "| planned:", len(plan), "| already uploaded:", len(done), flush=True)

new = not os.path.exists(done_path)
f = open(done_path, "a", newline="", encoding="utf-8")
w = csv.writer(f)
if new:
    w.writerow(["code", "zip_name", "action", "drive_file_id", "size", "time"])
todo = [p for _, p in plan.iterrows() if p.code not in done and (ONLY is None or p.code in ONLY)]
for i, p in enumerate(todo, 1):
    src = R + "upload/" + p.zip_name
    tag = f"{i}/{len(todo)} {p.code} {p.zip_name} {os.path.getsize(src) / 1e6:.0f} MB"
    keep = "-"
    if p.action == "new_version":
        m = meta(p.drive_file_id)
        old = R + "zips/" + p.zip_name
        if not m or m.get("trashed") or m["name"] != p.zip_name or FOLDER not in m.get("parents", [FOLDER]):
            print(tag, "SKIP: Drive file missing, renamed or moved", flush=True); continue
        expect = prev_size[p.code] if p.code in prev_size else (os.path.getsize(old) if os.path.exists(old) else None)
        if expect is None or int(m["size"]) != expect:
            print(tag, f"SKIP: Drive copy changed since our last copy ({m['size']} B vs {expect} B)", flush=True); continue
        if DRY:
            print(tag, "would replace", p.drive_file_id, flush=True); continue
        revs = call("GET", f"{API}/files/{p.drive_file_id}/revisions?fields=revisions(id,keepForever)").json().get("revisions", [])
        if revs:
            k = call("PATCH", f"{API}/files/{p.drive_file_id}/revisions/{revs[-1]['id']}", json={"keepForever": True})
            keep = "kept forever" if k.ok else f"keep-forever failed {k.status_code}"
        res = upload(src, file_id=p.drive_file_id)
    else:
        if any(x["name"] == p.zip_name for x in files):
            print(tag, "SKIP: a file of this name already exists", flush=True); continue
        if DRY:
            print(tag, "would create", flush=True); continue
        res = upload(src, name=p.zip_name)
    m = meta(res["id"])
    good = bool(m) and m.get("md5Checksum") == md5(src) and (p.action == "new_file" or m["id"] == p.drive_file_id)
    print(time.strftime("%H:%M"), tag, "ok" if good else "CHECK", p.action, "id=" + res["id"], "| previous version:", keep, flush=True)
    if good:
        w.writerow([p.code, p.zip_name, p.action, res["id"], os.path.getsize(src), time.strftime("%Y-%m-%d %H:%M")])
        f.flush()
print("DONE", flush=True)
