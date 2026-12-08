"""Budget lookup workbook for peers: Perdirjen PPKL P.16/2022 unit costs, the prices the chain uses, and an estimator.

  .venv/Scripts/python.exe re-peat/tools/budget_lookup_xlsx.py

Reads re-peat/docs/reference/perdirjen_p16_2022_unit_costs.csv (tools/extract_perdirjen_p16.py), the type names and design
pages from the book's table of contents (text layer of the PDF, pages 5-10), repeat-pump/configs/proposed_defaults.yaml (budget
section) and repeat-pump/repeat_pump/data/budget_sources.csv. Writes re-peat/docs/reference/RE-PEAT_budget_lookup_P16_2022.xlsx.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

import pandas as pd
import pymupdf
import yaml
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.formula import ArrayFormula
from openpyxl.worksheet.table import Table, TableStyleInfo

HUB = Path(__file__).resolve().parents[1]
WS = HUB.parent
REF = HUB / "docs" / "reference"
PDF = REF / "Buku Perdirjen P.16 Tahun 2022 (Daftar Isi) 2.pdf"
OUT = REF / "RE-PEAT_budget_lookup_P16_2022.xlsx"
HEAD = PatternFill("solid", fgColor="1F4E5A")
INPUT = PatternFill("solid", fgColor="FFF2CC")
B = Font(bold=True)
W = Font(bold=True, color="FFFFFF")
RP = '#,##0'


def toc() -> dict:
    """code -> (type name as the book's table of contents writes it, design page) from PDF pages 5-10."""
    doc = pymupdf.open(PDF)
    t = " ".join(doc[i].get_text() for i in range(4, 10))
    t = re.sub(r"\s+", " ", t.replace("–", "-"))
    out = {}
    for m in re.finditer(r"\(KODE: ?([A-Z0-9\- ]+?)\)\s*\.*\s*(\d+)", t):
        before = t[:m.start()]
        name = before[before.rfind("Desain Teknis") + len("Desain Teknis"):].strip()
        code = m.group(1).replace(" ", "")
        name = re.sub(r"\s[ivx]+\s(?=dengan)", " ", re.sub(r"^dan Rincian Kegiatan\s*", "", name))
        out[code] = (name, int(m.group(2)))
    # the table of contents names KSE-HBPC-1L-P2 "Komposit PVC Beton Bertulang"; its neighbours P1 and P3 are hollow block precast
    if "KSE-HBPC-1L-P2" in out:
        out["KSE-HBPC-1L-P2"] = ("Sekat Kanal Hollow Block Precast Dengan Pelimpasan (the book's contents page names it Komposit PVC Beton Bertulang)", out["KSE-HBPC-1L-P2"][1])
    return out


def family(code: str) -> str:
    """The code without its size index: the type a peer picks before choosing a canal width."""
    if code.startswith("SBO-"):
        return "SBO-*-" + code.split("-")[-1]
    if code.startswith("KTI-"):
        return "KTI-*-" + code.split("-")[-1]
    return re.sub(r"-?\d+L?$", "", code.replace("KSE-3L-P2", "KSE-3L-P-2")) or code


GROUP = {"sekat": "Canal block (sekat kanal)", "penimbunan": "Canal infilling (penimbunan kanal)", "sumur_bor": "Deep well (sumur bor)"}


def describe(code: str, kind: str, toc_: dict) -> tuple[str, str, object]:
    c = code.replace("KSE-3L-P2", "KSE-3L-P-2")
    alt = {c, c.replace("-2L-", "-1L-"), code}
    hit = next((toc_[a] for a in alt if a in toc_), None)
    if kind == "penimbunan":
        name = "Penimbunan kanal (canal infilling)"
    elif kind == "sumur_bor":
        name = "Sumur bor (deep well)"
    elif hit:
        name = re.sub(r"^Sekat Kanal ", "Sekat kanal ", hit[0])
    else:
        name = ""
    perm = ("" if kind != "sekat" else
            "semi-permanent" if re.match(r"KSE-(\dL|PP-|2L-PPI)", code) else "permanent")
    return name, perm, (hit[1] if hit else None)


def header(ws, row, cols, widths=None):
    for j, c in enumerate(cols, 1):
        x = ws.cell(row=row, column=j, value=c)
        x.font, x.fill = W, HEAD
        x.alignment = Alignment(wrap_text=True, vertical="top")
    if widths:
        for j, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(j)].width = w


