"""Replace the report in the shared folder RE-PEAT_337KHG (3_Laporan) with the 8 Dec 2026 version and add one line to KETERANGAN.txt.

Same method as shared_replace_20261207.py: check the Drive file is still the one we uploaded (md5), keep its current revision
forever, upload the new content as a new revision of the same file (same ID and link), check the new md5.
Usage: python shared_replace_20261208.py [--dry-run]
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drive_upload_folder as D  # noqa: E402
from drive_ids import get as drive_id  # noqa: E402
from drive_sync_folder import put  # noqa: E402

DRY = "--dry-run" in sys.argv
E = "D:/Github/_repeat-project/_exports/"
PLAN = [  # Drive file ID, name, md5 now on the Drive (7 Dec upload), new local file
    (drive_id("shared_laporan_docx"), "Laporan_Metodologi_337_KHG_RE-PEAT.docx", "bac84f7b229d6d776128b8a148bde3ec",
     E + "laporan_337KHG_20261208/Laporan_Metodologi_337_KHG_RE-PEAT.docx"),
    (drive_id("shared_keterangan"), "KETERANGAN.txt", D.md5(E + "shared_RE-PEAT_337KHG_20261207/KETERANGAN.txt"),
     E + "shared_RE-PEAT_337KHG_20261208/KETERANGAN.txt"),
]
bad = 0
for fid, name, old, src in PLAN:
    m = D.call("GET", D.API + f"/files/{fid}", params={"fields": "name,md5Checksum,trashed", "supportsAllDrives": "true"}).json()
    if m.get("trashed") or m.get("name") != name or m.get("md5Checksum") != old:
        print("SKIP (changed on Drive since our upload):", name, m.get("md5Checksum"))
        bad += 1
        continue
    if DRY:
        print("would replace", name, "<-", src.replace(E, ""))
        continue
    revs = D.call("GET", D.API + f"/files/{fid}/revisions", params={"fields": "revisions(id,keepForever)"}).json().get("revisions", [])
    k = D.call("PATCH", D.API + f"/files/{fid}/revisions/{revs[-1]['id']}", json={"keepForever": True}) if revs else None
    ok = put(fid, src)
    print(f"{'ok' if ok else 'MD5 MISMATCH'} {name} | previous version kept forever: {bool(k is not None and k.ok)}", flush=True)
    bad += not ok
print("DONE, problems:", bad)
