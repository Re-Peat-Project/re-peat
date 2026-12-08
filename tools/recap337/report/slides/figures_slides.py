"""Extra figures for the 337-KHG presentation (Bahasa Indonesia), same theme as report/figures.py.

  python figures_slides.py

Reads  _exports/KLH_kawasan_hutan_337KHG_20261201/ (kawasan_337KHG_long.csv, RE-PEAT_337KHG_spasial_kawasan_hutan.gpkg),
       repeat-sitmat/assets/geo/adm1.geojson.
Writes report/slides/figures/*.png:
  kawasan_ringkas      share of area, blocks and budget by forest-area group (100% bars)
  kawasan_provinsi     budget per province, kawasan hutan against APL
  kawasan_peta         national map: share of each KHG inside kawasan hutan
  kawasan_contoh       Mendahara-Batanghari: forest-area groups with the two block types
  intervensi_subkhg    sub-KHG area and count per intervention
  sekat_kawasan        sekat terhitung per forest-area group
  luas_anggaran        share of KHG area and budget by forest-area group
  tanpa_kanal_peta     the 50 KHG without a block design, by reason, on the national map
  tanpa_kanal_contoh   four of them on satellite imagery (Esri World Imagery tiles) with the mapped canals
  luar_khg             sekat terhitung beyond their KHG boundary (layer sekat_di_luar_khg): two example KHG
  --lang en            English labels and number format, to report/slides/figures/en/
"""
import os
import sys

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import figures as F  # noqa: E402  (theme, idn, save path set below)

WS = F.WS
from _paths import PKG_GPKG, KLH  # noqa: E402
EN, tr = F.EN, F.tr                     # --lang en is read by figures.py from the same command line
OUT = os.path.join(HERE, "figures", "en") if EN else os.path.join(HERE, "figures")
os.makedirs(OUT, exist_ok=True)
KDIR = KLH
G = KDIR + "RE-PEAT_337KHG_spasial_kawasan_hutan.gpkg"
EX = "15.05-07-10.01"
INK, TEAL, MUTED, RULE, ORANGE, RED = F.INK, F.TEAL, F.MUTED, F.RULE, F.ORANGE, F.RED
idn = F.idn
KEL = ["Hutan Konservasi", "Hutan Lindung", "Hutan Produksi (HP, HPT)", "Hutan Produksi Konversi (HPK)", "APL", "Tubuh air",
       "Belum terdefinisi"]
KCOL = {"Hutan Konservasi": "#00594f", "Hutan Lindung": "#1f8a7a", "Hutan Produksi (HP, HPT)": "#5fb3a3",
        "Hutan Produksi Konversi (HPK)": "#a9d8cd", "APL": "#f4892a", "Tubuh air": "#9fc5e8", "Belum terdefinisi": "#d5dbd8"}
SHORT = ({"Hutan Konservasi": "Conservation", "Hutan Lindung": "Protection", "Hutan Produksi (HP, HPT)": "Production (HP, HPT)",
          "Hutan Produksi Konversi (HPK)": "Convertible (HPK)", "APL": "Non-forest land (APL)", "Tubuh air": "Water body",
          "Belum terdefinisi": "Undefined"} if EN else
         {"Hutan Konservasi": "Konservasi", "Hutan Lindung": "Lindung", "Hutan Produksi (HP, HPT)": "Produksi (HP, HPT)",
          "Hutan Produksi Konversi (HPK)": "HPK", "APL": "APL", "Tubuh air": "Tubuh air", "Belum terdefinisi": "Belum terdefinisi"})
STATUS = {"Kawasan hutan": tr("Kawasan hutan", "Forest estate"), "APL": tr("APL", "Non-forest land (APL)"),
          "Lainnya": tr("Lainnya", "Other")}
STAR = tr("* termasuk revegetasi dan pompa: estimasi tambahan, di luar standar",
          "* includes revegetation and pumps, outside the cost standard")


def save(fig, name):
    fig.savefig(os.path.join(OUT, name + ".png"))
    plt.close(fig)
    print("figure", name)


