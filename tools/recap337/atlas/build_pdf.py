"""Assemble the KHG profile atlas (annex to the 337-KHG report, English, for the World Bank) as PDF volumes.

    python build_pdf.py [--codes CODE ...] [--volume NAME] [--out FILE]

Reads <OUT>/khg/<code>/ (khg_figs.py) and writes HTML pages, printed to A4 landscape PDF with Chromium (Playwright):
cover, how to read a profile, national 3R summary, index, then 4 pages per KHG (overview, rewetting, revegetation,
revitalisation), each R page with its budget band. Every page carries a tab strip linking the KHG's four pages and the index;
the PDF outline (bookmarks) lists every KHG. Volumes by island keep the files small.
"""
import html, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (WS, OUT, ASSETS, R, R3XLSX, VERSION_TEXT, INK, TEAL, TEAL_D, MUTED, RULE, LIGHT, R1C, R2C, R3C,  # noqa: E402
                    R1L, R2L, R3L, fmt)
import pandas as pd  # noqa: E402

TYPES = {"A": "Quick action", "B": "Multi-party coordination", "C": "Medium urgency", "D": "Protect and monitor", "E": "Monitor"}
NATI = {"pembasahan": "rewetting", "pembasahan dan revegetasi": "rewetting and revegetation", "revegetasi": "revegetation",
        "perlindungan": "protection"}
CAT = {"1": "Block design and budget", "2": "Analysed: no blocks needed", "3": "No primary or secondary canals mapped",
       "5": "Too small to design"}
VOLUMES = [("Sumatera", ("1", "2")), ("Kalimantan", ("6",)), ("Sulawesi and Papua", ("7", "8", "9"))]
REASON_EN = {"tidak ada kanal sama sekali": "no canals at all in the national canal map",
             "semua usulan sekat berada di luar batas KHG": "every proposed block lies outside the KHG boundary"}


def e(x):
    return html.escape(str(x))


def bn(v, d=1):
    if 0 < v < 0.05 and d == 1:
        return "< IDR 0.1 bn"
    return f"IDR {v:,.{d}f} bn"


def uri(path):
    return "file:///" + path.replace("\\", "/")


def svg(path):
    """Inline an SVG chart (keeps text as text, crisp at any zoom)."""
    if not os.path.exists(path):
        return ""
    s = open(path, encoding="utf-8").read()
    return s[s.index("<svg"):]


