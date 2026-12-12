# Water by land holder per sub-KHG (pilot)

Request: Prof. Trias, 2026-12-10, "neraca air per sub-KHG vs ownership (forest, DMPG, etc.), so we know who has more water and who has less". Pilot on three team KHG: 16.02.01 Sugihan-Lumpur, 14.10.01 Pulau Padang, 15.05-07-10.01 Mendahara-Batanghari.

## Run

```
.venv/Scripts/python.exe -W ignore re-peat/tools/water_tenure/water_tenure.py climate   # optional, Earth Engine < 1 min
.venv/Scripts/python.exe -W ignore re-peat/tools/water_tenure/water_tenure.py build
.venv/Scripts/python.exe -W ignore re-peat/tools/water_tenure/water_tenure.py figs
```
Environment (set by the script if absent): REPEAT_DATA, REPEAT_WORK, REPEAT_HUB, SITMAT_PROCESSED; only repeat_prioritisation's config loader needs them (no SiTMAT data is read).
Outputs in `_exports/water_tenure_pilot/`: water_tenure_unit.csv (sub-KHG x holder), water_tenure_khg.csv (KHG x holder), `<code>/subkhg_water.csv`, `<code>/water_tenure_grid.parquet`, `<code>/water_tenure_map.png`, water_tenure_summary.png.

## Method (version 2, 2026-12-10)

Version 1 used the groundwater model (licence land held at 40 cm) and SiTMAT stations. Dropped on the user's correction: D27 (SiTMAT is not a reference) and D28 (managed land is no longer held; the supply is no longer a model output). Version 2 uses only what the sub-KHG prioritisation delivered:
- Units, priority class (kelas), rank, urgency: 337-KHG delivery, layer `sub_khg`.
- Water: the adopted neraca air, the climatic balance per sub-KHG of the delivered run (`_data/run337_drive/reprice/<khg>/03_neraca/deltadtm/runs/balance/neraca_balance_unit.csv`): u_wb_mean = P(1-I)(1-C) - ET in mm/month 2018-2025, deficit months per year, P - ET, balance_stable_ok. Plus u_ndmi (Sentinel-2 dry-season moisture inside skor_urgensi) from the delivered unit_prioritas.csv. The delivered urgency does not use u_tma (SiTMAT coverage under the 50% threshold in all three KHG).
- Land holder: 100 m grid (200 m for Sugihan-Lumpur), `repeat_prioritisation.national.tenure.classify`: licence (oil palm, PBPH, PPHTR, mining) > forest area without licence > other land (APL, water); DMPG village land as a flag on top.
- Each holder's land takes the balance and the class of its sub-KHG; area-weighted per holder.
- Optional extra columns: P - ET by holder inside each unit at 500 m (CHIRPS, MOD16A2GF, June-September 2018-2025), the land-cover part of the difference.

## Results (2026-12-10)

| KHG | holder | km2 | balance (mm/month) | deficit months/yr | in high-priority sub-KHG | dry-season P-ET by pixel (mm) |
|---|---|---|---|---|---|---|
| Sugihan-Lumpur | licence | 4.888 | 68 | 2,4 | 41% | 144 |
| | forest area | 745 | 70 | 2,4 | 11% | 185 |
| | other land | 712 | 76 | 2,3 | 35% | 192 |
| | DMPG village land | 3.038 | 67 | 2,5 | 54% | 137 |
| Pulau Padang (balance not stable) | licence | 562 | 40 | 3,1 | 33% | 239 |
| | forest area | 262 | 39 | 3,1 | 39% | 227 |
| | other land | 290 | 38 | 3,1 | 37% | 217 |
| | DMPG village land | 833 | 40 | 3,1 | 43% | 229 |
| Mendahara-Batanghari | licence | 446 | 90 | 1,6 | 50% | 172 |
| | forest area | 421 | 90 | 1,6 | 41% | 204 |
| | other land | 1.145 | 90 | 1,6 | 26% | 207 |
| | DMPG village land | 1.174 | 91 | 1,6 | 42% | 226 |

