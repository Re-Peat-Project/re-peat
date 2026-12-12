"""Chips of the 2 m LiDAR around sampled points of canal_alignment.py, with the KLH canal lines on top: look before trusting the numbers.

    python canal_alignment_chips.py [--khg 61.02-08.01_mempawah_peniti] [--cls "Kanal Tersier"]
Rows: trough found within 6 m / found farther than 6 m / not found (4 random points each, seed 1). Writes results/canal_alignment_<code>_chips.png
"""
import argparse
import os
from pathlib import Path

import geopandas as gpd
import matplotlib
import numpy as np
import pandas as pd
import rasterio
from rasterio.windows import from_bounds

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from canal_alignment import DTM, KHG, HERE  # noqa: E402

HALF = 150.0


def hillshade(z, res, az=315, alt=45):
    gy, gx = np.gradient(z, res)
    slope = np.pi / 2 - np.arctan(np.hypot(gx, gy))
    aspect = np.arctan2(-gx, gy)
    a, b = np.radians(az), np.radians(alt)
    return np.sin(b) * np.sin(slope) + np.cos(b) * np.cos(slope) * np.cos(a - aspect)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--khg", default="61.02-08.01_mempawah_peniti")
    ap.add_argument("--cls", default="Kanal Tersier")
    a = ap.parse_args()
    code = a.khg.split("_")[0]
    df = pd.read_csv(HERE / "results" / f"canal_alignment_{code}.csv")
    df = df[df.cls == a.cls]
    groups = {"trough within 6 m of the line": df[df.found & (df.offset_m <= 6)],
              "trough farther than 6 m": df[df.found & (df.offset_m > 6)],
              "no trough >= 0.3 m": df[~df.found]}
    src = rasterio.open(DTM[a.khg])
    canals = gpd.read_file(KHG / a.khg / "00_inputs" / "canals.gpkg").to_crs(src.crs)
    col = {"Kanal Primer": "#d7191c", "Kanal Sekunder": "#fdae61", "Kanal Tersier": "#2c7bb6"}
    fig, axs = plt.subplots(3, 4, figsize=(13, 10.5))
    for r, (name, g) in enumerate(groups.items()):
        g = g.sample(min(4, len(g)), random_state=1)
        for c in range(4):
            ax = axs[r, c]
            ax.set_xticks([]), ax.set_yticks([])
            if c >= len(g):
                ax.axis("off")
                continue
            p = g.iloc[c]
            win = from_bounds(p.x - HALF, p.y - HALF, p.x + HALF, p.y + HALF, src.transform).round_offsets().round_lengths()
            z = src.read(1, window=win, boundless=True, fill_value=np.nan).astype(float)
            z[(z == src.nodata) | (z < -100)] = np.nan
            ext = (p.x - HALF, p.x + HALF, p.y - HALF, p.y + HALF)
            zf = np.where(np.isnan(z), np.nanmedian(z), z)
            ax.imshow(hillshade(zf, src.res[0]), cmap="gray", extent=ext, vmin=0, vmax=1)
            lo, hi = np.nanpercentile(z, [2, 98])
            ax.imshow(z, cmap="terrain", alpha=0.35, extent=ext, vmin=lo, vmax=hi)
            sub = canals.cx[ext[0]:ext[1], ext[2]:ext[3]]
            for k, s in sub.groupby("KET_KANAL"):
                s.plot(ax=ax, color=col.get(k, "k"), lw=1.2)
            d = np.array([-50, 50])
            ax.plot(p.x - np.sin(p.ang) * d, p.y + np.cos(p.ang) * d, color="magenta", lw=1, ls="--")
            ax.plot(p.x, p.y, "o", ms=5, mfc="none", mec="magenta")
            ax.set_xlim(ext[:2]), ax.set_ylim(ext[2:])
            ax.set_title(f"depth {p.depth_m:.2f} m, offset {p.offset_m:.0f} m", fontsize=8)
            if c == 0:
                ax.set_ylabel(name, fontsize=10)
    fig.suptitle(f"{a.khg}: {a.cls} on the 2 m LiDAR (300 m chips; lines: KLH canal map, red primary, orange secondary, "
                 f"blue tertiary;\nmagenta: the measured transect, 100 m)", fontsize=10, x=0.01, ha="left")
    fig.tight_layout()
    out = HERE / "results" / f"canal_alignment_{code}_chips_{a.cls.split()[-1].lower()}.png"
    fig.savefig(out, dpi=110)
    print("wrote", out)


if __name__ == "__main__":
    main()
