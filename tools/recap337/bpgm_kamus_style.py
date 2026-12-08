"""Data dictionary (Bahasa Indonesia) and QGIS layer styles for the BPGMN 337-KHG GeoPackage.

  1. kamus_data: one row per layer and field (what it holds, unit, source). Written to _exports/bpgm_337/kamus_data.csv,
     as an attribute table `kamus_data` inside the GeoPackage, and read by recap337_excel.py into a sheet "Kamus data".
  2. layer_styles: a default QGIS style per layer (the GeoPackage table QGIS reads when a layer is opened), so blocks,
     canals, KHG types and interventions open already coloured. Written as QGIS 3 QML.
Usage: python bpgm_kamus_style.py   (after bpgm_spatial.py)
"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _paths import WS, RCLONE  # noqa: E402,F401
import sqlite3
import pandas as pd
import pyogrio

W = WS + ""
OUT = W + "_exports/bpgm_337/"
GPKG = OUT + "RE-PEAT_337KHG_spasial.gpkg"

KHG = {"khg_code": "Kode KHG (KLH)", "khg_nama": "Nama KHG"}
L = {
    "khg_337": ("Batas 337 KHG prioritas KLH dengan atribut rekap (sama dengan lembar Rincian 337 KHG di Excel)", {
        **KHG, "provinsi": "Provinsi", "luas_ha": "Luas KHG (ha), dari daftar KLH",
        "kategori_akhir": "Kategori hasil akhir (selesai dengan desain dan anggaran; tidak ada kanal primer/sekunder; kendala data)",
        "alasan": "Alasan bila KHG tidak dapat didesain", "tipe_nasional": "Tipe prioritas nasional A-E (prioritas nasional v2, 865 KHG)",
        "nama_tipe": "Nama tipe: A Aksi cepat, B Koordinasi multipihak, C Urgensi sedang, D Lindungi dan pantau, E Pantau",
        "intervensi_nasional": "Intervensi yang diusulkan prioritas nasional: pembasahan, revegetasi, keduanya, atau perlindungan",
        "peringkat_urgensi_337": "Peringkat skor urgensi di antara 337 KHG (1 = paling mendesak)",
        "bpgmn_82": "Termasuk 82 KHG usulan BPGMN (ya/tidak; 81 cocok, Maluka-Martapura tidak ada di peta batas KHG)",
        "dem_desain": "Model elevasi yang dipakai desain sekat (deltadtm, demnas, lidar)",
        "kanal_primer_km": "Panjang kanal primer di dalam KHG (km), peta kanal KLH", "kanal_sekunder_km": "Panjang kanal sekunder (km)",
        "kanal_tersier_km": "Panjang kanal tersier (km)", "sekat_terhitung": "Jumlah sekat terhitung (hasil model desain sekat)",
        "sekat_perkiraan": "Jumlah sekat perkiraan (aturan IPG KLH per kanal)",
        "biaya_sekat_terhitung_miliar": "Biaya sekat terhitung (Rp miliar), harga Perdirjen PPKL P.16/2022",
        "biaya_sekat_perkiraan_miliar": "Biaya sekat perkiraan (Rp miliar)", "biaya_penimbunan_miliar": "Biaya penimbunan kanal (Rp miliar)",
        "biaya_revegetasi_miliar": "Biaya revegetasi (Rp miliar)", "biaya_sumur_bor_miliar": "Biaya sumur bor (Rp miliar)",
        "anggaran_miliar": "Total anggaran nilai tengah (Rp miliar); belum termasuk pemeliharaan, pendampingan, pemantauan",
        "anggaran_rendah_miliar": "Total anggaran batas rendah (Rp miliar)", "anggaran_tinggi_miliar": "Total anggaran batas tinggi (Rp miliar)",
        "sub_khg": "Jumlah sub-KHG", "sub_khg_rinci": "Jumlah sub-KHG prioritas tertinggi yang didesain rinci",
        "sekat_eksisting": "Jumlah sekat kanal yang sudah ada (data BRGM)",
        "sekat_terhitung_beton": "Sekat terhitung di kanal primer, dihargai sebagai sekat beton",
        "sekat_di_luar_khg": "Usulan sekat yang jatuh di luar batas KHG, disisihkan dan tidak dihitung dalam jumlah dan anggaran (lapisan sekat_di_luar_khg)",
        "penimbunan_segmen": "Jumlah segmen penimbunan kanal 50 m (satu tiap 500 m kanal di sub-KHG berfungsi lindung)",
        "revegetasi_ha": "Luas revegetasi (ha)", "sumur_bor_unit": "Jumlah sumur bor", "pompa_unit": "Jumlah pompa yang dianggarkan",
        "et_sumber": "Produk evapotranspirasi pada neraca air (MOD16 atau WaPOR v3)",
        "neraca_mm_bulan": "Neraca iklim rata-rata 2018-2025 (mm per bulan)", "bulan_defisit_per_tahun": "Rata-rata bulan defisit per tahun",
        "bulan_kering": "Bulan dengan neraca rata-rata KHG negatif",
        "defisit_2026_mm": "Defisit pasokan air musim kemarau 2026 (mm), dari stasiun SiTMAT",
        "defisit_2026_juta_m3": "Defisit pasokan air musim kemarau 2026 (juta m3)", "stasiun_sitmat": "Jumlah stasiun SiTMAT yang dipakai"}),
    "sub_khg": ("Sub-KHG (unit analisis di dalam KHG): kelas prioritas, skor, intervensi yang disarankan, dan kebutuhan sekat", {
        **KHG, "unit_id": "Kode sub-KHG", "area_km2": "Luas sub-KHG (km2)",
        "kelas": "Kelas kebutuhan intervensi sub-KHG (tinggi, sedang, rendah)", "peringkat": "Peringkat sub-KHG di dalam KHG (1 = paling prioritas)",
        "skor_urgensi": "Skor urgensi 0-1 (kekeringan, kebakaran, kanal)", "skor_dampak": "Skor dampak/nilai penting 0-1 (kedalaman gambut, fungsi lindung, hutan)",
        "skor_kelayakan": "Skor kelayakan 0-1 (jangkauan kanal, jarak ke sumber air)", "skor_risiko": "Skor gabungan yang menentukan kelas",
        "i_peat_depth": "Kedalaman gambut rata-rata (m)", "i_protected": "Porsi fungsi lindung ekosistem gambut (0-1)", "i_forest": "Porsi tutupan hutan (0-1)",
        "burned_ever_frac": "Porsi area yang pernah terbakar 2015-2026 (0-1)", "u_fire_freq": "Frekuensi kebakaran tahunan rata-rata (porsi area per tahun)",
        "u_canal_density": "Kerapatan kanal (km per km2)", "f_reach": "Porsi lahan yang terjangkau pengaruh kanal (0-1)",
        "n_sekat_ada": "Sekat yang sudah ada (infrastruktur BRGM)", "n_sekat_perlu": "Kebutuhan sekat menurut aturan IPG (sebelum koreksi kemiringan)",
        "sekat_tambahan": "Kebutuhan dikurangi sekat yang ada (sebelum koreksi kemiringan)", "pengelola": "Pengelola lahan dominan (konsesi/non-konsesi)",
        "intervention": "Intervensi yang disarankan: block = sekat; block_water = sekat dan suplai air; block_wells = sekat dan sumur bor; "
                        "close_canals = tutup/timbun kanal (gambut fungsi lindung); revegetate_fire = revegetasi dan siaga api; maintain = pertahankan; pumps = pompa",
        "intervention_label": "Nama intervensi (bahasa Inggris)", "reasons": "Alasan pemilihan intervensi",
        "sekat_analysed": "Sub-KHG ini didesain rinci oleh model sekat (True/False)", "sekat_new": "Sekat terhitung baru di sub-KHG ini",
        "held_m3": "Volume air yang ditahan sekat terhitung (m3)", "deficit_m3": "Defisit air musim kemarau (m3)",
        "held_share": "Porsi defisit yang tertutup air yang ditahan (0-1)", "deficit_mm": "Defisit air musim kemarau (mm)",
        "desain_rinci": "Sub-KHG terpilih untuk desain rinci (ya/tidak)"}),
    "kanal": ("Kanal di dalam batas KHG, dari peta kanal KLH (00_inputs tiap KHG)", {**KHG, "kelas_kanal": "Kelas kanal: Kanal Primer, Kanal Sekunder, Kanal Tersier"}),
    "sekat_terhitung": ("Sekat terhitung: lokasi dari model desain sekat (profil muka tanah dan kenaikan muka air kanal) di sub-KHG yang didesain rinci", {
        **KHG, "provinsi": "Provinsi", "dem": "Model elevasi yang dipakai", "jenis": "terhitung", "sekat_pro_id": "Kode sekat dalam run",
        "canal_id": "Kode kanal dalam run", "canal_class": "Kelas kanal tempat sekat", "sekat_type": "Jenis sekat: primary (beton) di kanal primer, standard (kayu) di kanal lain",
        "z_land_m": "Elevasi muka tanah di lokasi sekat (m)", "js_m": "Jarak sekat ke sekat berikutnya menurut model (m)",
        "benefit_rank": "Peringkat manfaat sekat (1 = paling besar menaikkan muka air)"}),
    "sekat_perkiraan": ("Sekat perkiraan: aturan IPG KLH diterapkan per kanal di sub-KHG yang tidak didesain rinci. Lokasi indikatif, perlu desain atau survei lapangan", {
        **KHG, "provinsi": "Provinsi", "dem": "Model elevasi yang dipakai", "jenis": "perkiraan", "canal_class": "Kelas kanal tempat sekat",
        "sekat_type": "Jenis sekat: primary (beton) di kanal primer, standard (kayu) di kanal sekunder", "z_land_m": "Elevasi muka tanah (DEM dihaluskan 1 km) di lokasi sekat (m)",
        "subkhg_id": "Kode sub-KHG", "alasan": "Dasar penempatan: contour = kanal melintasi kontur 0,4 m; max_spacing = jarak maksimum 2 km pada kanal datar; outlet = titik terendah jaringan kanal"}),
    "sekat_di_luar_khg": ("Usulan sekat model desain yang jatuh di luar batas KHG-nya (pada kanal di zona tepi 600 m). Disisihkan sebelum "
                          "pemilihan sekat; tidak dihitung dalam jumlah sekat dan anggaran; ditampilkan agar tidak hilang tanpa jejak", {
        **KHG, "provinsi": "Provinsi", "dem": "Model elevasi yang dipakai", "jenis": "di luar KHG", "sekat_pro_id": "Kode sekat dalam run",
        "canal_id": "Kode kanal dalam run", "canal_class": "Kelas kanal tempat sekat", "sekat_type": "Jenis sekat menurut desain",
        "z_land_m": "Elevasi muka tanah di lokasi sekat (m)", "js_m": "Jarak sekat ke sekat berikutnya menurut model (m)",
        "benefit_rank": "Peringkat manfaat sekat dalam run", "jarak_dari_khg_m": "Jarak dari batas KHG-nya (m)",
        "kelas": "di KHG tetangga (KHG itu sudah punya desain sendiri), di KHG lain di luar 337, di luar semua KHG, atau di tepi KHG sendiri "
                 "(garis batas model sedikit berbeda dari batas KHG nasional)", "di_khg": "Kode KHG tempat titik berada (bila di dalam KHG)",
        "tindakan": "disisihkan oleh model desain (sebelum pemilihan sekat) atau dikeluarkan dari rekap (run lama)"}),
    "sekat_eksisting": ("Sekat yang sudah ada, dari layer infrastruktur hidrologis BRGM, di dalam batas KHG", {
        **KHG, "jenis": "Jenis infrastruktur", "tipe": "Tipe", "bahan": "Bahan", "tahun": "Tahun pembangunan (0 = tidak tercatat)", "pelaksana": "Pelaksana",
        "kegiatan": "Kegiatan", "perusahaan": "Perusahaan (bila dibangun konsesi)", "sisfo": "Kode SISFO", "desa_2023": "Desa", "kec_2023": "Kecamatan",
        "kabko_2023": "Kabupaten/kota", "prov_2023": "Provinsi"}),
    "ruas_terbasahi": ("Ruas kanal yang muka airnya dinaikkan oleh sekat terhitung", {
        **KHG, "sekat_pro_id": "Kode sekat yang menahan air di ruas ini", "benefit_rank": "Peringkat manfaat sekat", "canal_id": "Kode kanal",
        "length_m": "Panjang ruas (m)", "rise_m": "Kenaikan muka air rata-rata (m)", "depth_m": "Kedalaman kanal (m)", "burnt_frac": "Porsi ruas di area pernah terbakar"}),
    "pompa": ("Stasiun pompa hasil desain suplai air (hanya KHG yang menjalankan modul pompa)", {
        **KHG, "station_id": "Kode stasiun", "node_id": "Simpul jaringan kanal", "source_node": "Simpul sumber air", "q_m3s": "Debit (m3/detik)",
        "h_m": "Tinggi angkat total (m)", "h_static_m": "Tinggi angkat statis (m)", "h_fric_m": "Kehilangan gesekan (m)", "p_kw": "Daya (kW)",
        "units_needed": "Jumlah unit pompa", "shortfall_m3s": "Kekurangan debit (m3/detik)", "exceeds_max": "Melebihi kapasitas maksimum",
        "snapped_to_sekat": "Ditempatkan di sekat", "route_ids": "Rute yang dilayani",
        "masuk_anggaran": "Pompa ini dihitung dalam anggaran KHG (ya/tidak); 'tidak' = hasil desain, belum dianggarkan"}),
    "rute_pompa": ("Rute aliran pompa dari sumber air ke sub-KHG sasaran", {
        **KHG, "route_id": "Kode rute", "target_id": "Kode sasaran", "mode": "Moda", "source_node": "Simpul sumber", "cost": "Biaya rute (indeks model)",
        "length_m": "Panjang (m)", "lift_m": "Tinggi angkat (m)", "n_edges": "Jumlah ruas", "canal_ids": "Kanal yang dilalui", "q_required_m3s": "Debit dibutuhkan (m3/detik)",
        "v_m3": "Volume (m3)", "a_served_ha": "Luas dilayani (ha)", "z_src_m": "Elevasi sumber (m)", "h_static_m": "Tinggi statis (m)",
        "h_friction_m": "Kehilangan gesekan (m)", "h_total_m": "Tinggi total (m)", "n_stations": "Jumlah stasiun",
        "masuk_anggaran": "Dihitung dalam anggaran KHG (ya/tidak)"}),
}


# ------------------------------------------------------------------ QML
def sym_fill(fill, outline="60,60,60,255", w="0.26"):
    return ("fill", f'<layer class="SimpleFill" enabled="1" locked="0" pass="0"><Option type="Map">'
                    f'<Option name="color" type="QString" value="{fill}"/><Option name="outline_color" type="QString" value="{outline}"/>'
                    f'<Option name="outline_width" type="QString" value="{w}"/><Option name="outline_width_unit" type="QString" value="MM"/>'
                    f'<Option name="style" type="QString" value="solid"/><Option name="outline_style" type="QString" value="solid"/></Option></layer>')


def sym_line(color, w="0.4", style="solid"):
    return ("line", f'<layer class="SimpleLine" enabled="1" locked="0" pass="0"><Option type="Map">'
                    f'<Option name="line_color" type="QString" value="{color}"/><Option name="line_width" type="QString" value="{w}"/>'
                    f'<Option name="line_width_unit" type="QString" value="MM"/><Option name="line_style" type="QString" value="{style}"/>'
                    f'<Option name="capstyle" type="QString" value="round"/></Option></layer>')


def sym_marker(color, shape="circle", size="2", outline="35,35,35,255"):
    return ("marker", f'<layer class="SimpleMarker" enabled="1" locked="0" pass="0"><Option type="Map">'
                      f'<Option name="name" type="QString" value="{shape}"/><Option name="color" type="QString" value="{color}"/>'
                      f'<Option name="outline_color" type="QString" value="{outline}"/><Option name="outline_width" type="QString" value="0.2"/>'
                      f'<Option name="size" type="QString" value="{size}"/><Option name="size_unit" type="QString" value="MM"/></Option></layer>')


def symbol_xml(i, s):
    kind, layer = s
    return f'<symbol type="{kind}" name="{i}" alpha="1" clip_to_extent="1" force_rhr="0">{layer}</symbol>'


def qml_categorized(attr, cats):
    """cats: list of (value, label, symbol); value None = all other values"""
    c = "".join(f'<category value="{"" if v is None else v}" symbol="{i}" label="{lab}" render="true"/>' for i, (v, lab, _) in enumerate(cats))
    s = "".join(symbol_xml(i, sym) for i, (_, _, sym) in enumerate(cats))
    return (f"<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'><qgis version=\"3.34.0\" styleCategories=\"Symbology\">"
            f'<renderer-v2 type="categorizedSymbol" attr="{attr}" symbollevels="0" enableorderby="0" forceraster="0" referencescale="-1">'
            f"<categories>{c}</categories><symbols>{s}</symbols></renderer-v2></qgis>")


def qml_single(sym):
    return (f"<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'><qgis version=\"3.34.0\" styleCategories=\"Symbology\">"
            f'<renderer-v2 type="singleSymbol" symbollevels="0" enableorderby="0" forceraster="0" referencescale="-1">'
            f"<symbols>{symbol_xml(0, sym)}</symbols></renderer-v2></qgis>")


STYLES = {
    "khg_337": qml_categorized("tipe_nasional", [
        ("A", "A Aksi cepat", sym_fill("215,48,39,110")), ("B", "B Koordinasi multipihak", sym_fill("252,141,89,110")),
        ("C", "C Urgensi sedang", sym_fill("254,224,139,110")), ("D", "D Lindungi dan pantau", sym_fill("145,191,219,110")),
        ("E", "E Pantau", sym_fill("217,239,139,110")), (None, "lainnya", sym_fill("200,200,200,80"))]),
    "sub_khg": qml_categorized("intervention", [
        ("close_canals", "Tutup/timbun kanal (fungsi lindung)", sym_fill("117,107,177,90", "90,90,90,200", "0.15")),
        ("block", "Sekat", sym_fill("49,130,189,90", "90,90,90,200", "0.15")),
        ("block_water", "Sekat dan suplai air", sym_fill("107,174,214,90", "90,90,90,200", "0.15")),
        ("block_wells", "Sekat dan sumur bor", sym_fill("158,202,225,90", "90,90,90,200", "0.15")),
        ("revegetate_fire", "Revegetasi dan siaga api", sym_fill("116,196,118,90", "90,90,90,200", "0.15")),
        ("maintain", "Pertahankan", sym_fill("230,230,230,70", "90,90,90,200", "0.15")),
        ("pumps", "Pompa", sym_fill("253,174,107,90", "90,90,90,200", "0.15")),
        (None, "lainnya / tanpa desain", sym_fill("255,255,255,0", "120,120,120,200", "0.15"))]),
    "kanal": qml_categorized("kelas_kanal", [
        ("Kanal Primer", "Kanal primer", sym_line("8,48,107,255", "0.7")), ("Kanal Sekunder", "Kanal sekunder", sym_line("33,113,181,255", "0.4")),
        ("Kanal Tersier", "Kanal tersier", sym_line("158,202,225,255", "0.2")), (None, "lainnya", sym_line("180,180,180,255", "0.2"))]),
    "sekat_terhitung": qml_categorized("sekat_type", [
        ("primary (beton)", "Terhitung, beton (kanal primer)", sym_marker("165,0,38,255", "triangle", "3")),
        ("standard (kayu)", "Terhitung, kayu", sym_marker("227,26,28,255", "triangle", "2.4")),
        (None, "Terhitung, lainnya", sym_marker("227,26,28,255", "triangle", "2.4"))]),
    "sekat_perkiraan": qml_categorized("sekat_type", [
        ("primary (beton)", "Perkiraan, beton (kanal primer)", sym_marker("204,76,2,255", "circle", "2.2")),
        ("standard (kayu)", "Perkiraan, kayu", sym_marker("254,153,41,255", "circle", "1.8")),
        (None, "Perkiraan, lainnya", sym_marker("254,153,41,255", "circle", "1.8"))]),
    "sekat_di_luar_khg": qml_single(sym_marker("170,170,170,200", "triangle", "2.2", "120,120,120,255")),
    "sekat_eksisting": qml_single(sym_marker("99,99,99,255", "square", "1.6", "255,255,255,255")),
    "ruas_terbasahi": qml_single(sym_line("0,175,215,255", "0.9")),
    "pompa": qml_categorized("masuk_anggaran", [
        ("ya", "Pompa (dianggarkan)", sym_marker("106,61,154,255", "star", "4")),
        ("tidak", "Pompa (hasil desain, belum dianggarkan)", sym_marker("202,178,214,255", "star", "4"))]),
    "rute_pompa": qml_single(sym_line("106,61,154,255", "0.5", "dash")),
}

if __name__ == "__main__":
    layers = {n: list(pyogrio.read_info(GPKG, layer=n)["fields"]) for n, _ in pyogrio.list_layers(GPKG) if n in L}
    rows = []
    for lyr, (what, fields) in L.items():
        if lyr not in layers:
            continue
        rows.append({"lapisan": lyr, "kolom": "(lapisan)", "keterangan": what})
        for f in layers[lyr]:
            rows.append({"lapisan": lyr, "kolom": f, "keterangan": fields.get(f, "(belum dijelaskan)")})
    kd = pd.DataFrame(rows)
    kd.to_csv(OUT + "kamus_data.csv", index=False, encoding="utf-8-sig")
    print("fields:", len(kd), "| missing descriptions:", kd[kd.keterangan == "(belum dijelaskan)"][["lapisan", "kolom"]].values.tolist())
    pyogrio.write_dataframe(kd, GPKG, layer="kamus_data", driver="GPKG")
    # ---- default styles
    con = sqlite3.connect(GPKG)
    con.execute("""CREATE TABLE IF NOT EXISTS layer_styles (id INTEGER PRIMARY KEY AUTOINCREMENT, f_table_catalog TEXT(256),
        f_table_schema TEXT(256), f_table_name TEXT(256), f_geometry_column TEXT(256), styleName TEXT(30), styleQML TEXT, styleSLD TEXT,
        useAsDefault BOOLEAN, description TEXT, owner TEXT(30), ui TEXT(30), update_time DATETIME DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))""")
    if not con.execute("SELECT 1 FROM gpkg_contents WHERE table_name='layer_styles'").fetchone():
        con.execute("INSERT INTO gpkg_contents (table_name, data_type, identifier) VALUES ('layer_styles', 'attributes', 'layer_styles')")
    con.execute("DELETE FROM layer_styles")
    geomcol = dict(con.execute("SELECT table_name, column_name FROM gpkg_geometry_columns").fetchall())
    for lyr, q in STYLES.items():
        if lyr in geomcol:
            con.execute("INSERT INTO layer_styles (f_table_catalog, f_table_schema, f_table_name, f_geometry_column, styleName, styleQML, styleSLD,"
                        " useAsDefault, description, owner) VALUES ('', '', ?, ?, ?, ?, '', 1, 'RE-PEAT BPGMN 337 KHG', '')",
                        (lyr, geomcol[lyr], lyr, q))
    con.commit()
    print("styles:", con.execute("SELECT f_table_name FROM layer_styles").fetchall())
    con.close()
