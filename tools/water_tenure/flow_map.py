"""Flow map of possible water sharing between neighbouring sub-KHG (water_tenure.py flow).

Base: sub-KHG in 5 classes of ColorBrewer Blues by the delivered climatic water balance (u_wb_mean, mm/month 2018-2025;
quintiles of the KHG's sub-KHG, as the other maps). Arrows: for every pair of sub-KHG that share a border of at least
MIN_BORDER_M, one arrow from the wetter unit to the drier one when the gap is at least MIN_GAP mm/month. Arrow width = the gap
in mm/month; arrow colour = the priority class of the receiving (drier) unit. Arrows join the units' inside points
(polylabel), slightly curved so opposite pairs never sit on one line.
This shows where a surplus sits next to a shortfall. It is not a hydraulic route: the balance is climatic (rain minus
evapotranspiration), and whether water can move between two units depends on canals, gates and the peat surface slope,
which are not considered here.
Outputs: <code>/water_sharing_flow.png, <code>/water_sharing_pairs.csv.
"""
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.patheffects as pe  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import FancyArrowPatch, Patch  # noqa: E402
from shapely.ops import polylabel  # noqa: E402

import export_web as EW  # noqa: E402
import water_tenure as W  # noqa: E402

plt.rcParams.update({"font.family": "DejaVu Sans"})
BLUES = ["#eff3ff", "#bdd7e7", "#6baed6", "#3182bd", "#08519c"]
PRIO = {"high": "#b2182b", "medium": "#ef8a62", "low": "#7f7f7f"}
MIN_BORDER_M = 500
MIN_GAP = 5.0                                    # mm/month (about the median gap between neighbours)
NAMES = EW.NAMES


def prio(k):
    k = str(k).lower()
    return "high" if "tinggi" in k else "medium" if "sedang" in k else "low"


def style(gap, gmax):
    """Arrow style in points (mutation_scale 1): tail width 1-8 pt, linear in the gap."""
    tw = 1 + 7 * gap / gmax
    return f"simple,head_length={5 + tw * 1.1:.2f},head_width={3 + tw * 1.9:.2f},tail_width={tw:.2f}"


def pairs(uu):
    rows = []
    sidx = uu.sindex
    for i, a in uu.iterrows():
        for j in sidx.query(a.geometry, predicate="intersects"):
            b = uu.iloc[j]
            if b.unit_id <= a.unit_id:
                continue
            border = a.geometry.boundary.intersection(b.geometry.buffer(5)).length
            if border < MIN_BORDER_M:
                continue
            wet, dry = (a, b) if a.u_wb_mean >= b.u_wb_mean else (b, a)
            rows.append(dict(src=wet.unit_id, dst=dry.unit_id, src_no=wet.no, dst_no=dry.no, src_wb=wet.u_wb_mean,
                             dst_wb=dry.u_wb_mean, gap=wet.u_wb_mean - dry.u_wb_mean, border_km=border / 1000,
                             dst_priority=prio(dry.kelas), dst_licence=dry.lic, dst_dmpg=dry.dmpg))
    return pd.DataFrame(rows)