Reading: at sub-KHG level the balance barely separates holders (rain is regional and most sub-KHG mix holders); the clear differences are in which holders sit in high-priority sub-KHG. Pulau Padang's balance has balance_stable_ok = 0 (the order of units changes with the ET source and year), which is why the delivered run left it out of the ranking. A within-unit split by land cover (pixel P - ET) shows licence land drier in Sugihan-Lumpur and Mendahara-Batanghari (30-50 mm less in the dry season); it rests on 500 m MOD16 ET and is an extra column only.

## Glyph maps in JavaScript (version 3, 2026-12-10)

Requested by the user: sequential blues for the balance (light = less water), land-holder shares as glyphs on top, made with his libraries screengrid (gridded glyphmaps) and glyphlens (necklace placement), rendered as static images.

1. Data: `water_tenure.py web` writes `_exports/water_tenure_pilot/web/<code>/`: `subkhg.geojson` (sub-KHG with u_wb_mean, wb_class 0-4 = per-KHG quintile classes, shares lic / forest / apl of the unit, dmpg share, label point from polylabel), `subkhg_shares.csv` (same table without geometry), `points.json` (holder grid `[lon, lat, holder 0 licence / 1 forest / 2 other land, dmpg 0/1]`), `khg.geojson`, `meta.json` (class breaks, totals).
2. Page: `web/map.html?khg=<code>&kind=grid|unit|necklace` with `web/map.js`. Libraries are vendored in `web/lib/` (screengrid 3.1.1 dist, glyphlens 0.1.1 dist, MapLibre 4.7.1; commits in `web/lib/VERSIONS.txt`).
   - Base: sub-KHG filled with 5 ColorBrewer Blues classes, white unit lines, grey KHG outline. No tiles.
   - Glyph: Nightingale rose, four petals at fixed places (NE licence, SE forest area without licence, SW other land, NW DMPG village land). Petal area = share (radius R x sqrt(share)); dashed ring = 25%, outer ring = 100%. DMPG overlaps the other three, so its petal is open (outline + light fill); a rose allows this because petals need not add to a whole.
   - `grid`: screengrid `ScreenGridLayerGL` on the holder points, 46-px cells, custom `onDrawCell`; glyphs faded where a cell holds < 35% of the points of a full cell (edge cells). Cells are screen bins of this view (Slingsby's gridded glyphmap; not places).
   - `unit`: screengrid feature-anchors, one rose (R 23 px) per sub-KHG on its label point, unit number beside it.
   - `necklace`: glyphlens `placeNecklace` / `fitNecklaceScale`: a ring around the KHG; each sub-KHG's preferred position is the bearing of its label point from the KHG centre, its interval the angular span of the unit; roses (R 24 px) joined to the label point by a leader. The map is zoomed so the ring fits the frame. A reference table to the right lists every sub-KHG in ring order (clockwise from north): number, area, balance (with its class colour), deficit months, licence / forest / APL / DMPG %, priority class; the page widens to 2330 px for it (render at 2330 x 1100). Mean shift from the true bearing 1,8° (Sugihan), 4,6° (Mendahara), 2,9° (Padang).
3. Render: serve the repository root (`.venv/Scripts/python.exe -m http.server 8765 --bind 127.0.0.1` from `D:/Github/_repeat-project`), open the page in Chrome at 1800 x 1100 px (device scale 1,5), wait for `window.__done`, take a screenshot (CDP `Page.captureScreenshot`). Outputs: `_exports/water_tenure_pilot/<code>/map_grid.png`, `map_unit.png`, `map_necklace.png`.

## Slides for the World Bank deck (2026-12-10)

Slides 28-30 of `Presentation_337_KHG_RE-PEAT_EN.pptx` (Drive id 1oUzjZ2kdLNX657HE5MRLE65VoeOGTesx), section label "WATERSHARING ANALYSIS IMPROVEMENTS": Sugihan-Lumpur gridded glyph map, glyph per sub-KHG, necklace map with a native reference table (ring order, balance cell in its class blue).
- Figures: `map.html?khg=16.02.01&kind=grid|unit|necklace&slide=1` renders a slide frame where 1 CSS px = 0,01 inch on the slide (1090 x 550 for grid/unit, 890 x 550 for the necklace, no title or source: the slide carries them), screenshot at device scale 4 -> `_exports/water_tenure_pilot/16.02.01/slide_<kind>.png` and `slide_necklace_order.json` (ring order for the table).
- Google Slides downsamples any picture over ~1600 px on a side, so `wb_deck_slides.py` cuts each figure into a group of 6 tiles (each <= 1600 px, 4 px overlap) placed edge to edge; full resolution survives, no visible seams in a 4000-px render.
- Upload: new revision of the same Drive file after pinning the previous head (0B4N56RmkmSNQV1ZMSi8wRlJMeW41QUk2UlhIMmtxeVhVcHc0PQ, keepForever); new head 0B4N56RmkmSNQMWJTSmVSNmk4SlNLRHB3VXp3dU1rZ2ZyN3QwPQ; re-download shows 30 slides.

## Texture map in blues and the water-sharing flow map (2026-12-10)

- `water_tenure.py figs`: the texture map (`<code>/water_tenure_map.png`) now uses 5 ColorBrewer Blues classes (quintiles of the KHG's sub-KHG, same breaks as the glyph maps, light = less water) instead of the brown-teal ramp. Holder hatching is dark over the three light classes and white over the two dark ones, so it stays visible; priority labels in English.
- `water_tenure.py flow` (`flow_map.py`, needs the `web` step first): for each pair of sub-KHG sharing at least 500 m of border, an arrow from the wetter to the drier unit when the gap is at least 5 mm/month (about the median gap). Arrow width = gap (tail 1-8 pt, linear; the legend arrows use the same style function); colour = priority class of the receiving unit. Outputs `<code>/water_sharing_flow.png` and `<code>/water_sharing_pairs.csv` (all neighbouring pairs with gap, border length, receiving unit's priority, licence and DMPG share). Sugihan-Lumpur 30 arrows of 59 pairs (largest gap 17,5 mm/month, unit 2 -> 4), Mendahara-Batanghari 21 of 59, Pulau Padang 11 of 64.
- Caveat on the map: the arrows show where a surplus sits next to a shortfall in the climatic balance, not a water route; canals, gates and the peat surface slope are not considered.
- Slides 31-32 of the WB deck (same section, Sugihan-Lumpur): texture map and flow map. Slide figures come from `water_tenure_figs.khg_fig(code, slide=True)` and `flow_map.flow(code, slide=True)` (12,4 x 5,5 in at 300 dpi, no title or source, `<code>/slide_texture.png`, `slide_flow.png`), tiled by `wb_deck_slides2.py` as before. Previous head pinned (0B4N56RmkmSNQMWJTSmVSNmk4SlNLRHB3VXp3dU1rZ2ZyN3QwPQ); new head 0B4N56RmkmSNQVTBJQUtNSjBKNHZHcmMraDFIOWozYVhIeStZPQ; re-download shows 32 slides.

## Who could share water with whom (2026-12-10)

`water_tenure.py whom` (`who_whom.py`; after `build`, `web`, `flow`). Actor per grid point: licence company (PERUSAHAAN in the 2025 licence layer; smallest licence where they overlap) > DMPG village (DESA) on unlicensed land > state forest area without licence > other land (APL). For each neighbouring pair of sub-KHG with a gap >= 5 mm/month, the land within 1 km of the shared border on each side; link weight = gap x border length, split over giver and receiver actors by their share of that border land. Links from a company to itself (same licence on both sides) are reported but left out of the Sankey.
Figure `<code>/who_whom.png`: map with two-colour arrows (tail = main holder on the wetter side, head = on the drier side, width = gap x border length) and a Sankey of the between-holder links (actors under 2,5% grouped as Others). Tables: `who_whom_links.csv` (all actor links, weight, share, self flag), `who_whom_pairs.csv` (per pair, main giver and receiver at the border).
First results (share of the total potential): same company on both sides 66% Sugihan-Lumpur, 52% Mendahara-Batanghari, 59% Pulau Padang. Between holders: Sugihan mostly concession to concession (PT Bumi Andalas Permai, PT SBA Wood Industries, PT Bumi Mekar Hijau) and between concessions and unlicensed forest/APL; Mendahara village to village 19% and PT Wirakarya Sakti to villages 11%; Pulau Padang villages to PT Riau Andalan Pulp & Paper 16% and back 7%.
- Slide 33 of the WB deck: Mendahara-Batanghari who-whom figure (`who_whom.figure(code, ..., slide=True)` -> `15.05-07-10.01/slide_whom.png`, arrow note inside the figure, long names cut at 26 characters), tiled by `wb_deck_slides3.py`. Previous head 0B4N56RmkmSNQVTBJQUtNSjBKNHZHcmMraDFIOWozYVhIeStZPQ pinned; new head 0B4N56RmkmSNQNTFxcjY0dXNJZytaWGkzcTNUVzRtZk1UcFZVPQ; 33 slides. The first upload hit the Drive rate limit of rclone's shared app (403 rateLimitExceeded); a retry after 90 s worked.

## Village social profile: poverty x priority (2026-12-10)

`water_tenure.py social` (`village_social.py`; after `build`). Data and years: `_data/social/README.md` (IDM 2024, Indeks Desa, BPS P0 March 2026, Meta RWI 2021, WorldPop 2025).
Villages: KLH 2023 boundaries with >= 1 km2 inside the KHG. On the village part inside the KHG: people 2025 (WorldPop 1 km density spread over the 200 m holder grid), licence / forest area / APL shares, social-forestry permits (HTR, hutan desa, IPHPS; the hutan adat file is empty), land burned 2015-2026, land in high-priority sub-KHG, water balance and deficit months, DMPG land. For the whole village: Meta RWI (mean of tiles in the village, else nearest), IDM 2024 by name match (kab+kec+desa, then kab+desa if unique), BPS P0 2026 of the district, peat-restoration target flag.
Classes: wealth = national terciles of the RWI tiles; priority = share of the village's KHG land in high-priority sub-KHG (<1/3, 1/3-2/3, >2/3). Figure `<code>/village_poverty_priority.png`: 3 x 3 bivariate map (villages clipped to the KHG), scatter (dot = people), table of villages with > 2/3 high-priority land, poorest first. Tables `<code>/village_profile.csv`, `village_profile_all.csv`.
First results: Sugihan-Lumpur 35 villages / 83.862 people, 34% of people in the poorest third, 6 villages (6.031 people) poorest + high priority; Mendahara-Batanghari 73 villages / 87.937 people, 20% poorest third, high-priority villages are mostly middle wealth (Dendang); Pulau Padang 20 villages / 21.053 people, RWI puts 62% in the richest third although Kepulauan Meranti has the highest district poverty rate of the pilots (BPS 21,6%), so RWI is doubtful there. IDM matched 100% / 81% / 95%; IDM and RWI agree only weakly (Spearman 0,3).

## Habitat indicator per sub-KHG (2026-12-11)

`water_tenure.py habitat` (`habitat.py`; after `build` and `web`). Data: `_data/biodiversity/README.md`. On the holder grid points (area from `cell_km2`; 200 m in Sugihan, 100 m in the other two): JRC TMF v1 2024 (Dec2014, Dec2024) undisturbed / degraded / regrowth, natural forest = undisturbed + degraded, forest lost 2014-2024 = forest or regrowth in 2014 and deforested in 2024; Key Biodiversity Areas (WDKBA Sept 2026); KLHK 2023 conservation areas and protection forest (HL); holder. Habitat value = natural forest share 2024, 5 Greens classes with fixed breaks 0/5/15/30/50/100 % (comparable between KHG). Figure `<code>/habitat_priority.png` (map with KBA hatching and priority borders, scatter forest 2024 vs lost, table of the sub-KHG with the most forest); tables `<code>/habitat_subkhg.csv`, `habitat_khg.csv`. IUCN ranges are to be added when the download is approved.
First results: natural forest 2014 -> 2024: Sugihan 24 -> 20 % (1.267 km2 left, 60 % inside licences), Mendahara 30 -> 23 % (459 km2, 8 % in licences, 57 % in unlicensed forest area), Pulau Padang 70 -> 66 % (740 km2, 46 % in licences). Share of the remaining forest in high-priority sub-KHG: 23 / 33 / 27 %. KBA cover 2,6 / 1,3 / 0 %, almost all outside high-priority units.
- **Correction (2026-12-11): forest source changed from JRC TMF to MapBiomas Indonesia Collection 5.** The user noticed TMF disagreed with the land cover used in the revegetation work. Check (`_exports/water_tenure_pilot/tmf_vs_mapbiomas.csv`, Earth Engine cross-tab at 30 m): TMF 2024 undisturbed + degraded = 20 / 23 / 67 % of Sugihan / Mendahara / Padang, MapBiomas 2024 forest + peat swamp forest + mangrove = 4,8 / 6,2 / 42,6 %. TMF "degraded forest" falls mostly on MapBiomas other natural vegetation (shrub; 649 km2 in Sugihan), other agriculture (smallholder gardens; 198 km2 Mendahara, 215 km2 Padang), oil palm and pulpwood. `habitat.py` now uses MapBiomas 2014 and 2025 (`fetch_mapbiomas.py` -> `_data/forest_type/mapbiomas_c5_<year>_<code>.tif`), keeps `tmf_natural_2024` as a comparison column and adds shrub/wetland and plantation shares.
  Revised results, natural forest 2014 -> 2025: Sugihan 4,7 -> 4,9 % (314 km2, mostly coastal mangrove in unlicensed forest area, units 1, 7, 3, 24; 16 % inside licences), Mendahara 8,9 -> 6,1 % (123 km2, almost all in unit 9, peat swamp forest in unlicensed forest area; high-priority units 14, 12, 19 lost 10-14 % of their area in forest since 2014), Pulau Padang 46,3 -> 42,9 % (478 km2, peat swamp forest, 61 % inside licences; high-priority unit 4 is 54 % forest and lost 11 %). Plantations (pulpwood, oil palm) cover 65 / 52 / 21 %.
- **Second correction (2026-12-11, user decision): habitat uses our own Sentinel land cover, not global forest products.** `fetch_sentinel_lc.py` downloads the class band of the reveg whole-KHG assets (`reveg_pilot/full_<code>`, 20 m, level 0, tiled 0,25 deg) with the MapBiomas 2025 plantation override of the reveg maps, to `_data/forest_type/s2lc_<code>.tif` (1 bare, 2 young or patchy trees, 3 forest-like, 4 water, 5 open vegetation, 35 oil palm, 80 pulpwood). `habitat.py` now reports forest-like (habitat value), young or patchy trees (regrowth), open vegetation, bare and plantation shares; JRC TMF and the MapBiomas natural-forest classes are no longer used (comparisons kept: `tmf_vs_mapbiomas.csv`, `sentinel_vs_mapbiomas.csv` from `sentinel_vs_mapbiomas.py`). No forest-loss column (no Sentinel time series in that run). Results: forest-like / young trees / plantation = Sugihan 6,9 / 16,5 / 65 % (437 km2 forest-like, 62 % inside licences, outside the planted compartments), Mendahara 11,0 / 21,0 / 52 % (221 km2, 4 % in licences, mostly unit 9), Pulau Padang 50,6 / 24,6 / 21 % (563 km2, 51 % in licences). `fetch_mapbiomas.py` (MapBiomas 2014/2025 per pilot) is kept but not used by `habitat.py`.