def main():
    uc = pd.read_csv(REF / "perdirjen_p16_2022_unit_costs.csv")
    tc = toc()
    preset = yaml.safe_load((WS / "repeat-pump" / "configs" / "proposed_defaults.yaml").read_text(encoding="utf-8"))["budget"]
    src = list(csv.DictReader((WS / "repeat-pump" / "repeat_pump" / "data" / "budget_sources.csv").read_text(encoding="utf-8").splitlines()))
    wb = Workbook()

    # ------------------------------------------------------------------ README
    ws = wb.active
    ws.title = "README"
    lines = [
        ("RE-PEAT budget lookup: canal blocks, canal infilling and wells", B),
        ("Unit costs of Perdirjen PPKL P.16/PPKL/PKEG/PKL.0/10/2022 (Standar Biaya Pembangunan Infrastruktur Pembasahan untuk Pemulihan Ekosistem Gambut, 6 Oct 2022), Lampiran I.", None),
        ("", None),
        ("Sheets", B),
        ("Unit_costs: every priced code of the standard (50 canal blocks, 12 infilling packages, 24 wells), with the canal width each block type is designed for.", None),
        ("Find_code: pick a block type and type the canal width; the sheet returns the code and price of the smallest design that fits.", None),
        ("Estimator: list codes and quantities (yellow cells); prices and totals fill in. Choose the price basis per row.", None),
        ("Chain_prices: the prices the RE-PEAT chain (repeat-pump, stage 12) uses by default, which code each one comes from, and how to change them.", None),
        ("Interventions: the intervention classes the chain gives each sub-KHG, and which items it prices for each.", None),
        ("Block_choice: which block type suits which canal (team review, 13 Nov 2026).", None),
        ("Other_prices: items outside the standard (revegetation, pumps, fuel) and cross-check figures, with their sources and check status.", None),
        ("", None),
        ("How to read the prices", B),
        ("Swakelola = self-managed (community or agency builds it); Kontraktual = built by a contractor. The chain uses swakelola as the low value, kontraktual as the high value and their midpoint as the central value.", None),
        ("Prices are rupiah of 2022 as published, NOT adjusted for inflation. They exclude the standard's equipment sets (Rincian Peralatan), the construction safety system (SMKK) and mobilisation.", None),
        ("Canal infilling (KTI) has contractual prices only. Codes are designed for the canal width shown (Lebar kanal); a canal wider than every design of a type needs another type or a site design.", None),
        ("KSE-1L (single-layer block) has no standard price: the book sets it at the local market price (harga pasar setempat).", None),
        ("The book's design chapter writes the hollow-block codes as KSE-HBPC-1L-P1..P3; the cost table (used here) writes KSE-HBPC-2L-P1..P3.", None),
        ("", None),
        ("Sources: re-peat/docs/reference/ (the book, the extracted CSV, the team review). Generated by re-peat/tools/budget_lookup_xlsx.py; do not edit the Unit_costs sheet by hand, rerun the script.", None),
    ]
    for i, (t, f) in enumerate(lines, 1):
        c = ws.cell(row=i, column=1, value=t)
        if f:
            c.font = f
        c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.column_dimensions["A"].width = 150

    # ------------------------------------------------------------------ Unit_costs
    ws = wb.create_sheet("Unit_costs")
    cols = ["Code", "Group", "Type (book)", "Permanence", "Family", "Canal width from (m)", "Canal width up to (m)", "Width (m)", "Length (m)",
            "Depth (m)", "Swakelola (Rp)", "Kontraktual (Rp)", "Central (Rp)", "Book note", "Design page (book)"]
    header(ws, 1, cols, [18, 30, 60, 15, 16, 12, 12, 9, 9, 9, 15, 15, 15, 22, 10])
    for r, x in enumerate(uc.itertuples(index=False), 2):
        name, perm, page = describe(x.kode, x.jenis, tc)
        if x.jenis == "sumur_bor":
            name = f"Sumur bor {x.dalam_m:g} m, {x.keterangan}"
        if x.jenis == "penimbunan":
            name = f"Penimbunan kanal, package {x.panjang_m:g} m long, fill {x.dalam_m:g} m deep"
        m = re.findall(r"([\d,]+)\s*m?\s*<\s*LK", str(x.keterangan).replace(" ", ""))
        lo = float(m[0].replace(",", ".")) if m else (0 if x.jenis != "sumur_bor" else None)
        sw = None if pd.isna(x.biaya_swakelola_idr) else int(x.biaya_swakelola_idr)
        kt = int(x.biaya_kontraktual_idr)
        vals = [x.kode, GROUP[x.jenis], name, perm, family(x.kode), lo, None if pd.isna(x.lebar_kanal_maks_m) else float(x.lebar_kanal_maks_m),
                None if pd.isna(x.lebar_m) else float(x.lebar_m), None if pd.isna(x.panjang_m) else float(x.panjang_m), float(x.dalam_m),
                sw, kt, None, x.keterangan, page]
        for j, v in enumerate(vals, 1):
            ws.cell(row=r, column=j, value=v)
        ws.cell(row=r, column=13, value=f"=IF(K{r}=\"\",L{r},(K{r}+L{r})/2)")
        for j in (11, 12, 13):
            ws.cell(row=r, column=j).number_format = RP
    n = len(uc) + 1
    ws.add_table(Table(displayName="UnitCosts", ref=f"A1:O{n}", tableStyleInfo=TableStyleInfo(name="TableStyleLight9", showRowStripes=True)))
    ws.freeze_panes = "B2"

    # ------------------------------------------------------------------ Find_code
    ws = wb.create_sheet("Find_code")
    fams = sorted({family(c) for c in uc.kode if c.startswith("KSE-")})
    ws["A1"], ws["A1"].font = "Find the block code for a canal width", B
    ws["A3"], ws["B3"] = "Block family (pick)", "KSE-3L-P"
    ws["A4"], ws["B4"] = "Canal width (m)", 10
    for c in ("B3", "B4"):
        ws[c].fill = INPUT
    ws["A6"], ws["B6"] = "Smallest design width that fits (m)", (f'=IF(SUMPRODUCT((Unit_costs!$E$2:$E${n}=B3)*(Unit_costs!$G$2:$G${n}>=B4))=0,'
                                                         f'"none: canal wider than every design of this type",'
                                                         f'MIN(IF((Unit_costs!$E$2:$E${n}=B3)*(Unit_costs!$G$2:$G${n}>=B4),Unit_costs!$G$2:$G${n})))')
    ws["A7"], ws["B7"] = "Code", f'=IFERROR(INDEX(Unit_costs!$A$2:$A${n},MATCH(1,INDEX((Unit_costs!$E$2:$E${n}=B3)*(Unit_costs!$G$2:$G${n}=B6),0),0)),"")'
    ws["A8"], ws["B8"] = "Type", '=IFERROR(INDEX(Unit_costs!C:C,MATCH(B7,Unit_costs!A:A,0)),"")'
    ws["A9"], ws["B9"] = "Swakelola (Rp)", '=IFERROR(INDEX(Unit_costs!K:K,MATCH(B7,Unit_costs!A:A,0)),"")'
    ws["A10"], ws["B10"] = "Kontraktual (Rp)", '=IFERROR(INDEX(Unit_costs!L:L,MATCH(B7,Unit_costs!A:A,0)),"")'
    ws["A11"], ws["B11"] = "Central (Rp)", '=IFERROR(INDEX(Unit_costs!M:M,MATCH(B7,Unit_costs!A:A,0)),"")'
    for c in ("B6", "B7"):                              # array formulas: Excel would otherwise apply implicit intersection
        ws[c] = ArrayFormula(c, ws[c].value)
    for c in ("B9", "B10", "B11"):
        ws[c].number_format = RP
    ws["A13"], ws["A13"].font = "Families (code without its size number) and the canal widths they cover", B
    header(ws, 14, ["Family", "Type (book)", "Canal widths covered (m)", "Codes"])
    dv = DataValidation(type="list", formula1=f"=$A$15:$A${14 + len(fams)}", allow_blank=False)
    ws.add_data_validation(dv)
    dv.add("B3")
    for i, f in enumerate(fams, 15):
        sub = uc[[family(c) == f for c in uc.kode]]
        name = describe(sub.kode.iloc[0], "sekat", tc)[0]
        ws.cell(row=i, column=1, value=f)
        ws.cell(row=i, column=2, value=name)
        ws.cell(row=i, column=3, value=f"up to {sub.lebar_kanal_maks_m.max():g}")
        ws.cell(row=i, column=4, value=", ".join(sub.kode))
    for col, w in zip("ABCD", (36, 70, 22, 70)):
        ws.column_dimensions[col].width = w

    # ------------------------------------------------------------------ Estimator
    ws = wb.create_sheet("Estimator")
    ws["A1"], ws["A1"].font = "Budget estimate: one row per item (yellow cells are yours)", B
    ws["A2"] = "Basis: Swakelola, Kontraktual or Central. Infilling (KTI) has no swakelola price; the kontraktual price is used."
    header(ws, 4, ["Code", "Quantity", "Basis", "Unit", "Type", "Unit price (Rp)", "Cost (Rp)", "Note"], [16, 10, 13, 10, 60, 16, 18, 40])
    dv_code = DataValidation(type="list", formula1=f"=Unit_costs!$A$2:$A${n}", allow_blank=True)
    dv_basis = DataValidation(type="list", formula1='"Swakelola,Kontraktual,Central"', allow_blank=True)
    ws.add_data_validation(dv_code)
    ws.add_data_validation(dv_basis)
    example = [("KSE-3L-P2", 20, "Central", "secondary canals"), ("KSE-PK-P-2", 5, "Central", "primary canals"),
               ("KSE-2L-P-4", 10, "Swakelola", "tertiary canals"), ("KTI-50-1", 8, "Kontraktual", "partial infill, 1 every 500 m of 4 km"),
               ("SBO-20-1", 12, "Swakelola", "fire wells")]
    for r in range(5, 45):
        for c in ("A", "B", "C", "H"):
            ws[f"{c}{r}"].fill = INPUT
        dv_code.add(f"A{r}")
        dv_basis.add(f"C{r}")
        if r - 5 < len(example):
            e = example[r - 5]
            ws[f"A{r}"], ws[f"B{r}"], ws[f"C{r}"], ws[f"H{r}"] = e[0], e[1], e[2], e[3]
        ws[f"D{r}"] = f'=IF(A{r}="","",IF(LEFT(A{r},3)="KTI","package",IF(LEFT(A{r},3)="SBO","well","block")))'
        ws[f"E{r}"] = f'=IF(A{r}="","",IFERROR(INDEX(Unit_costs!C:C,MATCH(A{r},Unit_costs!A:A,0)),"unknown code"))'
        ws[f"F{r}"] = (f'=IF(A{r}="","",IFERROR(IF(C{r}="Swakelola",IF(INDEX(Unit_costs!K:K,MATCH(A{r},Unit_costs!A:A,0))="",'
                       f'INDEX(Unit_costs!L:L,MATCH(A{r},Unit_costs!A:A,0)),INDEX(Unit_costs!K:K,MATCH(A{r},Unit_costs!A:A,0))),'
                       f'IF(C{r}="Kontraktual",INDEX(Unit_costs!L:L,MATCH(A{r},Unit_costs!A:A,0)),INDEX(Unit_costs!M:M,MATCH(A{r},Unit_costs!A:A,0)))),""))')
        ws[f"G{r}"] = f'=IF(OR(F{r}="",B{r}=""),"",F{r}*B{r})'
        ws[f"F{r}"].number_format = ws[f"G{r}"].number_format = RP
    ws["F46"], ws["F46"].font = "Total (Rp)", B
    ws["G46"], ws["G46"].font, ws["G46"].number_format = "=SUM(G5:G44)", B, RP
    ws["F47"], ws["G47"], ws["G47"].number_format = "Total (Rp billion)", "=G46/1E9", "0.00"
    ws.freeze_panes = "A5"

    # ------------------------------------------------------------------ Chain_prices
    ws = wb.create_sheet("Chain_prices")
    header(ws, 1, ["Setting (budget.*)", "Item it prices", "Low (Rp)", "Central (Rp)", "High (Rp)", "Unit", "Basis", "Source and note"],
           [30, 42, 15, 15, 15, 16, 22, 120])
    rows = [
        ("sekat_standard_idr", "Block on a secondary canal (and blocks of unknown class); KLH IPG estimate on secondary canals", "block"),
        ("sekat_primary_idr", "Block on a primary canal, when primary_block = concrete; IPG estimate share on primary canals", "block"),
        ("sekat_tertiary_idr", "Block on a tertiary canal (runs that analyse tertiary canals)", "block"),
        ("sekat_reinforced_idr", "Reinforced block (steep canal, slope rule)", "block"),
        ("canal_closure_segment_idr", "One partial infill (50 m) of a canal to close", "infill package"),
        ("canal_closure_idr_per_km", "Canal closure per km (not used when infill segments are priced)", "km"),
        ("well_idr", "Deep well (fire readiness, block_wells)", "well"),
        ("revegetation_idr_per_ha", "Revegetation of land ever burnt", "ha"),
        ("pump_idr", "Pump unit", "unit"),
        ("fuel_idr_per_l", "Pump fuel", "L"),
    ]
    for r, (k, item, unit) in enumerate(rows, 2):
        v = preset.get(k)
        note = next((s["figure_quoted"] for s in src if s["key"] == k and s["status"] == "standard"), "")
        other = next((s["source"] + ": " + s["figure_quoted"] for s in src if s["key"] == k and s["used"] in ("low", "central", "high", "low central high")), "")
        ws.cell(row=r, column=1, value=k)
        ws.cell(row=r, column=2, value=item)
        if isinstance(v, list):
            for j, x in enumerate(v, 3):
                ws.cell(row=r, column=j, value=x).number_format = RP
        else:
            ws.cell(row=r, column=3, value="not priced" if v is None else v)
        ws.cell(row=r, column=6, value=unit)
        ws.cell(row=r, column=7, value="P.16/2022" if note else "outside the standard" if v is not None else "")
        ws.cell(row=r, column=8, value=note or other)
    r = len(rows) + 3
    for t, v in [("Other settings", None), ("price_year", preset.get("price_year")), ("primary_block", preset.get("primary_block")),
                 ("canal_closure_spacing_m", preset.get("canal_closure_spacing_m")), ("well_radius_m", preset.get("well_radius_m")),
                 ("pump_hours_per_day", preset.get("pump_hours_per_day")), ("fuel_l_per_kwh", preset.get("fuel_l_per_kwh"))]:
        ws.cell(row=r, column=1, value=t).font = B if v is None else Font()
        if v is not None:
            ws.cell(row=r, column=2, value=v)
        r += 1
    r += 1
    for t in ["How to change a price for a chain run (Docker or workstation): in config/settings.yaml (all KHG) or config/overrides/<code>.yaml (one KHG):",
              "  pump:", "    set:", "      budget.primary_block: wooden          # back to the 1 Nov 2026 pricing (primary blocks at the wooden price)",
              "      budget.sekat_standard_idr: [76495000, 81604500, 86714000]", "      budget.canal_closure_spacing_m: 1000",
              "Then rerun the pump step: run --khg <code> --from pump (only the budget stage reruns, in seconds). See re-peat/docs/23-configuring-a-run.md."]:
        ws.cell(row=r, column=1, value=t).font = Font(name="Consolas") if t.startswith(" ") else Font()
        r += 1

    # ------------------------------------------------------------------ Interventions
    ws = wb.create_sheet("Interventions")
    header(ws, 1, ["Class (code)", "Label", "Items the chain prices", "Quantity basis"], [18, 42, 60, 100])
    iv = [
        ("close_canals", "Close or backfill canals (protected peat)", "canal_infill_segments; canal_closure_km (reported)",
         "canal km = canal density per km2 of peat (primary and secondary; tertiary when analysed) x peat area; one 50 m infill every canal_closure_spacing_m"),
        ("revegetate_fire", "Revegetation and fire readiness", "revegetation_ha; deep_wells", "ha ever burnt; wells = burnt ha / area one well covers (pi x 200 m radius = 12.6 ha)"),
        ("block_water", "Sekat and water supply", "sekat (modelled or IPG estimate); pump units and fuel when pumping is on", "modelled blocks in the analysed sub-KHG; elsewhere the KLH IPG estimate (sekat_tambahan)"),
        ("block_wells", "Sekat and deep wells", "sekat; deep_wells", "as block_water for sekat; wells as revegetate_fire"),
        ("block", "Sekat", "sekat", "modelled blocks, or the KLH IPG estimate"),
        ("maintain", "Maintain and monitor", "nothing priced", "-"),
    ]
    for r, row in enumerate(iv, 2):
        for j, v in enumerate(row, 1):
            ws.cell(row=r, column=j, value=v).alignment = Alignment(wrap_text=True, vertical="top")
    ws.cell(row=9, column=1, value="Block items: sekat_standard (secondary, wooden KSE-3L-P2), sekat_primary (primary, concrete KSE-PK-P-2), sekat_tertiary (KSE-2L-P-4), sekat_reinforced (KSE-PK-P-2). Source: repeat-pump/repeat_pump/core/interventions.py and budget.py.")

    # ------------------------------------------------------------------ Block_choice
    ws = wb.create_sheet("Block_choice")
    header(ws, 1, ["Canal", "Recommended block (team review)", "P.16 families that match", "Chain default", "Notes"], [14, 50, 40, 22, 90])
    bc = [("Primary", "Concrete or masonry with spillway (durable for high flow; boat passage possible)", "KSE-PK-P-, KSE-PK-PT-, KSE-PBPC-2L-P, KSE-KPVC-2L-P",
           "KSE-PK-P-2", "Needs a firm foundation; largest standard concrete design is for canals up to 7 m, so wider primary canals need a site design (price is a lower bound)."),
          ("Secondary", "Wooden box dam (2-3 layers) or compacted peat dam", "KSE-3L-P-, KSE-2L-P-, KSE-4L-TP-", "KSE-3L-P2",
           "Head kept within about 40 cm; needs a bypass/spillway. Compacted peat dams have no P.16 code."),
          ("Tertiary", "Canal infilling or gate/stoplog near housing or plantations; else a small box dam with peat fill",
           "KSE-2L-P-, KSE-PP-2L-P-, KSE-2L-PPI- (gated), KTI-50-", "KSE-2L-P-4", "Partial infill in series (e.g. every 500 m) is the review's suggestion.")]
    for r, row in enumerate(bc, 2):
        for j, v in enumerate(row, 1):
            ws.cell(row=r, column=j, value=v).alignment = Alignment(wrap_text=True, vertical="top")
    ws.cell(row=6, column=1, value="Source: Canal Blocking for Peatland Restoration (RE-PEAT team review, 13 Nov 2026), re-peat/docs/reference/.")

    # ------------------------------------------------------------------ Other_prices
    ws = wb.create_sheet("Other_prices")
    keys = ["key", "used", "figure_quoted", "unit", "place_period", "source", "url", "status", "note"]
    header(ws, 1, keys, [24, 16, 60, 16, 22, 50, 50, 12, 60])
    for r, s in enumerate([s for s in src if s["status"] != "standard"], 2):
        for j, k in enumerate(keys, 1):
            ws.cell(row=r, column=j, value=s.get(k, "")).alignment = Alignment(wrap_text=True, vertical="top")

    wb.save(OUT)
    print(OUT, len(uc), "codes,", len(fams), "block families,", sum(1 for c in uc.kode if describe(c, "sekat", tc)[2]), "with a design page")


if __name__ == "__main__":
    main()
