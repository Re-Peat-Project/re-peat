#!/usr/bin/env python3
"""Hasil 337 KHG dipisah menurut kawasan hutan dan APL (permintaan KLH, 1 Desember 2026).

  python recap337_kawasan.py [--base-xlsx <rekap.xlsx>] [--gpkg <RE-PEAT_337KHG_spasial.gpkg>] [--out <folder>] [--skip-spatial]

Masukan
  peta kawasan hutan  _data/landstatus/KWSHUTAN_AR_250K_2023_Transcripted.gpkg (fungsi kawasan 1:250.000, 2023)
  GeoPackage paket    RE-PEAT_337KHG_spasial.gpkg (lapisan khg_337, sub_khg, kanal, sekat_*, pompa); tidak diubah
  rekap Excel         versi yang disunting tim (--base-xlsx); lembar yang ada tidak diubah, hanya kamus yang ditambah baris

Kelompok kawasan (kolom FUNGSIKWS)
  Kawasan hutan   Hutan Konservasi (KSA/KPA: CA, SM, TN, TWA, Tahura, TB, termasuk perairan), Hutan Lindung (HL),
                  Hutan Produksi (HP, HPT), Hutan Produksi yang dapat Dikonversi (HPK)
  APL             Areal Penggunaan Lain: di luar kawasan hutan
  Lainnya         tubuh air dan danau; "belum terdefinisi" (termasuk bagian KHG yang tidak tertutup peta kawasan)

Cara pemisahan
  luas            irisan poligon dengan peta kawasan, luas pada proyeksi luas-sama EPSG:6933;
  titik           sekat terhitung, sekat perkiraan, sekat eksisting, pompa: menurut letak titik;
  biaya sekat     menurut letak titik sekat, dengan biaya satuan rata-rata sekat terhitung (atau perkiraan) di KHG itu;
  penimbunan      menurut panjang kanal di sub-KHG berintervensi penimbunan (close_canals) per kelompok;
  revegetasi      menurut luas sub-KHG berintervensi revegetasi dan siaga api (revegetate_fire) per kelompok;
  sumur bor       menurut luas sub-KHG berintervensi sekat dan sumur bor (block_wells) per kelompok;
  pompa           menurut letak titik pompa yang masuk anggaran.
Penimbunan, revegetasi dan sumur bor dianggarkan per KHG, bukan per lokasi: pembagiannya perkiraan menurut panjang atau luas.
Bila sub-KHG berintervensi itu tidak ada, dibagi menurut luas KHG. Sekat dan anggaran dihitung untuk KHG kategori 1 (278 KHG sejak 6 Des 2026,
sama dengan lembar Ringkasan); luas untuk semua 337 KHG.

Keluaran di --out
  Rekap_337_KHG_RE-PEAT_kawasan_hutan.xlsx     rekap tim + lembar kawasan hutan
  RE-PEAT_337KHG_spasial_kawasan_hutan.gpkg    salinan GeoPackage paket + lapisan kawasan (lihat kamus_data)
  kawasan_337KHG_long.csv                      tabel panjang KHG x kelompok
"""
import argparse
import shutil
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _paths import WS, PKG_GPKG, KLH, KLH_BASE, VERSION_TEXT  # noqa: E402

KWS = WS + "_data/landstatus/KWSHUTAN_AR_250K_2023_Transcripted.gpkg"
GPKG = PKG_GPKG
OUT = KLH.rstrip("/")
BASE = KLH_BASE
EA = 6933
KAT1 = "Selesai: desain sekat dan anggaran"
KEL = ["Hutan Konservasi", "Hutan Lindung", "Hutan Produksi (HP, HPT)", "Hutan Produksi Konversi (HPK)", "APL", "Tubuh air",
       "Belum terdefinisi"]
STATUS = {k: "Kawasan hutan" for k in KEL[:4]} | {"APL": "APL", "Tubuh air": "Lainnya", "Belum terdefinisi": "Lainnya"}
ST = ["Kawasan hutan", "APL", "Lainnya"]


def kelompok(code: int) -> str:
    if code == 100700:
        return "APL"
    if code == 100100:
        return "Hutan Lindung"
    if code in (100300, 100400):
        return "Hutan Produksi (HP, HPT)"
    if code == 100500:
        return "Hutan Produksi Konversi (HPK)"
    if code in (500100, 500300):
        return "Tubuh air"
    if code == 0:
        return "Belum terdefinisi"
    return "Hutan Konservasi"                     # 100000 and 1002xx: KSA/KPA, CA, SM, TB, TN, TWA, Tahura (and marine parts)


