"""Excel workbook of the 337-KHG end-to-end recap (Bahasa Indonesia). Input: recap337_final.pkl.

Two versions:
  internal (default)  _exports/recap337/Rekap_End_to_End_337_KHG_20261127.xlsx: everything, including the team's working
                      fields (executor, team status and notes, data source of each result, Drive links, figures before the
                      28 Nov correction) for the team's own checks.
  --publik            _exports/bpgm_337/Rekap_337_KHG_RE-PEAT.xlsx: for partners. Without the team's working fields, with
                      plain category names and an explanation column instead of the team's to-do list.
"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _paths import WS, RCLONE, VERSION_TEXT  # noqa: E402,F401
import csv, os, sys
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

PUBLIC = "--publik" in sys.argv
W = WS
R = W + "_data/run337_drive/"
OUT = W + ("_exports/bpgm_337/Rekap_337_KHG_RE-PEAT.xlsx" if PUBLIC else "_exports/recap337/Rekap_End_to_End_337_KHG_20261127.xlsx")
os.makedirs(os.path.dirname(OUT), exist_ok=True)
d = pd.read_pickle(R + "recap337_final.pkl").sort_values(["kat_id", "Provinsi", "Nama KHG"])
if os.path.exists(R + "recap337_details.csv"):     # recap337_details.py: water balance, quantities, sub-KHG and block counts
    d = d.merge(pd.read_csv(R + "recap337_details.csv", dtype={"code": str}), on="code", how="left")

# Drive link of the zip each row's figures come from (internal version only)
_inv = {os.path.basename(r["path"].replace("\\", "/")): r["file_id"] for r in csv.DictReader(open(R + "inventory.csv", encoding="utf-8"))}
_plan = pd.read_csv(R + "upload_plan.csv", dtype=str).fillna("").set_index("code") if os.path.exists(R + "upload_plan.csv") else None
_done = set(pd.read_csv(R + "upload_done.csv", dtype=str).code) if os.path.exists(R + "upload_done.csv") else set()
_ids = pd.read_csv(R + "upload_done.csv", dtype=str).set_index("code").drive_file_id.to_dict() if _done else {}


_rerun_zip = (pd.read_csv(R + "rerun_outside/rerun_sources.csv", dtype=str).set_index("code").zip_name.to_dict()
              if os.path.exists(R + "rerun_outside/rerun_sources.csv") else {})


_rr = set(pd.read_csv(R + "rerun_outside/rerun_sources.csv", dtype=str).code) | {"91.16.10", "91.04.04", "91.01.13"} \
    if os.path.exists(R + "rerun_outside/rerun_sources.csv") else set()
_r6 = (pd.read_pickle(R + "_before_rerun_20261207/recap337_final.pkl").set_index("code")
       if os.path.exists(R + "_before_rerun_20261207/recap337_final.pkl") else pd.DataFrame(columns=["sekat_terhitung"]))
_rr = sorted(_rr & set(_r6.index)) if len(_r6) else []


def drive_link(x):
    if x.src == "drive":
        fid = _inv.get(os.path.basename(str(x.src_path).replace("\\", "/")), "")
        return (f"https://drive.google.com/file/d/{fid}/view", os.path.basename(str(x.src_path).replace("\\", "/"))) if fid else (None, None)
    if x.src == "rerun":   # the rerun replaces the same Drive file in place (upload_run.py new_version)
        z = _rerun_zip.get(x.code, "")
        fid = _inv.get(z, "")
        return (f"https://drive.google.com/file/d/{fid}/view", z) if fid else (None, None)
    if x.src in ("local", "reprice"):
        if x.code in _done:
            return f"https://drive.google.com/file/d/{_ids[x.code]}/view", _plan.loc[x.code, "zip_name"]
        return None, "belum diunggah"
    return None, None


d[["drive_url", "drive_file"]] = d.apply(lambda x: pd.Series(drive_link(x)), axis=1)

if PUBLIC:   # plain category names and reasons
    d["kategori"] = d.kat_id.map({"1": "Selesai: desain sekat dan anggaran", "2": "Selesai: tidak ada sekat yang perlu dibangun",
                                  "3": "Tidak dapat didesain: tidak ada kanal primer/sekunder", "5": "Kendala data"}).fillna(d.kategori)
    d["alasan"] = d.alasan.replace({"pump tidak menemukan lokasi sekat": "model desain sekat tidak menemukan lokasi yang perlu disekat"})

KAT_COLOR = {"1": "D9EAD3", "2": "E2EFDA", "3": "FFF2CC", "4": "F4CCCC", "5": "FCE5CD", "6": "EDEDED", "7": "DDEBF7", "8": "F4CCCC"}
ACTION = {   # internal: the team's to-do per category
    "3": "Tidak perlu dijalankan ulang selama peta kanal tidak berubah. Laporkan hasil tahap prioritas/neraca; usulan intervensi non-sekat (revegetasi, pencegahan kebakaran). Periksa apakah peta kanal memang lengkap.",
    "4": "Jalankan ulang tahap yang gagal (lihat alasan). Untuk galat pump, perbaiki program atau pilih sub-KHG yang berisi kanal primer/sekunder.",
    "5": "Cari DEM pengganti (LiDAR atau DEMNAS) lalu jalankan; untuk KHG sangat kecil, laporkan tanpa desain.",
    "6": "Tidak dijalankan sesuai keputusan tim; konfirmasi alasannya.",
    "7": "Jalankan rangkaian lengkap.",
    "8": "Minta pelaksana mengunggah folder hasilnya ke Drive, atau jalankan ulang.",
}
EXPLAIN = {  # public: what the category means
    "1": "Lokasi sekat, intervensi per sub-KHG, dan anggaran tersedia.",
    "2": "Seluruh tahap analisis selesai; desain rinci tidak menemukan ruas kanal yang perlu disekat. Sekat perkiraan (aturan IPG) di "
         "sub-KHG lain tercantum di lapisan spasial untuk informasi, tetapi tidak dihitung dalam jumlah sekat dan anggaran.",
    "3": "Peta kanal tidak memuat kanal primer atau sekunder di KHG ini, sehingga tidak ada sekat yang dirancang. Intervensi tanpa sekat "
         "(revegetasi, pencegahan kebakaran) tetap relevan; perlu dicek apakah peta kanal sudah lengkap.",
    "5": "KHG sangat kecil (439 ha); dilaporkan tanpa desain.",
}
NOTE = EXPLAIN if PUBLIC else ACTION
thin = Side(style="thin", color="BFBFBF")
B = Border(left=thin, right=thin, top=thin, bottom=thin)
H = PatternFill("solid", fgColor="00594F" if PUBLIC else "1F3A5F")


def header(ws, row, cols):
    for j, c in enumerate(cols, 1):
        x = ws.cell(row=row, column=j, value=c)
        x.font = Font(bold=True, color="FFFFFF")
        x.fill = H
        x.alignment = Alignment(wrap_text=True, vertical="center")
        x.border = B


def cell(ws, r, j, v, fmt=None, fill=None, bold=False, wrap=True):
    c = ws.cell(row=r, column=j, value=v)
    c.border = B
    c.alignment = Alignment(wrap_text=wrap, vertical="top")
    if fmt:
        c.number_format = fmt
    if fill:
        c.fill = PatternFill("solid", fgColor=fill)
    if bold:
        c.font = Font(bold=True)
    return c


idn = lambda v: f"{round(float(v)):,}".replace(",", ".")
k1 = d[d.kat_id == "1"]
wb = Workbook()
# ------------------------------------------------------------------ Ringkasan
ws = wb.active
ws.title = "Ringkasan"
ws["A1"] = "Rekap hasil analisis RE-PEAT: 337 KHG prioritas KLH" if PUBLIC else "Rekap End-to-End RE-PEAT: 337 KHG prioritas KLH"
ws["A1"].font = Font(bold=True, size=14)
ws["A2"] = (f"Per {VERSION_TEXT}. Angka dihitung dari keluaran rangkaian analisis RE-PEAT untuk setiap KHG. "
            "Disusun oleh Tim GIS RE-PEAT, Departemen Teknik Geodesi UGM, untuk KLH/BPLH dengan dukungan Bank Dunia."
            if PUBLIC else f"Per {VERSION_TEXT}. Dihitung dari hasil run di Drive tim (313 berkas zip) dan folder lokal, bukan dari isian status.")
ws["A2"].font = Font(italic=True)
r = 4
header(ws, r, ["Kategori hasil", "Jumlah KHG", "Luas KHG (ha)", "Keterangan" if PUBLIC else "Tindak lanjut"])
g = d.groupby(["kat_id", "kategori"]).agg(n=("code", "size"), ha=("Luas (ha)", "sum")).reset_index()
for _, x in g.iterrows():
    r += 1
    for j, v in enumerate([x.kategori, int(x.n), round(float(x.ha)), NOTE.get(x.kat_id, "")], 1):
        cell(ws, r, j, v, "#,##0" if j == 3 else None, KAT_COLOR[x.kat_id])
r += 1
for j, v in enumerate(["Jumlah", int(g.n.sum()), round(float(g.ha.sum()))], 1):
    cell(ws, r, j, v, "#,##0" if j == 3 else None, bold=True)

if not PUBLIC:
    r += 2
    ws.cell(row=r, column=1, value="Anggaran KHG kategori 1 menurut versi harga").font = Font(bold=True)
    r += 1
    header(ws, r, ["Versi harga", "Jumlah KHG", "Sekat terhitung (desain)", "Sekat perkiraan (rumus IPG)", "Anggaran (Rp miliar)", "Rentang (Rp miliar)"])
    p = k1.groupby("versi_harga").agg(n=("code", "size"), s=("sekat_designed", "sum"), i=("sekat_ipg_estimate", "sum"),
                                      b=("anggaran_miliar", "sum"), lo=("anggaran_low_miliar", "sum"), hi=("anggaran_high_miliar", "sum")).reset_index()
    for _, x in p.iterrows():
        r += 1
        for j, v in enumerate([x.versi_harga, int(x.n), round(x.s), round(x.i), round(x.b, 1), f"{x.lo:,.0f} - {x.hi:,.0f}"], 1):
            cell(ws, r, j, v, "#,##0" if j in (3, 4) else ("#,##0.0" if j == 5 else None))

r += 2
ws.cell(row=r, column=1, value="Anggaran KHG dengan desain sekat, menurut komponen").font = Font(bold=True)
r += 1
header(ws, r, ["Komponen", "Jumlah", "Satuan", "Dasar perhitungan", "Biaya (Rp miliar)", "Porsi"])
tot_b = float(k1.anggaran_miliar.sum())
comp = [
    ("Sekat terhitung (desain)", k1.sekat_terhitung.sum(), "unit",
     "Lokasi sekat dihitung oleh model desain sekat (profil muka tanah dan kenaikan muka air kanal) di sub-KHG yang dianalisis rinci.",
     "biaya_sekat_terhitung_miliar"),
    ("Sekat perkiraan (aturan IPG per kanal)", k1.sekat_perkiraan.sum(), "unit",
     "Untuk sub-KHG yang tidak didesain rinci: satu sekat setiap muka tanah di sepanjang kanal berubah 0,4 m, paling jauh tiap 2 km pada kanal "
     "datar, ditambah satu sekat di titik terendah (outlet) tiap jaringan kanal; sekat yang sudah ada diperhitungkan. Lokasi indikatif.",
     "biaya_sekat_perkiraan_miliar"),
    ("Penimbunan kanal", k1.penimbunan_segmen.sum() if "penimbunan_segmen" in k1 else None, "segmen 50 m", "Satu timbunan 50 m tiap 500 m kanal di sub-KHG yang sebagian besar berfungsi lindung gambut.", "biaya_penimbunan_miliar"),
    ("Revegetasi", k1.revegetasi_ha.sum() if "revegetasi_ha" in k1 else None, "ha", "Luas area yang pernah terbakar di sub-KHG 'revegetasi dan siaga api'.", "biaya_revegetasi_miliar"),
    ("Sumur bor", k1.sumur_bor_unit.sum() if "sumur_bor_unit" in k1 else None, "unit", "Satu sumur tiap 12,6 ha area pernah terbakar.", "biaya_sumur_bor_miliar"),
    ("Pompa", k1.pompa_unit.sum() if "pompa_unit" in k1 else None, "unit", "Pompa dan bahan bakar untuk sub-KHG yang memerlukan suplai air.", "biaya_pompa_miliar"),
]
for name, qty, unit, basis, col in comp:
    r += 1
    cost = float(k1[col].sum()) if col in k1 else 0.0
    for j, v in enumerate([name, None if qty is None else round(float(qty)), unit, basis, round(cost, 1), cost / tot_b if tot_b else None], 1):
        cell(ws, r, j, v, {2: "#,##0", 5: "#,##0.0", 6: "0%"}.get(j))
    ws.row_dimensions[r].height = 48 if len(basis) > 90 else 30
r += 1
for j, v in enumerate(["Jumlah (nilai tengah)", None, None, f"Rentang Rp {idn(k1.anggaran_low_miliar.sum())} - {idn(k1.anggaran_high_miliar.sum())} miliar",
                       round(tot_b, 1), 1.0], 1):
    cell(ws, r, j, v, {5: "#,##0.0", 6: "0%"}.get(j), bold=True)

r += 2
ws.cell(row=r, column=1, value="Hasil menurut tipe prioritas nasional (A-E) dan 82 KHG BPGMN").font = Font(bold=True)
r += 1
header(ws, r, ["Kelompok", "Jumlah KHG", "KHG dengan desain dan anggaran", "Sekat terhitung + perkiraan", "Anggaran (Rp miliar)"]
       + ([] if PUBLIC else ["Sekat rencana BPGMN"]))
grp = [(f"Tipe {t}: {d[d.tipe_nasional == t].tipe_nasional_nama.iloc[0]}", d[d.tipe_nasional == t]) for t in sorted(d.tipe_nasional.dropna().unique())]
grp += [("Termasuk 82 KHG BPGMN (81 cocok; Maluka-Martapura tidak ada di peta batas KHG)", d[d.bpgmn_82 == "ya"])]
for name, gg in grp:
    r += 1
    k1g = gg[gg.kat_id == "1"]
    vals = [name, len(gg), len(k1g), round(float(k1g.sekat_terhitung.sum() + k1g.sekat_perkiraan.sum())), round(float(k1g.anggaran_miliar.sum()), 1)]
    if not PUBLIC:
        vals.append(round(float(gg.bpgmn_sekat.sum())) if gg.bpgmn_sekat.notna().any() else None)
    for j, v in enumerate(vals, 1):
        cell(ws, r, j, v, {4: "#,##0", 6: "#,##0", 5: "#,##0.0"}.get(j))

r += 2
ws.cell(row=r, column=1, value="Catatan").font = Font(bold=True)
n12, n3 = int(d.kat_id.isin(["1", "2"]).sum()), int((d.kat_id == "3").sum())
notes = [
    f"{n12} dari 337 KHG selesai sampai tahap desain sekat; {n3} KHG tidak dapat didesain karena tidak memiliki kanal primer/sekunder pada peta kanal. "
    f"Dengan demikian {n12 + n3} KHG sudah memiliki hasil akhir.",
    "Dua jenis sekat dilaporkan terpisah. Sekat terhitung ditempatkan oleh model desain sekat dari profil muka tanah kanal, dipilih menurut kenaikan muka air kanal yang dihasilkan. "
    "Sekat perkiraan dihitung dengan aturan kebutuhan sekat KLH (IPG) yang diterapkan per kanal pada sub-KHG yang tidak didesain rinci; "
    "lokasinya indikatif dan perlu ditetapkan lewat desain atau survei lapangan.",
    f"Harga satuan sekat, penimbunan kanal, dan sumur bor mengikuti Perdirjen PPKL P.16/2022; revegetasi dari kajian biaya BRG dan literatur. "
    f"Anggaran belum mencakup pemeliharaan, pendampingan masyarakat, pemantauan, mobilisasi, dan penyesuaian harga sejak 2022, sehingga merupakan batas bawah.",
    f"Defisit air dari stasiun pemantauan muka air tanah (SiTMAT) tersedia untuk {int(d.defisit_2026_mm.notna().sum()) if 'defisit_2026_mm' in d else int(d.deficit.sum())} KHG; KHG lain tidak memiliki cukup data stasiun. "
    "Ini tidak menghalangi desain sekat.",
    "Lokasi semua sekat ada di RE-PEAT_337KHG_spasial.gpkg (lapisan sekat_terhitung dan sekat_perkiraan) dan Sekat_337_KHG.csv (koordinat lon/lat). "
    "Jumlah titik sama dengan jumlah di anggaran, kecuali "
    f"{idn(d[d.kat_id == '2'].sekat_perkiraan.sum())} sekat perkiraan di {int((d.kat_id == '2').sum())} KHG yang selesai tanpa sekat: desain rinci di KHG "
    "tersebut tidak menemukan ruas yang perlu disekat, sehingga sekat perkiraannya hanya untuk informasi dan tidak dianggarkan.",
] + ([f"Model desain sekat juga memeriksa kanal di zona tepi 600 m di luar batas KHG. {idn(d.sekat_terhitung_di_luar_khg.sum())} usulan sekat "
      f"yang jatuh di luar batas KHG-nya disisihkan sebelum pemilihan sekat dan tidak dihitung dalam jumlah sekat dan anggaran; "
      f"lokasinya ada di lapisan sekat_di_luar_khg."]
     if "sekat_terhitung_di_luar_khg" in d and d.sekat_terhitung_di_luar_khg.sum() > 0 else [])
if not PUBLIC:
    notes += [
        f"Koreksi 28 November 2026: sekat perkiraan dihitung ulang (kemiringan per kanal dari DEM dihaluskan 1 km, kaskade kontur 0,4 m). "
        f"Sekat perkiraan berubah dari {idn(k1.sekat_perkiraan_awal.sum())} menjadi {idn(k1.sekat_perkiraan.sum())} unit dan anggaran dari "
        f"Rp {idn(k1.anggaran_awal_miliar.sum())} miliar menjadi Rp {idn(k1.anggaran_miliar.sum())} miliar.",
        "Koreksi 6 Desember 2026: 166 sekat terhitung di luar batas KHG-nya dikeluarkan (58 KHG; Rp 15,5 miliar). 101 di antaranya berada di KHG "
        "tetangga yang sudah punya desain sendiri, sehingga tidak dipindahkan agar kanal yang sama tidak dihitung dua kali.",
    ] + ([
        f"Koreksi 7 Desember 2026: desain sekat {len(_rr)} KHG tersebut dihitung ulang dengan model desain sekat yang menyisihkan usulan di luar "
        f"batas KHG sebelum pemilihan. Sekat terhitung di KHG tersebut menjadi {idn(d[d.code.isin(_rr)].sekat_terhitung.sum())} "
        f"(6 Desember: {idn(_r6.loc[_r6.index.intersection(_rr), 'sekat_terhitung'].sum())}), karena pemilihan 90% kenaikan muka air kini "
        "dilakukan hanya di antara usulan di dalam KHG.",
    ] if len(_rr) else []) + [
        f"{int((d.status_cocok != '').sum())} KHG berbeda antara status rekap tim dan bukti hasil run (kolom 'Selisih status' di lembar Rincian).",
    ]
for t in notes:
    r += 1
    ws.cell(row=r, column=1, value="• " + t).alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
    ws.row_dimensions[r].height = 45
for col, w in zip("ABCDEF", (62, 12, 18, 70, 18, 22)):
    ws.column_dimensions[col].width = w

# ------------------------------------------------------------------ Rincian
ws = wb.create_sheet("Rincian 337 KHG")
cols = [("No", None), ("Kode KHG", "code"), ("Nama KHG", "Nama KHG"), ("Provinsi", "Provinsi"), ("Luas (ha)", "Luas (ha)"),
        ("Pelaksana", "Pelaksana"), ("Status rekap tim", "Status"), ("Kategori hasil", "kategori"), ("Alasan / kendala", "alasan"),
        ("Tipe nasional (A-E)", "tipe_nasional"), ("Nama tipe", "tipe_nasional_nama"), ("Intervensi nasional", "intervensi_nasional"),
        ("Peringkat urgensi (dari 337)", "peringkat_urgensi_337"), ("Termasuk 82 KHG BPGMN", "bpgmn_82"),
        ("Tahapan yang ada", "tahapan"), ("DEM desain", "pump_dem"), ("Kanal primer (km)", "canal_primer_km"),
        ("Kanal sekunder (km)", "canal_sekunder_km"), ("Kanal tersier (km)", "canal_tersier_km"), ("Sumber data kanal", "canal_src"),
        ("Jumlah sub-KHG", "sub_khg"), ("Sub-KHG didesain rinci", "sub_khg_rinci"),
        ("Sub-KHG: sekat", "sub_sekat"), ("Sub-KHG: sekat dan pasokan air", "sub_sekat_air"), ("Sub-KHG: sekat dan sumur bor", "sub_sekat_sumur"),
        ("Sub-KHG: penimbunan kanal (fungsi lindung)", "sub_timbun"), ("Sub-KHG: revegetasi dan siaga api", "sub_revegetasi"),
        ("Sub-KHG: pemeliharaan dan pemantauan", "sub_pantau"),
        ("Sekat yang sudah ada", "sekat_eksisting"),
        ("Sekat terhitung (desain)", "sekat_terhitung"), ("Sekat terhitung: beton (kanal primer)", "sekat_terhitung_beton"),
        ("Usulan sekat di luar batas KHG (tidak dihitung)", "sekat_terhitung_di_luar_khg"),
        ("Sekat perkiraan (aturan IPG)", "sekat_perkiraan"),
        ("Sekat perkiraan sebelum koreksi", "sekat_perkiraan_awal"),
        ("Penimbunan kanal (segmen 50 m)", "penimbunan_segmen"), ("Revegetasi (ha)", "revegetasi_ha"), ("Sumur bor (unit)", "sumur_bor_unit"),
        ("Pompa (unit)", "pompa_unit"),
        ("Biaya sekat terhitung (Rp miliar)", "biaya_sekat_terhitung_miliar"), ("Biaya sekat perkiraan (Rp miliar)", "biaya_sekat_perkiraan_miliar"),
        ("Biaya penimbunan kanal (Rp miliar)", "biaya_penimbunan_miliar"), ("Biaya revegetasi (Rp miliar)", "biaya_revegetasi_miliar"),
        ("Biaya sumur bor (Rp miliar)", "biaya_sumur_bor_miliar"), ("Biaya pompa (Rp miliar)", "biaya_pompa_miliar"),
        ("Anggaran (Rp miliar)", "anggaran_miliar"), ("Anggaran rendah (Rp miliar)", "anggaran_low_miliar"), ("Anggaran tinggi (Rp miliar)", "anggaran_high_miliar"),
        ("Anggaran sebelum koreksi (Rp miliar)", "anggaran_awal_miliar"),
        ("Neraca iklim: sumber evapotranspirasi", "et_sumber"), ("Neraca iklim: rata-rata (mm/bulan)", "neraca_mm_bulan"),
        ("Neraca iklim: bulan defisit per tahun", "bulan_defisit_per_tahun"), ("Neraca iklim: bulan kering", "bulan_kering"),
        ("Defisit pasokan air kemarau 2026 (mm)", "defisit_2026_mm"), ("Defisit pasokan air kemarau 2026 (juta m³)", "defisit_2026_juta_m3"),
        ("Stasiun SiTMAT dipakai", "stasiun_sitmat"),
        ("BPGMN: target (ha)", "bpgmn_target_ha"), ("BPGMN: sekat", "bpgmn_sekat"), ("BPGMN: timbun", "bpgmn_timbun"),
        ("Skor urgensi", "skor_urgency"), ("Skor nilai penting", "skor_stake"), ("Skor kompleksitas", "skor_complexity"),
        ("Skor kelayakan", "skor_feasibility"), ("Skor masyarakat terdampak", "skor_people"), ("Kelayakan rendah", "kelayakan_rendah"),
        ("Paparan masyarakat tinggi", "paparan_tinggi"), ("Stabilitas tipe", "stabilitas_tipe"),
        ("Versi harga", "versi_harga"), ("Sumber hasil", "sumber"), ("Berkas hasil di Drive", "drive_file"),
        ("Selisih status", "status_cocok"), ("Keterangan tim", "Keterangan")]
INTERNAL_ONLY = {"Pelaksana", "Status", "tahapan", "canal_src", "sekat_perkiraan_awal", "anggaran_awal_miliar", "versi_harga", "sumber",
                 "drive_file", "status_cocok", "Keterangan",
                 "bpgmn_target_ha", "bpgmn_sekat", "bpgmn_timbun"}   # BPGMN's own plan: not compared in the partner version yet
if PUBLIC:
    cols = [(n, k) for n, k in cols if k not in INTERNAL_ONLY]
header(ws, 1, [c for c, _ in cols])
for i, (_, x) in enumerate(d.iterrows(), 1):
    for j, (name, k) in enumerate(cols, 1):
        v = i if k is None else x.get(k)
        if isinstance(v, float) and pd.isna(v):
            v = None
        if isinstance(v, float) and k and ("km" in k or "miliar" in k):
            v = round(v, 1)
        if isinstance(v, float) and k in ("sekat_perkiraan", "sekat_perkiraan_awal", "peringkat_urgensi_337", "bpgmn_target_ha", "bpgmn_sekat",
                                          "bpgmn_timbun", "sub_khg", "sub_khg_rinci", "sub_sekat", "sub_sekat_air", "sub_sekat_sumur",
                                          "sub_timbun", "sub_revegetasi", "sub_pantau", "sekat_eksisting", "sekat_terhitung_beton",
                                          "penimbunan_segmen", "sumur_bor_unit", "pompa_unit", "stasiun_sitmat", "revegetasi_ha",
                                          "defisit_2026_mm", "neraca_mm_bulan"):
            v = round(v)
        if isinstance(v, float) and k in ("bulan_defisit_per_tahun", "defisit_2026_juta_m3"):
            v = round(v, 1)
        if isinstance(v, float) and k and (k.startswith("skor_") or k == "stabilitas_tipe"):
            v = round(v, 3)
        c = ws.cell(row=i + 1, column=j, value=v)
        c.border = B
        if k == "kategori":
            c.fill = PatternFill("solid", fgColor=KAT_COLOR[x.kat_id])
        if k == "Luas (ha)":
            c.number_format = "#,##0"
        if k and "miliar" in k:
            c.number_format = "#,##0.0"
        if k == "drive_file" and isinstance(x.drive_url, str):
            c.hyperlink = x.drive_url
            c.font = Font(color="0563C1", underline="single")
WIDE = {"Nama KHG": 38, "Provinsi": 20, "Kategori hasil": 40, "Alasan / kendala": 45, "Tahapan yang ada": 40, "Berkas hasil di Drive": 40,
        "Keterangan tim": 50, "Selisih status": 30, "Versi harga": 28, "Sumber hasil": 22, "Intervensi nasional": 22, "Nama tipe": 22}
for j, (name, _) in enumerate(cols, 1):
    ws.column_dimensions[get_column_letter(j)].width = WIDE.get(name, 5 if name == "No" else 12)
ws.row_dimensions[1].height = 45
ws.freeze_panes = "D2"
ws.auto_filter.ref = ws.dimensions

# ------------------------------------------------------------------ KHG without a block design
ws = wb.create_sheet("KHG tanpa desain sekat" if PUBLIC else "Kendala dan tindak lanjut")
kk = d[~d.kat_id.isin(["1", "2"])]
hdr = ["Kode KHG", "Nama KHG", "Provinsi", "Luas (ha)"] + ([] if PUBLIC else ["Pelaksana"]) + \
      ["Kategori", "Alasan", "Kanal primer+sekunder (km)", "Kanal tersier (km)", "Keterangan" if PUBLIC else "Tindak lanjut"]
header(ws, 1, hdr)
for i, (_, x) in enumerate(kk.iterrows(), 2):
    vals = [x.code, x["Nama KHG"], x.Provinsi, x["Luas (ha)"]] + ([] if PUBLIC else [x.Pelaksana]) + \
           [x.kategori, x.alasan, round(x.ps_km, 1), None if pd.isna(x.canal_tersier_km) else round(x.canal_tersier_km, 1), NOTE.get(x.kat_id, "")]
    for j, v in enumerate(vals, 1):
        cell(ws, i, j, v, "#,##0" if j == 4 else None, KAT_COLOR[x.kat_id] if hdr[j - 1] == "Kategori" else None)
for j, w in enumerate([15, 34, 18, 11] + ([] if PUBLIC else [14]) + [34, 40, 12, 10, 60], 1):
    ws.column_dimensions[get_column_letter(j)].width = w
ws.freeze_panes = "C2"
ws.auto_filter.ref = ws.dimensions

# ------------------------------------------------------------------ Per provinsi
ws = wb.create_sheet("Per provinsi")
d["prov1"] = d.Provinsi.astype(str).str.split(",").str[0].str.strip()
pv = d.pivot_table(index="prov1", columns="kat_id", values="code", aggfunc="size", fill_value=0)
names = d.drop_duplicates("kat_id").set_index("kat_id").kategori.to_dict()
ag = k1.assign(prov1=k1.Provinsi.astype(str).str.split(",").str[0].str.strip()).groupby("prov1").agg(
    s=("sekat_terhitung", "sum"), e=("sekat_perkiraan", "sum"), b=("anggaran_miliar", "sum"))
cs = sorted(pv.columns)
header(ws, 1, ["Provinsi (pertama)"] + [names[c] for c in cs] + ["Jumlah KHG", "Sekat terhitung", "Sekat perkiraan", "Anggaran (Rp miliar)"])
for i, (prov, row) in enumerate(pv.iterrows(), 2):
    vals = [prov] + [int(row[c]) for c in cs] + [int(row.sum())] + [round(ag.s.get(prov, 0)), round(ag.e.get(prov, 0)), round(ag.b.get(prov, 0), 1)]
    for j, v in enumerate(vals, 1):
        cell(ws, i, j, v, "#,##0.0" if j == len(vals) else None, wrap=False)
ws.column_dimensions["A"].width = 26
for j in range(2, len(cs) + 6):
    ws.column_dimensions[get_column_letter(j)].width = 16
ws.row_dimensions[1].height = 75

# ------------------------------------------------------------------ what each column of "Rincian 337 KHG" means
KOLOM = {
    "No": "Nomor urut.", "code": "Kode KHG menurut peta KHG nasional (SK.129/2017).", "Nama KHG": "Nama KHG.",
    "Provinsi": "Provinsi tempat KHG berada (bisa lebih dari satu).", "Luas (ha)": "Luas KHG (ha).",
    "Pelaksana": "Anggota tim yang menjalankan analisis (internal).", "Status": "Status pada rekap tim (internal).",
    "kategori": "Kategori hasil analisis: desain sekat dan anggaran; selesai tanpa sekat; tanpa kanal primer/sekunder; kendala data.",
    "alasan": "Alasan bila KHG tidak memiliki desain sekat.",
    "tipe_nasional": "Tipe prioritas nasional: A aksi cepat, B koordinasi multipihak, C urgensi sedang, D lindungi dan pantau, E pantau.",
    "tipe_nasional_nama": "Nama tipe prioritas nasional.", "intervensi_nasional": "Intervensi utama menurut prioritas nasional.",
    "peringkat_urgensi_337": "Peringkat skor urgensi di antara 337 KHG (1 = paling mendesak).",
    "bpgmn_82": "Apakah KHG termasuk daftar 82 KHG BPGMN (81 dapat dicocokkan dengan peta batas KHG).",
    "tahapan": "Tahap analisis yang ada di hasil (internal).", "pump_dem": "Model elevasi yang dipakai untuk desain: DeltaDTM, DEMNAS, atau LiDAR.",
    "canal_primer_km": "Panjang kanal primer di dalam KHG (km), dari peta kanal KLH/BRGM.",
    "canal_sekunder_km": "Panjang kanal sekunder di dalam KHG (km).", "canal_tersier_km": "Panjang kanal tersier di dalam KHG (km); tidak disekat.",
    "canal_src": "Sumber data kanal (internal).",
    "sub_khg": "Jumlah sub-KHG: bagian KHG yang airnya mengalir ke ruas kanal atau sungai yang sama.",
    "sub_khg_rinci": "Jumlah sub-KHG prioritas tertinggi yang didesain rinci (lokasi sekat terhitung).",
    "sub_sekat": "Jumlah sub-KHG dengan intervensi utama sekat.",
    "sub_sekat_air": "Jumlah sub-KHG dengan sekat dan pasokan air (pintu air atau pompa): sekat menahan kurang dari separuh defisit dan ada air permanen dalam 5 km.",
    "sub_sekat_sumur": "Jumlah sub-KHG dengan sekat dan sumur bor: seperti di atas, tanpa air di dekatnya dan lahan kering atau pernah terbakar.",
    "sub_timbun": "Jumlah sub-KHG dengan penimbunan kanal: sedikitnya 50% berfungsi lindung gambut.",
    "sub_revegetasi": "Jumlah sub-KHG dengan revegetasi dan kesiapsiagaan api: kering atau ≥25% pernah terbakar, dan kurang dari 40% lahan terjangkau kanal.",
    "sub_pantau": "Jumlah sub-KHG dengan pemeliharaan dan pemantauan saja.",
    "sekat_eksisting": "Jumlah sekat kanal yang sudah ada di KHG (data infrastruktur pembasahan BRGM).",
    "sekat_terhitung": "Sekat terhitung: lokasi dihitung model desain dari profil muka tanah kanal, dipilih sampai 90% kenaikan muka air kanal.",
    "sekat_terhitung_beton": "Bagian sekat terhitung yang berada di kanal primer dan dihargai sebagai sekat beton; sisanya sekat kayu.",
    "sekat_terhitung_di_luar_khg": "Usulan sekat model desain yang jatuh di luar batas KHG-nya (kanal di zona tepi 600 m); disisihkan sebelum pemilihan sekat, tidak dihitung dalam jumlah sekat dan anggaran.",
    "sekat_perkiraan": "Sekat perkiraan: aturan kebutuhan sekat KLH (IPG) per kanal di sub-KHG yang tidak didesain rinci; lokasi indikatif. "
                       "Pada KHG 'selesai tanpa sekat' hanya untuk informasi, tidak dianggarkan.",
    "sekat_perkiraan_awal": "Sekat perkiraan sebelum koreksi kemiringan kanal 28 November 2026 (internal).",
    "penimbunan_segmen": "Jumlah segmen penimbunan kanal 50 m: satu segmen setiap 500 m kanal di sub-KHG berfungsi lindung.",
    "revegetasi_ha": "Luas revegetasi (ha): area pernah terbakar di sub-KHG revegetasi dan siaga api.",
    "sumur_bor_unit": "Jumlah sumur bor: satu sumur per 12,6 ha area pernah terbakar.",
    "pompa_unit": "Jumlah pompa diesel yang dianggarkan.",
    "biaya_sekat_terhitung_miliar": "Biaya sekat terhitung, nilai tengah (Rp miliar).", "biaya_sekat_perkiraan_miliar": "Biaya sekat perkiraan (Rp miliar).",
    "biaya_penimbunan_miliar": "Biaya penimbunan kanal (Rp miliar).", "biaya_revegetasi_miliar": "Biaya revegetasi (Rp miliar).",
    "biaya_sumur_bor_miliar": "Biaya sumur bor (Rp miliar).", "biaya_pompa_miliar": "Biaya pompa dan bahan bakar (Rp miliar).",
    "anggaran_miliar": "Anggaran total, nilai tengah antara harga swakelola dan kontraktual (Rp miliar). Belum termasuk pemeliharaan, "
                       "pendampingan, pemantauan, dan mobilisasi.",
    "anggaran_low_miliar": "Anggaran dengan harga swakelola (Rp miliar).", "anggaran_high_miliar": "Anggaran dengan harga kontraktual (Rp miliar).",
    "anggaran_awal_miliar": "Anggaran sebelum koreksi 28 November 2026 (internal).",
    "et_sumber": "Produk evapotranspirasi pada neraca air: MOD16 (NASA) atau, bila hanya itu yang tersedia, WaPOR v3 (FAO).",
    "neraca_mm_bulan": "Neraca iklim rata-rata (mm per bulan, 2018–2025): hujan setelah intersepsi dan limpasan dikurangi evapotranspirasi; rata-rata sub-KHG.",
    "bulan_defisit_per_tahun": "Rata-rata jumlah bulan per tahun dengan neraca negatif.",
    "bulan_kering": "Bulan yang rata-rata neraca KHG-nya negatif.",
    "defisit_2026_mm": "Defisit pasokan air musim kemarau 2026 (mm): air yang harus datang dari luar neraca hujan agar muka air tanah teramati "
                       "tetap terjaga. Hanya untuk KHG dengan stasiun SiTMAT.",
    "defisit_2026_juta_m3": "Defisit pasokan air musim kemarau 2026 dikali luas KHG (juta m³).",
    "stasiun_sitmat": "Jumlah stasiun SiTMAT yang dipakai untuk defisit 2026.",
    "bpgmn_target_ha": "Target luas dalam rencana BPGMN (internal).", "bpgmn_sekat": "Jumlah sekat dalam rencana BPGMN (internal).",
    "bpgmn_timbun": "Jumlah timbunan dalam rencana BPGMN (internal).",
    "skor_urgency": "Skor urgensi prioritas nasional (0–1): kebakaran, kerusakan, kanal.",
    "skor_stake": "Skor nilai penting (0–1): gambut tebal, kubah, fungsi lindung, konservasi.",
    "skor_complexity": "Skor kompleksitas (0–1): perizinan dan jumlah pelaku.",
    "skor_feasibility": "Skor kelayakan (0–1): jarak ke air dan jalan, neraca kering.",
    "skor_people": "Skor masyarakat terdampak (0–1).", "kelayakan_rendah": "Tanda kelayakan rendah.",
    "paparan_tinggi": "Tanda paparan masyarakat tinggi.",
    "stabilitas_tipe": "Bagian dari 500 kombinasi bobot acak yang memberi tipe yang sama (1 = selalu sama).",
    "versi_harga": "Versi harga satuan (internal).", "sumber": "Sumber hasil (internal).", "drive_file": "Berkas hasil lengkap di Drive tim (internal).",
    "status_cocok": "Selisih antara status rekap tim dan hasil (internal).", "Keterangan": "Catatan tim (internal).",
}
ws = wb.create_sheet("Kamus kolom", 2)
ws["A1"] = "Arti setiap kolom di lembar 'Rincian 337 KHG'"
ws["A1"].font = Font(bold=True)
header(ws, 3, ["Kolom", "Keterangan"])
for i, (name, k) in enumerate([c for c in cols if c[1] is not None or c[0] == "No"], 4):
    cell(ws, i, 1, name, bold=True)
    cell(ws, i, 2, KOLOM.get(k if k else "No", ""))
ws.column_dimensions["A"].width = 42
ws.column_dimensions["B"].width = 110
ws.freeze_panes = "A4"
missing = [k for _, k in cols if k and k not in KOLOM]
if missing:
    print("columns without a description:", missing)

# ------------------------------------------------------------------ data dictionary of the spatial layers
kd_path = W + "_exports/bpgm_337/kamus_data.csv"
if os.path.exists(kd_path):
    ws = wb.create_sheet("Kamus data spasial")
    kd = pd.read_csv(kd_path, encoding="utf-8-sig")
    ws["A1"] = "Kamus data lapisan spasial RE-PEAT_337KHG_spasial.gpkg (setiap fitur memuat khg_code dan khg_nama)"
    ws["A1"].font = Font(bold=True)
    header(ws, 3, ["Lapisan", "Kolom", "Keterangan"])
    for i, x in enumerate(kd.itertuples(), 4):
        for j, v in enumerate([x.lapisan, x.kolom, x.keterangan], 1):
            cell(ws, i, j, v, bold=(x.kolom == "(lapisan)"))
    for col, w_ in zip("ABC", (18, 28, 110)):
        ws.column_dimensions[col].width = w_
    ws.freeze_panes = "A4"

wb.save(OUT)
print(OUT)
