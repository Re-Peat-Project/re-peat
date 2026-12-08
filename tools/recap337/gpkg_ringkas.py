"""OPTIONAL, not part of run_all.py or the delivery (the delivery keeps all canals, decided 28 Nov 2026).

Smaller copy of the national GeoPackage for delivery: the same layers, styles and data dictionary, without tertiary canals.

Tertiary canals (about 383,000 lines) are not used for block design or the budget; they make up most of the file.
Every other layer is unchanged (sub-KHG polygons keep their full detail).
The full file stays at _exports/bpgm_337/RE-PEAT_337KHG_spasial.gpkg.
Writes _exports/bpgm_337/RE-PEAT_337KHG_spasial_ringkas.gpkg.
"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _paths import WS  # noqa: E402
import os, shutil, sqlite3

SRC = WS + "_exports/bpgm_337/RE-PEAT_337KHG_spasial.gpkg"
DST = WS + "_exports/bpgm_337/RE-PEAT_337KHG_spasial_ringkas.gpkg"
shutil.copy2(SRC, DST)
con = sqlite3.connect(DST)
con.enable_load_extension(False)
n0 = con.execute("SELECT count(*) FROM kanal").fetchone()[0]
# GeoPackage R-tree triggers call ST_IsEmpty etc.; drop them for the delete, then rebuild the index
trig = con.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger' AND tbl_name='kanal'").fetchall()
for name, _ in trig:
    con.execute(f'DROP TRIGGER "{name}"')
con.execute("DELETE FROM kanal WHERE kelas_kanal = 'Kanal Tersier'")
n1 = con.execute("SELECT count(*) FROM kanal").fetchone()[0]
rt = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'rtree_kanal_%' AND name NOT LIKE '%\\_%\\_%\\_%' ESCAPE '\\'")]
rt = [r for r in rt if r.count("_") == 2] or ["rtree_kanal_geom"]
geom = rt[0].split("_", 2)[2]
con.execute(f'DELETE FROM "{rt[0]}" WHERE id NOT IN (SELECT fid FROM kanal)')
for name, sql in trig:
    con.execute(sql)
con.execute("UPDATE kamus_data SET keterangan = keterangan || ' Versi ringkas: tanpa kanal tersier (ada di berkas lengkap).' "
            "WHERE lapisan = 'kanal' AND kolom = '(lapisan)'") if con.execute(
    "SELECT count(*) FROM sqlite_master WHERE name='kamus_data'").fetchone()[0] else None
con.execute("UPDATE gpkg_ogr_contents SET feature_count = (SELECT count(*) FROM kanal) WHERE table_name = 'kanal'") \
    if con.execute("SELECT count(*) FROM sqlite_master WHERE name='gpkg_ogr_contents'").fetchone()[0] else None
con.commit()
con.close()

c2 = sqlite3.connect(DST)
c2.execute("VACUUM")
c2.close()
print(f"kanal: {n0} -> {n1} lines | {os.path.getsize(SRC) / 1e6:.0f} MB -> {os.path.getsize(DST) / 1e6:.0f} MB")
