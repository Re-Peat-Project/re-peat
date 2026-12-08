#!/usr/bin/env bash
# Version 20261207 of the 337-KHG recap: the 58 KHG whose sekat terhitung fell outside their own KHG, rerun by repeat-pump from
# stage 7 with sekat.outside_khg: separate (rerun_outside_khg.py; 3 local KHG rerun in place). Run from the workspace root.
# Delivered folders (20261129, 20261201, 20261206) are not touched; everything goes to *_20261207 folders.
set -e
# FROM3=1 resumes at step 3 (after the estimate merge); FROM_OUTSIDE=1 at the outside list; NOZIP=1 skips step 6
PY=".venv/Scripts/python.exe -W ignore"
T=re-peat/tools/recap337
R=_data/run337_drive
K6=_exports/KLH_kawasan_hutan_337KHG_20261206
K=_exports/KLH_kawasan_hutan_337KHG_20261207
export RECAP_VERSION=20261207
CODES=$($PY -c "import pandas as pd; print(' '.join(list(pd.read_csv('$R/rerun_outside/rerun_sources.csv',dtype=str).code)+['91.16.10','91.04.04','91.01.13']))")

if [ -z "$FROM3" ]; then
echo "=== 1. sources (rerun copies preferred), classification, recap"
$PY $T/run_all.py --only collect classify final
$PY -c "
import pandas as pd; d=pd.read_pickle('$R/recap337_final.pkl').set_index('code'); c='$CODES'.split()
print('rerun KHG by source:', d.loc[c,'src'].value_counts().to_dict())
assert (d.loc[c,'src'].isin(['rerun','local'])).all(), d.loc[c][~d.loc[c,'src'].isin(['rerun','local'])].src"

echo "=== 2. estimated blocks placed again for these KHG (their run budgets changed), merged into the full outputs"
$PY $T/sekat_estimate_place.py --workers 2 --only $CODES > $R/sekat_estimate_place_20261207.log 2>&1
tail -3 $R/sekat_estimate_place_20261207.log
$PY $T/merge_place_only.py 20261207
fi

echo "=== 3. recap, locations, outside, spatial package, kamus, details, workbooks"
# the 20261206 list (in _before_rerun_20261207/) must not be subtracted again: sekat_outside_khg.py writes the new one
if [ -z "$FROM_OUTSIDE" ]; then
rm -f $R/sekat_outside_khg.csv
$PY $T/run_all.py --only final locations outside final3 spatial kamus details excel excel_publik
else   # FROM_OUTSIDE=1: the recap and the points are current; redo the outside list and everything after it
$PY $T/run_all.py --only outside final3 spatial kamus details excel excel_publik
fi

echo "=== 4. KLH folder: base workbook in the owner's sheet order, forest-area cache (polygons unchanged)"
mkdir -p $K/_sumber
cp -p $K6/_kawasan_cache.gpkg $K/
cp -p $K6/_sumber/Rekap_337_KHG_edit_Dany_20261201.xlsx $K6/_sumber/Rekap_337_KHG_RE-PEAT_kawasan_hutan_v1_20261201.xlsx $K/_sumber/
$PY - <<'EOF'
from openpyxl import load_workbook
src = "_exports/recap337/Rekap_End_to_End_337_KHG_20261127.xlsx"
dst = "_exports/KLH_kawasan_hutan_337KHG_20261207/_sumber/Rekap_337_KHG_edit_Dany_20261207.xlsx"
wb = load_workbook(src)
order = ["Ringkasan", "Rincian 337 KHG", "Kendala dan tindak lanjut", "Per provinsi", "Kamus kolom", "Kamus data spasial"]
wb._sheets = [wb[n] for n in order] + [s for s in wb._sheets if s.title not in order]
wb.save(dst)
print(dst, wb.sheetnames)
EOF

echo "=== 5. packages, forest-area split, R3, figures, report, slides"
$PY $T/package.py
$PY $T/recap337_kawasan.py --skip-spatial --base-xlsx $K/_sumber/Rekap_337_KHG_edit_Dany_20261207.xlsx
$PY $T/recap337_r3.py
$PY $T/recap337_r3_biaya.py
$PY $T/report/figures.py
$PY $T/report/build_report.py --out $K
$PY $T/report/slides/figures_slides.py
$PY $T/report/figures.py --lang en
$PY $T/report/slides/figures_slides.py --lang en
$PY $T/report/diagrams/translate_en.py
$PY $T/report/slides/build_slides.py
$PY $T/report/slides/build_slides.py --lang en
cp -p $K/Laporan_Metodologi_337_KHG_RE-PEAT.docx _exports/bpgm_337/laporan/Laporan_Metodologi_337_KHG_RE-PEAT.docx
$PY $T/package.py
$PY $T/report/figures.py   # back to the Indonesian figures

if [ -z "$NOZIP" ]; then   # NOZIP=1: leave upload/ alone (e.g. while an upload reads it)
echo "=== 6. team zips of the rerun KHG (upload/), not uploaded"
$PY $T/upload_prepare.py
fi
echo V20261207_DONE
