"""Proposal (docx): UAV LiDAR survey for DEM calibration, extension to 5 KHG in the 5 priority provinces.

    .venv/Scripts/python.exe re-peat/tools/lidar_proposal/build_proposal.py

Inputs: _lidar_coverage.csv (lidar_kandidat.py: existing LiDAR per KHG, national profile) and _akses.csv (lidar_akses.py: roads,
airport distance, edge-to-centre distance). Writes kandidat_khg.csv, figures/peta_lokasi.png and the docx in _exports/.
Unit prices follow the first proposal (Kalbar/Jambi/Riau); new items are marked as estimates in the RAB.
"""
import os
import sys

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from docx import Document
from docx.enum.section import WD_ORIENT  # noqa: F401
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HERE = os.path.dirname(os.path.abspath(__file__))
WS = "D:/Github/_repeat-project/"
OUT = WS + "_exports/Proposal_LiDAR_5KHG_20261201/Proposal_Teknis_Finansial_UAV_LiDAR_5_KHG.docx"
FIG = os.path.join(HERE, "figures")
os.makedirs(FIG, exist_ok=True)
os.makedirs(os.path.dirname(OUT), exist_ok=True)

# ------------------------------------------------------------------------------------------------------------------- selection
PILIH = {  # province -> chosen KHG, first alternative (named in the text)
    "Riau": ("14.03.01", "14.01-05-11.01"),
    "Jambi": ("15.02-03.01", "15.02-03.02"),
    "Sumatera Selatan": ("16.02.05", "16.02.04"),
    "Kalimantan Barat": ("61.04.08", "61.04.06"),
    "Kalimantan Tengah": ("62.03-11.01", "62.03.03"),
}
ALT = {  # province -> [(KHG, why it is an alternative)]; all without LiDAR and with >30 km primary/secondary canals
    "Riau": [("14.01-05-11.01", "Akses termudah (2 km dari Pekanbaru), 6 stasiun SiTMAT, kanal rapat"),
             ("14.05.01", "Urgensi lebih tinggi (tipe A), tetapi pulau jauh dari bandara; akses perahu"),
             ("14.01-11.01", "Dekat Pekanbaru, sebagian besar dekat jalan; urgensi sedang")],
    "Jambi": [("15.02-03.02", "Bersebelahan dengan usulan; tipe A, akses darat baik"),
              ("15.03.01", "KHG kecil, seluruhnya dekat jalan; dapat digabung dengan usulan dalam satu kampanye")],
    "Sumatera Selatan": [("16.02.04", "Urgensi tertinggi di provinsi (kebakaran terluas), tetapi akses jalan terbatas; perlu perahu"),
                         ("16.03-06.01", "Urgensi tinggi, 55 km dari Palembang, separuh luas dekat jalan"),
                         ("16.05.03", "Urgensi tinggi, kanal cukup, akses darat baik tetapi jauh dari Palembang")],
    "Kalimantan Barat": [("61.04.06", "Bersebelahan dengan usulan, 40 km dari Ketapang, urgensi tinggi"),
                         ("61.01.05", "Urgensi sangat tinggi dan kanal sangat rapat, tetapi 176 km dari Pontianak"),
                         ("61.02.01", "73 km dari Pontianak; dapat berbagi logistik dengan KHG tahap 1 (Mempawah)")],
    "Kalimantan Tengah": [("62.03.03", "Urgensi tertinggi (tipe A), bekas PLG, tetapi akses terutama lewat sungai"),
                          ("62.07.02", "Kanal rapat, 60 km dari Pangkalan Bun"),
                          ("62.01.04", "Tepi KHG di bandara Pangkalan Bun, tetapi kanal primer/sekunder sedikit")],
}
TAHAP1 = ["15.05-07-10.01", "61.12-71.01", "61.02-08.01"]           # first proposal (with the Riau island KHG)
TAHAP1_NAMA = ["Air Hitam Laut", "Pulau Bengkalis", "Pulau Rangsang"]

k = pd.read_csv(os.path.join(HERE, "_lidar_coverage.csv"), dtype={"khg_code": str})
a = pd.read_csv(os.path.join(HERE, "_akses.csv"), dtype={"khg_code": str})
k = k.drop(columns=[c for c in a.columns if c != "khg_code" and c in k.columns]).merge(a, on="khg_code")
k["lidar"] = k[["lidar_kontur_bluebook", "lidar_klhk_dem"]].max(axis=1)     # BRGM 0.4 m contours are not LiDAR
k.to_csv(os.path.join(HERE, "kandidat_khg.csv"), index=False)
ok = k[(k.exclude.isna() | (k.exclude == "")) & (k.lidar <= 0.05)]
S = k.set_index("khg_code")
n_prov = k.groupby("prov1").size()
n_lidar = k[k.lidar > 0.05].groupby("prov1").size().reindex(n_prov.index).fillna(0).astype(int)
n_ok = ok[ok.kanal_ps_km > 30].groupby("prov1").size().reindex(n_prov.index).fillna(0).astype(int)


