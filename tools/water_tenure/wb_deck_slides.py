"""Append the water-sharing glyph-map slides (Sugihan-Lumpur) to the WB deck, in the deck's own style.

Google Slides downsamples any picture larger than ~1600 px on a side, so each figure (rendered at 4x) is cut into tiles of
at most 1600 px, overlapping by 4 px, and placed as one group: every tile stays below the limit and the figure keeps full
resolution. The necklace's reference table is a native table (sharp text, editable).
"""
import copy
import io
import json
import sys

import pandas as pd
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt, Emu

SRC, OUT = sys.argv[1], sys.argv[2]
X = "D:/Github/_repeat-project/_exports/water_tenure_pilot/16.02.01/"
W = "D:/Github/_repeat-project/_exports/water_tenure_pilot/web/16.02.01/"
FONT = "Plus Jakarta Sans"
DARK, HEAD, GREY = RGBColor(0x0D, 0x26, 0x21), RGBColor(0x00, 0x59, 0x4F), RGBColor(0x4B, 0x5E, 0x59)
BLUES = ["EFF3FF", "BDD7E7", "6BAED6", "3182BD", "08519C"]
TILE, OVL = 1600, 4
prs = Presentation(SRC)
tmpl = prs.slides[21]
KEEP = {"Google Shape;395;p22", "Google Shape;396;p22", "Google Shape;397;p22", "Google Shape;398;p22",
        "Google Shape;399;p22", "Google Shape;400;p22"}
LABEL = "WATERSHARING ANALYSIS IMPROVEMENTS"
NOTE = "RE-PEAT sub-KHG prioritisation and water balance (CHIRPS, MOD16); forest area 2023; licences 2025; DMPG villages. Pilot"


def new_slide(title, footnote=None):
    s = prs.slides.add_slide(tmpl.slide_layout)
    for ph in list(s.placeholders):
        ph._element.getparent().remove(ph._element)
    for sh in tmpl.shapes:
        if sh.name in KEEP:
            s.shapes._spTree.append(copy.deepcopy(sh._element))
    n = len(prs.slides)
    for sh in s.shapes:
        if not sh.has_text_frame:
            continue
        t = sh.text_frame.text
        r = sh.text_frame.paragraphs[0].runs
        if t == "CLOSING":
            r[0].text = LABEL
        elif t == "Notes and next steps":
            r[0].text = title
            for extra in r[1:]:
                extra.text = ""
        elif t.strip() == "22":
            r[0].text = str(n)
    if footnote:
        tb = s.shapes.add_textbox(Inches(5.2), Inches(7.05), Inches(6.9), Inches(0.3))
        p = tb.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.RIGHT
        run = p.add_run(); run.text = footnote
        run.font.size, run.font.name, run.font.color.rgb = Pt(8), FONT, GREY
        tb.text_frame.word_wrap = True
    return s


