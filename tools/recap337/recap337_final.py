"""Final 337-KHG end-to-end recap: classification, national canal check for KHG without outputs, Excel workbook (Bahasa Indonesia).

Input: recap337.pkl (from recap337_collect.py + recap337_classify.py).
Output: _exports/recap337/Rekap_End_to_End_337_KHG_20261127.xlsx and recap337_final.csv
"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _paths import WS, RCLONE  # noqa: E402,F401
import json, re
import geopandas as gpd, numpy as np, pandas as pd, pyogrio

W = WS + ""
R = W + "_data/run337_drive/"
OUT = W + "_exports/recap337/"
import os; os.makedirs(OUT, exist_ok=True)
d = pd.read_pickle(R + "recap337.pkl")

# ---- national canal check for KHG with no usable canal evidence (no outputs, or canal layer unreadable)
need = d[d.canal_primer_km.isna()].copy()
g = pyogrio.read_dataframe(W + "_data/batas_khg_indonesia.gpkg")
nm = lambda s: re.sub(r"[^a-z0-9]", "", re.sub(r"\b(khg|sungai|s)\b", "", str(s).lower()))
g["n"] = g.NAMA_KHG.map(nm)
need["n"] = need["Nama KHG"].map(nm)
CAN = W + "_data/kanal_osgm_khg_existing_Indonesia.gpkg"
nat = {}
for _, r in need.iterrows():
    gg = g[g.n == r.n]
    if gg.empty:
        nat[r.code] = (None, None, None, "batas tidak ditemukan")
        continue
    gg = gg.to_crs(4326)
    c = pyogrio.read_dataframe(CAN, bbox=tuple(gg.total_bounds))
    if len(c):
        c = gpd.clip(c.to_crs(4326), gg)
    if len(c) == 0:
        nat[r.code] = (0.0, 0.0, 0.0, "")
        continue
    utm = gg.estimate_utm_crs()
    km = c.to_crs(utm).assign(km=lambda x: x.length / 1000).groupby("KET_KANAL").km.sum()
    nat[r.code] = (km.get("Kanal Primer", 0.0), km.get("Kanal Sekunder", 0.0), km.get("Kanal Tersier", 0.0), "")
for code, (p, s, t, note) in nat.items():
    i = d.code == code
    d.loc[i, ["canal_primer_km", "canal_sekunder_km", "canal_tersier_km"]] = [p, s, t]
    d.loc[i, "canal_src"] = "layer kanal nasional" + (f" ({note})" if note else "")
d["canal_src"] = d.canal_src.fillna("00_inputs KHG")
d["ps_km"] = d.canal_primer_km.fillna(0) + d.canal_sekunder_km.fillna(0)

# ---- classification
def stage_txt(r):
    if not r.has_src:
        return "tidak ada output"
    parts = []
    parts.append("input" if r.st_inputs else "-")
    parts.append("DEM" if r.st_dem else "-")
    parts.append("delineasi" if r.st_delineation else "-")
    parts.append("neraca" if r.st_neraca else "-")
    parts.append("prioritas" if r.st_prioritisation else "-")
    parts.append("pump" if r.has_pump else "-")
    return " > ".join(parts)


def classify(r):
    log = str(r.pump_log_last) if pd.notna(r.pump_log_last) else ""
    note = str(r.Keterangan) if pd.notna(r.Keterangan) else ""
    if r.has_pump and (r.budget_idr or 0) > 0:
        return "1", "Selesai: desain sekat dan anggaran", ""
    if r.has_pump:
        return "2", "Selesai: pump berjalan, tidak ada sekat yang perlu dibangun", "pump tidak menemukan lokasi sekat"
    if r.Status == "Dibatalkan":
        return "6", "Dibatalkan", note or "tidak dijalankan"
    no_ps = r.ps_km < 1.0
    if no_ps:
        why = "tidak ada kanal sama sekali" if (r.canal_tersier_km or 0) < 0.5 else f"hanya kanal tersier ({r.canal_tersier_km:.0f} km)"
        if r.has_src and r.st_prioritisation:
            return "3", "Tidak dapat didesain: tidak ada kanal primer/sekunder (tahap lain selesai)", why
        return "3", "Tidak dapat didesain: tidak ada kanal primer/sekunder", why
    if r.has_src:
        if "zero-size array" in log:
            return "4", "Gagal teknis, perlu dijalankan ulang", f"pump gagal (galat program, kanal P+S {r.ps_km:.0f} km)"
        if "no canal has a class" in log:
            return "4", "Gagal teknis, perlu dijalankan ulang", f"pump membaca kanal hanya tersier, padahal layer KHG punya P+S {r.ps_km:.0f} km (kemungkinan di luar sub-KHG terpilih)"
        if not r.st_neraca and r.st_dem:
            return "4", "Gagal teknis, perlu dijalankan ulang", "neraca gagal: data hujan dan ET tidak punya satu tahun lengkap yang sama"
        if not r.st_dem:
            import glob as _g, yaml as _y
            ys = _g.glob(WS + f"re-peat/sites/{r.code}_*/khg.yaml")
            dems = (_y.safe_load(open(ys[0], encoding="utf-8")) or {}).get("dems", {}) if ys else {}
            skips = [f"{k}: {v.get('skip')}" for k, v in dems.items() if isinstance(v, dict) and v.get("skip") and k != "lidar"]
            if skips and all(isinstance(v, dict) and v.get("skip") for v in dems.values()):
                return "5", "Kendala DEM", "; ".join(skips)
            return "4", "Gagal teknis, perlu dijalankan ulang", "output di Drive hanya sampai tahap input (DEM dan tahap berikutnya tidak ada)"
        if "no attribute 'geometry'" in log:
            return "4", "Gagal teknis, perlu dijalankan ulang", f"pump membaca layer kanal kosong; kanal P+S hanya {r.ps_km:.1f} km, kemungkinan di luar sub-KHG terpilih"
        if log.startswith("wrote"):
            return "4", "Gagal teknis, perlu dijalankan ulang", "pump dijalankan ulang tetapi hasilnya tidak tersimpan (tidak ada folder 05_pump)"
        return "4", "Gagal teknis, perlu dijalankan ulang", log[:120]
    # no outputs at all
    if r.Status == "Kendala DEM":
        return "5", "Kendala DEM", note
    if r.Status == "Kendala data lain":
        return "5", "Kendala data lain", note
    if r.Status in ("Belum", "Sebagian"):
        return "7", "Belum dijalankan", note or "belum dijalankan"
    return "8", "Tidak ada output di Drive (perlu diunggah/dijalankan)", f"status rekap: {r.Status}; kanal P+S {r.ps_km:.0f} km"


c = d.apply(classify, axis=1, result_type="expand")
d["kat_id"], d["kategori"], d["alasan"] = c[0], c[1], c[2]
d["tahapan"] = d.apply(stage_txt, axis=1)
d["versi_harga"] = d.price_primary_block.map({"concrete": "baru (beton primer + timbun tiap 500 m)", "wooden": "lama (kayu, timbun per km)"})
d.loc[d.has_pump & d.price_primary_block.isna(), "versi_harga"] = "lama (sebelum 19 Nov; kayu, timbun tidak dihargai)"

# ---- two kinds of canal block, and the corrected estimate (sekat_estimate_fix.py, 28 Nov 2026)
#   terhitung (computed): placed by the block design in the sub-KHGs analysed in detail
#   perkiraan (estimated): KLH IPG rule for the other sub-KHGs, slope now from 1 km stretches along the canals
d["sekat_terhitung"] = d.sekat_designed
d["sekat_perkiraan_awal"] = d.sekat_ipg_estimate
d["anggaran_awal_miliar"] = d.budget_idr / 1e9
if os.path.exists(R + "sekat_estimate_fix.csv"):
    # the per-canal placement (sekat_estimate_place.py) supersedes the uniform-slope fix when present
    FX, IT = (("sekat_estimate_place.csv", "sekat_estimate_place_items.csv") if os.path.exists(R + "sekat_estimate_place.csv")
              else ("sekat_estimate_fix.csv", "sekat_estimate_items.csv"))
    fx = pd.read_csv(R + FX, dtype={"code": str}).set_index("code")
    it = pd.read_csv(R + IT, dtype={"code": str})
    ok = fx[fx.get("error", pd.Series(index=fx.index, dtype=object)).isna() & fx.budget_mid_new.notna()]
    m = d.code.isin(ok.index)
    d.loc[m, "sekat_ipg_estimate"] = d.loc[m, "code"].map(ok.sekat_estimated_new)
    for k, col in (("low", "budget_low_idr"), ("mid", "budget_idr"), ("high", "budget_high_idr")):
        d.loc[m, col] = d.loc[m, "code"].map(ok[f"budget_{k}_new"])
    d["jarak_sekat_awal_m"] = d.code.map(fx.spacing_old_m)
    d["jarak_sekat_m"] = d.code.map(fx.spacing_new_m)
    d["kemiringan_piksel"] = d.code.map(fx.slope_pixel_stored)
    d["kemiringan_1km"] = d.code.map(fx.slope_along_1km)
    GROUP = {"sekat_standard": "sekat_terhitung", "sekat_tertiary": "sekat_terhitung", "sekat_primary": "sekat_terhitung",
             "sekat_reinforced": "sekat_terhitung", "sekat_ipg_estimate": "sekat_perkiraan", "sekat_ipg_estimate_primary": "sekat_perkiraan",
             "canal_infill_segments": "penimbunan", "canal_closure_km": "penimbunan", "revegetation_ha": "revegetasi",
             "deep_wells": "sumur_bor", "pump_units": "pompa", "pump_fuel_l": "pompa"}
    it["grp"] = it.item.map(GROUP).fillna("lain")
    gs = it.pivot_table(index="code", columns="grp", values="cost_idr", aggfunc="sum", fill_value=0) / 1e9
    for g_ in ("sekat_terhitung", "sekat_perkiraan", "penimbunan", "revegetasi", "sumur_bor", "pompa"):
        d[f"biaya_{g_}_miliar"] = d.code.map(gs[g_]) if g_ in gs else 0.0
    # ---- sekat terhitung outside their own KHG (sekat_outside_khg.py, 6 Dec 2026): removed from the count and the budget at the
    #      KHG's own unit price of that block type (low, mid, high); the points are in layer sekat_di_luar_khg
    d["sekat_terhitung_di_luar_khg"] = 0
    d["biaya_di_luar_khg_miliar"] = 0.0
    if os.path.exists(R + "sekat_outside_khg.csv"):
        ox = pd.read_csv(R + "sekat_outside_khg.csv", dtype={"khg_code": str})
        if "tindakan" not in ox:
            ox["tindakan"] = "dikeluarkan dari rekap"
        # set apart by the run itself (sekat.outside_khg: separate): already outside its count and budget, only counted here
        dz = ox[ox.tindakan != "dikeluarkan dari rekap"].groupby("khg_code").size()
        d["sekat_terhitung_di_luar_khg"] = d.code.map(dz).fillna(0).astype(int)
        print(f"sekat set apart by the runs themselves: {int(dz.sum())} in {len(dz)} KHG (not subtracted)")
        ox = ox[ox.tindakan == "dikeluarkan dari rekap"]
        st = ox.sekat_type.astype(str).str.lower()
        ox["item"] = np.where(st.str.startswith("primary"), "sekat_primary", np.where(st.str.startswith("tertiary"), "sekat_tertiary",
                     np.where(st.str.startswith("standard"), "sekat_standard", "sekat_reinforced")))
        nx = ox.groupby(["khg_code", "item"]).size().rename("n").reset_index()
        unit = it[it.quantity > 0].groupby(["code", "item"])[["quantity", "cost_low_idr", "cost_idr", "cost_high_idr"]].sum()
        miss = []
        for r in nx.itertuples():
            m = d.code == r.khg_code
            if (r.khg_code, r.item) not in unit.index or not m.any():
                miss.append((r.khg_code, r.item, r.n))
                continue
            u = unit.loc[(r.khg_code, r.item)]
            lo, mid, hi = (r.n * u[c] / u.quantity for c in ("cost_low_idr", "cost_idr", "cost_high_idr"))
            d.loc[m, "sekat_terhitung"] -= r.n
            d.loc[m, "sekat_terhitung_di_luar_khg"] += r.n
            d.loc[m, "biaya_sekat_terhitung_miliar"] -= mid / 1e9
            d.loc[m, "biaya_di_luar_khg_miliar"] += mid / 1e9
            for col, v in (("budget_low_idr", lo), ("budget_idr", mid), ("budget_high_idr", hi)):
                d.loc[m, col] -= v
        if miss:
            raise SystemExit(f"sekat_outside_khg.csv: no budget item for {miss[:5]}")
        print(f"sekat outside their KHG removed from the recap (older runs): {len(ox)} in {ox.khg_code.nunique()} KHG, "
              f"Rp {d.biaya_di_luar_khg_miliar.sum():.2f} miliar (mid)")
        # a KHG whose every designed block lay outside it, with nothing else to build, has no block to build inside it
        z = d.kat_id.isin(["1", "2"]) & (d.sekat_terhitung_di_luar_khg > 0) & (d.sekat_terhitung <= 0) & (d.sekat_ipg_estimate.fillna(0) <= 0) & (d.budget_idr.abs() < 1e3)
        d.loc[z, "kat_id"] = "2"
        d.loc[z, "kategori"] = "Selesai: pump berjalan, tidak ada sekat yang perlu dibangun"
        d.loc[z, "alasan"] = "semua usulan sekat berada di luar batas KHG"
        if z.any():
            print("now category 2 (all designed blocks outside the KHG):", d[z].code.tolist())
d["sekat_perkiraan"] = d.sekat_ipg_estimate

# ---- national prioritisation v2 (type A-E, intervention, scores) and BPGMN's 82 KHG
F = pd.read_csv(W + "re-peat/reports/national_profile/final/final_khg.csv")
F["code"] = F.khg_code.str.replace(r"^KHG\.", "", regex=True)
TY = pd.read_csv(W + "re-peat/reports/national_profile/final/final_types.csv").set_index("type").type_id.to_dict()
INTV = {"rewetting": "pembasahan", "revegetation": "revegetasi", "rewetting and revegetation": "pembasahan dan revegetasi", "protect": "perlindungan"}
F = F.set_index("code")
d["tipe_nasional"] = d.code.map(F.type)
d["tipe_nasional_nama"] = d.tipe_nasional.map(TY)
d["intervensi_nasional"] = d.code.map(F.intervention).map(INTV)
d["peringkat_urgensi_337"] = d.code.map(F.rank_urgency_337)
for k in ("urgency", "stake", "complexity", "feasibility", "people"):
    d[f"skor_{k}"] = d.code.map(F[k])
d["kelayakan_rendah"] = d.code.map(F.flag_low_feasibility).map({True: "ya", False: "tidak"})
d["paparan_tinggi"] = d.code.map(F.flag_high_exposure).map({True: "ya", False: "tidak"})
d["stabilitas_tipe"] = d.code.map(F.type_stability)
O82 = pd.read_csv(W + "re-peat/docs/reference/bpgmn_82_khg_matched_20261127.csv")
O82 = O82[O82.score >= 0.8].assign(code=lambda x: x.khg_code.str.replace(r"^KHG\.", "", regex=True)).set_index("code")
d["bpgmn_82"] = d.code.isin(O82.index).map({True: "ya", False: "tidak"})
d["bpgmn_target_ha"] = d.code.map(O82.target_ha)
d["bpgmn_sekat"] = d.code.map(O82.sekat)
d["bpgmn_timbun"] = d.code.map(O82.timbun)
d["anggaran_miliar"] = d.budget_idr / 1e9
d["anggaran_low_miliar"] = d.budget_low_idr / 1e9
d["anggaran_high_miliar"] = d.budget_high_idr / 1e9
d["deficit"] = d.st_deficit.fillna(False).astype(bool)
d["sumber"] = d.src.map({"drive": "Drive tim", "local": "folder lokal", "reprice": "Drive tim, harga dihitung ulang 27 Nov",
                         "rerun": "Drive tim, desain sekat dihitung ulang 7 Des (sekat di luar KHG disisihkan)"}).fillna("-")
if "override" in d.columns:
    d.loc[d.override.notna(), "sumber"] = "folder lokal tim (dipilih pemilik, 28 Nov: run Drive hanya 3 sub-KHG)"
d["status_cocok"] = ""
d.loc[(d.Status == "Selesai") & d.kat_id.isin(["4", "8"]), "status_cocok"] = "rekap: Selesai, bukti tidak mendukung"
d.loc[(d.Status.str.startswith("Kendala")) & d.kat_id.isin(["1", "2"]), "status_cocok"] = "rekap: Kendala, padahal pump selesai"
d.loc[(d.Status == "Dibatalkan") & d.kat_id.isin(["1", "2"]), "status_cocok"] = "rekap: Dibatalkan; dijalankan 28 Nov atas permintaan pemilik"
d.to_csv(R + "recap337_final.csv", index=False)

# ---- summaries
print(d.groupby(["kat_id", "kategori"]).agg(khg=("code", "size"), ha=("Luas (ha)", "sum")).to_string())
print("\nalasan kategori 3/4/5/7/8:")
print(d[d.kat_id.isin(["4", "5", "7", "8"])][["code", "Nama KHG", "Pelaksana", "Status", "kategori", "alasan"]].to_string(index=False, max_colwidth=90))
p = d[d.kat_id == "1"]
print("\nanggaran per versi harga:", p.groupby("versi_harga").agg(khg=("code", "size"), miliar=("anggaran_miliar", "sum"),
      sekat=("sekat_designed", "sum"), ipg=("sekat_ipg_estimate", "sum")).round(1).to_string())
print("status mismatch:", d.status_cocok.value_counts().to_dict())
print("deficit available:", int(d.deficit.sum()), "| pump DEM:", d.pump_dem.value_counts().to_dict())
print("cat3 detail:", d[d.kat_id == "3"].alasan.str.split(" \\(").str[0].value_counts().to_dict(), "with other stages done:", int(d[d.kat_id == "3"].kategori.str.contains("tahap lain").sum()))
d.to_pickle(R + "recap337_final.pkl")
