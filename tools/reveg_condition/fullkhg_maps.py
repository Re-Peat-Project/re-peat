"""Figures for the whole-KHG runs (ee_fullkhg.py assets full_<code>), presentation "how we want to improve the revegetation
analysis" (WB, 2026-12-10).

    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/fullkhg_maps.py khg --codes 16.02.01 ...
    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/fullkhg_maps.py overview

khg: one map per KHG, every layer on the same map instead of small multiples:
  colour     condition now and planting method (ee_condition RCLS), shown only on burned land; MapBiomas 2025 oil palm and
             pulpwood override the method colour
  hatching   KLH burned-area layer 2015-2026 (/// once, xxx twice, +++ 3 times or more)
  red line   new burn 2025-2026 found by Sentinel-2 with a fire record and NOT in the KLH layer (no hatching inside = not in KLH)
  navy line  revegetation sub-KHG (planned intervention "revegetate_fire")
  magenta dashed  licences
  bars below: each burn group (once, twice, 3+, new) split by condition now. Output <code>/fullkhg_map.png
overview: KHG locations on an Indonesia map with leader lines to one aligned stacked bar per KHG (burned land by condition and
  plantation, plus new burns not in KLH). Output fullkhg_overview.png. Areas from <code>/full_area.csv (ee_fullkhg.py collect).
"""
import argparse
import io
import json
import math
import zipfile

import ee
import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import requests
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import ListedColormap  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402
from rasterio.io import MemoryFile  # noqa: E402

import pilot as P  # noqa: E402
import ee_condition as E  # noqa: E402
import ee_fullkhg as F  # noqa: E402

plt.rcParams.update({"hatch.linewidth": 0.5, "font.family": "DejaVu Sans"})
HATCH = {1: ("////", "Burned once"), 2: ("xxxx", "Burned twice"), 3: ("++++++", "Burned 3 times or more")}
NEWC, SUBC, LICC = "#e31a1c", "#08306b", "#c51b7d"
import os  # noqa: E402
# thousands separator: Indonesian dot by default; FMT_EN=1 for English decks (comma)
fmt = (lambda v: f"{v:,.0f}") if os.environ.get("FMT_EN") else (lambda v: f"{v:,.0f}".replace(",", "."))  # noqa: E731
SGROUP = {1: "Once (KLH)", 2: "Twice (KLH)", 3: "3+ times (KLH)", 4: "2025-26, not in KLH"}
GROUP = {1: "Burned once (KLH)", 2: "Burned twice (KLH)", 3: "Burned 3+ times (KLH)", 4: "Burned 2025-26, missing from KLH"}


def khg_name(code):
    reg = pd.read_csv(P.WS + "re-peat/reports/national_profile/operational/profile.csv")
    m = reg[reg.khg_id == "KHG." + code]
    return " ".join(m.nama.iloc[0].replace("KHG ", "").replace("Sungai ", "").split()) if len(m) else code


def rc_of(df):
    """Report class: plantation overrides the condition class."""
    return np.where(df.plantation == "oil palm", 35, np.where(df.plantation == "pulpwood", 80, df.cls))