def cut(feats: gpd.GeoDataFrame, kws: gpd.GeoDataFrame, keep: list, poly: bool) -> list:
    """Features x forest-area polygons (EPSG:4326); the part outside the map becomes 'Belum terdefinisi'."""
    want = "Polygon" if poly else "String"
    clean = lambda x: shapely.union_all([y for y in getattr(x, "geoms", [x]) if y.geom_type.endswith(want)]) if not x.is_empty else x
    out = []
    cover = shapely.union_all(kws.geometry.values) if len(kws) else None
    for _, p in feats.iterrows():
        g = shapely.make_valid(p.geometry)
        idx = kws.sindex.query(g, predicate="intersects")
        for i in idx:
            x = clean(shapely.intersection(g, kws.geometry.iloc[i]))
            if x.is_empty:
                continue
            out.append({**{k: p[k] for k in keep}, "kelompok": kws.kelompok.iloc[i], "fungsi": kws.Fungsi.iloc[i], "geometry": x})
        rest = clean(shapely.difference(g, cover)) if cover is not None and len(idx) else g
        if not rest.is_empty and (rest.area > 1e-9 if poly else rest.length > 1e-6):
            out.append({**{k: p[k] for k in keep}, "kelompok": "Belum terdefinisi", "fungsi": "di luar peta kawasan", "geometry": rest})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gpkg", default=GPKG)
    ap.add_argument("--base-xlsx", default=BASE)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--skip-spatial", action="store_true", help="reuse <out>/_kawasan_cache.gpkg")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    cache = out / "_kawasan_cache.gpkg"
    khg = gpd.read_file(a.gpkg, layer="khg_337")
    K = khg.set_index("khg_code")

    if not a.skip_spatial:
        kws = gpd.read_file(KWS, columns=["FUNGSIKWS", "Fungsi_KWS", "Fungsi"])
        kws["kelompok"] = kws.FUNGSIKWS.astype(int).map(kelompok)
        sel = np.unique(np.concatenate([kws.sindex.query(g, predicate="intersects") for g in khg.geometry]))
        kws = kws.iloc[sel].copy()
        bad = ~kws.is_valid
        kws.loc[bad, "geometry"] = kws.loc[bad].geometry.make_valid()
        kws = kws.reset_index(drop=True)
        print("forest-area polygons touching the KHG:", len(kws), flush=True)
        sub = gpd.read_file(a.gpkg, layer="sub_khg", columns=["khg_code", "unit_id", "intervention", "intervention_label"])
        cc_all = sub[sub.intervention == "close_canals"]
        kanal = gpd.read_file(a.gpkg, layer="kanal", where="khg_code IN (" + ",".join(f"'{c}'" for c in cc_all.khg_code.unique()) + ")")
        kanal_by = dict(tuple(kanal.groupby("khg_code")))
        print("canals read:", len(kanal), flush=True)
        import time
        kx, sx, cx, km = [], [], [], []
        for i, (code, kg) in enumerate(K.geometry.items()):
            t0 = time.time()
            kk = kws.iloc[kws.sindex.query(kg, predicate="intersects")].reset_index(drop=True)
            x0, y0, x1, y1 = kg.bounds                                # cut the (province-sized) map polygons to the KHG box first
            kk["geometry"] = shapely.make_valid(shapely.clip_by_rect(kk.geometry.values, x0 - .01, y0 - .01, x1 + .01, y1 + .01))
            kk = kk[~kk.geometry.is_empty].reset_index(drop=True)
            kx += cut(gpd.GeoDataFrame({"khg_code": [code], "geometry": [kg]}, crs=4326), kk, ["khg_code"], True)
            m = kk.copy()
            m["geometry"] = m.geometry.intersection(shapely.make_valid(kg))
            m = m[~m.geometry.is_empty]
            m["khg_code"] = code
            km.append(m)
            s = sub[sub.khg_code == code].reset_index(drop=True)
            if len(s):
                sx += cut(s, kk, ["khg_code", "unit_id", "intervention", "intervention_label"], True)
                cc = s[s.intervention == "close_canals"]
                if len(cc):
                    u = shapely.make_valid(cc.geometry.union_all())
                    can = kanal_by.get(code, kanal.iloc[:0])
                    can = can[can.intersects(u)].copy()
                    if len(can):
                        can["geometry"] = can.geometry.intersection(u)
                        can = can[~can.geometry.is_empty]
                        cx += cut(can.reset_index(drop=True), kk, ["khg_code", "kelas_kanal"], False)
            print(f"  {i + 1}/337 {code} {time.time() - t0:.1f} s", flush=True)
        kx, sx, cx = (gpd.GeoDataFrame(x, geometry="geometry", crs=4326) for x in (kx, sx, cx))
        km = pd.concat(km, ignore_index=True)
        for g in (kx, sx, km):
            g["luas_ha"] = g.to_crs(EA).area / 1e4
        cx["panjang_m"] = cx.to_crs(EA).length                     # used as shares within a KHG only
        for nm, g in (("khg", kx), ("sub", sx), ("kanal", cx),
                      ("peta", km[["khg_code", "FUNGSIKWS", "Fungsi_KWS", "Fungsi", "kelompok", "luas_ha", "geometry"]])):
            g.to_file(cache, layer=nm, driver="GPKG")
    kx, sx, cx, km = (gpd.read_file(cache, layer=n) for n in ("khg", "sub", "kanal", "peta"))

    def pts(layer):
        p = gpd.read_file(a.gpkg, layer=layer)
        j = gpd.sjoin(p, kx[["kelompok", "geometry"]], how="left", predicate="within").drop(columns="index_right")
        j = j[~j.index.duplicated()]
        j["kelompok_kawasan"] = j.kelompok.fillna("Belum terdefinisi")
        j["status_kawasan"] = j.kelompok_kawasan.map(STATUS)
        return j.drop(columns="kelompok")

    th, pk, ex, pm = pts("sekat_terhitung"), pts("sekat_perkiraan"), pts("sekat_eksisting"), pts("pompa")
    print("points:", len(th), len(pk), len(ex), len(pm), flush=True)

    def tab(df, val=None):
        col = "kelompok_kawasan" if "kelompok_kawasan" in df else "kelompok"
        if val:
            t = df.pivot_table(index="khg_code", columns=col, values=val, aggfunc="sum", fill_value=0)
        else:
            t = df.groupby(["khg_code", col]).size().unstack(fill_value=0)
        return t.reindex(index=K.index, columns=KEL, fill_value=0).fillna(0)

    luas = tab(kx, "luas_ha")
    n_th, n_pk, n_ex = tab(th), tab(pk), tab(ex)
    pm_b = pm[pm.masuk_anggaran.astype(str).str.lower().isin(["ya", "true", "1"])] if "masuk_anggaran" in pm else pm
    n_pm = tab(pm_b)
    sh = lambda t: t.div(t.sum(axis=1).replace(0, np.nan), axis=0)
    area_sh = sh(luas)

    def alloc(total, s):
        s = s.copy()
        miss = s.isna().all(axis=1)
        s.loc[miss] = area_sh.loc[miss]
        return s.fillna(0).mul(total.fillna(0), axis=0)

    B = {"biaya_sekat_terhitung_miliar": alloc(K.biaya_sekat_terhitung_miliar, sh(n_th)),
         "biaya_sekat_perkiraan_miliar": alloc(K.biaya_sekat_perkiraan_miliar, sh(n_pk)),
         "biaya_penimbunan_miliar": alloc(K.biaya_penimbunan_miliar, sh(tab(cx, "panjang_m"))),
         "biaya_revegetasi_miliar": alloc(K.biaya_revegetasi_miliar, sh(tab(sx[sx.intervention == "revegetate_fire"], "luas_ha"))),
         "biaya_sumur_bor_miliar": alloc(K.biaya_sumur_bor_miliar, sh(tab(sx[sx.intervention == "block_wells"], "luas_ha")))}
    rest = (K.anggaran_miliar.fillna(0) - sum(K[c].fillna(0) for c in B)).clip(lower=0)
    B["biaya_pompa_miliar"] = alloc(rest, sh(n_pm))
    ang = sum(B.values())

    kat1 = K.kategori_akhir == KAT1
    rows = []
    for code in K.index:
        c1 = bool(kat1[code])
        for k in KEL:
            r = {"khg_code": code, "khg_nama": K.at[code, "khg_nama"], "provinsi": K.at[code, "provinsi"],
                 "kategori_akhir": K.at[code, "kategori_akhir"], "kelompok": k, "status": STATUS[k], "luas_ha": luas.at[code, k],
                 "sekat_terhitung": int(n_th.at[code, k]) if c1 else 0, "sekat_perkiraan": int(n_pk.at[code, k]) if c1 else 0,
                 "sekat_eksisting": int(n_ex.at[code, k]), "pompa": int(n_pm.at[code, k]) if c1 else 0}
            r.update({c: (float(t.at[code, k]) if c1 else 0.0) for c, t in B.items()})
            r["anggaran_miliar"] = float(ang.at[code, k]) if c1 else 0.0
            rows.append(r)
    L = pd.DataFrame(rows)
    L.to_csv(out / "kawasan_337KHG_long.csv", index=False, float_format="%.4f")
    c1 = K[kat1]
    chk = [("luas 337 KHG (ha; rekap dihitung pada proyeksi lain)", L.luas_ha.sum(), K.luas_ha.sum()),
           ("sekat terhitung KHG kategori 1", L.sekat_terhitung.sum(), c1.sekat_terhitung.sum()),
           ("sekat perkiraan KHG kategori 1", L.sekat_perkiraan.sum(), c1.sekat_perkiraan.sum()),
           ("anggaran KHG kategori 1 (Rp miliar)", L.anggaran_miliar.sum(), c1.anggaran_miliar.sum())]
    for n, x, y in chk:
        print(f"check {n}: {x:,.1f} against {y:,.1f}", flush=True)
    write_gpkg(a.gpkg, out, kx, sx, cx, km, th, pk, ex, pm, L)
    write_xlsx(a.base_xlsx, out, L, chk)


