"""Figures for the 2 m LiDAR test on Mempawah-Peniti: a map, cross-sections and a long profile.

    python figures_lidar2m.py
Writes results/fig_lidar2m_map.png, fig_lidar2m_transects.png, fig_lidar2m_longprofile.png
"""
import glob

import geopandas as gpd
import matplotlib
import numpy as np
import rasterio
from rasterio.windows import from_bounds
from scipy.ndimage import map_coordinates

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from canal_alignment import DTM, HERE, KHG  # noqa: E402
from canal_alignment_chips import hillshade  # noqa: E402

K = "61.02-08.01_mempawah_peniti"
RUNS = KHG / K / "05_pump/canal_pilot/lidar2m_test"
I = KHG / K / "00_inputs"
DELTA = KHG / K / "01_dem/processed/deltadtm/dtm_smooth.tif"
OUT = HERE / "results"
CRS = 32649
COL = {"Kanal Primer": "#c51b7d", "Kanal Sekunder": "#f1a340", "Kanal Tersier": "#2166ac"}
plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False})


def blocks(run):
    gp = glob.glob(str(RUNS / run / "*.gpkg"))[0]
    return gpd.read_file(gp, layer="sekat_proposed").to_crs(CRS)


def sample(src, xs, ys):
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    pad = 40
    win = from_bounds(xs.min() - pad, ys.min() - pad, xs.max() + pad, ys.max() + pad, src.transform).round_offsets().round_lengths()
    z = src.read(1, window=win, boundless=True, fill_value=np.nan).astype(float)
    if src.nodata is not None:
        z[z == src.nodata] = np.nan
    z[z < -100] = np.nan
    t = src.window_transform(win)
    col, row = (xs - t.c) / t.a - 0.5, (ys - t.f) / t.e - 0.5
    v = map_coordinates(np.nan_to_num(z, nan=-9999), [row, col], order=1, mode="nearest")
    v[v < -100] = np.nan
    return v


