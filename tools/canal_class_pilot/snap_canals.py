"""Move the KLH canal lines onto the canal troughs of a 2 m LiDAR DTM, so a 2 m block design reads land beside the real canal.

canal_alignment.py showed (Mempawah-Peniti, 2026-12-11) that many tertiary lines lie on the road or dike beside the canal, 12-21 m
from the channel. This step keeps KLH's canal inventory (every feature, its class and attributes) and only moves the geometry.

Rule (written before any result, 2026-12-11):
  * Stations every 10 m along each line (inside the LiDAR); at each a cross-section -50..+50 m every 1 m (bilinear, smoothed 3 m).
    Relative depth at offset o = median height of the cross-section - height at o.
  * The trough path along the line is the offset sequence o_1..o_n in -30..+30 m (1 m steps) that maximises
        sum_i min(depth_i(o_i), 2)  -  0.1 * |o_i - o_(i-1)|  -  0.005 * |o_i|,     with |o_i - o_(i-1)| <= 5 m
    (Viterbi). A jump costs 0.1 per metre, so the path only leaves a trough for a deeper one that lasts; the small last term
    breaks ties toward the mapped line.
  * A station is "seen" when the depth on the path is >= 0.3 m. A line is moved ("snapped") when >= 50 % of its stations are seen;
    otherwise it keeps its KLH geometry and is flagged "not_visible" (filled, overgrown, or not there). Lines shorter than 30 m or
    with fewer than 3 stations inside the LiDAR keep their geometry ("too_short" / "no_lidar").
  * Connections: an end that touched another canal (<= 2 m) is re-attached to that canal's moved line (see rejoin(); amended
    2026-12-12 after the chips showed straight spurs from the first nearest-point rule), classes processed primary, secondary, tertiary.
    Layer canals_unjoined keeps the moved lines before joining, so `--rejoin-only` redoes only this step.

    python snap_canals.py [--khg 61.02-08.01_mempawah_peniti] [--dtm <2 m DTM>]
Writes $REPEAT_KHG/<folder>/00_inputs/canals_snapped_lidar2m.gpkg (layer canals: KLH attributes + snap_flag, snap_seen_share,
snap_offset_median_m, snap_offset_max_m; layer stations for checking). The KLH canals.gpkg is not touched.
"""
from __future__ import annotations

import argparse
import time

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.windows import from_bounds
from scipy.ndimage import map_coordinates, uniform_filter1d
import shapely
import shapely.ops
from shapely import prepare
from shapely.geometry import LineString, Point
from shapely.ops import nearest_points

from canal_alignment import DTM, KHG

STEP, HALF, MAXO, JUMP, LAM, MU, MIN_DEPTH, SEEN = 10.0, 50.0, 30, 5, 0.1, 0.005, 0.3, 0.5
ORDER = {"Kanal Primer": 0, "Kanal Sekunder": 1, "Kanal Tersier": 2}


def read_box(src, geom, pad):
    x0, y0, x1, y1 = geom.bounds
    win = from_bounds(x0 - pad, y0 - pad, x1 + pad, y1 + pad, src.transform).round_offsets().round_lengths()
    z = src.read(1, window=win, boundless=True, fill_value=np.nan).astype("float32")
    z[(z == src.nodata) | (z < -100)] = np.nan
    return z, src.window_transform(win)


def sample(z, t, xs, ys):
    col, row = (xs - t.c) / t.a - 0.5, (ys - t.f) / t.e - 0.5
    v = map_coordinates(np.nan_to_num(z, nan=-9999), [row, col], order=1, mode="nearest")
    bad = map_coordinates(np.isnan(z).astype("float32"), [row, col], order=1, mode="nearest") > 0
    v = v.astype("float64")
    v[bad] = np.nan
    return v