CSS = f"""
@page {{ size: 297mm 210mm; margin: 0; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; font-family: 'Plus Jakarta Sans', 'Segoe UI', sans-serif; color: {INK}; font-size: 8.6pt; }}
.page {{ width: 297mm; height: 210mm; position: relative; overflow: hidden; page-break-after: always; break-after: page;
        counter-increment: pg; padding: 0; }}
a {{ color: inherit; text-decoration: none; }}
header {{ position: absolute; top: 0; left: 0; right: 0; height: 17mm; padding: 4mm 10mm 0 10mm; display: flex;
         justify-content: space-between; align-items: flex-start; border-bottom: .3mm solid {RULE}; }}
.kname {{ font-size: 15pt; font-weight: 700; line-height: 1.05; }}
.ksub {{ font-size: 7.8pt; color: {MUTED}; margin-top: 1.2mm; }}
nav {{ display: flex; gap: 1.2mm; margin-top: .5mm; }}
nav a {{ font-size: 7.6pt; font-weight: 600; padding: 1.6mm 3mm; border-radius: 1.6mm 1.6mm 0 0; background: {LIGHT}; color: {MUTED}; }}
nav a.on {{ color: white; }}
nav a.ov.on {{ background: {TEAL_D}; }} nav a.r1.on {{ background: {R1C}; }} nav a.r2.on {{ background: {R2C}; }} nav a.r3.on {{ background: {R3C}; }}
nav a.r1 {{ border-bottom: .9mm solid {R1C}; }} nav a.r2 {{ border-bottom: .9mm solid {R2C}; }} nav a.r3 {{ border-bottom: .9mm solid {R3C}; }}
nav a.ov {{ border-bottom: .9mm solid {TEAL_D}; }} nav a.ix {{ background: none; border: .25mm solid {RULE}; border-radius: 1.6mm; }}
.body {{ position: absolute; top: 19mm; left: 10mm; right: 10mm; bottom: 36mm; display: flex; gap: 6mm; }}
.body.full {{ bottom: 12mm; }}
.map {{ width: 160mm; height: 150mm; flex: none; display: flex; align-items: center; justify-content: center; }}
.map img {{ max-width: 160mm; max-height: 150mm; }}
.side {{ flex: 1; display: flex; flex-direction: column; gap: 2.2mm; min-width: 0; }}
.side h2 {{ font-size: 13pt; margin: 0; line-height: 1.1; }}
.lead {{ font-size: 8.4pt; line-height: 1.38; margin: 0; color: {INK}; }}
.kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 1.8mm; }}
.kpi {{ background: {LIGHT}; border-radius: 1.6mm; padding: 1.8mm 2.2mm; }}
.kpi b {{ display: block; font-size: 12.5pt; line-height: 1.05; }}
.kpi span {{ font-size: 6.6pt; color: {MUTED}; line-height: 1.2; display: block; margin-top: .6mm; }}
.r1 .kpi {{ background: {R1L}; }} .r2 .kpi {{ background: {R2L}; }} .r3 .kpi {{ background: {R3L}; }}
.chart h3 {{ font-size: 8pt; margin: 0 0 .6mm 0; color: {INK}; }}
.chart .note {{ font-size: 6.5pt; color: {MUTED}; margin-top: .4mm; }}
.chart svg {{ width: 100%; height: auto; display: block; }}
.budget {{ position: absolute; left: 10mm; right: 10mm; bottom: 11mm; height: 23mm; border-radius: 2mm; padding: 2.2mm 3.5mm;
          display: grid; grid-template-columns: 52mm 1fr 40mm; gap: 4mm; align-items: center; }}
.r1 .budget {{ background: {R1L}; }} .r2 .budget {{ background: {R2L}; }} .r3 .budget {{ background: {R3L}; }}
.budget .bt {{ font-size: 7pt; color: {MUTED}; text-transform: uppercase; letter-spacing: .04em; }}
.budget .bv {{ font-size: 15pt; font-weight: 700; line-height: 1.1; }}
.budget .br {{ font-size: 7pt; color: {MUTED}; }}
.budget svg {{ width: 100%; height: auto; display: block; }}
.budget .share {{ font-size: 7.2pt; line-height: 1.3; }}
.budget .share b {{ font-size: 13pt; display: block; }}
footer {{ position: absolute; bottom: 0; left: 0; right: 0; height: 9mm; padding: 0 10mm; display: flex; align-items: center;
         justify-content: space-between; font-size: 6.8pt; color: {MUTED}; border-top: .3mm solid {RULE}; }}
footer .logos img {{ height: 5mm; margin-left: 3mm; vertical-align: middle; }}
.sup {{ font-size: 6pt; color: {MUTED}; margin-left: 5mm; vertical-align: middle; }}
.cover .logos .sup {{ font-size: 8pt; margin-left: 6mm; margin-right: -8mm; }}
footer .pg::after {{ content: counter(pg); font-weight: 700; color: {INK}; }}
table.t {{ border-collapse: collapse; width: 100%; font-size: 7.2pt; }}
table.t th {{ text-align: left; font-weight: 600; color: {MUTED}; border-bottom: .3mm solid {RULE}; padding: .8mm 1mm; }}
table.t td {{ border-bottom: .2mm solid #e8ecea; padding: .8mm 1mm; vertical-align: top; }}
table.t td.n {{ text-align: right; white-space: nowrap; }}
.facts td:first-child {{ color: {MUTED}; width: 34mm; }}
.locator {{ position: absolute; right: 0; bottom: 0; width: 48mm; }}
.pill {{ display: inline-block; padding: .4mm 2mm; border-radius: 3mm; font-size: 7pt; font-weight: 600; color: white; }}
.cover {{ background: {TEAL_D}; color: white; }}
.cover .t1 {{ position: absolute; left: 20mm; top: 52mm; font-size: 30pt; font-weight: 700; line-height: 1.1; width: 220mm; }}
.cover .t2 {{ position: absolute; left: 20mm; top: 98mm; font-size: 13pt; color: #cfe8e2; width: 220mm; line-height: 1.4; }}
.cover .bar {{ position: absolute; left: 20mm; top: 44mm; display: flex; gap: 0; }}
.cover .bar span {{ width: 22mm; height: 3mm; }}
.cover .logos {{ position: absolute; left: 0; right: 0; bottom: 0; height: 26mm; background: white; display: flex; align-items: center;
                gap: 12mm; padding: 0 20mm; }}
.cover .logos img {{ height: 13mm; }}
.cover .date {{ position: absolute; left: 20mm; bottom: 34mm; font-size: 10pt; color: #cfe8e2; }}
.prose {{ position: absolute; top: 22mm; left: 14mm; right: 14mm; bottom: 14mm; columns: 2; column-gap: 10mm; font-size: 8.8pt; line-height: 1.45; }}
.prose h2 {{ column-span: all; font-size: 16pt; margin: 0 0 4mm 0; }}
.prose h3 {{ font-size: 10pt; margin: 3mm 0 1mm 0; break-after: avoid; }}
.prose p {{ margin: 0 0 2mm 0; }}
.src {{ width: 100%; font-size: 7.6pt; break-inside: auto; }}
.src td {{ padding: .6mm 1.5mm; vertical-align: top; border-bottom: .2mm solid #e3e6e3; }}
.src td:first-child {{ width: 32%; }}
.ref {{ font-size: 7.4pt; padding-left: 4mm; text-indent: -4mm; margin: 0 0 1.4mm 0 !important; }}
.swatch {{ display: inline-block; width: 3mm; height: 3mm; border-radius: .6mm; vertical-align: middle; margin-right: 1mm; }}
.idx {{ position: absolute; top: 8mm; left: 12mm; right: 12mm; bottom: 11mm; }}
.ih {{ margin: 0 0 1.5mm 0; font-size: 16pt; }}
.icols {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10mm; }}
.inote {{ font-size: 6.6pt; color: {MUTED}; margin: 0 0 2mm 0; }}
.idx h4 {{ font-size: 8.5pt; margin: 2mm 0 .8mm 0; color: {TEAL_D}; break-after: avoid; }}
.idx .row {{ display: grid; grid-template-columns: 1fr 22mm 9mm; gap: 2mm; font-size: 7.2pt; padding: .45mm 0; border-bottom: .2mm solid #eef1f0;
            break-inside: avoid; }}
.idx .row .c {{ color: {MUTED}; font-size: 6.4pt; }}
.idx .row .b {{ text-align: right; }}
.nt {{ position: absolute; top: 7mm; left: 10mm; right: 10mm; }}
.nt h2 {{ font-size: 17pt; margin: 0; }}
.ncards {{ position: absolute; top: 24mm; left: 10mm; right: 10mm; display: grid; grid-template-columns: repeat(6, 1fr); gap: 3mm; }}
.nc {{ background: {LIGHT}; border-radius: 1.6mm; padding: 2mm 2.6mm; height: 19mm; }}
.nc b {{ display: block; font-size: 15pt; line-height: 1.05; }}
.nc span {{ font-size: 6.8pt; color: {MUTED}; line-height: 1.25; display: block; margin-top: .8mm; }}
.nrow2 {{ position: absolute; top: 46mm; left: 10mm; right: 10mm; height: 74mm; display: flex; gap: 7mm; }}
.nmap {{ width: 182mm; flex: none; }} .nmap img {{ width: 182mm; }}
.nside {{ flex: 1; }} .nside svg {{ width: 62mm; height: auto; display: block; }}
.nleg {{ font-size: 7pt; line-height: 1.7; margin-top: 1.5mm; }}
.nrow3 {{ position: absolute; top: 126mm; left: 10mm; right: 10mm; bottom: 12mm; display: flex; gap: 8mm; }}
.n3r {{ width: 152mm; flex: none; }} .n3r svg {{ width: 150mm; height: auto; display: block; }}
.nstats {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 2.5mm; margin-top: 3mm; }}
.nstats div {{ border-left: .8mm solid {R1C}; padding: .5mm 2mm; font-size: 6.8pt; color: {MUTED}; line-height: 1.25; }}
.nstats div:last-child {{ border-color: {R2C}; }}
.nstats b {{ display: block; font-size: 11pt; color: {INK}; }}
.nprov {{ flex: 1; }} .nprov svg {{ width: 100%; height: auto; display: block; }}
h3 {{ font-size: 8.4pt; margin: 0 0 1.2mm 0; }}
.note {{ font-size: 6.6pt; color: {MUTED}; }}"""