# ------------------------------------------------------------------------------------------------------------------- external
# The workbook goes to KLH: team-internal process (who ran which KHG, team status, file names, correction history, tool names)
# is taken out, and the category names say what the result is, not which pipeline step ran.
KAT_NAMA = {
    "Selesai: pump berjalan, tidak ada sekat yang perlu dibangun": "Selesai: tidak ada sekat yang perlu dibangun",
    "Tidak dapat didesain: tidak ada kanal primer/sekunder (tahap lain selesai)":
        "Tidak dapat didesain: tidak ada kanal primer/sekunder (prioritas dan neraca air tersedia)",
}
TEKS = {
    "pump tidak menemukan lokasi sekat": "tidak ada ruas kanal yang perlu disekat (lahan sangat datar atau sekat yang ada sudah cukup)",
    "Tidak perlu dijalankan ulang selama peta kanal tidak berubah. Laporkan hasil tahap prioritas/neraca; usulan intervensi "
    "non-sekat (revegetasi, pencegahan kebakaran). Periksa apakah peta kanal memang lengkap.":
        "Usulan intervensi non-sekat: perlindungan, revegetasi, pencegahan kebakaran, dan pemantauan. Kelengkapan peta kanal "
        "perlu dicek dengan citra satelit terbaru.",
    "Cari DEM pengganti (LiDAR atau DEMNAS) lalu jalankan; untuk KHG sangat kecil, laporkan tanpa desain.":
        "KHG sangat kecil dan sempit; dilaporkan tanpa desain. Bila diperlukan, sekat dapat ditetapkan langsung dari survei lapangan.",
    "baru (beton primer + timbun tiap 500 m)": "sekat beton di kanal primer, timbunan tiap 500 m",
}
INTERNAL_COLS = ["Pelaksana", "Status rekap tim", "Tahapan yang ada", "Sumber data kanal", "Sekat perkiraan sebelum koreksi",
                 "Anggaran sebelum koreksi (Rp miliar)", "Versi harga", "Sumber hasil", "Berkas hasil di Drive", "Selisih status",
                 "Keterangan tim", "BPGMN: target (ha)", "BPGMN: sekat", "BPGMN: timbun"]   # BPGMN plan figures stay internal