def download(code, km2):
    img = ee.Image(f"{F.ASSET}/full_{E.sid(code)}")
    proj = img.select("cls").projection()
    mb = img.select("mb")
    rc = img.select("cls").where(mb.eq(35), 35).where(mb.eq(80).Or(mb.eq(9)), 80)
    newb = img.select("nb").eq(1).And(img.select("klh2526").eq(0)).And(mb.neq(35)).And(mb.neq(80)).And(mb.neq(9))
    burned = img.select("times").gt(0).Or(newb)
    scale = 40 if km2 < 2500 else 60
    f = int(scale / 20)
    rcl = rc.updateMask(burned).reduceResolution(ee.Reducer.mode(), maxPixels=f * f + 4).reproject(proj.atScale(scale))
    nbl = newb.reduceResolution(ee.Reducer.max(), maxPixels=f * f + 4).reproject(proj.atScale(scale))
    out = ee.Image.cat([rcl.unmask(0).rename("rc"), nbl.unmask(0).rename("nb")]).toByte()
    # tile the download: one request over a whole KHG runs out of EE user memory
    bb = img.geometry().bounds().coordinates().get(0).getInfo()
    xs_, ys_ = [p[0] for p in bb], [p[1] for p in bb]
    x0, x1, y0, y1 = min(xs_), max(xs_), min(ys_), max(ys_)
    step = 0.25
    nx, ny = math.ceil((x1 - x0) / step), math.ceil((y1 - y0) / step)
    res = scale / 111320
    W, H = math.ceil((x1 - x0) / res), math.ceil((y1 - y0) / res)
    RC, NB = np.zeros((H, W), np.uint8), np.zeros((H, W), np.uint8)
    for i in range(nx):
        for j in range(ny):
            tx0, ty1 = x0 + i * step, y1 - j * step
            tx1, ty0 = min(x1, tx0 + step), max(y0, ty1 - step)
            url = out.getDownloadURL({"region": ee.Geometry.Rectangle([tx0, ty0, tx1, ty1]), "crs": "EPSG:4326",
                                      "crs_transform": [res, 0, tx0, 0, -res, ty1], "format": "GEO_TIFF"})
            tif = b""
            for attempt in range(4):
                try:
                    tif = requests.get(url, timeout=900).content
                    break
                except Exception:  # noqa: BLE001
                    F.wait_dns()
            if tif[:2] == b"PK":
                z = zipfile.ZipFile(io.BytesIO(tif)); tif = z.read([n for n in z.namelist() if n.endswith(".tif")][0])
            if tif[:1] == b"{":
                raise RuntimeError(tif[:300])
            with MemoryFile(tif) as m, m.open() as s:
                a, b_ = s.read(1), s.read(2)
                r0, c0 = round((y1 - s.bounds.top) / res), round((s.bounds.left - x0) / res)
                hh, ww = min(a.shape[0], H - r0), min(a.shape[1], W - c0)
                RC[r0:r0 + hh, c0:c0 + ww] = a[:hh, :ww]; NB[r0:r0 + hh, c0:c0 + ww] = b_[:hh, :ww]
    from rasterio.coords import BoundingBox
    return RC, NB, BoundingBox(x0, y1 - H * res, x0 + W * res, y1)