def long():
    L = pd.read_csv(KDIR + "kawasan_337KHG_long.csv", dtype={"khg_code": str})
    L["prov1"] = L.provinsi.astype(str).str.split(",").str[0].str.strip()
    return L


def metrics(L, keys):
    """Bar labels with the totals of the forest-area table itself."""
    s = L[["luas_ha", "sekat_terhitung", "sekat_perkiraan", "anggaran_miliar"]].sum()
    lab = {"luas_ha": tr(f"Luas KHG\n({idn(s.luas_ha / 1e6, 1)} juta ha)", f"KHG area\n({idn(s.luas_ha / 1e6, 1)} million ha)"),
           "sekat_terhitung": tr(f"Sekat terhitung\n({idn(s.sekat_terhitung)})", f"Computed blocks\n({idn(s.sekat_terhitung)})"),
           "sekat_perkiraan": tr(f"Sekat perkiraan\n({idn(s.sekat_perkiraan)})", f"Estimated blocks\n({idn(s.sekat_perkiraan)})"),
           "anggaran_miliar": tr(f"Anggaran*\n(Rp {idn(s.anggaran_miliar / 1000, 1)} triliun)",
                                 f"Budget*\n(IDR {idn(s.anggaran_miliar / 1000, 1)} trillion)")}
    return [(k, lab[k]) for k in keys]


def fig_ringkas(L):
    met = metrics(L, ["luas_ha", "sekat_terhitung", "sekat_perkiraan", "anggaran_miliar"])
    t = L.groupby("kelompok")[[m for m, _ in met]].sum().reindex(KEL).fillna(0)
    sh = t / t.sum() * 100
    fig, ax = plt.subplots(figsize=(10, 3.6))
    y = np.arange(len(met))[::-1]
    for j, (m, lab) in enumerate(met):
        left = 0
        for k in KEL:
            v = sh.at[k, m]
            ax.barh(y[j], v, left=left, color=KCOL[k], height=.62, edgecolor="white", lw=.8)
            if v >= 5:
                ax.text(left + v / 2, y[j], f"{idn(v)}%", ha="center", va="center", fontsize=9,
                        color="white" if k in KEL[:3] or k == "APL" else INK, fontweight="semibold")
            left += v
    ax.set_yticks(y, [lab for _, lab in met], fontsize=9.5)
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    ax.axvline(sh.loc[KEL[:4]].sum()["luas_ha"], color=INK, lw=.8, ls=":", ymin=.76, ymax=.98)
    ax.legend([Patch(color=KCOL[k]) for k in KEL[:6]], [SHORT[k] for k in KEL[:6]], ncol=6, frameon=False, fontsize=8.5,
              loc="upper center", bbox_to_anchor=(.5, -.12))
    ax.spines[["left", "bottom"]].set_visible(False)
    ax.tick_params(left=False)
    fig.text(.99, -.04, STAR, ha="right", fontsize=7.5, color=MUTED)
    save(fig, "kawasan_ringkas")


def fig_provinsi(L):
    t = L.groupby(["prov1", "status"]).anggaran_miliar.sum().unstack().fillna(0)
    t = t[t.sum(axis=1) > 1].sort_values("Kawasan hutan", ascending=True)
    t = t.loc[t.sum(axis=1).sort_values().index]
    fig, ax = plt.subplots(figsize=(10, 5.2))
    y = np.arange(len(t))
    ax.barh(y, t["Kawasan hutan"], color=TEAL, height=.7, label=STATUS["Kawasan hutan"])
    ax.barh(y, t["APL"], left=t["Kawasan hutan"], color=ORANGE, height=.7, label=STATUS["APL"])
    ax.barh(y, t.get("Lainnya", 0), left=t["Kawasan hutan"] + t["APL"], color="#d5dbd8", height=.7, label=STATUS["Lainnya"])
    for i, (p, r) in enumerate(t.iterrows()):
        tot = r.sum()
        sh_ = idn(r['Kawasan hutan'] / tot * 100)
        ax.text(tot + 15, i, tr(f"Rp {idn(tot)} miliar; {sh_}% di kawasan hutan", f"IDR {idn(tot)} billion; {sh_}% in forest estate"),
                va="center", fontsize=8, color=MUTED)
    ax.set_yticks(y, t.index, fontsize=9)
    ax.set_xlabel(tr("Anggaran KHG dengan desain sekat (Rp miliar)*, menurut provinsi pertama KHG",
                     "Budget of the KHG with a block design (IDR billion)*, by the KHG's first province"))
    ax.set_xlim(0, t.sum(axis=1).max() * 1.55)
    ax.legend(frameon=False, fontsize=9, loc="lower right")
    fig.text(.99, -.02, STAR, ha="right", fontsize=7.5, color=MUTED)
    save(fig, "kawasan_provinsi")


