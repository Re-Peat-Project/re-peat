"""Presentation of the 337-KHG output: method, the two block types, blocks outside the KHG, results, forest area against APL.

  python build_slides.py              # Bahasa Indonesia (KLH):  <KLH>/Paparan_337_KHG_RE-PEAT.pptx
  python build_slides.py --lang en    # English (World Bank):     <KLH>/Presentation_337_KHG_RE-PEAT_EN.pptx

Run after ../figures.py and figures_slides.py (and, for English, both with --lang en, and ../diagrams/translate_en.py).
<KLH> is the forest-area package folder of _paths.py. Theme as the report (RE-PEAT launch: Plus Jakarta Sans, ink #0d2621,
teal #1f8a7a). Numbers from ../figures/angka.json, the forest-area table kawasan_337KHG_long.csv and the package GeoPackage.
Layout, wording and emphasis of the Indonesian deck follow the owner's edits of 1 Dec 2026 (font sizes, bold spans, positions).
Text markup: **bold** spans, \v a line break inside a paragraph.
Budget totals include revegetation and pumps, which are outside Perdirjen PPKL P.16/2022: every slide quoting a total says so.
"""
import json
import os
import re
import sys

import pandas as pd
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt

HERE = os.path.dirname(os.path.abspath(__file__))
REP = os.path.dirname(HERE)
sys.path.insert(0, os.path.dirname(REP))
from _paths import PKG_GPKG, KLH  # noqa: E402

EN = "--lang" in sys.argv and sys.argv[sys.argv.index("--lang") + 1] == "en"
tr = lambda i, e: e if EN else i
sub = "en" if EN else ""
FIG, FIG2, DIA, ASSET = (os.path.join(REP, "figures", sub), os.path.join(HERE, "figures", sub), os.path.join(REP, "diagrams"),
                         os.path.join(REP, "assets"))
dia = lambda n: os.path.join(DIA, n + ("_en" if EN else "") + ".png")
KDIR = KLH
OUT = KDIR + tr("Paparan_337_KHG_RE-PEAT.pptx", "Presentation_337_KHG_RE-PEAT_EN.pptx")
FONT = "Plus Jakarta Sans"
INK, TEAL, TEAL_D, LIGHT, MUTED, ORANGE, RED = (RGBColor(0x0d, 0x26, 0x21), RGBColor(0x1f, 0x8a, 0x7a), RGBColor(0x00, 0x59, 0x4f),
                                                RGBColor(0xf3, 0xf5, 0xf4), RGBColor(0x4b, 0x5e, 0x59), RGBColor(0xf4, 0x89, 0x2a),
                                                RGBColor(0xe0, 0x47, 0x5b))
GREEN = RGBColor(0x27, 0xa0, 0x6b)
WHITE = RGBColor(255, 255, 255)
idn = ((lambda v, nd=0: f"{v:,.{nd}f}") if EN else
       (lambda v, nd=0: f"{v:,.{nd}f}".replace(",", "#").replace(".", ",").replace("#", ".")))
trn = lambda miliar, nd=1: tr(f"Rp {idn(miliar / 1000, nd)} T", f"IDR {idn(miliar / 1000, nd)} trillion")
bln = lambda miliar, nd=1: tr(f"Rp {idn(miliar, nd)} miliar", f"IDR {idn(miliar, nd)} billion")
mha = lambda ha: tr(f"{idn(ha / 1e6, 1)} juta ha", f"{idn(ha / 1e6, 1)} million ha")

N = json.load(open(os.path.join(REP, "figures", "angka.json"), encoding="utf-8"))
L = pd.read_csv(KDIR + "kawasan_337KHG_long.csv", dtype={"khg_code": str})
ST = L.groupby("status")[["luas_ha", "sekat_terhitung", "sekat_perkiraan", "anggaran_miliar"]].sum()
KEL = L.groupby("kelompok")[["luas_ha", "sekat_terhitung", "sekat_perkiraan", "anggaran_miliar"]].sum()
TOT = ST.sum()
pct = lambda s, c: ST.at[s, c] / TOT[c] * 100
sh = L.groupby(["khg_code", "status"]).luas_ha.sum().unstack().fillna(0)
shk = sh["Kawasan hutan"] / sh.sum(axis=1)
NB = {"<10": int((shk < .1).sum()), "10-50": int(((shk >= .1) & (shk < .5)).sum()), "50-90": int(((shk >= .5) & (shk <= .9)).sum()),
      ">90": int((shk > .9).sum())}
import pyogrio  # noqa: E402
_k = pyogrio.read_dataframe(PKG_GPKG, layer="khg_337", read_geometry=False)
U = _k[~_k.kategori_akhir.str.startswith("Selesai")].copy()
U["sebab"] = ["Kendala data" if "Kendala" in k else "Hanya kanal tersier" if str(a).startswith("hanya kanal tersier") else "Tidak ada kanal"
              for k, a in zip(U.kategori_akhir, U.alasan)]
UB = U.groupby("sebab").agg(n=("khg_code", "size"), ha=("luas_ha", "sum"))
WAL = _k[_k.khg_code == "92.01.49"].iloc[0]
ALL_OUT = _k[_k.alasan.astype(str).str.contains("di luar batas KHG")]          # every designed block beyond the boundary
EXM = L[L.khg_code == "15.05-07-10.01"].groupby("status")[["luas_ha", "sekat_terhitung", "sekat_perkiraan", "anggaran_miliar"]].sum()
OX = pyogrio.read_dataframe(KDIR + "RE-PEAT_337KHG_spasial_kawasan_hutan.gpkg", layer="sekat_di_luar_khg", read_geometry=False)
OUT_STD = N["komponen"]["biaya_revegetasi_miliar"] + N["komponen"]["biaya_pompa_miliar"]   # outside the cost standard
IN_STD = N["anggaran"] - OUT_STD
LBL_OUT = tr("estimasi tambahan, di luar standar", "outside the cost standard")
BUDGET_NOTE = tr(f"* Anggaran termasuk revegetasi dan pompa: {LBL_OUT}", f"* Budgets include revegetation and pumps, {LBL_OUT}")

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
SW, SH = 13.333, 7.5


def runs(para, t, size, bold, color):
    """Add runs for one paragraph: **…** spans are bold, \\v is a line break."""
    for k, seg in enumerate(re.split(r"(\*\*.*?\*\*)", t)):
        if not seg:
            continue
        b = bold or (seg.startswith("**") and seg.endswith("**"))
        seg = seg[2:-2] if seg.startswith("**") and seg.endswith("**") else seg
        for j, piece in enumerate(seg.split("\v")):
            if j:
                para.add_line_break()
            if piece:
                r = para.add_run()
                r.text = piece
                f = r.font
                f.name, f.size, f.bold = FONT, Pt(size), b
                f.color.rgb = color


def text(slide, x, y, w, h, paras, size=16, color=INK, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, spacing=6):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.05)
    for i, p in enumerate(paras if isinstance(paras, list) else [paras]):
        if isinstance(p, str):
            p = {"t": p}
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = align
        para.space_after = Pt(p.get("after", spacing))
        runs(para, ("•  " if p.get("bullet", False) else "") + p["t"], p.get("size", size), p.get("bold", bold), p.get("color", color))
    return tb


def rect(slide, x, y, w, h, fill, line=None, shape=MSO_SHAPE.RECTANGLE):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
    s.shadow.inherit = False
    return s