def khg_map(codes, slide=False):
    """slide=True: landscape figure for a 16:9 slide content box (map left, legends and bars right, no title or source line;
    output <code>/fullkhg_slide.png). The downloaded raster is cached in <code>/fullkhg_raster.npz."""
    for code in codes:
        F.wait_dns()
        A = pd.read_csv(P.OUT + code + "/full_area.csv")
        kg, b, s, lic = F.vectors(code)
        km2 = kg.to_crs(kg.estimate_utm_crs()).area.iloc[0] / 1e6
        cache = P.OUT + code + "/fullkhg_raster.npz"
        if os.path.exists(cache):
            z_ = np.load(cache)
            from rasterio.coords import BoundingBox
            rc, nb, bd = z_["rc"], z_["nb"], BoundingBox(*z_["bd"])
        else:
            rc, nb, bd = download(code, km2)
            np.savez_compressed(cache, rc=rc, nb=nb, bd=np.array([bd.left, bd.bottom, bd.right, bd.top]))
        cm = np.full(rc.shape, np.nan)
        for i, k in enumerate(E.RORDER, 1):
            cm[rc == k] = i
        ext = (bd.left, bd.right, bd.bottom, bd.top)
        w, h = bd.right - bd.left, bd.top - bd.bottom
        if slide:
            mw = min(7.5, 5.6 * w / h)                         # map 5.6 in high
            fig = plt.figure(figsize=(mw + 7.4, 5.75), dpi=200)
            og = fig.add_gridspec(1, 2, width_ratios=[mw, 7.4], wspace=.42)
            ax = fig.add_subplot(og[0, 0])
            gs = og[0, 1].subgridspec(2, 2, height_ratios=[3.1, 2.4], hspace=.12, wspace=.0)
        else:
            mh = min(12.5, max(4, 10.6 * h / w))
            fig = plt.figure(figsize=(11.7, mh + 4.6), dpi=160)
            gs = fig.add_gridspec(3, 2, height_ratios=[mh, 2.1, 2.2], hspace=.12, wspace=.05)
            ax = fig.add_subplot(gs[0, :])
        try:
            import contextily as cx
            from pyproj import Transformer
            im, e2 = cx.bounds2img(bd.left, bd.bottom, bd.right, bd.top, ll=True, n_connections=1,
                                   source="https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}")
            t = Transformer.from_crs(3857, 4326, always_xy=True)
            x0, y0 = t.transform(e2[0], e2[2]); x1, y1 = t.transform(e2[1], e2[3])
            ax.imshow(im, extent=(x0, x1, y0, y1), zorder=0)
            ax.imshow(np.ones((2, 2, 3)), extent=(x0, x1, y0, y1), alpha=.4, zorder=.5)
        except Exception as ex:  # noqa: BLE001
            print("basemap failed:", ex)
        ax.imshow(cm, extent=ext, cmap=ListedColormap([E.RCLS[k][0] for k in E.RORDER]), vmin=.5, vmax=len(E.RORDER) + .5,
                  interpolation="nearest", zorder=1)
        for t_, (hp, _) in HATCH.items():
            sub = b[b.times == t_]
            if len(sub):
                sub.plot(ax=ax, facecolor="none", edgecolor="#1b1b1b", hatch=hp, linewidth=0, zorder=2, alpha=.5)
        # new burns not in KLH: red outline (white halo) from the raster mask
        if nb.any():
            xs = np.linspace(bd.left, bd.right, nb.shape[1]); ys = np.linspace(bd.top, bd.bottom, nb.shape[0])
            ax.contour(xs, ys, nb.astype(float), levels=[.5], colors="white", linewidths=1.4 if slide else 2.2, zorder=3)
            ax.contour(xs, ys, nb.astype(float), levels=[.5], colors=NEWC, linewidths=.7 if slide else 1.1, zorder=3.1)
        rv = s[s["sub"] == 1]
        if len(rv):
            rv.boundary.plot(ax=ax, color="white", linewidth=2.4, zorder=3.5)
            rv.boundary.plot(ax=ax, color=SUBC, linewidth=1.2, zorder=3.6)
        if len(lic):
            lic.boundary.plot(ax=ax, color=LICC, linewidth=.8, linestyle=(0, (5, 2.5)), zorder=4)
        kg.boundary.plot(ax=ax, color="black", linewidth=1, zorder=4.5)
        ax.set_xlim(*ext[:2]); ax.set_ylim(*ext[2:]); ax.set_xticks([]); ax.set_yticks([]); ax.set_xlabel(""); ax.set_ylabel("")
        kmdeg = 111.32 * math.cos(math.radians((bd.top + bd.bottom) / 2))
        L_ = [v for v in (1, 2, 5, 10, 20, 50) if v / kmdeg < w * .25][-1]
        sx, sy = bd.left + w * .03, bd.bottom + h * .04
        ax.plot([sx, sx + L_ / kmdeg], [sy, sy], color="black", lw=3, solid_capstyle="butt", zorder=5)
        ax.text(sx + L_ / kmdeg / 2, sy + h * .012, f"{L_} km", ha="center", fontsize=8, zorder=5, bbox=dict(fc="white", ec="none", alpha=.7, pad=1))
        if not slide:
          ax.set_title(f"{khg_name(code)} ({code})\nBurned peat: condition now, plantations, burn history and new burns 2025-2026",
                     fontsize=12, loc="left")
        # areas: burned land only (KLH or new)
        A["rc"] = rc_of(A)
        A["new"] = (A.new_2526 == 1) & ~A.rc.isin([35, 80])   # drops inside plantations: harvest/replanting, not new burns
        k_ = A[A.times_burned > 0].assign(grp=lambda d: d.times_burned.clip(1, 3))
        n_ = A[A.new].assign(grp=4)                              # can overlap the KLH rows (re-burn of land burned before)
        a = pd.concat([k_, n_])
        burned_ha = A[(A.times_burned > 0) | A.new].ha.sum()
        lx = fig.add_subplot(gs[0, 0] if slide else gs[1, 0]); lx.axis("off")
        hx = fig.add_subplot(gs[0, 1] if slide else gs[1, 1]); hx.axis("off")
        lfs = 7.4 if slide else 8.2
        ab = A[(A.times_burned > 0) | A.new]
        h1 = [Patch(color=E.RCLS[k][0], label=f"{E.RCLS[k][1]}  ({fmt(ab[ab.rc == k].ha.sum())} ha)") for k in E.RORDER
              if ab[ab.rc == k].ha.sum() >= 1]
        if slide:
            for hh_ in h1:
                hh_.set_label(hh_.get_label().replace(" (MapBiomas 2025)", "").replace(" (no clear 2026 view, burned 2026)", "")
                              .replace(": full planting", ":\nfull planting").replace(": enrichment planting", ":\nenrichment")
                              .replace(": natural regeneration", ":\nnatural regeneration"))
        lx.legend(handles=h1, title="Colour: condition 2025-26" if slide else "Colour (burned land only): condition 2025-2026",
                  title_fontsize=8.5 if slide else 9, fontsize=lfs,
                  loc="upper left", frameon=False, alignment="left")
        h2 = [Patch(facecolor="white", edgecolor="#1b1b1b", hatch=hp, label=f"{lab} (KLH)  ({fmt(a[a.grp == t_].ha.sum())} ha)")
              for t_, (hp, lab) in HATCH.items() if a[a.grp == t_].ha.sum() >= 1]
        h2 += [Line2D([0], [0], color=NEWC, lw=1.6, label=f"Burned 2025-26 (fire record), missing from KLH  ({fmt(a[a.grp == 4].ha.sum())} ha)"),
               Line2D([0], [0], color=SUBC, lw=1.6, label=f"Revegetation sub-KHG ({fmt(s[s['sub'] == 1].to_crs(6933).area.sum() / 1e4)} ha)"),
               Line2D([0], [0], color=LICC, lw=1.2, linestyle=(0, (5, 2.5)), label="Licence boundary (PBPH / HGU)")]
        if slide:
            for hh_ in h2:
                hh_.set_label(hh_.get_label().replace(" (fire record), missing from KLH", ",\nmissing from KLH").replace(" (PBPH / HGU)", ""))
        hx.legend(handles=h2, title="Hatching and lines" if slide else "Lines and hatching: burn history and boundaries",
                  title_fontsize=8.5 if slide else 9, fontsize=lfs,
                  loc="upper left", frameon=False, alignment="left", handleheight=1.6, handlelength=2.8)
        bx = fig.add_subplot(gs[1, :] if slide else gs[2, :])
        T = a.pivot_table(index="grp", columns="rc", values="ha", aggfunc="sum").reindex(columns=E.RORDER).fillna(0)
        left = np.zeros(len(T)); rows = T.values.sum(1); tot = T.values.sum()
        labels = [(SGROUP if slide else GROUP)[i] for i in T.index]
        for k in E.RORDER:
            v = T[k].values
            bx.barh(labels, v, left=left, color=E.RCLS[k][0], edgecolor="white", linewidth=.4)
            for yy, (l, wd) in enumerate(zip(left, v)):
                if wd > tot * .04:
                    bx.text(l + wd / 2, yy, f"{wd / rows[yy]:.0%}", ha="center", va="center", fontsize=8,
                            color="white" if k in (3, 35, 80, 4) else "black")
            left += v
        if 4 in T.index:                                   # outline the new-burn bar in the map's red
            yy = list(T.index).index(4)
            bx.barh([labels[yy]], [rows[yy]], color="none", edgecolor=NEWC, linewidth=1.6)
        bx.xaxis.set_major_formatter(FuncFormatter(lambda v, _: fmt(v)))
        if slide:
            bx.tick_params(axis="y", labelsize=8.5)
            from matplotlib.ticker import MaxNLocator
            bx.xaxis.set_major_locator(MaxNLocator(5))
        bx.invert_yaxis(); bx.set_xlabel("hectares"); bx.spines[["top", "right"]].set_visible(False)
        if slide:
            bx.set_title("Each burn group by its condition now (share of the group)", fontsize=9, loc="left")
            out = P.OUT + code + "/fullkhg_slide.png"
            fig.savefig(out, bbox_inches="tight", facecolor="white")
            plt.close(fig)
            print(out, flush=True)
            continue
        bx.set_title("Each burn group by its condition now (share of the group). The red row can overlap the rows above: "
                     "land KLH mapped in earlier years that burned again", fontsize=9, loc="left")
        bx.text(0, -.42, "Sources: KLH burned area 2015-2026; Sentinel-2 L2A and Sentinel-1 (Copernicus), dry seasons June-October 2025-2026, and\n"
                 "Sentinel-2 burn-index drop 2025-2026 confirmed by MODIS MCD64A1 / FIRMS (RE-PEAT, pilot); MapBiomas Indonesia Collection 5.0\n"
                 "(2025, CC BY-SA); KLH sub-KHG and licence maps. Method classes after Perdirjen PPKL P.4/2018. Imagery © Google",
                 ha="left", va="top", fontsize=7, color="#555", transform=bx.transAxes)
        out = P.OUT + code + "/fullkhg_map.png"
        fig.savefig(out, bbox_inches="tight", facecolor="white")
        plt.close(fig)
        print(out, flush=True)