def fig_peta(L):
    khg = gpd.read_file(G, layer="khg_337")
    s = L.groupby(["khg_code", "status"]).luas_ha.sum().unstack().fillna(0)
    sh = (s["Kawasan hutan"] / s.sum(axis=1) * 100).rename("sh")
    khg = khg.merge(sh, left_on="khg_code", right_index=True)
    adm = gpd.read_file(F.ADM1)
    fig, ax = plt.subplots(figsize=(11, 4.6))
    adm.plot(ax=ax, color="#e9ecea", edgecolor="white", linewidth=.3)
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list("kh", [ORANGE, "#f6d9b4", "#cfe8e2", "#00594f"])
    khg.plot(ax=ax, column="sh", cmap=cmap, vmin=0, vmax=100, edgecolor="none")
    ax.set_xlim(94.5, 141.5)
    ax.set_ylim(-9.5, 6.5)
    ax.set_axis_off()
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(0, 100))
    cax = fig.add_axes([.08, .2, .22, .03])
    cb = fig.colorbar(sm, cax=cax, orientation="horizontal")
    cb.set_label(tr("Bagian luas KHG di kawasan hutan (%)", "Share of KHG area in forest estate (%)"), fontsize=8.5)
    cb.ax.tick_params(labelsize=8)
    cb.outline.set_visible(False)
    save(fig, "kawasan_peta")


def fig_contoh():
    kx = gpd.read_file(G, layer="khg_337_kawasan", where=f"khg_code = '{EX}'").to_crs(32748)
    th = gpd.read_file(G, layer="sekat_terhitung", where=f"khg_code = '{EX}'").to_crs(32748)
    pk = gpd.read_file(G, layer="sekat_perkiraan", where=f"khg_code = '{EX}'").to_crs(32748)
    kn = gpd.read_file(G, layer="kanal", where=f"khg_code = '{EX}'").to_crs(32748)
    fig, ax = plt.subplots(figsize=(10, 6.2))
    for k in KEL:
        p = kx[kx.kelompok == k]
        if len(p):
            p.plot(ax=ax, color=KCOL[k], edgecolor="none", alpha=.85)
    kn[kn.kelas_kanal.astype(str).str.contains("Tersier", case=False)].plot(ax=ax, color="white", lw=.25, alpha=.7)
    kn[~kn.kelas_kanal.astype(str).str.contains("Tersier", case=False)].plot(ax=ax, color="#ffffff", lw=.7)
    kx.dissolve().boundary.plot(ax=ax, color=INK, lw=.8)
    pk.plot(ax=ax, color="#ffe08a", markersize=7, edgecolor=INK, linewidth=.3, zorder=4)
    th.plot(ax=ax, color=RED, marker="^", markersize=26, edgecolor="white", linewidth=.4, zorder=5)
    ax.set_axis_off()
    a = kx.assign(a=kx.area).groupby("kelompok").a.sum()
    present = [k for k in KEL if k in a.index and a[k] / a.sum() >= .005]
    hand = [Patch(color=KCOL[k], label=f"{SHORT[k]} ({idn(a[k] / a.sum() * 100)}%)") for k in present]
    hand += [Line2D([], [], marker="^", ls="", color=RED, markeredgecolor="white", markersize=8,
                    label=tr(f"Sekat terhitung ({idn(len(th))})", f"Computed blocks ({idn(len(th))})")),
             Line2D([], [], marker="o", ls="", color="#ffe08a", markeredgecolor=INK, markersize=5,
                    label=tr(f"Sekat perkiraan ({idn(len(pk))})", f"Estimated blocks ({idn(len(pk))})")),
             Line2D([], [], color="#bbbbbb", lw=1.5, label=tr("Kanal (putih pada peta)", "Canals (white on the map)"))]
    leg = ax.legend(handles=hand, frameon=True, fontsize=8.5, loc="upper left", bbox_to_anchor=(1.0, 1.0), facecolor="#f3f5f4",
                    edgecolor="none")
    x0, y0, x1, y1 = kx.total_bounds
    ax.plot([x1 - 12000, x1 - 2000], [y0 + 1500] * 2, color=INK, lw=2)
    ax.text(x1 - 7000, y0 + 2500, "10 km", ha="center", fontsize=8)
    save(fig, "kawasan_contoh")
    return {"th": len(th), "pk": len(pk)}