def picture(slide, path, x, y, w, h):
    """Fit the picture inside the box, keeping its aspect, centred."""
    iw, ih = Image.open(path).size
    sc = min(w / iw, h / ih)
    pw, ph = iw * sc, ih * sc
    return slide.shapes.add_picture(path, Inches(x + (w - pw) / 2), Inches(y + (h - ph) / 2), Inches(pw), Inches(ph))


def page(title, kicker=None, notes=None, budget=False):
    """budget=True: the slide quotes a budget total, so the footer says what it includes."""
    s = prs.slides.add_slide(BLANK)
    rect(s, 0, 0, 0.18, SH, TEAL)
    if kicker:
        text(s, 0.55, 0.32, 11, 0.35, kicker.upper(), size=11, color=TEAL, bold=True)
    text(s, 0.55, 0.6, 12.2, 0.8, title, size=26, bold=True)
    rect(s, 0.55, 1.38, 1.2, 0.05, TEAL)
    n = len(prs.slides)
    text(s, 0.55, 7.05, 5.6 if budget else 9, 0.3, tr("RE-PEAT · Departemen Teknik Geodesi UGM · KLH/BPLH · didukung Bank Dunia",
                                                      "RE-PEAT · Geodetic Engineering, UGM · KLH/BPLH · supported by the World Bank"),
         size=9, color=MUTED)
    if budget:
        text(s, 6.2, 7.05, 5.9, 0.3, BUDGET_NOTE, size=9, color=MUTED, align=PP_ALIGN.RIGHT)
    text(s, 12.2, 7.05, 0.8, 0.3, str(n), size=9, color=MUTED, align=PP_ALIGN.RIGHT)
    if notes:
        s.notes_slide.notes_text_frame.text = notes
    return s


def bullets(slide, x, y, w, h, items, size=15):
    return text(slide, x, y, w, h, [{"t": i, "bullet": True} if isinstance(i, str) else i for i in items], size=size, spacing=10)


# 1 ---------------------------------------------------------------------------------------------------------------- cover
s = prs.slides.add_slide(BLANK)
rect(s, 0, 0, SW, SH, INK)
rect(s, 0, 5.55, SW, 1.95, WHITE)
rect(s, 0.8, 1.2, 1.4, 0.07, TEAL)
text(s, 0.8, 1.45, 11.5, 1.4, tr("Pembasahan dan Pemulihan Gambut di 337 KHG Prioritas",
                                 "Peatland Rewetting and Restoration in 337 Priority KHG"), size=38, color=WHITE, bold=True)
text(s, 0.8, 2.95, 11.5, 0.9, tr("Metode perhitungan, dua jenis sekat kanal, anggaran, dan sebarannya di kawasan hutan dan APL",
                                 "KHG (peat hydrological units): method, two types of canal block, budget, and their distribution "
                                 "across state forest area and APL"),
     size=20, color=RGBColor(0xcf, 0xe8, 0xe2))
text(s, 0.8, 4.3, 11, 0.5, tr("Tim RE-PEAT · Departemen Teknik Geodesi, Universitas Gadjah Mada · Desember 2026",
                              "RE-PEAT team · Department of Geodetic Engineering, Universitas Gadjah Mada · December 2026"), size=14,
     color=RGBColor(0xb9, 0xc7, 0xc3))
picture(s, os.path.join(ASSET, "klh-bplh.png"), 0.8, 5.8, 1.4, 1.4)
picture(s, os.path.join(ASSET, "ugm-horizontal.png"), 2.5, 5.85, 4.2, 1.3)
text(s, 8.2, 6.05, 1.6, 0.4, tr("Didukung oleh", "Supported by"), size=12, color=MUTED)
picture(s, os.path.join(ASSET, "world-bank.png"), 9.8, 5.95, 2.8, 0.65)
s.notes_slide.notes_text_frame.text = tr(
    "Paparan ini merangkum hasil analisis RE-PEAT untuk 337 KHG prioritas KLH: cara menghitung, dua jenis sekat kanal, anggaran, dan "
    "pemisahan menurut kawasan hutan dan APL.",
    "This presentation summarises the RE-PEAT analysis of KLH's 337 priority KHG (Kesatuan Hidrologis Gambut, peat hydrological "
    "units): the method, the two types of canal block, the budget, and the split between state forest area (kawasan hutan) and APL "
    "(Areal Penggunaan Lain, land outside the state forest area).")

# 2 ---------------------------------------------------------------------------------------------------------------- key numbers
s = page(tr("Angka utama", "Key figures"), tr("Ringkasan", "Summary"),
         tr(f"Semua angka dari rekap 337 KHG. Sekat dan anggaran untuk {N['n_kat']['1']} KHG yang selesai dengan desain sekat dan "
            f"anggaran. Revegetasi ({trn(N['komponen']['biaya_revegetasi_miliar'], 2)}) dan pompa ({bln(N['komponen']['biaya_pompa_miliar'])}) "
            f"tidak tercakup Perdirjen PPKL P.16/2022: {LBL_OUT}.",
            f"All figures from the 337-KHG recap. Blocks and budget for the {N['n_kat']['1']} KHG finished with a block design and "
            f"budget. Revegetation ({trn(N['komponen']['biaya_revegetasi_miliar'], 2)}) and pumps ({bln(N['komponen']['biaya_pompa_miliar'])}) "
            f"are not covered by the KLH cost standard Perdirjen PPKL P.16/2022: {LBL_OUT}."))
