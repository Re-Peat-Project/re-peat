"""Topology check of a canal layer the way repeat-pump Stage 2 sees it: shapely noding (unary_union) of the lines inside the
test extent (the clipped canals of the lidar2m_test runs), with the classes of setting S2. Prints pieces, short pieces, crossings
between different lines, self-crossings and near-coincident length (one line within 3 m of another over >= 30 m).

    python topo_check.py <canals.gpkg> [layer]
"""
import sys

import geopandas as gpd
import numpy as np
import shapely

EXT = "D:/Github/_repeat-project/_khg/61.02-08.01_mempawah_peniti/05_pump/canal_pilot/lidar2m_test/lidar2m_klh/mempawah_peniti.gpkg"


def check(path, layer=None, crs=32649, verbose=True):
    ext = gpd.read_file(EXT, layer="inputs_clipped_canals").to_crs(crs).total_bounds
    box = shapely.box(*ext)
    c = gpd.read_file(path, layer=layer).to_crs(crs)
    c = c[c.intersects(box)].explode(index_parts=False).reset_index(drop=True)
    c["geometry"] = c.geometry.intersection(box)
    c = c[~c.geometry.is_empty & c.geom_type.isin(["LineString"])].reset_index(drop=True)
    lines = list(c.geometry)
    noded = [g for g in shapely.get_parts(shapely.unary_union(lines)) if g.geom_type == "LineString" and g.length > 0]
    L = np.array([g.length for g in noded])
    selfx = int((~c.geometry.is_simple).sum())
    # connected components of the noded network (endpoints rounded to 1 m), and their length
    par = {}

    def f(a):
        while par.setdefault(a, a) != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for g in noded:
        a = tuple(np.round(g.coords[0], 0)); b = tuple(np.round(g.coords[-1], 0))
        par[f(a)] = f(b)
    comp = {}
    for g in noded:
        r_ = f(tuple(np.round(g.coords[0], 0)))
        comp[r_] = comp.get(r_, 0) + g.length
    cl = np.array(sorted(comp.values(), reverse=True))
    # near-coincident stretches between different lines
    sidx = c.sindex
    co_len, pairs = 0.0, 0
    for i, g in enumerate(lines):
        for j in sidx.query(g.buffer(3), predicate="intersects"):
            if j <= i:
                continue
            s = g.intersection(lines[j].buffer(3)).length
            if s >= 30:
                co_len += s
                pairs += 1
    r = dict(lines=len(lines), km=round(sum(x.length for x in lines) / 1e3), pieces=len(noded), pieces_per_line=round(len(noded) / len(lines), 2),
             short_lt5m=int((L < 5).sum()), self_crossing=selfx, coincident_pairs=pairs, coincident_km=round(co_len / 1e3, 1),
             components=len(cl), largest_component_share=round(cl[0] / cl.sum(), 3), km_in_components_lt1km=round(cl[cl < 1000].sum() / 1e3))
    if verbose:
        print(path.split("/")[-1], layer or "", r)
    return r


if __name__ == "__main__":
    check(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