def idn(v, nd=0):
    s = f"{float(v):,.{nd}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def rp(v):
    return idn(v, 0)


# ------------------------------------------------------------------------------------------------------------------- map
def peta():
    g = gpd.read_file(WS + "_exports/BPGMN_337KHG_RE-PEAT_20261129/2_Spasial/RE-PEAT_337KHG_spasial.gpkg", layer="khg_337")
    prov = gpd.read_file(WS + "_data/basemap/locator_context.gpkg", layer="provinces_idn")
    ctry = gpd.read_file(WS + "_data/basemap/locator_context.gpkg", layer="countries")
    t1 = g[g.khg_code.isin(TAHAP1) | g.khg_nama.str.contains("|".join(TAHAP1_NAMA))]
    t2 = g[g.khg_code.isin([v[0] for v in PILIH.values()])]
    sel = prov[prov.name.isin(PILIH.keys()) | prov.name_id.isin(PILIH.keys())]
    fig, ax = plt.subplots(figsize=(10, 5.2), dpi=200)
    ctry.plot(ax=ax, color="#eef0ef", edgecolor="#c9cfcc", lw=.4)
    prov.plot(ax=ax, color="#eef0ef", edgecolor="#c9cfcc", lw=.3)
    sel.plot(ax=ax, color="#dcebe7", edgecolor="#8fb8ae", lw=.5)
    g.plot(ax=ax, color="#b9c4c0", lw=0)
    t1.plot(ax=ax, color="#4b5e59", lw=0)
    t2.plot(ax=ax, color="#f4892a", edgecolor="#b85f12", lw=.5)
    for _, r in t2.to_crs(3857).iterrows():
        c = gpd.GeoSeries([r.geometry.centroid], crs=3857).to_crs(4326).iloc[0]
        off = {"14.03.01": (22, 6)}.get(r.khg_code, (8, -14))
        ax.annotate(r.khg_nama.replace("Sungai ", "S. "), (c.x, c.y), xytext=off, textcoords="offset points", fontsize=7.5,
                    color="#7a3f0c", fontweight="bold", arrowprops=dict(arrowstyle="-", color="#7a3f0c", lw=.6))
    ax.set_xlim(99, 117.5); ax.set_ylim(-5.2, 3.3); ax.set_axis_off()
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color="#f4892a", label="Usulan ini (5 KHG)"), Patch(color="#4b5e59", label="Usulan tahap 1"),
                       Patch(color="#b9c4c0", label="KHG prioritas lain"), Patch(color="#dcebe7", label="5 provinsi prioritas")],
              loc="lower left", fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "peta_lokasi.png"), bbox_inches="tight")
    plt.close(fig)


# ------------------------------------------------------------------------------------------------------------------- docx helpers
d = Document()
sec = d.sections[0]
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
sec.left_margin = sec.right_margin = Cm(2.3); sec.top_margin = sec.bottom_margin = Cm(2.2)
st = d.styles["Normal"]; st.font.name = "Times New Roman"; st.font.size = Pt(11)
st.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
st.paragraph_format.space_after = Pt(5); st.paragraph_format.line_spacing = 1.12
for name, size, col in (("Title", 20, "1A365D"), ("Heading 1", 15, "1A365D"), ("Heading 2", 12.5, "2B6CB0"), ("Heading 3", 11.5, "2D3748")):
    s = d.styles[name]; s.font.name = "Times New Roman"; s.font.size = Pt(size); s.font.bold = True
    s.font.color.rgb = RGBColor.from_string(col)
    rpr = s.element.get_or_add_rPr(); rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts"); rpr.append(rf)
    for att in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rf.set(qn(att), "Times New Roman")
    s.paragraph_format.space_before = Pt(10 if name != "Title" else 0); s.paragraph_format.space_after = Pt(4)


def P(text="", bold_lead=None, size=None, italic=False, align=None, after=None):
    p = d.add_paragraph()
    if bold_lead:
        r = p.add_run(bold_lead); r.bold = True
        if size: r.font.size = Pt(size)
    r = p.add_run(text); r.italic = italic
    if size: r.font.size = Pt(size)
    if align: p.alignment = align
    if after is not None: p.paragraph_format.space_after = Pt(after)
    return p


def B(items, style="List Bullet"):
    for it in items:
        p = d.add_paragraph(style=style)
        if isinstance(it, tuple):
            r = p.add_run(it[0]); r.bold = True; p.add_run(it[1])
        else:
            p.add_run(it)
        p.paragraph_format.space_after = Pt(2)


def shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr(); sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), fill); tcPr.append(sh)


