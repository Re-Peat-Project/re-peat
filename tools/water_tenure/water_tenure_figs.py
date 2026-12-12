"""Figures of the water-by-land-holder pilot (water_tenure.py figs).

Per KHG, one map: sub-KHG coloured by the delivered climatic water balance (u_wb_mean, mm/month, 2018-2025), outline weight by
priority class (kelas), and on each sub-KHG a small stacked bar (glyph) of who holds its land: licence, forest area without
licence, other land, with the DMPG village share as a purple tick under it. Beside it, per holder: the balance of the land it
holds and its share in sub-KHG of high priority.
Summary for the three KHG: the same per-holder numbers side by side.
"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import Normalize  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch, Rectangle  # noqa: E402

import water_tenure as W  # noqa: E402

plt.rcParams.update({"font.family": "DejaVu Sans"})
HCOL = {"Licence": "#7f7f7f", "Forest area (no licence)": "#1b7837", "Other land (APL)": "#e08214"}
DMPG = "#6a3d9a"
NAMES = {"16.02.01": "Sugihan – Lumpur", "14.10.01": "Pulau Padang", "15.05-07-10.01": "Mendahara – Batanghari"}
KLW = {"tinggi": 2.2, "sedang": 1.0, "rendah": .4}
KEN = {"tinggi": "high", "sedang": "medium", "rendah": "low"}
BLUES = ["#eff3ff", "#bdd7e7", "#6baed6", "#3182bd", "#08519c"]   # ColorBrewer Blues, 5 classes (as the glyph maps)
HCODE = {"Licence": 1, "Forest area (no licence)": 2, "Other land (APL)": 3}
HATCH = {1: ("////", "#222"), 2: ("..", "#222"), 3: ("", None)}     # other land left plain
plt.rcParams.update({"hatch.linewidth": .5, "hatch.color": "#222222"})


def kel(s):
    s = str(s).lower()
    return next((k for k in KLW if k in s), "rendah")


def khg_fig(code, slide=False):
    """slide=True: 12,4 x 5,5 in (the deck's content box), no title or source (the slide has them), larger type, 300 dpi."""
    F = 1.2 if slide else 1.0
    u = W.units(code)
    A = pd.read_csv(W.OUT / "water_tenure_unit.csv")
    A = A[A.khg == code]
    K = pd.read_csv(W.OUT / "water_tenure_khg.csv")
    K = K[K.khg == code].set_index("holder")
    utm = u.estimate_utm_crs()
    uu = u.to_crs(utm)
    fig = plt.figure(figsize=(12.4, 5.5) if slide else (16, 9), dpi=300 if slide else 150)
    ax = fig.add_axes([0.0, 0.25, 0.56, 0.75] if slide else [0.01, 0.17, 0.56, 0.74])
    # sequential blues in 5 classes: quintiles of this KHG's sub-KHG (same breaks as the glyph maps); light = less water
    import export_web as EW
    br = EW.breaks(uu.u_wb_mean.dropna().to_numpy())
    uu["wb_class"] = np.clip(np.searchsorted(br[1:-1], uu.u_wb_mean, side="right"), 0, len(br) - 2)
    uu.plot(ax=ax, color=[BLUES[k] for k in uu.wb_class], edgecolor="white", linewidth=.6)
    for k_, lw in KLW.items():
        s_ = uu[uu.kelas.map(kel) == k_]
        if len(s_):
            s_.boundary.plot(ax=ax, color="#111", linewidth=lw, zorder=5)
    # land holder as texture over the water colour (same technique as the burned-area maps): the 100/200 m holder grid
    # rebuilt as an array in UTM, drawn with hatched filled contours; DMPG villages as a dashed purple outline
    g = pd.read_parquet(W.OUT / code / "water_tenure_grid.parquet")
    from pyproj import Transformer
    gx, gy = Transformer.from_crs(4326, utm, always_xy=True).transform(g.lon.to_numpy(), g.lat.to_numpy())
    step = np.sqrt(g.cell_km2.iloc[0]) * 1000
    ix, iy = np.round((gx - gx.min()) / step).astype(int), np.round((gy - gy.min()) / step).astype(int)
    Z = np.full((iy.max() + 1, ix.max() + 1), np.nan)
    Z[iy, ix] = g.holder.map(HCODE).to_numpy(float)
    D = np.zeros_like(Z, dtype=bool)                  # dark blue classes: hatch in white there, dark elsewhere
    D[iy, ix] = g.unit_id.map(uu.set_index("unit_id").wb_class).fillna(0).to_numpy() >= 3
    X = gx.min() + np.arange(Z.shape[1]) * step
    Y = gy.min() + np.arange(Z.shape[0]) * step
    for code_, (hatch, colr) in HATCH.items():
        m = np.where(Z == code_, 1.0, 0.0)
        for dark, hc in ((False, "#1a1a1a"), (True, "#ffffff")):
            mm = np.where(D == dark, m, 0.0)
            if mm.any() and hatch:
                cs = ax.contourf(X, Y, mm, levels=[.5, 1.5], colors="none", hatches=[hatch], zorder=3)
                cs.set_hatchcolor(hc) if hasattr(cs, "set_hatchcolor") else cs.set_edgecolor(hc)
    from repeat_prioritisation.national import overlay as O
    C = W.cfg()
    from pathlib import Path
    dpg = O._read(Path(C["data"]) / C["inputs"]["dmpg"], W.khg_geom(code), None)
    if len(dpg):
        dpg.to_crs(utm).clip(uu.union_all()).boundary.plot(ax=ax, color="white", linewidth=2.2, zorder=4)
        dpg.to_crs(utm).clip(uu.union_all()).boundary.plot(ax=ax, color=DMPG, linewidth=1.1, linestyle=(0, (4, 2)), zorder=4.1)
    for _, r in uu.iterrows():
        p_ = r.geometry.representative_point()
        ax.text(p_.x, p_.y, r.unit_id.split("_S")[-1], fontsize=7 * F, ha="center", va="center", zorder=6, weight="bold",
                bbox=dict(fc="white", ec="none", alpha=.75, pad=.6))
    ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([]); ax.set_xlabel(""); ax.set_ylabel("")
    for sp in ax.spines.values():
        sp.set_visible(False)
    cls = [Patch(facecolor=BLUES[i], edgecolor="#bbb", label=f"{br[i]:.0f}–{br[i + 1]:.0f}") for i in range(len(br) - 2, -1, -1)]
    lg = fig.legend(handles=cls, loc="upper left", bbox_to_anchor=(.0 if slide else .02, .235 if slide else .155), fontsize=7.8 * F, frameon=False, ncol=3, columnspacing=1.0,
                    title="Water balance of the sub-KHG\nmm per month, 2018–2025\n(darker = more water)", title_fontsize=8 * F * F,
                    alignment="left")
    fig.add_artist(lg)
    hs = [Patch(facecolor="#9ecae1", edgecolor="#222", hatch=HATCH[HCODE[h]][0], label=h) for h in HCOL]
    hs += [Line2D([0], [0], color=DMPG, lw=1.4, linestyle=(0, (4, 2)), label="DMPG village")]
    hs += [Line2D([0], [0], color="#111", lw=KLW[k_], label=f"Priority: {KEN[k_]}") for k_ in KLW]
    ax.legend(handles=hs, fontsize=7.8 * F, loc="upper left", bbox_to_anchor=(.3, -.005), ncol=2, frameon=False,
              title="Texture: who holds the land", title_fontsize=8 * F * F, handleheight=1.6, handlelength=2.6)
    # per-holder panel
    order = ["Licence", "Forest area (no licence)", "Other land (APL)", "DMPG village land (any holder)"]
    col = {**HCOL, "DMPG village land (any holder)": DMPG}
    for j, (m, lab, f_) in enumerate([("wb_mean_mm_month", "Water balance of the land held\n(mm/month, area-weighted)", "{:.0f}"),
                                      ("deficit_months", "Months per year in deficit", "{:.1f}"),
                                      ("share_in_kelas_tinggi", "Share of the land in high-priority sub-KHG", "{:.0%}")]):
        bx = fig.add_axes([0.68, 0.71 - j * 0.32, 0.28, 0.19] if slide else [0.66, 0.68 - j * 0.28, 0.3, 0.2])
        v = [K.loc[h, m] if h in K.index else np.nan for h in order]
        for i_, h in enumerate(order):
            if h in HCODE:
                bx.barh(i_, v[i_], facecolor="#d9d9d9", edgecolor="#222", linewidth=.6, hatch=HATCH[HCODE[h]][0])
            else:
                bx.barh(i_, v[i_], facecolor="white", edgecolor=DMPG, linewidth=1.4, linestyle=(0, (4, 2)))
        for i, x in enumerate(v):
            if np.isfinite(x):
                bx.text(x, i, " " + f_.format(x), va="center", fontsize=8 * F)
        bx.set_yticks(range(4)); bx.set_yticklabels([h.replace(" (any holder)", "").replace(" (no licence)", "") for h in order], fontsize=8 * F)
        bx.invert_yaxis(); bx.set_title(lab, fontsize=9 * F, loc="left"); bx.spines[["top", "right"]].set_visible(False)
        bx.tick_params(axis="x", labelsize=7.5)
        if m == "share_in_kelas_tinggi":
            bx.set_xlim(0, 1)
    stable = "" if int(u.balance_stable_ok.fillna(0).max()) else "  Balance order NOT stable across ET sources and years here (balance_stable_ok = 0)."
    if not slide:
      fig.text(.01, .965, f"{NAMES[code]} ({code}): water balance per sub-KHG and who holds the land", fontsize=14 * F, weight="bold")
      fig.text(.01, .935, "Sub-KHG and priority classes as delivered (337-KHG prioritisation); water = the adopted climatic balance per sub-KHG. "
             "No groundwater model, no SiTMAT (D27, D28)." + stable, fontsize=9.3 * F, color="#333")
      fig.text(.01, .01, "Sources: RE-PEAT sub-KHG prioritisation and neraca air (CHIRPS, MODIS MOD16); forest area function 2023; business licences 2025; "
             "DMPG villages (SiTMAT portal). Pilot.", fontsize=7 * F, color="#555")
    out = W.OUT / code / ("slide_texture.png" if slide else "water_tenure_map.png")
    fig.savefig(out, facecolor="white")
    plt.close(fig)
    print(out)


def summary(codes):
    K = pd.read_csv(W.OUT / "water_tenure_khg.csv")
    order = ["Licence", "Forest area (no licence)", "Other land (APL)", "DMPG village land (any holder)"]
    col = {**HCOL, "DMPG village land (any holder)": DMPG}
    fig, axs = plt.subplots(1, 3, figsize=(16, 6), dpi=150, sharey=True)
    w = .2
    for j, (m, lab, f_) in enumerate([("wb_mean_mm_month", "Water balance of the land held (mm/month)", "{:.0f}"),
                                      ("deficit_months", "Months per year in deficit", "{:.1f}"),
                                      ("share_in_kelas_tinggi", "Share of the land in high-priority sub-KHG", "{:.0%}")]):
        ax = axs[j]
        for i, h in enumerate(order):
            d = K[K.holder == h].set_index("khg").reindex(codes)
            yy = np.arange(len(codes)) + (i - 1.5) * w
            ax.barh(yy, d[m], height=w * .9, color=col[h], label=h if j == 0 else None)
            for a_, b_ in zip(yy, d[m]):
                if np.isfinite(b_):
                    ax.text(b_, a_, " " + f_.format(b_), va="center", fontsize=7.5)
        ax.set_title(lab, fontsize=10, loc="left"); ax.spines[["top", "right"]].set_visible(False)
        if m == "share_in_kelas_tinggi":
            ax.set_xlim(0, 1)
    axs[0].set_yticks(range(len(codes)))
    axs[0].set_yticklabels([NAMES[c] + ("\n(balance not stable)" if not K[K.khg == c].balance_stable_ok.max() else "") for c in codes])
    axs[0].invert_yaxis()
    fig.legend(loc="lower center", bbox_to_anchor=(.5, .04), ncol=4, frameon=False, fontsize=9)
    fig.suptitle("Water by land holder: three pilot KHG", x=.01, ha="left", fontsize=14, weight="bold")
    fig.subplots_adjust(bottom=.2, top=.85, wspace=.25, left=.13)
    fig.text(.01, .01, "Each holder's land takes the water balance and priority class of the sub-KHG it lies in. DMPG village land overlaps the "
             "three holder classes. Sources as in the KHG maps. Pilot.", fontsize=7, color="#555")
    out = W.OUT / "water_tenure_summary.png"
    fig.savefig(out, facecolor="white")
    print(out)


def main(codes):
    for c in codes:
        khg_fig(c)
    summary(codes)
