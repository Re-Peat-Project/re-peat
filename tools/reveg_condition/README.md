# Revegetation need: burned area vs current condition (pilot, 2026-12-08)

Team proposal: "Terbakar berulang vs kondisi sekarang untuk hitung kebutuhan revegetasi (jenis tanaman / revegetasi terhadap jenis
kondisi bukaan)". The R2 budget plants all the area burned in 2015-2026 inside the revegetation sub-KHG; part of it has regrown or
been converted since. This pilot estimates what grows there now.

## Run

    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/pilot.py [--codes ...]      # sampling + Earth Engine + classes
    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/check_chips.py <code>       # Sentinel-2 chips per class, look at them
    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/summary.py                  # per-KHG table

Outputs: `_exports/reveg_condition_pilot/` (`<code>/points.gpkg`, `<code>/check_chips.png`, `condition_by_class.csv`,
`pilot_summary.csv`). Earth Engine values are cached per KHG (`ee_values.csv`); delete it to refetch. Rule changes only need a rerun
of pilot.py (seconds).

## Method

Random points in the burned area of the KHG (KLH burned-area map 2015-2026): 3,000 inside revegetation sub-KHG, 1,500 in the rest;
400 reference points in never-burned peat forest. Per point: times burned, last fire year, KLH land cover 2022 and peat damage 2024
(PPEG), licence; Dynamic World, Sentinel-2 (NDVI, NBR, NDMI) and Sentinel-1 (VH, VV) for the 2025 dry season. Classes are in the
pilot.py docstring. Areas = share of points x stratum area, with a 95% range.

## Pilot KHG and result (revegetation sub-KHG only)

KHG with the largest revegetation area in three provinces: 62.06-11-14.01 Katingan-Sebangau, 16.02.01 Sugihan-Lumpur,
14.03-07-12.01 Rokan-Siak Kecil. See `pilot_summary.csv`. Bare or open (A+B, full planting) is 11-22% of the burned area;
plantations and farms (E) 14-84%; regrowth or forest cover (C+D) most of the rest.

## Lessons from the visual checks

- Oil palm and acacia look like forest in every image product: plantations come from KLH land cover 2022 (and licences), not imagery.
- A fire in 2023 does not mean bare in 2025: the class follows the 2025 vegetation; `recent_fire` keeps the flag.
- Dynamic World "flooded vegetation" on cleared peat was bare land; only open water counts as F.
- Canopy-height maps (Meta, ETH, about 2020) did not separate the classes on peat; not used.
- Weakest split: young regrowth (C) vs recovered forest (D) at 10 m, and acacia replanted after 2022 inside licences (shows as C/D).
  Needs high-resolution checks or field photos, and thresholds and planting methods from peat practitioners.
- Sugihan-Lumpur: the burned area in its revegetation sub-KHG (28,480 ha) is larger than the budget's 20,325 ha; Katingan and
  Rokan agree within 6%. To check before a national run.

## Pixel version (pixel.py, 2025-2026 dry-day scenes)

Per 10 m pixel in Earth Engine, Sentinel-2 dry-day scenes of the 2025 and 2026 dry seasons (June-October). Dry day = 10-day rain
before the scene at most 20 mm or the KHG's median, whichever is higher (CHIRPS to 30 Sep 2026, ERA5-Land after). Riau's two dry
seasons were wet: the threshold there is 64 mm, so "dry" means the drier half. About 11-21 clear scenes per pixel (median).
Comparison with the point method: `pixel_vs_points.csv`, per-point classes `<code>/pixel_at_points.csv`, 2025 vs 2026 chips
`<code>/change_<point>_to_<pixel>.png` (check_change.py).

Findings from the chip checks:
- 2026 scenes in Sugihan are hazy (smoke of the 2026 fire season) and Dynamic World has no 2026 value at many pixels: the current
  state uses the 75th percentile of the 2026 dry-day scenes and Dynamic World falls back to the 2025-2026 mean.
- Full planting (A+B) vs not: the two methods agree on 84% of points in Katingan and Sugihan, 93% in Rokan.
- Young regrowth (C) vs recovered forest (D) is not reliable at 10 m with haze: report C+D together as "tree cover" until checked
  on high-resolution imagery or in the field.
