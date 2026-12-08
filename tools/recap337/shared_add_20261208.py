"""Add the English report (to 3_Laporan) and the KHG-profile atlas (new folder 4_Profil_KHG) to the shared folder RE-PEAT_337KHG,
and update KETERANGAN.txt in place (previous revision kept forever). Refuses if a file or folder of the same name exists.
Usage: python shared_add_20261208.py [--dry-run]
"""
import glob
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drive_upload_folder as D  # noqa: E402
from drive_ids import get as drive_id  # noqa: E402
from drive_sync_folder import put  # noqa: E402

DRY = "--dry-run" in sys.argv
E = "D:/Github/_repeat-project/_exports/"
ROOT, LAP = drive_id("shared_root"), drive_id("shared_laporan")
KET = (drive_id("shared_keterangan"), E + "shared_RE-PEAT_337KHG_20261208/KETERANGAN.txt")
EN = E + "laporan_337KHG_20261208/Methodology_Report_337_KHG_RE-PEAT_EN.docx"
ATLAS = sorted(glob.glob(E + "atlas_337KHG/RE-PEAT_KHG_profiles_[123]_*.pdf"))
assert len(ATLAS) == 3, ATLAS

if D.children(LAP, os.path.basename(EN)) or D.children(ROOT, "4_Profil_KHG"):
    sys.exit("already exists: not touched")
if DRY:
    print("would upload", EN, "->", "3_Laporan"); [print("would upload", a, "-> 4_Profil_KHG") for a in ATLAS]
    print("would update KETERANGAN.txt"); sys.exit()
bad = 0
bad += not D.upload(LAP, EN)
fid = D.mkdir(ROOT, "4_Profil_KHG")
print("4_Profil_KHG", fid, flush=True)
for a in ATLAS:
    bad += not D.upload(fid, a)
revs = D.call("GET", D.API + f"/files/{KET[0]}/revisions", params={"fields": "revisions(id)"}).json().get("revisions", [])
D.call("PATCH", D.API + f"/files/{KET[0]}/revisions/{revs[-1]['id']}", json={"keepForever": True})
ok = put(KET[0], KET[1]); print("KETERANGAN.txt", "ok" if ok else "MD5 MISMATCH")
bad += not ok
print("DONE, problems:", bad, "| 4_Profil_KHG https://drive.google.com/drive/folders/" + fid)