def overview(codes):
    """Indonesia map with leader lines from each KHG to its row of an aligned stacked bar chart."""
    rows = []
    for code in codes:
        try:
            A = pd.read_csv(P.OUT + code + "/full_area.csv")
        except FileNotFoundError:
            continue
        A["rc"] = rc_of(A)
        new = (A.new_2526 == 1) & ~A.rc.isin([35, 80])
        a = A[A.times_burned > 0]
        r = dict(code=code, name=khg_name(code))
        r["full"] = a[a.rc.isin([1, 5])].ha.sum()
        r["enrich"] = a[a.rc == 2].ha.sum()
        r["natural"] = a[a.rc == 3].ha.sum()
        r["plant"] = a[a.rc.isin([35, 80])].ha.sum()
        r["new"] = A[new & (A.times_burned == 0)].ha.sum()          # new land, outside every KLH polygon
        r["reburn"] = A[new & (A.times_burned > 0)].ha.sum()        # KLH burned before, burned again 2025-26 and not recorded
        r["reveg_sub_klh"] = A[(A.times_burned > 0) & (A.reveg_sub == 1)].ha.sum()
        rows.append(r)
    D = pd.DataFrame(rows)
    D["tot"] = D[["full", "enrich", "natural", "plant", "new"]].sum(1)
    k = pyogrio.read_dataframe(P.GPKG, layer="khg_337", columns=["khg_code"])
    cen = k.set_index("khg_code").to_crs(6933).centroid.to_crs(4326)
    D["lon"] = [cen[c].x if c in cen.index else 0 for c in D.code]
    D["lat"] = [cen[c].y if c in cen.index else 0 for c in D.code]
    # rows grouped by island (Sumatra on top, then Kalimantan), north to south within each: leader lines fan out with few crossings
    # order rows by the angle seen from the elbow of the leader lines (just right of the map): fewest crossings
    ax_l, ax_r = D.lon.min() - 2.5, D.lon.max() + 2.5
    elb_lon, mid = ax_r + .25 * (ax_r - ax_l), D.lat.mean()
    D["ang"] = np.arctan2(D.lat - mid, elb_lon - D.lon)
    D["isl"] = [0 if c[:1] == "1" else 1 for c in D.code]               # Sumatra rows first, then Kalimantan
    D = D.sort_values(["isl", "ang"], ascending=[True, False]).reset_index(drop=True)
    fig = plt.figure(figsize=(16, 9), dpi=150)
    ax = fig.add_axes([0.0, 0.07, 0.50, 0.84])
    bx = fig.add_axes([0.70, 0.22, 0.28, 0.69])
    x0_, x1_ = D.lon.min() - 2.5, D.lon.max() + 2.5
    y0_, y1_ = D.lat.min() - 2.5, D.lat.max() + 2.5
    ax.set_xlim(x0_, x1_); ax.set_ylim(y0_, y1_); ax.set_aspect("equal", adjustable="datalim")
    try:
        import contextily as cx
        cx.add_basemap(ax, crs="EPSG:4326", source=cx.providers.Esri.WorldGrayCanvas, attribution=False)
    except Exception as ex:  # noqa: BLE001
        print("basemap failed:", ex)
    k.to_crs(4326).plot(ax=ax, color="#9e9e9e", linewidth=0, alpha=.55)
    k[k.khg_code.isin(D.code)].to_crs(4326).plot(ax=ax, color="#555", linewidth=0, alpha=.8)
    ax.set_xticks([]); ax.set_yticks([]); ax.set_xlabel(""); ax.set_ylabel("")
    for sp in ax.spines.values():
        sp.set_visible(False)
    if len(D) <= 8:          # few KHG: try every row order on the drawn map, keep the one whose leader lines cross least
        import itertools
        fig.canvas.draw()
        inv_ = fig.transFigure.inverted()
        pts_ = [inv_.transform(ax.transData.transform((lo, la))) for lo, la in zip(D.lon, D.lat)]
        n_ = len(D)
        ry = [.22 + .69 * (1 - (i + .5) / n_) for i in range(n_)]

        def cross(a1, a2, b1, b2):
            d = lambda p_, q, r: (q[0] - p_[0]) * (r[1] - p_[1]) - (q[1] - p_[1]) * (r[0] - p_[0])  # noqa: E731
            return d(a1, a2, b1) * d(a1, a2, b2) < 0 and d(b1, b2, a1) * d(b1, b2, a2) < 0

        def ncross(order):
            seg = [(tuple(pts_[k]), (.56, ry[i])) for i, k in enumerate(order)]
            return sum(cross(*seg[i], *seg[j]) for i in range(n_) for j in range(i + 1, n_))
        best = min(itertools.permutations(range(n_)), key=ncross)
        print("leader-line crossings:", ncross(best))
        D = D.iloc[list(best)].reset_index(drop=True)
    D.to_csv(P.OUT + "fullkhg_overview.csv", index=False)
    parts = [("full", "#e5a03a", "Bare or open: full planting"), ("enrich", "#9ccf5a", "Young trees: enrichment"),
             ("natural", "#1a7a32", "Forest-like: natural regeneration"), ("plant", "#7a5900", "Oil palm or pulpwood (MapBiomas)"),
             ("new", NEWC, "Burned 2025-26 outside any KLH polygon")]
    n = len(D)
    left = np.zeros(n)
    for col, c, lab in parts:
        bx.barh(range(n), D[col], left=left, color=c, label=lab, edgecolor="white", linewidth=.4,
                hatch="////" if col == "new" else None)
        left += D[col].values
    # re-burns: KLH land burned again in 2025-26 and not recorded; thin red bar under the row (overlaps the colours above)
    bx.barh(np.arange(n) + .36, D.reburn, height=.14, color=NEWC, label="Burned again 2025-26, not recorded by KLH (thin bar)")
    for i, r in D.iterrows():
        bx.text(r.tot + D.tot.max() * .01, i, fmt(r.tot) + " ha", va="center", fontsize=8)
    bx.set_yticks(range(n)); bx.set_yticklabels([f"{r['name']}" for _, r in D.iterrows()], fontsize=8.5)
    bx.invert_yaxis(); bx.xaxis.set_major_formatter(FuncFormatter(lambda v, _: fmt(v)))
    bx.spines[["top", "right"]].set_visible(False); bx.set_xlabel("hectares of burned land 2015-2026")
    bx.set_xlim(0, D.tot.max() * 1.18)
    bx.legend(loc="upper left", bbox_to_anchor=(-0.35, -0.09), ncol=2, fontsize=8, frameon=False)
    # leader lines: KHG centroid (map axes) -> row label (bar axes), via figure coordinates
    fig.canvas.draw()
    inv = fig.transFigure.inverted()
    lab_x = bx.get_yticklabels()[0].get_window_extent().x0 if n else 0
    for i, r in D.iterrows():
        if r.code not in cen.index:
            continue
        p = cen[r.code]
        x0, y0 = inv.transform(ax.transData.transform((p.x, p.y)))
        lx_, ly = inv.transform((lab_x - 6, bx.transData.transform((0, i))[1]))
        elbow = 0.56
        fig.add_artist(Line2D([x0, elbow, lx_], [y0, ly, ly], transform=fig.transFigure, color="#555", lw=.6))
        ax.plot(p.x, p.y, "o", ms=4.5, mfc="white", mec="black", mew=.8, zorder=5)
    ax.text(.01, .01, "Dark grey: sample KHG; light grey: other KHG in the 337 set", transform=ax.transAxes, fontsize=8, color="#333")
    if os.environ.get("NO_TITLE"):                        # slide version: the slide carries the title and the sources
        out = P.OUT + "fullkhg_overview_slide.png"
        fig.savefig(out, facecolor="white", bbox_inches="tight")
        print(out)
        return
    fig.text(.01, .965, "Burned peat land 2015-2026 in the sample KHG: what it needs now, and what the KLH map misses",
             fontsize=14, weight="bold")
    fig.text(.01, .935, "Whole KHG. Condition from Sentinel-2/Sentinel-1 (2025-2026); plantations from MapBiomas 2025; new burns from a "
             "Sentinel-2 burn-index drop with a MODIS/FIRMS fire record.", fontsize=9.5, color="#333")
    fig.text(.01, .02, "Sources: KLH burned area 2015-2026; Copernicus Sentinel-1/2; NASA MODIS MCD64A1 and FIRMS; MapBiomas Indonesia "
             "Collection 5.0 (CC BY-SA); KLH KHG boundaries. Pilot, provisional. Basemap: Esri World Gray Canvas",
             fontsize=7, color="#555")
    out = P.OUT + "fullkhg_overview.png"
    fig.savefig(out, facecolor="white")
    print(out)


if __name__ == "__main__":
    F.wait_dns()
    ee.Initialize(project="ee-danylaksono")
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["khg", "overview", "slide"])
    ap.add_argument("--codes", nargs="+", default=json.load(open(F.TASKS)).keys() if False else ["16.02.01"])
    a = ap.parse_args()
    if a.step in ("khg", "slide"):
        khg_map(a.codes, slide=a.step == "slide")
    else:
        overview(list(json.load(open(F.TASKS)).keys()) if a.codes == ["16.02.01"] else a.codes)
