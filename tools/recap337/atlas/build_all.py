"""Build the whole KHG profile atlas: national figures, then one PDF volume per island group.

    python build_all.py            (run basemap.py and khg_figs.py for all 337 KHG first)
Volumes: Sumatera (codes 1x), Kalimantan (6x), Sulawesi and Papua (7x, 9x). Each volume has the cover, how to read, the national
page and its own index. Output: _exports/atlas_337KHG/RE-PEAT_KHG_profiles_<n>_<volume>.pdf
"""
import os, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import WS, GPKG  # noqa: E402

VOLS = [("1_Sumatera", "Volume 1: Sumatera and Riau Islands", ("1", "2")), ("2_Kalimantan", "Volume 2: Kalimantan", ("6",)),
        ("3_Sulawesi_Papua", "Volume 3: Sulawesi and Papua", ("7", "9"))]
PY = sys.executable
H = os.path.dirname(os.path.abspath(__file__))

if __name__ == "__main__":
    import pyogrio
    codes = list(pyogrio.read_dataframe(GPKG, layer="khg_337", read_geometry=False).khg_code)
    subprocess.run([PY, "-W", "ignore", H + "/national_figs.py"], check=True)
    seen = set()
    for tag, title, pre in VOLS:
        cs = [c for c in codes if c[0] in pre]
        seen |= set(cs)
        out = WS + f"_exports/atlas_337KHG/RE-PEAT_KHG_profiles_{tag}.pdf"
        subprocess.run([PY, "-W", "ignore", H + "/build_pdf.py", "--codes", *cs, "--volume", title, "--out", out], check=True)
    left = sorted(set(codes) - seen)
    print("KHG in no volume:", left)