def T(header, rows, widths, size=9, bold_rows=(), shade_rows=(), align_right=()):
    t = d.add_table(rows=1, cols=len(header)); t.style = "Table Grid"; t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for j, h in enumerate(header):
        c = t.rows[0].cells[j]; c.text = ""; r = c.paragraphs[0].add_run(h); r.bold = True; r.font.size = Pt(size)
        r.font.color.rgb = RGBColor(255, 255, 255); shade(c, "1A365D")
    for i, row in enumerate(rows):
        cells = t.add_row().cells
        for j, v in enumerate(row):
            cells[j].text = ""; p = cells[j].paragraphs[0]; r = p.add_run(str(v)); r.font.size = Pt(size)
            if i in bold_rows: r.bold = True
            if j in align_right: p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            if i in shade_rows: shade(cells[j], "E8EEF4")
    for row in t.rows:
        for j, w in enumerate(widths):
            row.cells[j].width = Cm(w)
        for c in row.cells:
            for p in c.paragraphs:
                p.paragraph_format.space_after = Pt(0); p.paragraph_format.line_spacing = 1.0
    hdr = t.rows[0]._tr.get_or_add_trPr(); h = OxmlElement("w:tblHeader"); h.set(qn("w:val"), "true"); hdr.append(h)
    d.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def fig(path, cap, w=15.5):
    d.add_picture(path, width=Cm(w)); d.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    p = P(cap, size=9.5, italic=True, align=WD_ALIGN_PARAGRAPH.CENTER)


