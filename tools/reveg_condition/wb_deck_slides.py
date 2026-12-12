"""Append the revegetation-improvement slides to the WB deck (copy of the Drive file), matching the deck's own style."""
import copy
import sys
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from PIL import Image

SRC, OUT = sys.argv[1], sys.argv[2]
X = "D:/Github/_repeat-project/_exports/reveg_condition_pilot/"
FONT = "Plus Jakarta Sans"
DARK, TEAL, HEAD, GREY = RGBColor(0x0D, 0x26, 0x21), RGBColor(0x1F, 0x8A, 0x7A), RGBColor(0x00, 0x59, 0x4F), RGBColor(0x4B, 0x5E, 0x59)
prs = Presentation(SRC)
tmpl = prs.slides[21]                       # "Notes and next steps": side bar, label, title, underline, footer, page no.
KEEP = {"Google Shape;395;p22", "Google Shape;396;p22", "Google Shape;397;p22", "Google Shape;398;p22",
        "Google Shape;399;p22", "Google Shape;400;p22"}
LABEL = "REVEGETATION: PROPOSED IMPROVEMENT"


def new_slide(title, footnote=None):
    s = prs.slides.add_slide(prs.slide_layouts[0] if prs.slide_layouts[0].name == "BLANK" else tmpl.slide_layout)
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
        tb = s.shapes.add_textbox(Inches(6.2), Inches(7.05), Inches(5.9), Inches(0.3))
        p = tb.text_frame.paragraphs[0]
        p.alignment = 3  # right
        run = p.add_run(); run.text = footnote
        run.font.size, run.font.name, run.font.color.rgb = Pt(8), FONT, GREY
        tb.text_frame.word_wrap = True
    return s


def picture(s, path, left, top, w, h):
    iw, ih = Image.open(path).size
    sc = min(w / iw, h / ih)
    pw, ph = iw * sc, ih * sc
    s.shapes.add_picture(path, Inches(left + (w - pw) / 2), Inches(top + (h - ph) / 2), Inches(pw), Inches(ph))


def text(s, left, top, w, h, blocks, size=15):
    """blocks: list of (heading or None, [bullets])."""
    tb = s.shapes.add_textbox(Inches(left), Inches(top), Inches(w), Inches(h))
    tf = tb.text_frame; tf.word_wrap = True
    first = True
    for head, bullets in blocks:
        if head:
            p = tf.paragraphs[0] if first else tf.add_paragraph(); first = False
            r = p.add_run(); r.text = head
            r.font.size, r.font.bold, r.font.name, r.font.color.rgb = Pt(20), True, FONT, HEAD
            p.space_after = Pt(6)
        for b in bullets:
            p = tf.paragraphs[0] if first else tf.add_paragraph(); first = False
            r = p.add_run(); r.text = "•  " + b
            r.font.size, r.font.name, r.font.color.rgb = Pt(size), FONT, DARK
            p.space_after = Pt(5)
        if not first:
            tf.paragraphs[-1].space_after = Pt(14)
    return tb


SRC_NOTE = "KLH burned area; Sentinel-1/2; MapBiomas C5 2025; MODIS/FIRMS. Provisional"

# 1. the method
s = new_slide("How we want to improve the revegetation analysis")
text(s, 0.75, 1.75, 5.6, 5.2, [
    ("Now", ["Revegetation area = KLH burned area 2015-2026 inside the revegetation sub-KHG.",
             "All of it is costed as planting, whatever is growing there today.",
             "Fires after the last KLH update are not in the map."]),
    ("Why change", ["Much burned land has regrown; some has become oil palm or acacia.",
                    "Planting method and cost depend on what is on the ground now."]),
])
text(s, 7.0, 1.75, 5.7, 5.2, [
    ("Proposed: four layers per 20 m pixel", [
        "Condition now (Sentinel-2 and Sentinel-1, dry seasons 2025-26): bare or open → full planting; young trees → enrichment; "
        "forest-like → natural regeneration (Perdirjen PPKL P.4/2018).",
        "Burn history: times burned, from the KLH layer.",
        "Plantations now (MapBiomas Indonesia 2025): oil palm and acacia, reported apart as the licence holder's duty.",
        "Burns missing from KLH: Sentinel-2 burn-index drop in 2025-26 with a MODIS/FIRMS fire record."]),
    (None, ["Open data only; same script for every KHG."]),
], size=14)

# 2. overview of 6 KHG
s = new_slide("Six largest sample KHG: most burned land needs enrichment", SRC_NOTE)
picture(s, X + "fullkhg_overview_slide.png", 0.55, 1.5, 12.4, 5.45)

# 3-4. example maps
s = new_slide("Katingan – Sebangau: regrowing, with recent fires KLH missed", SRC_NOTE + ". Imagery © Google")
picture(s, X + "62.06-11-14.01/fullkhg_slide.png", 0.55, 1.5, 12.4, 5.5)
s = new_slide("Sugihan – Lumpur: burned land that became acacia", SRC_NOTE + ". Imagery © Google")
picture(s, X + "16.02.01/fullkhg_slide.png", 0.55, 1.5, 12.4, 5.5)

# 5. what it takes
s = new_slide("What a national run would take, and what needs checking")
text(s, 0.75, 1.75, 5.6, 5.2, [
    ("Six largest sample KHG (859,157 ha burned)", [
        "Bare or open, full planting: 167,776 ha (28% of non-plantation land).",
        "Young trees, enrichment: 352,838 ha (59%).",
        "Forest-like, natural regeneration: 76,856 ha (13%).",
        "Oil palm or acacia now: 182,812 ha (21% of burned land).",
        "Possibly burned in 2025-26 but not in KLH: 78,874 ha of new land, 168,841 ha re-burned (to verify)."]),
], size=14)
text(s, 7.0, 1.75, 5.7, 5.2, [
    ("Cost", ["17 sample KHG (46,237 km²): 242 Earth Engine compute hours, one night.",
              "All 337 KHG (175,647 km²): about 920 hours, roughly one month of our current quota."]),
    ("To check before use", ["Class thresholds against recent high-resolution imagery (Planet) and field plots.",
                             "Missed-burn layer: require a hotspot within ±30 days and remove flooding.",
                             "Species and unit cost per class from BRGM/UNRI practice."]),
], size=14)

prs.save(OUT)
print("slides:", len(prs.slides))