def logos():
    return (f'<img src="{uri(ASSETS + "ugm-horizontal.png")}"><img src="{uri(ASSETS + "klh-bplh.png")}">'
            f'<span class="sup">Supported by</span><img src="{uri(ASSETS + "world-bank.png")}">')


def footer():
    return (f'<footer><div>RE-PEAT · Annex: KHG profiles of the 337-KHG analysis · {e(VERSION_TEXT.replace("Desember", "December"))}'
            f' · <span class="pg"></span></div><div class="logos">{logos()}</div></footer>')


def head(f, on):
    c = f["code"]
    tabs = [("ov", "Overview"), ("r1", "Rewetting"), ("r2", "Revegetation"), ("r3", "Revitalisation")]
    nav = "".join(f'<a class="{k}{" on" if k == on else ""}" href="#k{c}-{k}">{t}</a>' for k, t in tabs)
    nav += '<a class="ix" href="#index">Index</a>'
    sub = (f'KHG {e(c)} · {e(f["province"])} · {fmt(f["area_ha"])} ha · '
           f'Type {e(f["type_id"] or "–")}: {e(TYPES.get(f["type_id"], "–"))}')
    return f'<header><div><div class="kname">{e(f["name"].replace(" - ", " – "))}</div><div class="ksub">{sub}</div></div><nav>{nav}</nav></header>'


def kpis(items):
    return '<div class="kpis">' + "".join(f'<div class="kpi"><b>{v}</b><span>{e(l)}</span></div>' for v, l in items) + "</div>"


def chart(title, path, note=""):
    return f'<div class="chart"><h3>{e(title)}</h3>{svg(path)}{f"<div class=note>{e(note)}</div>" if note else ""}</div>'


def totals(f):
    r1 = [sum(v[i] for v in f["budget_r1"].values()) for i in range(3)]
    r2 = f["budget_r2"]["revegetasi"]
    r3 = [f["budget_r3"]["paket"][i] + f["budget_r3"]["pendampingan"][i] for i in range(3)]
    return r1, r2, r3


COMP = {"r1": [("sekat_terhitung", "Computed blocks"), ("sekat_perkiraan", "Estimated blocks"), ("penimbunan", "Canal infill"),
               ("sumur_bor", "Deep wells"), ("pompa", "Pumps")],
        "r2": [("revegetasi", "Revegetation")], "r3": [("paket", "Livelihood packages"), ("pendampingan", "Village facilitation")]}


def budget_band(f, key, d, title, extra=""):
    r1, r2, r3 = totals(f)
    t = {"r1": r1, "r2": r2, "r3": r3}[key]
    tot = r1[1] + r2[1] + r3[1]
    src = {"r1": f["budget_r1"], "r2": f["budget_r2"], "r3": f["budget_r3"]}[key]
    if t[1] <= 0:
        why = ("no canal-block design" if key == "r1" else "no revegetation area priced" if key == "r2" else
               "no village in a rewetting or revegetation area")
        return (f'<div class="budget"><div><div class="bt">{e(title)}</div><div class="bv">–</div></div>'
                f'<div class="br" style="font-size:8pt">No cost estimated for this KHG: {e(why)}.</div><div></div></div>')
    comp = " · ".join(f"{e(lab)} <b>{fmt(src[k][1], 1)}</b>" for k, lab in COMP[key] if src.get(k, [0, 0, 0])[1] > 0)
    share = t[1] / tot * 100 if tot > 0 else 0
    return (f'<div class="budget"><div><div class="bt">{e(title)}</div><div class="bv">{bn(t[1])}</div>'
            f'<div class="br">range {fmt(t[0], 1)}–{fmt(t[2], 1)} bn{e(extra)}</div></div>'
            f'<div>{svg(d + "b_" + key + ".svg")}<div class="br" style="margin-top:1mm">{comp} (IDR bn)</div></div>'
            f'<div class="share"><b>{share:.0f}%</b>of this KHG\'s 3R budget ({bn(tot)})</div></div>')


