"""False-snap check for snap_canals.py: the same rule on random 300 m straight lines >= 150 m from any mapped canal.

A share "snapped" here is what the rule finds where KLH maps no canal: chance troughs, or unmapped ditches (look at the chips).
    python snap_control.py [--khg 61.02-08.01_mempawah_peniti] [--n 300]
"""
import argparse

import geopandas as gpd
import numpy as np
import rasterio
from shapely.geometry import LineString

from canal_alignment import DTM, KHG
from snap_canals import snap_line


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--khg", default="61.02-08.01_mempawah_peniti")
    ap.add_argument("--n", type=int, default=300)
    a = ap.parse_args()
    rng = np.random.default_rng(0)
    src = rasterio.open(DTM[a.khg])
    khg = gpd.read_file(KHG / a.khg / "00_inputs" / "khg.gpkg").to_crs(src.crs).geometry.union_all()
    c = gpd.read_file(KHG / a.khg / "00_inputs" / "canals.gpkg").to_crs(src.crs).explode(index_parts=False).reset_index(drop=True)
    x0, y0, x1, y1 = khg.bounds
    flags, got, tries = [], 0, 0
    while got < a.n and tries < a.n * 500:
        tries += 1
        x, y, t = rng.uniform(x0, x1), rng.uniform(y0, y1), rng.uniform(0, np.pi)
        ln = LineString([(x, y), (x + 300 * np.cos(t), y + 300 * np.sin(t))])
        if not khg.contains(ln) or len(c.sindex.query(ln, predicate="dwithin", distance=150)):
            continue
        _, flag, st = snap_line(src, ln)
        flags.append(flag)
        got += 1
    f = np.array(flags)
    print(f"{got} control lines: " + ", ".join(f"{k} {np.mean(f == k):.0%}" for k in sorted(set(f))))


if __name__ == "__main__":
    main()