def fig_intervensi():
    s = gpd.read_file(G, layer="sub_khg", columns=["intervention", "area_km2"], read_geometry=False) if False else \
        __import__("pyogrio").read_dataframe(G, layer="sub_khg", columns=["intervention", "area_km2"], read_geometry=False)
    lab = ({"close_canals": "Canal infill\n(peat protection function)", "block": "Canal blocks",
            "maintain": "Maintenance\nand monitoring", "block_water": "Blocks and\nwater supply",
            "revegetate_fire": "Revegetation and\nfire preparedness", "block_wells": "Blocks and\ndeep wells"} if EN else
           {"close_canals": "Penimbunan kanal\n(fungsi lindung gambut)", "block": "Sekat kanal", "maintain": "Pemeliharaan\ndan pemantauan",
            "block_water": "Sekat dan\npasokan air", "revegetate_fire": "Revegetasi dan\nsiaga api", "block_wells": "Sekat dan\nsumur bor"})
    col = {"close_canals": "#00594f", "block": TEAL, "maintain": "#8c8c8c", "block_water": "#3b6ea8", "revegetate_fire": RED,
           "block_wells": ORANGE}
    t = s.groupby("intervention").agg(n=("area_km2", "size"), km2=("area_km2", "sum")).reindex(list(lab))
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.8), gridspec_kw={"wspace": .5})
    y = np.arange(len(t))[::-1]
    for ax, c, ttl, f in ((axs[0], "km2", tr("Luas sub-KHG (ribu ha)", "Sub-KHG area (thousand ha)"), lambda v: v / 10),
                          (axs[1], "n", tr("Jumlah sub-KHG", "Number of sub-KHG"), lambda v: v)):
        v = f(t[c].to_numpy())
        ax.barh(y, v, color=[col[i] for i in t.index], height=.65)
        for yy, vv in zip(y, v):
            ax.text(vv + v.max() * .02, yy, idn(vv), va="center", fontsize=8.5)
        ax.set_yticks(y, [lab[i] for i in t.index], fontsize=8.5)
        ax.set_title(ttl, fontsize=10)
        ax.set_xlim(0, v.max() * 1.2)
        ax.spines[["left"]].set_visible(False)
        ax.tick_params(left=False)
    save(fig, "intervensi_subkhg")
    return {"n_sub": int(t.n.sum())}