def main():
    lid = rasterio.open(DTM[K])
    dl = rasterio.open(DELTA)
    klh = gpd.read_file(I / "canals.gpkg").to_crs(CRS)
    mov = gpd.read_file(I / "canals_snapped_lidar2m.gpkg", layer="canals").to_crs(CRS)
    st = gpd.read_file(I / "canals_snapped_lidar2m.gpkg", layer="stations").to_crs(lid.crs)
    unj = gpd.read_file(I / "canals_snapped_lidar2m.gpkg", layer="canals_unjoined").to_crs(lid.crs)
    b_dd, b_lk, b_ls = blocks("deltadtm_klh"), blocks("lidar2m_klh"), blocks("lidar2m_snap")

    # ---- 1. map: the 1.6 km window with the most 2 m blocks
    xy = np.c_[b_ls.geometry.x, b_ls.geometry.y]
    cnt = [(np.hypot(*(xy - p).T) < 800).sum() for p in xy]
    cx, cy = xy[int(np.argmax(cnt))]
    H = 800
    ext = (cx - H, cx + H, cy - H, cy + H)
    win = from_bounds(ext[0], ext[2], ext[1], ext[3], lid.transform).round_offsets().round_lengths()
    z = lid.read(1, window=win, boundless=True, fill_value=np.nan).astype(float)
    z[(z == lid.nodata) | (z < -100)] = np.nan
    zf = np.where(np.isnan(z), np.nanmedian(z), z)
    hs = hillshade(zf, lid.res[0])
    lo, hi = np.nanpercentile(z, [2, 98])
    fig, axs = plt.subplots(1, 3, figsize=(16, 5.9), sharex=True, sharey=True)
    panels = [("DeltaDTM 30 m, KLH canal lines", klh, b_dd), ("LiDAR 2 m, KLH canal lines", klh, b_lk),
              ("LiDAR 2 m, lines moved onto the LiDAR canals", mov, b_ls)]
    for ax, (title, lines, b) in zip(axs, panels):
        ax.imshow(hs, cmap="gray", extent=ext, vmin=0, vmax=1)
        im = ax.imshow(z, cmap="terrain", alpha=0.4, extent=ext, vmin=lo, vmax=hi)
        sub = lines.cx[ext[0]:ext[1], ext[2]:ext[3]]
        for k, s in sub.groupby("KET_KANAL"):
            s.plot(ax=ax, color=COL.get(k, "k"), lw=1.1 if k == "Kanal Tersier" else 1.8)
        bb = b.cx[ext[0]:ext[1], ext[2]:ext[3]]
        ax.scatter(bb.geometry.x, bb.geometry.y, s=26, marker="s", c="#ffeb3b", edgecolor="k", lw=0.7, zorder=5)
        ax.set_title(f"{title}\n{len(bb)} blocks kept in this window", loc="left")
        ax.set_xlim(ext[:2]), ax.set_ylim(ext[2:])
        ax.set_xticks([]), ax.set_yticks([])
        ax.set_xlabel(""), ax.set_ylabel("")
    h = [plt.Line2D([], [], color=COL[k], lw=2, label=k.replace("Kanal ", "")) for k in COL] + \
        [plt.Line2D([], [], ls="", marker="s", mfc="#ffeb3b", mec="k", label="block kept by the design")]
    axs[0].legend(handles=h, loc="lower left", fontsize=8, framealpha=0.9)
    axs[0].plot([ext[0] + 100, ext[0] + 600], [ext[3] - 100] * 2, color="k", lw=3)
    axs[0].text(ext[0] + 350, ext[3] - 80, "500 m", ha="center", va="bottom")
    cb = fig.colorbar(im, ax=axs, fraction=0.015, pad=0.01)
    cb.set_label("LiDAR ground height (m)")
    fig.suptitle("Mempawah-Peniti, setting S2 (tertiary canals included): the same 1.6 km window under three designs. "
                 "Background: 2 m LiDAR hillshade", x=0.01, ha="left", fontsize=11)
    fig.savefig(OUT / "fig_lidar2m_map.png", dpi=140, bbox_inches="tight")
    plt.close(fig)

    # ---- 2. cross-sections where the line moved 10-20 m (tertiary), LiDAR 2 m vs DeltaDTM 30 m
    cand = st[(st.cls == "Kanal Tersier") & (st.flag == "snapped") & st.seen & (st.offset_m.abs().between(10, 20))]
    cand = cand.sample(4, random_state=4)
    fig, axs = plt.subplots(2, 2, figsize=(12, 7), sharex=True)
    d = np.arange(-60, 60.5, 1.0)
    for ax, (_, r) in zip(axs.ravel(), cand.iterrows()):
        # normal of the KLH line at this station, the convention of snap_line (offset > 0 = left of the line direction)
        from shapely import wkt
        og = wkt.loads(unj.at[int(r.line), "orig_wkt"])
        p0 = np.array([r.geometry.x, r.geometry.y])
        sp = og.project(r.geometry)
        a_, b_ = og.interpolate(max(sp - 5, 0)), og.interpolate(min(sp + 5, og.length))
        ang = np.arctan2(b_.y - a_.y, b_.x - a_.x)
        nrm = np.array([-np.sin(ang), np.cos(ang)])
        xs, ys = p0[0] + nrm[0] * d, p0[1] + nrm[1] * d
        zl, zd = sample(lid, xs, ys), sample(dl, xs, ys)
        off = zd[np.isfinite(zd)].mean() - zl[np.isfinite(zl)].mean()
        ax.plot(d, zl, color="k", lw=1.4, label="LiDAR 2 m")
        ax.plot(d, zd - off, color="#e66101", lw=1.8, label="DeltaDTM 30 m (shifted to the LiDAR mean)")
        ax.axvline(0, color="#2166ac", ls="--", lw=1.2)
        ax.axvline(r.offset_m, color="#2166ac", lw=2)
        ax.text(0, ax.get_ylim()[1], " KLH line", color="#2166ac", va="top", fontsize=8)
        ax.text(r.offset_m, ax.get_ylim()[0], " moved line", color="#2166ac", va="bottom", fontsize=8)
        for o in (6, 10):
            ax.axvspan(r.offset_m - o - 0.5, r.offset_m - o + 0.5, color="#4dac26", alpha=0.25)
            ax.axvspan(r.offset_m + o - 0.5, r.offset_m + o + 0.5, color="#4dac26", alpha=0.25)
        ax.set_title(f"canal {int(r.line)}: trough {abs(r.offset_m):.0f} m from the KLH line, {r.depth_m:.1f} m deep", loc="left", fontsize=9)
        ax.set_ylabel("height (m)")
    for ax in axs[1]:
        ax.set_xlabel("distance across the canal, from the KLH line (m)")
    axs[0, 0].legend(fontsize=8, frameon=False, loc="lower left")
    fig.suptitle("Cross-sections of tertiary canals. Green bands: where the design reads the bank height (6 and 10 m from the "
                 "canal line). On the KLH line those points fall on the road or into the canal; on DeltaDTM the canal is not there at all.",
                 x=0.01, ha="left", fontsize=10, wrap=True)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(OUT / "fig_lidar2m_transects.png", dpi=140)
    plt.close(fig)

    # ---- 3. long profile along one moved tertiary canal with blocks in the 2 m run
    tert = mov[(mov.KET_KANAL == "Kanal Tersier") & (mov.snap_flag == "snapped") & mov.length.between(1000, 4000)]
    tert = tert[tert.intersects(b_ls.buffer(15).union_all())]
    nbk = tert.geometry.apply(lambda g: int(b_ls.distance(g).lt(15).sum()))
    ln = tert.geometry[nbk.idxmax()]
    s = np.arange(40, ln.length - 40, 5.0)
    P = np.array([ln.interpolate(v).coords[0] for v in s])
    A = np.array([ln.interpolate(max(v - 5, 0)).coords[0] for v in s])
    B = np.array([ln.interpolate(min(v + 5, ln.length)).coords[0] for v in s])
    ang = np.arctan2(B[:, 1] - A[:, 1], B[:, 0] - A[:, 0])
    nx, ny = -np.sin(ang), np.cos(ang)
    bank = np.nanmean([sample(lid, P[:, 0] + sg * o * nx, P[:, 1] + sg * o * ny) for o in (6, 10) for sg in (-1, 1)], axis=0)
    bed = sample(lid, P[:, 0], P[:, 1])
    dd = sample(dl, P[:, 0], P[:, 1])
    k = 10                                                   # 50 m running mean, as the design smooths the bank profile
    import pandas as pd
    sm = pd.Series(bank).rolling(k, center=True, min_periods=3).mean().to_numpy()
    fig, ax = plt.subplots(figsize=(13, 4.6))
    ax.plot(s, bank, color="#4dac26", lw=0.8, alpha=0.6, label="LiDAR 2 m: land beside the canal (6 and 10 m out)")
    ax.plot(s, sm, color="#1b7837", lw=2, label="same, 50 m running mean")
    ax.plot(s, bed, color="#2166ac", lw=0.8, alpha=0.7, label="LiDAR 2 m: canal centre line")
    off = np.nanmean(dd) - np.nanmean(sm)
    ax.plot(s, dd - off, color="#e66101", lw=2, label="DeltaDTM 30 m (shifted to the LiDAR mean)")
    for b, col, lab, ls in ((b_ls, "#b8860b", "block kept, LiDAR 2 m design", "-"), (b_dd, "#e66101", "block kept, DeltaDTM design", ":")):
        near = b[b.distance(ln) < 15]
        for k_, g in enumerate(near.geometry):
            ax.axvline(ln.project(g), color=col, lw=2, ls=ls, label=lab if k_ == 0 else None)
    ax.set_xlabel("distance along the canal (m)")
    ax.set_ylabel("height (m)")
    ax.legend(fontsize=8, frameon=False, ncol=2, loc="upper left")
    ax.set_title(f"One tertiary canal ({ln.length / 1e3:.1f} km) on the moved lines: the land falls "
                 f"{np.nanmax(sm) - np.nanmin(sm):.1f} m on the LiDAR; the design places a block for every 0.4 m of fall, "
                 "then keeps those giving 90 % of the rewetting", loc="left", fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT / "fig_lidar2m_longprofile.png", dpi=140)
    print("wrote 3 figures")


if __name__ == "__main__":
    main()
