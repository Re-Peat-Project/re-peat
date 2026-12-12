"""Village social profile and poverty x priority (water_tenure.py social).

For each village (KLH 2023 boundaries) with at least MIN_KM2 inside the KHG, using the land inside the KHG:
  people 2025 (WorldPop Global2 R2025A 1 km, density spread over the 200 m holder grid points),
  shares of licence / state forest area without licence / APL (holder grid), social-forestry permits (HTR, hutan desa, IPHPS),
  land burned at least once 2015-2026, land in high-priority sub-KHG, water balance and deficit months (sub-KHG values,
  area-weighted), DMPG village and peat-restoration target flags;
and for the whole village: Meta Relative Wealth Index (mean of the ~2,4 km tiles whose centre lies in the village, else the
nearest tile), IDM 2024 status and score (name match), BPS P0 2026 poverty rate of the district.
Poverty x priority: wealth tercile (national terciles of the Indonesian RWI tiles) x share of the village's KHG land in
high-priority sub-KHG (<1/3, 1/3-2/3, >2/3), shown as a 3 x 3 bivariate map with a scatter and a table of the poorest
high-priority villages.
Outputs: <code>/village_profile.csv, <code>/village_poverty_priority.png, village_profile_all.csv.
Data sources and years: _data/social/README.md.
"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import pyogrio
import rasterio
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

import export_web as EW  # noqa: E402
import water_tenure as W  # noqa: E402

plt.rcParams.update({"font.family": "DejaVu Sans"})
D = W.WS / "_data"
SOC = D / "social"
MIN_KM2 = 1.0
# 3 x 3 bivariate palette (Stevens): rows = wealth (0 poorest .. 2 richest), cols = priority (0 low .. 2 high)
BIV = [["#be64ac", "#8c62aa", "#3b4994"],   # poorest tercile: pink -> purple -> dark (poor and high priority = darkest)
       ["#dfb0d6", "#a5add3", "#5698b9"],
       ["#e8e8e8", "#ace4e4", "#5ac8c8"]]
BIV = [BIV[0], BIV[1], BIV[2]]


def norm(s):
    s = str(s).upper()
    s = re.sub(r"\b(KABUPATEN|KAB\.?|KOTA)\b", "", s)
    return re.sub(r"[^A-Z0-9]", "", s)


def idm_table():
    idm = pd.read_excel(SOC / "idm_2024.xlsx", sheet_name="IDM 2024", dtype={"KODE_DESA": str})
    idm["k3"] = idm.NAMA_KABUPATEN.map(norm) + "|" + idm.NAMA_KECAMATAN.map(norm) + "|" + idm.NAMA_DESA.map(norm)
    idm["k2"] = idm.NAMA_KABUPATEN.map(norm) + "|" + idm.NAMA_DESA.map(norm)
    return idm


def match_idm(v, idm):
    a = idm.drop_duplicates("k3").set_index("k3")
    u2 = idm[idm.k2.map(idm.k2.value_counts()).eq(1)].set_index("k2")
    out = []
    for _, r in v.iterrows():
        k3 = norm(r.KABKO_2023) + "|" + norm(r.KEC_2023) + "|" + norm(r.DESA_2023)
        k2 = norm(r.KABKO_2023) + "|" + norm(r.DESA_2023)
        row = a.loc[k3] if k3 in a.index else (u2.loc[k2] if k2 in u2.index else None)
        out.append((row.KODE_DESA, row.NILAI_IDM_2024, row.STATUS_IDM_2024, row.Keterangan if isinstance(row.Keterangan, str) else "2024")
                   if row is not None else (None, np.nan, None, None))
    return pd.DataFrame(out, columns=["kode_desa", "idm_2024", "idm_status_2024", "idm_source"], index=v.index)


def rwi_national():
    r = pd.read_csv(SOC / "idn_relative_wealth_index.csv")
    return r, np.quantile(r.rwi, [1 / 3, 2 / 3])


def profile(code, idm, rwi, p0):
    from repeat_prioritisation.national import overlay as O
    geom = W.khg_geom(code)
    khg = gpd.GeoSeries([geom], crs=4326)
    utm = khg.estimate_utm_crs()
    v = O._read(D / "batas_desa_indonesia_2023_KLH.gpkg", geom, ["PROV_2023", "KABKO_2023", "KEC_2023", "DESA_2023"]).to_crs(4326)
    v = v[v.geometry.notna()].reset_index(drop=True)
    v["geometry"] = v.geometry.make_valid()
    vu = v.to_crs(utm)
    v["village_km2"] = vu.area / 1e6
    inside = vu.intersection(khg.to_crs(utm).iloc[0])
    v["in_khg_km2"] = inside.area / 1e6
    v = v[v.in_khg_km2 >= MIN_KM2].reset_index(drop=True)
    vu = v.to_crs(utm)

    # holder grid (200 m points) with sub-KHG values
    g = pd.read_parquet(W.OUT / code / "water_tenure_grid.parquet")
    g = gpd.GeoDataFrame(g, geometry=gpd.points_from_xy(g.lon, g.lat), crs=4326)
    sub = pd.read_csv(W.OUT / "web" / code / "subkhg_shares.csv") if (W.OUT / "web" / code / "subkhg_shares.csv").exists() else None
    un = W.units(code)[["unit_id", "kelas", "u_wb_mean", "u_deficit_months"]]
    g = g.merge(un, on="unit_id", how="left")
    g["high"] = g.kelas.astype(str).str.contains("tinggi")
    with rasterio.open(SOC / "idn_pop_2025_CN_1km_R2025A_UA_v1.tif") as r:
        dens = np.array([x[0] for x in r.sample(zip(g.lon, g.lat))], float)   # people per 1 km cell = per km2
        dens[(dens < 0) | ~np.isfinite(dens)] = 0
    g["people"] = dens * g.cell_km2
    # social forestry permits and burned land
    sf = []
    for f in ["htr", "hutan_desa", "iphps"]:
        s = O._read(D / "tenure" / f"{f}.gpkg", geom, None)
        if len(s):
            sf.append(s.to_crs(4326)[["geometry"]])
    sf = pd.concat(sf) if sf else gpd.GeoDataFrame(geometry=[], crs=4326)
    g["socfor"] = g.index.isin(gpd.sjoin(g[["geometry"]], sf, predicate="within").index) if len(sf) else False
    b = O._read(D / W.cfg()["inputs"]["burned"], geom, None).to_crs(4326)[["geometry"]]
    g["burned"] = g.index.isin(gpd.sjoin(g[["geometry"]], b, predicate="within").index)
    j = gpd.sjoin(g, v[["geometry"]].reset_index().rename(columns={"index": "vid"}), predicate="within")
    j = j[~j.index.duplicated()]

    def agg(x):
        w = x.cell_km2
        a = w.sum()
        ok = x.u_wb_mean.notna()
        return pd.Series(dict(
            people_2025=x.people.sum(), licence=w[x.holder == "Licence"].sum() / a,
            forest=w[x.holder == "Forest area (no licence)"].sum() / a, apl=w[x.holder == "Other land (APL)"].sum() / a,
            social_forestry=w[x.socfor].sum() / a, burned_2015_2026=w[x.burned].sum() / a,
            high_priority=w[x.high].sum() / a,
            wb_mm_month=np.average(x.u_wb_mean[ok], weights=w[ok]) if ok.any() else np.nan,
            deficit_months=np.average(x.u_deficit_months[ok], weights=w[ok]) if ok.any() else np.nan,
            dmpg_land=w[x.dmpg].sum() / a))
    A = j.groupby("vid").apply(agg)
    v = v.join(A)
    v = v[v.people_2025.notna()].copy()
    # wealth: RWI tiles whose centre lies in the (whole) village; else the nearest tile
    rp = rwi[(rwi.longitude.between(*v.total_bounds[[0, 2]] + [-.1, .1])) & (rwi.latitude.between(*v.total_bounds[[1, 3]] + [-.1, .1]))]
    rp = gpd.GeoDataFrame(rp, geometry=gpd.points_from_xy(rp.longitude, rp.latitude), crs=4326)
    full = O._read(D / "batas_desa_indonesia_2023_KLH.gpkg", geom, ["DESA_2023"]).to_crs(4326)
    full = v[["geometry"]]  # clipped geometry kept as the village polygon (boundary file is already whole villages)
    jr = gpd.sjoin(rp, full, predicate="within")
    m = jr.groupby("index_right").rwi.mean()
    v["rwi"] = m.reindex(v.index)
    v["rwi_tiles"] = jr.groupby("index_right").size().reindex(v.index).fillna(0).astype(int)
    miss = v.rwi.isna()
    if miss.any():
        nn = gpd.sjoin_nearest(v.loc[miss, ["geometry"]].to_crs(utm).set_geometry(v.loc[miss].to_crs(utm).representative_point()),
                               rp.to_crs(utm)[["rwi", "geometry"]], how="left")
        v.loc[miss, "rwi"] = nn[~nn.index.duplicated()].rwi
    v = v.join(match_idm(v, idm))
    v["p0_district_2026"] = v.KABKO_2023.map(norm).map(p0)
    tgt = pyogrio.read_dataframe(D / "desa_target_pemulihan_ekosistem_gambut.gpkg", read_geometry=False)
    tk = set(tgt.KABKO_2023.map(norm) + "|" + tgt.KEC_2023.map(norm) + "|" + tgt.DESA_2023.map(norm))
    v["target_village"] = (v.KABKO_2023.map(norm) + "|" + v.KEC_2023.map(norm) + "|" + v.DESA_2023.map(norm)).isin(tk)
    v["khg_code"] = code
    return v


def classes(v, cut):
    v["wealth_class"] = np.digitize(v.rwi, cut)                          # 0 poorest third of Indonesia .. 2 richest
    v["priority_class"] = np.digitize(v.high_priority, [1 / 3, 2 / 3])    # 0 low .. 2 high
    return v


def figure(code, v, cut):
    fig = plt.figure(figsize=(16, 9), dpi=200)
    ax = fig.add_axes([0.005, 0.23, 0.5, 0.69])
    khg = gpd.GeoSeries([W.khg_geom(code)], crs=4326)
    vc = v.copy()
    vc["geometry"] = v.geometry.intersection(khg.iloc[0])          # show only the part of each village inside the KHG
    vc.plot(ax=ax, color=[BIV[w][p] for w, p in zip(v.wealth_class, v.priority_class)], edgecolor="white", linewidth=.6)
    khg.boundary.plot(ax=ax, color="#333", linewidth=1)
    # table: villages with most of their land in high-priority sub-KHG, poorest wealth class first, then by people
    top = v[v.priority_class == 2].sort_values(["wealth_class", "people_2025"], ascending=[True, False]).head(8)
    for i, (_, r) in enumerate(top.iterrows()):
        p = vc.loc[r.name].geometry.representative_point()
        ax.annotate(str(i + 1), (p.x, p.y), fontsize=8, weight="bold", ha="center", va="center", color="#111",
                    bbox=dict(boxstyle="circle,pad=0.2", fc="white", ec="#333", lw=.6), zorder=6)
    ax.set_aspect(1 / np.cos(np.deg2rad(khg.centroid.y.iloc[0]))); ax.set_axis_off()
    # bivariate key
    kx = fig.add_axes([0.075, 0.075, 0.075, 0.13])
    for w in range(3):
        for p in range(3):
            kx.add_patch(Rectangle((p, w), 1, 1, color=BIV[w][p]))
    kx.set_xlim(0, 3); kx.set_ylim(3, 0); kx.set_xticks([.5, 1.5, 2.5], ["<⅓", "⅓–⅔", ">⅔"], fontsize=7.5)
    kx.set_yticks([.5, 1.5, 2.5], ["poorest", "middle", "richest"], fontsize=7.5)
    kx.set_xlabel("village land in high-priority\nsub-KHG →", fontsize=7.8)
    kx.set_title("Wealth (thirds of Indonesia)\n× priority", fontsize=8.3, loc="left", x=-.55)
    for s in kx.spines.values():
        s.set_visible(False)
    kx.tick_params(length=0)
    # scatter
    sx = fig.add_axes([0.54, 0.47, 0.42, 0.42])
    cols = [BIV[w][p] for w, p in zip(v.wealth_class, v.priority_class)]
    sx.scatter(v.high_priority * 100, v.rwi, s=np.clip(v.people_2025 / 40, 6, 400), c=cols, edgecolor="#444", lw=.5, zorder=3)
    for c in cut:
        sx.axhline(c, color="#999", lw=.7, ls="--", zorder=1)
    for x in (100 / 3, 200 / 3):
        sx.axvline(x, color="#999", lw=.7, ls="--", zorder=1)
    for i, (_, r) in enumerate(top.iterrows()):
        sx.annotate(str(i + 1), (r.high_priority * 100, r.rwi), fontsize=7.5, weight="bold", xytext=(5, 4), textcoords="offset points")
    sx.set_xlabel("Village land inside the KHG that lies in high-priority sub-KHG (%)", fontsize=9)
    sx.set_ylabel("Relative Wealth Index (Meta; 0 ≈ Indonesian average)", fontsize=9)
    sx.tick_params(labelsize=8); sx.set_xlim(-3, 103)
    sx.text(1.0, 1.02, "dot size = people living in the KHG part (2025); dashed lines = class breaks", transform=sx.transAxes,
            ha="right", fontsize=7.8, color="#555")
    for s in ("top", "right"):
        sx.spines[s].set_visible(False)
    # table
    tx = fig.add_axes([0.54, 0.04, 0.45, 0.34]); tx.axis("off")
    hdr = ["", "Village (subdistrict)", "People", "RWI", "IDM 2024", "Licence", "Burned", "DMPG"]
    rows = [[str(i + 1), f"{r.DESA_2023.title()} ({r.KEC_2023.title()})"[:34], f"{r.people_2025:,.0f}".replace(",", "."),
             f"{r.rwi:.2f}".replace(".", ","), (r.idm_status_2024.title() if isinstance(r.idm_status_2024, str) else "not matched"), f"{r.licence:.0%}", f"{r.burned_2015_2026:.0%}",
             "yes" if r.dmpg_land > .3 else "–"] for i, (_, r) in enumerate(top.iterrows())]
    if rows:
        t = tx.table(cellText=rows, colLabels=hdr, loc="upper left", colLoc="left", cellLoc="left",
                     colWidths=[.04, .37, .09, .07, .13, .09, .09, .07])
        t.auto_set_font_size(False); t.set_fontsize(8); t.scale(1, 1.25)
        for (r_, c_), cell in t.get_celld().items():
            cell.set_edgecolor("#ddd")
            if r_ == 0:
                cell.set_text_props(weight="bold")
    tx.text(0, 1.04, "Villages with > ⅔ of their land in high-priority sub-KHG (poorest first)", fontsize=9.5, weight="bold", transform=tx.transAxes)
    n_pp = int(((v.wealth_class == 0) & (v.priority_class == 2)).sum())
    ppl = v.loc[(v.wealth_class == 0) & (v.priority_class == 2), "people_2025"].sum()
    dist = "; ".join(f"{k.title()} {x:.1f}%".replace(".", ",") for k, x in v.groupby("KABKO_2023").p0_district_2026.first().dropna().items())
    fig.text(.01, .965, f"{EW.NAMES[code]} ({code}): poorer villages and high-priority peat", fontsize=15, weight="bold")
    fig.text(.01, .937, f"{len(v)} villages with ≥ {MIN_KM2:.0f} km² in the KHG, {v.people_2025.sum():,.0f} people (2025). "
             f"{n_pp} villages ({ppl:,.0f} people) are in the poorest third of Indonesia and have most of their land in high-priority sub-KHG."
             .replace(",", "."), fontsize=9.5, color="#333")
    fig.text(.2, .17, "Colour: darkest blue = poorest third of Indonesia\nand mostly high-priority land. Numbers: villages\nin the table.",
             fontsize=8.3, color="#333", va="top")
    fig.text(.2, .085, f"District poverty rate, BPS March 2026: {dist}.", fontsize=8.3, color="#333")
    fig.text(.01, .012, "Sources: KLH village boundaries 2023; WorldPop Global2 R2025A (2025); Meta Relative Wealth Index (2021, CC BY-NC); "
             "Kemendesa IDM 2024; BPS P0 2026; RE-PEAT sub-KHG prioritisation; licences 2025; burned area 2015–2026. Pilot.",
             fontsize=7.3, color="#555")
    out = W.OUT / code / "village_poverty_priority.png"
    fig.savefig(out, facecolor="white")
    plt.close(fig)
    return out


def main(codes):
    idm = idm_table()
    rwi, cut = rwi_national()
    p0t = pd.read_csv(SOC / "bps_p0_kabkota_2026.csv")
    p0 = dict(zip(p0t.kabkota.map(norm), p0t.p0_pct_2026))
    allv = []
    for code in codes:
        v = classes(profile(code, idm, rwi, p0), cut)
        cols = ["khg_code", "PROV_2023", "KABKO_2023", "KEC_2023", "DESA_2023", "kode_desa", "village_km2", "in_khg_km2", "people_2025",
                "licence", "forest", "apl", "social_forestry", "burned_2015_2026", "high_priority", "wb_mm_month", "deficit_months",
                "dmpg_land", "target_village", "rwi", "rwi_tiles", "wealth_class", "priority_class", "idm_2024", "idm_status_2024",
                "idm_source", "p0_district_2026"]
        v[cols].round(4).to_csv(W.OUT / code / "village_profile.csv", index=False)
        out = figure(code, v, cut)
        allv.append(v[cols])
        pp = (v.wealth_class == 0) & (v.priority_class == 2)
        print(code, out, "villages", len(v), "people", round(v.people_2025.sum()), "IDM matched", v.idm_status_2024.notna().mean().round(2),
              "poor+high", int(pp.sum()), round(v.people_2025[pp].sum()), flush=True)
    pd.concat(allv).round(4).to_csv(W.OUT / "village_profile_all.csv", index=False)


if __name__ == "__main__":
    main(sys.argv[1:] or list(W.CODES))