def fig_sekat_kawasan(L):
    t = L.groupby("kelompok")[["sekat_terhitung", "sekat_perkiraan"]].sum().reindex(KEL).fillna(0)
    t = t.drop(index=["Tubuh air", "Belum terdefinisi"]).assign(**{}) if False else t
    lab = [SHORT[k] for k in KEL[:5]] + [tr("Tubuh air dan\nbelum terdefinisi", "Water body and\nundefined")]
    v = list(t.sekat_terhitung.iloc[:5]) + [t.sekat_terhitung.iloc[5:].sum()]
    cols = [KCOL[k] for k in KEL[:5]] + ["#d5dbd8"]
    tot = sum(v)
    fig, ax = plt.subplots(figsize=(10, 4.4))
    y = np.arange(len(v))[::-1]
    ax.barh(y, v, color=cols, height=.66)
    for yy, vv in zip(y, v):
        ax.text(vv + tot * .01, yy, f"{idn(vv)}  ({idn(vv / tot * 100)}%)", va="center", fontsize=10)
    ax.set_yticks(y, lab, fontsize=10.5)
    kh = sum(v[:4])
    ax.axhspan(y[3] - .45, y[0] + .45, color="#e6f2ef", zorder=0)
    ax.text(max(v) * 1.28, (y[0] + y[3]) / 2, tr(f"Kawasan hutan\n{idn(kh)} sekat ({idn(kh / tot * 100)}%)",
                                                 f"Forest estate\n{idn(kh)} blocks ({idn(kh / tot * 100)}%)"),
            ha="right", va="center", fontsize=11, color=F.TEAL_D, fontweight="semibold")
    ax.set_xlim(0, max(v) * 1.3)
    ax.set_xlabel(tr(f"Jumlah sekat terhitung (total {idn(tot)})", f"Computed blocks (total {idn(tot)})"))
    ax.spines[["left"]].set_visible(False)
    ax.tick_params(left=False)
    save(fig, "sekat_kawasan")


def fig_luas_anggaran(L):
    met = metrics(L, ["luas_ha", "anggaran_miliar"])
    t = L.groupby("kelompok")[[m for m, _ in met]].sum().reindex(KEL).fillna(0)
    sh = t / t.sum() * 100
    fig, ax = plt.subplots(figsize=(10, 2.6))
    y = np.arange(len(met))[::-1]
    for j, (m, lab) in enumerate(met):
        left = 0
        for k in KEL:
            v = sh.at[k, m]
            ax.barh(y[j], v, left=left, color=KCOL[k], height=.6, edgecolor="white", lw=.8)
            if v >= 5:
                ax.text(left + v / 2, y[j], f"{idn(v)}%", ha="center", va="center", fontsize=9.5,
                        color="white" if k in KEL[:3] or k == "APL" else INK, fontweight="semibold")
            left += v
    ax.set_yticks(y, [lab for _, lab in met], fontsize=10)
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    ax.legend([Patch(color=KCOL[k]) for k in KEL[:6]], [SHORT[k] for k in KEL[:6]], ncol=6, frameon=False, fontsize=8.5,
              loc="upper center", bbox_to_anchor=(.5, -.2))
    ax.spines[["left", "bottom"]].set_visible(False)
    ax.tick_params(left=False)
    fig.text(.99, -.36, STAR, ha="right", fontsize=7.5, color=MUTED)
    save(fig, "luas_anggaran")


GP = PKG_GPKG
KANAL = WS + "_data/kanal_osgm_khg_existing_Indonesia.gpkg"
CCOL = {"primer": "#ffd84d", "sekunder": "#ff9f43", "tersier": "#7fe3ff"}


def unprocessed():
    k = gpd.read_file(GP, layer="khg_337")
    u = k[~k.kategori_akhir.str.startswith("Selesai")].copy()
    u["sebab"] = np.where(u.kategori_akhir.str.contains("Kendala"), "Kendala data",
                          np.where(u.alasan.str.startswith("hanya kanal tersier"), "Hanya kanal tersier", "Tidak ada kanal"))
    return u