def flow(code, slide=False):
    """slide=True: 12,4 x 5,5 in content box, no title or source, 300 dpi."""
    F = 1.0
    Y = dict(key=.665, arr=.565, dy=.05, col=.42, top=.255, ntop=4, note=.075) if slide else dict(key=.735, arr=.64, dy=.045, col=.52, top=.36, ntop=8, note=.08)
    import geopandas as gpd
    u = gpd.read_file(W.OUT / "web" / code / "subkhg.geojson")
    utm = u.estimate_utm_crs()
    uu = u.to_crs(utm)
    uu["geometry"] = uu.geometry.buffer(0)
    P = pairs(uu)
    P.round(3).to_csv(W.OUT / code / "water_sharing_pairs.csv", index=False)
    A = P[P.gap >= MIN_GAP].sort_values("gap")
    br = EW.breaks(uu.u_wb_mean.to_numpy())
    lab = {}
    for _, r in uu.iterrows():
        g = r.geometry
        g = max(g.geoms, key=lambda x: x.area) if g.geom_type == "MultiPolygon" else g
        lab[r.unit_id] = polylabel(g, tolerance=20)

    fig = plt.figure(figsize=(12.4, 5.5) if slide else (16, 9), dpi=300 if slide else 200)
    ax = fig.add_axes([0.0, 0.0, 0.56, 1.0] if slide else [0.01, 0.06, 0.6, 0.86])
    uu.plot(ax=ax, color=[BLUES[int(k)] for k in uu.wb_class], edgecolor="white", linewidth=.8)
    gpd.GeoSeries([uu.union_all()], crs=utm).boundary.plot(ax=ax, color="#4d4d4d", linewidth=1)
    span = max(np.ptp(uu.total_bounds[[0, 2]]), np.ptp(uu.total_bounds[[1, 3]]))
    gmax = max(A.gap.max(), 1)
    for _, r in A.iterrows():
        p, q = lab[r.src], lab[r.dst]
        ar = FancyArrowPatch((p.x, p.y), (q.x, q.y), connectionstyle="arc3,rad=0.18", arrowstyle=style(r.gap, gmax),
                             mutation_scale=1, shrinkA=9, shrinkB=11, color=PRIO[r.dst_priority], alpha=.95, zorder=5,
                             path_effects=[pe.withStroke(linewidth=2.2, foreground="white")])
        ax.add_patch(ar)
    for _, r in uu.iterrows():
        p = lab[r.unit_id]
        ax.text(p.x, p.y, str(r.no), fontsize=7.5 * F, ha="center", va="center", zorder=7, weight="bold", color="#111",
                bbox=dict(boxstyle="circle,pad=0.25", fc="white", ec="#555", lw=.5))
    ax.set_aspect("equal"); ax.set_axis_off()
    pad = span * .02
    x0, y0, x1, y1 = uu.total_bounds
    ax.set_xlim(x0 - pad, x1 + pad); ax.set_ylim(y0 - pad, y1 + pad)

    # legends (right column, own axes so nothing sits on the map)
    lx = fig.add_axes([0.6, 0.02, 0.4, 0.96] if slide else [0.63, 0.06, 0.35, 0.86]); lx.set_axis_off()
    cls = [Patch(facecolor=BLUES[i], edgecolor="#bbb", label=f"{br[i]:.0f}–{br[i + 1]:.0f} mm per month") for i in range(len(br) - 2, -1, -1)]
    l1 = lx.legend(handles=cls, loc="upper left", bbox_to_anchor=(0, 1), frameon=False, fontsize=9.5 * F, alignment="left",
                   title="Water balance of the sub-KHG (2018–2025)\ndarker = more water", title_fontsize=10 * F * F)
    lx.add_artist(l1)
    # arrow key drawn with the same style function, so widths match the map exactly
    lx.text(0, Y["key"], "Arrow: from a wetter to a drier neighbour\nwidth = gap in water balance", fontsize=10 * F, va="top")
    for i, gval in enumerate(sorted({MIN_GAP, round(gmax / 2), round(gmax)})):
        y = Y["arr"] - i * Y["dy"]
        lx.add_patch(FancyArrowPatch((0.0, y), (0.12, y), arrowstyle=style(gval, gmax), mutation_scale=1, color="#555",
                                     transform=lx.transAxes))
        lx.text(.15, y, f"{gval:.0f} mm per month wetter", fontsize=9.5 * F, va="center")
    hs = [Patch(color=PRIO[k], label=f"receiving sub-KHG of {k} priority") for k in PRIO]
    l2 = lx.legend(handles=hs, loc="upper left", bbox_to_anchor=(0, Y["col"]), frameon=False, fontsize=9.5 * F, alignment="left",
                   title="Arrow colour", title_fontsize=10 * F * F)
    lx.add_artist(l2)
    top = A.sort_values("gap", ascending=False).head(Y["ntop"])
    txt = "Largest gaps between neighbours\n" + "\n".join(
        f"{r.src_no:>2} → {r.dst_no:<2}  {r.gap:4.1f} mm  ({r.src_wb:.0f} → {r.dst_wb:.0f}), {r.dst_priority}" for _, r in top.iterrows())
    lx.text(0, Y["top"], txt, fontsize=9.3 * F, va="top", family="DejaVu Sans Mono", linespacing=1.45)
    if slide:
        lx.text(0, Y["note"], f"{len(A)} of {len(P)} neighbouring pairs differ by {MIN_GAP:.0f} mm per month or more (border ≥ {MIN_BORDER_M} m).\n"
                "Shows where a surplus sits next to a shortfall, not a water route.", fontsize=8.6, color="#444", va="top")
    else:
        lx.text(0, Y["note"], f"{len(A)} of {len(P)} neighbouring pairs differ by {MIN_GAP:.0f} mm per month or more (border ≥ {MIN_BORDER_M} m).\n"
                "Where a surplus sits next to a shortfall; not a water route. Canals, gates and the\n"
                "peat surface slope decide whether water can actually move.", fontsize=8.6, color="#444", va="top")
    if not slide:
      fig.text(.01, .965, f"{NAMES[code]} ({code}): where neighbouring sub-KHG could share water", fontsize=15 * F, weight="bold")
      fig.text(.01, .935, "Arrows run from the wetter sub-KHG to its drier neighbour; numbers are the sub-KHG numbers.", fontsize=10 * F, color="#333")
      fig.text(.01, .012, "Sources: RE-PEAT sub-KHG prioritisation and water balance (CHIRPS rain, MODIS MOD16 ET), 337-KHG delivery. Pilot.",
             fontsize=7.5 * F, color="#555")
    out = W.OUT / code / ("slide_flow.png" if slide else "water_sharing_flow.png")
    fig.savefig(out, facecolor="white")
    plt.close(fig)
    print(out, "arrows", len(A), "pairs", len(P), "max gap", round(gmax, 1))


def main(codes):
    for c in codes:
        flow(c)