def viterbi(score):
    """score: stations x offsets (2*MAXO+1). Returns the best offset index per station."""
    n, m = score.shape
    offs = np.arange(-MAXO, MAXO + 1)
    trans = -LAM * np.abs(offs[:, None] - offs[None, :]).astype(float)
    trans[np.abs(offs[:, None] - offs[None, :]) > JUMP] = -np.inf
    prior = -MU * np.abs(offs)
    acc = score[0] + prior
    back = np.zeros((n, m), dtype=np.int16)
    for i in range(1, n):
        cand = acc[:, None] + trans                     # from x to
        back[i] = np.argmax(cand, axis=0)
        acc = cand[back[i], np.arange(m)] + score[i] + prior
    path = np.empty(n, dtype=int)
    path[-1] = int(np.argmax(acc))
    for i in range(n - 1, 0, -1):
        path[i - 1] = back[i, path[i]]
    return path


def snap_line(src, ln: LineString, band=None):
    """band = (lo, hi): allowed offsets in m (used to send a line to its own trough when another line already took the nearer one)."""
    L = ln.length
    if L < 30:
        return None, "too_short", None
    s = np.arange(0, L + 1e-6, STEP)
    s[-1] = min(s[-1], L)
    p = np.array([ln.interpolate(v).coords[0] for v in s])
    a = np.array([ln.interpolate(max(v - 5, 0)).coords[0] for v in s])
    b = np.array([ln.interpolate(min(v + 5, L)).coords[0] for v in s])
    ang = np.arctan2(b[:, 1] - a[:, 1], b[:, 0] - a[:, 0])
    nx, ny = -np.sin(ang), np.cos(ang)                 # unit normal
    d = np.arange(-HALF, HALF + 0.5, 1.0)
    z, t = read_box(src, ln, HALF + 10)
    X = p[:, 0, None] + nx[:, None] * d[None, :]
    Y = p[:, 1, None] + ny[:, None] * d[None, :]
    Z = sample(z, t, X.ravel(), Y.ravel()).reshape(X.shape)
    ok = np.isnan(Z).mean(axis=1) <= 0.2
    if ok.sum() < 3:
        return None, "no_lidar", None
    med = np.nanmedian(Z, axis=1)
    Zf = np.where(np.isnan(Z), med[:, None], Z)
    Zs = uniform_filter1d(Zf, 3, axis=1)
    depth = med[:, None] - Zs                            # positive = below the cross-section median
    inner = np.abs(d) <= MAXO
    depth = depth[:, inner]
    depth[~ok] = 0.0
    score = np.minimum(depth, 2.0)
    if band is not None:
        o_ = np.arange(-MAXO, MAXO + 1)
        score[:, (o_ < band[0]) | (o_ > band[1])] = -5.0
    path = viterbi(score)
    off = (path - MAXO).astype(float)
    dep = depth[np.arange(len(path)), path]
    seen = (dep >= MIN_DEPTH) & ok
    st = pd.DataFrame(dict(x=p[:, 0], y=p[:, 1], offset_m=off, depth_m=dep, seen=seen, lidar=ok))
    if seen[ok].mean() < SEEN:
        return None, "not_visible", st
    q = np.c_[p[:, 0] + nx * off, p[:, 1] + ny * off]
    new = LineString(q).simplify(1.0)
    return new, "snapped", st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--khg", default="61.02-08.01_mempawah_peniti")
    ap.add_argument("--dtm")
    ap.add_argument("--rejoin-only", action="store_true", help="redo only the junctions from layer canals_unjoined")
    a = ap.parse_args()
    src = rasterio.open(a.dtm or DTM[a.khg])
    folder = KHG / a.khg
    if a.rejoin_only:
        rejoin(folder / "00_inputs" / "canals_snapped_lidar2m.gpkg", src.crs)
        return
    khg = gpd.read_file(folder / "00_inputs" / "khg.gpkg").to_crs(src.crs).geometry.union_all()
    raw = gpd.read_file(folder / "00_inputs" / "canals.gpkg")
    crs0 = raw.crs
    c = raw.to_crs(src.crs).explode(index_parts=False).reset_index(drop=True)
    c = c[c.geometry.notna() & ~c.geometry.is_empty & (c.geom_type == "LineString")].copy()
    near = c.intersects(khg.buffer(1000))
    c["snap_flag"] = np.where(near, "", "outside_khg")
    c["snap_seen_share"] = np.nan
    c["snap_offset_median_m"] = np.nan
    c["snap_offset_max_m"] = np.nan
    c["_ord"] = c.KET_KANAL.map(ORDER).fillna(3)
    orig = c.geometry.copy()
    stations = []
    t0 = time.time()
    # exact duplicate KLH lines (many in the canal layer): snap one copy; the copies are dropped in rejoin()
    key = orig.normalize().to_wkb()
    first = ~key.loc[c.sort_values("_ord").index].duplicated()
    first = first.reindex(c.index)
    idx = c.index[near & first]
    print(f"{len(c)} line parts, {near.sum()} near the KHG, {c.geometry[near].length.sum() / 1e3:,.0f} km", flush=True)
    for k, i in enumerate(idx):
        new, flag, st = snap_line(src, c.geometry[i])
        c.at[i, "snap_flag"] = flag
        if st is not None:
            s = st[st.lidar]
            c.at[i, "snap_seen_share"] = round(s.seen.mean(), 3)
            c.at[i, "snap_offset_median_m"] = float(np.median(np.abs(s.offset_m)))
            c.at[i, "snap_offset_max_m"] = float(np.abs(s.offset_m).max())
            stations.append(st.assign(line=i, cls=c.at[i, "KET_KANAL"], flag=flag))
        if new is not None:
            c.at[i, "geometry"] = new
        if k % 1000 == 0:
            print(f"{k}/{len(idx)} lines, {time.time() - t0:.0f} s", flush=True)
    resolve_shared_troughs(src, c, orig, stations)
    out = folder / "00_inputs" / "canals_snapped_lidar2m.gpkg"
    c["orig_wkt"] = orig.to_wkt()
    c.drop(columns="_ord").to_crs(crs0).to_file(out, layer="canals_unjoined")
    if stations:
        st = pd.concat(stations, ignore_index=True)
        gpd.GeoDataFrame(st, geometry=gpd.points_from_xy(st.x, st.y), crs=src.crs).to_crs(crs0).to_file(out, layer="stations")
    rejoin(out, src.crs)
    print("wrote", out, f"in {time.time() - t0:.0f} s")