def fig_tanpa_kanal_peta():
    u = unprocessed()
    adm = gpd.read_file(F.ADM1)
    col = {"Tidak ada kanal": "#00594f", "Hanya kanal tersier": "#3b9bd6", "Kendala data": RED}
    name = {"Tidak ada kanal": tr("Tidak ada kanal", "No canals"), "Hanya kanal tersier": tr("Hanya kanal tersier", "Tertiary canals only"),
            "Kendala data": tr("Kendala data", "Data constraint")}
    fig, ax = plt.subplots(figsize=(11, 4.6))
    adm.plot(ax=ax, color="#e9ecea", edgecolor="white", linewidth=.3)
    c = u.copy()
    c["geometry"] = c.representative_point()
    for s_ in ["Tidak ada kanal", "Hanya kanal tersier", "Kendala data"]:
        g = c[c.sebab == s_]
        ax.scatter(g.geometry.x, g.geometry.y, s=np.clip(np.sqrt(g.luas_ha) * 1.1, 30 if s_ != "Kendala data" else 90, 400), color=col[s_], alpha=.85,
                   edgecolor="white", lw=.6, label=f"{name[s_]} ({len(g)} KHG, {idn(g.luas_ha.sum())} ha)", zorder=3)
    ax.set_xlim(94.5, 141.5)
    ax.set_ylim(-9.5, 6.5)
    ax.set_axis_off()
    ax.legend(frameon=False, fontsize=12, loc="lower left", markerscale=.9)
    save(fig, "tanpa_kanal_peta")
    return u.groupby("sebab").agg(n=("khg_code", "size"), ha=("luas_ha", "sum")).to_dict()


def panel(ax, code, title, pad=.25):
    import contextily as cx
    import pyogrio
    k = gpd.read_file(GP, layer="khg_337", where=f"khg_code = '{code}'")
    x0, y0, x1, y1 = k.total_bounds
    cxm, cym = (x0 + x1) / 2, (y0 + y1) / 2
    half = max(x1 - x0, y1 - y0) * (.5 + pad) + .005               # square window, so the panels are the same size
    box = (cxm - half, cym - half, cxm + half, cym + half)
    kn = gpd.read_file(KANAL, bbox=box)
    kk = k.to_crs(3857)
    ax.set_xlim(*gpd.GeoSeries.from_xy([box[0], box[2]], [box[1], box[3]], crs=4326).to_crs(3857).x.agg(["min", "max"]))
    ax.set_ylim(*gpd.GeoSeries.from_xy([box[0], box[2]], [box[1], box[3]], crs=4326).to_crs(3857).y.agg(["min", "max"]))
    ax.set_aspect("equal")
    cx.add_basemap(ax, source=cx.providers.Esri.WorldImagery, attribution=False, crs="EPSG:3857")
    if len(kn):
        kn = kn.to_crs(3857)
        cls = kn.KET_KANAL.astype(str).str.lower()
        for key, lw in (("tersier", .6), ("sekunder", 1.0), ("primer", 1.4)):
            g = kn[cls.str.contains(key)]
            if len(g):
                g.plot(ax=ax, color=CCOL[key], lw=lw, zorder=3)
    kk.boundary.plot(ax=ax, color="#ff2d2d", lw=1.8, zorder=4)
    ax.set_axis_off()
    ax.set_title(title, fontsize=9.5, loc="left")
    xr = ax.get_xlim()
    km = (xr[1] - xr[0]) / 1000 * np.cos(np.radians((y0 + y1) / 2))
    bar = [1, 2, 5, 10, 20, 50][int(np.searchsorted([1, 2, 5, 10, 20, 50], km / 5))] if km / 5 < 50 else 50
    bx = xr[0] + (xr[1] - xr[0]) * .05
    by = ax.get_ylim()[0] + (ax.get_ylim()[1] - ax.get_ylim()[0]) * .05
    L_ = bar * 1000 / np.cos(np.radians((y0 + y1) / 2))
    ax.plot([bx, bx + L_], [by, by], color="white", lw=3, zorder=5)
    ax.text(bx + L_ / 2, by, f"{bar} km\n", color="white", fontsize=8, ha="center", va="bottom", zorder=5, fontweight="semibold")


