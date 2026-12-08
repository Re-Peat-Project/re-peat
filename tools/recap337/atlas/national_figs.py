"""Figures and numbers of the national 'at a glance' page of the KHG profile atlas.

    python national_figs.py      ->  <OUT>/national/: facts.json, n_map.png, n_3r.svg, n_waffle.svg, n_prov.svg, n_kawasan.svg
All numbers from the 20261207 deliverables: recap pickle (categories, budget by component), budget items, the R3 cost sheets
(main scenario: villages in rewetting/revegetation areas, regencies), kawasan_337KHG_long.csv, the KHG GeoPackage.
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (DATA, GPKG, R, R3XLSX, OUT, INK, MUTED, RULE, LIGHT, TEAL_D, R1C, R2C, R3C, setup_mpl, fmt)  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

O = OUT + "national/"
CATC = {"1": ("Block design and budget", TEAL_D), "2": ("Analysed, no blocks needed", "#7fb7ad"),
        "3": ("No primary/secondary canals mapped", "#c9c4b5"), "5": ("Too small to design", "#e6e1d6")}
R1PARTS = [("Computed blocks", "biaya_sekat_terhitung_miliar", "#1f4e79"), ("Estimated blocks", "biaya_sekat_perkiraan_miliar", "#4f8fc0"),
           ("Canal infill", "biaya_penimbunan_miliar", "#8fb9dc"), ("Wells, pumps", None, "#cfe1ef")]


def svg(fig, name):
    fig.savefig(O + name, format="svg", transparent=True)


def main():
    os.makedirs(O, exist_ok=True)
    plt = setup_mpl()
    rec = pd.read_pickle(R + "recap337_final.pkl")
    items = pd.read_csv(R + "sekat_estimate_place_items.csv", dtype={"code": str})
    k1 = rec[rec.kat_id == "1"]
    x = pd.read_excel(R3XLSX, sheet_name=None)
    r3k = x["Biaya R3 - per KHG"].rename(columns={"Kode KHG": "code"})
    r3k["code"] = r3k.code.astype(str)
    r3s = x["Biaya R3 - ringkasan"].iloc[0]
    rs = x["Ringkasan"].set_index("Indikator")["337 KHG"]
    r1 = {lab: float(k1[c].sum()) if c else float(k1.biaya_sumur_bor_miliar.sum() + k1.biaya_pompa_miliar.sum()) for lab, c, _ in R1PARTS}
    R1T = sum(r1.values())
    R2T = float(k1.biaya_revegetasi_miliar.sum())
    R3T = float(r3s["Jumlah R3 (Rp miliar, tengah)"])
    F = {"khg": int(len(rec)), "area_ha": float(rec["Luas (ha)"].sum()), "cat": rec.kat_id.value_counts().to_dict(),
         "blocks_computed": float(k1.sekat_terhitung.sum()), "blocks_estimated": float(k1.sekat_perkiraan.sum()),
         "r1": r1, "r1_total": R1T, "r2_total": R2T, "r3_total": R3T,
         "r3_range": [float(r3s["Jumlah R3 (Rp miliar, rendah)"]), float(r3s["Jumlah R3 (Rp miliar, tinggi)"])],
         "r12_range": [float(k1.anggaran_low_miliar.sum()), float(k1.anggaran_high_miliar.sum())],
         "r12_total": float(k1.anggaran_miliar.sum()), "r3_check_sum_per_khg": float(r3k["Jumlah R3 (Rp miliar, tengah)"].sum()),
         "villages": int(rs["Desa (seluruh)"]), "villages_dmpg": int(rs["Desa DMPG/DPG"]), "villages_target": int(rs["Desa target"]),
         "people": float(rs["Penduduk dalam KHG"]), "r3_villages_main": int(r3s["Desa"]),
         "revegetation_ha": None}
    F["revegetation_ha"] = float(items[items.item.eq("revegetation_ha") & items.code.isin(k1.code)].quantity.sum())
    import pyogrio
    F["canal_ps_km"] = float(rec.canal_primer_km.fillna(0).sum() + rec.canal_sekunder_km.fillna(0).sum())
    F["existing_blocks"] = int(pyogrio.read_info(GPKG, layer="sekat_eksisting")["features"])
    tb = pyogrio.read_dataframe(GPKG, layer="kanal_timbun_kawasan", columns=["panjang_m"], read_geometry=False)
    F["infill_km"] = float(tb.panjang_m.sum() / 1000)
    F["infill_segments"] = float(items[items.item.eq("canal_infill_segments") & items.code.isin(k1.code)].quantity.sum())
    lk = pd.read_csv(GPKG.rsplit("/", 1)[0] + "/kawasan_337KHG_long.csv")
    F["kawasan"] = lk.groupby("status")[["luas_ha", "anggaran_miliar", "sekat_terhitung"]].sum().to_dict()
    json.dump(F, open(O + "facts.json", "w"), indent=1, default=float)

    # ---- 1  3R budget bar (mid values), R1 split into its components
    fig, ax = plt.subplots(figsize=(150 / 25.4, 34 / 25.4))
    parts = [(lab, v, c) for (lab, _, c), v in zip(R1PARTS, r1.values())] + [("Revegetation", R2T, R2C), ("Revitalisation", R3T, R3C)]
    tot = sum(v for _, v, _ in parts)
    xl = 0
    small = []
    for lab, v, c in parts:
        ax.barh(0, v, left=xl, color=c, height=.6, edgecolor="white", linewidth=1)
        if v / tot > .075:
            ax.text(xl + v / 2, 0, f"{lab if v / tot > .12 else lab[:8] + '-' + chr(10) + lab[8:]}\n{v / 1000:,.1f} tn", ha="center",
                    va="center", fontsize=6.8 if v / tot > .12 else 6.2,
                    color="white" if c in ("#1f4e79", "#4f8fc0", R2C, R3C) else INK, linespacing=1.15)
        else:
            small.append(f"{lab.lower()} {v / 1000:,.2f} tn")
        xl += v
    ax.plot([0, 0, R1T, R1T], [.38, .46, .46, .38], color=R1C, lw=1.2, solid_capstyle="butt")
    ax.text(R1T / 2, .52, f"Rewetting  IDR {R1T / 1000:,.2f} tn", ha="center", va="bottom", fontsize=7.6, color=R1C, weight="bold")
    ax.text(0, -.42, "Rewetting also includes " + " and ".join(small) + ".", fontsize=6.4, color=MUTED, va="top")
    ax.set_xlim(0, tot); ax.set_ylim(-.62, .85); ax.set_axis_off()
    fig.subplots_adjust(.005, 0, .995, 1)
    svg(fig, "n_3r.svg"); plt.close(fig)

    # ---- 2  waffle of the 337 KHG by result
    fig, ax = plt.subplots(figsize=(62 / 25.4, 30 / 25.4))
    order = [k for k in ("1", "2", "3", "5")]
    cells = sum(([k] * int(F["cat"].get(k, 0)) for k in order), [])
    ncol = 26
    for i, k in enumerate(cells):
        r_, c_ = divmod(i, ncol)
        ax.add_patch(plt.Rectangle((c_, -r_), .82, .82, color=CATC[k][1], lw=0))
    nrow = (len(cells) + ncol - 1) // ncol
    ax.set_xlim(-.2, ncol); ax.set_ylim(-nrow + .6, 1); ax.set_aspect("equal"); ax.set_axis_off()
    fig.subplots_adjust(0, 0, 1, 1)
    svg(fig, "n_waffle.svg"); plt.close(fig)

    # ---- 3  provinces: top 10 by 3R budget, stacked R1/R2/R3
    rec["prov"] = rec.Provinsi.astype(str).str.split(",").str[0].str.strip()
    k1 = rec[rec.kat_id == "1"].copy()
    k1["r1"] = k1.biaya_sekat_terhitung_miliar + k1.biaya_sekat_perkiraan_miliar + k1.biaya_penimbunan_miliar + k1.biaya_sumur_bor_miliar + k1.biaya_pompa_miliar
    k1["r2"] = k1.biaya_revegetasi_miliar
    k1["r3"] = k1.code.map(r3k.set_index("code")["Jumlah R3 (Rp miliar, tengah)"]).fillna(0)
    pv = k1.groupby("prov")[["r1", "r2", "r3"]].sum()
    pv["t"] = pv.sum(axis=1)
    pv = pv.sort_values("t", ascending=False)
    top = pv.head(9)
    rest = pv.iloc[9:].sum()
    rest.name = f"{len(pv) - 9} other provinces"
    top = pd.concat([top, rest.to_frame().T])
    fig, ax = plt.subplots(figsize=(112 / 25.4, 62 / 25.4))
    y = np.arange(len(top))[::-1]
    left = np.zeros(len(top))
    for col, c in (("r1", R1C), ("r2", R2C), ("r3", R3C)):
        ax.barh(y, top[col] / 1000, left=left, color=c, height=.66, edgecolor="white", linewidth=.6)
        left += top[col].values / 1000
    for yi, t_ in zip(y, top.t / 1000):
        ax.text(t_ + .05, yi, f"{t_:,.2f}", va="center", fontsize=6.6)
    ax.set_yticks(y); ax.set_yticklabels(top.index, fontsize=6.8); ax.tick_params(axis="y", length=0)
    ax.set_xlim(0, top.t.max() / 1000 * 1.13); ax.set_xticks([]); ax.spines["bottom"].set_visible(False)
    fig.subplots_adjust(left=.27, right=.99, top=.99, bottom=.01)
    svg(fig, "n_prov.svg"); plt.close(fig)
    F["provinces"] = {k: float(v) for k, v in pv.t.items()}

    # ---- 4  map: 337 KHG coloured by 3R budget per ha (category 1) or by result (others)
    import geopandas as gpd
    from matplotlib.colors import BoundaryNorm, LinearSegmentedColormap
    g = gpd.read_file(GPKG, layer="khg_337", columns=["khg_code", "luas_ha"])
    g["geometry"] = g.geometry.simplify(.01)
    t3 = k1.set_index("code")[["r1", "r2", "r3"]].sum(axis=1) * 1e9 / k1.set_index("code")["Luas (ha)"]
    g["perha"] = g.khg_code.map(t3) / 1e6     # IDR million per ha
    g["cat"] = g.khg_code.map(rec.set_index("code").kat_id)
    ctx = gpd.read_file(DATA + "basemap/locator_context.gpkg", layer="provinces_idn")
    fig = plt.figure(figsize=(182 / 25.4, 74 / 25.4))
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_axis_off()
    ctx.plot(ax=ax, color="#eceeec", edgecolor="white", linewidth=.3)
    nod = g[g.perha.isna()]
    nod.plot(ax=ax, color=[CATC.get(c, ("", "#ccc"))[1] for c in nod.cat], linewidth=0)
    bins = [0, .25, .5, 1, 2, 4, 100]
    cm = LinearSegmentedColormap.from_list("b", ["#d6e6f0", "#8db8d6", "#3d84b8", "#1f4e79", "#0b2a4a"])
    g[g.perha.notna()].plot(ax=ax, column="perha", cmap=cm, norm=BoundaryNorm(bins, cm.N), linewidth=.25, edgecolor="#0b2a4a")
    ax.set_xlim(94.8, 141.2); ax.set_ylim(-9.2, 6.0); ax.set_aspect("equal")
    # legend
    lx = ax.inset_axes([.015, .07, .3, .05])
    for i in range(len(bins) - 1):
        lx.add_patch(plt.Rectangle((i, 0), 1, 1, color=cm((i + .5) / (len(bins) - 1))))
        lx.text(i, -.25, ["0", "0.25", "0.5", "1", "2", "4"][i], fontsize=5.8, ha="center", va="top")
    lx.set_xlim(0, len(bins) - 1); lx.set_ylim(0, 1); lx.set_axis_off()
    lx.text(0, 1.25, "3R budget, IDR million per ha of KHG", fontsize=6.4, va="bottom", color=INK)
    for i, k in enumerate(("2", "3")):
        lx2 = ax.inset_axes([.015, .30 - i * .075, .02, .045]); lx2.set_axis_off(); lx2.set_xlim(0, 1); lx2.set_ylim(0, 1)
        lx2.add_patch(plt.Rectangle((0, 0), 1, 1, color=CATC[k][1]))
        ax.text(.042, .322 - i * .075, CATC[k][0] + " (no budget)", transform=ax.transAxes, fontsize=6.2, va="center")
    fig.savefig(O + "n_map.png", dpi=240, transparent=True)
    plt.close(fig)

    # ---- 5  forest estate vs APL (budget)
    fig, ax = plt.subplots(figsize=(62 / 25.4, 13 / 25.4))
    kv = F["kawasan"]["anggaran_miliar"]
    parts = [("Forest estate", kv.get("Kawasan hutan", 0), "#2f7d5b"), ("APL", kv.get("APL", 0), "#e0d2b4"), ("", kv.get("Lainnya", 0), "#ccc")]
    t = sum(v for _, v, _ in parts); xl = 0
    for lab, v, c in parts:
        ax.barh(0, v / t, left=xl, color=c, height=.8, edgecolor="white")
        if v / t > .15:
            ax.text(xl + v / t / 2, 0, f"{lab} {v / t * 100:.0f}%", ha="center", va="center", fontsize=6.6,
                    color="white" if c == "#2f7d5b" else INK)
        xl += v / t
    ax.set_xlim(0, 1); ax.set_axis_off(); fig.subplots_adjust(0, 0, 1, 1)
    svg(fig, "n_kawasan.svg"); plt.close(fig)
    print(json.dumps({k: F[k] for k in ("r1_total", "r2_total", "r3_total", "r12_total", "r3_check_sum_per_khg", "people", "villages")}, default=float))


if __name__ == "__main__":
    main()
