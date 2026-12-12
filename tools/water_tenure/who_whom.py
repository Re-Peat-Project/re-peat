"""Who could share water with whom: actor-to-actor links across sub-KHG borders (water_tenure.py whom).

Builds on flow_map.py (needs the `build`, `web` and `flow` steps first).
Actors, one per 100/200 m grid point, by precedence:
  1. licence holder: the company named in the 2025 business-licence layer (PERUSAHAAN), typed by IZIN_USAHA
     (PBPH forestry concession, Perkebunan estate crop / oil palm, Tambang mining, HTR/KM community forest licence);
  2. DMPG village (DESA), on land without a licence;
  3. state forest area without a licence;
  4. other land (APL).
Sharing links: for each neighbouring pair of sub-KHG that differ by at least MIN_GAP mm/month in the delivered water balance
(flow_map.MIN_GAP), the land within ZONE_M of the shared border on each side. Link weight = gap (mm/month) x border length (km),
split over the actors on each side by their share of that border land (giver share x receiver share). A link from an actor to
itself (the same company on both sides of a sub-KHG border) is not sharing between holders and is reported apart.
Outputs per KHG in <code>/: who_whom_links.csv (giver, receiver, types, weight, share), who_whom_pairs.csv (per sub-KHG pair:
main giver and receiver at the border), who_whom.png (flow map with two-colour arrows + Sankey of the main links).
Reading: where a surplus sits next to a shortfall and who holds the land on each side. Not a water route: canals, gates and
the peat surface slope are not considered.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.patheffects as pe  # noqa: E402
from matplotlib.patches import FancyArrowPatch, Patch, PathPatch, Rectangle  # noqa: E402
from matplotlib.path import Path as MPath  # noqa: E402
from shapely.ops import polylabel  # noqa: E402

import export_web as EW  # noqa: E402
import flow_map as FM  # noqa: E402
import water_tenure as W  # noqa: E402

plt.rcParams.update({"font.family": "DejaVu Sans"})
ZONE_M = 1000
TOP = 10                                        # actors shown by name on each side of the Sankey
BLUES = FM.BLUES
TCOL = {"Forestry concession (PBPH)": "#d95f02", "Estate crop / oil palm": "#a50026", "Mining": "#525252",
        "Community forest licence": "#e7298a", "Licence (unnamed)": "#999999", "DMPG village": "#7b3294",
        "State forest area": "#1b7837", "Other land (APL)": "#c7a252", "Others": "#bdbdbd"}
MIN_NODE = 0.025                                # Sankey nodes under 2,5% of the between-holder potential go to "Others"


def ltype(izin):
    s = str(izin).upper()
    return ("Forestry concession (PBPH)" if "PBPH" in s else "Estate crop / oil palm" if "KEBUN" in s
            else "Mining" if "TAMBANG" in s else "Community forest licence" if ("HTR" in s or "KM" in s) else "Licence (unnamed)")


def actors(code, utm):
    from repeat_prioritisation.national import overlay as O
    C = W.cfg()
    data, inp = Path(C["data"]), C["inputs"]
    geom = W.khg_geom(code)
    g = pd.read_parquet(W.OUT / code / "water_tenure_grid.parquet")
    g = gpd.GeoDataFrame(g[g.unit_id.notna()].reset_index(drop=True), geometry=None)
    g = g.set_geometry(gpd.points_from_xy(g.lon, g.lat), crs=4326)
    lic = O._read(data / inp["licences"], geom, ["PERUSAHAAN", "IZIN_USAHA"]).to_crs(4326)
    lic["a_lic"] = lic.to_crs(utm).area
    j = gpd.sjoin(g, lic.sort_values("a_lic")[["PERUSAHAAN", "IZIN_USAHA", "geometry"]], how="left", predicate="within")
    j = j[~j.index.duplicated(keep="first")]     # smallest licence wins where licences overlap
    dpg = O._read(data / inp["dmpg"], geom, ["DESA"]).to_crs(4326)
    k = gpd.sjoin(g, dpg[["DESA", "geometry"]], how="left", predicate="within")
    k = k[~k.index.duplicated(keep="first")]
    act, typ = [], []
    for i, r in g.iterrows():
        if r.holder == "Licence":
            name = j.at[i, "PERUSAHAAN"]
            t = ltype(j.at[i, "IZIN_USAHA"]) if isinstance(name, str) else "Licence (unnamed)"
            act.append(name.strip().upper() if isinstance(name, str) else "Licence (unnamed)"); typ.append(t)
        elif isinstance(k.at[i, "DESA"], str):
            act.append("Desa " + k.at[i, "DESA"].strip().title()); typ.append("DMPG village")
        elif r.holder == "Forest area (no licence)":
            act.append("State forest area (no licence)"); typ.append("State forest area")
        else:
            act.append("Other land (APL)"); typ.append("Other land (APL)")
    g["actor"], g["atype"] = act, typ
    return g.to_crs(utm)


def links(code):
    u = gpd.read_file(W.OUT / "web" / code / "subkhg.geojson")
    utm = u.estimate_utm_crs()
    uu = u.to_crs(utm).set_index("unit_id")
    uu["geometry"] = uu.geometry.buffer(0)
    g = actors(code, utm)
    types = g.drop_duplicates("actor").set_index("actor").atype
    P = pd.read_csv(W.OUT / code / "water_sharing_pairs.csv")
    P = P[P.gap >= FM.MIN_GAP]
    L, PP = {}, []
    for _, r in P.iterrows():
        line = uu.loc[r.src].geometry.boundary.intersection(uu.loc[r.dst].geometry.buffer(5))
        zone = line.buffer(ZONE_M)
        s = g[(g.unit_id == r.src) & g.within(zone)].actor.value_counts(normalize=True)
        d = g[(g.unit_id == r.dst) & g.within(zone)].actor.value_counts(normalize=True)
        if s.empty or d.empty:
            continue
        w = r.gap * r.border_km
        for a, sa in s.items():
            for b, sb in d.items():
                L[(a, b)] = L.get((a, b), 0) + w * sa * sb
        PP.append(dict(src=r.src, dst=r.dst, src_no=r.src_no, dst_no=r.dst_no, gap=r.gap, border_km=r.border_km, weight=w,
                       giver=s.index[0], giver_share=s.iloc[0], giver_type=types[s.index[0]],
                       receiver=d.index[0], receiver_share=d.iloc[0], receiver_type=types[d.index[0]]))
    Lk = pd.DataFrame([dict(giver=a, receiver=b, weight=v) for (a, b), v in L.items()])
    Lk["giver_type"], Lk["receiver_type"] = Lk.giver.map(types), Lk.receiver.map(types)
    Lk["self"] = Lk.giver == Lk.receiver
    Lk["share"] = Lk.weight / Lk.weight.sum()
    Lk = Lk.sort_values("weight", ascending=False)
    Lk.round(4).to_csv(W.OUT / code / "who_whom_links.csv", index=False)
    PP = pd.DataFrame(PP)
    PP.round(3).to_csv(W.OUT / code / "who_whom_pairs.csv", index=False)
    return uu, Lk, PP


def two_tone(ax, p, q, w, c0, c1, rad=.18):
    """Curved arrow split in the middle: first half in the giver's colour, second half (with head) in the receiver's."""
    (x0, y0), (x2, y2) = p, q
    mx, my = (x0 + x2) / 2, (y0 + y2) / 2
    dx, dy = x2 - x0, y2 - y0
    cx, cy = mx + rad * dy, my - rad * dx            # control point (same bend as arc3)
    L = np.hypot(dx, dy)
    a, b = 0.06, 0.92                                 # trim at both ends so the arrow stops short of the unit labels
    B = lambda t: ((1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t ** 2 * x2, (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t ** 2 * y2)  # noqa: E731
    ts1, ts2 = np.linspace(a, .52, 20), np.linspace(.5, b, 20)
    halo = [pe.withStroke(linewidth=w + 2.2, foreground="white")]
    ax.add_patch(PathPatch(MPath(np.array([B(t) for t in ts1])), fill=False, lw=w, color=c0, capstyle="butt", zorder=5,
                           path_effects=halo))
    ax.add_patch(FancyArrowPatch(path=MPath(np.array([B(t) for t in ts2])), arrowstyle=f"-|>,head_length={.35 + w * .09:.2f},head_width={.2 + w * .06:.2f}",
                                 mutation_scale=10, lw=w, color=c1, capstyle="butt", zorder=5.1, path_effects=halo))
    return L


def nice(k, n=26):
    """Readable actor label: company names in title case with PT kept, cut at n characters."""
    if k.isupper():
        k = k.title().replace("Pt. ", "PT ").replace("Pt ", "PT ").replace("Cv ", "CV ")
    return k if len(k) <= n else k[: n - 1].rstrip() + "…"


def sankey(ax, Lk):
    """Givers left, receivers right; top TOP actors by name, the rest grouped by type. Self-links left out."""
    S = Lk[~Lk.self].copy()
    tot = S.weight.sum()

    def group(col, tcol):
        w = S.groupby(col).weight.sum()
        top = w[w >= MIN_NODE * tot].nlargest(TOP).index
        return np.where(S[col].isin(top), S[col], "Others"), np.where(S[col].isin(top), S[tcol], "Others")
    S["g"], S["gt"] = group("giver", "giver_type")
    S["r"], S["rt"] = group("receiver", "receiver_type")
    gt = S.groupby("g").gt.first(); rt = S.groupby("r").rt.first()
    F = S.groupby(["g", "r"]).weight.sum().reset_index()
    last = lambda x: x.sort_values(ascending=False).pipe(lambda z: pd.concat([z.drop("Others", errors="ignore"), z.reindex(["Others"]).dropna()]))  # noqa: E731
    gs = last(F.groupby("g").weight.sum()); rs = last(F.groupby("r").weight.sum())
    gap = 0.012 * tot
    H = tot + gap * (max(len(gs), len(rs)) - 1)

    def stack(s):
        y, pos = H, {}
        for k, v in s.items():
            pos[k] = [y, y]                           # top of node, running cursor for bands
            y -= v + gap
        return pos
    gp, rp = stack(gs), stack(rs)
    xL, xR, nw = 0.0, 1.0, 0.035
    F = F.sort_values("weight", ascending=False)
    for _, f in F.sort_values(["g", "r"], key=lambda c: c.map({**{k: i for i, k in enumerate(gs.index)}, **{k: i for i, k in enumerate(rs.index)}})).iterrows():
        y0 = gp[f.g][1]; gp[f.g][1] -= f.weight
        y1 = rp[f.r][1]; rp[f.r][1] -= f.weight
        xs = np.linspace(xL + nw, xR - nw, 40); t = (1 - np.cos(np.pi * (xs - xs[0]) / (xs[-1] - xs[0]))) / 2
        top = y0 + (y1 - y0) * t; bot = top - f.weight
        ax.fill_between(xs, bot, top, color=TCOL[gt[f.g]], alpha=.45, lw=0)
    for side, s, pos, tmap, x, ha in (("g", gs, stack(gs), gt, xL, "right"), ("r", rs, stack(rs), rt, xR - nw, "left")):
        for k, v in s.items():
            y = pos[k][0]
            ax.add_patch(Rectangle((x, y - v), nw, v, color=TCOL[tmap[k]], lw=0))
            lab = f"{nice(k)}  {v / tot:.0%}" if ha == "left" else f"{v / tot:.0%}  {nice(k)}"
            ax.text(x - .01 if ha == "right" else x + nw + .01, y - v / 2, lab, ha=ha, va="center", fontsize=7.6)
    ax.set_xlim(-.62, 1.72); ax.set_ylim(-gap, H + gap); ax.axis("off")
    ax.text(xL + nw / 2, H + gap * 2.2, "Wetter side (could give)", ha="center", fontsize=9, weight="bold")
    ax.text(xR - nw / 2, H + gap * 2.2, "Drier side (could receive)", ha="center", fontsize=9, weight="bold")


def figure(code, uu, Lk, PP, slide=False):
    br = EW.breaks(uu.u_wb_mean.to_numpy())
    fig = plt.figure(figsize=(12.4, 5.5) if slide else (16, 9), dpi=300 if slide else 200)
    ax = fig.add_axes([0.0, 0.0, 0.45, 0.9] if slide else [0.005, 0.12, 0.46, 0.8])
    uu.plot(ax=ax, color=[BLUES[int(k)] for k in uu.wb_class], edgecolor="white", linewidth=.8)
    gpd.GeoSeries([uu.union_all()], crs=uu.crs).boundary.plot(ax=ax, color="#4d4d4d", linewidth=1)
    lab = {}
    for i, r in uu.iterrows():
        gg = r.geometry
        gg = max(gg.geoms, key=lambda x: x.area) if gg.geom_type == "MultiPolygon" else gg
        lab[i] = polylabel(gg, tolerance=20)
    wmax = PP.weight.max()
    for _, r in PP.sort_values("weight").iterrows():
        p, q = lab[r.src], lab[r.dst]
        two_tone(ax, (p.x, p.y), (q.x, q.y), 1 + 6 * r.weight / wmax, TCOL[r.giver_type], TCOL[r.receiver_type])
    for i, p in lab.items():
        ax.text(p.x, p.y, str(int(uu.loc[i, "no"])), fontsize=6.8, ha="center", va="center", zorder=7, weight="bold",
                bbox=dict(boxstyle="circle,pad=0.22", fc="white", ec="#555", lw=.5))
    ax.set_aspect("equal"); ax.set_axis_off()
    sx = fig.add_axes([0.5, 0.2, 0.5, 0.75] if slide else [0.5, 0.25, 0.49, 0.66])
    sankey(sx, Lk)
    selfw = Lk[Lk.self].weight.sum() / Lk.weight.sum()
    types = [t for t in TCOL if t in set(Lk.giver_type) | set(Lk.receiver_type)]
    hs = [Patch(color=TCOL[t], label=t) for t in types]
    lx = fig.add_axes([0.5, 0.0, 0.5, 0.19] if slide else [0.5, 0.07, 0.49, 0.16]); lx.axis("off")
    l1 = lx.legend(handles=hs, loc="upper left", ncol=3, frameon=False, fontsize=8.3, title="Who holds the land at the border",
                   title_fontsize=9, alignment="left")
    lx.add_artist(l1)
    cls = [Patch(facecolor=BLUES[i], edgecolor="#bbb", label=f"{br[i]:.0f}–{br[i + 1]:.0f}") for i in range(len(br) - 1)]
    lx.legend(handles=cls, loc="lower left", ncol=5, frameon=False, fontsize=8, title="Water balance of the sub-KHG, mm per month (darker = more water)",
              title_fontsize=8.6, alignment="left", bbox_to_anchor=(0, -.08))
    note = (f"Arrow: wetter → drier neighbouring sub-KHG; tail colour = who holds the border land on the wetter side, head = on the drier side; "
            f"width = gap × border length. Sankey: all border land split by holder, sharing between different holders only "
            f"({selfw:.0%} of the potential is the same company on both sides, left out).")
    if slide:
        fig.text(.005, .985, "Arrow: wetter → drier neighbour. Tail colour = holder on the wetter side,\nhead = on the drier side; width = gap × border length. "
                 f"Sankey leaves out the\nsame company on both sides ({selfw:.0%} of the potential).", fontsize=8.3, color="#333", va="top", linespacing=1.3)
    if not slide:
        fig.text(.01, .965, f"{EW.NAMES[code]} ({code}): who could share water with whom", fontsize=15, weight="bold")
        fig.text(.01, .937, "Neighbouring sub-KHG that differ by 5 mm per month or more; holders of the land within 1 km of the shared border.",
                 fontsize=10, color="#333")
        import textwrap
        fig.text(.01, .085, "\n".join(textwrap.wrap(note, 125)), fontsize=8, color="#444", va="top")
        fig.text(.01, .008, "Sources: RE-PEAT sub-KHG prioritisation and water balance (CHIRPS, MOD16); business licences 2025; "
                 "forest area 2023; DMPG villages. Not a water route: canals, gates and slope not considered. Pilot.", fontsize=7.5, color="#555")
    out = W.OUT / code / ("slide_whom.png" if slide else "who_whom.png")
    fig.savefig(out, facecolor="white")
    plt.close(fig)
    return out, selfw


def main(codes, slide=False):
    for code in codes:
        uu, Lk, PP = links(code)
        out, selfw = figure(code, uu, Lk, PP, slide=slide)
        bt = Lk[~Lk.self].groupby(["giver_type", "receiver_type"]).weight.sum() / Lk.weight.sum()
        print(code, out, "links", len(Lk), "self", round(selfw, 3))
        print(bt.sort_values(ascending=False).head(8).round(3).to_string())
        print(Lk[~Lk.self].head(8)[["giver", "receiver", "share"]].round(3).to_string(index=False), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:] or list(W.CODES))
