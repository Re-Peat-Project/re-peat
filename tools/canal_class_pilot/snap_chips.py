"""Before/after chips of snap_canals.py on the 2 m LiDAR: KLH line (dashed) and moved line (solid).

    python snap_chips.py [--khg 61.02-08.01_mempawah_peniti] [--cls "Kanal Tersier"]
Rows 1-2: moved lines with median offset > 6 m; row 3: lines left in place as not_visible. Writes results/snap_<code>_chips.png
"""
import argparse

import geopandas as gpd
import matplotlib
import numpy as np
import rasterio
from rasterio.windows import from_bounds

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from canal_alignment import DTM, HERE, KHG  # noqa: E402
from canal_alignment_chips import hillshade  # noqa: E402

HALF = 150.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--khg", default="61.02-08.01_mempawah_peniti")
    ap.add_argument("--cls", default="Kanal Tersier")
    a = ap.parse_args()
    code = a.khg.split("_")[0]
    src = rasterio.open(DTM[a.khg])
    folder = KHG / a.khg / "00_inputs"
    new = gpd.read_file(folder / "canals_snapped_lidar2m.gpkg", layer="canals").to_crs(src.crs)
    old = gpd.read_file(folder / "canals.gpkg").to_crs(src.crs)
    c = new[new.KET_KANAL == a.cls]
    picks = [c[(c.snap_flag == "snapped") & (c.snap_offset_median_m > 6)].sample(8, random_state=2),
             c[c.snap_flag == "not_visible"].sample(4, random_state=2)]
    sel = list(picks[0].itertuples()) + list(picks[1].itertuples())
    fig, axs = plt.subplots(3, 4, figsize=(13, 10.5))
    for ax, r in zip(axs.ravel(), sel):
        m = r.geometry.interpolate(0.5, normalized=True)
        ext = (m.x - HALF, m.x + HALF, m.y - HALF, m.y + HALF)
        win = from_bounds(ext[0], ext[2], ext[1], ext[3], src.transform).round_offsets().round_lengths()
        z = src.read(1, window=win, boundless=True, fill_value=np.nan).astype(float)
        z[(z == src.nodata) | (z < -100)] = np.nan
        zf = np.where(np.isnan(z), np.nanmedian(z), z)
        ax.imshow(hillshade(zf, src.res[0]), cmap="gray", extent=ext, vmin=0, vmax=1)
        lo, hi = np.nanpercentile(z, [2, 98])
        ax.imshow(z, cmap="terrain", alpha=0.35, extent=ext, vmin=lo, vmax=hi)
        old.cx[ext[0]:ext[1], ext[2]:ext[3]].plot(ax=ax, color="#ffd700", lw=1.3, ls="--")
        new.cx[ext[0]:ext[1], ext[2]:ext[3]].plot(ax=ax, color="#0050ff", lw=1.3)
        ax.set_xlim(ext[:2]), ax.set_ylim(ext[2:])
        ax.set_xticks([]), ax.set_yticks([])
        ax.set_title(f"{r.snap_flag}: seen {r.snap_seen_share:.0%}, median shift {r.snap_offset_median_m:.0f} m", fontsize=8)
    fig.suptitle(f"{a.khg}, {a.cls}: KLH line (yellow dashed) and line moved onto the 2 m LiDAR trough (blue); 300 m chips.\n"
                 "Rows 1-2: moved more than 6 m; row 3: left in place, no canal seen under at least half of the line", fontsize=10,
                 x=0.01, ha="left")
    fig.tight_layout()
    out = HERE / "results" / f"snap_{code}_chips.png"
    fig.savefig(out, dpi=110)
    print("wrote", out)


if __name__ == "__main__":
    main()