SUB = {" (sebelum koreksi kemiringan)": " (kemiringan per piksel; jumlah untuk anggaran ada di lapisan sekat_perkiraan)",
       "dari peta kanal KLH (00_inputs tiap KHG)": "dari peta kanal KLH",
       "RE-PEAT_337KHG_spasial.gpkg": "RE-PEAT_337KHG_spasial_kawasan_hutan.gpkg"}


def rename(v):
    if not isinstance(v, str):
        return v
    v = KAT_NAMA.get(v, v)
    v = TEKS.get(v, v)
    for a, b in SUB.items():
        v = v.replace(a, b)
    return v


def bersihkan(wb):
    from openpyxl.utils import get_column_letter
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str):
                    c.value = rename(c.value)
    # Ringkasan: date line and the internal notes
    ws = wb["Ringkasan"]
    for row in ws.iter_rows():
        for c in row:
            v = c.value if isinstance(c.value, str) else ""
            if v.startswith("Per ") and " 2026." in v[:30]:
                c.value = f"Per {VERSION_TEXT}. Dihitung dari hasil analisis setiap KHG."
            elif v.startswith("• Koreksi ") or v.startswith("• 8 KHG berbeda antara status rekap tim") or " KHG berbeda antara status rekap tim" in v:
                c.value = None
            elif v == "Anggaran KHG kategori 1 menurut versi harga":
                c.value = "Anggaran KHG kategori 1"
            elif v == "Versi harga":
                c.value = "Dasar harga"
            elif v == "Sekat rencana BPGMN":                      # the BPGMN plan comparison column
                for r in range(c.row, ws.max_row + 1):
                    x = ws.cell(r, c.column)
                    if r > c.row and ws.cell(r, 1).value in (None, ""):
                        break                                     # end of the table
                    if type(x).__name__ != "MergedCell":
                        from openpyxl.styles import PatternFill
                        x.value = None
                        x.fill = PatternFill()
    # internal columns: Rincian and the table of KHG without a design
    for name, hrow in (("Rincian 337 KHG", 1), ("Kendala dan tindak lanjut", 1)):
        ws = wb[name]
        widths = {}
        heads = [ws.cell(hrow, j).value for j in range(1, ws.max_column + 1)]
        keep = [h for h in heads if h not in INTERNAL_COLS]
        for j, h in enumerate(heads, 1):
            widths[h] = ws.column_dimensions[get_column_letter(j)].width
        for j in range(len(heads), 0, -1):
            if heads[j - 1] in INTERNAL_COLS:
                ws.delete_cols(j)
        for j, h in enumerate(keep, 1):
            ws.column_dimensions[get_column_letter(j)].width = widths.get(h) or 14
        if ws.auto_filter.ref:
            ws.auto_filter.ref = f"A{hrow}:{get_column_letter(len(keep))}{ws.max_row}"
    ks = wb["Kamus data spasial"]                                  # existing blocks: the field is the builder of the block
    for r in range(1, ks.max_row + 1):
        if ks.cell(r, 1).value == "sekat_eksisting" and ks.cell(r, 2).value == "pelaksana":
            ks.cell(r, 3).value = "Pelaksana pembangunan sekat (dari data sekat BRG/BRGM; sebagian besar kosong)"
    # Kamus kolom: drop the rows of the removed columns
    ws = wb["Kamus kolom"]
    for r in range(ws.max_row, 0, -1):
        if ws.cell(r, 1).value in INTERNAL_COLS:
            ws.delete_rows(r)