def fig_tanpa_kanal_contoh():
    u = unprocessed().set_index("khg_code")
    ex = [("61.06.08", tr("A. Tidak ada kanal", "A. No canals")), ("14.05.03", tr("B. Tidak ada kanal (pulau kecil)", "B. No canals (small island)")),
          ("62.06.02", tr("C. Hanya kanal tersier", "C. Tertiary canals only")), ("92.01.49", tr("D. Kendala data", "D. Data constraint"))]
    fig, axs = plt.subplots(1, 4, figsize=(17, 5.6), gridspec_kw={"wspace": .05})
    for ax, (code, lab) in zip(axs.flat, ex):
        r = u.loc[code]
        panel(ax, code, f"{lab}\n{r.khg_nama}\n{r.provinsi}, {idn(r.luas_ha)} ha")
    hand = [Line2D([], [], color="#ff2d2d", lw=2, label=tr("Batas KHG", "KHG boundary")),
            Line2D([], [], color=CCOL["primer"], lw=2, label=tr("Kanal primer", "Primary canal")),
            Line2D([], [], color=CCOL["sekunder"], lw=2, label=tr("Kanal sekunder", "Secondary canal")),
            Line2D([], [], color=CCOL["tersier"], lw=2, label=tr("Kanal tersier", "Tertiary canal"))]
    fig.legend(handles=hand, ncol=4, frameon=False, fontsize=9, loc="lower center", bbox_to_anchor=(.5, .0))
    fig.text(.99, .0, tr("Citra: Esri World Imagery (Maxar, Earthstar Geographics). Kanal: peta kanal nasional KLH.",
                         "Imagery: Esri World Imagery (Maxar, Earthstar Geographics). Canals: KLH national canal map."), ha="right",
             fontsize=7, color=MUTED)
    save(fig, "tanpa_kanal_contoh")


NAT = WS + "_data/batas_khg_indonesia.gpkg"
LUAR_EX = [("91.16.16", "A", True), ("14.08.02", "B", False)]   # most blocks outside every KHG (window on the blocks: the KHG is
MARGIN_M = 600                                                   # long and thin); most inside a neighbouring KHG (whole KHG)
# canals reach MARGIN_M beyond the sub-KHG in the block design


def luar_panel(ax, code, letter, x, zoom):
    k = gpd.read_file(G, layer="khg_337", where=f"khg_code = '{code}'")
    utm = k.estimate_utm_crs()
    ku = k.to_crs(utm)
    zone = ku.buffer(MARGIN_M).difference(ku.geometry.iloc[0])
    if zoom:
        pts = pd.concat([gpd.read_file(G, layer=l_, where=f"khg_code = '{code}'").to_crs(utm).geometry
                         for l_ in ("sekat_terhitung", "sekat_di_luar_khg")])
        x0, y0, x1, y1 = pts.buffer(1500).total_bounds
    else:
        x0, y0, x1, y1 = ku.buffer(MARGIN_M * 2).total_bounds
    half = max(x1 - x0, y1 - y0) / 2
    cxm, cym = (x0 + x1) / 2, (y0 + y1) / 2
    box_u = (cxm - half, cym - half, cxm + half, cym + half)
    box = tuple(gpd.GeoSeries.from_xy([box_u[0], box_u[2]], [box_u[1], box_u[3]], crs=utm).to_crs(4326).pipe(
        lambda s: (s.x.min(), s.y.min(), s.x.max(), s.y.max())))
    nat = gpd.read_file(NAT, bbox=box).to_crs(utm)
    kn = gpd.read_file(KANAL, bbox=box).to_crs(utm)
    th = gpd.read_file(G, layer="sekat_terhitung", where=f"khg_code = '{code}'").to_crs(utm)
    ox = gpd.read_file(G, layer="sekat_di_luar_khg", where=f"khg_code = '{code}'").to_crs(utm)
    nat.plot(ax=ax, color="#f3f5f4", edgecolor="#9aa7a3", lw=.6, ls="--", zorder=1)
    zone.plot(ax=ax, color="#fde3c8", edgecolor="none", zorder=2)
    cls = kn.KET_KANAL.astype(str).str.lower()
    kn[cls.str.contains("tersier")].plot(ax=ax, color="#c4cbc8", lw=.3, zorder=3)
    kn[cls.str.contains("sekunder")].plot(ax=ax, color="#6f8f99", lw=.7, zorder=3)
    kn[cls.str.contains("primer")].plot(ax=ax, color="#2f5866", lw=1.2, zorder=3)
    ku.boundary.plot(ax=ax, color=INK, lw=1.4, zorder=4)
    th.plot(ax=ax, marker="^", markersize=46, color=RED, edgecolor="white", lw=.5, zorder=6)
    nb = ox[ox.kelas == "di KHG tetangga"]
    na = ox[ox.kelas != "di KHG tetangga"]
    if len(nb):
        nb.plot(ax=ax, marker="^", markersize=46, color="#5b6b66", edgecolor="white", lw=.5, zorder=7)
    if len(na):
        na.plot(ax=ax, marker="^", markersize=46, facecolor="white", edgecolor=INK, lw=1.0, zorder=7)
    ax.set_xlim(box_u[0], box_u[2]); ax.set_ylim(box_u[1], box_u[3]); ax.set_aspect("equal"); ax.set_axis_off()
    L_ = 10 ** np.floor(np.log10(half * 2 / 5))
    ax.plot([box_u[0] + half * .06, box_u[0] + half * .06 + L_], [box_u[1] + half * .06] * 2, color=INK, lw=2.5, zorder=8)
    ax.text(box_u[0] + half * .06 + L_ / 2, box_u[1] + half * .09, f"{idn(L_ / 1000)} km", ha="center", fontsize=8, zorder=8)
    r = x[x.khg_code == code]
    ax.set_title(f"{letter}. {r.khg_nama.iloc[0]}\n{r.provinsi.iloc[0]}: "
                 + tr(f"{len(th)} sekat di dalam KHG, {len(ox)} di luar", f"{len(th)} blocks inside the KHG, {len(ox)} outside"),
                 fontsize=9.5, loc="left")


