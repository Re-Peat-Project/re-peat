"""Do the KLH canal lines sit on the canals the 2 m LiDAR shows? Check before running the block design at 2 m.

Why: repeat-pump cuts the mapped canal lines into the DTM and reads land height beside each canal at 6 m and 10 m from the line
(profiles.bank_offsets_m). On a 2 m DTM a line that is 10-20 m off the real canal digs a false trench beside it, and the bank
points can fall into the real canal. At 25-30 m both effects vanish into one cell, so this was never visible before.

Rule (written before any result, 2026-12-11):
  * Points: up to 400 random points per canal class (KET_KANAL) on the mapped lines inside the KHG and the LiDAR, at least 60 m
    from the line's ends and from any other mapped canal (crossings and parallel neighbours would confuse the trough search).
  * At each point a transect perpendicular to the line, -50..+50 m every 1 m, bilinear on the 2 m DTM, smoothed over 3 m.
    Bank level = median height 20-50 m out on both sides; trough = lowest point within 30 m of the line;
    depth = bank - trough; offset = distance of the trough from the line.
  * A canal is "found" when depth >= 0.3 m. Control: the same measurement at 400 random points >= 150 m from any mapped canal,
    random direction; its "found" share is the false-detection rate and its offsets are what chance gives (flat over 0-30 m).
  * Reported per class: found share (against the control), offset median and share within 4 / 6 / 10 / 20 m of the line.
  * Read: the lines are fit for a 2 m design if, for found troughs, the median offset is <= 4 m and >= 80 % lie within 6 m
    (the inner bank point). Otherwise the design at 2 m needs the lines snapped to the LiDAR troughs first.

    python canal_alignment.py [--khg 61.02-08.01_mempawah_peniti] [--dtm <2 m DTM>] [--n 400]
Writes results/canal_alignment_<code>.csv (one row per point), _summary.csv and .png.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

import geopandas as gpd
import matplotlib
import numpy as np
import pandas as pd
import rasterio
from rasterio.windows import from_bounds
from scipy.ndimage import map_coordinates, uniform_filter1d
from shapely.geometry import Point

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
WS = HERE.parents[2]
KHG = Path(os.environ.get("REPEAT_KHG", WS / "_khg"))
DATA = Path(os.environ.get("REPEAT_DATA", WS / "_data"))
DTM = {"61.02-08.01_mempawah_peniti": DATA / "lidar_team/61.02-08.01_mempawah_peniti/unpacked/mempawah_2mb.tif",
       "15.05-07-10.01_mendahara_batanghari": DATA / "lidar_team/15.05-07-10.01_mendahara_batanghari/unpacked/bhi_2m.tif",
       "14.10.03_pulau_tebing_tinggi": DATA / "lidar_team/14.10.03_pulau_tebing_tinggi/unpacked/tbt_2M.tif",
       "14.10.01_pulau_padang": DATA / "lidar_team/14.10.01_pulau_padang/unpacked/DTM_2mFloat.tif"}
HALF, STEP, SEARCH, BANK, MIN_DEPTH, CLEAR = 50.0, 1.0, 30.0, (20.0, 50.0), 0.3, 60.0
CLASSES = ["Kanal Primer", "Kanal Sekunder", "Kanal Tersier"]


def transect(src, x, y, ang):
    """Heights along -HALF..HALF m perpendicular to direction ang (radians) through (x, y); NaN where no data."""
    d = np.arange(-HALF, HALF + STEP / 2, STEP)
    px, py = x - np.sin(ang) * d, y + np.cos(ang) * d            # normal to the line direction
    pad = HALF + 6
    win = from_bounds(x - pad, y - pad, x + pad, y + pad, src.transform).round_offsets().round_lengths()
    z = src.read(1, window=win, boundless=True, fill_value=np.nan).astype("float64")
    if src.nodata is not None:
        z[z == src.nodata] = np.nan
    z[z < -100] = np.nan
    t = src.window_transform(win)
    col = (px - t.c) / t.a - 0.5
    row = (py - t.f) / t.e - 0.5
    zz = map_coordinates(np.nan_to_num(z, nan=-9999), [row, col], order=1, mode="nearest")
    bad = map_coordinates(np.isnan(z).astype(float), [row, col], order=1, mode="nearest") > 0
    zz[bad] = np.nan
    return d, zz


def measure(src, x, y, ang):
    d, z = transect(src, x, y, ang)
    if np.isnan(z).mean() > 0.2:
        return None
    zs = uniform_filter1d(np.where(np.isnan(z), np.nanmedian(z), z), 3)
    bank = np.nanmedian(z[(np.abs(d) >= BANK[0]) & (np.abs(d) <= BANK[1])])
    inner = np.abs(d) <= SEARCH
    i = np.argmin(np.where(inner, zs, np.inf))
    return dict(bank_m=bank, trough_m=zs[i], depth_m=bank - zs[i], offset_m=abs(d[i]))


def sample_lines(canals, others, khg, cover, n, rng):
    rows = []
    for cls in CLASSES:
        c = canals[canals.KET_KANAL == cls]
        if c.empty:
            continue
        lines = list(c.geometry.explode(index_parts=False))
        lens = np.array([ln.length for ln in lines])
        keep = lens > 2 * CLEAR + 10
        lines, lens = [ln for ln, k in zip(lines, keep) if k], lens[keep]
        got, tries = 0, 0
        while got < n and tries < n * 40 and len(lines):
            tries += 1
            j = rng.choice(len(lines), p=lens / lens.sum())
            ln = lines[j]
            s = rng.uniform(CLEAR, ln.length - CLEAR)
            p = ln.interpolate(s)
            if not (khg.contains(p) and cover.contains(p)):
                continue
            # no other mapped canal within CLEAR m, except the same line
            near = others.sindex.query(p.buffer(CLEAR), predicate="intersects")
            if any(not others.geometry.iloc[k].equals(ln) for k in near):
                continue
            a, b = ln.interpolate(s - 5), ln.interpolate(s + 5)
            rows.append(dict(cls=cls, x=p.x, y=p.y, ang=np.arctan2(b.y - a.y, b.x - a.x)))
            got += 1
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--khg", default="61.02-08.01_mempawah_peniti")
    ap.add_argument("--dtm")
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--canals", help="canal file to check instead of 00_inputs/canals.gpkg (e.g. canals_snapped_lidar2m.gpkg)")
    a = ap.parse_args()
    rng = np.random.default_rng(0)
    path = Path(a.dtm) if a.dtm else DTM[a.khg]
    src = rasterio.open(path)
    khg = gpd.read_file(KHG / a.khg / "00_inputs" / "khg.gpkg").to_crs(src.crs).geometry.union_all()
    cover = khg.intersection(gpd.GeoSeries.from_wkt([f"POLYGON(({src.bounds.left} {src.bounds.bottom},{src.bounds.right} "
                                                    f"{src.bounds.bottom},{src.bounds.right} {src.bounds.top},{src.bounds.left} "
                                                    f"{src.bounds.top},{src.bounds.left} {src.bounds.bottom}))"]).iloc[0])
    cfile = Path(a.canals) if a.canals else KHG / a.khg / "00_inputs" / "canals.gpkg"
    canals = gpd.read_file(cfile, layer="canals" if a.canals else None).to_crs(src.crs)
    canals = canals[canals.geometry.notna() & canals.intersects(khg.buffer(200))]
    others = canals[["geometry"]].explode(index_parts=False).reset_index(drop=True)
    from shapely import prepare
    prepare(khg)
    prepare(cover)
    print(f"{len(canals)} canals, {len(others)} parts; sampling", flush=True)
    pts = sample_lines(canals, others, khg, cover, a.n, rng)
    print(f"{len(pts)} canal points; control", flush=True)
    # control points: far from any mapped canal
    minx, miny, maxx, maxy = cover.bounds
    ctrl, tries = 0, 0
    while ctrl < a.n and tries < a.n * 200:
        tries += 1
        p = Point(rng.uniform(minx, maxx), rng.uniform(miny, maxy))
        if cover.contains(p) and len(others.sindex.query(p, predicate="dwithin", distance=150)) == 0:
            pts.append(dict(cls="control (no mapped canal)", x=p.x, y=p.y, ang=rng.uniform(0, np.pi)))
            ctrl += 1
    out = []
    for i, p in enumerate(pts):
        m = measure(src, p["x"], p["y"], p["ang"])
        if m:
            out.append({**p, **m})
        if i % 200 == 0:
            print(f"{i}/{len(pts)}", flush=True)
    df = pd.DataFrame(out)
    df["found"] = df.depth_m >= MIN_DEPTH
    code = a.khg.split("_")[0] + ("_" + Path(a.canals).stem if a.canals else "")
    res = HERE / "results"
    res.mkdir(exist_ok=True)
    df.to_csv(res / f"canal_alignment_{code}.csv", index=False)
    rows = []
    for cls, g in df.groupby("cls", sort=False):
        f = g[g.found]
        rows.append(dict(cls=cls, points=len(g), found_share=round(g.found.mean(), 3), depth_median_m=round(f.depth_m.median(), 2),
                         offset_median_m=round(f.offset_m.median(), 1),
                         **{f"within_{w}m": round((f.offset_m <= w).mean(), 3) for w in (4, 6, 10, 20)}))
    sm = pd.DataFrame(rows)
    sm["fit_for_2m"] = (sm.offset_median_m <= 4) & (sm.within_6m >= 0.8)
    sm.to_csv(res / f"canal_alignment_{code}_summary.csv", index=False)
    print(sm.to_string(index=False))

    fig, ax = plt.subplots(1, 2, figsize=(12, 4.2))
    bins = np.arange(0, SEARCH + 2, 2)
    for cls, g in df.groupby("cls", sort=False):
        f = g[g.found]
        ax[0].hist(f.offset_m, bins=bins, histtype="step", lw=2, density=True, label=f"{cls} (found {g.found.mean():.0%})")
    ax[0].axvline(6, color="grey", ls=":")
    ax[0].text(6.3, ax[0].get_ylim()[1] * 0.9, "inner bank point (6 m)", color="grey", fontsize=8)
    ax[0].set_xlabel("distance from the mapped line to the lowest point in the LiDAR (m)")
    ax[0].set_ylabel("share of points (density)")
    ax[0].legend(fontsize=8, frameon=False)
    ax[0].set_title("Where is the canal trough, relative to the KLH line?", fontsize=10, loc="left")
    for cls, g in df.groupby("cls", sort=False):
        ax[1].hist(g.depth_m.clip(-0.5, 3), bins=np.arange(-0.5, 3.1, 0.1), histtype="step", lw=2, density=True, label=cls)
    ax[1].axvline(MIN_DEPTH, color="grey", ls=":")
    ax[1].set_xlabel("trough depth below the land 20-50 m away (m)")
    ax[1].set_title("How deep is it?", fontsize=10, loc="left")
    ax[1].legend(fontsize=8, frameon=False)
    for x in ax:
        x.spines[["top", "right"]].set_visible(False)
    fig.suptitle(f"{a.khg}: KLH canal lines vs 2 m LiDAR ({path.name})", fontsize=11, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(res / f"canal_alignment_{code}.png", dpi=150)
    print("wrote", res / f"canal_alignment_{code}.png")


if __name__ == "__main__":
    main()