# ------------------------------------------------------------------------------------------------------------------- GeoPackage
KAMUS = [
    ("kawasan_hutan", "(lapisan)", "Peta kawasan hutan 1:250.000 (2023, KLHK) dipotong per KHG: sumber pemisahan kawasan hutan dan APL"),
    ("kawasan_hutan", "FUNGSIKWS", "Kode fungsi kawasan pada peta sumber"),
    ("kawasan_hutan", "Fungsi_KWS", "Nama fungsi kawasan pada peta sumber"),
    ("kawasan_hutan", "Fungsi", "Singkatan fungsi kawasan (HL, HP, HPT, HPK, CA, TN, APL, ...)"),
    ("kawasan_hutan", "kelompok", "Kelompok kawasan: Hutan Konservasi, Hutan Lindung, Hutan Produksi (HP, HPT), Hutan Produksi Konversi (HPK), APL, Tubuh air, Belum terdefinisi"),
    ("kawasan_hutan", "luas_ha", "Luas bagian ini di dalam KHG (ha, proyeksi luas-sama EPSG:6933)"),
    ("khg_337_kawasan", "(lapisan)", "Batas KHG dipotong menurut kelompok kawasan; bagian KHG di luar peta kawasan diberi kelompok Belum terdefinisi"),
    ("khg_337_kawasan", "kelompok", "Kelompok kawasan (lihat lapisan kawasan_hutan)"),
    ("khg_337_kawasan", "status", "Kawasan hutan, APL (di luar kawasan hutan), atau Lainnya (tubuh air, belum terdefinisi)"),
    ("khg_337_kawasan", "fungsi", "Singkatan fungsi kawasan pada peta sumber"),
    ("khg_337_kawasan", "luas_ha", "Luas (ha)"),
    ("sub_khg_kawasan", "(lapisan)", "Sub-KHG dipotong menurut kelompok kawasan; dasar pembagian biaya revegetasi (revegetate_fire) dan sumur bor (block_wells)"),
    ("sub_khg_kawasan", "intervention", "Kode intervensi sub-KHG (sama dengan lapisan sub_khg)"),
    ("sub_khg_kawasan", "luas_ha", "Luas bagian sub-KHG (ha)"),
    ("kanal_timbun_kawasan", "(lapisan)", "Kanal di sub-KHG berintervensi penimbunan (close_canals) dipotong menurut kelompok kawasan; dasar pembagian biaya penimbunan"),
    ("kanal_timbun_kawasan", "panjang_m", "Panjang potongan kanal (m, untuk proporsi di dalam KHG)"),
    ("rekap_kawasan", "(tabel)", "Tabel KHG x kelompok kawasan: luas, sekat, pompa, dan anggaran per komponen (dasar lembar Kawasan hutan di Excel); sekat dan anggaran hanya untuk KHG kategori 1"),
    ("sekat_terhitung", "kelompok_kawasan", "Kelompok kawasan di lokasi sekat"),
    ("sekat_terhitung", "status_kawasan", "Kawasan hutan, APL, atau Lainnya"),
    ("sekat_perkiraan", "kelompok_kawasan", "Kelompok kawasan di lokasi sekat"),
    ("sekat_perkiraan", "status_kawasan", "Kawasan hutan, APL, atau Lainnya"),
    ("sekat_eksisting", "kelompok_kawasan", "Kelompok kawasan di lokasi sekat"),
    ("sekat_eksisting", "status_kawasan", "Kawasan hutan, APL, atau Lainnya"),
    ("pompa", "kelompok_kawasan", "Kelompok kawasan di lokasi pompa"),
    ("pompa", "status_kawasan", "Kawasan hutan, APL, atau Lainnya"),
]


