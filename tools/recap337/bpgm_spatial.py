"""National GeoPackage of the 337-KHG results for BPGMN: every layer aggregated over all KHG, each feature keeping its KHG code
and name. Reads the canonical run of each KHG (the zip or folder the recap uses: recap337_final.pkl, src_path).

Layers (EPSG:4326):
  khg_337            the 337 KHG boundaries with the recap fields (category, national type and intervention, blocks, budget, BPGMN)
  sub_khg            sub-KHG units: prioritisation class and scores, recommended intervention, detailed-design flag, blocks needed
  kanal              canals inside the KHG boundary (class: primary, secondary, tertiary)
  sekat_terhitung    computed blocks (block design)            } from _exports/recap337/sekat_lokasi/Sekat_337_KHG.gpkg
  sekat_perkiraan    estimated blocks (KLH IPG rule per canal) }
  sekat_di_luar_khg  proposed blocks beyond their KHG boundary, set apart, not counted (sekat_outside_khg.py)
  sekat_eksisting    existing blocks (BRGM infrastructure layer) inside the KHG
  ruas_terbasahi     canal stretches whose water level the computed blocks raise
  pompa              pump stations (where pumping was designed)
  rute_pompa         pump routes (source to target)
Output: _exports/bpgm_337/RE-PEAT_337KHG_spasial.gpkg and a layer summary CSV.
Usage: python bpgm_spatial.py [--workers 2] [--only CODE ...]
"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _paths import WS, RCLONE  # noqa: E402,F401
import io, os, sys, zipfile
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sekat_estimate_fix import Src, rel_from_cfg  # noqa: E402

W = WS + ""
R = W + "_data/run337_drive/"
OUT = W + "_exports/bpgm_337/"
GPKG = OUT + "RE-PEAT_337KHG_spasial.gpkg"

SUB_COLS = ["unit_id", "area_km2", "kelas", "peringkat", "skor_urgensi", "skor_dampak", "skor_kelayakan", "skor_risiko",
            "i_peat_depth", "i_protected", "i_forest", "burned_ever_frac", "u_fire_freq", "u_canal_density", "f_reach",
            "n_sekat_ada", "n_sekat_perlu", "sekat_tambahan", "pengelola"]
INT_COLS = ["intervention", "intervention_label", "reasons", "sekat_analysed", "sekat_new", "held_m3", "deficit_m3", "held_share", "deficit_mm"]


def pump_gpkg(s, dem):
    if s.zip:
        c = [n for n in s.names if n.startswith(f"05_pump/{dem}/") and n.endswith(".gpkg") and n.count("/") == 2]
    else:
        d = s.root + f"05_pump/{dem}/"
        c = [f"05_pump/{dem}/{f}" for f in os.listdir(d) if f.endswith(".gpkg")] if os.path.isdir(d) else []
    return s.gdal(c[0]) if c else None


def one(task):
    code, name, src_path, dem, has_pump = task
    import geopandas as gpd, pyogrio
    out, notes = {}, []
    try:
        s = Src(src_path)
        bnd = gpd.read_file(io.BytesIO(s.read("00_inputs/khg.gpkg"))) if s.has("00_inputs/khg.gpkg") else None
        if bnd is not None:
            bnd = bnd.to_crs(4326)
            bshape = bnd.union_all()
        # canals clipped to the KHG
        if s.has("00_inputs/canals.gpkg") and bnd is not None:
            c = gpd.read_file(io.BytesIO(s.read("00_inputs/canals.gpkg"))).to_crs(4326)
            if len(c):
                c = gpd.clip(c, bshape)
                cls = "KET_KANAL" if "KET_KANAL" in c else next((k for k in c.columns if "class" in k.lower() or "kelas" in k.lower()), None)
                c = gpd.GeoDataFrame({"kelas_kanal": c[cls].astype(str) if cls else ""}, geometry=c.geometry.values, crs=4326)
                c = c[~c.geometry.is_empty].explode(index_parts=False)
                c = c[c.geom_type == "LineString"]
                out["kanal"] = c
        # existing blocks
        if s.has("00_inputs/blocks.gpkg") and bnd is not None:
            b = gpd.read_file(io.BytesIO(s.read("00_inputs/blocks.gpkg")))
            if len(b):
                b = gpd.clip(b.to_crs(4326), bshape)
                want = ["Jenis", "Tipe", "Bahan", "Tahun", "Pelaksana", "Kegiatan", "PERUSAHAAN", "SISFO", "DESA_2023", "KEC_2023", "KABKO_2023", "PROV_2023"]
                low = {c.lower(): c for c in b.columns}
                keep = [low[w.lower()] for w in want if w.lower() in low]
                b = b[keep + ["geometry"]].rename(columns={c: c.lower() for c in keep})
                out["sekat_eksisting"] = b
        if dem and isinstance(dem, str):
            # sub-KHG with prioritisation and intervention
            up = f"04_prioritisation/{dem}/unit_prioritas.gpkg"
            if s.has(up):
                u = gpd.read_file(io.BytesIO(s.read(up))).to_crs(4326)
                u["unit_id"] = u.unit_id.astype(str)
                u = u[[k for k in SUB_COLS if k in u] + ["geometry"]]
                gp = pump_gpkg(s, dem) if has_pump else None
                if gp:
                    layers = [l for l, _ in pyogrio.list_layers(gp)]
                    if "interventions" in layers:
                        iv = pyogrio.read_dataframe(gp, layer="interventions", read_geometry=False)
                        iv["subkhg_id"] = iv.subkhg_id.astype(str)
                        u = u.merge(iv[["subkhg_id"] + [k for k in INT_COLS if k in iv]], left_on="unit_id", right_on="subkhg_id", how="left").drop(columns="subkhg_id")
                    if "subkhg_selected" in layers:
                        sel = set(pyogrio.read_dataframe(gp, layer="subkhg_selected", read_geometry=False).subkhg_id.astype(str))
                        u["desain_rinci"] = u.unit_id.isin(sel).map({True: "ya", False: "tidak"})
                    for lyr, key in (("sekat_reach", "ruas_terbasahi"), ("pump_stations", "pompa"), ("pump_routes", "rute_pompa")):
                        if lyr in layers and pyogrio.read_info(gp, layer=lyr)["features"] > 0:
                            g = pyogrio.read_dataframe(gp, layer=lyr).to_crs(4326)
                            out[key] = g.drop(columns=[k for k in ("run_name", "stage") if k in g])
                out["sub_khg"] = gpd.GeoDataFrame(u, geometry="geometry", crs=4326)
        for k, g in out.items():
            g.insert(0, "khg_code", code)
            g.insert(1, "khg_nama", name)
        return code, out, None
    except Exception as ex:  # noqa: BLE001
        return code, out, f"{type(ex).__name__}: {str(ex)[:200]}"


if __name__ == "__main__":
    import geopandas as gpd
    d = pd.read_pickle(R + "recap337_final.pkl")
    only = "--only" in sys.argv
    sel = d[d.code.isin(sys.argv[sys.argv.index("--only") + 1:])] if only else d
    w = int(sys.argv[sys.argv.index("--workers") + 1]) if "--workers" in sys.argv else 2
    tasks = [(x.code, x["Nama KHG"], str(x.src_path), x.pump_dem if isinstance(x.pump_dem, str) else None, bool(x.has_pump))
             for _, x in sel.iterrows() if isinstance(x.src_path, str) and x.src_path not in ("", "nan")]
    parts, errs = {}, []
    KHG_ONLY = "--khg-only" in sys.argv
    if KHG_ONLY:
        tasks = []
    with ProcessPoolExecutor(w) as ex:
        for i, (code, out, err) in enumerate(ex.map(one, tasks), 1):
            for k, g in out.items():
                parts.setdefault(k, []).append(g)
            if err:
                errs.append((code, err))
            print(f"{i}/{len(tasks)} {code} {sorted(out)} {err or ''}", flush=True)
    os.makedirs(OUT, exist_ok=True)
    gpk = GPKG.replace(".gpkg", "_test.gpkg") if only else GPKG
    if os.path.exists(gpk) and not KHG_ONLY:
        os.remove(gpk)
    # 1) KHG boundaries with the recap fields
    K = gpd.read_file(W + "_exports/qgis/repeat_prioritisation_layers.gpkg", layer="khg_priority_v2")
    K["code"] = K.khg_code.str.replace(r"^KHG\.", "", regex=True)
    cols = {"code": "khg_code", "Nama KHG": "khg_nama", "Provinsi": "provinsi", "Luas (ha)": "luas_ha",
            "kategori": "kategori_akhir", "alasan": "alasan", "tipe_nasional": "tipe_nasional", "tipe_nasional_nama": "nama_tipe",
            "intervensi_nasional": "intervensi_nasional", "peringkat_urgensi_337": "peringkat_urgensi_337", "bpgmn_82": "bpgmn_82",
            "pump_dem": "dem_desain", "canal_primer_km": "kanal_primer_km", "canal_sekunder_km": "kanal_sekunder_km",
            "canal_tersier_km": "kanal_tersier_km", "sekat_terhitung": "sekat_terhitung", "sekat_terhitung_di_luar_khg": "sekat_di_luar_khg", "sekat_perkiraan": "sekat_perkiraan",
            "biaya_sekat_terhitung_miliar": "biaya_sekat_terhitung_miliar", "biaya_sekat_perkiraan_miliar": "biaya_sekat_perkiraan_miliar",
            "biaya_penimbunan_miliar": "biaya_penimbunan_miliar", "biaya_revegetasi_miliar": "biaya_revegetasi_miliar",
            "biaya_sumur_bor_miliar": "biaya_sumur_bor_miliar", "anggaran_miliar": "anggaran_miliar", "anggaran_low_miliar": "anggaran_rendah_miliar",
            "anggaran_high_miliar": "anggaran_tinggi_miliar",
            # recap337_details.py: water balance, 2026 deficit, quantities, sub-KHG and block counts
            "sub_khg": "sub_khg", "sub_khg_rinci": "sub_khg_rinci", "sekat_eksisting": "sekat_eksisting",
            "sekat_terhitung_beton": "sekat_terhitung_beton", "penimbunan_segmen": "penimbunan_segmen", "revegetasi_ha": "revegetasi_ha",
            "sumur_bor_unit": "sumur_bor_unit", "pompa_unit": "pompa_unit", "et_sumber": "et_sumber", "neraca_mm_bulan": "neraca_mm_bulan",
            "bulan_defisit_per_tahun": "bulan_defisit_per_tahun", "bulan_kering": "bulan_kering", "defisit_2026_mm": "defisit_2026_mm",
            "defisit_2026_juta_m3": "defisit_2026_juta_m3", "stasiun_sitmat": "stasiun_sitmat"}
    rec = d.copy()
    if os.path.exists(R + "recap337_details.csv"):
        rec = rec.merge(pd.read_csv(R + "recap337_details.csv", dtype={"code": str}), on="code", how="left")
    cols = {k: v for k, v in cols.items() if k in rec.columns}
    rec = rec[list(cols)].rename(columns=cols)
    kb = K[["code", "geometry"]].merge(rec, left_on="code", right_on="khg_code", how="inner").drop(columns="code")
    kb = gpd.GeoDataFrame(kb, geometry="geometry", crs=K.crs).to_crs(4326)
    kb.to_file(gpk, layer="khg_337", driver="GPKG", mode="w")
    if KHG_ONLY:
        print("khg_337 rewritten:", len(kb), list(kb.columns)); sys.exit()
    summ = [("khg_337", len(kb), "Batas 337 KHG dengan atribut rekap")]
    LABEL = {"sub_khg": "Sub-KHG: kelas prioritas, skor, intervensi, desain rinci", "kanal": "Kanal di dalam KHG (primer, sekunder, tersier)",
             "sekat_terhitung": "Sekat terhitung (desain sekat)", "sekat_perkiraan": "Sekat perkiraan (aturan IPG per kanal)",
             "sekat_eksisting": "Sekat yang sudah ada (infrastruktur BRGM)", "ruas_terbasahi": "Ruas kanal yang muka airnya dinaikkan sekat terhitung",
             "pompa": "Stasiun pompa", "rute_pompa": "Rute pompa",
             "sekat_di_luar_khg": "Usulan sekat yang jatuh di luar batas KHG-nya (disisihkan; tidak dihitung dalam jumlah dan anggaran)"}
    # raised reaches of the sekat set apart (sekat_outside_khg.py) are dropped with them
    OX = pd.read_csv(R + "sekat_outside_khg.csv", dtype={"khg_code": str}) if os.path.exists(R + "sekat_outside_khg.csv") else None
    if OX is not None and "tindakan" in OX:     # sekat the runs set apart themselves have no reach in the run
        OX = OX[OX.tindakan == "dikeluarkan dari rekap"]
    if OX is not None and "ruas_terbasahi" in parts:
        drop = set(zip(OX.khg_code, OX.sekat_pro_id.astype(str)))
        parts["ruas_terbasahi"] = [g[[(k, str(i)) not in drop for k, i in zip(g.khg_code, g.sekat_pro_id)]] for g in parts["ruas_terbasahi"]]
    # 2) per-KHG layers
    for key in ("sub_khg", "kanal", "sekat_eksisting", "ruas_terbasahi", "pompa", "rute_pompa"):
        if key in parts:
            g = gpd.GeoDataFrame(pd.concat(parts[key], ignore_index=True), geometry="geometry", crs=4326)
            for c in g.columns:
                if g[c].dtype == object and c != "geometry":
                    g[c] = g[c].astype(str).replace({"nan": None, "None": None})
            if key in ("pompa", "rute_pompa"):
                itm = pd.read_csv(R + "sekat_estimate_place_items.csv", dtype={"code": str})
                priced = set(itm[(itm.item == "pump_units") & (itm.quantity > 0)].code)
                g["masuk_anggaran"] = g.khg_code.isin(priced).map({True: "ya", False: "tidak"})
            g.to_file(gpk, layer=key, driver="GPKG")
            summ.append((key, len(g), LABEL[key]))
    # 3) both kinds of block, from the location files (same counts as the Excel)
    src = W + "_exports/recap337/sekat_lokasi/Sekat_337_KHG.gpkg"
    import pyogrio as _po
    have = [l for l, _ in _po.list_layers(src)]
    for lyr in [l for l in ("sekat_terhitung", "sekat_perkiraan", "sekat_di_luar_khg") if l in have]:
        g = gpd.read_file(src, layer=lyr)
        if only:
            g = g[g.khg_code.isin(sel.code)]
        g = g.drop(columns=["item"], errors="ignore")
        g.to_file(gpk, layer=lyr, driver="GPKG")
        summ.append((lyr, len(g), LABEL[lyr]))
    pd.DataFrame(summ, columns=["lapisan", "jumlah_fitur", "isi"]).to_csv(OUT + ("lapisan_test.csv" if only else "lapisan.csv"), index=False)
    print(pd.DataFrame(summ, columns=["lapisan", "jumlah_fitur", "isi"]).to_string(index=False))
    print("errors:", len(errs), errs[:5])