def page_overview(f, d):
    c = f["code"]
    r1, r2, r3 = totals(f)
    ka = f["kawasan_ha"]
    kh = ka["Kawasan hutan"] / max(sum(ka.values()), 1) * 100
    cat = CAT.get(f["category"], "–")
    why = REASON_EN.get(f["category_reason"], f["category_reason"])
    needs = sentence_needs(f)
    rows = [("Province", f["province"]), ("KHG area", f"{fmt(f['area_ha'])} ha"),
            ("Peat area (KLH 2026)", f"{fmt(f['peat_ha'])} ha" if f["peat_ha"] else "–"),
            ("Forest estate / APL", f"{kh:.0f}% / {100 - kh:.0f}% of the KHG"),
            ("National priority type", f"{f['type_id'] or '–'}: {TYPES.get(f['type_id'], '–')}"),
            ("Urgency rank in the 337", f"{f['rank_urgency_337']}" if f["rank_urgency_337"] else "–"),
            ("Main need (national profile)", NATI.get(f["national_intervention"], f["national_intervention"] or "–")),
            ("Sub-KHG units", f"{f['n_sub_khg']} ({f['n_sub_khg_detailed']} with a detailed block design)"),
            ("Result", cat + (f" ({why})" if why else ""))]
    facts = "".join(f"<tr><td>{e(a)}</td><td>{e(b)}</td></tr>" for a, b in rows)
    return f"""<section class="page ov" id="k{c}-ov">{head(f, 'ov')}
<div class="body full"><div class="map"><img src="{uri(d + 'map_overview.jpg')}"></div>
<div class="side" style="position:relative"><h2>Overview</h2><p class="lead">{needs}</p>
<table class="t facts">{facts}</table>
{chart("Estimated cost of the three Rs", d + "c_3r.svg",
       f"Rewetting {bn(r1[1])} · revegetation {bn(r2[1])} · revitalisation {bn(r3[1])} (mid values)")}
{chart("Sub-KHG area by recommended intervention", d + "c_interv.svg", interv_note(f))}
{chart("Forest estate and other land use (APL)", d + "c_kawasan.svg")}
<img class="locator" src="{uri(d + 'locator.png')}"></div></div>{footer()}</section>"""


def interv_note(f):
    ia = f["intervention_ha"]
    tot = sum(ia.values()) or 1
    lab = {"close_canals": "close canals", "block": "blocks", "block_water": "blocks and water supply", "block_wells": "blocks and wells",
           "revegetate_fire": "revegetation", "maintain": "maintain"}
    return " · ".join(f"{lab[k]} {v / tot * 100:.0f}%" for k, v in sorted(ia.items(), key=lambda x: -x[1]) if v > 0)


def sentence_needs(f):
    r1, r2, r3 = totals(f)
    bl = f["blocks"]
    if f["category"] == "3":
        return (f"No primary or secondary canals are mapped in this KHG, so no canal blocks were designed. The profile shows its fire "
                f"history, land cover and the villages and people living on its peat; the satellite image shows the land as it is.")
    if f["category"] == "5":
        return "This KHG is very small and was not designed. Its fire history and villages are shown for completeness."
    if f["category"] == "2":
        return ("The analysis was completed but found no canal stretch that needs a block"
                + (", because every proposed block lay outside the KHG boundary." if "di luar" in f["category_reason"] else ".")
                + " Revegetation and village support may still apply.")
    tot = r1[1] + r2[1] + r3[1]
    return (f"Restoring this KHG is estimated at {bn(tot)}: {bn(r1[1])} to rewet the peat "
            f"({fmt(bl['Computed'] + bl['Estimated'])} new canal blocks and {fmt(f['infill_segments'])} canal fill segments), "
            f"{bn(r2[1])} to revegetate {fmt(f['revegetation_ha'])} ha of burned peat, and {bn(r3[1])} to support "
            f"{fmt(sum(f['villages'].values()))} villages.")


def page_r1(f, d):
    c = f["code"]
    ck, bl = f["canal_km"], f["blocks"]
    held = sum(h["held_m3"] for h in f["held"]); defi = sum(h["deficit_m3"] for h in f["held"])
    k = kpis([(fmt(ck["Primary"] + ck["Secondary"]), "km of primary and secondary canals"),
              (fmt(bl["Computed"] + bl["Estimated"]), "new canal blocks (computed + estimated)"),
              (fmt(f["infill_segments"]), "fill segments of 50 m in canals of protected peat"),
              (f"{held / defi * 100:.0f}%" if defi > 0 else "–", "of the dry-season deficit held, designed sub-KHG")])
    if f["category"] == "1":
        parts = []
        if bl["Computed"]:
            parts.append(f"the design places {fmt(bl['Computed'])} blocks where they raise the canal water most")
        if bl["Estimated"]:
            parts.append(f"{fmt(bl['Estimated'])} more are estimated with KLH's IPG rule in the sub-KHG not designed in detail")
        if f["infill_km"] > 0:
            parts.append(f"canals in protected peat get {fmt(f['infill_segments'])} fill segments of 50 m, one every 500 m "
                         f"(about {fmt(f['infill_km'])} km of canal)")
        lead = ("Canals drain the peat and let it dry and burn. Blocks hold water back in the canals; where peat is protected, canals "
                "are backfilled. Here " + "; ".join(parts) + "."
                + (f" {fmt(bl['Existing'])} blocks already exist." if bl["Existing"] else "")
                + (f" {f['blocks_set_apart']} proposed block{'s' if f['blocks_set_apart'] > 1 else ''} fell outside the KHG and "
                   f"{'are' if f['blocks_set_apart'] > 1 else 'is'} not counted." if f["blocks_set_apart"] else ""))
    else:
        lead = ("No canal-block design for this KHG. "
                + ("The national canal map has no primary or secondary canals here; the satellite image lets the reader judge "
                   "whether canals exist that the map misses." if f["category"] == "3" else
                   "Every proposed block lay outside the KHG boundary." if "di luar" in f["category_reason"] else
                   "The analysis found no canal stretch that needs a block."))
    note = "" if f["category"] == "1" else " · not designed"
    return f"""<section class="page r1" id="k{c}-r1">{head(f, 'r1')}
<div class="body"><div class="map"><img src="{uri(d + 'map_r1.jpg')}"></div>
<div class="side"><h2 style="color:{R1C}">Rewetting</h2><p class="lead">{e(lead)}</p>{k}
{chart("Canal network", d + "c_canals.svg", "Raised by blocks: stretches whose dry-season water level the computed blocks raise. "
       "Backfill basis: primary and secondary canal km in protected peat priced for backfilling")}
{chart("Canal blocks", d + "c_blocks.svg")}
{chart("Water held by the blocks vs the dry-season water deficit, per designed sub-KHG", d + "c_held.svg") if f["held"] else ""}
</div></div>{budget_band(f, 'r1', d, 'Rewetting budget', note)}{footer()}</section>"""