def tiled_picture(s, path, left, top, w, h, name):
    """Fit the PNG into the box (inches), centred, as a group of <=1600 px tiles."""
    im = Image.open(path).convert("RGB")
    iw, ih = im.size
    sc = min(w / iw, h / ih)                         # inches per pixel
    x0, y0 = left + (w - iw * sc) / 2, top + (h - ih * sc) / 2
    nx, ny = -(-iw // (TILE - 2 * OVL)), -(-ih // (TILE - 2 * OVL))
    g = s.shapes.add_group_shape()
    g.name = name
    xs = [round(i * iw / nx) for i in range(nx + 1)]
    ys = [round(j * ih / ny) for j in range(ny + 1)]
    for j in range(ny):
        for i in range(nx):
            a, b = max(xs[i] - OVL, 0), max(ys[j] - OVL, 0)
            c, d = min(xs[i + 1] + OVL, iw), min(ys[j + 1] + OVL, ih)
            assert c - a <= TILE and d - b <= TILE
            buf = io.BytesIO(); im.crop((a, b, c, d)).save(buf, "PNG", optimize=True); buf.seek(0)
            g.shapes.add_picture(buf, Inches(x0 + a * sc), Inches(y0 + b * sc), Inches((c - a) * sc), Inches((d - b) * sc))
    return nx * ny, (iw, ih), sc * iw


def cell(c, text, size=8.5, bold=False, fill=None, color=DARK, align=PP_ALIGN.RIGHT):
    c.text = " "
    c.margin_left = c.margin_right = Inches(0.04)
    c.margin_top = c.margin_bottom = Inches(0.0)
    c.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = c.text_frame.paragraphs[0]; p.alignment = align
    r = p.runs[0] if p.runs else p.add_run()
    r.text = text
    r.font.size, r.font.bold, r.font.name, r.font.color.rgb = Pt(size), bold, FONT, color
    c.fill.solid(); c.fill.fore_color.rgb = RGBColor.from_string(fill or "FFFFFF")


def kelas(k):
    k = str(k).lower()
    return "High" if "tinggi" in k else "Medium" if "sedang" in k else "Low" if "rendah" in k else "–"


log = {}
# 1. gridded glyph map
s = new_slide("Sugihan – Lumpur: licence land dominates, wet or dry", NOTE)
log["grid"] = tiled_picture(s, X + "slide_grid.png", 0.55, 1.5, 12.4, 5.5, "gridded glyph map")
# 2. glyph per sub-KHG
s = new_slide("Villages and licences sit mostly in the drier sub-KHG", NOTE)
log["unit"] = tiled_picture(s, X + "slide_unit.png", 0.55, 1.5, 12.4, 5.5, "sub-KHG glyph map")
# 3. necklace + native reference table in ring order
s = new_slide("Necklace view: every sub-KHG with its land holders", NOTE)
log["necklace"] = tiled_picture(s, X + "slide_necklace.png", 0.45, 1.5, 8.55, 5.5, "necklace map")
order = json.load(open(X + "slide_necklace_order.json"))["order"]
d = pd.read_csv(W + "subkhg_shares.csv").set_index("no").loc[order].reset_index()
cols = [("No.", .42), ("Water\nmm/mo", .66), ("Licence\n%", .6), ("Forest\n%", .55), ("APL\n%", .45), ("DMPG\n%", .55), ("Priority", .62)]
tw = sum(w for _, w in cols)
left = 12.95 - tw
tb = s.shapes.add_table(len(d) + 1, len(cols), Inches(left), Inches(1.5), Inches(tw), Inches(5.5)).table
tb.first_row = True
for j, (h, w) in enumerate(cols):
    tb.columns[j].width = Inches(w)
    cell(tb.cell(0, j), h, size=8, bold=True, fill="E6EEEC", color=HEAD, align=PP_ALIGN.CENTER)
tb.rows[0].height = Inches(0.36)
rh = (5.5 - 0.36) / len(d)
for i, r in d.iterrows():
    tb.rows[i + 1].height = Inches(rh)
    pc = lambda v: f"{round(v * 100)}"  # noqa: E731
    cell(tb.cell(i + 1, 0), str(r.no), bold=True, align=PP_ALIGN.CENTER)
    k = int(r.wb_class)
    cell(tb.cell(i + 1, 1), f"{r.u_wb_mean:.0f}", fill=BLUES[k], color=RGBColor(0xFF, 0xFF, 0xFF) if k >= 3 else DARK, align=PP_ALIGN.CENTER)
    for j, c in enumerate(["lic", "forest", "apl", "dmpg"], start=2):
        cell(tb.cell(i + 1, j), pc(r[c]))
    cell(tb.cell(i + 1, 6), kelas(r.kelas), align=PP_ALIGN.CENTER)
prs.save(OUT)
print("slides:", len(prs.slides), log, "table rows", len(d), "row h in", round(rh, 3))
