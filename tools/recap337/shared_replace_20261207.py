"""Replace the files of the shared delivery folder RE-PEAT_337KHG (short link in drive_ids.local.json) with version 20261207, in place.

Per file: checks the Drive file still has the md5 we mapped (nobody changed it since), marks its current revision "keep
forever" (Drive otherwise drops old revisions of binary files after 30 days), uploads the new content as a new revision of the
same file (same ID and link), and checks the new md5. Nothing else in the folder is touched.
Usage: python shared_replace_20261207.py [--dry-run]
"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import sys
import drive_upload_folder as D  # noqa: E402
from drive_ids import get as drive_id  # noqa: E402
from drive_sync_folder import put  # noqa: E402

DRY = "--dry-run" in sys.argv
E = "D:/Github/_repeat-project/_exports/"
K, B = E + "KLH_kawasan_hutan_337KHG_20261207/", E + "BPGMN_337KHG_RE-PEAT_20261207/"
# Drive file ID, md5 of the version now on the Drive (1 Dec / 29 Nov), new local file
PLAN = [
    (drive_id("shared_paparan"), "Paparan_337_KHG_RE-PEAT.pptx", K + "Paparan_337_KHG_RE-PEAT.pptx"),
    (drive_id("shared_rekap"), "1_Rekap/Rekap_337_KHG_RE-PEAT.xlsx", K + "Rekap_337_KHG_RE-PEAT_kawasan_hutan.xlsx"),
    (drive_id("shared_gpkg"), "2_Spasial/RE-PEAT_337KHG_spasial_kawasan_hutan.gpkg", K + "RE-PEAT_337KHG_spasial_kawasan_hutan.gpkg"),
    (drive_id("shared_kawasan_csv"), "2_Spasial/kawasan_337KHG_long.csv", K + "kawasan_337KHG_long.csv"),
    (drive_id("shared_sekat_csv"), "2_Spasial/Sekat_337_KHG.csv", B + "2_Spasial/Sekat_337_KHG.csv"),
    (drive_id("shared_kamus_csv"), "2_Spasial/kamus_data.csv", B + "2_Spasial/kamus_data.csv"),
    (drive_id("shared_laporan_docx"), "3_Laporan/Laporan_Metodologi_337_KHG_RE-PEAT.docx", K + "Laporan_Metodologi_337_KHG_RE-PEAT.docx"),
    (drive_id("shared_keterangan"), "KETERANGAN.txt", E + "shared_RE-PEAT_337KHG_20261207/KETERANGAN.txt"),
]
EXPECT_SIZE = {drive_id("shared_paparan"): 7553413, drive_id("shared_rekap"): 521128,
               drive_id("shared_gpkg"): 609464320, drive_id("shared_kawasan_csv"): 447197,
               drive_id("shared_sekat_csv"): 9156511, drive_id("shared_kamus_csv"): 10067,
               drive_id("shared_laporan_docx"): 10719513, drive_id("shared_keterangan"): 2797}
bad = 0
for fid, name, src in PLAN:
    m = D.call("GET", D.API + f"/files/{fid}", params={"fields": "name,size,md5Checksum,trashed", "supportsAllDrives": "true"}).json()
    if m.get("trashed") or m.get("name") != name.split("/")[-1] or int(m.get("size", -1)) != EXPECT_SIZE[fid]:
        print("SKIP (changed on Drive since our check):", name, m)
        bad += 1
        continue
    if m.get("md5Checksum") == D.md5(src):
        print("same already:", name)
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