def write_gpkg(src, out, kx, sx, cx, km, th, pk, ex, pm, L):
    g = out / "RE-PEAT_337KHG_spasial_kawasan_hutan.gpkg"
    shutil.copy2(src, g)
    nm = pyogrio.read_dataframe(src, layer="khg_337", columns=["khg_code", "khg_nama", "provinsi"], read_geometry=False)
    km = km.merge(nm, on="khg_code")
    km[["khg_code", "khg_nama", "provinsi", "FUNGSIKWS", "Fungsi_KWS", "Fungsi", "kelompok", "luas_ha", "geometry"]].to_file(
        g, layer="kawasan_hutan", driver="GPKG")
    for name, d, cols in (("khg_337_kawasan", kx, ["khg_code", "khg_nama", "provinsi", "kelompok", "status", "fungsi", "luas_ha"]),
                          ("sub_khg_kawasan", sx, ["khg_code", "khg_nama", "unit_id", "intervention", "intervention_label", "kelompok",
                                                   "status", "fungsi", "luas_ha"]),
                          ("kanal_timbun_kawasan", cx, ["khg_code", "khg_nama", "kelas_kanal", "kelompok", "status", "fungsi", "panjang_m"])):
        d = d.merge(nm[["khg_code", "khg_nama", "provinsi"]] if "provinsi" in cols else nm[["khg_code", "khg_nama"]], on="khg_code")
        d["status"] = d.kelompok.map(STATUS)
        d[cols + ["geometry"]].to_file(g, layer=name, driver="GPKG")
    for name, p in (("sekat_terhitung", th), ("sekat_perkiraan", pk), ("sekat_eksisting", ex), ("pompa", pm)):
        p.to_file(g, layer=name, driver="GPKG")                    # the package layer with two columns added
    pyogrio.write_dataframe(L.assign(kategori_akhir=L.kategori_akhir.map(rename)), g, layer="rekap_kawasan", driver="GPKG")
    k = gpd.read_file(src, layer="khg_337")
    k["kategori_akhir"] = k.kategori_akhir.map(rename)
    k["alasan"] = k.alasan.map(rename)
    k.to_file(g, layer="khg_337", driver="GPKG")                 # category names as in the workbook
    kam = pyogrio.read_dataframe(src, layer="kamus_data")
    kam = pd.concat([kam, pd.DataFrame(KAMUS, columns=["lapisan", "kolom", "keterangan"])], ignore_index=True)
    pyogrio.write_dataframe(kam, g, layer="kamus_data", driver="GPKG")
    print("wrote", g, flush=True)