def page_r2(f, d):
    c = f["code"]
    by = f["burned_ha_year"]
    peak = max(by, key=lambda y: by[y]) if by and max(by.values()) > 0 else None
    lc = f["landcover_peat_ha"]; tot = sum(lc.values()) or 1
    k = kpis([(fmt(f["burned_ever_ha"]), "ha burned at least once 2015–2026"), (fmt(f["burned_2plus_ha"]), "ha burned twice or more"),
              (f"{lc.get('Forest', 0) / tot * 100:.0f}%", "of the peat still forested (2022)"),
              (fmt(f["revegetation_ha"]), "ha to revegetate (burned 2015–2026)")])
    lead = ("Peat that burns loses its forest and dries further. Revegetation replants the area burned since 2015 in the "
            "sub-KHG where fire is the main threat." + (f" The worst fire year here was {peak}, with {fmt(by[peak])} ha burned." if peak else
                                                        " No burned area is recorded here for 2015–2025."))
    return f"""<section class="page r2" id="k{c}-r2">{head(f, 'r2')}
<div class="body"><div class="map"><img src="{uri(d + 'map_r2.jpg')}"></div>
<div class="side"><h2 style="color:{R2C}">Revegetation</h2><p class="lead">{e(lead)}</p>{k}
{chart("Burned area per year (ha) · red: El Niño years", d + "c_burn.svg", "Source: KLH burned-area maps 2015–2025")}
{chart("Land cover of the peat, 2022", d + "c_landcover.svg")}
{chart("Peat damage, 2024 (KLH SKEG)", d + "c_damage.svg")}
</div></div>{budget_band(f, 'r2', d, 'Revegetation budget')}{footer()}</section>"""


def page_r3(f, d):
    c = f["code"]
    v, pe = f["villages"], f["people"]
    nv = sum(v.values()) or f.get("villages_no_group", 0)
    k = kpis([(fmt(nv), "villages overlapping the KHG"), (fmt(f.get("people_total", sum(pe.values()))), "people living inside the KHG (2020)"),
              (fmt(f["villages_dmpg"]), "villages already in DMPG / DPG"), (fmt(f["villages_target"]), "KLH target villages")])
    lead = ("Restoration lasts only if people living on the peat gain from it. Villages in rewetting and revegetation areas get a "
            "livelihood package and a year of village facilitation; villages in maintained areas are listed for monitoring.")
    hl = f["holders"][:7]
    rows = "".join(f'<tr><td>{e(h["holder"])}</td><td>{e(h["licence"])}</td><td class="n">{fmt(h["peat_ha"])}</td>'
                   f'<td class="n">{fmt(h["damaged_ha"])}</td></tr>' for h in hl)
    more = len(f["holders"]) - len(hl)
    tab = (f'<div class="chart"><h3>Licence holders on the peat</h3><table class="t"><tr><th>Holder</th>'
           f'<th>Licence</th><th class="n">Peat ha</th><th class="n">Damaged ha</th></tr>{rows}</table>'
           f'<div class="note">{f"+{more} more · " if more > 0 else ""}A licence is a land-status fact, not a statement about '
           f'responsibility for fire or damage.</div></div>') if hl else '<div class="chart"><h3>Licence holders</h3><div class="note">No business licence on the peat of this KHG.</div></div>'
    return f"""<section class="page r3" id="k{c}-r3">{head(f, 'r3')}
<div class="body"><div class="map"><img src="{uri(d + 'map_r3.jpg')}"></div>
<div class="side"><h2 style="color:{R3C}">Revitalisation</h2><p class="lead">{e(lead)}</p>{k}
{(chart("Villages by R3 group", d + "c_villages.svg") + chart("People inside the KHG by R3 group (WorldPop 2020)", d + "c_people.svg"))
  if sum(v.values()) else '<div class="chart"><h3>Villages by R3 group</h3><div class="note" style="font-size:7.6pt">No village is grouped for R3 here: the KHG has no rewetting or revegetation area. The map shows the village boundaries (grey lines in panel a).</div></div>'}
{tab}
</div></div>{budget_band(f, 'r3', d, 'Revitalisation budget', ' · not part of the IDR 14.2 tn')}{footer()}</section>"""


def page_cover(n_khg, volume):
    bar = "".join(f'<span style="background:{c}"></span>' for c in (R1C, R2C, R3C))
    return f"""<section class="page cover" id="cover"><div class="bar">{bar}</div>
<div class="t1">KHG profiles: rewetting, revegetation and revitalisation in {n_khg} peat hydrological units</div>
<div class="t2">Annex to the RE-PEAT analysis of KLH's 337 priority KHG · {e(volume)}<br>
Department of Geodetic Engineering, Universitas Gadjah Mada, for KLH/BPLH, supported by the World Bank</div>
<div class="date">{e(VERSION_TEXT.replace("Desember", "December"))}</div>
<div class="logos">{logos()}</div></section>"""


