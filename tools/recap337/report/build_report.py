"""Laporan metodologi rekap 337 KHG (Bahasa Indonesia, docx), in the RE-PEAT launch-video theme.

    .venv/Scripts/python.exe re-peat/tools/recap337/report/build_report.py [--no-figures] [--no-render] [--out DIR] [--lang en]

--lang en writes the English edition (Methodology_Report_337_KHG_RE-PEAT_EN.docx) with the English figures: run
`figures.py --lang en`, `slides/figures_slides.py --lang en` and `diagrams/translate_en.py` first (or drop --no-figures).
Every user-visible string is tr(indonesian, english); the Indonesian output does not change.

1. figures.py makes the charts and maps and writes figures/angka.json (every number the text quotes);
2. the two draw.io diagrams in diagrams/ are exported to PNG with the draw.io desktop app (DRAWIO or its default path);
3. the text below is filled with those numbers and written to _exports/bpgm_337/laporan/Laporan_Metodologi_337_KHG_RE-PEAT.docx;
4. re-peat/tools/docx_render.ps1 (Word) fills the table of contents and embeds the Plus Jakarta Sans font.
Edit the text here (or in Word afterwards); references are in pustaka.csv (DOIs checked against Crossref).
"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
from _paths import WS, PKG_GPKG, KLH  # noqa: E402
import csv, json, os, re, subprocess, sys
from datetime import date

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

# --lang en: English edition (same pattern as slides/build_slides.py)
EN = "--lang" in sys.argv and sys.argv[sys.argv.index("--lang") + 1] == "en"
tr = lambda i, e: e if EN else i

HERE = os.path.dirname(os.path.abspath(__file__))
FIG, DIA, AS = os.path.join(HERE, "figures"), os.path.join(HERE, "diagrams"), os.path.join(HERE, "assets")
OUTDIR = WS + "_exports/bpgm_337/laporan/"
if "--out" in sys.argv:                                       # e.g. --out _exports/KLH_kawasan_hutan_337KHG_20261201/
    OUTDIR = os.path.join(WS, sys.argv[sys.argv.index("--out") + 1]).replace("\\", "/").rstrip("/") + "/"
KDIR = KLH   # forest-area split (recap337_kawasan.py)
SFIG = os.path.join(HERE, "slides", "figures")               # figures shared with the slides (figures_slides.py)
OUT = OUTDIR + tr("Laporan_Metodologi_337_KHG_RE-PEAT.docx", "Methodology_Report_337_KHG_RE-PEAT_EN.docx")
FONT = "Plus Jakarta Sans"
INK, TEAL, TEAL_D, MUTED, LIGHT, RULE, ORANGE = "0D2621", "1F8A7A", "00594F", "4B5E59", "F3F5F4", "D5DBD8", "F4892A"
rgb = RGBColor.from_string
TEXT_W = 16.4
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]
BULAN_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
BULAN3_ID = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]   # as in angka.json (figures.py)
KELAS_EN = {"primer": "primary", "sekunder": "secondary", "tersier": "tertiary"}
REFS = tr("Daftar pustaka", "References")


# ------------------------------------------------------------------ number formats (Indonesian 8.694 / 14,2; English 8,694 / 14.2)
def f0(v):
    s = f"{float(v):,.0f}"
    return s if EN else s.replace(",", ".")


def f1(v, nd=1):
    s = f"{float(v):,.{nd}f}"
    return s if EN else s.replace(",", "#").replace(".", ",").replace("#", ".")


def T(v_miliar, nd=2):
    return f1(float(v_miliar) / 1000, nd)


def pct(a, b):
    return f"{100 * float(a) / float(b):.0f}%"


# ------------------------------------------------------------------ docx helpers
def set_font(obj, name=FONT):
    obj.font.name = name
    rpr = obj.element.get_or_add_rPr()
    rf = rpr.rFonts if rpr.rFonts is not None else rpr._add_rFonts()
    for k in ("ascii", "hAnsi", "eastAsia", "cs"):
        rf.set(qn(f"w:{k}"), name)
    for k in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
        rf.attrib.pop(qn(f"w:{k}"), None)


def shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd"); sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), fill)
    tcPr.append(sh)


def cell_borders(cell, **edges):
    """edges: top/bottom/left/right = (size_eighths, color) or None for nil."""
    tcPr = cell._tc.get_or_add_tcPr()
    b = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        e = OxmlElement(f"w:{edge}")
        v = edges.get(edge)
        if v:
            e.set(qn("w:val"), "single"); e.set(qn("w:sz"), str(v[0])); e.set(qn("w:color"), v[1])
        else:
            e.set(qn("w:val"), "nil")
        b.append(e)
    tcPr.append(b)


def cell_margins(cell, top=80, bottom=80, left=140, right=140):
    tcPr = cell._tc.get_or_add_tcPr()
    m = OxmlElement("w:tcMar")
    for k, v in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        e = OxmlElement(f"w:{k}"); e.set(qn("w:w"), str(v)); e.set(qn("w:type"), "dxa"); m.append(e)
    tcPr.append(m)


def table_borders(table, inside=True):
    tblPr = table._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for edge, val in (("top", "single"), ("bottom", "single"), ("insideH", "single" if inside else "nil"),
                      ("left", "nil"), ("right", "nil"), ("insideV", "nil")):
        e = OxmlElement(f"w:{edge}"); e.set(qn("w:val"), val); e.set(qn("w:sz"), "4"); e.set(qn("w:color"), RULE); b.append(e)
    tblPr.append(b)


def no_borders(table):
    tblPr = table._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for edge in ("top", "bottom", "left", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{edge}"); e.set(qn("w:val"), "nil"); b.append(e)
    tblPr.append(b)


def field(par, code, size=None, color=None):
    r = par.add_run()
    if size:
        r.font.size = size
    if color:
        r.font.color.rgb = color
    for kind, text in (("begin", None), (None, code), ("separate", None), (None, ""), ("end", None)):
        if kind:
            e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), kind); r._r.append(e)
        elif text:
            e = OxmlElement("w:instrText"); e.set(qn("xml:space"), "preserve"); e.text = text; r._r.append(e)


INLINE = re.compile(r"(\*\*[^*]+\*\*|\*[^*\s][^*]*\*)")


def runs(par, text, size=None, color=None, bold=None):
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**"):
            r = par.add_run(part[2:-2]); r.bold = True
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            r = par.add_run(part[1:-1]); r.italic = True
        else:
            r = par.add_run(part)
            if bold:
                r.bold = True
        if size:
            r.font.size = size
        if color:
            r.font.color.rgb = color
    return par


def keep_next(par):
    par.paragraph_format.keep_with_next = True


# ------------------------------------------------------------------ document
class Doc:
    def __init__(self):
        self.d = Document()
        self.nfig = self.ntab = 0
        self.h1n = 0
        st = self.d.styles
        s = st["Normal"]
        set_font(s); s.font.size = Pt(10); s.font.color.rgb = rgb(INK)
        s.paragraph_format.space_after = Pt(6); s.paragraph_format.line_spacing = 1.22
        for lvl, size, before, after, col in ((1, 19, 0, 10, INK), (2, 12.5, 14, 5, TEAL_D), (3, 10.5, 10, 3, INK)):
            h = st[f"Heading {lvl}"]
            set_font(h); h.font.size = Pt(size); h.font.bold = True; h.font.italic = False; h.font.color.rgb = rgb(col)
            h.paragraph_format.space_before = Pt(before); h.paragraph_format.space_after = Pt(after)
            h.paragraph_format.keep_with_next = True; h.paragraph_format.line_spacing = 1.05
        for name in ("List Bullet", "List Number"):
            st[name].paragraph_format.space_after = Pt(3)
            set_font(st[name])
        c = st["Caption"]
        set_font(c); c.font.size = Pt(8.5); c.font.italic = False; c.font.bold = False; c.font.color.rgb = rgb(MUTED)
        c.paragraph_format.space_after = Pt(12); c.paragraph_format.line_spacing = 1.1
        from docx.enum.style import WD_STYLE_TYPE
        for lvl in (1, 2):
            name = f"TOC {lvl}"
            t = st[name] if name in [x.name for x in st] else st.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
            t.base_style = st["Normal"]; set_font(t)
            t.font.size = Pt(10 if lvl == 1 else 9.5); t.font.bold = lvl == 1
            t.font.color.rgb = rgb(INK if lvl == 1 else MUTED)
            t.paragraph_format.space_before = Pt(6 if lvl == 1 else 0); t.paragraph_format.space_after = Pt(1)
            t.paragraph_format.left_indent = Cm(0 if lvl == 1 else .6)
        rpr = st.element.find(qn("w:docDefaults")).find(qn("w:rPrDefault")).find(qn("w:rPr"))
        rf = rpr.find(qn("w:rFonts"))
        if rf is None:
            rf = OxmlElement("w:rFonts"); rpr.insert(0, rf)
        for k in list(rf.attrib):
            del rf.attrib[k]
        for k in ("ascii", "hAnsi", "eastAsia", "cs"):
            rf.set(qn(f"w:{k}"), FONT)
        lang = OxmlElement("w:lang"); lang.set(qn("w:val"), tr("id-ID", "en-GB")); rpr.append(lang)
        sec = self.d.sections[0]
        sec.page_width, sec.page_height = Cm(21), Cm(29.7)
        sec.left_margin = sec.right_margin = Cm(2.3)
        sec.top_margin, sec.bottom_margin = Cm(2.0), Cm(2.0)

    # --- blocks
    def h1(self, text):
        self.h1n += 1
        p = self.d.add_paragraph(style="Heading 1")
        r = p.add_run(f"{self.h1n}  "); r.font.color.rgb = rgb(TEAL)
        p.add_run(text)
        self.rule(p, TEAL, 10)
        return p

    def h1_plain(self, text):
        p = self.d.add_paragraph(style="Heading 1"); p.add_run(text); self.rule(p, TEAL, 10)
        return p

    def h2(self, text):
        return self.d.add_paragraph(text, style="Heading 2")

    def h3(self, text):
        return self.d.add_paragraph(text, style="Heading 3")

    def p(self, text, after=None, align=None):
        par = runs(self.d.add_paragraph(), text)
        if after is not None:
            par.paragraph_format.space_after = Pt(after)
        if align:
            par.alignment = align
        return par

    def bullets(self, items, style="List Bullet"):
        for it in items:
            runs(self.d.add_paragraph(style=style), it)

    def rule(self, par, color, size, space=4):
        pPr = par._p.get_or_add_pPr()
        b = OxmlElement("w:pBdr"); e = OxmlElement("w:bottom")
        for k, v in (("val", "single"), ("sz", str(size)), ("space", str(space)), ("color", color)):
            e.set(qn(f"w:{k}"), v)
        b.append(e); pPr.append(b)

    def pagebreak(self):
        self.d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def box(self, title, lines, fill=LIGHT, bar=TEAL):
        """Callout: light panel with a teal bar on the left."""
        t = self.d.add_table(rows=1, cols=1)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        c = t.cell(0, 0)
        c.width = Cm(TEXT_W)
        shade(c, fill); cell_borders(c, left=(24, bar)); cell_margins(c, 120, 120, 220, 200)
        p = c.paragraphs[0]
        if title:
            runs(p, title, Pt(10), rgb(TEAL_D), bold=True); p.paragraph_format.space_after = Pt(4)
        for i, ln in enumerate(lines):
            q = c.add_paragraph() if (title or i) else p
            if ln.startswith("- "):
                q.paragraph_format.left_indent = Cm(.45); q.paragraph_format.first_line_indent = Cm(-.35)
                runs(q, "•  " + ln[2:], Pt(9.5))
            else:
                runs(q, ln, Pt(9.5))
            q.paragraph_format.space_after = Pt(3); q.paragraph_format.line_spacing = 1.15
        self.d.add_paragraph().paragraph_format.space_after = Pt(2)

    def eq(self, text, where=None):
        """Formula on its own line (plain text so it stays editable in Word), then an optional 'dengan' list."""
        q = self.d.add_paragraph(); q.alignment = WD_ALIGN_PARAGRAPH.CENTER
        q.paragraph_format.space_before = Pt(4); q.paragraph_format.space_after = Pt(6)
        runs(q, text, Pt(10.5), rgb(TEAL_D))
        for r in q.runs:
            r.italic = True
        if where:
            for w in where:
                x = self.d.add_paragraph(); x.paragraph_format.left_indent = Cm(1.0); x.paragraph_format.space_after = Pt(1)
                runs(x, w, Pt(9.5))
            self.d.paragraphs[-1].paragraph_format.space_after = Pt(8)

    def figure(self, path, caption, width=TEXT_W):
        self.nfig += 1
        p = self.d.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run().add_picture(path, width=Cm(width))
        p.paragraph_format.keep_with_next = True; p.paragraph_format.space_after = Pt(3)
        c = self.d.add_paragraph(style="Caption")
        r = c.add_run(f"{tr('Gambar', 'Figure')} {self.nfig}. "); r.bold = True; r.font.color.rgb = rgb(INK)
        runs(c, caption)
        return self.nfig

    def table(self, header, rows, caption, widths=None, num_cols=(), size=8.5):
        self.ntab += 1
        c = self.d.add_paragraph(style="Caption")
        c.paragraph_format.space_after = Pt(4); keep_next(c)
        r = c.add_run(f"{tr('Tabel', 'Table')} {self.ntab}. "); r.bold = True; r.font.color.rgb = rgb(INK)
        runs(c, caption)
        t = self.d.add_table(rows=1 + len(rows), cols=len(header))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        table_borders(t)
        widths = widths or [TEXT_W / len(header)] * len(header)
        for j, h in enumerate(header):
            cell = t.cell(0, j); shade(cell, TEAL_D); cell.width = Cm(widths[j]); cell_margins(cell, 60, 60, 90, 90)
            q = cell.paragraphs[0]; runs(q, h, Pt(size), rgb("FFFFFF"), bold=True)
            q.paragraph_format.space_after = Pt(0); q.paragraph_format.line_spacing = 1.05
            if j in num_cols:
                q.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for i, row in enumerate(rows, 1):
            last = row and str(row[0]).startswith("**")
            for j, v in enumerate(row):
                cell = t.cell(i, j); cell.width = Cm(widths[j]); cell_margins(cell, 50, 50, 90, 90)
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
                if i % 2 == 0 or last:
                    shade(cell, LIGHT)
                q = cell.paragraphs[0]; runs(q, "" if v is None else str(v), Pt(size))
                q.paragraph_format.space_after = Pt(0); q.paragraph_format.line_spacing = 1.08
                if j in num_cols:
                    q.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for rw in t.rows if EN else []:                     # English: a row never splits across two pages (Indonesian
            e = OxmlElement("w:cantSplit"); e.set(qn("w:val"), "true"); rw._tr.get_or_add_trPr().append(e)  # layout kept as delivered)
        # repeat header row on page breaks
        trPr = t.rows[0]._tr.get_or_add_trPr(); e = OxmlElement("w:tblHeader"); e.set(qn("w:val"), "true"); trPr.append(e)
        self.d.add_paragraph().paragraph_format.space_after = Pt(4)
        return self.ntab

    # --- cover, in the layout of the launch video's closing card
    def cover(self, title, subtitle, kicker, when):
        d = self.d
        t = d.add_table(rows=1, cols=1); t.alignment = WD_TABLE_ALIGNMENT.CENTER; no_borders(t)
        c = t.cell(0, 0); c.width = Cm(TEXT_W); shade(c, LIGHT); cell_margins(c, 900, 700, 700, 700)
        trp = t.rows[0]._tr.get_or_add_trPr(); h = OxmlElement("w:trHeight"); h.set(qn("w:val"), str(int(23.4 * 567))); h.set(qn("w:hRule"), "exact"); trp.append(h)
        # badge + kicker
        b = c.add_table(rows=1, cols=2); no_borders(b)
        bc = b.cell(0, 0); bc.width = Cm(2.3); shade(bc, TEAL); cell_margins(bc, 120, 120, 80, 80)
        bc.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        q = bc.paragraphs[0]; q.alignment = WD_ALIGN_PARAGRAPH.CENTER; runs(q, "RE-PEAT", Pt(11), rgb("FFFFFF"), bold=True)
        q.paragraph_format.space_after = Pt(0)
        kc = b.cell(0, 1); kc.width = Cm(11); cell_margins(kc, 60, 60, 240, 60); kc.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        q = kc.paragraphs[0]; runs(q, kicker, Pt(10), rgb(MUTED)); q.paragraph_format.space_after = Pt(0)
        c.paragraphs[0].paragraph_format.space_after = Pt(0)
        for _ in range(3):
            c.add_paragraph()
        q = c.add_paragraph(); runs(q, title, Pt(30), rgb(INK), bold=True); q.paragraph_format.line_spacing = 1.0
        q.paragraph_format.space_after = Pt(10)
        q = c.add_paragraph(); runs(q, subtitle, Pt(14), rgb(TEAL)); q.paragraph_format.space_after = Pt(4)
        q = c.add_paragraph(); runs(q, when, Pt(10.5), rgb(MUTED))
        for _ in range(9):
            c.add_paragraph()
        # logos: KLH | UGM, then "Didukung oleh | World Bank"
        lg = c.add_table(rows=1, cols=3); no_borders(lg); lg.alignment = WD_TABLE_ALIGNMENT.CENTER
        for j, (img, w) in enumerate(((os.path.join(AS, "klh-bplh.png"), 2.6), (None, 0), (os.path.join(AS, "ugm-horizontal.png"), 5.4))):
            cc = lg.cell(0, j); cc.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            cc.width = Cm([4.0, 0.9, 6.6][j])
            q = cc.paragraphs[0]; q.alignment = WD_ALIGN_PARAGRAPH.CENTER; q.paragraph_format.space_after = Pt(0)
            if j == 1:
                cell_borders(cc, left=(8, "C9D1CE")); runs(q, " ")
            else:
                q.add_run().add_picture(img, width=Cm(w))
        c.add_paragraph()
        sp = c.add_table(rows=1, cols=3); no_borders(sp); sp.alignment = WD_TABLE_ALIGNMENT.CENTER
        cc = sp.cell(0, 0); cc.width = Cm(3.6); cc.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        q = cc.paragraphs[0]; q.alignment = WD_ALIGN_PARAGRAPH.RIGHT; runs(q, tr("Didukung oleh", "Supported by"), Pt(10), rgb(INK), bold=True)
        q.paragraph_format.space_after = Pt(0)
        cc = sp.cell(0, 1); cc.width = Cm(.6); cell_borders(cc, left=(8, "C9D1CE")); cc.paragraphs[0].paragraph_format.space_after = Pt(0)
        cc = sp.cell(0, 2); cc.width = Cm(5.0); cc.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        q = cc.paragraphs[0]; q.paragraph_format.space_after = Pt(0); q.add_run().add_picture(os.path.join(AS, "world-bank.png"), width=Cm(4.4))
        # the paragraph Word needs after a table: tiny, and it starts the next page itself
        q = d.add_paragraph(); q.paragraph_format.space_after = Pt(0); q.paragraph_format.line_spacing = Pt(1)
        q.add_run().font.size = Pt(1)
        q.paragraph_format.page_break_before = False
        self.after_cover = q

    def footer(self, text):
        sec = self.d.sections[0]
        sec.different_first_page_header_footer = True
        fp = sec.footer.paragraphs[0]; fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r = fp.add_run(text + "    "); r.font.size = Pt(8); r.font.color.rgb = rgb(MUTED)
        field(fp, "PAGE", Pt(8), rgb(MUTED))


def fig(name):
    """A report figure (figures.py); English labels from figures/en/."""
    return os.path.join(FIG, "en", name + ".png") if EN else os.path.join(FIG, name + ".png")


def sfig(name):
    """A figure shared with the slides (figures_slides.py); English labels from slides/figures/en/."""
    return os.path.join(SFIG, "en", name + ".png") if EN else os.path.join(SFIG, name + ".png")


# reference entries stay as published; in the English edition only the APA connectors and our own team name are English
REF_EN = [("Tim GIS RE-PEAT, Departemen Teknik Geodesi UGM", "RE-PEAT GIS Team, Department of Geodetic Engineering, UGM"),
          ("[Laporan proyek]. Bank Dunia dan KLH/BPLH", "[Project report]. World Bank and KLH/BPLH"),
          ("(t.t.)", "(n.d.)"), ("Dokumen pelatihan.", "Training document."), ("(hlm. ", "(pp. "), (" Dalam ", " In "),
          ("(keterangan Deputi III BRG)", "(statement by BRG Deputy III)"), ("(Kontrak ", "(Contract ")]
# in-text form of a reference in the English edition, where it differs from the Indonesian one (see check_citations)
CITE_EN = {"Tim GIS RE-PEAT": "RE-PEAT GIS Team", "Panduan Teknis GIS Rewetting KLH": "GIS Rewetting Technical Guide"}


def ref_text(t):
    if EN:
        for a, b in REF_EN:
            t = t.replace(a, b)
    return t


def drawio(name):
    if EN:
        name += "_en"                                         # made by diagrams/translate_en.py
    src, out = os.path.join(DIA, name + ".drawio"), os.path.join(DIA, name + ".png")
    if not os.path.exists(out) or os.path.getmtime(out) < os.path.getmtime(src):
        exe = os.environ.get("DRAWIO", r"C:\Program Files\draw.io\draw.io.exe")
        subprocess.run([exe, "-x", "-f", "png", "-s", "2", "-o", out, src], check=True, capture_output=True, timeout=300)
    return out


def cite_list():
    return list(csv.DictReader(open(os.path.join(HERE, "pustaka.csv"), encoding="utf-8")))


# ------------------------------------------------------------------ the report
def build(n):
    D = Doc()
    k = n["n_kat"]
    km = n["komponen"]
    tot = n["anggaran"]
    st, se = n["sekat_terhitung"], n["sekat_perkiraan"]
    e1, e2 = n["15.05-07-10.01"], n["62.01.05"]
    kw, un = n["kawasan"], n["tanpa_desain"]
    th, pr = n["terhitung"], n["profil"]
    today = date.today()
    G = lambda: D.nfig + 1          # number of the next figure
    TB = lambda: D.ntab + 1         # number of the next table
    D.cover(tr("Rekap Desain Pembasahan Gambut 337 KHG Prioritas", "Recap of Peatland Rewetting Designs for 337 Priority KHG"),
            tr("Metode, hasil, asumsi, dan keterbatasan", "Methods, results, assumptions and limitations"),
            tr("Perangkat analisis pembasahan gambut  ·  Tim GIS, Departemen Teknik Geodesi UGM",
               "Peatland rewetting toolkit  ·  GIS Team, Department of Geodetic Engineering, Universitas Gadjah Mada"),
            f"{tr(BULAN, BULAN_EN)[today.month - 1]} {today.year}")
    D.footer(tr("RE-PEAT · Rekap desain pembasahan 337 KHG", "RE-PEAT · Recap of rewetting designs, 337 KHG"))
    p = D.d.add_paragraph(); runs(p, tr("Daftar isi", "Contents"), Pt(19), rgb(INK), bold=True); D.rule(p, TEAL, 10)
    p.paragraph_format.space_after = Pt(12)
    p.paragraph_format.page_break_before = True
    field(D.d.add_paragraph(), 'TOC \\o "1-2" \\h \\z \\u')
    D.pagebreak()

    # ------------------------------------------------------------ ringkasan (wording edited by Dany, 29 Nov 2026, twice)
    D.h1_plain(tr("Ringkasan", "Summary"))
    D.p(tr(f"Laporan ini menjelaskan bagaimana kebutuhan sekat kanal, intervensi lain, dan anggarannya dihitung untuk "
           f"**{n['n_khg']} Kesatuan Hidrologis Gambut (KHG) prioritas** seluas {f1(n['luas_ha'] / 1e6, 2)} juta ha di seluruh Indonesia. "
           "Setiap KHG dianalisis dengan menggunakan alur pemrosesan yang sama, yaitu perbaikan model elevasi, pembagian sub-KHG, analisis "
           "neraca air, penyusunan prioritas sub-KHG, serta desain sekat dan intervensi. Hasil per KHG kemudian direkap secara nasional dan "
           "digabung dengan prioritas nasional (tipe A–E).",
           f"This report explains how the need for canal blocks, other interventions and their budget was calculated for "
           f"**{n['n_khg']} priority peat hydrological units** (KHG, *Kesatuan Hidrologis Gambut*) covering "
           f"{f1(n['luas_ha'] / 1e6, 2)} million ha across Indonesia. Every KHG was analysed with the same processing chain: an improved "
           "elevation model, division into sub-KHG, a water balance, ranking of the sub-KHG by priority, and the design of canal blocks and "
           "other interventions. The results per KHG were then added up for the whole country and combined with the national priority "
           "types (A–E)."))
    D.box(tr("Rangkuman", "Key points"), tr([
        f"- **Seluruh {n['n_khg']} KHG telah dianalisis.** {k['1']} KHG memiliki desain sekat dan anggaran; {k['2']} KHG selesai tanpa sekat "
        f"yang perlu dibangun; {k['3']} KHG tidak memiliki kanal primer atau sekunder pada peta kanal sehingga tidak ada sekat yang dirancang; "
        f"{k['5']} KHG terkendala data.",
        f"- **{f0(st + se)} sekat kanal**, terdiri atas {f0(st)} *sekat terhitung* (lokasinya dihitung berdasarkan desain model) dan "
        f"{f0(se)} *sekat perkiraan* (dari aturan kebutuhan sekat IPG, lokasinya indikatif).",
        f"- **Kawasan hutan dan APL.** {pct(kw['kh']['luas_ha'], kw['tot']['luas_ha'])} luas KHG berada di kawasan hutan, tetapi "
        f"{pct(kw['apl']['sekat_terhitung'], kw['tot']['sekat_terhitung'])} sekat terhitung dan "
        f"{pct(kw['apl']['anggaran_miliar'], kw['tot']['anggaran_miliar'])} anggaran berada di APL (bagian 4.4).",
        f"- **Anggaran Rp {T(tot)} triliun** (rentang Rp {T(n['anggaran_low'], 1)}–{T(n['anggaran_high'], 1)} triliun) untuk {k['1']} KHG. "
        f"Komponen terbesar adalah penimbunan kanal ({pct(km['biaya_penimbunan_miliar'], tot)}) dan sekat perkiraan "
        f"({pct(km['biaya_sekat_perkiraan_miliar'], tot)}). Angka ini merupakan batas bawah: pemeliharaan, pendampingan masyarakat, "
        "pemantauan, dan mobilisasi belum termasuk.",
        f"- **Revitalisasi (R3)** untuk {f0(n['r3']['main']['desa'])} desa di area pembasahan dan revegetasi: Rp {T(n['r3']['main']['mid'], 2)} "
        f"triliun (rentang Rp {T(n['r3']['main']['low'], 2)}–{T(n['r3']['main']['high'], 2)} triliun), dihitung terpisah dari anggaran di atas "
        "(bagian 3.10 dan 4.5).",
    ], [
        f"- **All {n['n_khg']} KHG have been analysed.** {k['1']} KHG have a block design and a budget. In {k['2']} KHG the analysis found "
        f"no blocks that need to be built. {k['3']} KHG have no primary or secondary canals on the canal map, so no blocks were designed. "
        f"{k['5']} KHG could not be analysed because of a data problem.",
        f"- **{f0(st + se)} canal blocks**: {f0(st)} *computed blocks* (placed by the block-design model) and {f0(se)} *estimated blocks* "
        "(from the IPG block rule of the Ministry of Environment, KLH; indicative locations).",
        f"- **Forest estate and non-forest land (APL).** {pct(kw['kh']['luas_ha'], kw['tot']['luas_ha'])} of the KHG area lies in the "
        f"forest estate, but {pct(kw['apl']['sekat_terhitung'], kw['tot']['sekat_terhitung'])} of the computed blocks and "
        f"{pct(kw['apl']['anggaran_miliar'], kw['tot']['anggaran_miliar'])} of the budget lie in APL (section 4.4).",
        f"- **Budget IDR {T(tot)} trillion** (range IDR {T(n['anggaran_low'], 1)}–{T(n['anggaran_high'], 1)} trillion) for {k['1']} KHG. "
        f"The largest components are canal infill ({pct(km['biaya_penimbunan_miliar'], tot)}) and estimated blocks "
        f"({pct(km['biaya_sekat_perkiraan_miliar'], tot)}). This is a lower bound: maintenance, community facilitation, monitoring and "
        "mobilisation are not included.",
        f"- **Revitalisation (R3)** for {f0(n['r3']['main']['desa'])} villages in rewetting and revegetation areas: IDR "
        f"{T(n['r3']['main']['mid'], 2)} trillion (range IDR {T(n['r3']['main']['low'], 2)}–{T(n['r3']['main']['high'], 2)} trillion), "
        "calculated separately from the budget above (sections 3.10 and 4.5).",
    ]))
    D.figure(fig("peta_nasional"),
             tr(f"Hasil analisis {n['n_khg']} KHG prioritas. Hijau tua: KHG dengan desain sekat dan anggaran. Sumber: hasil analisis RE-PEAT; "
                "batas KHG SK.129/2017.",
                f"Results of the analysis of the {n['n_khg']} priority KHG. Dark green: KHG with a block design and budget. Source: RE-PEAT "
                "analysis; KHG boundaries from SK.129/2017."))
    D.pagebreak()

    # ------------------------------------------------------------ 1 pendahuluan
    D.h1(tr("Pendahuluan", "Introduction"))
    D.p(tr("Gambut yang dikeringkan oleh kanal mudah terbakar dan terus menyusut (Page dkk., 2002; Hooijer dkk., 2012; Evans dkk., 2019). "
           "Pembasahan kembali, terutama dengan menyekat kanal, adalah langkah pertama pemulihan gambut (Dohong dkk., 2018). Peraturan menetapkan "
           "bahwa muka air tanah di gambut berfungsi budidaya tidak boleh lebih dari 0,4 m di bawah permukaan (PP 71/2014 jo. PP 57/2016), "
           "dan sekat kanal harus dirancang dengan memperhitungkan muka air tanah serta beda tinggi muka air di hulu dan hilir sekat "
           "(Permen LHK P.16/2017).",
           "Peat that is drained by canals burns easily and keeps sinking (Page et al., 2002; Hooijer et al., 2012; Evans et al., 2019). "
           "Rewetting, mainly by blocking canals, is the first step in restoring peatland (Dohong et al., 2018). Indonesian regulations "
           "require that the groundwater level in peat used for cultivation is no more than 0.4 m below the surface (Government Regulation "
           "PP 71/2014, amended by PP 57/2016). Canal blocks must be designed with the groundwater level and the difference in water level "
           "upstream and downstream of each block in mind (Ministerial Regulation Permen LHK P.16/2017)."))
    D.p(tr("Laporan ini menyajikan cara tim GIS RE-PEAT menghitung kebutuhan sekat, intervensi lain, dan anggaran untuk 337 KHG prioritas "
           "pemulihan, serta asumsi dan keterbatasannya. Metodenya sama untuk setiap KHG dan dapat dijalankan secara otomatis dengan pengaturan "
           "yang berbeda-beda sesuai kondisi tiap KHG. Uraian rinci metode, data, dan "
           "pengujiannya ada di laporan proyek RE-PEAT (Tim GIS RE-PEAT, 2026). Profil setiap KHG, berupa peta dan angka pembasahan, "
           "revegetasi, dan revitalisasi, disajikan dalam lampiran terpisah berbahasa Inggris (*KHG profiles*).",
           "This report shows how the RE-PEAT GIS team calculated the need for canal blocks, other interventions and the budget for the 337 "
           "KHG that are priorities for restoration. It also sets out the assumptions and limitations. The method is the same for every KHG. "
           "It runs automatically, and its settings can be adjusted to the conditions of each KHG. The method, data and tests are described "
           "in detail in the RE-PEAT project report (RE-PEAT GIS Team, 2026). A profile of each KHG, with maps and figures for rewetting, "
           "revegetation and revitalisation, is given in a separate annex in English (*KHG profiles*)."))
    D.box(tr("Istilah yang dipakai", "Terms used"), tr([
        "- **KHG** (Kesatuan Hidrologis Gambut): satuan perencanaan resmi, ditetapkan dalam peta KHG nasional (SK.129/2017).",
        "- **Sub-KHG**: bagian KHG yang airnya mengalir ke ruas kanal atau sungai yang sama; satuan analisis di dalam KHG.",
        "- **DEM** (model elevasi digital): peta ketinggian permukaan. DTM adalah DEM permukaan tanah, tanpa pohon dan bangunan.",
        "- **Sekat kanal**: bangunan di dalam kanal yang menahan air agar gambut di sekitarnya tetap basah.",
        "- **Mercu sekat**: puncak sekat; air di hulu sekat tertahan sampai setinggi mercu.",
        "- **Aturan IPG** (Infrastruktur Pembasahan Gambut): aturan kebutuhan sekat dalam Panduan Teknis GIS Rewetting, mengikuti kajian "
        "KHG Kahayan–Sebangau (LKFT UGM, 2021): satu sekat setiap muka tanah di sepanjang kanal berubah 0,4 m.",
        "- **Kawasan hutan / APL**: lahan menurut peta kawasan hutan; APL (areal penggunaan lain) adalah lahan di luar kawasan hutan.",
        "- **Sekat terhitung / sekat perkiraan**: dua jenis sekat dalam laporan ini (bagian 3.5).",
    ], [
        "- **KHG** (*Kesatuan Hidrologis Gambut*, peat hydrological unit): the official planning unit, set out in the national KHG map "
        "(SK.129/2017).",
        "- **Sub-KHG**: a part of a KHG whose water drains to the same canal reach or river; the unit of analysis inside a KHG.",
        "- **DEM** (digital elevation model): a map of surface height. A DTM is a DEM of the bare ground, without trees and buildings.",
        "- **Canal block**: a small dam built in a canal to hold water back, so that the peat around it stays wet.",
        "- **Block crest**: the top of a block; water upstream of the block is held up to the height of the crest.",
        "- **IPG rule** (*Infrastruktur Pembasahan Gambut*, peat rewetting infrastructure): the block rule in KLH's GIS Rewetting Technical "
        "Guide (*Panduan Teknis GIS Rewetting*), based on the study of KHG Kahayan–Sebangau (LKFT UGM, 2021): one block wherever the "
        "ground level along a canal changes by 0.4 m.",
        "- **Forest estate / APL**: land status on the forest area map (*kawasan hutan*). APL (*areal penggunaan lain*, other-use land) is "
        "non-forest land, outside the forest estate.",
        "- **Computed blocks / estimated blocks**: the two types of block in this report (section 3.5).",
    ]))

    # ------------------------------------------------------------ 2 data
    D.h1(tr("Data", "Data"))
    D.p(tr(f"Semua data berasal dari sumber resmi atau terbuka. Tabel {TB()} merangkum data utama dan kegunaannya.",
           f"All data come from official or open sources. Table {TB()} lists the main data and what they are used for."))
    D.table(tr(["Data", "Sumber", "Dipakai untuk"], ["Data", "Source", "Used for"]), tr([
        ["Batas KHG", "Peta KHG nasional, SK.129/2017", "Batas analisis dan rekap"],
        ["Jaringan kanal dan kelasnya (primer, sekunder, tersier)", "Peta kanal KLH/BRGM", "Sub-KHG, desain sekat, penimbunan"],
        ["Sekat yang sudah ada", "Data infrastruktur pembasahan BRGM", "Diperhitungkan dalam penempatan sekat"],
        ["Model elevasi", "DeltaDTM (Pronk dkk., 2024), DEMNAS (Julzarika & Harintaka, 2019), LiDAR KLHK", "Sub-KHG, profil kanal, lokasi sekat"],
        ["Titik tanah satelit", "ICESat-2 ATL08 (Neuenschwander & Pitts, 2019)", "Koreksi ketinggian DEM"],
        ["Tutupan lahan", "ESA WorldCover 2021 (Zanaga dkk., 2022)", "Koreksi DEM, intersepsi pada neraca air"],
        ["Fungsi ekosistem gambut dan kedalaman gambut", "Peta FEG KLH; peta kedalaman BBSDLP (Anda dkk., 2021)", "Prioritas, penimbunan kanal"],
        ["Area terbakar dan titik panas", "Peta area terbakar KLH 2015–2026; VIIRS 375 m (Schroeder dkk., 2014)", "Prioritas, revegetasi, sumur bor"],
        ["Tutupan lahan 2022 dan status kerusakan gambut 2024", "Peta integrasi tematik PPEG KLH (April 2026): tutupan lahan 2022, "
         "status kerusakan ekosistem gambut (SKEG) 2024", "Lampiran profil KHG (revegetasi)"],
        ["Hujan dan evapotranspirasi", "CHIRPS (Funk dkk., 2015); MOD16 (Mu dkk., 2011); ERA5 (Hersbach dkk., 2020)", "Neraca air"],
        ["Muka air tanah", "Stasiun SiTMAT di titik penaatan (Permen LHK P.15/2017)", "Defisit pasokan air per KHG"],
        ["Kawasan hutan", "Peta kawasan hutan 1:250.000 KLHK, 2023", "Pemisahan hasil di dalam dan di luar kawasan hutan"],
        ["Izin usaha", "Peta izin usaha KLH 2025 (PBPH, perkebunan, perhutanan sosial, tambang)", "Prioritas (kompleksitas); lampiran profil KHG"],
        ["Batas desa", "Batas desa/kelurahan 2023 (KLH)", "Desa sasaran revitalisasi (R3)"],
        ["Desa sasaran dan desa program", "Desa target pemulihan ekosistem gambut (KLH); desa DMPG (SiTMAT) dan DPG (BRG)", "Revitalisasi (R3)"],
        ["Penduduk", "WorldPop 2020, 1 km (WorldPop, 2020)", "Jumlah paket revitalisasi per desa"],
        ["Jalan dan sungai", "Peta Rupabumi Indonesia (BIG)", "Lampiran profil KHG"],
        ["Citra satelit", "Google (citra satelit, dengan atribusi)", "Latar peta lampiran profil KHG"],
        ["Harga satuan", "Perdirjen PPKL P.16/2022; sumber lain untuk revegetasi, pompa, dan revitalisasi (bagian 3.10)", "Anggaran"],
    ], [
        ["KHG boundaries", "National KHG map, SK.129/2017", "Analysis boundary and recap"],
        ["Canal network and canal class (primary, secondary, tertiary)", "Canal map of KLH and BRGM (Peat and Mangrove Restoration Agency)",
         "Sub-KHG, block design, canal infill"],
        ["Existing blocks", "BRGM rewetting infrastructure data", "Taken into account when placing blocks"],
        ["Elevation models", "DeltaDTM (Pronk et al., 2024), DEMNAS (Julzarika & Harintaka, 2019), LiDAR from KLHK (former Ministry of "
         "Environment and Forestry)", "Sub-KHG, canal profiles, block locations"],
        ["Satellite ground points", "ICESat-2 ATL08 (Neuenschwander & Pitts, 2019)", "Height correction of the DEM"],
        ["Land cover", "ESA WorldCover 2021 (Zanaga et al., 2022)", "DEM correction, interception in the water balance"],
        ["Peat ecosystem function and peat depth", "KLH peat ecosystem function map (FEG); peat depth map of BBSDLP, Ministry of "
         "Agriculture (Anda et al., 2021)", "Priority, canal infill"],
        ["Burned areas and hotspots", "KLH burned area maps 2015–2026; VIIRS 375 m (Schroeder et al., 2014)", "Priority, revegetation, deep wells"],
        ["Land cover 2022 and peat damage status 2024", "KLH integrated thematic map (PPEG, April 2026): land cover 2022, peat ecosystem "
         "damage status (SKEG) 2024", "KHG profile annex (revegetation)"],
        ["Rainfall and evapotranspiration", "CHIRPS (Funk et al., 2015); MOD16 (Mu et al., 2011); ERA5 (Hersbach et al., 2020)",
         "Water balance"],
        ["Groundwater level", "SiTMAT groundwater monitoring stations at compliance points (Permen LHK P.15/2017)",
         "Water supply deficit per KHG"],
        ["Forest estate", "KLHK forest area map, 1:250,000, 2023", "Splitting results inside and outside the forest estate"],
        ["Business licences", "KLH business licence map 2025 (PBPH forestry licences, plantations, social forestry, mining)",
         "Priority (complexity); KHG profile annex"],
        ["Village boundaries", "Village boundaries (desa/kelurahan) 2023 (KLH)", "Target villages for revitalisation (R3)"],
        ["Target and programme villages", "Peat ecosystem restoration target villages (KLH); DMPG villages (*Desa Mandiri Peduli Gambut*, "
         "SiTMAT) and DPG villages (*Desa Peduli Gambut*, BRG, the former Peat Restoration Agency)", "Revitalisation (R3)"],
        ["Population", "WorldPop 2020, 1 km (WorldPop, 2020)", "Number of revitalisation packages per village"],
        ["Roads and rivers", "Rupabumi Indonesia base map (BIG, Geospatial Information Agency)", "KHG profile annex"],
        ["Satellite imagery", "Google (satellite imagery, with attribution)", "Background of the KHG profile maps"],
        ["Unit prices", "Perdirjen PPKL P.16/2022 (KLH cost standard for rewetting infrastructure); other sources for revegetation, pumps "
         "and revitalisation (section 3.10)", "Budget"],
    ]), tr("Data utama.", "Main data."), widths=[4.6, 6.3, 5.5])

    # ------------------------------------------------------------ 3 metode
    D.h1(tr("Metode", "Methods"))
    D.h2(tr("3.1  Alur kerja", "3.1  Workflow"))
    D.p(tr(f"Setiap KHG melalui lima tahap yang sama, dengan program dan parameter yang sama (Gambar {G()}). Setiap tahap memakai hasil tahap "
           "sebelumnya, sehingga ketelitian model elevasi di tahap pertama ikut menentukan hasil akhir.",
           f"Every KHG goes through the same five steps, with the same programs and settings (Figure {G()}). Each step uses the results of "
           "the step before, so the accuracy of the elevation model in the first step also shapes the final result."))
    D.figure(drawio("alur_kerja"), tr("Alur analisis untuk setiap KHG.", "The analysis steps for each KHG."))

    D.h2(tr("3.2  Model elevasi", "3.2  Elevation model"))
    D.p(tr("Penempatan sekat bergantung pada beda tinggi di sepanjang kanal, padahal kubah gambut sangat landai: kemiringannya umumnya kurang "
           "dari 1–2 m per km (Ritzema dkk., 2014; Wösten dkk., 2008). DEM satelit yang tersedia secara nasional mengukur permukaan, termasuk "
           "tajuk pohon, dan galatnya lebih besar dari beda tinggi itu (Julzarika & Harintaka, 2019; Susetyo, 2023; Hawker dkk., 2022). Karena "
           "itu setiap DEM dikoreksi dalam tiga langkah:",
           "Where blocks go depends on the height differences along a canal, but peat domes are very flat: their slope is usually less than "
           "1–2 m per km (Ritzema et al., 2014; Wösten et al., 2008). The satellite DEMs that cover the whole country measure the top surface, "
           "including tree crowns, and their errors are larger than these height differences (Julzarika & Harintaka, 2019; Susetyo, 2023; "
           "Hawker et al., 2022). Each DEM was therefore corrected in three steps:"))
    D.bullets(tr([
        "tinggi tajuk dikurangkan menurut tutupan lahan dan peta tinggi kanopi;",
        "permukaan disesuaikan dengan titik tanah dari satelit laser ICESat-2 (Neuenschwander & Pitts, 2019), yang mengukur tanah di bawah "
        "tajuk;",
        "permukaan dihaluskan ke skala kubah gambut, sehingga bintik galat kecil hilang tetapi bentuk kubah tetap.",
    ], [
        "the height of the tree canopy was subtracted, based on land cover and a canopy height map;",
        "the surface was adjusted to ground points from the ICESat-2 laser satellite (Neuenschwander & Pitts, 2019), which measures the "
        "ground below the canopy;",
        "the surface was smoothed to the scale of a peat dome, so that small error spots disappear but the shape of the dome is kept.",
    ]))
    D.p(tr(f"Di dua KHG yang memiliki LiDAR, DeltaDTM setelah koreksi paling mendekati LiDAR, dengan galat beda tinggi 0,47–0,64 m pada jarak 1 km; "
           f"DEMNAS dan model global lain 1,7–2,5 m (Tim GIS RE-PEAT, 2026). Gambar {G()} memperlihatkan perbedaannya di salah satu KHG tersebut. "
           f"Untuk 337 KHG dipakai DeltaDTM terkoreksi di {n['dem'].get('deltadtm', 0)} KHG, DEMNAS terkoreksi di {n['dem'].get('demnas', 0)} KHG "
           f"(yang tidak tercakup DeltaDTM), dan LiDAR di {n['dem'].get('lidar', 0)} KHG.",
           f"In two KHG that have LiDAR (an airborne laser survey of the ground), the corrected DeltaDTM came closest to LiDAR. Its error in "
           f"height difference was 0.47–0.64 m over a distance of 1 km; for DEMNAS and other global models it was 1.7–2.5 m (RE-PEAT GIS "
           f"Team, 2026). Figure {G()} shows the difference in one of these KHG. For the 337 KHG, the corrected DeltaDTM was used in "
           f"{n['dem'].get('deltadtm', 0)} KHG, the corrected DEMNAS in {n['dem'].get('demnas', 0)} KHG (those not covered by DeltaDTM) "
           f"and LiDAR in {n['dem'].get('lidar', 0)} KHG."))
    D.figure(fig("dem_banding"),
             tr("Model elevasi di satu jendela KHG Mendahara–Batanghari dengan skala warna yang sama. DEMNAS asli memuat tajuk pohon dan "
                "pola kebun; setelah koreksi galatnya masih besar. DeltaDTM terkoreksi paling dekat dengan LiDAR, yang dipakai sebagai rujukan. "
                "Celah pada profil adalah sungai atau wilayah tanpa data LiDAR.",
                "Elevation models in one window of KHG Mendahara–Batanghari, on the same colour scale. The original DEMNAS shows tree crowns "
                "and plantation patterns; after correction its error is still large. The corrected DeltaDTM is closest to LiDAR, which is "
                "used as the reference. Gaps in the profile are rivers or areas without LiDAR data."))

    D.h2(tr("3.3  Sub-KHG dan prioritasnya", "3.3  Sub-KHG and their priority"))
    D.p(tr("KHG dibagi menjadi sub-KHG: wilayah yang airnya mengalir ke ruas kanal primer, kanal sekunder, atau sungai yang sama, dengan batas "
           "mengikuti punggung aliran pada DEM. Cara ini mengikuti kajian neraca air KHG Kahayan–Sebangau (LKFT UGM, 2021). Uji kestabilan "
           "menunjukkan pembagian ini terutama ditentukan oleh jaringan kanal sehingga tidak banyak berubah antar-DEM.",
           "Each KHG is divided into sub-KHG: areas whose water drains to the same primary canal reach, secondary canal reach or river. "
           "Their boundaries follow the drainage divides on the DEM. This follows the water balance study of KHG Kahayan–Sebangau (LKFT "
           "UGM, 2021). A stability test showed that the division depends mainly on the canal network, so it changes little from one DEM "
           "to another."))
    D.p(tr("Setiap sub-KHG diberi skor kebutuhan intervensi dari indikator kebakaran, kerapatan kanal, kekurangan sekat (aturan IPG), jarak ke air, "
           "dan kekeringan, ditambah bobot lebih kecil untuk nilai yang terancam (kedalaman gambut, fungsi lindung, hutan). Indikator diskalakan "
           "0–1 lalu dirata-rata berbobot, cara baku untuk indeks komposit (OECD, 2008); pendekatan prioritas ini mengembangkan Cahyono dkk. (2022). "
           "Sub-KHG lalu dikelompokkan menjadi kebutuhan tinggi, sedang, dan rendah.",
           "Each sub-KHG gets a score for its need for intervention. The score uses indicators of fire, canal density, block shortfall "
           "(IPG rule), distance to water and dryness, plus a smaller weight for the values at risk (peat depth, protection function, "
           "forest). The indicators are scaled from 0 to 1 and combined as a weighted average, the standard method for composite indices "
           "(OECD, 2008); this priority approach builds on Cahyono et al. (2022). The sub-KHG are then grouped into high, medium and low "
           "need."))

    D.h2(tr("3.4  Neraca air", "3.4  Water balance"))
    D.p(tr("Neraca air menjawab dua pertanyaan: kapan sebuah KHG kekurangan air, dan berapa banyak air yang harus dipasok agar muka air tanah "
           "tetap terjaga. Keduanya dihitung terpisah karena di gambut yang dikelola, muka air tanah lebih banyak ditentukan oleh pengelolaan "
           "air (pintu air, pasang surut, pompa) daripada oleh cuaca (Tim GIS RE-PEAT, 2026).",
           "The water balance answers two questions: when is a KHG short of water, and how much water must be supplied to keep the "
           "groundwater level up? The two are calculated separately because in managed peatland the groundwater level depends more on "
           "water management (water gates, tides, pumps) than on the weather (RE-PEAT GIS Team, 2026)."))
    D.h3(tr("Neraca iklim per sub-KHG", "Climate balance per sub-KHG"))
    D.p(tr("Untuk setiap sub-KHG dan setiap bulan, 2018–2025, dihitung sisa air dari hujan setelah dikurangi intersepsi tajuk, limpasan, dan "
           "evapotranspirasi (penguapan dari tanah dan tumbuhan):",
           "For each sub-KHG and each month from 2018 to 2025, we calculated the water left from rainfall after subtracting what the "
           "canopy holds (interception), runoff and evapotranspiration (evaporation from soil and plants):"))
    D.eq(tr("NA = P × (1 − I) × (1 − C) − ET", "NA = P × (1 − I) × (1 − C) − ET"), tr([
        "NA  neraca air bulanan sub-KHG (mm); negatif berarti bulan defisit;",
        "P  hujan bulanan, rata-rata KHG, dari CHIRPS (Funk dkk., 2015), dijumlahkan per dasarian (10 hari);",
        "I  bagian hujan yang tertahan tajuk: jumlah luas tiap tutupan lahan (Zanaga dkk., 2022) dikali nilai intersepsinya, "
        "yaitu hutan dan mangrove 16,4%, semak 8%, lahan basah herba 5%, rumput dan pertanian 3% (LKFT UGM, 2021);",
        "C  koefisien limpasan ke kanal, 0,12 (rentang 0,07–0,18 dari pengukuran di Pulau Padang; LKFT UGM, 2021);",
        "ET  evapotranspirasi sub-KHG dari MOD16 (Mu dkk., 2011). Nilai tahunannya, 1.385–1.441 mm, sesuai dengan pengukuran menara "
        "fluks di gambut Kalimantan Tengah, 1.374–1.636 mm (Hirano dkk., 2015).",
    ], [
        "NA  monthly water balance of the sub-KHG (mm); a negative value means a deficit month;",
        "P  monthly rainfall, KHG average, from CHIRPS (Funk et al., 2015), summed per 10-day period;",
        "I  share of rainfall held by the canopy: the area share of each land cover class (Zanaga et al., 2022) times its interception "
        "value, namely forest and mangrove 16.4%, shrubs 8%, herbaceous wetland 5%, grass and farmland 3% (LKFT UGM, 2021);",
        "C  share of rainfall that runs off to the canals (runoff coefficient), 0.12 (range 0.07–0.18 from measurements on Pulau "
        "Padang; LKFT UGM, 2021);",
        "ET  evapotranspiration of the sub-KHG from MOD16 (Mu et al., 2011). Its annual value, 1,385–1,441 mm, matches flux tower "
        "measurements on peat in Central Kalimantan, 1,374–1,636 mm (Hirano et al., 2015).",
    ]))
    ne, ets = n["neraca"], {k.split()[0].lower(): v for k, v in n["et_sumber_det"].items()}
    D.p(tr(f"Gambar {G()} memperlihatkan cara kerjanya di KHG Mendahara–Batanghari. Pada satu sub-KHG, rata-rata hujan "
           f"{f0(ne['P'])} mm per bulan; {f0(ne['int_mm'])} mm tertahan tajuk, {f0(ne['runoff_mm'])} mm mengalir ke kanal, dan "
           f"{f0(ne['ET'])} mm menguap, sehingga tersisa {f0(ne['NA'])} mm (panel A). Rata-rata tahunan menyembunyikan musim: neraca "
           f"bulanan menjadi negatif pada {', '.join(ne['bulan_defisit'])} (panel C), dan setiap sub-KHG mengalami "
           f"{f1(ne['defisit_min'], 1)}–{f1(ne['defisit_max'], 1)} bulan defisit per tahun (panel B). Perbedaan antar-sub-KHG terutama "
           "berasal dari tutupan lahan dan evapotranspirasi, karena hujan diambil sebagai rata-rata KHG.",
           f"Figure {G()} shows how this works in KHG Mendahara–Batanghari. In one sub-KHG, mean rainfall is {f0(ne['P'])} mm per month. "
           f"Of this, {f0(ne['int_mm'])} mm is held by the canopy, {f0(ne['runoff_mm'])} mm runs off to the canals and {f0(ne['ET'])} mm "
           f"evaporates, leaving {f0(ne['NA'])} mm (panel A). The yearly average hides the seasons: the monthly balance turns negative in "
           f"{', '.join(BULAN_EN[BULAN3_ID.index(m)] for m in ne['bulan_defisit'])} (panel C), and each sub-KHG has "
           f"{f1(ne['defisit_min'], 1)}–{f1(ne['defisit_max'], 1)} deficit months per year (panel B). The differences between sub-KHG come "
           "mainly from land cover and evapotranspiration, because rainfall is taken as the KHG average."))
    D.figure(fig("neraca_iklim"),
             tr("Neraca iklim di KHG Mendahara–Batanghari, 2018–2025 (CHIRPS, MOD16, WorldCover). A: suku-suku rumus untuk satu sub-KHG, "
                "rata-rata bulanan; B: jumlah bulan defisit per tahun tiap sub-KHG; C: kalender neraca bulanan, bulan di bawah nol adalah "
                "bulan defisit.",
                "Climate balance in KHG Mendahara–Batanghari, 2018–2025 (CHIRPS, MOD16, WorldCover). A: the terms of the formula for one "
                "sub-KHG, monthly mean; B: number of deficit months per year in each sub-KHG; C: calendar of the monthly balance; months "
                "below zero are deficit months."))
    D.p(tr(f"Hasilnya adalah kalender bulan kering setiap KHG dan jumlah bulan defisit per tahun. Evapotranspirasi MOD16 dipakai di "
           f"{ets.get('mod16', 0)} KHG; di {ets.get('wapor', 0)} KHG lainnya neraca dihitung dengan WaPOR v3 (FAO), "
           "yang nilainya sekitar 20% lebih rendah dari MOD16 sehingga neracanya sedikit lebih basah. Data satelit ini cukup untuk tingkat KHG; urutan antar-sub-KHG hanya dipakai bila dua produk evapotranspirasi "
           "(MOD16 dan WaPOR) memberi urutan yang sama.",
           f"The result is a calendar of dry months for each KHG and the number of deficit months per year. MOD16 evapotranspiration was "
           f"used in {ets.get('mod16', 0)} KHG. In the other {ets.get('wapor', 0)} KHG the balance was calculated with WaPOR v3 (FAO), whose "
           "values are about 20% lower than MOD16, so the balance there is slightly wetter. These satellite data are good enough at KHG "
           "level. The ranking between sub-KHG is used only where the two evapotranspiration products (MOD16 and WaPOR) put them in the "
           "same order."))
    D.h3(tr("Defisit pasokan air per KHG", "Water supply deficit per KHG"))
    D.p(tr("Di KHG yang memiliki stasiun SiTMAT, defisit musim kemarau 2026 dihitung dari neraca massa muka air tanah yang teramati. Air yang "
           "hilang karena cuaca dikurangi air yang dilepas oleh turunnya muka air tanah; sisanya harus datang dari luar, melalui kanal, "
           "pintu air, atau pompa:",
           "In KHG with SiTMAT groundwater monitoring stations, the deficit of the 2026 dry season is calculated from a mass balance of the "
           "observed groundwater level. The water lost to the weather, minus the water released as the groundwater level falls, is the "
           "amount that must come from outside: through canals, water gates or pumps:"))
    D.eq(tr("Defisit = maks(0;  −Σ(P − E) − Sy × Δz)", "Deficit = max(0;  −Σ(P − E) − Sy × Δz)"), tr([
        "Σ(P − E)  jumlah hujan dikurangi evaporasi harian ERA5 (Hersbach dkk., 2020), rata-rata KHG, 1 Juni sampai akhir data (paling lambat "
        "31 Oktober) (mm);",
        "Δz  turunnya rata-rata muka air tanah di stasiun SiTMAT antara 7 hari pertama dan 7 hari terakhir (mm); stasiun dipakai bila "
        "datanya ada pada sedikitnya separuh hari;",
        "Sy  hasil jenis (specific yield) gambut, bagian volume yang airnya lepas ketika muka air turun: 0,15 (rentang 0,10–0,20).",
    ], [
        "Σ(P − E)  sum of daily rainfall minus ERA5 evaporation (Hersbach et al., 2020), KHG average, from 1 June to the end of the data "
        "(31 October at the latest) (mm);",
        "Δz  fall in the mean groundwater level at the SiTMAT stations between the first 7 days and the last 7 days (mm); a station is "
        "used if it has data on at least half of the days;",
        "Sy  specific yield of the peat, the share of its volume that releases water when the water level falls: 0.15 (range 0.10–0.20).",
    ]))
    dx = n["defisit_ex1"]
    D.p(tr(f"Volume defisit = defisit × luas KHG. Contohnya, KHG Mendahara–Batanghari membutuhkan sekitar {f0(dx['defisit_2026_mm'])} mm, atau "
           f"{f0(dx['defisit_2026_juta_m3'])} juta m³, dari luar neraca hujan selama musim kemarau 2026 ({f0(dx['stasiun_sitmat'])} stasiun). Defisit tersedia untuk {n['deficit_khg']} KHG. Neraca air tidak "
           "mengubah jumlah sekat; ia dipakai untuk menilai apakah sekat saja cukup atau sub-KHG juga perlu pasokan air (bagian 3.8).",
           f"Deficit volume = deficit × KHG area. For example, KHG Mendahara–Batanghari needed about {f0(dx['defisit_2026_mm'])} mm, or "
           f"{f0(dx['defisit_2026_juta_m3'])} million m³, from outside the rainfall balance during the 2026 dry season "
           f"({f0(dx['stasiun_sitmat'])} stations). The deficit is available for {n['deficit_khg']} KHG. The water balance does not change "
           "the number of blocks. It is used to judge whether blocks alone are enough or whether a sub-KHG also needs a water supply "
           "(section 3.8)."))

    D.h2(tr("3.5  Dua jenis sekat", "3.5  Two types of block"))
    D.p(tr(f"Desain rinci membutuhkan profil muka tanah setiap kanal dan perhitungan muka air kanal, sehingga dilakukan di sub-KHG dengan prioritas "
           f"tertinggi (umumnya lima per KHG). Sub-KHG lain tetap memerlukan sekat untuk anggaran. Karena itu ada dua jenis sekat yang dilaporkan "
           f"terpisah (Gambar {G()}).",
           f"A detailed design needs the ground profile of every canal and a calculation of the canal water level, so it is done in the "
           f"sub-KHG with the highest priority (usually five per KHG). The other sub-KHG still need blocks in the budget. There are "
           f"therefore two types of block, reported separately (Figure {G()})."))
    D.figure(drawio("dua_jenis_sekat"), tr("Pembagian sekat terhitung dan sekat perkiraan, serta intervensi lain per sub-KHG.",
                                           "How blocks are split into computed and estimated blocks, and the other interventions per "
                                           "sub-KHG."), width=14.5)

    D.h2(tr("3.6  Sekat terhitung: memilih sekat yang paling menaikkan muka air kanal",
            "3.6  Computed blocks: choosing the blocks that raise the canal water level most"))
    D.p(tr("Sebuah sekat bekerja dengan menahan air di kanal. Tanpa sekat, muka air kanal di musim kemarau turun jauh di bawah permukaan "
           "gambut dan menarik muka air tanah di sekitarnya. Dengan sekat, air di hulu sekat tertahan setinggi mercunya. Semakin tinggi dan "
           "semakin panjang ruas kanal yang muka airnya naik, semakin besar manfaat sekat itu. Ukuran inilah, *kenaikan muka air kanal*, yang "
           "dipakai untuk memilih sekat (Urzainki dkk., 2020). Prosesnya empat langkah:",
           "A block works by holding water in the canal. Without blocks, the canal water level in the dry season falls far below the peat "
           "surface and pulls down the groundwater around it. With a block, the water upstream is held up to the height of its crest. The "
           "more the water rises, and the longer the stretch of canal where it rises, the greater the benefit of the block. This measure, "
           "the *rise in canal water level*, is used to choose blocks (Urzainki et al., 2020). The process has four steps:"))
    D.p(tr("**1. Profil kanal.** Kanal primer dan sekunder di sub-KHG terpilih dirapikan (ujung yang terputus disambung, kanal dipotong menjadi "
           "ruas), lalu muka tanah di tepi kanal dibaca dari DTM setiap 5 m. Sekat yang sudah ada dalam jarak 30 m dari kanal ditempatkan pada "
           "kanal dan dihitung sebagai sekat terbangun.",
           "**1. Canal profiles.** Primary and secondary canals in the selected sub-KHG are cleaned up (broken ends are joined and canals are "
           "cut into reaches). The ground level at the canal bank is then read from the DTM every 5 m. Existing blocks within 30 m of a "
           "canal are moved onto the canal and counted as built blocks."))
    D.p(tr("**2. Usulan sekat dengan aturan beda tinggi.** Setiap kanal ditelusuri dari hilir ke hulu. Sekat diusulkan di titik tempat muka "
           "tanah sudah naik 0,4 m dari sekat sebelumnya, sesuai batas muka air 0,4 m (PP 57/2016) dan gagasan titik sama-tinggi dalam Panduan "
           "Teknis GIS Rewetting KLH. Jarak antarsekat baru paling dekat 500 m (Panduan KLH), dan sekat yang sudah ada mengatur ulang hitungan. "
           "Sekat berjenjang seperti ini juga dipakai dalam penyekatan di Kalimantan Tengah dan Riau (Ritzema dkk., 2014; Suryadi dkk., 2021; "
           "Sutikno dkk., 2023), dan kajian model penyekatan menunjukkan bahwa jarak dan lokasi sekat menentukan seberapa tinggi muka air "
           "dapat dinaikkan (Jaenicke dkk., 2010; Putra dkk., 2022).",
           "**2. Candidate blocks from the height rule.** Each canal is followed from downstream to upstream. A block is proposed where the "
           "ground has risen 0.4 m above the previous block. This matches the 0.4 m water-level limit (PP 57/2016) and the idea of "
           "equal-height points in KLH's GIS Rewetting Technical Guide. New blocks are at least 500 m apart (KLH guide), and an existing "
           "block restarts the count. Such stepped blocking has also been used in Central Kalimantan and Riau (Ritzema et al., 2014; Suryadi "
           "et al., 2021; Sutikno et al., 2023). Modelling studies show that the spacing and location of blocks decide how far the water "
           "level can be raised (Jaenicke et al., 2010; Putra et al., 2022)."))
    D.p(tr("**3. Menghitung kenaikan muka air kanal.** Untuk setiap usulan dihitung berapa air yang ditahannya:",
           "**3. Calculating the rise in canal water level.** For each candidate, we calculate how much water it holds:"))
    D.bullets(tr([
        "tanpa sekat, muka air kanal di musim kemarau dianggap 1,0 m di bawah muka tanah;",
        "sekat menahan air sampai mercunya, yaitu muka tanah di lokasi sekat dikurangi 0,4 m;",
        "di hulu sekat, setiap titik kanal yang muka airnya lebih rendah dari mercu naik sampai setinggi mercu, tetapi tidak melebihi muka tanah;",
        "manfaat sekat = kenaikan muka air × panjang ruas yang naik, dijumlahkan di seluruh jaringan kanal (m²).",
    ], [
        "without blocks, the canal water level in the dry season is assumed to be 1.0 m below the ground;",
        "a block holds water up to its crest, which is the ground level at the block minus 0.4 m;",
        "upstream of the block, every point of the canal where the water is lower than the crest rises to the crest height, but not "
        "above the ground;",
        "benefit of a block = rise in water level × length of the reach that rises, summed over the whole canal network (m²).",
    ]))
    D.p(tr("**4. Memilih sekat secara bertahap (optimasi).** Usulan tidak semuanya sama bergunanya: di kanal yang datar, satu sekat sudah "
           "menaikkan muka air di ruas yang panjang, dan sekat berikutnya hanya menambah sedikit. Karena itu sekat dipilih satu per satu: setiap "
           "kali dipilih sekat yang memberi *tambahan* kenaikan terbesar, dengan memperhitungkan sekat yang sudah terpilih. Pemilihan berhenti "
           "setelah sekat terpilih memberi 90% dari kenaikan seluruh usulan. Usulan selebihnya dicatat sebagai sekat bermanfaat kecil dan tidak "
           "dianggarkan. Di luar 90%, air yang ditahan setiap sekat tambahan turun 2,4–5 kali, dan susunan hasil pilihan menahan 1,9–2,5 kali "
           "lebih banyak air per sekat daripada semua usulan (Tim GIS RE-PEAT, 2026).",
           "**4. Choosing blocks one at a time (optimisation).** Not all candidates are equally useful. On a flat canal one block already "
           "raises the water over a long reach, and the next block adds little. Blocks are therefore chosen one by one: each time, the block "
           "that gives the largest *additional* rise is chosen, taking into account the blocks already chosen. The selection stops when the "
           "chosen blocks give 90% of the rise of all candidates. The other candidates are recorded as low-benefit blocks and are not "
           "budgeted. Beyond 90%, the water held by each extra block drops by a factor of 2.4–5, and the chosen set holds 1.9–2.5 times "
           "more water per block than all candidates together (RE-PEAT GIS Team, 2026)."))
    if n.get("sekat_di_luar_khg"):
        D.p(tr(f"Model desain juga menelusuri kanal di zona tepi 600 m di luar batas KHG agar kanal yang keluar-masuk batas tidak terputus. "
               f"Usulan sekat yang jatuh di zona tepi itu ({f0(n['sekat_di_luar_khg'])} titik) disisihkan sebelum langkah 4, sehingga tidak ikut dipilih "
               f"dan tidak dihitung dalam jumlah sekat dan anggaran KHG tersebut; "
               f"{f0(n.get('sekat_di_luar_khg_tetangga', 0))} di antaranya berada di KHG tetangga yang sudah memiliki desain sendiri. Lokasinya "
               f"tetap tersedia di lapisan *sekat_di_luar_khg*.",
               f"The design model also follows canals into a 600 m edge zone outside the KHG boundary, so that canals that cross the "
               f"boundary are not cut. Candidate blocks that fall in this edge zone ({f0(n['sekat_di_luar_khg'])} points) are set aside "
               f"before step 4. They are not chosen and are not counted in the number of blocks or the budget of that KHG. "
               f"{f0(n.get('sekat_di_luar_khg_tetangga', 0))} of them lie in a neighbouring KHG that has its own design. Their locations "
               f"are still available in the *sekat_di_luar_khg* layer."))
    D.p(tr(f"Gambar {G()} memperlihatkan langkah 3 dan 4 di KHG {e1['Nama KHG']}. Di {th['subkhg']} sub-KHG terpilih, aturan beda tinggi "
           f"mengusulkan {f0(th['usulan'])} sekat; {f0(th['terpilih'])} di antaranya memberi {f1(100 * th['share_kept'], 0)}% dari seluruh kenaikan "
           f"muka air kanal ({f0(th['rise_kept_m2'])} dari {f0(th['rise_all_m2'])} m²). Sekat dengan manfaat terbesar menahan air di ruas yang "
           f"panjang; sekat ke-100 dan seterusnya hanya menambah sedikit.",
           f"Figure {G()} shows steps 3 and 4 in KHG {e1['Nama KHG']}. In the {th['subkhg']} selected sub-KHG, the height rule proposed "
           f"{f0(th['usulan'])} blocks; {f0(th['terpilih'])} of them give {f1(100 * th['share_kept'], 0)}% of the total rise in canal water "
           f"level ({f0(th['rise_kept_m2'])} of {f0(th['rise_all_m2'])} m²). The blocks with the largest benefit hold water over long "
           f"reaches; the 100th block and those after it add little."))
    D.figure(fig("sekat_terhitung"),
             tr("A: muka tanah, muka air kanal musim kemarau tanpa sekat, dan muka air setelah sekat pada satu kanal di KHG Mendahara–Batanghari, "
                "dihitung dengan aturan langkah 3 untuk kanal ini saja. B: seluruh usulan sekat di KHG ini diurutkan menurut tambahan kenaikan "
                "muka air; merah = terpilih, abu-abu = tidak dipilih; garis = kenaikan kumulatif.",
                "A: ground level, dry-season canal water level without blocks, and water level with blocks on one canal in KHG "
                "Mendahara–Batanghari, calculated with the step 3 rules for this canal alone. B: all candidate blocks in this KHG, ranked "
                "by their additional rise in water level; red = chosen, grey = not chosen; line = cumulative rise."))
    D.p(tr(f"Setiap sekat terhitung membawa urutan manfaatnya (kolom *benefit_rank* pada lapisan spasial), sehingga pembangunan bertahap dapat "
           f"dimulai dari sekat nomor 1. Untuk anggaran yang sangat terbatas, model juga mencari kombinasi terbaik dari sejumlah kecil sekat "
           f"dengan algoritme genetika dan *simulated annealing* (Urzainki dkk., 2020). Di KHG ini, {th['opt_n']} sekat pilihan algoritme menaikkan "
           f"muka air kanal {f1(th['opt_vs_random'], 1)} kali lebih banyak daripada {th['opt_n']} sekat yang dipilih acak.",
           f"Every computed block carries its benefit rank (column *benefit_rank* in the spatial layer), so construction in stages can "
           f"start from block number 1. For very small budgets, the model also searches for the best combination of a small number of "
           f"blocks, using a genetic algorithm and *simulated annealing* (two standard search methods; Urzainki et al., 2020). In this KHG, "
           f"{th['opt_n']} blocks chosen by the algorithm raise the canal water level {f1(th['opt_vs_random'], 1)} times more than "
           f"{th['opt_n']} blocks chosen at random."))
    D.box(tr("Apa bedanya dengan menyekat pada jarak tetap", "How this differs from blocking at fixed spacing"), tr([
        "- Jarak tetap (misalnya setiap 500 m) memberi jumlah sekat yang sama di kanal datar dan kanal curam. Di sini jumlah dan lokasi sekat "
        "mengikuti beda tinggi muka tanah di setiap kanal.",
        "- Setiap sekat dinilai dari air yang benar-benar ditahannya, sehingga sekat yang tumpang tindih manfaatnya tidak dianggarkan.",
        "- Hasilnya adalah daftar berurutan: bila anggaran berkurang, sekat yang dibangun lebih dulu adalah yang paling efektif.",
        "- Model ini hanya memakai muka tanah dan aturan muka air sederhana, tanpa aliran dan rembesan; manfaat sebenarnya perlu diperiksa "
        "di lapangan (bagian 6).",
    ], [
        "- Fixed spacing (for example every 500 m) gives the same number of blocks on flat and on steep canals. Here the number and "
        "location of blocks follow the difference in ground height along each canal.",
        "- Each block is judged by the water it actually holds, so blocks whose benefits overlap are not budgeted.",
        "- The result is a ranked list: if the budget is cut, the blocks built first are the most effective ones.",
        "- The model uses only the ground level and a simple water-level rule, without flow or seepage; the real benefit needs to be "
        "checked in the field (section 6).",
    ]))

    D.h2(tr("3.7  Sekat perkiraan", "3.7  Estimated blocks"))
    D.p(tr("Di sub-KHG yang tidak didesain rinci, jumlah dan lokasi sekat dihitung dengan aturan IPG yang diterapkan pada setiap kanal primer "
           "dan sekunder. Muka tanah di sepanjang kanal diambil dari DTM yang dirata-ratakan dalam jendela 1 km, karena di gambut yang datar "
           "selisih tinggi antara sel 30 m yang bertetangga lebih banyak berisi galat DEM daripada lereng sebenarnya; rata-rata 1 km mengikuti "
           "bentuk kubah gambut (Ritzema dkk., 2014). Setiap kanal lalu ditelusuri dari ujung hilir:",
           "In sub-KHG without a detailed design, the number and location of blocks are calculated with the IPG rule, applied to every "
           "primary and secondary canal. The ground level along the canal is taken from the DTM averaged over a 1 km window. On flat peat, "
           "the height difference between neighbouring 30 m cells is more DEM error than real slope, while a 1 km average follows the shape "
           "of the peat dome (Ritzema et al., 2014). Each canal is then followed from its downstream end:"))
    D.bullets(tr([
        "satu sekat di titik terendah (outlet) tiap jaringan kanal, karena menyekat outlet menghentikan pengeringan seluruh jaringan;",
        "satu sekat setiap muka tanah melintasi garis kontur kelipatan 0,4 m, naik maupun turun, sehingga beda tinggi antara dua sekat "
        "paling besar 0,4 m;",
        "satu sekat setelah 2 km kanal datar tanpa melintasi kontur, dan jarak antarsekat paling dekat 50 m;",
        "sekat yang sudah ada dalam jarak 100 m dari kanal dihitung sebagai sekat dan mengatur ulang hitungan.",
    ], [
        "one block at the lowest point (outlet) of each canal network, because blocking the outlet stops the whole network from draining;",
        "one block wherever the ground crosses a contour line at a multiple of 0.4 m, going up or down, so that the height difference "
        "between two blocks is at most 0.4 m;",
        "one block after 2 km of flat canal without a contour crossing; blocks are at least 50 m apart;",
        "existing blocks within 100 m of a canal count as blocks and restart the count.",
    ]))
    kelas = pr["kelas"].lower().replace("kanal ", "")
    D.p(tr(f"Gambar {G()} memperlihatkan aturan ini pada satu kanal {kelas} sepanjang "
           f"{f1(pr['panjang_km'], 1)} km: {pr['n_sekat']} sekat, yaitu satu di outlet, {pr['n_kontur']} di persilangan kontur, dan {pr['n_maks']} "
           "setelah 2 km tanpa persilangan. Lokasi ini indikatif, karena hanya muka tanah yang dipakai, bukan muka air dan aliran kanal.",
           f"Figure {G()} shows this rule on one {KELAS_EN.get(kelas, kelas)} canal, {f1(pr['panjang_km'], 1)} km long: {pr['n_sekat']} "
           f"blocks, namely one at the outlet, {pr['n_kontur']} at contour crossings and {pr['n_maks']} after 2 km without a crossing. "
           "These locations are indicative, because only the ground level is used, not the canal water level or flow."))
    D.figure(fig("profil_kaskade"),
             tr("Penempatan sekat perkiraan pada satu kanal. Garis biru tipis: muka tanah dari DTM; garis hitam: muka tanah dirata-ratakan 1 km, "
                "yang dipakai aturan; garis kuning putus-putus: kontur setiap 0,4 m. Sekat ditempatkan di outlet dan di setiap persilangan garis "
                "hitam dengan kontur.",
                "Placement of estimated blocks on one canal. Thin blue line: ground level from the DTM; black line: ground level averaged "
                "over 1 km, which the rule uses; dashed yellow lines: contours every 0.4 m. Blocks are placed at the outlet and wherever the "
                "black line crosses a contour."))

    D.h2(tr("3.8  Intervensi lain dan anggaran", "3.8  Other interventions and budget"))
    D.p(tr(f"Sekat menahan air di kanal tetapi tidak menambah air di musim kemarau dan hanya membasahi lahan di dekat kanal (Urzainki dkk., 2023; "
           f"Taufik dkk., 2019). Air yang ditahan sekat di suatu sub-KHG dihitung sebagai kenaikan muka air kanal × hasil jenis 0,15 × jangkauan "
           f"pengaruh sekat 600 m dari kanal (Urzainki dkk., 2023), lalu dibandingkan dengan defisit (bagian 3.4). Setiap sub-KHG diberi satu "
           f"intervensi utama dengan aturan berurutan (Tabel {TB()}). Kuantitas setiap intervensi dikalikan harga satuan (Tabel {TB() + 1}). "
           "Harga rendah adalah harga swakelola, harga tinggi harga kontraktual, dan nilai tengah rata-rata keduanya. Luas revegetasi adalah "
           "luas yang pernah terbakar pada 2015–2026 di sub-KHG berintervensi revegetasi; luas yang sama menentukan jumlah sumur bor.",
           f"Blocks hold water in the canal, but they do not add water in the dry season and they only wet the land near the canal "
           f"(Urzainki et al., 2023; Taufik et al., 2019). The water held by blocks in a sub-KHG is calculated as the rise in canal water "
           f"level × specific yield 0.15 × a reach of 600 m from the canal over which blocks have an effect (Urzainki et al., 2023). It is "
           f"then compared with the deficit (section 3.4). Each sub-KHG is given one main intervention by rules applied in order (Table "
           f"{TB()}). The quantity of each intervention is multiplied by its unit price (Table {TB() + 1}). The low price is the price when "
           "the work is done by the government agency itself (*swakelola*), the high price is the contractor price, and the middle value "
           "is the average of the two. The revegetation area is the area burned in 2015–2026 in sub-KHG assigned to revegetation; the same "
           "area sets the number of deep wells."))
    D.table(tr(["Urutan", "Kondisi sub-KHG", "Intervensi"], ["Order", "Sub-KHG condition", "Intervention"]), tr([
        ["1", "Sedikitnya 50% berfungsi lindung gambut", "Penimbunan kanal: satu timbunan 50 m setiap 500 m kanal"],
        ["2", "Kering atau ≥25% pernah terbakar, dan kurang dari 40% lahan terjangkau kanal", "Revegetasi dan kesiapsiagaan api (sumur bor)"],
        ["3", "Lahan terjangkau kanal, sekat menahan kurang dari separuh defisit, ada air permanen ≤5 km", "Sekat dan pasokan air (pintu air atau pompa)"],
        ["4", "Seperti nomor 3, tetapi tanpa air di dekatnya dan lahan kering atau terbakar", "Sekat dan sumur bor"],
        ["5", "Lahan terjangkau kanal", "Sekat"],
        ["6", "Tidak satu pun di atas", "Pemeliharaan dan pemantauan"],
    ], [
        ["1", "At least 50% under the peat protection function", "Canal infill: one 50 m infill every 500 m of canal"],
        ["2", "Dry or ≥25% burned, and less than 40% of the land within reach of a canal", "Revegetation and fire preparedness (deep wells)"],
        ["3", "Land within reach of a canal, blocks hold less than half of the deficit, permanent water within 5 km",
         "Blocks and water supply (water gates or pumps)"],
        ["4", "As in 3, but no water nearby and the land is dry or burned", "Blocks and deep wells"],
        ["5", "Land within reach of a canal", "Blocks"],
        ["6", "None of the above", "Maintenance and monitoring"],
    ]), tr("Aturan intervensi per sub-KHG.", "Intervention rules per sub-KHG."), widths=[1.6, 8.4, 6.4])
    D.table(tr(["Komponen", "Satuan", "Harga (Rp juta): rendah – tengah – tinggi", "Dasar"],
               ["Component", "Unit", "Price (IDR million): low – middle – high", "Basis"]), tr([
        ["Sekat kayu (kanal sekunder)", "unit", "76,5 – 81,6 – 86,7", "P.16/2022 kode KSE-3L-P2"],
        ["Sekat beton (kanal primer)", "unit", "119,5 – 133,0 – 146,6", "P.16/2022 kode KSE-PK-P-2"],
        ["Penimbunan kanal 50 m", "segmen", "70,9 – 80,0 – 89,0", "P.16/2022 kode KTI-50; satu segmen tiap 500 m"],
        ["Sumur bor 20 m", "unit", "3,19 – 3,57 – 3,94", "P.16/2022 kode SBO-20-1; satu sumur per 12,6 ha (jangkauan 200 m)"],
        ["Revegetasi", "ha", "8,0 – 12,1 – 15,0", "Di luar standar: BRG dan kajian biaya desa"],
        ["Pompa diesel 6 inci dan bahan bakar", "unit", "15,5 (+ solar)", "Di luar standar: harga pasar 2026"],
    ], [
        ["Wooden block (secondary canal)", "unit", "76.5 – 81.6 – 86.7", "P.16/2022 code KSE-3L-P2"],
        ["Concrete block (primary canal)", "unit", "119.5 – 133.0 – 146.6", "P.16/2022 code KSE-PK-P-2"],
        ["Canal infill, 50 m", "segment", "70.9 – 80.0 – 89.0", "P.16/2022 code KTI-50; one segment every 500 m"],
        ["Deep well, 20 m", "unit", "3.19 – 3.57 – 3.94", "P.16/2022 code SBO-20-1; one well per 12.6 ha (200 m reach)"],
        ["Revegetation", "ha", "8.0 – 12.1 – 15.0", "Outside the cost standard: BRG and a village cost study"],
        ["6-inch diesel pump and fuel", "unit", "15.5 (+ diesel fuel)", "Outside the cost standard: 2026 market price"],
    ]), tr("Harga satuan (rupiah tahun 2022 untuk komponen P.16/2022, tanpa penyesuaian inflasi).",
           "Unit prices (2022 rupiah for the P.16/2022 components, not adjusted for inflation)."), widths=[4.4, 1.6, 4.6, 5.8])

    D.h2(tr("3.9  Prioritas nasional (tipe A–E)", "3.9  National priority (types A–E)"))
    D.p(tr("Prioritas nasional memeringkat KHG dengan lima dimensi: urgensi (kebakaran, kerusakan, kanal), nilai penting (gambut tebal, kubah, "
           "fungsi lindung, konservasi), kompleksitas (perizinan dan pelaku), kelayakan (jarak ke air dan jalan, neraca kering), dan masyarakat "
           "terdampak. Tipe ditentukan dari tertil urgensi, kompleksitas, dan nilai penting: urgensi tinggi dan kompleksitas rendah = **A, aksi "
           "cepat**; urgensi tinggi dan kompleksitas tinggi = **B, koordinasi multipihak**; urgensi sedang = **C**; urgensi rendah dengan nilai "
           "penting tinggi = **D, lindungi dan pantau**; selebihnya **E, pantau**. Kestabilan tipe diuji dengan 500 kombinasi bobot acak "
           "(Saisana dkk., 2005); peringkat urgensi divalidasi terhadap kebakaran 2023–2025 (AUC 0,80).",
           "The national priority ranks the KHG on five dimensions: urgency (fire, damage, canals), importance (deep peat, domes, protection "
           "function, conservation), complexity (licences and actors), feasibility (distance to water and roads, dry water balance) and "
           "affected communities. The type is set from the terciles (three equal-sized groups) of urgency, complexity and importance: high "
           "urgency and low complexity = **A, quick action**; high urgency and high complexity = **B, multi-party coordination**; medium "
           "urgency = **C**; low urgency with high importance = **D, protect and monitor**; the rest = **E, monitor**. The stability of "
           "the types was tested with 500 random combinations of weights (Saisana et al., 2005). The urgency ranking was checked against "
           "the fires of 2023–2025 (AUC 0.80, where 0.5 is no better than chance and 1 is a perfect match)."))

    D.h2(tr("3.10  Revitalisasi (R3)", "3.10  Revitalisation (R3)"))
    D.p(tr("Restorasi gambut terdiri atas tiga R: pembasahan (R1), revegetasi (R2), dan revitalisasi sumber mata pencaharian masyarakat (R3). "
           "Bagian 3.5–3.8 menghitung R1 dan R2. Untuk R3, batas desa/kelurahan 2023 ditumpangkan pada sub-KHG. Desa dihitung pada suatu sub-KHG "
           "bila sedikitnya 10 ha wilayahnya berada di dalamnya, lalu dikelompokkan menurut intervensi sub-KHG itu: **kelompok A**, desa di area "
           "pembasahan (sekat, penimbunan kanal, sumur bor, pompa); **kelompok B**, desa di area revegetasi; **kelompok C**, desa di area "
           "pemeliharaan. Penduduk dihitung dari WorldPop 2020 (WorldPop, 2020) pada bagian desa yang berada di sub-KHG tersebut.",
           "Peat restoration has three parts, the three Rs: rewetting (R1), revegetation (R2) and revitalisation of community "
           "livelihoods (R3). Sections 3.5–3.8 calculate R1 and R2. For R3, the 2023 village boundaries are overlaid on the sub-KHG. A "
           "village is counted in a sub-KHG if at least 10 ha of its area lies inside it. Villages are then grouped by the intervention "
           "of that sub-KHG: **group A**, villages in rewetting areas (blocks, canal infill, deep wells, pumps); **group B**, villages in "
           "revegetation areas; **group C**, villages in maintained areas. Population is taken from WorldPop 2020 (WorldPop, 2020) for "
           "the part of the village inside that sub-KHG."))
    D.p(tr("Lokasi sasaran revitalisasi mengikuti Permen LHK 4/2024: desa di lokasi infrastruktur pembasahan atau penanaman kembali, serta desa "
           f"DPG/DMPG. Karena itu biaya R3 dihitung untuk desa kelompok A dan B di KHG yang memiliki desain sekat. Biayanya terdiri atas dua "
           f"komponen (Tabel {TB()}). Desa/kelurahan di wilayah kota dilaporkan terpisah dan tidak masuk skenario utama, karena sedikit warganya "
           "bertani di gambut. Desa yang berada di dua KHG dihitung sekali, di KHG tempat sebagian besar penduduk area intervensinya tinggal.",
           "The target locations for revitalisation follow Permen LHK 4/2024: villages at rewetting infrastructure or replanting sites, "
           f"and DPG/DMPG villages. R3 costs are therefore calculated for group A and B villages in KHG that have a block design. The cost "
           f"has two components (Table {TB()}). Villages and urban wards (*kelurahan*) in cities are reported separately and are not in "
           "the main scenario, because few of their residents farm on peat. A village that lies in two KHG is counted once, in the KHG "
           "where most of the people in its intervention area live."))
    D.table(tr(["Komponen", "Jumlah", "Harga (Rp juta): rendah – tengah – tinggi", "Dasar harga"],
               ["Component", "Quantity", "Price (IDR million): low – middle – high", "Price basis"]), tr([
        ["Paket revitalisasi ekonomi", "1 paket per 2.000 penduduk di area intervensi desa; paling sedikit 1, paling banyak 5 per desa",
         "100 – 150 – 200 per paket", "Rendah: paket BRG Rp 99,9–110 juta per kelompok masyarakat di Jambi (Jambi Ekspres, 2020). Tinggi: batas "
         "Rp 200 juta per kelompok masyarakat, program R3 Sumatera Selatan (ANTARA Sumsel, 2018)"],
        ["Pendampingan desa", "1 per desa, satu tahun", "113 – 236,5 – 360 per desa",
         "Rendah: investasi program DMPG di Desa Marampiau, Tapin (Agustina dkk., 2026). Tinggi: rata-rata intervensi Desa Peduli Gambut BRG "
         "per desa termasuk fasilitator (Sigapnews, 2017)"],
    ], [
        ["Economic revitalisation package (livelihood package)", "1 package per 2,000 people in the village's intervention area; at "
         "least 1 and at most 5 per village", "100 – 150 – 200 per package", "Low: BRG packages of IDR 99.9–110 million per community "
         "group in Jambi (Jambi Ekspres, 2020). High: ceiling of IDR 200 million per community group in the R3 programme of South "
         "Sumatra (ANTARA Sumsel, 2018)"],
        ["Village facilitation", "1 per village, for one year", "113 – 236.5 – 360 per village",
         "Low: investment of the DMPG programme in Marampiau village, Tapin (Agustina et al., 2026). High: average BRG Peat-Care Village "
         "(Desa Peduli Gambut) spending per village, including the facilitator (Sigapnews, 2017)"],
    ]), tr("Komponen dan harga satuan revitalisasi (R3), per desa kelompok A dan B. Nilai tengah adalah rata-rata harga rendah dan tinggi.",
           "Components and unit prices of revitalisation (R3), per group A and B village. The middle value is the average of the low "
           "and high prices."), widths=[3.2, 4.2, 3.0, 6.0])
    D.p(tr("Dengan aturan ini, desa berpenduduk sampai 2.000 orang di area intervensi membutuhkan Rp 213–560 juta (nilai tengah Rp 386,5 juta); "
           "setiap tambahan 2.000 penduduk menambah satu paket. Harga belum disesuaikan inflasi dan belum termasuk pemantauan, pelatihan lanjutan, "
           "dan biaya manajemen.",
           "Under this rule, a village with up to 2,000 people in its intervention area needs IDR 213–560 million (middle value IDR 386.5 "
           "million); every additional 2,000 people adds one package. Prices are not adjusted for inflation and do not include monitoring, "
           "further training or management costs."))

    # ------------------------------------------------------------ 4 hasil
    D.h1(tr("Hasil", "Results"))
    D.h2(tr("4.1  Status 337 KHG", "4.1  Status of the 337 KHG"))
    KATL = tr(((("1", "Desain sekat dan anggaran"), ("2", "Selesai, tidak ada sekat yang perlu dibangun"),
                ("3", "Tidak ada kanal primer/sekunder pada peta kanal"), ("5", "Kendala data (KHG 439 ha)"))),
              ((("1", "Block design and budget"), ("2", "Finished, no blocks need to be built"),
                ("3", "No primary/secondary canals on the canal map"), ("5", "Data constraint (KHG of 439 ha)"))))
    D.table(tr(["Hasil analisis", "Jumlah KHG", "Luas (juta ha)"], ["Result of the analysis", "Number of KHG", "Area (million ha)"]), [
        [lab, f0(k[kid]), f1(n["luas_kat"][kid] / 1e6, 2)] for kid, lab in KATL
    ] + [[tr("**Jumlah**", "**Total**"), f"**{f0(n['n_khg'])}**", f"**{f1(n['luas_ha'] / 1e6, 2)}**"]],
        tr("Status analisis 337 KHG.", "Analysis status of the 337 KHG."), widths=[9.4, 3.2, 3.8], num_cols=(1, 2))
    D.p(tr(f"Pada {k['2']} KHG yang selesai tanpa sekat, desain rinci di sub-KHG prioritas tidak menemukan ruas kanal yang perlu disekat. "
           f"Aturan IPG masih menempatkan {f0(n['perkiraan_kat2'])} sekat perkiraan di sub-KHG lain pada KHG tersebut. Sekat ini ada di "
           "lapisan spasial untuk informasi, tetapi tidak dihitung dalam jumlah sekat dan anggaran laporan ini.",
           f"In the {k['2']} KHG finished without blocks, the detailed design in the priority sub-KHG found no canal reach that needs a "
           f"block. The IPG rule still places {f0(n['perkiraan_kat2'])} estimated blocks in other sub-KHG of these KHG. These blocks are in "
           "the spatial layer for information, but they are not counted in the number of blocks or in the budget of this report."))
    D.p(tr(f"**KHG tanpa desain sekat.** Desain sekat memerlukan kanal primer atau sekunder pada peta kanal. {k['3']} KHG tidak memilikinya "
           f"(Gambar {G()}): {un['nol']['n']} KHG ({f0(un['nol']['ha'])} ha) tidak memiliki kanal sama sekali, umumnya hutan rawa gambut utuh, "
           f"pulau kecil, atau rawa danau; {un['tersier']['n']} KHG ({f0(un['tersier']['ha'])} ha) hanya memiliki kanal tersier, yaitu parit "
           "kecil tanpa kanal induk yang tidak dicakup aturan sekat. Di KHG ini tahap prioritas dan neraca air tetap tersedia. Intervensi yang "
           "relevan adalah perlindungan, revegetasi, pencegahan kebakaran, dan pemantauan; untuk kanal tersier, sekat sederhana atau penimbunan "
           "setelah dicek di lapangan. Kelengkapan peta kanal di KHG ini perlu dicek dengan citra satelit terbaru.",
           f"**KHG without a block design.** A block design needs primary or secondary canals on the canal map. {k['3']} KHG have none "
           f"(Figure {G()}). {un['nol']['n']} KHG ({f0(un['nol']['ha'])} ha) have no canals at all; most are intact peat swamp forest, "
           f"small islands or lake swamps. {un['tersier']['n']} KHG ({f0(un['tersier']['ha'])} ha) have only tertiary canals: small "
           "ditches without a main canal, which the block rule does not cover. The priority and water balance results are still "
           "available for these KHG. The relevant interventions are protection, revegetation, fire prevention and monitoring; for "
           "tertiary canals, simple blocks or infill after a field check. The canal map of these KHG should be checked for completeness "
           "against recent satellite imagery."))
    D.figure(sfig("tanpa_kanal_peta"), tr(f"{k['3'] + k['5']} KHG tanpa desain sekat menurut penyebabnya.",
                                          f"The {k['3'] + k['5']} KHG without a block design, by reason."))
    D.p(tr(f"Satu KHG terkendala data: Sungai Walal, Papua Barat Daya ({f0(un['walal']['luas_ha'])} ha). KHG ini sangat kecil dan sempit, "
           f"dengan {f1(un['walal']['kanal_primer_km'], 1)} km kanal primer dan {f1(un['walal']['kanal_sekunder_km'], 1)} km kanal sekunder di "
           "sepanjang jalan. Analisis tidak menghasilkan keluaran sejak tahap model elevasi dan KHG ini terlalu kecil untuk dibagi menjadi "
           "sub-KHG, sehingga dilaporkan tanpa desain. Bila diperlukan, sekat di KHG ini dapat ditetapkan langsung dari survei lapangan. "
           f"Gambar {G()} memperlihatkan contoh setiap penyebab pada citra satelit.",
           f"One KHG has a data constraint: Sungai Walal, Papua Barat Daya ({f0(un['walal']['luas_ha'])} ha). This KHG is very small and "
           f"narrow, with {f1(un['walal']['kanal_primer_km'], 1)} km of primary canal and {f1(un['walal']['kanal_sekunder_km'], 1)} km of "
           "secondary canal along a road. The analysis gave no output from the elevation model step onwards, and the KHG is too small to "
           "divide into sub-KHG, so it is reported without a design. If needed, blocks in this KHG can be set directly from a field "
           f"survey. Figure {G()} shows an example of each reason on satellite imagery."))
    D.figure(sfig("tanpa_kanal_contoh"),
             tr("Contoh KHG tanpa desain sekat pada citra satelit (Esri World Imagery). Garis merah: batas KHG; garis kuning, oranye, biru: "
                "kanal primer, sekunder, tersier pada peta kanal. A: tanpa kanal; B: pulau kecil tanpa kanal; C: hanya kanal tersier; "
                "D: kendala data.",
                "Examples of KHG without a block design on satellite imagery (Esri World Imagery). Red line: KHG boundary; yellow, orange "
                "and blue lines: primary, secondary and tertiary canals on the canal map. A: no canals; B: small island without canals; "
                "C: tertiary canals only; D: data constraint."))

    D.h2(tr("4.2  Sekat dan anggaran", "4.2  Blocks and budget"))
    D.figure(fig("anggaran_komponen"), tr(f"Anggaran {k['1']} KHG menurut komponen (nilai tengah).",
                                          f"Budget of the {k['1']} KHG by component (middle value)."))
    D.p(tr(f"Anggaran median adalah Rp {f1(n['rpha_median_juta'], 2)} juta per ha KHG (kuartil Rp {f1(n['rpha_q1_juta'], 2)}–"
           f"{f1(n['rpha_q3_juta'], 2)} juta). Penimbunan kanal adalah komponen terbesar karena diterapkan pada semua kanal di sub-KHG berfungsi "
           "lindung; jumlah segmen ini sangat bergantung pada asumsi satu timbunan setiap 500 m (bagian 5). Menurut tipe nasional, sebagian besar "
           f"anggaran berada di tipe B (Rp {T(n['tipe']['B']['anggaran'])} triliun; Gambar {G()}), yaitu KHG berurgensi tinggi dengan banyak pihak "
           "dan izin.",
           f"The median budget is IDR {f1(n['rpha_median_juta'], 2)} million per ha of KHG (quartiles IDR {f1(n['rpha_q1_juta'], 2)}–"
           f"{f1(n['rpha_q3_juta'], 2)} million). Canal infill is the largest component because it is applied to all canals in sub-KHG "
           "under the peat protection function. The number of infill segments depends heavily on the assumption of one infill every "
           "500 m (section 5). By national type, most of the budget falls in type B (IDR "
           f"{T(n['tipe']['B']['anggaran'])} trillion; Figure {G()}): KHG with high urgency and many parties and licences."))
    D.figure(fig("tipe_nasional"), tr("Jumlah KHG, sekat, dan anggaran menurut tipe prioritas nasional.",
                                      "Number of KHG, blocks and budget by national priority type."))

    D.h2(tr("4.3  Contoh KHG", "4.3  Example KHG"))
    D.p(tr(f"**{e1['Nama KHG']} ({e1['Provinsi']}).** KHG seluas {f0(e1['Luas (ha)'])} ha ini bertipe {e1['tipe_nasional']} (koordinasi "
           f"multipihak). Petanya memuat {f0(e1['canal_primer_km'])} km kanal primer dan {f0(e1['canal_sekunder_km'])} km kanal sekunder. Dari "
           f"{n['contoh1']['n_sub']} sub-KHG, {n['contoh1']['n_rinci']} didesain rinci dan menghasilkan {f0(e1['sekat_terhitung'])} sekat terhitung; "
           f"sub-KHG lain mendapat {f0(e1['sekat_perkiraan'])} sekat perkiraan. Sudah ada {f0(n['contoh1']['eksisting'])} sekat di KHG ini. "
           f"Anggarannya Rp {f1(e1['anggaran_miliar'], 1)} miliar; Rp {f1(e1['biaya_penimbunan_miliar'], 1)} miliar di antaranya untuk penimbunan "
           f"kanal di sub-KHG berfungsi lindung (Gambar {G()}).",
           f"**{e1['Nama KHG']} ({e1['Provinsi']}).** This KHG of {f0(e1['Luas (ha)'])} ha is type {e1['tipe_nasional']} (multi-party "
           f"coordination). Its map has {f0(e1['canal_primer_km'])} km of primary canals and {f0(e1['canal_sekunder_km'])} km of "
           f"secondary canals. Of its {n['contoh1']['n_sub']} sub-KHG, {n['contoh1']['n_rinci']} were designed in detail, giving "
           f"{f0(e1['sekat_terhitung'])} computed blocks; the other sub-KHG received {f0(e1['sekat_perkiraan'])} estimated blocks. There "
           f"are already {f0(n['contoh1']['eksisting'])} blocks in this KHG. Its budget is IDR {f1(e1['anggaran_miliar'], 1)} billion, of "
           f"which IDR {f1(e1['biaya_penimbunan_miliar'], 1)} billion is for canal infill in sub-KHG under the peat protection function "
           f"(Figure {G()})."))
    D.figure(fig("contoh_mendahara"), tr(f"Hasil di KHG {e1['Nama KHG']}: prioritas sub-KHG, kanal, dan tiga jenis sekat.",
                                         f"Results in KHG {e1['Nama KHG']}: sub-KHG priority, canals and three kinds of block."))
    D.p(tr(f"**{e2['Nama KHG']} ({e2['Provinsi']}).** KHG kecil ({f0(e2['Luas (ha)'])} ha, tipe {e2['tipe_nasional']}) dengan jaringan kanal "
           f"rapat ({f0(e2['canal_primer_km'])} km primer, {f0(e2['canal_sekunder_km'])} km sekunder). {n['contoh2']['n_rinci']} dari "
           f"{n['contoh2']['n_sub']} sub-KHG didesain rinci ({f0(e2['sekat_terhitung'])} sekat terhitung); {f0(e2['sekat_perkiraan'])} sekat "
           f"perkiraan berada di sub-KHG lain. Anggarannya Rp {f1(e2['anggaran_miliar'], 1)} miliar (Gambar {G()}).",
           f"**{e2['Nama KHG']} ({e2['Provinsi']}).** A small KHG ({f0(e2['Luas (ha)'])} ha, type {e2['tipe_nasional']}) with a dense "
           f"canal network ({f0(e2['canal_primer_km'])} km primary, {f0(e2['canal_sekunder_km'])} km secondary). "
           f"{n['contoh2']['n_rinci']} of its {n['contoh2']['n_sub']} sub-KHG were designed in detail ({f0(e2['sekat_terhitung'])} "
           f"computed blocks); {f0(e2['sekat_perkiraan'])} estimated blocks lie in the other sub-KHG. Its budget is IDR "
           f"{f1(e2['anggaran_miliar'], 1)} billion (Figure {G()})."))
    D.figure(fig("contoh_kumai"), tr(f"Hasil di KHG {e2['Nama KHG']}.", f"Results in KHG {e2['Nama KHG']}."))

    D.h2(tr("4.4  Kawasan hutan dan APL", "4.4  Forest estate and APL"))
    D.p(tr("Hasil dipisahkan menurut peta kawasan hutan 1:250.000 (KLHK, 2023). Luas dihitung dari irisan batas KHG dengan peta itu. "
           "Sekat dibagi menurut letak titiknya. Penimbunan kanal dibagi menurut panjang kanal yang ditimbun, sedangkan revegetasi dan sumur "
           "bor menurut luas sub-KHG yang mendapat intervensi itu. Jumlah sekat dan anggaran hanya untuk KHG dengan desain sekat dan anggaran "
           f"(Tabel {TB()}).",
           "The results are split using the 1:250,000 forest area map (KLHK, 2023). Area is calculated from the overlap of the KHG "
           "boundaries with that map. Blocks are split by the location of each block. Canal infill is split by the length of canal "
           "infilled, and revegetation and deep wells by the area of the sub-KHG that receive them. Block numbers and budget cover only "
           f"the KHG with a block design and budget (Table {TB()})."))
    KEL_EN = {"Hutan Produksi (HP, HPT)": "Production Forest (HP, HPT)", "Hutan Produksi Konversi": "Convertible Production Forest (HPK)",
              "Hutan Konservasi": "Conservation Forest", "Hutan Lindung": "Protection Forest"}
    rows = []
    for key, lab in (("Hutan Produksi (HP, HPT)", "Hutan Produksi (HP, HPT)"), ("Hutan Produksi Konversi (HPK)", "Hutan Produksi Konversi"),
                     ("Hutan Konservasi", "Hutan Konservasi"), ("Hutan Lindung", "Hutan Lindung")):
        v = kw["kel"][key]
        rows.append([f"   {tr(lab, KEL_EN[lab])}", f1(v["luas_ha"] / 1e6, 2), f0(v["sekat_terhitung"]), f0(v["sekat_perkiraan"]),
                     T(v["anggaran_miliar"])])
    def row(v, lab, b=True):
        w = (lambda x: f"**{x}**") if b else (lambda x: x)
        return [w(lab), w(f"{f1(v['luas_ha'] / 1e6, 2)} ({pct(v['luas_ha'], kw['tot']['luas_ha'])})"),
                w(f"{f0(v['sekat_terhitung'])} ({pct(v['sekat_terhitung'], kw['tot']['sekat_terhitung'])})"),
                w(f0(v["sekat_perkiraan"])), w(f"{T(v['anggaran_miliar'])} ({pct(v['anggaran_miliar'], kw['tot']['anggaran_miliar'])})")]
    D.table(tr(["Status lahan", "Luas (juta ha)", "Sekat terhitung", "Sekat perkiraan", "Anggaran (Rp triliun)"],
               ["Land status", "Area (million ha)", "Computed blocks", "Estimated blocks", "Budget (IDR trillion)"]),
            [row(kw["kh"], tr("Kawasan hutan", "Forest estate"))] + rows + [row(kw["apl"], tr("APL", "Non-forest land (APL)")),
             [tr("Tubuh air dan belum terdefinisi", "Water bodies and undefined"), f1(kw["lain"]["luas_ha"] / 1e6, 2),
              f0(kw["lain"]["sekat_terhitung"]), f0(kw["lain"]["sekat_perkiraan"]), T(kw["lain"]["anggaran_miliar"])]]
            + [[tr("**Jumlah**", "**Total**"), f"**{f1(kw['tot']['luas_ha'] / 1e6, 2)}**", f"**{f0(kw['tot']['sekat_terhitung'])}**",
                f"**{f0(kw['tot']['sekat_perkiraan'])}**", f"**{T(kw['tot']['anggaran_miliar'])}**"]],
            tr("Luas, sekat, dan anggaran di dalam dan di luar kawasan hutan.",
               "Area, blocks and budget inside and outside the forest estate."), widths=[4.6, 3.0, 3.0, 2.8, 3.0], num_cols=(1, 2, 3, 4))
    D.p(tr(f"Lebih dari separuh luas KHG berada di kawasan hutan, terutama Hutan Produksi. Sebaliknya, "
           f"{pct(kw['apl']['sekat_terhitung'], kw['tot']['sekat_terhitung'])} sekat terhitung, "
           f"{pct(kw['apl']['sekat_perkiraan'], kw['tot']['sekat_perkiraan'])} sekat perkiraan, dan "
           f"{pct(kw['apl']['anggaran_miliar'], kw['tot']['anggaran_miliar'])} anggaran berada di APL, karena jaringan kanal yang rapat "
           f"umumnya ada di APL (Gambar {G()}). Di kawasan hutan, sekat terbanyak ada di Hutan Produksi dan Hutan Produksi Konversi; hanya "
           f"{f0(kw['kel']['Hutan Konservasi']['sekat_terhitung'])} sekat terhitung di Hutan Konservasi. {kw['nb']['<10']} KHG kurang dari 10% "
           f"berada di kawasan hutan dan {kw['nb']['>90']} KHG lebih dari 90%; selebihnya ({kw['nb']['10-50'] + kw['nb']['50-90']} KHG) "
           "mencakup keduanya, sehingga pelaksanaannya perlu koordinasi lintas status lahan.",
           f"More than half of the KHG area lies in the forest estate, mostly in Production Forest. By contrast, "
           f"{pct(kw['apl']['sekat_terhitung'], kw['tot']['sekat_terhitung'])} of the computed blocks, "
           f"{pct(kw['apl']['sekat_perkiraan'], kw['tot']['sekat_perkiraan'])} of the estimated blocks and "
           f"{pct(kw['apl']['anggaran_miliar'], kw['tot']['anggaran_miliar'])} of the budget lie in APL, because dense canal networks "
           f"are mostly found in APL (Figure {G()}). Within the forest estate, most blocks are in Production Forest and Convertible "
           f"Production Forest; only {f0(kw['kel']['Hutan Konservasi']['sekat_terhitung'])} computed blocks are in Conservation Forest. "
           f"{kw['nb']['<10']} KHG have less than 10% of their area in the forest estate and {kw['nb']['>90']} KHG more than 90%. The "
           f"rest ({kw['nb']['10-50'] + kw['nb']['50-90']} KHG) include both, so the work there needs coordination across land status."))
    D.figure(sfig("sekat_kawasan"), tr("Sekat terhitung menurut status kawasan.", "Computed blocks by land status."))
    D.p(tr("Peta kawasan hutan berskala 1:250.000, sehingga batasnya kurang teliti untuk sekat yang dekat dengan batas kawasan. Luas total "
           f"pada tabel {f1(kw['selisih_luas_pct'], 2)}% lebih kecil dari rekap karena dihitung pada "
           "proyeksi luas sama (EPSG:6933).",
           "The forest area map is at 1:250,000 scale, so its boundaries are not precise enough for blocks close to a boundary. The total "
           f"area in the table is {f1(kw['selisih_luas_pct'], 2)}% smaller than in the recap because it is calculated on an equal-area "
           "projection (EPSG:6933)."))

    D.h2(tr("4.5  Revitalisasi (R3)", "4.5  Revitalisation (R3)"))
    r3 = n["r3"]
    D.p(tr(f"Sebanyak {f0(r3['desa'])} desa/kelurahan berada di {n['n_khg']} KHG, dengan {f1(r3['penduduk'] / 1e6, 1)} juta penduduk di dalam "
           f"KHG. {f0(r3['desa_a'])} desa berada di area pembasahan (kelompok A), {f0(r3['desa_b'])} di area revegetasi (kelompok B), dan "
           f"{f0(r3['desa_c'])} di area pemeliharaan (kelompok C). {f0(r3['dmpg'])} desa adalah desa DMPG/DPG.",
           f"There are {f0(r3['desa'])} villages (*desa/kelurahan*) in the {n['n_khg']} KHG, with {f1(r3['penduduk'] / 1e6, 1)} million "
           f"people living inside the KHG. {f0(r3['desa_a'])} villages are in rewetting areas (group A), {f0(r3['desa_b'])} in "
           f"revegetation areas (group B) and {f0(r3['desa_c'])} in maintained areas (group C). {f0(r3['dmpg'])} villages are DMPG/DPG "
           "villages."))
    D.p(tr(f"Skenario utama mencakup {f0(r3['main']['desa'])} desa kelompok A dan B di kabupaten, dengan {f1(r3['main']['pop'] / 1e6, 1)} juta "
           f"penduduk di area intervensi dan {f0(r3['main']['paket'])} paket revitalisasi. Biayanya **Rp {T(r3['main']['mid'] , 2)} triliun** "
           f"(rentang Rp {T(r3['main']['low'], 2)}–{T(r3['main']['high'], 2)} triliun; Tabel {TB()}). Biaya ini dihitung terpisah dan "
           f"**tidak termasuk** dalam anggaran pembasahan dan revegetasi Rp {T(tot)} triliun. Provinsi dengan biaya R3 terbesar adalah "
           + ", ".join(f"{p} (Rp {f1(v, 1)} miliar)" for p, v in r3["prov"]) + ".",
           f"The main scenario covers {f0(r3['main']['desa'])} group A and B villages in rural districts (*kabupaten*), with "
           f"{f1(r3['main']['pop'] / 1e6, 1)} million people in the intervention areas and {f0(r3['main']['paket'])} revitalisation "
           f"packages. The cost is **IDR {T(r3['main']['mid'], 2)} trillion** (range IDR {T(r3['main']['low'], 2)}–"
           f"{T(r3['main']['high'], 2)} trillion; Table {TB()}). This cost is calculated separately and is **not included** in the IDR "
           f"{T(tot)} trillion budget for rewetting and revegetation. The provinces with the largest R3 costs are "
           + ", ".join(f"{p} (IDR {f1(v, 1)} billion)" for p, v in r3["prov"]) + "."))
    D.table(tr(["Lingkup", "Desa", "Penduduk di area intervensi (juta)", "Paket", "Biaya R3 (Rp miliar): rendah – tengah – tinggi"],
               ["Scope", "Villages", "People in intervention areas (million)", "Packages", "R3 cost (IDR billion): low – middle – high"]),
            [[lab, f0(v["desa"]), f1(v["pop"] / 1e6, 2), f0(v["paket"]), f"{f1(v['low'], 1)} – {f1(v['mid'], 1)} – {f1(v['high'], 1)}"]
             for lab, v in r3["scen"]],
            tr("Biaya revitalisasi (R3) menurut lingkup desa.", "Revitalisation (R3) cost by scope of villages."),
            widths=[5.4, 1.6, 2.8, 1.6, 5.0], num_cols=(1, 2, 3))
    D.p(tr("Lampiran profil KHG menampilkan desa per kelompok, penduduk, desa DMPG/DPG, kawasan hutan, dan izin usaha untuk setiap KHG, "
           "bersama biaya R3-nya.",
           "For each KHG, the KHG profile annex shows the villages per group, population, DMPG/DPG villages, forest estate and business "
           "licences, together with the R3 cost."))

    # ------------------------------------------------------------ 5 asumsi
    D.h1(tr("Asumsi", "Assumptions"))
    D.table(tr(["Asumsi", "Nilai", "Pengaruh"], ["Assumption", "Value", "Affects"]), tr([
        ["Batas muka air", "0,4 m di bawah permukaan (PP 57/2016)", "Beda tinggi antarsekat, tinggi mercu"],
        ["Muka air kanal musim kemarau tanpa sekat", "1,0 m di bawah muka tanah", "Besar kenaikan muka air kanal"],
        ["Pemilihan sekat terhitung", "Sekat yang memberi 90% kenaikan muka air kanal", "Jumlah sekat terhitung"],
        ["Jarak sekat terhitung", "Paling dekat 500 m (Panduan KLH); sekat lama dalam 30 m dihitung", "Jumlah sekat terhitung"],
        ["Sub-KHG didesain rinci", "Umumnya 5 dengan prioritas tertinggi", "Pembagian sekat terhitung/perkiraan"],
        ["Sekat perkiraan", "Kontur 0,4 m pada muka tanah rata-rata 1 km; paling jauh 2 km", "Jumlah sekat perkiraan"],
        ["Kelas kanal yang disekat", "Primer dan sekunder; tersier tidak", "Jumlah sekat"],
        ["Jenis sekat", "Beton di kanal primer, kayu di kanal sekunder", "Harga sekat"],
        ["Penimbunan kanal", "Satu segmen 50 m setiap 500 m kanal di sub-KHG berfungsi lindung", "Komponen anggaran terbesar"],
        ["Neraca air", "Koefisien limpasan 0,12; hasil jenis 0,15", "Defisit dan pilihan intervensi"],
        ["Revegetasi", "Seluruh luas pernah terbakar 2015–2026 di sub-KHG berintervensi revegetasi", "Biaya revegetasi"],
        ["Sumur bor", "Satu per 12,6 ha area pernah terbakar", "Biaya sumur bor"],
        ["Desa sasaran R3", "Desa kelompok A dan B (≥10 ha di sub-KHG pembasahan atau revegetasi); desa di kota terpisah", "Biaya R3"],
        ["Paket revitalisasi", "1 per 2.000 penduduk area intervensi, 1–5 per desa", "Biaya R3"],
        ["Harga", "P.16/2022, tanpa inflasi; revegetasi dan pompa di luar standar", "Anggaran"],
        ["Bobot prioritas", "Bobot usulan, belum disepakati", "Urutan sub-KHG dan KHG"],
    ], [
        ["Water-level limit", "0.4 m below the surface (PP 57/2016)", "Height difference between blocks, crest height"],
        ["Dry-season canal water level without blocks", "1.0 m below the ground", "Size of the rise in canal water level"],
        ["Selection of computed blocks", "The blocks that give 90% of the rise in canal water level", "Number of computed blocks"],
        ["Spacing of computed blocks", "At least 500 m (KLH guide); existing blocks within 30 m are counted", "Number of computed blocks"],
        ["Sub-KHG designed in detail", "Usually the 5 with the highest priority", "Split between computed and estimated blocks"],
        ["Estimated blocks", "0.4 m contours on the 1 km mean ground level; at most 2 km apart", "Number of estimated blocks"],
        ["Canal classes blocked", "Primary and secondary; not tertiary", "Number of blocks"],
        ["Block type", "Concrete on primary canals, wood on secondary canals", "Block price"],
        ["Canal infill", "One 50 m segment every 500 m of canal in sub-KHG under the peat protection function",
         "Largest budget component"],
        ["Water balance", "Runoff coefficient 0.12; specific yield 0.15", "Deficit and choice of intervention"],
        ["Revegetation", "All area burned in 2015–2026 in sub-KHG assigned to revegetation", "Revegetation cost"],
        ["Deep wells", "One per 12.6 ha of burned area", "Deep well cost"],
        ["R3 target villages", "Group A and B villages (≥10 ha in a rewetting or revegetation sub-KHG); villages in cities "
         "reported separately", "R3 cost"],
        ["Revitalisation packages", "1 per 2,000 people in the intervention area, 1–5 per village", "R3 cost"],
        ["Prices", "P.16/2022, not adjusted for inflation; revegetation and pumps outside the cost standard", "Budget"],
        ["Priority weights", "Weights proposed by the team, not yet agreed", "Order of sub-KHG and KHG"],
    ]), tr("Asumsi utama.", "Main assumptions."), widths=[4.4, 6.6, 5.4])

    # ------------------------------------------------------------ 6 keterbatasan
    D.h1(tr("Keterbatasan dan tindak lanjut", "Limitations and next steps"))
    D.bullets(tr([
        "**Ketelitian DEM.** Galat DEM terbaik (0,5–0,6 m per 1 km) masih lebih besar dari beda tinggi 0,4 m yang dipakai untuk menempatkan "
        "sekat. Jumlah dan lokasi sekat dapat berubah bila tersedia LiDAR. LiDAR untuk KHG yang akan dibangun adalah perbaikan paling berarti.",
        "**Model muka air kanal sederhana.** Kenaikan muka air kanal dihitung dari muka tanah dan aturan mercu, tanpa aliran, pasang surut, "
        "dan rembesan. Muka air kanal yang terukur di lapangan akan memperbaiki pilihan sekat.",
        "**Sekat perkiraan bersifat indikatif.** Lokasinya hanya dari muka tanah. Sebelum dibangun perlu desain rinci atau survei lapangan "
        "(muka air kanal, lebar dan kedalaman kanal, akses).",
        f"**Peta kanal.** Kanal yang tidak terpetakan tidak disekat; {k['3']} KHG tidak memiliki kanal primer atau sekunder pada peta. Kelas "
        "kanal menentukan jenis dan harga sekat, sementara lebar dan kedalaman kanal tidak tersedia.",
        "**Penimbunan kanal.** Komponen terbesar ini bergantung pada asumsi satu segmen setiap 500 m. Ruas yang benar-benar akan ditimbun perlu "
        "ditetapkan bersama KLH.",
        "**Anggaran adalah batas bawah.** Belum termasuk pemeliharaan, pendampingan masyarakat, pemantauan, mobilisasi, keselamatan kerja (SMKK), "
        "dan penyesuaian harga sejak 2022. Untuk perencanaan, angka per komponen lebih tepat dipakai daripada satu angka total.",
        "**Efek sekat terbatas di dekat kanal.** Sekat menaikkan muka air tanah terutama dalam ratusan meter dari kanal (Urzainki dkk., 2023), "
        "sehingga revegetasi dan pasokan air tetap diperlukan di banyak sub-KHG.",
        "**Data stasiun terbatas.** Defisit air hanya dapat dihitung di KHG dengan stasiun SiTMAT, dan hanya untuk satu musim kemarau.",
        "**Bobot prioritas** adalah usulan tim dan dapat diubah setelah disepakati; urutan sub-KHG dan pilihan sub-KHG yang didesain rinci "
        "dapat berubah.",
    ], [
        "**DEM accuracy.** The error of the best DEM (0.5–0.6 m per 1 km) is still larger than the 0.4 m height difference used to place "
        "blocks. The number and location of blocks may change when LiDAR becomes available. LiDAR for the KHG where blocks will be built "
        "is the most useful improvement.",
        "**Simple canal water-level model.** The rise in canal water level is calculated from the ground level and the crest rule, without "
        "flow, tides or seepage. Canal water levels measured in the field would improve the choice of blocks.",
        "**Estimated blocks are indicative.** Their locations come only from the ground level. Before construction they need a detailed "
        "design or a field survey (canal water level, canal width and depth, access).",
        f"**Canal map.** Canals that are not on the map are not blocked; {k['3']} KHG have no primary or secondary canals on the map. The "
        "canal class sets the block type and price, but canal width and depth are not available.",
        "**Canal infill.** This largest component depends on the assumption of one segment every 500 m. The reaches that will actually be "
        "infilled should be decided together with KLH.",
        "**The budget is a lower bound.** It does not include maintenance, community facilitation, monitoring, mobilisation, occupational "
        "safety (SMKK) or price changes since 2022. For planning, the figures per component are more useful than a single total.",
        "**Blocks only work near canals.** Blocks raise the groundwater level mainly within a few hundred metres of the canal (Urzainki "
        "et al., 2023), so revegetation and water supply are still needed in many sub-KHG.",
        "**Limited station data.** The water deficit can only be calculated in KHG with SiTMAT stations, and only for one dry season.",
        "**Priority weights** were proposed by the team and can be changed once agreed; the order of sub-KHG and the choice of sub-KHG "
        "designed in detail may then change.",
    ]))

    # ------------------------------------------------------------ 7 berkas
    D.h1(tr("Berkas hasil", "Output files"))
    D.p(tr("Hasil diserahkan dalam tiga bagian:", "The results are delivered in three parts:"))
    D.bullets(tr([
        "**Rekap (Excel)**: satu baris per KHG dengan status, tipe dan intervensi nasional, jumlah sekat, anggaran per komponen, serta lembar "
        "kamus data. Lembar *Kawasan hutan* memuat rekap menurut status kawasan, per KHG, dan per provinsi.",
        "**Spasial (GeoPackage)**: lapisan nasional KHG, sub-KHG dan prioritasnya, kanal, sekat terhitung (dengan urutan manfaat), sekat "
        "perkiraan, sekat yang sudah ada, ruas kanal yang terbasahi, dan pompa. Setiap fitur memuat kode dan nama KHG; gaya peta QGIS tersimpan "
        "di dalam berkas. Lapisan kawasan hutan dan hasil per status kawasan disertakan; setiap sekat dan pompa memuat status kawasannya. "
        "Lokasi sekat juga tersedia sebagai CSV dengan koordinat bujur/lintang.",
        "**Revitalisasi (Excel, CSV, GeoPackage)**: tabel desa per KHG dengan kelompok R3, penduduk, status desa target dan DMPG/DPG, "
        "serta biaya R3 per desa, KHG, dan provinsi beserta asumsinya.",
        "**Laporan** ini.",
        "**Lampiran: profil KHG** (bahasa Inggris, tiga jilid PDF menurut kelompok pulau). Setiap KHG mendapat empat halaman: ringkasan, "
        "pembasahan, revegetasi, dan revitalisasi, masing-masing dengan peta di atas citra satelit dan anggarannya.",
    ], [
        "**Recap (Excel)**: one row per KHG with its status, national type and intervention, number of blocks, budget per component, and "
        "a data dictionary sheet. The *Kawasan hutan* (forest estate) sheet gives the recap by land status, per KHG and per province.",
        "**Spatial data (GeoPackage)**: national layers of KHG, sub-KHG and their priority, canals, computed blocks (with benefit rank), "
        "estimated blocks, existing blocks, rewetted canal reaches and pumps. Every feature carries the KHG code and name; QGIS map styles "
        "are stored in the file. The forest estate layer and the results by land status are included; every block and pump carries its "
        "land status. Block locations are also available as CSV with longitude/latitude coordinates.",
        "**Revitalisation (Excel, CSV, GeoPackage)**: a table of villages per KHG with R3 group, population, target village and DMPG/DPG "
        "status, and the R3 cost per village, KHG and province, with its assumptions.",
        "**This report.**",
        "**Annex: KHG profiles** (in English, three PDF volumes by island group). Each KHG has four pages: summary, rewetting, "
        "revegetation and revitalisation, each with maps over satellite imagery and the budget.",
    ]))

    # ------------------------------------------------------------ pustaka
    D.h1_plain(REFS)
    refs = sorted(cite_list(), key=lambda r: ref_text(r["pustaka"]).lower())
    for r in refs:
        q = D.d.add_paragraph()
        q.paragraph_format.left_indent = Cm(.8); q.paragraph_format.first_line_indent = Cm(-.8)
        q.paragraph_format.space_after = Pt(4); q.paragraph_format.line_spacing = 1.1
        runs(q, ref_text(r["pustaka"]), Pt(9))
        if r["doi_url"]:
            rr = q.add_run(" " + r["doi_url"]); rr.font.size = Pt(9); rr.font.color.rgb = rgb(TEAL_D)

    cp = D.d.core_properties
    cp.author = cp.last_modified_by = tr("Tim GIS RE-PEAT, Departemen Teknik Geodesi UGM",
                                         "RE-PEAT GIS Team, Department of Geodetic Engineering, Universitas Gadjah Mada")
    cp.title = tr("Rekap Desain Pembasahan Gambut 337 KHG Prioritas", "Recap of Peatland Rewetting Designs for 337 Priority KHG")
    cp.language = tr("id-ID", "en-GB")
    return D

def kawasan_numbers():
    """Forest-area split (kawasan_337KHG_long.csv) and the KHG without a design (delivered GeoPackage)."""
    import pandas as pd, pyogrio
    cols = ["luas_ha", "sekat_terhitung", "sekat_perkiraan", "anggaran_miliar"]
    L = pd.read_csv(KDIR + "kawasan_337KHG_long.csv", dtype={"khg_code": str})
    st, kel = L.groupby("status")[cols].sum(), L.groupby("kelompok")[cols].sum()
    tot = st.sum()
    lain = tot - st.loc["Kawasan hutan"] - st.loc["APL"]
    sh = L[L.status == "Kawasan hutan"].groupby("khg_code").luas_ha.sum().reindex(L.khg_code.unique()).fillna(0) \
        / L.groupby("khg_code").luas_ha.sum()
    nb = pd.cut(sh * 100, [-1, 10, 50, 90, 101], labels=["<10", "10-50", "50-90", ">90"]).value_counts()
    k = pyogrio.read_dataframe(PKG_GPKG, layer="khg_337",
                               read_geometry=False)
    u = k[~k.kategori_akhir.str.startswith("Selesai") & ~k.kategori_akhir.str.contains("Kendala")]
    ter = u.alasan.astype(str).str.startswith("hanya kanal tersier")
    w = k[k.khg_code == "92.01.49"].iloc[0]
    rec = json.load(open(os.path.join(FIG, "angka.json"), encoding="utf-8"))["luas_ha"]
    return {"kawasan": {"kh": st.loc["Kawasan hutan"].to_dict(), "apl": st.loc["APL"].to_dict(), "lain": lain.to_dict(),
                        "tot": tot.to_dict(), "kel": kel.T.to_dict(), "nb": {i: int(v) for i, v in nb.items()},
                        "selisih_luas": 1, "selisih_luas_pct": (rec - tot["luas_ha"]) / rec * 100},
            "tanpa_desain": {"nol": {"n": int((~ter).sum()), "ha": float(u[~ter].luas_ha.sum())},
                             "tersier": {"n": int(ter.sum()), "ha": float(u[ter].luas_ha.sum())},
                             "walal": {c: float(w[c]) for c in ("luas_ha", "kanal_primer_km", "kanal_sekunder_km")}}}


def r3_numbers():
    """Village groups and R3 cost scenarios (recap337_r3.py, recap337_r3_biaya.py)."""
    import pandas as pd
    x = KLH + "R3_desa_337KHG/R3_desa_intervensi_337KHG.xlsx"
    r = pd.read_excel(x, "Ringkasan").set_index("Indikator")["337 KHG"]
    b = pd.read_excel(x, "Biaya R3 - ringkasan")
    pv = pd.read_excel(x, "Biaya R3 - per provinsi").sort_values("Jumlah R3 (Rp miliar, tengah)", ascending=False).head(3)

    def sc(row):
        return {"desa": int(row["Desa"]), "pop": float(row["Penduduk di area intervensi"]), "paket": int(row["Paket revitalisasi"]),
                "low": float(row["Jumlah R3 (Rp miliar, rendah)"]), "mid": float(row["Jumlah R3 (Rp miliar, tengah)"]),
                "high": float(row["Jumlah R3 (Rp miliar, tinggi)"])}
    labs = tr(["Skenario utama: desa kelompok A dan B di kabupaten", "Hanya desa target KLH di kabupaten",
               "Desa/kelurahan kelompok A dan B di kota (di luar skenario utama)", "Seluruh desa kelompok A dan B"],
              ["Main scenario: group A and B villages in rural districts", "KLH target villages in rural districts only",
               "Group A and B villages and wards in cities (outside the main scenario)", "All group A and B villages"])
    scen = [(lab, sc(b.iloc[i])) for i, lab in enumerate(labs)]
    return {"r3": {"desa": int(r["Desa (seluruh)"]), "desa_a": int(r["Desa kelompok A (R1)"]), "desa_b": int(r["Desa kelompok B (R2)"]),
                   "desa_c": int(r["Desa kelompok C"]), "dmpg": int(r["Desa DMPG/DPG"]), "penduduk": float(r["Penduduk dalam KHG"]),
                   "main": scen[0][1], "scen": scen,
                   "prov": [(p, float(v)) for p, v in zip(pv["Provinsi"], pv["Jumlah R3 (Rp miliar, tengah)"])]}}


def check_citations(doc_path):
    """Every reference is cited in the text or a table (before the reference list)."""
    from docx import Document as _D
    dd = _D(doc_path)
    paras = [p.text for p in dd.paragraphs]
    cut = max(i for i, t in enumerate(paras) if t.strip() == REFS)
    body = "\n".join(paras[:cut]) + "\n".join(c.text for t in dd.tables for row in t.rows for c in row.cells)
    missing = []
    for r in cite_list():
        a = r["sitasi"]
        key = a.split(" (")[0].replace(" dkk.", "").split(" & ")[0]      # first author's surname, or the short name
        if EN:
            key = CITE_EN.get(key, key)
            if " dkk." in a and key + " et al." not in body:           # English text cites 'X et al.', never 'X dkk.'
                missing.append(a)
                continue
        if key not in body:
            missing.append(a)
    if EN and "dkk." in body:
        print("WARNING: 'dkk.' left in the English text")
    print("references not cited:", missing or "none")


if __name__ == "__main__":
    if "--no-figures" not in sys.argv:
        subprocess.run([sys.executable, "-W", "ignore", os.path.join(HERE, "figures.py")], check=True)
    n = json.load(open(os.path.join(FIG, "angka.json"), encoding="utf-8"))
    n.update(kawasan_numbers())
    n.update(r3_numbers())
    if "--out" in sys.argv:                         # new version: write outside the delivered folders
        OUTDIR = sys.argv[sys.argv.index("--out") + 1].rstrip("/") + "/"
        OUT = OUTDIR + os.path.basename(OUT)
    os.makedirs(OUTDIR, exist_ok=True)
    doc = build(n)
    doc.d.save(OUT)
    print(OUT)
    check_citations(OUT)
    if "--no-render" not in sys.argv:
        ps = os.path.join(os.path.dirname(os.path.dirname(HERE)), "docx_render.ps1")
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps, OUT], check=True, timeout=600)
        print("fields updated and fonts embedded")