# ------------------------------------------------------------------------------------------------------------------- content
def build():
    peta()
    ch = {p: S.loc[c] for p, (c, _) in PILIH.items()}
    al = {p: S.loc[c] for p, (_, c) in PILIH.items()}

    d.add_paragraph("PROPOSAL TEKNIS DAN FINANSIAL", style="Title")
    P("Kalibrasi DEMNAS / DeltaDTM Menggunakan Survei Koridor UAV LiDAR pada Kesatuan Hidrologis Gambut (KHG) – Tahap Perluasan",
      size=13, bold_lead=None)
    P("Lokasi: 5 KHG di 5 provinsi prioritas – Riau (Pulau Rupat), Jambi (Batang Tembei – Sungai Merak), Sumatera Selatan (Sungai "
      "Burnai – Sungai Sibumbung), Kalimantan Barat (Sungai Pawan – Sungai Kepulu), Kalimantan Tengah (Sungai Kahayan – Sungai Kapuas)",
      italic=True, size=10.5)

    d.add_heading("I. PROPOSAL TEKNIS", 1)
    d.add_heading("1. Latar Belakang dan Tujuan", 2)
    P("Usulan tahap 1 mencakup survei koridor UAV LiDAR di Jambi, Kalimantan Barat, dan Riau. Usulan ini memperluas survei ke lima KHG "
      "lain, satu di setiap provinsi prioritas (Riau, Jambi, Sumatera Selatan, Kalimantan Barat, Kalimantan Tengah). Dengan tambahan "
      "lima KHG ini, model koreksi DEM disusun dari sepuluh KHG yang mewakili gambut pesisir dan pedalaman, gambut dangkal sampai sangat "
      "dalam, pulau kecil, serta bekas PLG di Kalimantan Tengah, sehingga dapat diterapkan dengan lebih yakin ke KHG lain yang tidak "
      "disurvei.")
    P("DEMNAS dan DeltaDTM pada gambut bervegetasi rapat mengandung galat ketinggian dari tajuk, tutupan lahan, dan resolusi data. Padahal "
      "penempatan sekat kanal bergantung pada beda tinggi muka tanah sekitar 0,4 m di sepanjang kanal. Survei LiDAR dengan pesawat nirawak "
      "menyediakan muka tanah beresolusi tinggi untuk menguji dan mengoreksi DEM, khususnya di jalur kanal, area restorasi, dan transek "
      "dari tepi ke puncak kubah gambut.")
    P("Tujuan:", after=2)
    B(["(a) memperoleh DTM referensi dari pantulan tanah LiDAR di lima KHG;",
       "(b) menguji bias dan ketelitian vertikal DEMNAS/DeltaDTM dengan titik uji GNSS RTK independen;",
       "(c) menyusun model koreksi elevasi gabungan (bersama data tahap 1) beserta peta ketidakpastiannya;",
       "(d) mengukur muka air dan penampang kanal, serta kedalaman gambut di sepanjang transek, sebagai data desain sekat dan validasi "
       "model muka air kanal; dan",
       "(e) menyajikan data elevasi dan observasi hidrologis untuk perencanaan pembasahan. LiDAR tidak selalu menghasilkan pantulan "
       "tanah di bawah tajuk rapat; lokasi dengan kerapatan titik tanah rendah ditandai sebagai area kurang andal."], style="List Paragraph")

    d.add_heading("2. Pemilihan KHG", 2)
    P("KHG dipilih dari 337 KHG prioritas pada lima provinsi (223 KHG) dengan langkah berikut:", after=2)
    B([("Belum ada LiDAR. ", "KHG yang sudah tercakup LiDAR KLHK/BRGM (kontur LiDAR pada buku biru sekat kanal 2026 dan DEM LiDAR "
        "KLHK 25 m) atau data LiDAR tim (Pulau Padang, Tebing Tinggi, Kahayan–Sebangau, Mendahara, Mempawah, Punggur Besar) dikeluarkan, "
        "begitu pula KHG usulan tahap 1."),
       ("Ada kanal yang perlu disekat. ", "Sedikitnya 30 km kanal primer dan sekunder, karena manfaat DEM yang lebih teliti terbesar "
        "pada desain sekat."),
       ("Urgensi tinggi. ", "Peringkat urgensi nasional (profil KHG RE-PEAT: kebakaran, kanal, hotspot), tipe prioritas A/B, luas "
        "terbakar berulang, dan jumlah desa target."),
       ("Mudah dijangkau. ", "Jarak dari bandara terdekat dan bagian KHG yang berada dalam 2 km dari jalan (peta jalan RBI), agar "
        "waktu lapangan terpakai untuk terbang, bukan perjalanan."),
       ("Luas dan bentuk sesuai. ", "Jarak dari tepi ke tengah KHG menentukan panjang transek kubah; nilai 5–17 km masih dapat "
        "diterbangi dalam satu kampanye.")])
    tab = pd.DataFrame({"Provinsi": n_prov.index, "KHG prioritas": n_prov.values, "Sudah ada LiDAR": n_lidar.values,
                        "Kandidat (tanpa LiDAR, ada kanal)": n_ok.values})
    T(list(tab.columns), tab.values.tolist(), [5.0, 3.0, 3.2, 5.0], align_right=(1, 2, 3))
    P(f"Sebagian besar KHG prioritas di Jambi ({n_lidar['Jambi']} dari {n_prov['Jambi']}) dan Riau ({n_lidar['Riau']} dari "
      f"{n_prov['Riau']}) sudah tercakup LiDAR. Di Kalimantan Tengah tidak ada KHG prioritas yang LiDAR-nya tersedia pada tim selain "
      "Kahayan–Sebangau. Hasil pemilihan (Gambar 1, Tabel 2):")
    fig(os.path.join(FIG, "peta_lokasi.png"), "Gambar 1. Lokasi lima KHG usulan (oranye) dan KHG usulan tahap 1 (abu-abu tua).")

    rows = [["Kode KHG"] + [ch[p].name for p in PILIH],
            ["Kabupaten"] + [str(ch[p].kabupaten) for p in PILIH],
            ["Luas KHG (km²)"] + [idn(ch[p].luas_km2) for p in PILIH],
            ["Peringkat urgensi nasional"] + [idn(ch[p].peringkat) for p in PILIH],
            ["Tipe prioritas"] + [ch[p].tipe_nasional for p in PILIH],
            ["Kanal primer + sekunder (km)"] + [idn(ch[p].kanal_ps_km) for p in PILIH],
            ["Gambut terbakar ≥2 kali (km²)"] + [idn(ch[p].burned_ge2_peat_km2) for p in PILIH],
            ["Hotspot 2026"] + [idn(ch[p].hs_now_kept) for p in PILIH],
            ["Kedalaman gambut rata-rata (m)"] + [idn(ch[p].peat_depth_mean_cm / 100, 1) if pd.notna(ch[p].peat_depth_mean_cm) else "–"
                                                   for p in PILIH],
            ["Desa target / DMPG"] + [f"{idn(ch[p].n_desa_target)} / {idn(ch[p].n_dmpg)}" for p in PILIH],
            ["Stasiun SiTMAT / sekat terbangun"] + [f"{idn(ch[p].n_tma_stations)} / {idn(ch[p].n_infra_ada)}" for p in PILIH],
            ["Bandara terdekat (km ke tepi KHG)"] + [f"{ch[p].bandara} ({idn(ch[p].jarak_bandara_km)})" for p in PILIH],
            ["Luas ≤2 km dari jalan"] + [f"{idn(ch[p].luas_dekat_jalan_2km * 100)}%" for p in PILIH],
            ["Tepi ke tengah KHG (km)"] + [idn(ch[p].tepi_ke_tengah_km, 1) for p in PILIH]]
    head = [""] + [f"{p}\n{ch[p].khg_nama}" for p in PILIH]
    T(head, rows, [3.6, 2.6, 2.6, 2.6, 2.6, 2.6], size=8)
    P("Tabel 2. Profil lima KHG usulan. Peringkat dari 325 KHG yang dinilai pada profil nasional RE-PEAT; hotspot = titik MODIS "
      "kepercayaan sedang–tinggi di atas gambut, 1 Januari–29 Oktober 2026; kedalaman gambut dari peta BBSDLP (– = tidak tercakup).",
      size=9, italic=True)

    d.add_heading("Alasan pemilihan", 3)
    def why(p, text):
        c = ch[p]
        P(text, bold_lead=f"{p} – KHG {c.khg_nama}. ")
    why("Riau", f"KHG urgensi tertinggi di Riau yang belum memiliki LiDAR dan memiliki kanal: {idn(ch['Riau'].kanal_ps_km)} km kanal "
        f"primer dan sekunder, {idn(ch['Riau'].hs_now_kept)} hotspot pada 2026, dan {idn(ch['Riau'].burned_ge2_peat_km2)} km² gambut "
        "terbakar berulang. Pulau ini berada di depan Dumai (penyeberangan sekitar 1 jam), sehingga logistik lebih mudah daripada pulau "
        "lain, dan melengkapi KHG pulau tahap 1 (Bengkalis/Rangsang). Alternatif bila izin atau akses terkendala: Sungai Kiyap – Sungai "
        "Kerinci (dekat Pekanbaru, 6 stasiun SiTMAT).")
    why("Jambi", f"Hanya tiga KHG prioritas di Jambi yang belum tercakup LiDAR; KHG ini yang urgensinya tertinggi (peringkat "
        f"{idn(ch['Jambi'].peringkat)}, tipe B). Gambut pedalaman (Merangin–Sarolangun) melengkapi gambut pesisir Mendahara pada tahap 1. "
        f"Akses darat baik ({idn(ch['Jambi'].luas_dekat_jalan_2km * 100)}% luas dalam 2 km dari jalan) dan ada "
        f"{idn(ch['Jambi'].n_tma_stations)} stasiun SiTMAT untuk memeriksa muka air. Alternatif: Batang Merangin – Batang Tembesi "
        "(bersebelahan).")
    why("Sumatera Selatan", f"Gambut sangat dalam (rata-rata {idn(ch['Sumatera Selatan'].peat_depth_mean_cm / 100, 1)} m), "
        f"{idn(ch['Sumatera Selatan'].kanal_ps_km)} km kanal, {idn(ch['Sumatera Selatan'].n_tma_stations)} stasiun SiTMAT (terbanyak di "
        f"antara kandidat), {idn(ch['Sumatera Selatan'].n_infra_ada)} sekat terbangun, dan akses darat baik "
        f"({idn(ch['Sumatera Selatan'].jarak_bandara_km)} km dari Palembang). KHG tetangganya, Sungai Sibumbung – Sungai Talangrimba "
        f"(peringkat {idn(al['Sumatera Selatan'].peringkat)}, area terbakar terluas), aksesnya lebih sulit "
        f"({idn(al['Sumatera Selatan'].luas_dekat_jalan_2km * 100)}% luas dekat jalan); satu transek dapat diteruskan melewati Sungai "
        "Sibumbung ke KHG tersebut.")
    why("Kalimantan Barat", f"Bandara Ketapang berada di tepi KHG, {idn(ch['Kalimantan Barat'].kanal_ps_km)} km kanal, "
        f"{idn(ch['Kalimantan Barat'].hs_now_kept)} hotspot pada 2026, dan {idn(ch['Kalimantan Barat'].n_infra_ada)} sekat terbangun. "
        "Lokasinya di Kalimantan Barat bagian selatan, berbeda dari dua KHG tahap 1 di sekitar Pontianak. Alternatif: Sungai Tolak – "
        "Sungai Siduk (bersebelahan, 40 km dari Ketapang).")
    why("Kalimantan Tengah", f"Bekas PLG dengan jaringan kanal terpanjang di antara kandidat ({idn(ch['Kalimantan Tengah'].kanal_ps_km)} "
        f"km), hotspot terbanyak ({idn(ch['Kalimantan Tengah'].hs_now_kept)} pada 2026), {idn(ch['Kalimantan Tengah'].burned_ge2_peat_km2)} "
        f"km² gambut terbakar berulang, dan {idn(ch['Kalimantan Tengah'].n_desa_target)} desa target. Tepi KHG berjarak sekitar 3 km dari "
        "bandara Palangka Raya. KHG ini luas, sehingga survei dipusatkan pada transek kubah dan koridor kanal. Alternatif: Sungai Mangkatip "
        "– Sungai Barito 1 (peringkat 12, akses terutama lewat sungai).")

    d.add_heading("KHG alternatif", 3)
    P("Bila salah satu KHG usulan tidak dapat disurvei (izin terbang, akses, keamanan, atau permintaan pemberi tugas), KHG pengganti "
      "dipilih dari daftar berikut. Semua alternatif belum memiliki LiDAR, memiliki sedikitnya 30 km kanal primer dan sekunder, dan "
      "berada di provinsi yang sama, sehingga susunan tim, jadwal, dan RAB tidak berubah. KHG yang aksesnya terutama lewat sungai "
      "memerlukan tambahan hari perahu, yang dapat dibiayai dari biaya tak terduga (Tabel 3).")
    arows = []
    for prov, alts in ALT.items():
        for i, (c, why) in enumerate(alts):
            r = S.loc[c]
            arows.append([prov, f"{r.khg_nama} ({c})", idn(r.peringkat), r.tipe_nasional, idn(r.luas_km2),
                          idn(r.kanal_ps_km), idn(r.hs_now_kept), f"{r.bandara} ({idn(r.jarak_bandara_km)})",
                          f"{idn(r.luas_dekat_jalan_2km * 100)}%", why])
    T(["Provinsi", "KHG alternatif", "Peringkat", "Tipe", "Luas (km²)", "Kanal P+S (km)", "Hotspot 2026", "Bandara (km)",
       "≤2 km jalan", "Catatan"], arows, [1.7, 3.0, 1.2, 0.8, 1.1, 1.2, 1.2, 1.7, 1.1, 3.4], size=7.5, align_right=(2, 4, 5, 6, 8))
    P("Tabel 3. KHG alternatif per provinsi, diurutkan menurut kesesuaian sebagai pengganti.", size=9, italic=True)

    d.add_heading("3. Organisasi dan Cakupan", 2)
    P("Lima tim bekerja paralel, satu tim per KHG, masing-masing 6 orang dengan 2 unit UAV LiDAR selama 20 hari lapangan (2 hari "
      "mobilisasi/demobilisasi, 16 hari akuisisi, 2 hari cadangan cuaca). Dengan 2 unit per tim, target cakupan sekitar 150 km² per KHG "
      "(total sekitar 750 km²), tergantung cuaca, izin, dan kerapatan tajuk. Nama/administrasi KHG, titik akses, koordinat jalur, dan izin "
      "terbang divalidasi bersama pemberi tugas sebelum mobilisasi.")
    P("Cakupan setiap KHG:", after=2)
    B([("Transek kubah: ", "dua koridor selebar sekitar 1 km dari tepi KHG (sungai/pantai) melewati puncak kubah ke tepi seberang, "
        "memotong kanal secara tegak lurus. Panjangnya sekitar dua kali jarak tepi ke tengah KHG (Tabel 2)."),
       ("Koridor kanal: ", "koridor selebar sekitar 400 m di sepanjang kanal primer dan sekunder yang akan disekat, termasuk lokasi "
        "sekat terhitung prioritas dari desain RE-PEAT."),
       ("Blok kalibrasi: ", "blok 2 × 2 km di setiap kelas tutupan utama (hutan rapat, semak/bekas terbakar, kebun), untuk memisahkan "
        "galat DEM menurut tutupan lahan."),
       ("Pengukuran darat: ", "sedikitnya 150 titik uji GNSS RTK, 40 titik muka air dan penampang kanal, dan 50 titik kedalaman "
        "gambut per KHG.")])

    d.add_heading("4. Peralatan Utama: DJI Matrice 350 RTK + Zenmuse L2", 2)
    P("Platform UAV: DJI Matrice 350 RTK, kelas perlindungan IP55, waktu terbang maksimum 40 menit dengan muatan LiDAR. Ketelitian posisi "
      "RTK FIX 1 cm + 1 ppm horizontal dan 1,5 cm + 1 ppm vertikal.")
    P("Muatan: DJI Zenmuse L2, LiDAR 905 nm sampai 5 pantulan, maksimum 240.000 titik/detik (pantulan tunggal) atau 1.200.000 titik/detik "
      "(banyak pantulan), pola pemindaian repetitive/non-repetitive, kamera RGB 4/3 CMOS 20 MP. Akurasi pabrikan pada 150 m: horizontal "
      "5 cm, vertikal 4 cm dalam kondisi uji; bukan jaminan pada gambut bertajuk rapat.")
    P("Peralatan tambahan: GNSS geodetik RTK base-rover dan opsi PPK/CORS, alat ukur muka air dan penampang kanal, bor gambut, komputer "
      "pengolahan, APD, serta sarana akses darat/air.")

    d.add_heading("5. Desain Survei Koridor LiDAR dan Kontrol GNSS", 2)
    fig(os.path.join(HERE, "assets", "gambar_koridor.png"), "Gambar 2. Ilustrasi survei koridor UAV LiDAR pada kawasan gambut dengan "
        "DJI M350 RTK + Zenmuse L2 dan titik uji GNSS RTK.", w=14)
    P("Koridor dipilih dari hasil analisis RE-PEAT setiap KHG (kanal, sekat terhitung, sub-KHG prioritas, tutupan lahan) dan disepakati "
      "setelah survei meja dan peninjauan akses. Lintasan silang (tie strip) direncanakan untuk memeriksa konsistensi antarlajur. "
      "Parameter awal (disesuaikan pada uji terbang): tinggi terbang sekitar 60–120 m di atas tanah, tumpang tindih antarlajur sedikitnya "
      "30%, kecepatan sesuai kerapatan titik tanah dan vegetasi, serta mode banyak pantulan/non-repetitive di bawah tajuk rapat. Titik "
      "kontrol diikat ke stasiun CORS BIG dan geoid nasional agar tingginya sebanding dengan DEMNAS.")

    d.add_heading("6. Pengolahan, Kalibrasi DEM, dan QA/QC", 2)
    fig(os.path.join(HERE, "assets", "gambar_alur_kalibrasi.png"), "Gambar 3. Alur kalibrasi dan koreksi DEMNAS/DeltaDTM menggunakan UAV "
        "LiDAR dan titik uji GNSS RTK.", w=14)
    P("Data LiDAR diolah menjadi point cloud terklasifikasi dan DTM referensi. Setelah datum dan resolusi diselaraskan, selisih "
      "DEMNAS/DeltaDTM terhadap DTM LiDAR dianalisis menurut tutupan lahan, jarak ke kanal, dan posisi pada kubah, lalu disusun model "
      "koreksi gabungan dari sepuluh KHG (tahap 1 dan tahap ini). Model diuji dengan titik GNSS RTK independen dan dengan uji silang "
      "antar-KHG (model disusun tanpa satu KHG, lalu diuji pada KHG itu), sebelum diterapkan ke 337 KHG prioritas. Hasil pengukuran muka "
      "air dan penampang kanal dipakai untuk menguji muka air kanal pada model desain sekat. Area di luar koridor diberi peta "
      "ketidakpastian; ketelitiannya tidak dianggap setara dengan pengukuran langsung.")

    d.add_heading("7. Rencana Lapangan (setiap KHG, 20 hari)", 2)
    B(["Hari 1–2: mobilisasi, koordinasi izin dan akses, peninjauan lapangan, pemasangan GNSS base, uji terbang dan kalibrasi awal.",
       "Hari 3–8: akuisisi transek kubah (2 unit paralel), titik uji RTK dan kedalaman gambut di sepanjang transek.",
       "Hari 9–14: akuisisi koridor kanal dan blok kalibrasi, pengukuran muka air dan penampang kanal, inventarisasi sekat.",
       "Hari 15–18: terbang ulang berdasarkan QC harian, titik RTK tambahan, verifikasi lapangan.",
       "Hari 19–20: pemeriksaan cakupan dan kerapatan titik tanah, cadangan data, dokumentasi, demobilisasi (hari cadangan cuaca "
       "dipakai bila perlu)."])

    d.add_heading("8. Personel", 2)
    P("Total 30 orang dalam lima tim. Setiap tim: (1) dua pilot UAV LiDAR, (2) dua surveyor GNSS RTK, (3) satu surveyor "
      "hidrologi/gambut, dan (4) satu koordinator lapangan sekaligus penanggung jawab QA. Setiap tim dibantu tiga tenaga lokal (pemandu, "
      "pembuka jalur, motoris perahu).")

    d.add_heading("9. Luaran Pekerjaan", 2)
    B(["(a) orthophoto dengan GSD paling besar 10 cm;",
       "(b) point cloud mentah serta LAS/LAZ tergeoreferensi dan terklasifikasi;",
       "(c) DTM LiDAR dan peta cakupan/kerapatan titik tanah;",
       "(d) daftar koordinat titik kontrol dan titik uji RTK beserta kualitasnya;",
       "(e) tabel muka air, penampang kanal, sekat, dan kedalaman gambut;",
       "(f) peta selisih DEMNAS/DeltaDTM terhadap LiDAR per KHG;",
       "(g) model koreksi DEM gabungan sepuluh KHG dan DEM terkoreksi untuk 337 KHG prioritas, dengan peta ketidakpastian;",
       "(h) laporan QA/QC, statistik ketelitian vertikal, rekomendasi teknis dan batasan penggunaan; lokakarya hasil."],
      style="List Paragraph")

    # ---------------------------------------------------------------------------------------------------------------- RAB
    d.add_heading("II. PROPOSAL FINANSIAL", 1)
    P("Asumsi: 5 KHG/lokasi, 5 tim × 6 orang = 30 orang, 20 hari lapangan per tim, 2 unit M350 RTK + L2 per tim, 1 kali tiket pulang-"
      "pergi per orang. Harga satuan mengikuti usulan tahap 1; komponen baru diberi tanda (*) dan merupakan perkiraan yang perlu "
      "dikonfirmasi. Penanganan kargo baterai litium mengikuti ketentuan operator angkutan.")
    tim, hari = 5, 20
    R = [  # (group, item, vol, unit, price, new)
        ("A. PERSONEL LAPANGAN", [
            ("Pilot UAV LiDAR (2 per tim)", 2 * hari * tim, "OH", 1_500_000, False),
            ("Surveyor GNSS RTK (2 per tim)", 2 * hari * tim, "OH", 1_000_000, False),
            ("Surveyor hidrologi/gambut", hari * tim, "OH", 1_000_000, False),
            ("Koordinator lapangan dan QA", hari * tim, "OH", 1_500_000, True),
            ("Tenaga lokal (pemandu, pembuka jalur, motoris; 3 per tim)", 3 * hari * tim, "OH", 200_000, True)]),
        ("B. TRANSPORTASI DAN KARGO", [
            ("Tiket pesawat PP tim lapangan", 6 * tim, "Orang/PP", 3_500_000, False),
            ("Sewa mobil operasional 4WD (2 per tim)", 2 * hari * tim, "Unit-hari", 2_000_000, False),
            ("Sewa perahu/transportasi air lokal", hari * tim, "Unit-hari", 1_000_000, False),
            ("Kargo baterai UAV (2 set per lokasi)", 2 * tim, "Set", 15_000_000, False)]),
        ("C. AKOMODASI DAN KONSUMSI", [
            ("Uang harian dan konsumsi personel", 6 * hari * tim, "OH", 350_000, False),
            ("Penginapan/basecamp (3 kamar per tim)", 3 * hari * tim, "Kamar-malam", 600_000, False)]),
        ("D. PERALATAN DAN OPERASIONAL SURVEI", [
            ("Sewa DJI M350 RTK + Zenmuse L2", 2 * hari * tim, "Unit-hari", 5_000_000, False),
            ("Sewa GNSS RTK dan alat hidrologi", 2 * hari * tim, "Set-hari", 1_500_000, False),
            ("Bor gambut dan alat ukur muka air/penampang kanal", tim, "Paket", 7_500_000, True)]),
        ("E. PENGOLAHAN DAN KALIBRASI", [
            ("Pengolahan point cloud, DTM, validasi RTK", 750, "km²", 400_000, True),
            ("Model koreksi DEM gabungan dan penerapan ke 337 KHG", 1, "Paket", 150_000_000, True),
            ("Penyimpanan dan cadangan data (NAS/cloud 2 tahun)", 1, "Paket", 40_000_000, True)]),
        ("F. KOORDINASI DAN PELAPORAN", [
            ("Izin terbang dan koordinasi daerah", tim, "Lokasi", 10_000_000, True),
            ("Lokakarya hasil", 1, "Kegiatan", 75_000_000, True),
            ("Laporan dan dokumentasi", 1, "Paket", 25_000_000, True)]),
    ]
    rows, bold, shd, n, tot = [], [], [], 0, 0
    for grp, items in R:
        rows.append(["", grp, "", "", "", ""]); shd.append(len(rows) - 1); bold.append(len(rows) - 1)
        sub = 0
        for it, vol, sat, pr, new in items:
            n += 1; j = vol * pr; sub += j
            rows.append([str(n), it + (" *" if new else ""), idn(vol), sat, rp(pr), rp(j)])
        rows.append(["", f"Subtotal {grp[0]}", "", "", "", rp(sub)]); bold.append(len(rows) - 1)
        tot += sub
    cont = round(tot * 0.10)
    rows.append(["", "Jumlah A–F", "", "", "", rp(tot)]); bold.append(len(rows) - 1)
    rows.append(["", "G. Biaya tak terduga (10%)", "", "", "", rp(cont)]); bold.append(len(rows) - 1)
    rows.append(["", "TOTAL ANGGARAN", "", "", "", rp(tot + cont)]); bold.append(len(rows) - 1); shd.append(len(rows) - 1)
    d.add_heading("1. Rencana Anggaran Biaya (RAB)", 2)
    T(["No", "Komponen biaya", "Volume", "Satuan", "Harga satuan (Rp)", "Jumlah (Rp)"], rows, [1.0, 6.6, 1.6, 2.2, 2.6, 2.6],
      size=8.5, bold_rows=bold, shade_rows=shd, align_right=(2, 4, 5))
    sisa = 5_000_000_000 - (tot + cont)
    P(f"Total Rp {rp(tot + cont)}, atau sekitar Rp {idn((tot + cont) / 1e9, 2)} miliar dari pagu sekitar Rp 5 miliar. Sisa sekitar Rp "
      f"{idn(sisa / 1e9, 2)} miliar dapat dipakai untuk biaya manajemen institusi dan pajak sesuai ketentuan, atau untuk menambah hari "
      "terbang (setiap tambahan 1 hari lapangan untuk kelima tim sekitar Rp 150 juta, belum termasuk pengolahan).", size=10)
    P("Harga belum termasuk PPN dan biaya manajemen institusi.", size=10, italic=True)
    d.core_properties.author = "Tim GIS RE-PEAT, Departemen Teknik Geodesi UGM"
    d.core_properties.title = "Proposal Teknis dan Finansial UAV LiDAR – Tahap Perluasan 5 KHG"
    d.save(OUT)
    print(OUT, "total", rp(tot + cont), "sisa", rp(sisa))


if __name__ == "__main__":
    build()