- Sugihan: much of what KLH 2022 maps as Semak Belukar Rawa inside PBPH and oil-palm licences is plantation now (straight-edged
  compartments, new roads in 2026). Report the area inside licences apart; PPEG 2022 is out of date there.
- The pixel method sees 2026 fires that are not in the KLH burned-area layer (Sugihan, NBR 0.6 -> 0.25): useful for an update.

## Version 2: current land cover only (landcover.py, 2026-12-09)

User decision: skip the farmland class and measure every pixel the same way from current imagery. No KLH 2022 farm/plantation
override, no oil-palm map; regrowth and forest-like merged into "Tree cover". Four classes: bare or burned ground, open vegetation
(fern/grass/shrub), tree cover, water. Licence stays an attribute. Plantations now fall into tree cover or open vegetation by age.
Run as Earth Engine batch exports to assets `projects/ee-danylaksono/assets/reveg_pilot/lc_<code>` (`landcover.py export`, then
`collect`). Measured compute: Katingan 1,12, Sugihan 0,55, Rokan 2,33 EECU-hours (4,0 for the three).
Figure `<code>/lc_map.png`: panel 1 KLH burned area by times burned, panel 2 land cover now, panel 3 bar per burn group.

## Step 1: canopy cover per hectare and the GEDI check (canopy.py, gedi_*.py, 2026-12-09)

Method rule (sources.md): canopy < 25% full planting, 25-50% enrichment, > 50% natural succession. canopy.py takes the share of
"Tree cover" 10 m pixels in each 1-ha cell as canopy cover. Result (canopy_area_all.csv), natural succession = 74% Katingan,
67% Sugihan, 44% Rokan of the burned area.
GEDI check (gedi_diag.py -> gedi_diag.csv; L2B cover + L2A rh98, quality flags, sensitivity >= 0.95, shot after last fire):
- GEDI works here: never-burned forest (gedi_forest_ref.py) median cover 0,72-0,88, rh98 15-25 m.
- 2023-2025 shots in our "Tree cover" class: median cover 0,19, rh98 8,8 m; 575 of 1.009 cells we call > 50% have GEDI < 25%.
  Agreement on the three method classes only 34%. Our tree class is taller than open/bare (71% vs 42-49% with rh98 > 5 m) but is
  mostly young, open regrowth, not closed canopy.
- Google imagery (gedi_vs_google.png): of 5 cells we call > 50% where GEDI says < 25%, 2 are grass/fern with scattered trees,
  3 are patchy young trees (about 30-50% crowns). The truth sits between, nearer GEDI.
Conclusion: Dynamic World tree probability >= 0.3 overstates canopy cover. Do not use canopy_area_all.csv for costing; next step
is a canopy-cover model calibrated on GEDI cover (Sentinel-2/1 features -> GEDI cover), then the 25/50% rule.
ICESat-2 (icesat.py) needs SLIDERULE_GITHUB_TOKEN (SlideRule public cluster requires a GitHub login since v5.9); not run yet.
ICESat-2 run (icesat.py, atl08p PhoREAL 20 m segments, 2025-01 to 2026-12, SLIDERULE_GITHUB_TOKEN from `gh auth token`):
33.774 segments, 18.596 at night. Night medians of h_canopy by our class (bare / open / tree): Rokan 0,0/2,2/2,9 m;
Sugihan 1,6/2,1/5,8 m; Katingan 0,8/4,1/6,7 m. By canopy method: full 1,7 m, enrichment 3,5 m, natural succession 6,1 m.
Consistent with GEDI: our tree class is taller than open land but mostly young, low regrowth (median 3-7 m), not closed forest.
One granule failed on the server (ATL03_20260918140748_00873314_007_01, gt3l); the rest returned.

## Canopy-cover model trained on GEDI (canopy_model.py, validate_vhr.py, 2026-12-09)

Steps and settings are in the canopy_model.py docstring. Run: `train-data` -> `status` -> `fit` -> `predict` -> `collect`.
Assets: `projects/ee-danylaksono/assets/reveg_pilot/train_<code>` (table), `canopy_<code>` (bands px_method, method, times,
last, licence; method 1 full, 2 enrichment, 3 natural succession, 9 burned 2026).
- Training: 19.968 GEDI shots (2023 8.192, 2024 11.776; 2025 almost none: GEDI largely off). EECU: train 24,5 h, predict 15,4 h.
- Regression forest rejected: pulled open land to forest (agreement where GEDI < 60%: 0,47). Balanced RF classifier: spatial CV
  agreement 0,70, balanced accuracy 0,68 (recall <25% 0,74; 25-50% 0,57; >50% 0,72); 2023 -> 2024 temporal test 0,68.