def _cut_to(ln: LineString, d0: float, d1: float) -> LineString | None:
    """Part of ln between distances d0 and d1 along it."""
    from shapely.ops import substring
    if d1 - d0 < 1:
        return None
    return substring(ln, d0, d1)


def rejoin(out, crs):
    """Junctions: an end of a moved line that touched another canal in the KLH map is joined to that canal's moved line.
    The last TRIM m of the moved line are dropped (the trough search near a junction sees the crossing canal), then the line is
    extended straight along its own direction (last 20 m kept) until it meets the target, up to REACH m; if the moved line already
    crosses the target it is cut there. If neither works, the end is joined to the nearest point only when that is <= SHORT m away;
    otherwise it is left open and counted."""
    from shapely import wkt
    TRIM, REACH, SHORT = 20.0, 60.0, 15.0
    c = gpd.read_file(out, layer="canals_unjoined").to_crs(crs)
    orig = gpd.GeoSeries(c.orig_wkt.map(wkt.loads), crs=crs)
    c["_ord"] = c.KET_KANAL.map(ORDER).fillna(3)
    # 1. exact duplicates: the KLH layer repeats many lines (5,803 of 12,576 in the Mempawah test extent). Stage 2 of repeat-pump
    #    dissolves exact copies, but here a copy would be joined to its twin. Keep one per geometry (highest class, first id).
    key = orig.normalize().to_wkb()
    order = c.sort_values(["_ord"]).index
    dup = key.loc[order].duplicated()
    dup_ids = dup[dup].index
    removed = [c.loc[dup_ids].assign(removed="exact_duplicate")]
    c, orig = c.drop(index=dup_ids), orig.drop(index=dup_ids)
    print(f"exact duplicates removed: {len(dup_ids)}", flush=True)
    c, orig = c.reset_index(drop=True), orig.reset_index(drop=True)
    sidx = orig.sindex
    n = dict(ray=0, cut=0, nearest=0, open=0)
    for i in c.sort_values("_ord").index:
        if c.at[i, "snap_flag"] != "snapped":
            continue
        g = c.at[i, "geometry"].segmentize(10)    # moving an end vertex must not swing a long straight two-vertex line
        for which in ("start", "end"):
            o_end = Point(orig[i].coords[0] if which == "start" else orig[i].coords[-1])
            hits = [j for j in sidx.query(o_end.buffer(2)) if j != i and orig[j].distance(o_end) <= 2]
            if not hits:
                continue
            # continuation: the touch is at an END of the other line (a canal split into parts): join end to end, no trim
            # a continuation leaves the junction in the direction this line arrives (within 30 degrees), same class
            def heading_out(ln, at_start):
                a_, b_ = (ln.interpolate(0), ln.interpolate(min(30, ln.length))) if at_start else \
                    (ln.interpolate(ln.length), ln.interpolate(max(ln.length - 30, 0)))
                return np.arctan2(b_.y - a_.y, b_.x - a_.x)
            h_in = heading_out(orig[i], which == "start") + np.pi        # direction of travel into the junction
            cont = []
            for j in hits:
                if c.at[j, "KET_KANAL"] != c.at[i, "KET_KANAL"]:
                    continue
                for at_start in (True, False):
                    pj = Point(orig[j].coords[0] if at_start else orig[j].coords[-1])
                    if pj.distance(o_end) <= 2:
                        dd = np.angle(np.exp(1j * (heading_out(orig[j], at_start) - h_in)))
                        if abs(dd) < np.radians(30):
                            cont.append(j)
            if cont:
                j = min(cont, key=lambda j: orig[j].distance(o_end))
                tg = c.at[j, "geometry"]
                oj0 = Point(orig[j].coords[0]).distance(o_end) <= 2
                q = Point(tg.coords[0] if oj0 else tg.coords[-1])
                cs = list(g.coords)
                if q.distance(Point(cs[0] if which == "start" else cs[-1])) <= 40:
                    if which == "start":
                        cs[0] = (q.x, q.y)
                    else:
                        cs[-1] = (q.x, q.y)
                    g = LineString(cs)
                    n["continuation"] = n.get("continuation", 0) + 1
                else:
                    n["open"] += 1
                continue
            # T-junction: join only to a canal of the same or a higher class (the lower class is joined to this one later)
            hits = [j for j in hits if c.at[j, "_ord"] <= c.at[i, "_ord"]]
            if not hits:
                continue
            j = min(hits, key=lambda j: (c.at[j, "_ord"], orig[j].distance(o_end)))
            tgt = c.at[j, "geometry"]
            L = g.length
            if L <= TRIM + 5:
                n["open"] += 1
                continue
            core = _cut_to(g, TRIM, L) if which == "start" else _cut_to(g, 0, L - TRIM)
            # already crossing the target near this end? cut there
            x = core.intersection(tgt)
            pts = [q for q in getattr(x, "geoms", [x]) if q.geom_type == "Point"] if not x.is_empty else []
            if pts:
                tip = Point(core.coords[0] if which == "start" else core.coords[-1])
                q = min(pts, key=lambda q: q.distance(tip))
                dq = core.project(q)
                if (dq < 40 if which == "start" else core.length - dq < 40):
                    cut = _cut_to(core, dq, core.length) if which == "start" else _cut_to(core, 0, dq)
                    if cut is not None:
                        g = cut
                        n["cut"] += 1
                        continue
            # ray along the line's own direction
            if which == "start":
                a_, b_ = core.interpolate(min(20, core.length)), Point(core.coords[0])
            else:
                a_, b_ = core.interpolate(max(core.length - 20, 0)), Point(core.coords[-1])
            dx, dy = b_.x - a_.x, b_.y - a_.y
            nrm = (dx * dx + dy * dy) ** 0.5
            joined = False
            if nrm > 0:
                ray = LineString([(b_.x, b_.y), (b_.x + dx / nrm * REACH, b_.y + dy / nrm * REACH)])
                x = ray.intersection(tgt)
                pts = [q for q in getattr(x, "geoms", [x]) if q.geom_type == "Point"] if not x.is_empty else []
                if pts:
                    q = min(pts, key=lambda q: q.distance(b_))
                    cs = list(core.coords)
                    g = LineString([(q.x, q.y)] + cs) if which == "start" else LineString(cs + [(q.x, q.y)])
                    n["ray"] += 1
                    joined = True
            if not joined:
                q = nearest_points(tgt, b_)[0]
                cs = list(core.coords)
                if q.distance(b_) <= SHORT:
                    g = LineString([(q.x, q.y)] + cs) if which == "start" else LineString(cs + [(q.x, q.y)])
                    n["nearest"] += 1
                else:
                    n["open"] += 1                    # left as moved, untrimmed
        c.at[i, "geometry"] = g.simplify(0.5)
    print("junctions:", n, flush=True)
    c, rem = conflate(c)
    removed.append(rem)
    rem = pd.concat(removed)
    if len(rem):
        rem.drop(columns=["_ord", "orig_wkt"], errors="ignore").to_crs(gpd.read_file(out, layer="canals_unjoined", rows=1).crs).to_file(
            out, layer="canals_removed")
    c = c.drop(columns=["_ord", "orig_wkt"])
    c.to_crs(gpd.read_file(out, layer="canals_unjoined", rows=1).crs).to_file(out, layer="canals")
    s = c[c.snap_flag != "outside_khg"]
    s = s.assign(km=s.length / 1e3)
    print(s.pivot_table(index="KET_KANAL", columns="snap_flag", values="km", aggfunc="sum").round(0).fillna(0).to_string())
    print(s[s.snap_flag == "snapped"].groupby("KET_KANAL").snap_offset_median_m.describe(percentiles=[.5, .9]).round(1).to_string())


