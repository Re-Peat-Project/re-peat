"""R3 basis: villages inside the intervention areas (R1 rewetting, R2 revegetation) of the 337 KHG.

    .venv/Scripts/python.exe -W ignore re-peat/tools/recap337/recap337_r3.py

For every sub-KHG in the delivered GeoPackage the village boundaries (KLH 2023) are overlaid; a village counts for a sub-KHG when at
least MIN_HA of it lies inside. Each village gets the interventions of the sub-KHG it overlaps, the population living there (WorldPop
2020, 1 km), and flags for the 2,004 target villages and the DMPG/DPG programme villages. Output: a village table, KHG and province
summaries (xlsx + csv) and a GeoPackage layer, in the KLH export folder. No unit prices: R3 costs follow KLH's own unit costs.
"""
import os
import sys

import numpy as np
import pandas as pd
import geopandas as gpd
import pyogrio
import rasterio
from rasterio.mask import mask as rmask

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _paths import WS, PKG_GPKG, KLH  # noqa: E402

D = WS + "_data/"
G = PKG_GPKG
OUT = KLH + "R3_desa_337KHG/"
MIN_HA = 10.0                                     # village area inside a sub-KHG for it to count
EA = 6933
R1 = {"block", "block_water", "block_wells", "close_canals", "pumps"}
R2 = {"revegetate_fire"}
LABEL = {"block": "Sekat", "block_water": "Sekat dan suplai air", "block_wells": "Sekat dan sumur bor",
         "close_canals": "Penimbunan kanal", "pumps": "Pompa", "revegetate_fire": "Revegetasi dan siaga api",
         "maintain": "Pemeliharaan dan pemantauan"}


