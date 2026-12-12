"""Habitat indicator per sub-KHG and its overlap with rewetting priority and land holders (water_tenure.py habitat).

Everything is counted on the holder grid of the `build` step (200 m or 100 m points; area from cell_km2), inside the sub-KHG:
  land cover from our own Sentinel classes of the revegetation whole-KHG run (reveg_condition/ee_fullkhg.py, Sentinel-2 and
  Sentinel-1, 2025-2026 dry season, 20 m; fetch_sentinel_lc.py -> _data/forest_type/s2lc_<code>.tif), with the MapBiomas 2025
  plantation mask used in the reveg maps (oil palm, pulpwood): forest-like (similar to the KHG's never-burned peat forest),
  young or patchy trees, open vegetation, bare, water, plantation. User decision 2026-12-11: use these Sentinel classes; do not
  use global forest products (JRC TMF, MapBiomas "natural forest" classes), which disagree with them (tmf_vs_mapbiomas.csv,
  sentinel_vs_mapbiomas.csv). There is no Sentinel time series here, so forest loss since 2014 is not reported;
  Key Biodiversity Area (WDKBA September 2026, BirdLife; non-commercial);
  conservation area (KLHK forest area 2023: CA, TN, SM, TAHURA, TWA, TB, KSA/KPA, HSA) and protection forest (HL);
  holder (licence > forest area without licence > APL) from the build step.
Habitat value of a sub-KHG = share of forest-like tree cover outside plantations (Sentinel); young or patchy trees are
reported as regrowth habitat. It is shown with 5 classes of ColorBrewer
Greens (fixed breaks 0-5-15-30-50-100 %, the same in every KHG, so KHG can be compared). KBA and conservation land are drawn on top.
Reading: high habitat value and high rewetting priority = rewetting also protects habitat (co-benefit); forest inside licences =
habitat that depends on the licence holder's water management.
Outputs: <code>/habitat_subkhg.csv, <code>/habitat_priority.png, habitat_khg.csv.
"""
import sys

import numpy as np
import pandas as pd
import geopandas as gpd
import pyogrio
import rasterio
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

import export_web as EW  # noqa: E402
import water_tenure as W  # noqa: E402

plt.rcParams.update({"font.family": "DejaVu Sans", "hatch.linewidth": .6})
D = W.WS / "_data"
GREENS = ["#edf8e9", "#bae4b3", "#74c476", "#31a354", "#006d2c"]
BRK = [0, .05, .15, .30, .50, 1.0001]
CONS = {"CA", "TN", "SM", "TAHURA", "TWA", "TB", "KSA/KPA", "HSA (KSA)"}
KLW = {"high": 2.4, "medium": 1.1, "low": .4}


def prio(k):
    k = str(k).lower()
    return "high" if "tinggi" in k else "medium" if "sedang" in k else "low"


def points(code):
    g = pd.read_parquet(W.OUT / code / "water_tenure_grid.parquet")
    g = g[g.unit_id.notna()].reset_index(drop=True)
    g = gpd.GeoDataFrame(g, geometry=gpd.points_from_xy(g.lon, g.lat), crs=4326)
    xy = list(zip(g.lon, g.lat))
    with rasterio.open(D / "forest_type" / f"s2lc_{code}.tif") as r:
        g["lc"] = np.array(list(r.sample(xy)))[:, 0]
    bb = tuple(g.total_bounds)
    kba = pyogrio.read_dataframe(D / "biodiversity/kba_idn_2026_09.gpkg", bbox=bb, columns=["IntName"])
    g["kba"] = g.index.isin(gpd.sjoin(g[["geometry"]], kba[["geometry"]], predicate="within").index) if len(kba) else False
    kh = pyogrio.read_dataframe(D / "landstatus/KWSHUTAN_AR_250K_2023_Transcripted.gpkg", bbox=bb, columns=["Fungsi"]).to_crs(4326)
    kh["geometry"] = kh.geometry.make_valid()
    j = gpd.sjoin(g[["geometry"]], kh[["Fungsi", "geometry"]], predicate="within")
    j = j[~j.index.duplicated()]
    f = j.Fungsi.reindex(g.index)
    g["conservation"], g["protection"] = f.isin(CONS), f.eq("HL")
    g["natural"], g["regrowth"] = g.lc.eq(3), g.lc.eq(2)          # forest-like; young or patchy trees (outside plantations)
    g["open_veg"], g["bare"], g["plantation"] = g.lc.eq(5), g.lc.eq(1), g.lc.isin([35, 80])
    return g, kba


