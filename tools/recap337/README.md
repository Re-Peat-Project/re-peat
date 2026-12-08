# recap337: the 337-KHG recap, partner deliverables and methodology report

Everything that turns the per-KHG chain outputs (`_khg/<code>_<name>/` and the team's result zips on Drive) into the
national recap, the partner files and the report. All numbers in the deliverables come from these scripts; rerun them
after any KHG result changes.

Paths: the workspace root is three levels above this folder (`_paths.py`); set `REPEAT_WORKSPACE` to use another copy.
Working data (inputs, intermediate tables, the downloaded zips) live in `_data/run337_drive/`; deliverables in `_exports/`.
Run with the workspace venv: `.venv/Scripts/python.exe re-peat/tools/recap337/run_all.py`.

## Order

`run_all.py --list` prints the steps; `--from <step>` reruns from a step, `--only <step> ...` runs single steps.

| Step | Script | What it does | Writes (in `_data/run337_drive/` unless noted) |
|---|---|---|---|
| (network) | `drive_list.py`, `drive_download.py` | list and download the team's result zips (Drive folder "Finished Run") | `inventory.csv`, `zips/` |
| collect | `recap337_collect.py` | read every KHG result (zip or local folder): stages done, canal km, blocks, budget | `recap337_end_to_end_raw.csv`, `recap337_all_sources.csv` |
| (one KHG) | `recap337_refresh.py <code> ...` | re-read only the given KHG after a new result | same files |
| (prices) | `reprice_old_runs.py` | rerun the budget stage of old-price runs at the current prices | `reprice/` |
| classify | `recap337_classify.py` | flags and canal totals | `recap337.pkl` |
| final | `recap337_final.py` | result category, national prioritisation type and intervention, BPGMN 82, budget per component | `recap337_final.pkl/.csv` |
| sekat_fix | `sekat_estimate_fix.py` | estimated (IPG) blocks with the 1 km canal slope instead of the pixel slope | `sekat_estimate_fix.csv`, `sekat_estimate_items.csv` |
| sekat_place | `sekat_estimate_place.py` | estimated blocks placed per canal on the 0.4 m contour cascade, recounted and repriced | `sekat_estimate_place.csv`, `sekat_estimate_place_items.csv`, `sekat_perkiraan_points.gpkg` |
| final2 | `recap337_final.py` | the recap again, now with the placed estimated blocks | `recap337_final.pkl/.csv` |
| locations | `sekat_locations.py` | computed + estimated block points, counts checked against the budget | `_exports/recap337/sekat_lokasi/Sekat_337_KHG.gpkg/.csv` |
| outside | `sekat_outside_khg.py` | computed blocks farther than 1 m outside their own KHG are set apart (layer `sekat_di_luar_khg`) | `sekat_outside_khg.csv`, rewrites `Sekat_337_KHG.gpkg/.csv` |
| final3 | `recap337_final.py` | the recap again without those blocks: count and cost at the KHG's own unit price per block type (low/mid/high); a KHG left with nothing to build becomes category 2 | `recap337_final.pkl/.csv` |
| spatial | `bpgm_spatial.py` | national GeoPackage: KHG, sub-KHG, canals, both block kinds, existing blocks, raised reaches, pumps | `_exports/bpgm_337/RE-PEAT_337KHG_spasial.gpkg` |
| kamus | `bpgm_kamus_style.py` | data dictionary and default QGIS styles inside the GeoPackage | `_exports/bpgm_337/kamus_data.csv` |
| details | `recap337_details.py` | per-KHG water balance (ET source, balance, dry months, 2026 deficit), budget quantities, sub-KHG and block counts | `recap337_details.csv` |
| excel | `recap337_excel.py` | internal workbook (with the team's working fields) | `_exports/recap337/Rekap_End_to_End_337_KHG_20261127.xlsx` |
| excel_publik | `recap337_excel.py --publik` | partner workbook (no internal fields) | `_exports/bpgm_337/Rekap_337_KHG_RE-PEAT.xlsx` |
| report | `report/build_report.py` | methodology report (Bahasa Indonesia, docx) with its figures | `_exports/bpgm_337/laporan/` |
| package | `package.py` | delivery folder | `_exports/BPGMN_337KHG_RE-PEAT_<date>/` |
| (network) | `upload_prepare.py`, `upload_run.py` | zip local results and upload them to the team Drive (replacing in place, old version kept) | `upload/`, `upload_plan.csv`, `upload_done.csv` |

## Hand-kept inputs (in `_data/run337_drive/`)

- `source_overrides.csv`: the owner's choice of run for a KHG when several exist (with the reason and date).
- `reprice_list.csv`: old-price runs to reprice.
- `_data/recap337_20261127.xlsx`: the team's recap sheet (KHG list, executor, status, notes).
- `re-peat/reports/national_profile/final/final_khg.csv`: national prioritisation v2 (type A-E, intervention, scores).
- `re-peat/docs/reference/bpgmn_82_khg_matched_20261127.csv`: BPGMN's 82 KHG matched to KHG codes.

## Method notes

- Estimated blocks: see the docstrings of `sekat_estimate_fix.py` (why the pixel slope overestimates on flat peat) and
  `sekat_estimate_place.py` (the cascade rule and its limits). The same 1 km slope is the default in
  `repeat-prioritisation` (`ipg_slope_method: along_1km`), so new chain runs agree with the recap.
- Computed blocks are the chain's own (`05_pump/<dem>/<name>.gpkg`, layer `sekat_optimised`, or `sekat_proposed` when the
  optimisation step was off; both hold the same blocks when `optimise.n_blocks` is not set).
- Memory: the laptop crashes with more than 2 workers on the large KHG; keep `--workers 2`.

## Versions of the partner deliverables

`_paths.py` holds `VERSION`; package, forest-area split, R3, report and slides write to `_exports/BPGMN_337KHG_RE-PEAT_<VERSION>/` and
`_exports/KLH_kawasan_hutan_337KHG_<VERSION>/`. Delivered folders are never overwritten: start a new version for any change.

| Version | What changed |
|---|---|
| 20261129 | BPGMN package |
| 20261201 | KLH forest-area package (kawasan hutan, R3, report, slides); base workbook = internal recap with the owner's sheet order |
| 20261206 | 166 sekat terhitung outside their own KHG removed (65 outside every KHG, 101 in a neighbouring KHG that has its own design): category 1 from 279 KHG, 8,834 sekat terhitung, Rp 14,219.6 bn to 278 KHG, 8,668, Rp 14,203.8 bn; 14.04.08 Indragiri–Enok becomes category 2. Steps: `run_all.py --only outside final3 spatial kamus details`, `bpgm_spatial.py --khg-only`, `run_all.py --only kamus excel excel_publik`, then `_version_20261206_part2.sh` |

Working copies from before 20261206 are in `_data/run337_drive/_before_outside_20261206/`.

Upload of 20261206 (pending, owner's choice 6 Dec 2026): as new folders in the team Drive next to "Finished Run", with
`drive_upload_folder.py <folder> <parent id> --exclude _kawasan_cache.gpkg _sumber` (Drive API, Earth Engine login; refuses existing
names, checks md5). The shared delivery folder `RE-PEAT_337KHG` (short link: `shared_short_link` in drive_ids.local.json) belongs to the owner's personal account and is
read-only for the UGM and rclone logins; the owner moves the folders there. rclone's shared app is often over quota: use the API script.

## Rerunning repeat-pump for the sekat outside their KHG (version 20261207)

`rerun_outside_khg.py` reruns repeat-pump from stage 7 with `sekat.outside_khg: separate` for the 58 KHG in
`sekat_outside_khg_per_khg.csv`, in copies under `_data/run337_drive/rerun_outside/` (canonical zips and `reprice/` untouched);
the 3 local canonical KHG (91.16.10, 91.04.04, 91.01.13) are rerun in place with `khg_pipeline.py run --steps pump --force`
(backups of their 05_pump in the Hermes scratch folder). Results: `rerun_outside/rerun_outside.json`.
- A rerun does not equal the simple removal of the 20261206 recap: once the outside proposals are set apart before ranking, the
  90% cut keeps other proposals inside the KHG (61.11.03: 9 sekat after the rerun, 6 after removal; 91.16.10 matched exactly).
- Pitfall: `reprice/<folder>/05_pump/<dem>/run_config_reprice.yaml` holds absolute paths to `reprice/`, including output_gpkg.
  Running it from a copy writes into `reprice/` unless the paths are rewritten (the script now does, and refuses any output_gpkg
  outside rerun_outside/). This happened once on 7 Dec (16.02.01) and was restored from the untouched copy (md5 checked).

### Version 20261207 (owner agreed 8 Dec 2026)
Run `bash re-peat/tools/recap337/_version_20261207.sh` from the workspace root. It:
1. collects the sources again: `rerun_outside/<folder>` is a source type `rerun`, preferred over `reprice/` and the team zips
   (`recap337_collect.py`); the 3 local KHG were rerun in place;
2. places the estimated blocks again for the 61 KHG only (`sekat_estimate_place.py --only`) and merges them with
   `merge_place_only.py` (backups `*_before_20261207`): the per-KHG budget in `sekat_estimate_place.csv` is built from each
   run's budget.csv, so it must follow the rerun. Every other budget item was checked identical (`rerun_outside/compare_other_items.csv`);
3. `sekat_outside_khg.py` now has two kinds of rows (`tindakan`): set apart by the run itself (layer `sekat_outside_khg` of the
   run; not subtracted, the run's outline decides) and removed from the recap (older runs, > 1 m from khg_priority_v2;
   subtracted in recap337_final.py). Layer `sekat_di_luar_khg` holds both;
4. builds the packages, KLH folder (cache and `_sumber` from 20261206), report and slides; `upload_prepare.py` zips the rerun
   KHG (yaml/json get the container paths `/khg/<folder>` back) into `upload/`, as new versions of the same Drive files.
Backups of the 20261206 state: `_data/run337_drive/_before_rerun_20261207/` (pkl, csv, sekat_lokasi, the 28 Nov zips of the
3 local KHG, which are also their pre-rerun state).
- repeat-pump fix found by the check: stage 11 skipped (no proposals left) used to leave the previous run's `sekat_optimised`
  layer; it now empties it (`core/optimise.py`). 14.04.08, 16.07.04, 16.02.03 were rerun from stage 11.
- Second repeat-pump fix: with no block left at all (kept and low-benefit both empty) the stage-12 budget summary failed
  ("No objects to concatenate"), was skipped with a warning, and run_report.json kept the previous run's budget (budget.csv was
  right). `core/budget.py` now handles the empty case and `core/interventions.py` clears the old budget on failure. The 3 KHG
  were rerun from stage 12; run_report.json and budget.csv now agree in all 59 rerun folders. The recap reads run_report.json,
  so this had added 5 sekat (8,699 instead of 8,694) in the first 20261207 build.
- Pitfall: never keep backups only in the Hermes scratch folder: entries idle for 24 h are deleted (the 05_pump backups of the
  3 local KHG were lost that way; their 28 Nov zips served instead).


### Upload of 20261207 (done 8 Dec 2026)
- 58 team zips replaced in place: `upload_run.py --round 20261207 --only <codes>` (own done list `upload_done_20261207.csv`;
  files we created or replaced on 28 Nov are checked against that upload's size). Every previous version is "keep forever".
  The 3 local KHG were new files on 28 Nov; `upload_prepare.py` now reads their IDs from `upload_done.csv` (new_version).
- Packages: Finished Run > `_Paket_Rekap_337KHG_20261207` (BPGMN `paket_20261207_bpgmn`, KLH
  `paket_20261207_klh`), without `_sumber` and the cache. Later local changes: `drive_sync_folder.py <local>
  <folder id> [--exclude ...] [--dry-run]` updates changed files in place and creates missing ones (md5 checked).
- Checks: `check_version.py` (old totals, flagged words, layer counts, forest-area split).

## Report aligned with the KHG-profile atlas (2026-12-08, local only)

- `report/build_report.py` now covers all three Rs: data table lists the atlas layers (PPEG land cover 2022 and SKEG 2024, licences 2025,
  village boundaries 2023, target and DMPG/DPG villages, WorldPop 2020, Rupabumi roads and rivers, Google imagery); new section 3.10
  (R3 method and unit costs with sources) and 4.5 (R3 results from `R3_desa_intervensi_337KHG.xlsx` via `r3_numbers()`); revegetation
  area stated as all area burned 2015-2026 in revegetation sub-KHG (as in repeat-pump `budget.py`); annex listed under "Berkas hasil".
- New references in `pustaka.csv`: Agustina dkk. 2026 (Crossref), WorldPop 2020 (DataCite), Permen LHK 4/2024, Jambi Ekspres 2020,
  ANTARA Sumsel 2018, Sigapnews 2017.
- `--out DIR` writes a new version outside the delivered folders:
  `.venv/Scripts/python.exe -W ignore re-peat/tools/recap337/report/build_report.py --no-figures --out D:/Github/_repeat-project/_exports/laporan_337KHG_20261208`
  (English edition: add `--lang en`). Backup before the change: `report/edits_dany/_before_3r_20261208/`.
- Atlas (`atlas/build_pdf.py`): new "Data sources and references" page after "How to read"; index note moved under the title;
  revegetation wording fixed ("burned 2015-2026", not "not regrown"); category-2 KHG show "no blocks needed" in the index.
- English edition (`--lang en`): run `report/figures.py --lang en`, `report/slides/figures_slides.py --lang en` and
  `report/diagrams/translate_en.py` first, then `build_report.py --no-figures --lang en --out <dir>`. Output
  `Methodology_Report_337_KHG_RE-PEAT_EN.docx` (25 pages). Indonesian output unchanged by the switch (checked line by line).
  Backup before: `report/edits_dany/_before_en_20261208/`.
- Uploaded 2026-12-08 to the team folder "Rewetting Peat 2026/laporan" (new subfolder, nothing else touched, md5 checked):
  `RE-PEAT_337KHG_laporan_dan_profil_KHG_20261208` (id `team_laporan_20261208`): ID and EN reports, `Atlas_KHG_profiles_EN/`
  (3 volumes). The shared `RE-PEAT_337KHG/3_Laporan` still holds the 7 Dec report.
- Shared folder `RE-PEAT_337KHG/3_Laporan` report replaced in place with the 8 Dec version (`shared_replace_20261208.py`,
  previous revision kept forever, md5 checked); one "8 Desember 2026" line added to KETERANGAN.txt (local copy
  `_exports/shared_RE-PEAT_337KHG_20261208/`). The English report and the atlas are only in the team folder.
- Shared folder additions (`shared_add_20261208.py`): `3_Laporan/Methodology_Report_337_KHG_RE-PEAT_EN.docx` and new folder
  `4_Profil_KHG` (id `shared_profil_khg`) with the 3 atlas volumes; KETERANGAN.txt updated (previous revision kept
  forever). md5 checked, problems 0.

## Drive IDs

Drive file and folder IDs are not in the repository (the shared folder is editable by anyone with its link). They are in `drive_ids.local.json` (gitignored); `drive_ids.example.json` lists the keys and `drive_ids.py` reads them. The README names IDs by their key, e.g. `shared_root`.
- 2026-12-08: Drive IDs moved out of the tracked files into `drive_ids.local.json` (gitignored), read through `drive_ids.py`;
  the unpushed recap337 commit was amended so no ID is in the history.
