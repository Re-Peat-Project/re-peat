"""Bring a Drive folder made by drive_upload_folder.py up to date with its local folder: files whose md5 differs get their new
content uploaded in place (same file ID and link); missing ones are created. Touches only files inside that folder tree.
Usage: python drive_sync_folder.py <local folder> <drive folder id> [--exclude NAME ...] [--dry-run]
"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import os, sys
import drive_upload_folder as D  # noqa: E402


def files_in(fid):
    r = D.call("GET", D.API + "/files", params={"q": f"'{fid}' in parents and trashed=false", "pageSize": 1000,
                                                 "fields": "files(id,name,mimeType,md5Checksum)", "supportsAllDrives": "true"})
    D.check(r)
    return r.json()["files"]


def put(fid, path):
    size = os.path.getsize(path)
    r = D.call("PATCH", D.UPL + f"/files/{fid}", params={"uploadType": "resumable", "supportsAllDrives": "true"},
               headers={"X-Upload-Content-Length": str(size), "Content-Type": "application/json; charset=UTF-8"}, json={})
    D.check(r)
    url = r.headers["Location"]
    with open(path, "rb") as f:
        off = 0
        while True:
            chunk = f.read(D.CHUNK)
            end = off + len(chunk) - 1
            h = {"Content-Length": str(len(chunk))}
            if size:
                h["Content-Range"] = f"bytes {off}-{end}/{size}"
            r = D.call("PUT", url, headers=h, data=chunk, retry_on=(429, 500, 502, 503, 504))
            if r.status_code in (200, 201):
                break
            if r.status_code != 308:
                raise RuntimeError(f"{path}: {r.status_code} {r.text[:200]}")
            off = end + 1
    m = D.call("GET", D.API + f"/files/{fid}", params={"fields": "md5Checksum", "supportsAllDrives": "true"}).json()
    return m.get("md5Checksum") == D.md5(path)


def sync(local, fid, excl, dry, stats):
    remote = {f["name"]: f for f in files_in(fid)}
    for n in sorted(os.listdir(local)):
        if n in excl:
            continue
        p = os.path.join(local, n)
        f = remote.get(n)
        if os.path.isdir(p):
            sub = f["id"] if f else (None if dry else D.mkdir(fid, n))
            if sub:
                sync(p, sub, excl, dry, stats)
            continue
        if f and f.get("md5Checksum") == D.md5(p):
            stats["same"] += 1
            continue
        what = "update" if f else "create"
        if dry:
            print("would", what, p)
            stats[what] += 1
            continue
        ok = put(f["id"], p) if f else D.upload(fid, p)
        print(f"  {what} {'ok' if ok else 'MD5 MISMATCH'} {os.path.getsize(p) / 1e6:.1f} MB {p}", flush=True)
        stats[what] += 1
        stats["bad"] += not ok


if __name__ == "__main__":
    a = sys.argv[1:]
    dry = "--dry-run" in a
    excl = set(a[a.index("--exclude") + 1:]) - {"--dry-run"} if "--exclude" in a else set()
    st = {"same": 0, "update": 0, "create": 0, "bad": 0}
    sync(a[0].rstrip("/\\"), a[1], excl, dry, st)
    print(st)