def resolve_shared_troughs(src, c, orig, stations):
    """Two different KLH lines (>= 6 m apart as drawn) that were both moved into the same trough: often a road with a canal on each
    side, the deeper canal attracting both lines. The line that moved farther is snapped again, allowed only on its own side of the
    taken trough (at least 4 m from it). If it then finds no canal under half of it, it keeps its KLH geometry (not_visible)."""
    sn = c[c.snap_flag == "snapped"]
    tree = sn.sindex
    seen_pairs, n = set(), dict(conflicts=0, resnapped=0, not_visible=0)
    for i in sn.index:
        gi = c.at[i, "geometry"]
        for k in tree.query(gi.buffer(3), predicate="intersects"):
            j = sn.index[k]
            if j == i or (min(i, j), max(i, j)) in seen_pairs:
                continue
            gj = c.at[j, "geometry"]
            short = min(gi.length, gj.length)
            if short < 30 or gi.intersection(gj.buffer(3)).length < 0.5 * short:
                continue
            oi, oj = orig[i], orig[j]
            pts = [oi.interpolate(f, normalized=True) for f in (0.2, 0.4, 0.6, 0.8)] if oi.length <= oj.length else \
                  [oj.interpolate(f, normalized=True) for f in (0.2, 0.4, 0.6, 0.8)]
            other = oj if oi.length <= oj.length else oi
            if np.mean([p.distance(other) for p in pts]) < 6:
                continue                                   # drawn on top of each other: a true duplicate, conflate() handles it
            seen_pairs.add((min(i, j), max(i, j)))
            n["conflicts"] += 1
            loser = i if (c.at[i, "snap_offset_median_m"] or 0) >= (c.at[j, "snap_offset_median_m"] or 0) else j
            st = [s_ for s_ in stations if s_["line"].iloc[0] == loser]
            if not st:
                continue
            o_t = float(np.median(st[0].offset_m))         # where the loser went: the shared trough, in its own frame
            band = (-MAXO, o_t - 4) if o_t > 0 else (o_t + 4, MAXO)
            new, flag, st2 = snap_line(src, orig[loser], band)
            if new is not None:
                c.at[loser, "geometry"] = new
                c.at[loser, "snap_flag"] = "snapped"
                c.at[loser, "snap_offset_median_m"] = float(np.median(np.abs(st2.offset_m)))
                n["resnapped"] += 1
            else:
                c.at[loser, "geometry"] = orig[loser]
                c.at[loser, "snap_flag"] = "not_visible"
                n["not_visible"] += 1
    print("shared troughs:", n, flush=True)