- Only 386 training shots lie inside the revegetation burned area; there GEDI gives 61% / 16% / 23% (<25 / 25-50 / >50) and the
  model 59% / 33% / 8%: it under-calls > 50% on burned land (recall 18%).
- 2026 prediction (canopy_model_area.csv), 1-ha mode of pixel classes: full planting 87% Katingan, 85% Sugihan, 69% Rokan.
  The same model on 2023, 2024, 2025 imagery gives the same split (year_shift check), so this is the model, not 2026 haze.
  The 1-ha mode also pushes mixed cells to the majority class (full planting).
- Very-high-resolution check: Esri World Imagery dates (identify service) for the first 153 random cells: mostly 2015-2017,
  only 22 from 2023 on. Google publishes no dates and is likely similar, so earlier "Google imagery" checks may show pre-fire or
  2015-era cover. validate_vhr.py now keeps only cells imaged from 2023 on and after the cell's last fire. NICFI/Planet basemaps
  are not accessible from this EE project.

## Rethink, 2026-12-09: no GEDI, less Earth Engine

User decision: drop GEDI, reduce reliance on Earth Engine; Sentinel-based proxies are good enough if reproducible. Side question
(not the main focus): can we tell whether burned land became oil palm (sawit), acacia (pulpwood) or something else?
Cloud-native Sentinel-2 L2A checked with stac_probe.py (part of Sugihan-Lumpur, Jun-Oct 2026; 40 scenes each, newest 2026-10-28):
- Earth Search (AWS, Element84) `sentinel-2-c1-l2a`: no login; COG; 3x3 km window of one band read in 3,4 s.
- Microsoft Planetary Computer `sentinel-2-l2a`: no login (anonymous URL signing via planetary_computer); 3,2 s; also has
  Sentinel-1 RTC.
- Copernicus Data Space (ESA): STAC search works, asset reads need a free CDSE account (S3 keys): "AccessDenied".
Plantation reference maps:
- MapBiomas Indonesia Collection 4.1 (Feb 2026): annual 30 m land cover 1990-2024, classes oil palm 35, pulpwood 9, other natural
  vegetation 13, peat swamp forest 76; CC BY-SA. The documented GCS GeoTIFF links (collection_3) now return 403; available as an
  EE asset and via the platform.
- Descals et al. 2024 (ESSD 16:5111, doi:10.5194/essd-16-5111-2024; data doi:10.5281/zenodo.13379129): oil palm extent 2016-2021
  (10 m, Sentinel-1) and planting year (30 m); open on Zenodo; misses palms planted 2019-2021 (closed canopy needed).
- Gaveau et al. 2022 / Nusantara Atlas (TheTreeMap): annual industrial oil palm and pulpwood expansion to 2024 by visual
  interpretation; oil palm 2001-2019 on Zenodo (doi:10.5281/zenodo.6069212); pulpwood 2015-2024 via Trase.
The GEDI canopy model and the Esri-dated imagery sample were stopped here (vhr sample run killed before finishing).

## Earth Engine port without GEDI (ee_condition.py, 2026-12-09)