def main():
    os.makedirs(OUT, exist_ok=True)
    khg = pyogrio.read_dataframe(G, layer="khg_337", read_geometry=False)
    kat = dict(zip(khg.khg_code, khg.kategori_akhir))
    sub = gpd.read_file(G, layer="sub_khg", columns=["khg_code", "khg_nama", "unit_id", "intervention", "area_km2"]).to_crs(EA)
    sub = sub[sub.geometry.notna() & ~sub.geometry.is_empty]
    print(len(sub), "sub-KHG", flush=True)
    bb = tuple(sub.to_crs(4326).total_bounds)
    desa = pyogrio.read_dataframe(D + "batas_desa_indonesia_2023_KLH.gpkg", bbox=bb).to_crs(EA)
    desa = desa[desa.geometry.notna()].reset_index(drop=True)
    desa["desa_id"] = np.arange(len(desa))
    desa["luas_desa_ha"] = desa.area / 1e4
    print(len(desa), "villages in the bbox", flush=True)

    # flags: target villages and DMPG/DPG programme villages (point in village)
    def flag(path, layer=None):
        t = gpd.read_file(path, layer=layer).to_crs(EA)
        t = t[t.geometry.notna()]
        p = gpd.GeoDataFrame(geometry=t.representative_point(), crs=EA)
        j = gpd.sjoin(p, desa[["desa_id", "geometry"]], predicate="within")
        return set(j.desa_id)
    tgt = flag(D + "desa_target_pemulihan_ekosistem_gambut.gpkg")
    dmpg = flag(D + "dpg/dmpg_villages_sitmat.gpkg", "dmpg_villages") | flag(D + "dpg/dpg_villages_boundaries.gpkg", "dpg_villages")
    desa["desa_target"] = desa.desa_id.isin(tgt)
    desa["desa_dmpg_dpg"] = desa.desa_id.isin(dmpg)
    print(len(tgt), "target,", len(dmpg), "DMPG/DPG villages matched", flush=True)

    # overlay village x sub-KHG
    ov = gpd.overlay(sub[["khg_code", "unit_id", "intervention", "geometry"]], desa[["desa_id", "geometry"]], how="intersection",
                     keep_geom_type=True)
    ov["luas_ha"] = ov.area / 1e4
    ov = ov[ov.luas_ha >= MIN_HA].copy()
    print(len(ov), "village x sub-KHG pieces", flush=True)

    # population (WorldPop 2020, 1 km; persons per cell, spread by area share)
    with rasterio.open(D + "population/idn_ppp_2020_1km_Aggregated_UNadj.tif") as src:
        g4 = ov.to_crs(src.crs)
        pop = []
        for geom, ha in zip(g4.geometry, ov.luas_ha):
            try:
                a, tr = rmask(src, [geom], crop=True, all_touched=False, filled=True, nodata=0)
                v = float(np.nansum(np.where(a[0] > 0, a[0], 0)))
                if v == 0:                                   # piece smaller than one cell: share of the cell it falls in
                    a, _ = rmask(src, [geom], crop=True, all_touched=True, filled=True, nodata=0)
                    cell = float(np.nanmax(np.where(a[0] > 0, a[0], 0))) if a.size else 0.0
                    v = cell * min(1.0, ha / 100.0)
            except ValueError:
                v = 0.0
            pop.append(v)
    ov["penduduk"] = pop

    # village rows per KHG
    ov["r1"] = ov.intervention.isin(R1)
    ov["r2"] = ov.intervention.isin(R2)
    ov["r1_ha"] = ov.luas_ha.where(ov.r1, 0)
    ov["r2_ha"] = ov.luas_ha.where(ov.r2, 0)
    ov["r1_pop"] = ov.penduduk.where(ov.r1, 0)
    ov["r2_pop"] = ov.penduduk.where(ov.r2, 0)
    agg = ov.groupby(["khg_code", "desa_id"]).agg(
        luas_dalam_khg_ha=("luas_ha", "sum"), penduduk_dalam_khg=("penduduk", "sum"), luas_r1_ha=("r1_ha", "sum"),
        luas_r2_ha=("r2_ha", "sum"), penduduk_r1=("r1_pop", "sum"), penduduk_r2=("r2_pop", "sum"),
        n_sub_khg=("unit_id", "nunique"),
        intervensi=("intervention", lambda s: "; ".join(sorted({LABEL.get(x, x) for x in s if isinstance(x, str)})))).reset_index()
    dom = ov.sort_values("luas_ha").groupby(["khg_code", "desa_id"]).intervention.last().map(LABEL)
    agg = agg.merge(dom.rename("intervensi_utama").reset_index(), on=["khg_code", "desa_id"])
    agg = agg.merge(desa.drop(columns="geometry"), on="desa_id")
    agg["kategori_khg"] = agg.khg_code.map(kat)
    agg["khg_nama"] = agg.khg_code.map(dict(zip(khg.khg_code, khg.khg_nama)))
    agg["bagian_desa_dalam_khg"] = (agg.luas_dalam_khg_ha / agg.luas_desa_ha).clip(upper=1)
    agg["kelompok_r3"] = np.select(
        [agg.luas_r1_ha >= MIN_HA, agg.luas_r2_ha >= MIN_HA], ["A. Desa di area pembasahan (R1)", "B. Desa di area revegetasi (R2)"],
        "C. Desa di area pemeliharaan")
    cols = ["khg_code", "khg_nama", "kategori_khg", "PULAU", "PROV_2023", "KABKO_2023", "KEC_2023", "DESA_2023", "desa_target",
            "desa_dmpg_dpg", "kelompok_r3", "intervensi_utama", "intervensi", "n_sub_khg", "luas_desa_ha", "luas_dalam_khg_ha",
            "bagian_desa_dalam_khg", "luas_r1_ha", "luas_r2_ha", "penduduk_dalam_khg", "penduduk_r1", "penduduk_r2", "desa_id"]
    agg = agg[cols].sort_values(["khg_code", "kelompok_r3", "DESA_2023"])
    num = agg.select_dtypes("number").columns.difference(["desa_id", "n_sub_khg"])
    agg[num] = agg[num].round(2)

    # summaries (villages straddling two KHG count in both; national totals count each village once)
    def summ(g):
        u = g.drop_duplicates("desa_id")
        return pd.Series({
            "Desa (seluruh)": len(u), "Desa kelompok A (R1)": (u.kelompok_r3.str.startswith("A")).sum(),
            "Desa kelompok B (R2)": (u.kelompok_r3.str.startswith("B")).sum(),
            "Desa kelompok C": (u.kelompok_r3.str.startswith("C")).sum(),
            "Desa target": u.desa_target.sum(), "Desa target di A/B": (u.desa_target & ~u.kelompok_r3.str.startswith("C")).sum(),
            "Desa DMPG/DPG": u.desa_dmpg_dpg.sum(), "Penduduk dalam KHG": round(g.penduduk_dalam_khg.sum()),
            "Penduduk di area R1": round(g.penduduk_r1.sum()), "Penduduk di area R2": round(g.penduduk_r2.sum())})
    per_khg = agg.groupby(["khg_code", "khg_nama", "kategori_khg"]).apply(summ, include_groups=False).reset_index()
    per_prov = agg.groupby("PROV_2023").apply(summ, include_groups=False).reset_index()
    nas = pd.DataFrame([summ(agg).rename("337 KHG"), summ(agg[agg.kategori_khg.str.startswith("Selesai: desain")]).rename(
        f"{agg[agg.kategori_khg.str.startswith('Selesai: desain')].khg_code.nunique()} KHG dengan desain sekat")]).T.reset_index().rename(columns={"index": "Indikator"})

    kamus = pd.DataFrame([
        ("kelompok_r3", "A: sedikitnya 10 ha desa berada di sub-KHG dengan intervensi pembasahan (sekat, penimbunan kanal, sumur bor, "
                        "suplai air, pompa); B: di sub-KHG revegetasi dan siaga api; C: hanya di sub-KHG pemeliharaan"),
        ("intervensi_utama", "Intervensi sub-KHG dengan irisan terluas di desa tersebut"),
        ("intervensi", "Semua intervensi sub-KHG yang beririsan dengan desa"),
        ("desa_target", "Termasuk 2.004 desa target pemulihan ekosistem gambut (KLH, April 2026)"),
        ("desa_dmpg_dpg", "Desa program DMPG (SiTMAT) atau DPG (atlas BRG)"),
        ("luas_dalam_khg_ha", "Luas desa di dalam sub-KHG yang dihitung (irisan ≥ 10 ha)"),
        ("bagian_desa_dalam_khg", "Bagian luas desa yang berada di dalam KHG (0–1)"),
        ("luas_r1_ha / luas_r2_ha", "Luas desa di sub-KHG pembasahan (R1) / revegetasi (R2)"),
        ("penduduk_*", "Perkiraan penduduk 2020 (WorldPop 1 km) di bagian desa tersebut; indikatif"),
        ("Catatan", "Desa yang melintasi dua KHG muncul di kedua KHG; total nasional menghitung setiap desa sekali. Batas desa KLH 2023."),
    ], columns=["Kolom", "Keterangan"])
    with pd.ExcelWriter(OUT + "R3_desa_intervensi_337KHG.xlsx") as w:
        nas.to_excel(w, sheet_name="Ringkasan", index=False)
        per_prov.to_excel(w, sheet_name="Per provinsi", index=False)
        per_khg.to_excel(w, sheet_name="Per KHG", index=False)
        agg.drop(columns="desa_id").to_excel(w, sheet_name="Desa", index=False)
        kamus.to_excel(w, sheet_name="Kamus", index=False)
    agg.drop(columns="desa_id").to_csv(OUT + "R3_desa_intervensi_337KHG.csv", index=False)
    gv = desa[desa.desa_id.isin(agg.desa_id)][["desa_id", "geometry"]].merge(agg, on="desa_id").drop(columns="desa_id").to_crs(4326)
    gv.to_file(OUT + "R3_desa_intervensi_337KHG.gpkg", layer="desa_intervensi", driver="GPKG")
    print(nas.to_string(index=False))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
