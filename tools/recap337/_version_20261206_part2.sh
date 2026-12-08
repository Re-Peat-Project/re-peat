#!/usr/bin/env bash
# Part 2 of the 6 Dec 2026 recap version (sekat outside their KHG removed): KLH base workbook, packages, forest-area split, R3,
# report and slides. Run from the workspace root after run_all.py ... excel excel_publik.
set -e
PY=".venv/Scripts/python.exe -W ignore"
T=re-peat/tools/recap337
K=_exports/KLH_kawasan_hutan_337KHG_20261206
echo "=== base workbook: new internal recap in the owner's sheet order"
$PY - <<'EOF'
from openpyxl import load_workbook
src = "_exports/recap337/Rekap_End_to_End_337_KHG_20261127.xlsx"
dst = "_exports/KLH_kawasan_hutan_337KHG_20261206/_sumber/Rekap_337_KHG_edit_Dany_20261206.xlsx"
wb = load_workbook(src)
order = ["Ringkasan", "Rincian 337 KHG", "Kendala dan tindak lanjut", "Per provinsi", "Kamus kolom", "Kamus data spasial"]
wb._sheets = [wb[n] for n in order] + [s for s in wb._sheets if s.title not in order]
wb.save(dst)
print(dst, wb.sheetnames)
EOF
echo "=== package (BPGMN, without the new report yet)"
$PY $T/package.py
echo "=== kawasan"
$PY $T/recap337_kawasan.py --skip-spatial --base-xlsx $K/_sumber/Rekap_337_KHG_edit_Dany_20261206.xlsx
echo "=== R3"
$PY $T/recap337_r3.py
$PY $T/recap337_r3_biaya.py
echo "=== report figures and figures/angka.json (read by the report and the slides)"
$PY $T/report/figures.py
echo "=== report (KLH folder)"
$PY $T/report/build_report.py --out $K
echo "=== slides (Indonesian for KLH, English for the World Bank)"
$PY $T/report/slides/figures_slides.py
$PY $T/report/figures.py --lang en
$PY $T/report/slides/figures_slides.py --lang en
$PY $T/report/diagrams/translate_en.py
$PY $T/report/slides/build_slides.py
$PY $T/report/slides/build_slides.py --lang en
echo "=== report into the BPGMN package"
cp -p $K/Laporan_Metodologi_337_KHG_RE-PEAT.docx _exports/bpgm_337/laporan/Laporan_Metodologi_337_KHG_RE-PEAT.docx
$PY $T/package.py
echo PART2_DONE