User decision: use GEE after all (laptop reads ~4-5 min per 10 km tile, 30+ h nationally on this connection). ee_condition.py
ports s2_condition.py: same Sentinel-2 features and class rules; Sentinel-1 from COPERNICUS/S1_GRD (sigma0) instead of
Planetary Computer RTC (gamma0); forest reference from the pilot forest_ref points. EECU: 0,51 / 0,28 / 0,83 h.
Result (ee_condition_area.csv), share of burned area in the revegetation sub-KHG:
| KHG | full planting | enrichment | natural succession |
| 62.06-11-14.01 Katingan-Sebangau | 25,3% | 67,4% | 7,2% |
| 16.02.01 Sugihan-Lumpur | 23,5% | 67,0% | 9,5% |
| 14.03-07-12.01 Rokan-Siak Kecil | 50,6% | 41,8% | 6,6% (1,0% not assessed) |
Cross-check on Rokan (cmp of 765 random burned pixels): Sentinel-2 features from Earth Search and from Earth Engine agree
(correlation 1,00, median differences <= 0,009). Sentinel-1 VH: RTC gamma0 is 1,7 dB above GRD sigma0 in burned pixels, the forest
reference differs by 1,4 dB, so the relative rule shifts by about 0,3 dB only.
Bug found: the laptop run had VH missing on 84% of burned pixels (failed Planetary Computer reads were filled with NaN), which
made the laptop result 91% full planting. Fixed: failed reads now raise and retry; pixels without VH are "not assessed";
`s2_condition.py s1-fix` re-reads Sentinel-1 for affected tiles.
After s1-fix (Rokan, 12 tiles re-read), open-data (laptop) vs Earth Engine, ha and share:
| | laptop s2_condition.py | Earth Engine ee_condition.py |
| full planting (bare + open) | 2.989 (51,2%) | 3.075 (50,6%) |
| enrichment (young/patchy trees) | 2.372 (40,6%) | 2.535 (41,8%) |
| natural succession (forest-like) | 427 (7,3%) | 403 (6,6%) |
| not assessed | 50 | 59 |
The two implementations agree within about 1 percentage point per method: the open-data route reproduces the Earth Engine result.

## MapBiomas check (mapbiomas_check.py, 2026-12-09)

MapBiomas Indonesia Collection 5.0 (1990-2025, 30 m, EE asset projects/mapbiomas-public/assets/indonesia/lulc/collection5/
mapbiomas_indonesia_collection5_coverage_v1) inside the burned area of the revegetation sub-KHG (mapbiomas_transition.csv,
mapbiomas_vs_condition.csv). Oil palm + pulpwood share 2014 -> 2025:
- Katingan-Sebangau: 0% -> 0% (mostly MapBiomas "wetland" and "other natural vegetation"; 13% other agriculture in 2025).
- Sugihan-Lumpur: 4% -> 25% (pulpwood 6.999 ha, oil palm 319 ha). Of the pulpwood, our classes: 4.506 young/patchy trees,
  1.314 forest-like, 1.179 bare/open (harvest or replanting). About half of our "forest-like" there (1.314 of 2.763 ha) is acacia.
- Rokan-Siak Kecil: 21% -> 52% (oil palm 2.058 ha, pulpwood 1.074 ha); other agriculture 36% more.
So burned land in Sugihan became acacia and in Rokan oil palm/acacia; our condition classes cannot tell plantations apart and
must be reported with a plantation mask (MapBiomas 2025 oil palm 35, pulpwood 80/9) besides the licence flag.
Cost per processed km2 (condition classes, ee_condition.py): 0,00018-0,00069 EECU-h. Full KHG instead of the burned bbox:
~1,2-5,7 EECU-h per pilot KHG; 337 KHG (175.647 km2) ~30-120 EECU-h, before recent-burn detection.

## Whole-KHG sample with new-burn detection (ee_fullkhg.py, newburn_map.py; 16.02.01, 2026-12-09)

Cost: 22,72 EECU-h for one KHG (6.347 km2), far above the 1-5 h estimated from the condition-only runs: the new-burn step reads
every Sentinel-2 scene 2024-2026 at 20 m with a percentile, connected-pixel count and a 1 km FIRMS buffer. Scaled by area, all
337 KHG would need ~630 EECU-h (most of a 1.000 h month). Must be cut before a national run.
Results (full_area.csv, full_newburn.csv, newburn_test.png):
- KLH 2025 burn polygons in this KHG: 4 ha; 2026: none. The detection finds, outside plantations, 31.871 ha of drops with a fire
  record (MCD64A1 or FIRMS within 1 km) and 26.907 ha without; inside MapBiomas pulpwood/oil palm 44.698 + 96.248 ha.
- Fire-confirmed drops form coherent scars on the north-west and south-west/south edges, peaking Jul-Aug 2025 and Sep-Oct 2026
  (fire seasons): very likely real 2025-2026 burns missing from the KLH layer.
- Plantation drops are rectangular acacia compartments: harvest and replanting, not fire. Report apart.
- Drops without a fire record also run at ~0,5-1,5 k ha every month incl. the wet season and speckle the south-east coast:
  flooding/tidal water and shadow. Needs a water filter and a time-matched fire confirmation.