tiles = [
    ("337 KHG", tr(f"{mha(N['luas_ha'])} dianalisis dari model elevasi sampai desain intervensi",
                   f"{mha(N['luas_ha'])} analysed, from elevation model to intervention design"), TEAL_D),
    (f"{N['n_kat']['1']} KHG", tr(f"selesai dengan desain sekat dan anggaran ({mha(N['luas_kat']['1'])})",
                                  f"finished with block design and budget ({mha(N['luas_kat']['1'])})"), TEAL),
    (idn(N["sekat_terhitung"]), tr("sekat **terhitung**: lokasi dari model desain sekat, di sub-KHG yang didesain rinci",
                                   "**computed** blocks: located by the block design model, in sub-KHG designed in detail"), RED),
    (idn(N["sekat_perkiraan"]), tr("sekat **perkiraan**: aturan kebutuhan sekat Infrastruktur Pembasahan Gambut per kanal, lokasi indikatif",
                                   "**estimated** blocks: Peat Rewetting Infrastructure (IPG) block rule per canal, indicative locations"),
     ORANGE),
    (trn(N["anggaran"]), tr(f"anggaran nilai tengah (rentang Rp {idn(N['anggaran_low'] / 1000, 1)}–{idn(N['anggaran_high'] / 1000, 1)} T), batas bawah; "
                            f"termasuk {trn(OUT_STD)} revegetasi dan pompa, {LBL_OUT}",
                            f"central budget (range {idn(N['anggaran_low'] / 1000, 1)}–{idn(N['anggaran_high'] / 1000, 1)} trillion), "
                            f"a lower bound; includes {trn(OUT_STD)} for revegetation and pumps, {LBL_OUT}"), INK),
    (f"{idn(pct('Kawasan hutan', 'luas_ha'))}% | {idn(pct('APL', 'anggaran_miliar'))}%",
     tr("luas KHG di kawasan hutan | anggaran yang dialokasikan di APL", "KHG area in state forest area | budget allocated to APL"),
     RGBColor(0x5f, 0xb3, 0xa3)),
]
for i, (big, small, col) in enumerate(tiles):
    x, y = 0.55 + (i % 3) * 4.15, 1.85 + (i // 3) * 2.5
    rect(s, x, y, 3.9, 2.25, LIGHT)
    rect(s, x, y, 0.09, 2.25, col)
    text(s, x + 0.3, y + 0.25, 3.5, 0.8, big, size=34 if len(big) < 14 else 26, bold=True, color=col)
    text(s, x + 0.3, y + 1.1, 3.45, 1.1, small, size=13 if len(small) < 120 else 12, color=MUTED)

# 3 ---------------------------------------------------------------------------------------------------------------- workflow
s = page(tr("Alur kerja per KHG", "Workflow per KHG"), tr("Metode", "Method"),
         tr("Langkah yang sama dijalankan untuk setiap KHG. Hasil tiap langkah tersimpan dan dapat diulang dengan pengaturan berbeda.",
            "The same steps run for every KHG. The output of each step is stored and can be rerun with different settings."))
picture(s, dia("alur_kerja"), 0.55, 1.75, 12.2, 3.3)
bullets(s, 0.75, 5.2, 12, 1.7, [
    tr("Satu rangkaian yang sama untuk semua KHG; pengaturan dapat disesuaikan dengan kondisi tiap KHG.",
       "One chain for all KHG; settings can be adjusted to the conditions of each KHG."),
    tr("Masukan nasional: peta KHG dan kanal KLH, sekat yang sudah ada (BRG/BRGM), model elevasi, curah hujan CHIRPS, "
       "evapotranspirasi MOD16/WaPOR, izin, kebakaran, kedalaman gambut.",
       "National inputs: KLH maps of KHG and canals, existing blocks (BRG/BRGM), elevation models, CHIRPS rainfall, "
       "MOD16/WaPOR evapotranspiration, licences, fire, peat depth."),
], size=14)

# 4 ---------------------------------------------------------------------------------------------------------------- DEM
r = N["dem"]["rmse_lintasan_m"]
s = page(tr("Model elevasi: dasar letak sekat", "Elevation model: the basis of block placement"), tr("Metode · langkah 1", "Method · step 1"),
         tr("Letak sekat ditentukan oleh beda tinggi muka tanah sepanjang kanal, jadi model elevasi harus mewakili permukaan tanah, "
            "bukan puncak vegetasi.",
            "Blocks are placed by the change in ground height along the canal, so the elevation model must represent the ground "
            "surface, not the top of the vegetation."))
picture(s, os.path.join(FIG, "dem_banding.png"), 0.45, 1.6, 7.0, 5.35)
bullets(s, 7.7, 1.8, 5.2, 5, [
    tr("Sekat dipasang menurut perubahan muka tanah 0,4 m di sepanjang kanal: kesalahan elevasi pada model yang digunakan dapat "
       "langsung menggeser letak sekat.",
       "Blocks are set at every 0.4 m change in ground level along the canal: an elevation error in the model can shift a block "
       "directly."),
    tr(f"DeltaDTM terkoreksi dipakai di {N['dem']['deltadtm']} KHG, DEMNAS di {N['dem']['demnas']} KHG, LiDAR di {N['dem']['lidar']} KHG.",
       f"Corrected DeltaDTM is used in {N['dem']['deltadtm']} KHG, DEMNAS in {N['dem']['demnas']} KHG, LiDAR in {N['dem']['lidar']} KHG."),
    tr(f"Galat terhadap LiDAR di Lokasi uji: DeltaDTM terkoreksi {idn(r['DeltaDTM terkoreksi (dipakai)'], 2)} m, "
       f"DEMNAS {idn(r['DEMNAS asli'], 2)} m.",
       f"Error against LiDAR on the test transect: corrected DeltaDTM {idn(r['DeltaDTM terkoreksi (dipakai)'], 2)} m, "
       f"original DEMNAS {idn(r['DEMNAS asli'], 2)} m."),
    tr("Koreksi menghapus pengaruh vegetasi dan bangunan dan menghaluskan permukaan.",
       "The correction removes vegetation and buildings and smooths the surface."),
], size=18)

# 5 ---------------------------------------------------------------------------------------------------------------- sub-KHG
s = page(tr("Sub-KHG dan peringkat kebutuhan", "Sub-KHG and ranking by need"), tr("Metode · langkah 2–4", "Method · steps 2–4"),
         tr("Setiap KHG dibagi menjadi sub-KHG mengikuti batas aliran dan kanal. Setiap sub-KHG dinilai menurut urgensi, dampak, "
            "kelayakan, dan risiko, lalu diberi intervensi.",
            "Each KHG is divided into sub-KHG along drainage and canal boundaries. Each sub-KHG is scored for urgency, impact, "
            "feasibility and risk, and then assigned an intervention."))
picture(s, os.path.join(FIG, "contoh_mendahara.png"), 0.45, 1.55, 6.6, 5.4)
bullets(s, 7.4, 1.06, 5.6, 4.9, [
    tr("337 KHG dibagi menjadi **4.805 sub-KHG**, satuan perencanaan intervensi.",
       "The 337 KHG are divided into **4,805 sub-KHG**, the planning units for interventions."),
    tr("Neraca air bulanan per sub-KHG: hujan (CHIRPS) dikurangi evapotranspirasi (MOD16 di 276 KHG, WaPOR di 11 KHG).",
       "Monthly water balance per sub-KHG: rainfall (CHIRPS) minus evapotranspiration (MOD16 in 276 KHG, WaPOR in 11 KHG)."),
    tr("Skor dihitung dari urgensi (kedalaman gambut, frekuensi kebakaran, kerapatan kanal), dampak, kelayakan (akses jalan dan air), "
       "dan risiko.",
       "Scores combine urgency (peat depth, fire frequency, canal density), impact, feasibility (road and water access) and risk."),
    tr("**Sub-KHG prioritas tertinggi **didesain secara rinci dengan model neraca air; sisanya dihitung dengan aturan per kanal.",
       "**The highest-priority sub-KHG** are designed in detail with the water balance model; the rest are estimated with a "
       "rule per canal."),
    tr("Contoh: KHG Sungai Mendahara – Sungai Batanghari, Jambi.", "Example: KHG Sungai Mendahara – Sungai Batanghari, Jambi."),
], size=18)

# 6 ---------------------------------------------------------------------------------------------------------------- interventions
s = page(tr("Intervensi per sub-KHG", "Interventions per sub-KHG"), tr("Metode · langkah 5", "Method · step 5"),
         tr("Intervensi ditetapkan per sub-KHG menurut fungsi gambut, keadaan kanal, dan riwayat kebakaran.",
            "Interventions are set per sub-KHG by peat ecosystem function, canal condition and fire history."))
picture(s, os.path.join(FIG2, "intervensi_subkhg.png"), 0.55, 1.65, 12.2, 4.3)
bullets(s, 0.75, 5.95, 12, 1.0, [
    tr("Penimbunan kanal di sub-KHG yang sebagian besar berfungsi lindung gambut; sekat di sub-KHG budidaya; revegetasi dan sumur bor "
       "di area yang pernah terbakar; pemantauan di sub-KHG yang masih baik.",
       "Canal backfilling in sub-KHG mostly under the peat protection function; blocks in sub-KHG under the cultivation function; "
       "revegetation and bore wells in burned areas; monitoring in sub-KHG still in good condition."),
], size=13)

# 7 ---------------------------------------------------------------------------------------------------------------- two block types
s = page(tr("Dua jenis sekat kanal", "Two types of canal block"), tr("Sekat kanal", "Canal blocks"),
         tr("Dua jenis sekat dilaporkan terpisah dan tidak dijumlahkan begitu saja dalam perencanaan lapangan: sekat terhitung siap "
            "untuk desain teknis, sekat perkiraan untuk anggaran dan perencanaan awal.",
            "The two block types are reported separately and are not simply added together in field planning: computed blocks are "
            "ready for technical design, estimated blocks serve the budget and early planning."))
picture(s, dia("dua_jenis_sekat"), 0.45, 1.6, 6.9, 5.3)
rows = ([("", "Computed blocks", "Estimated blocks"),
         ("Method", "Block design model: ground profile and canal water-level rise", "KLH block requirement rule (IPG) per canal"),
         ("Where", "Highest-priority sub-KHG designed in detail", "Other sub-KHG that need blocks"),
         ("Location", "Selected points, ready for field review", "Indicative; needs design or survey"),
         ("Number", idn(N["sekat_terhitung"]), idn(N["sekat_perkiraan"])),
         ("Used for", "Technical design and field survey", "Budget and early planning")] if EN else
        [("", "Sekat terhitung", "Sekat perkiraan"),
         ("Cara", "Model desain sekat: profil muka tanah dan kenaikan muka air kanal", "Aturan kebutuhan sekat KLH (IPG) per kanal"),
         ("Di mana", "Sub-KHG prioritas yang didesain rinci", "Sub-KHG lain yang perlu sekat"),
         ("Lokasi", "Titik terpilih, siap ditinjau lapangan", "Indikatif, perlu desain atau survei"),
         ("Jumlah", idn(N["sekat_terhitung"]), idn(N["sekat_perkiraan"])),
         ("Dipakai untuk", "Desain teknis dan survei lapangan", "Anggaran dan perencanaan awal")])
tb = s.shapes.add_table(len(rows), 3, Inches(7.55), Inches(1.75), Inches(5.4), Inches(4.6)).table
tb.columns[0].width, tb.columns[1].width, tb.columns[2].width = Inches(1.3), Inches(2.05), Inches(2.05)
for i, row in enumerate(rows):
    for j, v in enumerate(row):
        c = tb.cell(i, j)
        c.text = v or " "
        p = c.text_frame.paragraphs[0]
        p.runs[0].font.name, p.runs[0].font.size = FONT, Pt(12 if i else 13)
        p.runs[0].font.bold = i == 0 or j == 0
        c.fill.solid()
        c.fill.fore_color.rgb = (RED if j == 1 else ORANGE if j == 2 else INK) if i == 0 else (LIGHT if i % 2 else WHITE)
        p.runs[0].font.color.rgb = WHITE if i == 0 else INK

# 8 ---------------------------------------------------------------------------------------------------------------- terhitung
t = N["terhitung"]
s = page(tr("Sekat terhitung: dipilih menurut kenaikan muka air", "Computed blocks: selected by water-level rise"),
         tr("Sekat kanal · jenis 1", "Canal blocks · type 1"),
         tr(f"Contoh di KHG Mendahara: {t['usulan']} usulan sekat, {t['terpilih']} terpilih memberi {idn(t['share_kept'] * 100)}% "
            "dari seluruh kenaikan muka air yang mungkin. Sekat yang sudah ada diperhitungkan lebih dulu.",
            f"Example in KHG Mendahara: of {t['usulan']} candidate blocks, the {t['terpilih']} selected give "
            f"{idn(t['share_kept'] * 100)}% of all possible water-level rise. Existing blocks are taken into account first."))
picture(s, os.path.join(FIG, "sekat_terhitung.png"), 0.45, 1.55, 7.4, 5.4)
bullets(s, 8.31, 1.8, 4.64, 5, [
    tr("Usulan sekat di setiap titik muka tanah kanal turun 0,4 m (tinggi efektif sekat).",
       "A candidate block at every point where the canal-bank ground drops 0.4 m (the effective block height)."),
    tr("Setiap usulan dihitung: berapa panjang kanal yang muka airnya naik dan seberapa tinggi?",
       "Each candidate is evaluated: how long a stretch of canal does its water level raise, and by how much?"),
    tr("Usulan **diurutkan menurut tambahan kenaikan muka air terhitung**; pemilihan berhenti saat 90% kenaikan muka air tercapai.",
       "Candidates are **ranked by their added water-level rise**; selection stops when 90% of the rise is reached."),
    tr(f"Contoh Mendahara: {t['usulan']} usulan → {t['terpilih']} sekat terpilih.",
       f"Mendahara example: {t['usulan']} candidates → {t['terpilih']} blocks selected."),
], size=18)

# 9 ---------------------------------------------------------------------------------------------------------------- perkiraan
p_ = N["profil"]
s = page(tr("Sekat perkiraan: aturan kebutuhan sekat per kanal", "Estimated blocks: block requirement rule per canal"),
         tr("Sekat kanal · jenis 2", "Canal blocks · type 2"),
         tr("Aturan IPG KLH diterapkan per kanal pada sub-KHG yang tidak didesain rinci. Kemiringan kanal diambil dari model elevasi "
            "yang dihaluskan sepanjang 1 km agar riak kecil permukaan tidak menambah sekat.",
            "KLH's IPG rule (Infrastruktur Pembasahan Gambut, peat rewetting infrastructure) is applied per canal in the sub-KHG not "
            "designed in detail. Canal slope is taken from the elevation model smoothed over 1 km, so that small surface ripples do "
            "not add blocks."))
picture(s, os.path.join(FIG, "profil_kaskade.png"), 0.3, 2.19, 8.44, 3.75)
bullets(s, 8.86, 1.8, 4.09, 5, [
    tr("Satu sekat setiap muka tanah di sepanjang kanal turun 0,4 m.", "One block wherever the ground along the canal drops 0.4 m."),
    tr("Pada kanal datar, jarak paling jauh tiap 2 km.", "On flat canals, at most 2 km apart."),
    tr("Ditambah satu sekat di titik terendah (outlet) tiap jaringan kanal.",
       "Plus one block at the lowest point (outlet) of each canal network."),
    tr("Sekat yang sudah ada dikurangkan.", "Existing blocks are subtracted."),
    tr(f"Contoh: kanal primer {idn(p_['panjang_km'], 1)} km di Mendahara memerlukan {p_['n_sekat']} sekat.",
       f"Example: a {idn(p_['panjang_km'], 1)} km primary canal in Mendahara needs {p_['n_sekat']} blocks."),
], size=20)

# 9b --------------------------------------------------------------------------------------------------------------- outside the KHG
nb = int((OX.kelas == "di KHG tetangga").sum())
na = int((OX.kelas == "di luar semua KHG").sum())
nl = len(OX) - nb - na                      # in a KHG outside the 337, or on the edge of its own KHG (outline difference)
zero = ALL_OUT.iloc[0] if len(ALL_OUT) else None
s = page(tr("Usulan sekat di luar batas KHG", "Proposed blocks outside the KHG boundary"),
         tr("Sekat kanal · di luar KHG", "Canal blocks · outside the KHG"),
         tr(f"Model desain sekat menelusuri kanal sampai 600 m di luar sub-KHG, agar kanal yang melintasi batas KHG tidak terputus. "
            f"Usulan sekat yang jatuh di luar batas KHG-nya ({idn(len(OX))} titik di {OX.khg_code.nunique()} KHG) disisihkan sebelum "
            f"pemilihan sekat dan tidak masuk jumlah {idn(N['sekat_terhitung'])} sekat terhitung dan anggaran. {nb} berada di KHG tetangga "
            f"yang memiliki desain sendiri; {na} di luar semua KHG. Lokasinya ada di lapisan sekat_di_luar_khg pada GeoPackage.",
            f"The block design model follows canals up to 600 m beyond the sub-KHG, so that canals crossing a KHG boundary are not "
            f"cut. Proposed blocks that fall outside their own KHG ({idn(len(OX))} points in {OX.khg_code.nunique()} KHG) are set "
            f"apart before the selection and are not part of the {idn(N['sekat_terhitung'])} computed blocks or the budget. {nb} lie in a neighbouring KHG that has its own design; {na} "
            f"lie outside every KHG. Their locations are in the GeoPackage layer sekat_di_luar_khg."))
picture(s, os.path.join(FIG2, "luar_khg.png"), 0.35, 1.5, 9.1, 4.7)
items = [
    tr("Kanal ditelusuri sampai 600 m di luar batas, agar kanal yang melintasi batas tidak terputus.",
       "Canals are followed up to 600 m beyond the boundary, so canals that cross it are not cut."),
    tr(f"**{idn(len(OX))} usulan sekat** jatuh di luar batas KHG-nya ({OX.khg_code.nunique()} KHG): {nb} di KHG tetangga, {na} di luar "
       f"semua KHG" + (f", {nl} lainnya di tepi batas." if nl else "."),
       f"**{idn(len(OX))} proposed blocks** fall outside their own KHG ({OX.khg_code.nunique()} KHG): {nb} in a neighbouring KHG, {na} "
       f"outside every KHG" + (f", {nl} other{'' if nl == 1 else 's'} at the edge." if nl else ".")),
    tr("Disisihkan sebelum pemilihan sekat; tidak masuk jumlah sekat dan anggaran.",
       "Set apart before the selection; not counted in the block totals or the budget."),
]
if zero is not None:
    items.append(tr(f"KHG {zero.khg_nama}: semua usulan sekat di luar batas; tidak ada sekat yang perlu dibangun.",
                    f"KHG {zero.khg_nama}: every proposed block lies outside the boundary; no block to build."))
bullets(s, 9.6, 1.75, 3.45, 5.1, items, size=15)
text(s, 0.55, 6.3, 8.8, 0.5, tr(f"Jarak dari batas: median {idn(OX.jarak_dari_khg_m.median())} m, paling jauh "
                                 f"{idn(OX.jarak_dari_khg_m.max())} m. Lokasi: lapisan sekat_di_luar_khg pada GeoPackage.",
                                 f"Distance from the boundary: median {idn(OX.jarak_dari_khg_m.median())} m, at most "
                                 f"{idn(OX.jarak_dari_khg_m.max())} m. Locations: GeoPackage layer sekat_di_luar_khg."),
     size=12, color=MUTED)

# 10 --------------------------------------------------------------------------------------------------------------- example KHG
c2 = N["62.01.05"]
s = page(tr("Contoh hasil: KHG Sungai Kumai – Sungai Sekonyer", "Example result: KHG Sungai Kumai – Sungai Sekonyer"),
         tr("Hasil per KHG", "Result per KHG"),
         tr("Satu KHG kecil di Kalimantan Tengah sebagai contoh peta hasil: kedua jenis sekat, sekat yang sudah ada, dan prioritas sub-KHG.",
            "A small KHG in Central Kalimantan as an example of the result maps: both block types, existing blocks and sub-KHG "
            "priority."), budget=True)
picture(s, os.path.join(FIG, "contoh_kumai.png"), 0.45, 1.55, 8.4, 5.4)
bullets(s, 9.0, 1.8, 4.0, 5, [
    tr(f"Luas {idn(c2['Luas (ha)'])} ha, {N['contoh2']['n_sub']} sub-KHG, {N['contoh2']['n_rinci']} diantaranya didesain rinci "
       "sebagai prioritas.",
       f"Area {idn(c2['Luas (ha)'])} ha, {N['contoh2']['n_sub']} sub-KHG, {N['contoh2']['n_rinci']} of them designed in detail as "
       "priority."),
    tr(f"hasil: **{idn(c2['sekat_terhitung'])} sekat terhitung** dan **{idn(c2['sekat_perkiraan'])} sekat perkiraan**.",
       f"Result: **{idn(c2['sekat_terhitung'])} computed blocks** and **{idn(c2['sekat_perkiraan'])} estimated blocks**."),
    tr(f"{N['contoh2']['eksisting']} sekat yang sudah ada turut  diperhitungkan.",
       f"{N['contoh2']['eksisting']} existing blocks are taken into account."),
    tr(f"Total anggaran {bln(c2['anggaran_miliar'])}*.", f"Total budget {bln(c2['anggaran_miliar'])}*."),
], size=20)

# 11 --------------------------------------------------------------------------------------------------------------- national
k = N["n_kat"]
s = page(tr("Hasil nasional 337 KHG", "National result, 337 KHG"), tr("Hasil", "Result"),
         tr(f"336 dari 337 KHG memiliki hasil akhir. {k['3']} KHG tidak dapat didesain karena peta kanal tidak memuat kanal primer atau "
            "sekunder.",
            f"336 of the 337 KHG have a final result. {k['3']} KHG could not be designed because the canal map holds no primary or "
            "secondary canal."))
picture(s, os.path.join(FIG, "peta_nasional.png"), 0.45, 1.55, 8.6, 5.3)
bullets(s, 9.2, 1.8, 3.8, 5, [
    {"t": tr(f"{k['1']} KHG: desain sekat dan anggaran", f"{k['1']} KHG: block design and budget"), "bullet": True, "color": TEAL_D,
     "bold": True},
    tr(f"{k['2']} KHG: selesai, tidak ada sekat yang perlu dibangun", f"{k['2']} KHG: finished, no blocks to build"),
    tr(f"{k['3']} KHG: tanpa kanal primer/sekunder; usulan non-sekat (revegetasi, pencegahan kebakaran)",
       f"{k['3']} KHG: no primary/secondary canals; non-block proposals (revegetation, fire prevention)"),
    tr(f"{k['5']} KHG: kendala data (KHG sangat kecil)", f"{k['5']} KHG: data constraint (very small KHG)"),
], size=18)

# 11b -------------------------------------------------------------------------------------------------------------- unprocessed
s = page(tr("50 KHG tanpa desain sekat: mengapa?", "50 KHG without a block design: why?"),
         tr("Hasil · KHG yang tidak didesain", "Result · KHG not designed"),
         tr("Desain sekat memerlukan kanal primer atau sekunder pada peta kanal nasional KLH. KHG tanpa kanal tersebut tidak "
            "memerlukan sekat; tahap lain (model elevasi, sub-KHG, neraca air, prioritas) tetap dijalankan bila memungkinkan.",
            "A block design needs primary or secondary canals on KLH's national canal map. KHG without them need no blocks; the other "
            "steps (elevation model, sub-KHG, water balance, priority) still run where possible."))
picture(s, os.path.join(FIG2, "tanpa_kanal_peta.png"), 0.45, 1.55, 8.3, 4.0)
bullets(s, 8.95, 1.75, 3.93, 5.2, [
    {"t": tr(f"Tidak ada kanal: {UB.at['Tidak ada kanal', 'n']} KHG ({idn(UB.at['Tidak ada kanal', 'ha'])} ha)",
             f"No canals: {UB.at['Tidak ada kanal', 'n']} KHG ({idn(UB.at['Tidak ada kanal', 'ha'])} ha)"), "bullet": True,
     "bold": True, "color": TEAL_D, "size": 16},
    {"t": tr("Hutan rawa gambut utuh, pulau kecil, atau rawa danau. Tidak ada yang perlu disekat; usulan: perlindungan, pencegahan "
             "kebakaran, pemantauan.",
             "Intact peat swamp forest, small islands or lake swamps. Nothing to block; proposed: protection, fire prevention, "
             "monitoring."), "size": 14, "color": MUTED},
    {"t": tr(f"Hanya kanal tersier: {UB.at['Hanya kanal tersier', 'n']} KHG ({idn(UB.at['Hanya kanal tersier', 'ha'])} ha)",
             f"Tertiary canals only: {UB.at['Hanya kanal tersier', 'n']} KHG ({idn(UB.at['Hanya kanal tersier', 'ha'])} ha)"),
     "bullet": True, "bold": True, "color": RGBColor(0x3b, 0x9b, 0xd6), "size": 16},
    {"t": tr("Parit kecil tanpa kanal induk. Aturan sekat KLH tidak berlaku; pilihan: sekat sederhana atau penimbunan oleh "
             "masyarakat, setelah dicek lapangan.",
             "Small ditches without a main canal. KLH's block rule does not apply; options: simple blocks or backfilling by the "
             "community, after a field check."), "size": 14, "color": MUTED},
    {"t": tr(f"Kendala data: 1 KHG ({idn(WAL.luas_ha)} ha)", f"Data constraint: 1 KHG ({idn(WAL.luas_ha)} ha)"), "bullet": True,
     "bold": True, "color": RED, "size": 16},
    {"t": tr("Sungai Walal, Papua Barat Daya: lihat contoh D pada slide berikut.",
             "Sungai Walal, Papua Barat Daya: see example D on the next slide."), "size": 14, "color": MUTED},
], size=14)
bullets(s, 0.75, 5.75, 8.0, 1.2, [
    tr("Peta kanal nasional tidak sepenuhnya lengkap: KHG yang belum dapat diproses ini perlu dicek dengan citra satelit terbaru",
       "The national canal map is not complete: these KHG need a check against recent satellite imagery"),
], size=13)

# 11c -------------------------------------------------------------------------------------------------------------- imagery
s = page(tr("Contoh KHG tanpa desain sekat pada citra satelit", "KHG without a block design on satellite imagery"),
         tr("Hasil · KHG yang tidak didesain", "Result · KHG not designed"),
         tr("Garis merah: batas KHG. Garis kuning/oranye/biru: kanal primer/sekunder/tersier dari peta kanal nasional. "
            "Kanal di luar batas KHG ditampilkan sebagai pembanding.",
            "Red line: KHG boundary. Yellow/orange/blue lines: primary/secondary/tertiary canals of the national canal map. "
            "Canals outside the KHG boundary are shown for comparison."))
picture(s, os.path.join(FIG2, "tanpa_kanal_contoh.png"), 0.4, 1.5, 12.5, 4.25)
bullets(s, 0.6, 5.8, 6.1, 1.2, [
    {"t": tr("A. Hutan rawa gambut dan danau; kanal terdekat di perkebunan di luar KHG.  B. Pulau kecil berhutan rapat, tanpa kanal.",
             "A. Peat swamp forest and lakes; the nearest canals are in plantations outside the KHG.  B. Small, densely forested "
             "island without canals."), "bullet": True},
    {"t": tr("C. Jaringan parit tersier 195 km tanpa kanal primer/sekunder.",
             "C. 195 km network of tertiary ditches without primary/secondary canals."), "bullet": True},
], size=tr(14, 12))
bullets(s, 6.85, 5.8, 6.2, 1.2, [
    {"t": tr(f"D. Kendala data: KHG sangat kecil dan sempit ({idn(WAL.luas_ha)} ha), kanal primer {idn(WAL.kanal_primer_km, 1)} km "
             f"dan sekunder {idn(WAL.kanal_sekunder_km, 1)} km di sepanjang jalan. Pengolahan tidak menghasilkan keluaran sejak tahap "
             "model elevasi; terlalu kecil untuk dibagi menjadi sub-KHG. Sekat dapat ditetapkan langsung dari survei lapangan.",
             f"D. Data constraint: a very small, narrow KHG ({idn(WAL.luas_ha)} ha), with {idn(WAL.kanal_primer_km, 1)} km of primary "
             f"and {idn(WAL.kanal_sekunder_km, 1)} km of secondary canal along a road. Processing gave no output from the elevation "
             "model step on; too small to divide into sub-KHG. Blocks can be set directly from a field survey."),
     "bullet": True},
], size=12)

# 12 --------------------------------------------------------------------------------------------------------------- types
tp = N["tipe"]
s = page(tr("Hasil menurut tipe prioritas nasional", "Result by national priority type"), tr("Hasil", "Result"),
         tr("Tipe A–E dari analisis prioritas nasional. Tipe B (koordinasi multipihak) memuat sebagian besar sekat dan anggaran karena "
            "jaringan kanalnya rapat dan banyak berada di areal izin.",
            "Types A–E come from the national priority analysis. Type B (multi-stakeholder coordination) holds most blocks and budget "
            "because its canal networks are dense and many lie in licence areas."), budget=True)
picture(s, os.path.join(FIG, "tipe_nasional.png"), 0.45, 1.6, 12.4, 4.0)
bullets(s, 0.75, 5.75, 12, 1.2, [
    tr(f"Tipe B: {tp['B']['n']} KHG, {idn(tp['B']['sekat'])} sekat, {trn(tp['B']['anggaran'])}* "
       f"({idn(tp['B']['anggaran'] / N['anggaran'] * 100)}% anggaran). Tipe A (aksi cepat): {tp['A']['n']} KHG, "
       f"{bln(tp['A']['anggaran'], 0)}*.",
       f"Type B: {tp['B']['n']} KHG, {idn(tp['B']['sekat'])} blocks, {trn(tp['B']['anggaran'])}* "
       f"({idn(tp['B']['anggaran'] / N['anggaran'] * 100)}% of the budget). Type A (rapid action): {tp['A']['n']} KHG, "
       f"{bln(tp['A']['anggaran'], 0)}*."),
], size=14)

# 13 --------------------------------------------------------------------------------------------------------------- budget
s = page(tr("Anggaran menurut komponen", "Budget by component"), tr("Anggaran", "Budget"),
         tr("Harga satuan sekat, penimbunan kanal, dan sumur bor mengikuti Perdirjen PPKL P.16/2022. Revegetasi (kajian biaya BRG) dan "
            f"pompa tidak tercakup standar itu: {LBL_OUT}. Belum mencakup pemeliharaan, pendampingan masyarakat, pemantauan, "
            "mobilisasi, dan penyesuaian harga sejak 2022.",
            "Unit prices of blocks, canal backfilling and bore wells follow the KLH cost standard Perdirjen PPKL P.16/2022. "
            f"Revegetation (BRG cost study) and pumps are not covered by that standard: {LBL_OUT}. Not included: maintenance, "
            "community facilitation, monitoring, mobilisation, and price changes since 2022."))
picture(s, os.path.join(FIG, "anggaran_komponen.png"), 0.44, 2.41, 8.0, 2.96)
bullets(s, 8.7, 1.8, 4.05, 5, [
    tr(f"Nilai tengah {trn(N['anggaran'], 2)} untuk {N['n_kat']['1']} KHG; rentang Rp {idn(N['anggaran_low'] / 1000, 1)}–"
       f"{idn(N['anggaran_high'] / 1000, 1)} T.",
       f"Central value {trn(N['anggaran'], 2)} for {N['n_kat']['1']} KHG; range {idn(N['anggaran_low'] / 1000, 1)}–"
       f"{idn(N['anggaran_high'] / 1000, 1)} trillion."),
    tr(f"Penimbunan kanal adalah komponen terbesar ({idn(N['komponen']['biaya_penimbunan_miliar'] / N['anggaran'] * 100)}%), diikuti "
       "sekat perkiraan dan revegetasi.",
       f"Canal backfilling is the largest component ({idn(N['komponen']['biaya_penimbunan_miliar'] / N['anggaran'] * 100)}%), "
       "followed by estimated blocks and revegetation."),
    tr(f"Median Rp {idn(N['rpha_median_juta'], 2)} juta per ha KHG.", f"Median IDR {idn(N['rpha_median_juta'], 2)} million per ha of KHG."),
    tr("Merupakan batas bawah: biaya operasional dan sosial belum termasuk.",
       "A lower bound: operational and social costs are not included."),
], size=20)
rect(s, 0.55, 5.6, 7.9, 1.3, LIGHT)
rect(s, 0.55, 5.6, 0.09, 1.3, GREEN)
text(s, 0.85, 5.68, 7.5, 1.2, [
    {"t": tr("Di luar standar biaya", "Outside the cost standard"), "bold": True, "color": RGBColor(0x1d, 0x7a, 0x52), "size": 14,
     "after": 2},
    {"t": tr(f"Revegetasi {trn(N['komponen']['biaya_revegetasi_miliar'], 2)} dan pompa {bln(N['komponen']['biaya_pompa_miliar'])}: "
             f"{LBL_OUT} ({idn(OUT_STD / N['anggaran'] * 100)}% anggaran). Komponen lain ({trn(IN_STD, 2)}) mengikuti Perdirjen PPKL "
             "P.16/2022.",
             f"Revegetation {trn(N['komponen']['biaya_revegetasi_miliar'], 2)} and pumps {bln(N['komponen']['biaya_pompa_miliar'])}: "
             f"{LBL_OUT} ({idn(OUT_STD / N['anggaran'] * 100)}% of the budget). The other components ({trn(IN_STD, 2)}) follow "
             "Perdirjen PPKL P.16/2022."), "size": 13},
])

# 14 --------------------------------------------------------------------------------------------------------------- forest area: blocks
kh_t, apl_t = ST.at["Kawasan hutan", "sekat_terhitung"], ST.at["APL", "sekat_terhitung"]
kh_p, apl_p = ST.at["Kawasan hutan", "sekat_perkiraan"], ST.at["APL", "sekat_perkiraan"]
s = page(tr("Sekat terhitung di kawasan hutan dan APL", "Computed blocks in state forest area and APL"),
         tr("Kawasan hutan", "State forest area"),
         tr("Peta kawasan hutan 1:250.000 (2023). Sekat dipisah menurut letak titiknya.",
            "State forest area (kawasan hutan) map 1:250,000 (2023). Blocks are split by the location of their point. APL: Areal "
            "Penggunaan Lain, land outside the state forest area."))
picture(s, os.path.join(FIG2, "sekat_kawasan.png"), 0.45, 1.6, 8.4, 3.9)
bullets(s, 9.05, 1.75, 4.0, 5.2, [
    {"t": tr(f"{idn(apl_t)} sekat terhitung ({idn(apl_t / TOT['sekat_terhitung'] * 100)}%) berada di APL, "
             f"{idn(kh_t)} ({idn(kh_t / TOT['sekat_terhitung'] * 100)}%) di kawasan hutan.",
             f"{idn(apl_t)} computed blocks ({idn(apl_t / TOT['sekat_terhitung'] * 100)}%) lie in APL, "
             f"{idn(kh_t)} ({idn(kh_t / TOT['sekat_terhitung'] * 100)}%) in state forest area."), "bullet": True},
    {"t": tr(f"Di kawasan hutan, sebagian besar di Hutan Produksi ({idn(KEL.at['Hutan Produksi (HP, HPT)', 'sekat_terhitung'])}) "
             f"dan HPK ({idn(KEL.at['Hutan Produksi Konversi (HPK)', 'sekat_terhitung'])}); hanya "
             f"{idn(KEL.at['Hutan Konservasi', 'sekat_terhitung'])} di Hutan Konservasi.",
             f"In state forest area, most are in Production Forest ({idn(KEL.at['Hutan Produksi (HP, HPT)', 'sekat_terhitung'])}) "
             f"and Convertible Production Forest, HPK ({idn(KEL.at['Hutan Produksi Konversi (HPK)', 'sekat_terhitung'])}); only "
             f"{idn(KEL.at['Hutan Konservasi', 'sekat_terhitung'])} in Conservation Forest."), "bullet": True},
], size=20)
rect(s, 0.55, 5.65, 12.25, 1.25, LIGHT)
rect(s, 0.55, 5.65, 0.09, 1.25, ORANGE)
text(s, 0.85, 5.75, 11.8, 1.1, [
    {"t": tr("Sekat perkiraan", "Estimated blocks"), "bold": True, "color": RGBColor(0xc4, 0x62, 0x1a), "size": 14, "after": 2},
    {"t": tr(f"Polanya sama: {idn(apl_p)} dari {idn(TOT['sekat_perkiraan'])} sekat perkiraan ({idn(apl_p / TOT['sekat_perkiraan'] * 100)}%) "
             f"berada di APL dan {idn(kh_p)} ({idn(kh_p / TOT['sekat_perkiraan'] * 100)}%) di kawasan hutan, terutama Hutan Produksi "
             "dan HPK. Lokasinya indikatif.",
             f"The same pattern: {idn(apl_p)} of {idn(TOT['sekat_perkiraan'])} estimated blocks "
             f"({idn(apl_p / TOT['sekat_perkiraan'] * 100)}%) lie in APL and {idn(kh_p)} ({idn(kh_p / TOT['sekat_perkiraan'] * 100)}%) in "
             "state forest area, mainly Production Forest and HPK. Their locations are indicative."), "size": 13},
])

# 14b -------------------------------------------------------------------------------------------------------------- area, budget
s = page(tr("Luas KHG dan anggaran menurut kawasan hutan", "KHG area and budget by forest area status"),
         tr("Kawasan hutan", "State forest area"),
         tr("Sebagian besar luas KHG berada di kawasan hutan, tetapi sebagian besar anggaran jatuh di APL karena jaringan kanal yang "
            "rapat ada di APL.",
            "Most of the KHG area lies in state forest area, but most of the budget falls in APL, where the dense canal networks are."),
         budget=True)
picture(s, os.path.join(FIG2, "luas_anggaran.png"), 0.35, 2.16, 8.4, 2.66)
bullets(s, 9.09, 2.42, 3.83, 5.2, [
    tr(f"**Kawasan hutan**: \v{mha(ST.at['Kawasan hutan', 'luas_ha'])} ({idn(pct('Kawasan hutan', 'luas_ha'))}%), "
       f"{trn(ST.at['Kawasan hutan', 'anggaran_miliar'])} ({idn(pct('Kawasan hutan', 'anggaran_miliar'))}%).\v",
       f"**State forest area**: \v{mha(ST.at['Kawasan hutan', 'luas_ha'])} ({idn(pct('Kawasan hutan', 'luas_ha'))}%),\v"
       f"{trn(ST.at['Kawasan hutan', 'anggaran_miliar'])} ({idn(pct('Kawasan hutan', 'anggaran_miliar'))}%).\v"),
    tr(f"**APL**:\v{mha(ST.at['APL', 'luas_ha'])} ({idn(pct('APL', 'luas_ha'))}%), "
       f"{trn(ST.at['APL', 'anggaran_miliar'])} ({idn(pct('APL', 'anggaran_miliar'))}%).",
       f"**APL**:\v{mha(ST.at['APL', 'luas_ha'])} ({idn(pct('APL', 'luas_ha'))}%),\v"
       f"{trn(ST.at['APL', 'anggaran_miliar'])} ({idn(pct('APL', 'anggaran_miliar'))}%)."),
], size=tr(24, 22))
bullets(s, 0.71, 5.5, 8.0, 1.4, [
    tr("Penimbunan kanal, revegetasi, dan sumur bor dianggarkan per KHG; pembagiannya diperkirakan menurut panjang kanal atau "
       "luas sub-KHG yang mendapat intervensi itu.",
       "Canal backfilling, revegetation and bore wells are budgeted per KHG; their split is estimated from the canal length or the "
       "area of the sub-KHG that receive that intervention."),
], size=13)

# 15 --------------------------------------------------------------------------------------------------------------- map
s = page(tr("Sebaran KHG menurut bagian luasnya di kawasan hutan", "KHG by the share of their area in state forest area"),
         tr("Kawasan hutan", "State forest area"),
         tr("Warna oranye: KHG yang hampir seluruhnya APL; hijau tua: KHG yang hampir seluruhnya kawasan hutan.",
            "Orange: KHG almost entirely in APL; dark green: KHG almost entirely in state forest area."))
picture(s, os.path.join(FIG2, "kawasan_peta.png"), 0.45, 1.55, 12.4, 4.6)
bullets(s, 0.75, 6.15, 12.2, 0.8, [
    tr(f"{NB['<10']} KHG kurang dari 10% di kawasan hutan; {NB['10-50']} KHG 10–50%; {NB['50-90']} KHG 50–90%; "
       f"{NB['>90']} KHG lebih dari 90%. Sebagian besar KHG perlu koordinasi lintas status lahan.",
       f"{NB['<10']} KHG have less than 10% in state forest area; {NB['10-50']} KHG 10–50%; {NB['50-90']} KHG 50–90%; "
       f"{NB['>90']} KHG more than 90%. Most KHG need coordination across land status."),
], size=14)

# 16 --------------------------------------------------------------------------------------------------------------- provinces
s = page(tr("Anggaran per provinsi: kawasan hutan dan APL", "Budget per province: state forest area and APL"),
         tr("Kawasan hutan", "State forest area"),
         tr("Provinsi pertama KHG. Kalimantan Tengah satu-satunya provinsi besar yang anggarannya lebih banyak di kawasan hutan.",
            "First province of each KHG. Central Kalimantan is the only large province whose budget lies mostly in state forest "
            "area."), budget=True)
picture(s, os.path.join(FIG2, "kawasan_provinsi.png"), 0.45, 1.55, 12.4, 5.4)

# 17 --------------------------------------------------------------------------------------------------------------- example
e = EXM
s = page(tr("Contoh: KHG Sungai Mendahara – Sungai Batanghari", "Example: KHG Sungai Mendahara – Sungai Batanghari"),
         tr("Kawasan hutan", "State forest area"),
         tr("Sekat terkumpul di APL yang jaringan kanalnya rapat; bagian KHG di Hutan Lindung dan Hutan Produksi memuat sedikit sekat.",
            "Blocks concentrate in APL, where the canal network is dense; the parts of the KHG in Protection Forest and Production "
            "Forest hold few blocks."), budget=True)
picture(s, os.path.join(FIG2, "kawasan_contoh.png"), 0.45, 1.55, 8.6, 5.4)
bullets(s, 8.92, 3.36, 3.68, 3.5, [
    tr(f"Kawasan hutan: {idn(e.at['Kawasan hutan', 'luas_ha'])} ha, {int(e.at['Kawasan hutan', 'sekat_terhitung'])} sekat terhitung, "
       f"{int(e.at['Kawasan hutan', 'sekat_perkiraan'])} sekat perkiraan, {bln(e.at['Kawasan hutan', 'anggaran_miliar'])}*.",
       f"State forest area: {idn(e.at['Kawasan hutan', 'luas_ha'])} ha, {int(e.at['Kawasan hutan', 'sekat_terhitung'])} computed "
       f"blocks, {int(e.at['Kawasan hutan', 'sekat_perkiraan'])} estimated blocks, {bln(e.at['Kawasan hutan', 'anggaran_miliar'])}*."),
    tr(f"APL: {idn(e.at['APL', 'luas_ha'])} ha, {int(e.at['APL', 'sekat_terhitung'])} sekat terhitung, "
       f"{int(e.at['APL', 'sekat_perkiraan'])} sekat perkiraan, {bln(e.at['APL', 'anggaran_miliar'])}*.",
       f"APL: {idn(e.at['APL', 'luas_ha'])} ha, {int(e.at['APL', 'sekat_terhitung'])} computed blocks, "
       f"{int(e.at['APL', 'sekat_perkiraan'])} estimated blocks, {bln(e.at['APL', 'anggaran_miliar'])}*."),
], size=tr(20, 18))

# 18 --------------------------------------------------------------------------------------------------------------- notes
s = page(tr("Catatan dan tindak lanjut", "Notes and next steps"), tr("Penutup", "Closing"))
bullets(s, 0.75, 1.75, 5.58, 5.2, [
    {"t": tr("Catatan", "Notes"), "bold": True, "color": TEAL_D, "size": 20},
    tr("Sekat perkiraan berlokasi indikatif; perlu desain rinci atau survei lapangan sebelum dibangun.",
       "Estimated blocks have indicative locations; they need detailed design or a field survey before construction."),
    tr("Anggaran adalah batas bawah (harga 2022, tanpa biaya operasional dan sosial).",
       "The budget is a lower bound (2022 prices, without operational and social costs)."),
    tr("Peta kawasan hutan memiliki skala 1:250.000: batas dapat bergeser beberapa ratus meter; perubahan setelah 2023 belum tercakup.",
       "The state forest area map is at 1:250,000: boundaries can be off by a few hundred metres; changes after 2023 are not "
       "included."),
    tr(f"{k['3']} KHG tanpa kanal primer/sekunder perlu pemeriksaan kelengkapan peta kanal.",
       f"{k['3']} KHG without primary/secondary canals need a check of the canal map's completeness."),
], size=tr(18, 16))
bullets(s, 7.0, 1.75, 5.58, 5.2, [
    {"t": tr("Data yang tersedia", "Data available"), "bold": True, "color": TEAL_D, "size": 20},
    tr("Rekap Excel 337 KHG dengan lembar kawasan hutan per KHG dan per provinsi.",
       "Excel recap of the 337 KHG with state forest area sheets per KHG and per province."),
    tr("GeoPackage: batas KHG dan sub-KHG, kanal, sekat terhitung dan perkiraan, sekat eksisting, sekat di luar batas KHG, pompa, "
       "serta lapisan kawasan hutan.",
       "GeoPackage: KHG and sub-KHG boundaries, canals, computed and estimated blocks, existing blocks, blocks outside the KHG "
       "boundary, pumps, and state forest area layers."),
    tr("Laporan metodologi dan kamus data.", "Methodology report and data dictionary."),
    tr("Seluruh perhitungan dapat diulang dengan pengaturan berbeda per KHG (termasuk apabila ada perbaruan DEM, perbaikan kanal, dst). ",
       "Every calculation can be rerun with different settings per KHG (including updated DEMs, corrected canals, and so on)."),
], size=tr(18, 16))

prs.save(OUT)
print("wrote", OUT, len(prs.slides), "slides")