def per_unit(g):
    def agg(x):
        a = len(x)
        nat = x.natural.sum()
        return pd.Series(dict(
            forest_like=nat / a, young_trees=x.regrowth.sum() / a, open_veg=x.open_veg.sum() / a, bare=x.bare.sum() / a,
            plantation=x.plantation.sum() / a,
            kba=x.kba.sum() / a, conservation=x.conservation.sum() / a, protection=x.protection.sum() / a,
            natural_km2=x.cell_km2[x.natural].sum(),
            natural_in_licence=(x.natural & x.holder.eq("Licence")).sum() / nat if nat else np.nan,
            natural_in_forest_area=(x.natural & x.holder.eq("Forest area (no licence)")).sum() / nat if nat else np.nan,
            natural_in_apl=(x.natural & x.holder.eq("Other land (APL)")).sum() / nat if nat else np.nan))
    return g.groupby("unit_id").apply(agg)


def figure(code, uu, g, kba, H):
    fig = plt.figure(figsize=(16, 9), dpi=200)
    ax = fig.add_axes([0.005, 0.2, 0.52, 0.72])
    cls = np.clip(np.searchsorted(BRK, uu.forest_like.fillna(0), side="right") - 1, 0, 4)
    uu.plot(ax=ax, color=[GREENS[c] for c in cls], edgecolor="white", linewidth=.6)
    # KBA and conservation land as hatching on the grid points' footprint (drawn from the polygons, clipped to the KHG)
    khg = uu.union_all()
    if len(kba):
        k = kba.to_crs(uu.crs)
        k["geometry"] = k.geometry.make_valid().intersection(khg)
        k = k[~k.is_empty]
        if len(k):
            k.plot(ax=ax, facecolor="none", edgecolor="#7a0177", hatch="\\\\\\\\", linewidth=.9, zorder=4)
    for pr, lw in KLW.items():
        sel = uu[uu.priority == pr]
        if len(sel):
            sel.boundary.plot(ax=ax, color="#111", linewidth=lw, zorder=5)
    for _, r in uu.iterrows():
        p = r.geometry.representative_point()
        ax.text(p.x, p.y, str(int(r.no)), fontsize=6.8, ha="center", va="center", zorder=7, weight="bold",
                bbox=dict(boxstyle="circle,pad=0.2", fc="white", ec="#555", lw=.4, alpha=.9))
    ax.set_aspect("equal"); ax.set_axis_off()
    hs = [Patch(facecolor=GREENS[i], edgecolor="#bbb", label=f"{BRK[i]:.0%}–{min(BRK[i + 1], 1):.0%}") for i in range(4, -1, -1)]
    l1 = fig.legend(handles=hs, loc="upper left", bbox_to_anchor=(.01, .175), ncol=5, frameon=False, fontsize=8.3,
                    title="Forest-like tree cover (Sentinel, outside plantations), share of the sub-KHG", title_fontsize=8.8, alignment="left",
                    columnspacing=1)
    fig.add_artist(l1)
    h2 = [Patch(facecolor="none", edgecolor="#7a0177", hatch="\\\\\\\\", label="Key Biodiversity Area")] + \
         [Line2D([0], [0], color="#111", lw=w, label=f"{p} rewetting priority") for p, w in KLW.items()]
    fig.legend(handles=h2, loc="upper left", bbox_to_anchor=(.01, .09), ncol=4, frameon=False, fontsize=8.3)
    # right: scatter of natural forest vs forest lost, size = area, colour = priority
    sx = fig.add_axes([0.58, 0.5, 0.39, 0.38])
    pc = {"high": "#b2182b", "medium": "#ef8a62", "low": "#999999"}
    sx.scatter(uu.forest_like * 100, uu.young_trees * 100, s=20 + 280 * uu.km2 / uu.km2.max(), c=[pc[p] for p in uu.priority],
               edgecolor="#333", lw=.5, alpha=.85, zorder=3)
    for _, r in uu.iterrows():
        sx.annotate(str(int(r.no)), (r.forest_like * 100, r.young_trees * 100), fontsize=6.8, xytext=(4, 3), textcoords="offset points")
    sx.set_xlabel("Forest-like tree cover (% of sub-KHG)", fontsize=9); sx.set_ylabel("Young or patchy trees, regrowth (% of sub-KHG)", fontsize=9)
    sx.tick_params(labelsize=8)
    for s in ("top", "right"):
        sx.spines[s].set_visible(False)
    sx.legend(handles=[Line2D([0], [0], marker="o", ls="", markerfacecolor=c, markeredgecolor="#333", label=f"{p} priority") for p, c in pc.items()],
              fontsize=7.8, frameon=False, loc="lower right", bbox_to_anchor=(1, 1.0), ncol=3)
    sx.text(0, 1.03, "Each dot is a sub-KHG; dot size = area", transform=sx.transAxes, fontsize=8, color="#555")
    # table: sub-KHG with the most forest-like tree cover
    tx = fig.add_axes([0.58, 0.05, 0.4, 0.36]); tx.axis("off")
    top = uu.sort_values("natural_km2", ascending=False).head(8)
    hdr = ["No", "Forest-like", "km²", "Young trees", "KBA", "Forest in licence", "Priority"]
    rows = [[str(int(r.no)), f"{r.forest_like:.0%}", f"{r.natural_km2:.0f}", f"{r.young_trees:.0%}", f"{r.kba:.0%}" if r.kba > 0 else "–",
             f"{r.natural_in_licence:.0%}" if pd.notna(r.natural_in_licence) else "–", r.priority] for _, r in top.iterrows()]
    t = tx.table(cellText=rows, colLabels=hdr, loc="upper left", cellLoc="center", colWidths=[.07, .15, .1, .18, .1, .2, .13])
    t.auto_set_font_size(False); t.set_fontsize(8); t.scale(1, 1.3)
    for (r_, c_), cell in t.get_celld().items():
        cell.set_edgecolor("#ddd")
        if r_ == 0:
            cell.set_text_props(weight="bold")
    tx.text(0, 1.04, "Sub-KHG with the most forest-like tree cover", fontsize=9.5, weight="bold", transform=tx.transAxes)
    fig.text(.01, .965, f"{EW.NAMES[code]} ({code}): remaining forest habitat and rewetting priority", fontsize=15, weight="bold")
    fig.text(.01, .937, (f"Forest-like tree cover {H.forest_like:.1%} and young or patchy trees {H.young_trees:.1%} of the KHG "
                         f"(plantations {H.plantation:.0%}, left out); {H.natural_in_licence:.0%} of the forest-like cover is inside licences; Key Biodiversity Areas {H.kba:.1%}, "
                         f"conservation areas {H.conservation:.1%}, protection forest {H.protection:.0%} of the KHG.").replace(".", ",", 0),
             fontsize=9.5, color="#333")
    fig.text(.01, .012, "Sources: RE-PEAT Sentinel-2/-1 land cover 2025–2026 with MapBiomas 2025 plantation mask (CC BY-SA); Key Biodiversity Areas, BirdLife International, Sept 2026 (non-commercial); "
             "KLHK forest area 2023; licences 2025; RE-PEAT sub-KHG prioritisation. Pilot.", fontsize=7.3, color="#555")
    out = W.OUT / code / "habitat_priority.png"
    fig.savefig(out, facecolor="white")
    plt.close(fig)
    return out