def page_howto():
    sw = lambda c: f'<span class="swatch" style="background:{c}"></span>'  # noqa: E731
    return f"""<section class="page" id="howto"><div class="prose"><h2>How to read a profile</h2>
<p>Each KHG (peat hydrological unit) has four pages. The tabs at the top of every page link them, and <b>Index</b> returns to the
list of KHG. Maps are on the left and the numbers on the right; the coloured band at the bottom of each R page gives that R's
estimated cost.</p>
<h3>{sw(TEAL_D)}Overview</h3><p>The KHG on a satellite image with its sub-KHG units (white lines), its national priority type, the
share in the forest estate, and the estimated cost of the three Rs side by side.</p>
<h3>{sw(R1C)}Rewetting (R1)</h3><p>Canals by class, the canal blocks (computed by the block-design model, estimated with KLH's IPG
rule, and already built), the canal stretches whose dry-season water level the computed blocks raise, canals in protected peat to
backfill, and pump stations. The sub-KHG are shaded by their recommended intervention. Budget: computed and estimated blocks, canal
infill, deep wells and pumps.</p>
<h3>{sw(R2C)}Revegetation (R2)</h3><p>How many times each place burned in 2015–2026, the sub-KHG where revegetation and fire readiness
come first, land cover (2022) and peat damage (2024). Budget: replanting all the area burned in 2015–2026 within the sub-KHG marked for revegetation; the
same area sets the number of deep wells.</p>
<h3>{sw(R3C)}Revitalisation (R3)</h3><p>Four small maps: villages by R3 group with DMPG/DPG villages, people per km² (WorldPop 2020),
the forest estate and business licences, and the satellite image with roads and rivers. Budget: a livelihood package per village
and one year of village facilitation. These costs are estimated separately and are <b>not</b> part of the IDR 14.2 tn rewetting and
revegetation budget of the 337 KHG.</p>
<h3>Revitalisation unit costs</h3><p>Villages in rewetting or revegetation areas (groups A and B) of a KHG with a block design get:</p>
<p><b>Livelihood packages:</b> one package per 2,000 people living in the village's intervention area (WorldPop 2020), at least 1
and at most 5 per village, at IDR 100–200 million per package (middle IDR 150 million). Low: BRG packages of IDR 99.9–110 million per
community group in Jambi (Jambi Ekspres, 3 September 2020). High: the BRG ceiling of IDR 200 million per community group in South
Sumatra (ANTARA Sumsel, 10–11 September 2018).</p>
<p><b>Village facilitation:</b> one per village for one year, IDR 113–360 million (middle IDR 236.5 million). Low: the DMPG programme in
Marampiau village, Tapin (Agustina et al., Jurnal Sylva Scienteae, SROI study). High: the average BRG Peat Care Village (DPG)
intervention per village including its facilitator (BRG Deputy III, 2017).</p>
<p>So a village of up to 2,000 people in an intervention area costs about IDR 213–560 million (middle IDR 386.5 million); each further
2,000 people add one package. Villages and wards in cities (kota) are listed but not costed, as few of their people farm peat.
A village in two KHG is costed once.</p>
<h3>Budget figures</h3><p>Costs are in IDR billion (bn) at 2022 unit prices (Perdirjen PPKL P.16/2022; revegetation and R3 from
published programme costs). In each budget band the coloured bar is the middle value, split into its components, and the thin
whisker below it is the low–high range of the total. The range comes from unit prices only: low uses self-managed (swakelola) prices
and high contractor prices, and for revitalisation the lowest and highest published programme costs. The middle value is the average
of the two. The quantities (blocks, hectares, villages) are the same at both ends, so the whisker is not a statistical error band and
does not include the uncertainty of the block counts. The budgets are a lower bound: maintenance, monitoring, mobilisation and price
changes since 2022 are not included.</p>
<p>Data sources and references are on the next page.</p>
</div>{footer()}</section>"""