def conflate(c, tol=3.0, min_piece=20.0, snap_tol=5.0):
    """Near-coincident lines: two KLH lines within a few metres of each other (drawn twice, or both moved into the same trough)
    make Stage 2 noding cut the network into thousands of slivers. Lines are accepted in order (class, then longest first); the part of
    a line within tol m of the accepted network is dropped, pieces shorter than min_piece m are dropped, and the ends of what is left
    are snapped onto the accepted network (snap_tol m) so junctions stay connected. Lines left with nothing go to canals_removed."""
    import shapely
    c = c.assign(_len=c.length).sort_values(["_ord", "_len"], ascending=[True, False])
    acc_geoms, keep_rows, removed = [], [], []
    tree_geoms = []
    from shapely.strtree import STRtree
    tree, built = None, 0
    n = dict(kept=0, trimmed=0, removed=0)
    for i, r in c.iterrows():
        g = r.geometry
        if g is None or g.is_empty:
            continue
        if len(tree_geoms) - built > 500 or tree is None:          # rebuild the index now and then
            tree, built = STRtree(tree_geoms) if tree_geoms else None, len(tree_geoms)
        near = [tree_geoms[k] for k in tree.query(g.buffer(tol))] if tree is not None else []
        near += [x for x in tree_geoms[built:] if x.distance(g) <= tol]
        if near:
            net = shapely.union_all(near)
            rest = g.difference(net.buffer(tol, cap_style="flat"))
            parts = [p for p in shapely.get_parts(shapely.line_merge(rest) if rest.geom_type == "MultiLineString" else rest)
                     if p.geom_type == "LineString" and p.length >= min_piece]
            if not parts:
                removed.append(r.drop(labels="_len").to_frame().T.assign(removed="coincident"))
                n["removed"] += 1
                continue
            if sum(p.length for p in parts) < g.length - 1:
                n["trimmed"] += 1
                parts = [shapely.snap(p, net, snap_tol) for p in parts]
                # extend a trimmed end that stops tol m short of the network
                fixed = []
                for p in parts:
                    cs = list(p.coords)
                    for pos in (0, -1):
                        e = shapely.Point(cs[pos])
                        if 0 < e.distance(net) <= tol + snap_tol:
                            q = shapely.ops.nearest_points(net, e)[0]
                            if pos == 0:
                                cs.insert(0, (q.x, q.y))
                            else:
                                cs.append((q.x, q.y))
                    fixed.append(shapely.LineString(cs))
                parts = fixed
            else:
                n["kept"] += 1
        else:
            parts = [g]
            n["kept"] += 1
        for k, p in enumerate(parts):
            row = r.drop(labels="_len").copy()
            row["geometry"] = p
            keep_rows.append(row)
            tree_geoms.append(p)
    print("conflation:", n, flush=True)
    out = gpd.GeoDataFrame(keep_rows, geometry="geometry", crs=c.crs).reset_index(drop=True)
    # dangling ends: an end touching no other line (0.5 m) but within close_m of one is extended to it. The moved lines lose
    # junctions the KLH map had (trims, open rejoin ends); without this the network falls into 3-4x as many pieces.
    close_m = 10.0
    tree = out.sindex
    nd = 0
    geoms = list(out.geometry)
    for i, g in enumerate(geoms):
        cs = list(g.coords)
        changed = False
        for pos in (0, -1):
            e = shapely.Point(cs[pos])
            cand = [k for k in tree.query(e.buffer(close_m)) if k != i]
            if not cand or min(geoms[k].distance(e) for k in cand) <= 0.5:
                continue
            k = min(cand, key=lambda k: geoms[k].distance(e))
            if geoms[k].distance(e) > close_m:                  # the index matches bounding boxes only
                continue
            q = shapely.ops.nearest_points(geoms[k], e)[0]
            if pos == 0:
                cs.insert(0, (q.x, q.y))
            else:
                cs.append((q.x, q.y))
            changed = True
            nd += 1
        if changed:
            geoms[i] = shapely.LineString(cs)
    out["geometry"] = geoms
    print(f"dangling ends joined (<= {close_m} m): {nd}", flush=True)
    rem = pd.concat(removed) if removed else c.iloc[:0]
    return out, gpd.GeoDataFrame(rem, geometry="geometry", crs=c.crs)


if __name__ == "__main__":
    main()