def main(codes):
    rows = []
    for code in codes:
        g, kba = points(code)
        U = per_unit(g)
        u = gpd.read_file(W.OUT / "web" / code / "subkhg.geojson")
        u = u.to_crs(u.estimate_utm_crs())
        u["priority"] = u.kelas.map(prio)
        uu = u.merge(U, left_on="unit_id", right_index=True, how="left")
        cols = ["unit_id", "no", "priority", "km2", "u_wb_mean", "lic", "forest", "apl", "dmpg", "forest_like", "young_trees", "open_veg", "bare", "plantation", "natural_km2", "natural_in_licence", "natural_in_forest_area", "natural_in_apl",
                "kba", "conservation", "protection"]
        uu[cols].round(4).to_csv(W.OUT / code / "habitat_subkhg.csv", index=False)
        n = len(g)
        nat = g.natural.sum()
        H = pd.Series(dict(khg_code=code, forest_like=g.natural.mean(), young_trees=g.regrowth.mean(), open_veg=g.open_veg.mean(),
                           plantation=g.plantation.mean(), kba=g.kba.mean(), conservation=g.conservation.mean(), protection=g.protection.mean(),
                           natural_in_licence=(g.natural & g.holder.eq("Licence")).sum() / nat,
                           natural_in_high_priority=(g.natural & g.unit_id.map(uu.set_index("unit_id").priority).eq("high")).sum() / nat,
                           kba_in_high_priority=(g.kba & g.unit_id.map(uu.set_index("unit_id").priority).eq("high")).sum() / max(g.kba.sum(), 1),
                           natural_km2=g.cell_km2[g.natural].sum(), khg_km2=g.cell_km2.sum()))
        rows.append(H)
        print(code, figure(code, uu, g, kba, H), H.drop("khg_code").astype(float).round(3).to_dict(), flush=True)
    pd.DataFrame(rows).round(4).to_csv(W.OUT / "habitat_khg.csv", index=False)


if __name__ == "__main__":
    main(sys.argv[1:] or list(W.CODES))