SOURCES = [
    ("KHG boundaries", "National KHG map, SK.129/2017"),
    ("Canals and canal class", "KLH/BRGM canal map"),
    ("Existing canal blocks", "BRGM peat-rewetting infrastructure data"),
    ("Elevation", "DeltaDTM (Pronk et al., 2024), DEMNAS, KLHK LiDAR; corrected with ICESat-2 ATL08 and ESA WorldCover 2021"),
    ("Burned area and hotspots", "KLH burned-area maps 2015–2026; VIIRS 375 m"),
    ("Land cover 2022, peat damage 2024", "KLH PPEG thematic integration map (April 2026): land cover 2022, peat-ecosystem damage status (SKEG) 2024"),
    ("Peat function and depth", "KLH peat-ecosystem function map; BBSDLP peat depth (Anda et al., 2021)"),
    ("Rain and evapotranspiration", "CHIRPS, MOD16, ERA5"),
    ("Forest estate", "KLHK forest-estate map 1:250,000, 2023"),
    ("Business licences", "KLH licence map 2025 (PBPH, plantations, social forestry, mining)"),
    ("Villages", "Village boundaries 2023 (KLH); KLH target villages for peat restoration; DMPG (SiTMAT) and DPG (BRG) villages"),
    ("Population", "WorldPop 2020, 1 km, UN-adjusted (CC BY 4.0)"),
    ("Roads and rivers", "Rupabumi Indonesia (BIG)"),
    ("Satellite imagery", "Imagery © Google"),
    ("Unit prices R1, R2", "Perdirjen PPKL P.16/2022 (blocks, canal infill, deep wells); BRG and village cost studies (revegetation); 2026 market price (pumps)"),
]
REFS = [
    "Agustina, A., Pitri, R. M. N., & Mayawati, S. (2026). Social return on investment (SROI) dalam program Desa Mandiri Peduli Gambut "
    "di Desa Marampiau Kabupaten Tapin Kalimantan Selatan. Jurnal Sylva Scienteae, 9(4), 573–583. https://doi.org/10.20527/jss.v9i4.20703",
    "Anda, M., et al. (2021). Revisiting tropical peatlands in Indonesia: semi-detailed mapping, extent and depth distribution "
    "assessment. Geoderma, 402, 115235. https://doi.org/10.1016/j.geoderma.2021.115235",
    "ANTARA News Sumatera Selatan (10 September 2018). Pemerintah kucurkan Rp45 miliar untuk revitalisasi lahan gambut di Sumsel.",
    "Jambi Ekspres (3 September 2020). Kepala BRG RI berikan 3 bantuan paket revitalisasi ekonomi di Provinsi Jambi.",
    "Peraturan Direktur Jenderal PPKL Nomor P.16/PPKL/PKEG/PKL.0/10/2022 tentang Standar Biaya Pembangunan Infrastruktur Pembasahan untuk Pemulihan Ekosistem Gambut (6 October 2022).",
    "Peraturan Menteri LHK Nomor 4 Tahun 2024 tentang Penugasan Pelaksanaan Kegiatan Restorasi Gambut Tahun Anggaran 2024 "
    "(target locations for livelihood revitalisation).",
    "Pronk, M., et al. (2024). DeltaDTM: a global coastal digital terrain model. Scientific Data, 11, 273. https://doi.org/10.1038/s41597-024-03091-9",
    "Sigapnews (18 September 2017). BRG lakukan pembinaan peduli gambut Riau di 11 desa (statement of BRG Deputy III).",
    "WorldPop (2020). Global 1km population total adjusted to match the corresponding UNPD estimate. University of Southampton. "
    "https://doi.org/10.5258/SOTON/WP00671",
    "Methods, assumptions and the full reference list: RE-PEAT GIS team, report on the block design of the 337 priority KHG (KLH, December 2026).",
]


def page_sources():
    rows = "".join(f"<tr><td><b>{e(a)}</b></td><td>{e(b)}</td></tr>" for a, b in SOURCES)
    refs = "".join(f"<p class='ref'>{e(r)}</p>" for r in REFS)
    return f"""<section class="page" id="sources"><div class="prose"><h2>Data sources and references</h2>
<table class="t src">{rows}</table>
<h3>References</h3>{refs}</div>{footer()}</section>"""


def page_national(F):
    N = json.load(open(OUT + "national/facts.json"))
    d = OUT + "national/"
    cat = N["cat"]
    tot3 = N["r1_total"] + N["r2_total"] + N["r3_total"]
    cards = [(f"{N['khg']}", f"KHG analysed · {N['area_ha'] / 1e6:,.1f} million ha"),
             (f"{cat.get('1', 0)}", "KHG with a block design and budget"),
             (fmt(N["blocks_computed"] + N["blocks_estimated"]), f"new canal blocks ({fmt(N['blocks_computed'])} computed, "
                                                                 f"{fmt(N['blocks_estimated'])} estimated)"),
             (f"{N['r12_total'] / 1000:,.1f} tn", f"IDR, rewetting and revegetation (range {N['r12_range'][0] / 1000:,.1f}–"
                                                  f"{N['r12_range'][1] / 1000:,.1f} tn)"),
             (f"{N['r3_total'] / 1000:,.2f} tn", "IDR, revitalisation (separate estimate)"),
             (f"{N['people'] / 1e6:,.1f} m", f"people in {fmt(N['villages'])} villages inside the KHG")]
    cc = [TEAL_D, TEAL_D, R1C, R1C, R3C, R3C]
    cards_html = "".join(f'<div class="nc" style="border-top:1.2mm solid {c}"><b>{v}</b><span>{e(l)}</span></div>'
                         for (v, l), c in zip(cards, cc))
    labs = [("1", "Block design and budget", TEAL_D), ("2", "Analysed, no blocks needed", "#7fb7ad"),
            ("3", "No primary or secondary canals mapped", "#c9c4b5"), ("5", "Too small to design", "#e6e1d6")]
    leg = "".join(f'<div><span class="swatch" style="background:{c}"></span><b>{cat.get(k, 0)}</b> {e(t)}</div>' for k, t, c in labs)
    kv = N["kawasan"]["anggaran_miliar"]
    return f"""<section class="page" id="national">
<div class="nt"><h2>The 337 KHG at a glance</h2><div class="ksub">Peat hydrological units (KHG) on KLH's priority list, version of
7 December 2026. Costs in IDR at 2022 unit prices, middle values; a lower bound.</div></div>
<div class="ncards">{cards_html}</div>
<div class="nrow2"><div class="nmap"><h3>Where the money goes: 3R budget per hectare of KHG</h3><img src="{uri(d + 'n_map.png')}"></div>
<div class="nside"><h3>Result of the analysis, one square per KHG</h3>{svg(d + "n_waffle.svg")}<div class="nleg">{leg}</div>
<h3 style="margin-top:3mm">Rewetting and revegetation budget by land status</h3>{svg(d + "n_kawasan.svg")}
<div class="note">Forest estate IDR {kv.get("Kawasan hutan", 0) / 1000:,.2f} tn · other land use (APL) IDR {kv.get("APL", 0) / 1000:,.2f} tn</div></div></div>
<div class="nrow3"><div class="n3r"><h3>The three Rs: IDR {tot3 / 1000:,.1f} tn in total</h3>{svg(d + "n_3r.svg")}
<p class="lead" style="margin-top:2mm">Rewetting is four fifths of the cost, and most of it is backfilling canals in protected peat
(IDR {N["r1"]["Canal infill"] / 1000:,.1f} tn) and the blocks estimated with KLH's IPG rule (IDR {N["r1"]["Estimated blocks"] / 1000:,.1f} tn).
Revegetation replants {fmt(N["revegetation_ha"])} ha burned since 2015. Revitalisation gives
{fmt(N["r3_villages_main"])} villages in rewetting and revegetation areas a livelihood package and a year of facilitation
(range IDR {N["r3_range"][0] / 1000:,.2f}–{N["r3_range"][1] / 1000:,.2f} tn); it is estimated separately and is not part of the
IDR {N["r12_total"] / 1000:,.1f} tn.</p>
<div class="nstats"><div><b>{fmt(N["canal_ps_km"])} km</b>primary and secondary canals</div>
<div><b>{fmt(N["infill_segments"])}</b>canal fill segments of 50 m in protected peat</div>
<div><b>{fmt(N["existing_blocks"])}</b>blocks already built (BRGM)</div>
<div><b>{fmt(N["revegetation_ha"])} ha</b>burned peat to replant</div></div></div>
<div class="nprov"><h3>3R budget by province, IDR tn <span class="swatch" style="background:{R1C};margin-left:2mm"></span>R1
<span class="swatch" style="background:{R2C}"></span>R2 <span class="swatch" style="background:{R3C}"></span>R3</h3>{svg(d + "n_prov.svg")}</div></div>
{footer()}</section>"""