# ------------------------------------------------------------------------------------------------------------------- Excel
def write_xlsx(base, out, L, chk):
    from openpyxl import load_workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = load_workbook(base)
    bersihkan(wb)
    n1 = L[L.kategori_akhir == KAT1].khg_code.nunique()
    L = L.assign(kategori_akhir=L.kategori_akhir.map(rename))
    hdr = PatternFill("solid", fgColor="1F3A5F")
    hf, bold = Font(bold=True, color="FFFFFF"), Font(bold=True)
    wrap = Alignment(wrap_text=True, vertical="top")

    def table(ws, r0, df, fmt=None):
        for j, c in enumerate(df.columns, 1):
            x = ws.cell(r0, j, c)
            x.fill, x.font, x.alignment = hdr, hf, Alignment(wrap_text=True, vertical="center")
        for i, row in enumerate(df.itertuples(index=False), r0 + 1):
            strong = isinstance(row[0], str) and (row[0].startswith("Jumlah") or row[0] in ST)
            for j, v in enumerate(row, 1):
                v = None if (isinstance(v, float) and np.isnan(v)) else (v.item() if hasattr(v, "item") else v)
                x = ws.cell(i, j, v)
                if fmt and df.columns[j - 1] in fmt:
                    x.number_format = fmt[df.columns[j - 1]]
                if strong:
                    x.font = bold
        return r0 + len(df) + 1

    num = ["luas_ha", "sekat_terhitung", "sekat_perkiraan", "sekat_eksisting", "pompa", "biaya_sekat_terhitung_miliar",
           "biaya_sekat_perkiraan_miliar", "biaya_penimbunan_miliar", "biaya_revegetasi_miliar", "biaya_sumur_bor_miliar",
           "biaya_pompa_miliar", "anggaran_miliar"]
    tot_luas, tot_ang = L.luas_ha.sum(), L.anggaran_miliar.sum()
    money = ["Anggaran (Rp miliar)", "Biaya sekat terhitung", "Biaya sekat perkiraan", "Biaya penimbunan kanal", "Biaya revegetasi",
             "Biaya sumur bor", "Biaya pompa"]

    ws = wb.create_sheet("Kawasan hutan - ringkasan")
    ws["A1"] = "Hasil 337 KHG menurut kawasan hutan dan APL"
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = (f"Peta kawasan hutan 1:250.000 (KLHK, 2023). Luas untuk 337 KHG; sekat dan anggaran untuk {n1} KHG kategori 1 "
                "(selesai dengan desain sekat dan anggaran), sama dengan lembar Ringkasan. Biaya dalam Rp miliar.")
    g = L.groupby(["status", "kelompok"], sort=False)[num].sum().reset_index()
    rows = []
    for s in ST:
        part = g[g.status == s]
        rows.append({"k": s, **part[num].sum().to_dict()})
        rows += [{"k": "   " + r.kelompok, **r[num].to_dict()} for _, r in part.iterrows() if r.kelompok != s]
    rows.append({"k": "Jumlah", **L[num].sum().to_dict()})
    R = pd.DataFrame(rows)
    R["luas_persen"] = R.luas_ha / tot_luas * 100
    R["anggaran_persen"] = R.anggaran_miliar / tot_ang * 100
    R = R[["k", "luas_ha", "luas_persen", "sekat_terhitung", "sekat_perkiraan", "sekat_eksisting", "anggaran_miliar",
           "anggaran_persen", "biaya_sekat_terhitung_miliar", "biaya_sekat_perkiraan_miliar", "biaya_penimbunan_miliar",
           "biaya_revegetasi_miliar", "biaya_sumur_bor_miliar", "biaya_pompa_miliar"]]
    R.columns = ["Kelompok kawasan", "Luas KHG (ha)", "Luas (%)", "Sekat terhitung", "Sekat perkiraan", "Sekat eksisting",
                 "Anggaran (Rp miliar)", "Anggaran (%)", "Biaya sekat terhitung", "Biaya sekat perkiraan", "Biaya penimbunan kanal",
                 "Biaya revegetasi", "Biaya sumur bor", "Biaya pompa"]
    f = {c: "#,##0" for c in R.columns[1:]} | {"Luas (%)": "0.0", "Anggaran (%)": "0.0"} | {c: "#,##0.0" for c in money}
    r = table(ws, 4, R, fmt=f)
    dom = L.groupby(["khg_code", "status"]).luas_ha.sum().unstack().reindex(columns=ST, fill_value=0)
    shr = dom["Kawasan hutan"] / dom.sum(axis=1)
    labels = ["< 10% (hampir seluruhnya APL atau lainnya)", "10-50%", "50-90%", "> 90%"]
    cls = pd.cut(shr, [-.01, .1, .5, .9, 1.01], labels=labels)
    C = cls.value_counts().reindex(labels).rename_axis("Bagian luas KHG di kawasan hutan").reset_index(name="Jumlah KHG")
    r += 2
    ws.cell(r, 1, "Jumlah KHG menurut bagian luasnya yang berada di kawasan hutan").font = bold
    r = table(ws, r + 1, C)
    r += 2
    ws.cell(r, 1, "Catatan").font = bold
    notes = [
        "• Kawasan hutan = Hutan Konservasi (KSA/KPA: cagar alam, suaka margasatwa, taman nasional, taman wisata alam, tahura, taman "
        "buru), Hutan Lindung, Hutan Produksi (tetap dan terbatas), dan Hutan Produksi yang dapat Dikonversi. APL = Areal Penggunaan "
        "Lain, di luar kawasan hutan.",
        "• Sekat dipisah menurut letak titiknya. Biaya penimbunan kanal, revegetasi, dan sumur bor dianggarkan per KHG, tidak per lokasi; "
        "pembagiannya diperkirakan menurut panjang kanal (penimbunan) atau luas sub-KHG (revegetasi, sumur bor) yang mendapat intervensi "
        "itu di tiap kelompok kawasan.",
        "• Peta kawasan hutan berskala 1:250.000: batasnya dapat bergeser beberapa ratus meter dari keadaan di lapangan, dan perubahan "
        "setelah 2023 belum tercakup. Bagian KHG di luar cakupan peta diberi kelompok Belum terdefinisi.",
        "• Semua lapisan untuk memeriksa dan mengulang perhitungan ada di RE-PEAT_337KHG_spasial_kawasan_hutan.gpkg: kawasan_hutan, "
        "khg_337_kawasan, sub_khg_kawasan, kanal_timbun_kawasan, tabel rekap_kawasan, dan kolom kelompok_kawasan dan status_kawasan "
        "pada lapisan sekat dan pompa.",
        "• Pemeriksaan terhadap rekap: " + "; ".join(f"{n} {x:,.1f} (rekap {y:,.1f})" for n, x, y in chk) + ".",
    ]
    for i, n in enumerate(notes, r + 1):
        ws.cell(i, 1, n).alignment = wrap
        ws.merge_cells(start_row=i, start_column=1, end_row=i, end_column=10)
        ws.row_dimensions[i].height = 48
    ws.column_dimensions["A"].width = 44
    for j in range(2, 15):
        ws.column_dimensions[ws.cell(4, j).column_letter].width = 14
    ws.row_dimensions[4].height = 32

    lab = {"luas_ha": "Luas (ha)", "sekat_terhitung": "Sekat terhitung", "sekat_perkiraan": "Sekat perkiraan", "anggaran_miliar": "Anggaran (Rp miliar)"}
    ws = wb.create_sheet("Kawasan hutan - per KHG")
    ws["A1"] = "Per KHG: luas, sekat, dan anggaran di kawasan hutan, APL, dan lainnya"
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = "Sekat dan anggaran hanya untuk KHG kategori 1. Luas menurut kelompok kawasan di kolom paling kanan."
    S = L.groupby(["khg_code", "status"])[list(lab)].sum().unstack().reindex(columns=ST, level=1).fillna(0)
    S.columns = [f"{lab[x]}: {y}" for x, y in S.columns]
    base = L.drop_duplicates("khg_code").set_index("khg_code")[["khg_nama", "provinsi", "kategori_akhir"]]
    W = base.join(L.groupby("khg_code").luas_ha.sum().rename("Luas KHG (ha)"))
    W["Kawasan hutan (%)"] = S["Luas (ha): Kawasan hutan"] / W["Luas KHG (ha)"] * 100
    W["APL (%)"] = S["Luas (ha): APL"] / W["Luas KHG (ha)"] * 100
    W = W.join(S)
    det = L.pivot_table(index="khg_code", columns="kelompok", values="luas_ha", aggfunc="sum").reindex(columns=KEL).fillna(0)
    det.columns = [f"Luas (ha): {c}" for c in det.columns]
    W = W.join(det[[c for c in det.columns if c not in W.columns]]).reset_index()
    W = W.rename(columns={"khg_code": "Kode KHG", "khg_nama": "Nama KHG", "provinsi": "Provinsi", "kategori_akhir": "Kategori hasil"})
    table(ws, 4, W, fmt={c: ("0.0" if "(%)" in c else "#,##0.0" if "Anggaran" in c else "#,##0") for c in W.columns[4:]})
    ws.freeze_panes = "C5"
    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["B"].width = 38
    ws.column_dimensions["C"].width = 20
    ws.column_dimensions["D"].width = 30
    for j in range(5, len(W.columns) + 1):
        ws.column_dimensions[ws.cell(4, j).column_letter].width = 15
    ws.row_dimensions[4].height = 45

    ws = wb.create_sheet("Kawasan hutan - per provinsi")
    ws["A1"] = "Per provinsi (provinsi pertama KHG): luas, sekat, dan anggaran di kawasan hutan, APL, dan lainnya"
    ws["A1"].font = Font(bold=True, size=13)
    L = L.assign(provinsi=L.provinsi.astype(str).str.split(",").str[0].str.strip())      # first province, as the sheet Per provinsi
    P = L.groupby(["provinsi", "status"])[list(lab)].sum().unstack().reindex(columns=ST, level=1).fillna(0)
    P.columns = [f"{lab[x]}: {y}" for x, y in P.columns]
    P = P.reset_index().rename(columns={"provinsi": "Provinsi"})
    P.loc[len(P)] = ["Jumlah", *P.iloc[:, 1:].sum().tolist()]
    table(ws, 3, P, fmt={c: ("#,##0.0" if "Anggaran" in c else "#,##0") for c in P.columns[1:]})
    ws.column_dimensions["A"].width = 26
    for j in range(2, len(P.columns) + 1):
        ws.column_dimensions[ws.cell(3, j).column_letter].width = 15
    ws.row_dimensions[3].height = 45

    ks = wb["Kamus data spasial"]
    ks.cell(1, 1).value = (ks.cell(1, 1).value or "") + "; lapisan kawasan hutan di RE-PEAT_337KHG_spasial_kawasan_hutan.gpkg"
    r = ks.max_row + 1
    for lap, kol, ket in KAMUS:
        for j, v in enumerate((lap, kol, ket), 1):
            c = ks.cell(r, j, v)
            if kol in ("(lapisan)", "(tabel)"):
                c.font = bold
        r += 1
    kk = wb["Kamus kolom"]
    r = kk.max_row + 2
    kk.cell(r, 1, "Lembar 'Kawasan hutan - ...'").font = bold
    for kol, ket in [
        ("Kelompok kawasan", "Kelompok fungsi kawasan menurut peta kawasan hutan 1:250.000 (2023): Hutan Konservasi, Hutan Lindung, Hutan Produksi (HP, HPT), Hutan Produksi Konversi (HPK), APL, Tubuh air, Belum terdefinisi."),
        ("Kawasan hutan / APL / Lainnya", "Kawasan hutan = empat kelompok hutan; APL = Areal Penggunaan Lain (di luar kawasan hutan); Lainnya = tubuh air dan bagian yang belum terdefinisi."),
        ("Luas (ha): ...", "Luas bagian KHG di kelompok itu, dari irisan batas KHG dengan peta kawasan hutan."),
        ("Kawasan hutan (%), APL (%)", "Bagian luas KHG di kawasan hutan dan di APL."),
        ("Sekat terhitung / perkiraan: ...", "Jumlah titik sekat yang berada di kelompok itu (KHG kategori 1)."),
        ("Anggaran (Rp miliar): ...", "Anggaran KHG yang jatuh di kelompok itu: biaya sekat menurut letak sekat; penimbunan, revegetasi, dan sumur bor diperkirakan menurut panjang kanal atau luas sub-KHG yang mendapat intervensi itu.")]:
        r += 1
        kk.cell(r, 1, kol)
        kk.cell(r, 2, ket).alignment = wrap
    f = out / "Rekap_337_KHG_RE-PEAT_kawasan_hutan.xlsx"
    wb.save(f)
    print("wrote", f, flush=True)


if __name__ == "__main__":
    main()