- Pitfall: the exported asset has MEAN pyramids; reading class bands (mb, nb) at coarser scale blends codes. Read at 20 m or
  reduceResolution(mode/max) from level 0.

## Sample-KHG whole-KHG runs for the WB presentation (2026-12-09)

Selection (16 KHG + Sugihan-Lumpur done earlier): the pilots Katingan-Sebangau 62.06-11-14.01 and Rokan-Siak Kecil
14.03-07-12.01; the 12 team KHG in the 337 set (sites/selected_khg.csv; Buru Mappi-Buru Obaa is not in the 337 set):
14.10.01, 14.03.02, 14.10.03, 16.02-07.01, 15.05-07-10.01, 15-16.01, 61.02-08.01, 61.12-71.01, 62.11-14.02, 62.03-04.01,
63.07-08-11.01 (+16.02.01); and top-ranked KHG of the national prioritisation (profile.csv peringkat) with a large revegetation
sub-KHG: 16.02.04 (#4), 63.04-05-06-08.01 (#6), 61.01.11 (#2).
- ee_fullkhg.py reference(): forest reference from the KHG's own never-burned KLH-2022 swamp forest (pilot.forest_ref_points),
  borrowed from the nearest pilot when < 30 valid points; logged in fullkhg_refs.json (all own forest so far).
- collect now splits burn source: KLH / new 2025-2026 with fire record not in KLH / not burned (full_area.csv burn_src).
- New burns inside MapBiomas plantations are left out of "new burns" (harvest and replanting).
- fullkhg_maps.py khg: one map per KHG with every layer (colour condition/plantation on burned land, hatching KLH count, red
  outline new burns, navy revegetation sub-KHG, magenta licences) + burn-group bars; download tiled 0,25 deg (one request runs
  out of EE user memory) with reduceResolution(mode) from level 0 (the asset pyramids are MEAN).
- fullkhg_maps.py overview: Indonesia map with leader lines to an aligned stacked bar per KHG (fullkhg_overview.png/.csv).
- Earth Engine ran 2 tasks at a time; Sugihan-Lumpur took 17 min.
Run order: ee_fullkhg.py export --codes ... ; status ; collect ; fullkhg_maps.py khg ; fullkhg_maps.py overview.
Result (00:17, 2026-12-10): all 17 KHG SUCCEEDED, 241,8 EECU-h for 46.237 km2 (5,2 h per 1.000 km2; 61.01.11 0,29 h,
14.03-07-12.01 49,2 h). Scaled to the 337 KHG (175.647 km2): ~920 EECU-h, about one month of the Contributor quota.
Forest reference borrowed for 63.07-08-11.01, 63.04-05-06-08.01 (from 62.06-11-14.01) and 16.02.04 (from 16.02.01); 61.01.11 has
a weak own reference (ndmi10 0,105). Overview rows grouped by island then north-south (fewer crossing leader lines).
Totals (17 KHG, burned land 2015-2026, ha): full planting 247.988, enrichment 438.714, natural 96.705, plantation 209.173;
2025-26 burns outside any KLH polygon 108.619, re-burns not recorded 222.360 (both still loose, see caveat: many already read
as tree cover; needs a time-matched hotspot rule and a water filter).

## WB presentation slides (2026-12-10)

wb_deck_slides.py appended 5 slides (23-27, "REVEGETATION: PROPOSED IMPROVEMENT") to Drive file
Presentation_337_KHG_RE-PEAT_EN.pptx (id 1oUzjZ2kdLNX657HE5MRLE65VoeOGTesx), copying the style shapes of slide 22: method, overview
of the six largest sample KHG (FMT_EN=1 NO_TITLE=1 fullkhg_maps.py overview --codes 16.02.01 62.11-14.02 62.06-11-14.01
16.02-07.01 62.03-04.01 14.03-07-12.01 -> fullkhg_overview_slide.png, rows ordered by brute force for zero leader-line
crossings), Katingan and Sugihan maps (fullkhg_maps.py slide -> <code>/fullkhg_slide.png), cost and checks. Uploaded as a new
Drive revision; the previous revision 0B4N56RmkmSNQRFdiQVF5YnJGSWZ0SVZCeTdjSTNadjhvM29VPQ is pinned (keepForever) for revert.