def page_index(F, rows_per_col=40):
    """Index by province over as many pages as needed: two columns per page, a province heading counts 1.6 rows and is never
    left alone at the bottom of a column."""
    items = []
    by = {}
    for f in F:
        by.setdefault(f["province"].split(",")[0].strip(), []).append(f)
    for prov in sorted(by):
        items.append(("h", prov, None))
        for f in sorted(by[prov], key=lambda x: x["name"]):
            items.append(("r", prov, f))
    cols, cur, used = [], [], 0.0
    for i, (kind, prov, f) in enumerate(items):
        need = 1.6 if kind == "h" else 1.0
        if kind == "h" and used + need + 1 > rows_per_col:      # keep a heading with its first row
            cols.append(cur); cur, used = [], 0.0
        elif used + need > rows_per_col:
            cols.append(cur); cur, used = [], 0.0
            if kind == "r":
                cur.append(("h", prov + " (continued)", None)); used = 1.6
        cur.append((kind, prov, f)); used += need
    if cur:
        cols.append(cur)

    def col_html(col):
        out = []
        for kind, prov, f in col:
            if kind == "h":
                out.append(f"<h4>{e(prov)}</h4>")
                continue
            r1, r2, r3 = totals(f)
            out.append(f'<a class="row" href="#k{f["code"]}-ov"><span>{e(f["name"].replace(" - ", " – "))} <span class="c">{e(f["code"])}</span></span>'
                       f'<span class="b">{bn(r1[1] + r2[1] + r3[1]) if f["category"] == "1" or (f["category"] == "2" and r1[1] + r2[1] + r3[1] > 0) else ("<span class=c>no blocks needed</span>" if f["category"] == "2" else "<span class=c>no design</span>")}</span>'
                       f'<span class="b c">{e(f["type_id"] or "")}</span></a>')
        return "".join(out)

    pages = []
    for k in range(0, len(cols), 2):
        first = k == 0
        title = "Index" if first else "Index (continued)"
        pid = ' id="index"' if first else ""
        body = "".join(f'<div class="icol">{col_html(c)}</div>' for c in cols[k:k + 2])
        pages.append(f'<section class="page"{pid}><div class="idx"><h2 class="ih">{title}</h2>'
                     f'<div class="inote">Budget: rewetting, revegetation and revitalisation, middle values · letter: national priority '
                     f'type (A quick action, B multi-party coordination, C medium urgency, D protect and monitor, E monitor)</div>'
                     f'<div class="icols">{body}</div></div>{footer()}</section>')
    return "".join(pages)


def build(codes, volume, out_pdf):
    F = []
    for c in codes:
        p = OUT + f"khg/{c}/facts.json"
        if os.path.exists(p):
            F.append(json.load(open(p)))
        else:
            print("missing figures:", c)
    order = sorted(F, key=lambda f: (f["province"], f["name"]))
    pages = [page_cover(len(order), volume), page_howto(), page_sources(), page_national(order), page_index(order)]
    for f in order:
        d = OUT + f"khg/{f['code']}/"
        pages += [page_overview(f, d), page_r1(f, d), page_r2(f, d), page_r3(f, d)]
    doc = f'<!doctype html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body>{"".join(pages)}</body></html>'
    hp = out_pdf.replace(".pdf", ".html")
    open(hp, "w", encoding="utf-8").write(doc)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        pg = b.new_page()
        pg.goto(uri(hp), wait_until="load", timeout=600000)
        pg.pdf(path=out_pdf, width="297mm", height="210mm", print_background=True, prefer_css_page_size=True, outline=True, tagged=True)
        b.close()
    print("wrote", out_pdf, len(pages), "pages")


if __name__ == "__main__":
    a = sys.argv[1:]
    codes = None
    if "--codes" in a:
        i = a.index("--codes") + 1
        j = next((k for k in range(i, len(a)) if a[k].startswith("--")), len(a))
        codes = a[i:j]
    vol = a[a.index("--volume") + 1] if "--volume" in a else "Pilot"
    out = a[a.index("--out") + 1] if "--out" in a else WS + "_exports/atlas_337KHG/RE-PEAT_KHG_profiles_pilot.pdf"
    build(codes, vol, out)