def fig_luar_khg():
    import pyogrio
    x = pyogrio.read_dataframe(G, layer="sekat_di_luar_khg", read_geometry=False)
    fig = plt.figure(figsize=(11, 6.2))
    gs_ = fig.add_gridspec(1, 2, wspace=.06)
    for i, (code, letter, zoom) in enumerate(LUAR_EX):
        luar_panel(fig.add_subplot(gs_[i]), code, letter, x, zoom)
    nb = x[x.kelas == "di KHG tetangga"].jarak_dari_khg_m
    na = x[x.kelas != "di KHG tetangga"].jarak_dari_khg_m
    hand = [Line2D([], [], color=INK, lw=1.4, label=tr("Batas KHG", "KHG boundary")),
            Line2D([], [], color="#9aa7a3", lw=.8, ls="--", label=tr("KHG lain", "Other KHG")),
            Patch(color="#fde3c8", label=tr("Zona tepi 600 m", "600 m edge zone")),
            Line2D([], [], color="#2f5866", lw=1.4, label=tr("Kanal primer", "Primary canal")),
            Line2D([], [], color="#6f8f99", lw=.9, label=tr("Kanal sekunder", "Secondary canal")),
            Line2D([], [], marker="^", ls="", color=RED, markeredgecolor="white", markersize=8,
                   label=tr("Sekat terhitung (dihitung)", "Computed block (counted)")),
            Line2D([], [], marker="^", ls="", color="#5b6b66", markeredgecolor="white", markersize=8,
                   label=tr("Di luar: di KHG tetangga", "Outside: in a neighbouring KHG")),
            Line2D([], [], marker="^", ls="", markerfacecolor="white", markeredgecolor=INK, markersize=8,
                   label=tr("Di luar: di luar semua KHG", "Outside: outside every KHG"))]
    fig.legend(handles=hand, ncol=4, frameon=False, fontsize=9, loc="lower center", bbox_to_anchor=(.5, -.04))
    save(fig, "luar_khg")
    return {"n": len(x), "khg": int(x.khg_code.nunique()), "tetangga": len(nb), "luar_semua": len(na),
            "median_m": float(x.jarak_dari_khg_m.median()), "max_m": float(x.jarak_dari_khg_m.max())}


if __name__ == "__main__":
    L = long()
    fig_ringkas(L)
    fig_provinsi(L)
    fig_peta(L)
    print(fig_contoh())
    print(fig_intervensi())
    fig_sekat_kawasan(L)
    fig_luas_anggaran(L)
    print(fig_tanpa_kanal_peta())
    fig_tanpa_kanal_contoh()
    print(fig_luar_khg())
