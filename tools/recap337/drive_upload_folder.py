"""Upload a local folder as a NEW folder inside a Drive folder (Drive API, Earth Engine login; see upload_run.py).

Refuses if a folder of that name already exists in the parent. Creates subfolders as needed, uploads every file (resumable), checks
each file's Drive md5 against the local file. Never modifies or deletes anything that exists.
Usage: python drive_upload_folder.py <local folder> <parent folder id> [--exclude NAME ...]
"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import hashlib, json, os, re, sys, time
import requests

API, UPL = "https://www.googleapis.com/drive/v3", "https://www.googleapis.com/upload/drive/v3"
CHUNK = 32 * 1024 * 1024
_tok = {}


def token():
    """Access token from the Earth Engine login (as upload_run.py; that module runs on import, so it is not imported)."""
    if _tok.get("exp", 0) - time.time() < 300:
        import ee.oauth as o
        c = json.load(open(os.path.expanduser("~/.config/earthengine/credentials")))
        t = requests.post("https://oauth2.googleapis.com/token", data=dict(
            client_id=c.get("client_id", o.CLIENT_ID), client_secret=c.get("client_secret", o.CLIENT_SECRET),
            refresh_token=c["refresh_token"], grant_type="refresh_token"), timeout=60).json()
        _tok.update(v=t["access_token"], exp=time.time() + int(t.get("expires_in", 3600)), scope=t.get("scope", ""))
    return _tok["v"]


def call(method, url, retry_on=(403, 429, 500, 502, 503, 504), tries=40, **kw):
    extra = kw.pop("headers", {})
    for k in range(tries):
        try:
            r = requests.request(method, url, headers=extra | {"Authorization": "Bearer " + token()}, timeout=600, **kw)
        except requests.RequestException:
            time.sleep(min(60, 2 ** min(k, 6)))
            continue
        rate = r.status_code == 429 or (r.status_code == 403 and re.search(r"rateLimit|userRateLimit|quota", r.text))
        if r.status_code in retry_on and (r.status_code != 403 or rate):
            time.sleep(min(60, 2 ** min(k, 6)))
            continue
        return r
    raise RuntimeError(f"gave up {method} {url}")


def check(r):
    if r.status_code >= 400:
        raise SystemExit(f"{r.status_code}: {r.text[:600]}")

FOLDER_MIME = "application/vnd.google-apps.folder"


def children(pid, name=None):
    q = f"'{pid}' in parents and trashed=false" + (f" and name='{name}'" if name else "")
    r = call("GET", API + "/files", params={"q": q, "fields": "files(id,name,mimeType)", "supportsAllDrives": "true",
                                             "includeItemsFromAllDrives": "true", "pageSize": 1000})
    check(r)
    return r.json()["files"]


def mkdir(pid, name):
    r = call("POST", API + "/files", params={"supportsAllDrives": "true", "fields": "id"},
             json={"name": name, "mimeType": FOLDER_MIME, "parents": [pid]})
    check(r)
    return r.json()["id"]


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def upload(pid, path):
    size = os.path.getsize(path)
    r = call("POST", UPL + "/files", params={"uploadType": "resumable", "supportsAllDrives": "true"},
             headers={"X-Upload-Content-Length": str(size), "Content-Type": "application/json; charset=UTF-8"},
             json={"name": os.path.basename(path), "parents": [pid]})
    check(r)
    url = r.headers["Location"]
    with open(path, "rb") as f:
        off = 0
        while True:
            chunk = f.read(CHUNK)
            end = off + len(chunk) - 1
            h = {"Content-Length": str(len(chunk))}
            if size:
                h["Content-Range"] = f"bytes {off}-{end}/{size}"
            r = call("PUT", url, headers=h, data=chunk, retry_on=(429, 500, 502, 503, 504))
            if r.status_code in (200, 201):
                fid = r.json()["id"]
                break
            if r.status_code != 308:
                raise RuntimeError(f"upload {path}: {r.status_code} {r.text[:200]}")
            off = end + 1
    m = call("GET", API + f"/files/{fid}", params={"fields": "md5Checksum,size", "supportsAllDrives": "true"}).json()
    ok = m.get("md5Checksum") == md5(path)
    print(f"  {'ok ' if ok else 'MD5 MISMATCH'} {size / 1e6:8.1f} MB  {path}", flush=True)
    return ok


def main():
    local, parent = sys.argv[1].rstrip("/\\"), sys.argv[2]
    excl = set(sys.argv[sys.argv.index("--exclude") + 1:]) if "--exclude" in sys.argv else set()
    name = os.path.basename(local)
    if "--check" in sys.argv:
        token()
        print("scopes:", _tok.get("scope"))
        r = call("GET", API + f"/files/{parent}", params={"fields": "name,capabilities(canAddChildren,canEdit),owners(emailAddress)", "supportsAllDrives": "true"})
        print(r.status_code, r.text[:500])
        return
    if children(parent, name):
        sys.exit(f"'{name}' already exists in {parent}: not touched")
    root = mkdir(parent, name)
    ids, bad = {local: root}, 0
    for d, subs, files in os.walk(local):
        subs[:] = sorted(s for s in subs if s not in excl)
        for s in subs:
            ids[os.path.join(d, s)] = mkdir(ids[d], s)
        for fn in sorted(files):
            if fn not in excl:
                bad += not upload(ids[d], os.path.join(d, fn))
    print(json.dumps({"folder": name, "id": root, "link": f"https://drive.google.com/drive/folders/{root}", "md5_mismatch": bad}))


if __name__ == "__main__":
    main()
