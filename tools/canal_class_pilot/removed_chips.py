"""Look at what snap_canals.py removed as "coincident": were these second canals beside a kept one, or the same canal drawn twice?

    python removed_chips.py [--khg 61.02-08.01_mempawah_peniti]
12 random removed tertiary/secondary lines (>= 150 m), 300 m chips on the 2 m LiDAR: KLH lines yellow dashed, final lines blue,
the removed line red. Writes results/removed_<code>_chips.png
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
    a = ap.parse_args()
    code = a.khg.split("_")[0]
    src = rasterio.open(DTM[a.khg])
    f = KHG / a.khg / "00_inputs/canals_snapped_lidar2m.gpkg"
    rem = gpd.read_file(f, layer="canals_removed").to_crs(src.crs)
    fin = gpd.read_file(f, layer="canals").to_crs(src.crs)
    klh = gpd.read_file(KHG / a.khg / "00_inputs/canals.gpkg").to_crs(src.crs)
    r = rem[(rem.removed == "coincident") & (rem.length >= 150) & (rem.snap_flag != "no_lidar")].sample(12, random_state=5)
    fig, axs = plt.subplots(3, 4, figsize=(13, 10.5))
    for ax, row in zip(axs.ravel(), r.itertuples()):
        m = row.geometry.interpolate(0.5, normalized=True)
        ext = (m.x - HALF, m.x + HALF, m.y - HALF, m.y + HALF)
        win = from_bounds(ext[0], ext[2], ext[1], ext[3], src.transform).round_offsets().round_lengths()
        z = src.read(1, window=win, boundless=True, fill_value=np.nan).astype(float)
        z[(z == src.nodata) | (z < -100)] = np.nan
        zf = np.where(np.isnan(z), np.nanmedian(z), z)
        ax.imshow(hillshade(zf, src.res[0]), cmap="gray", extent=ext, vmin=0, vmax=1)
        lo, hi = np.nanpercentile(z, [2, 98])
        ax.imshow(z, cmap="terrain", alpha=0.35, extent=ext, vmin=lo, vmax=hi)
        gpd.GeoSeries([row.geometry], crs=src.crs).plot(ax=ax, color="red", lw=5, alpha=0.55)
        klh.cx[ext[0]:ext[1], ext[2]:ext[3]].plot(ax=ax, color="#ffd700", lw=1.2, ls="--")
        fin.cx[ext[0]:ext[1], ext[2]:ext[3]].plot(ax=ax, color="#0050ff", lw=1.3)
        ax.set_xlim(ext[:2]), ax.set_ylim(ext[2:])
        ax.set_xticks([]), ax.set_yticks([])
        ax.set_xlabel(""), ax.set_ylabel("")
        ax.set_title(f"{row.KET_KANAL.replace('Kanal ', '')} ({row.snap_flag}), {row.geometry.length:.0f} m removed", fontsize=8)
    fig.suptitle(f"{a.khg}: lines removed because they ended up within 3 m of a kept line (red). Yellow dashed: KLH map; blue: final "
                 "lines.\nA red line on its own trough, away from the blue, would be a real canal lost.", fontsize=10, x=0.01, ha="left")
    fig.tight_layout()
    out = HERE / "results" / f"removed_{code}_chips.png"
    fig.savefig(out, dpi=110)
    print("wrote", out)


if __name__ == "__main__":
    main()
