# Canal-class pilot (KLH and World Bank comments, December 2026)

KLH and the World Bank raised three points about the canal-block design of the 337-KHG package (`_exports/KLH_kawasan_hutan_337KHG_20261207`):

1. Primary canals are the transport routes, so they cannot simply be blocked. The design blocked primary and secondary canals.
2. Being transport routes, primary canals belong in the feasibility analysis, which used roads and rivers only.
3. Tertiary canals were left out, though they are the most common class (230.740 of about 330.000 km of mapped canal in the 337 KHG) and the
   ones village-support work needs.

Decisions (RE-PEAT GIS lead, 2026-12-11): primary canals get no block at all (and no backfilling); feasibility by canal access is
reported only; the effect of the changes is learned on a pilot of six KHG with LiDAR before the 337 are rerun.

## What changed in the code

| Where | Change | Old behaviour back |
|---|---|---|
| repeat-pump `sekat.block_classes` (config.py, sekat.py) | classes that may get new blocks; the others stay in the water network (flow, outlets, canal level) with no proposal (`sekat_flag` `no_block_class`) | `block_classes: null` |
| repeat-pump budget.py | backfilling (`canal_closure_km`, infill segments) and the IPG-estimate split count only blockable classes | same key |
| repeat-pump requirements.py | `sekat.block_classes` reruns stage 7 and 12 when it changes | |
| repeat-prioritisation indicators.py, scoring.py, pipeline.py | `f_access_canal` (mean distance to a primary canal) and `f_access_transport` (to the nearer of a road or a primary canal), weight 0: reported, not scored. Classes: `params.access_canal_classes` | weight stays 0 |
| re-peat `tools/recap337/sekat_estimate_place.py` | optional task options: run folder, canal classes, target sub-KHG; tertiary estimated blocks priced as KSE-2L-P-4 | without options, identical to before |
| re-peat `sites/14.10.01_pulau_padang/overrides.yaml` | LiDAR variant brought in (2016 LiDAR, 2 m averaged to 10 m, `prepare_padang_lidar.py`) | put the old `skip` back |

Tests: `repeat-pump/tests/test_sekat_block_classes.py`.

## Pilot

Pre-registered in `pilot.yaml` (settings S0-S3, six KHG, LiDAR and DeltaDTM, decision rules R1-R3), written before any result.

| Setting | Canals in the network | Canals that may get blocks |
|---|---|---|
| S0 | primary, secondary | primary, secondary (as delivered) |
| S1 | primary, secondary | secondary |
| S2 | primary, secondary, tertiary | all three |
| S3 | primary, secondary, tertiary | secondary, tertiary |

```bash
cd re-peat/tools/canal_class_pilot
export REPEAT_DATA=$(cygpath -m ../../../_data) REPEAT_KHG=$(cygpath -m ../../../_khg)
PY=../../../repeat-pump/.venv/Scripts/python.exe
../../../.venv/Scripts/python.exe prepare_padang_lidar.py          # once: Pulau Padang LiDAR at 10 m
# Pulau Padang LiDAR chain (the other five KHG already have it):
(cd ../.. && ../.venv/Scripts/python.exe tools/khg_pipeline.py run --khg 14.10.01 --dem lidar --steps delineation neraca prioritisation)
env -u PYTHONPATH $PY run_pilot.py config      # run configs from the chain's own pump plan + the setting
env -u PYTHONPATH $PY run_pilot.py run         # repeat-pump, one run at a time
env -u PYTHONPATH $PY run_pilot.py estimate    # IPG cascade on the same classes
env -u PYTHONPATH $PY run_pilot.py collect     # results/canal_pilot_runs.csv
```

Runs are written to `$REPEAT_KHG/<folder>/05_pump/canal_pilot/<dem>/<setting>/`. Nothing in `05_pump/<dem>/`, `_data/run337_drive/` or
`_exports/` is written.

## Canal lines vs the 2 m LiDAR (before any 2 m design run)

`canal_alignment.py` (rule in its docstring, written before the result) measures, at random points on the KLH canal lines, where the
lowest point of a 100 m cross-section of the 2 m LiDAR lies; `canal_alignment_chips.py` draws 300 m chips to look at.
Mempawah-Peniti, 400 points per class (`results/canal_alignment_61.02-08.01*`), 2026-12-11:

| | trough >= 0.3 m found | of those, within 6 m of the line | median offset |
|---|---|---|---|
| primary | 72 % | 86 % | 2 m |
| secondary | 69 % | 71 % | 4 m |
| tertiary | 58 % | 59 % | 5 m |
| control (>= 150 m from any mapped canal) | 20 % | 13 % | 24 m |

Chips: tertiary lines often follow the raised road/dike beside the canal (trough 12-21 m away), some lie on no visible canal, and the
LiDAR shows many field ditches that are not mapped. Before a 2 m design run the lines need snapping to the LiDAR troughs (or canals
extracted from the LiDAR), and the bank points (6 and 10 m) can land on a dike.

`snap_canals.py` (rule in its docstring, written before the result) moves each KLH line onto the trough path found by a Viterbi
search within 30 m, keeps lines where no canal is seen under half of them ("not_visible"), and re-attaches junctions;
`snap_control.py` runs the same rule on 300 random lines away from mapped canals; `snap_chips.py` draws before/after chips.
Mempawah-Peniti, 2026-12-11 (writes `_khg/61.02-08.01_mempawah_peniti/00_inputs/canals_snapped_lidar2m.gpkg`, 9 min):
- km moved / not visible: primary 200 / 84, secondary 1,108 / 259, tertiary 2,564 / 802; median shift 5-6 m, 90th percentile 13-21 m.
- control lines: 13 % "snapped" (chance troughs or unmapped ditches): the false-move rate.
- check again on the moved lines (partly circular: same LiDAR, similar trough rule): within 6 m primary 86 -> 91 %, secondary 71 -> 86 %,
  tertiary 59 -> 75 % (still below the 80 % mark; the not_visible lines stay where KLH drew them).
- chips: most moved lines sit in the channel; junction re-attachment draws short straight spurs (up to 40 m) that need fixing before a
  design run.
- 2026-12-12 junction rule rewritten (rejoin(): continuations end to end, T-junctions trimmed 20 m and extended along the line to a
  canal of the same or higher class). `snap_compare.py` measures KLH, moved and final lines at the same points (1,500 lines):
  on a canal within 6 m, KLH 56-62 % -> final 89-92 % (primary, secondary, tertiary); not_visible lines 5-14 %. The random-point
  check of canal_alignment.py gives lower and unstable values on moved lines (its 60 m clearance filter picks different points per
  layer), so use snap_compare.py for this.

### 2 m design test, Mempawah-Peniti, S2 (`lidar2m_test.py`, 2026-12-12)

Same five sub-KHG (DeltaDTM delineation and priority), national pump settings. LiDAR vertical RMSE assumed 0.15 m.

| run | canals after topology | head-rule blocks | kept blocks (tertiary/secondary/primary) | water held m² | budget Rp bn | minutes |
|---|---|---|---|---|---|---|
| DeltaDTM 30 m, KLH lines | 13,808 | 510 | 117 (88/24/5) | 247,686 | 432 | 12.5 |
| LiDAR 2 m, KLH lines | 13,808 | 1,162 | 454 (310/127/17) | 198,943 | 458 | 13.1 |
| LiDAR 2 m, moved lines | 30,920 | 1,141 | 392 (293/86/13) | 144,663 | 457 | 27.9 |
| LiDAR 2 m, moved lines, topology fixed (2026-12-12) | 7,819 | 1,199 | 455 (278/149/28) | 192,065 | 463 | 7.6 |

Topology fix in snap_canals.py: exact duplicate KLH lines snapped once (8,612 copies in the KHG); lines drawn >= 6 m apart that
both moved into one trough are re-snapped on their own side (resolve_shared_troughs: 632 re-snapped, 2,147 kept as KLH, flagged
not_visible); conflate() drops stretches within 3 m of an accepted line (class order, longest first) and joins dangling ends
within 10 m. topo_check.py on the test extent, KLH -> fixed: slivers < 5 m 9,980 -> 1,889; near-coincident length 1,766 -> 29 km;
components 162 -> 152 (largest 72 -> 76 % of length). Stage 2: 104 disconnected components (KLH 145), 891 dangles (1,777).
Canal km in the design extent: primary 37 -> 61, secondary 328 -> 337, tertiary 914 -> 653: KLH draws some primary and secondary
canals again as tertiary lines, and Stage 2 noding gives the dissolved piece the class of whichever line comes first; deduplication
keeps the higher class.

- Memory: largest Python process 1.9 GB, free RAM never below 1.7 GB: the laptop handles Mempawah at 2 m.
- 2 m keeps 3.9x the blocks of DeltaDTM on the same lines; budget moves only 6 % because canal closure (1,799 km, the same in all
  three) dominates it.
- The first moved-line run was not usable (topology split the network into 30,920 pieces); fixed, see the last row.

### Other KHG at 2 m (2026-12-12, stopped)

`batch_lidar2m.sh`: lines moved for Tebing Tinggi (20 exact duplicates; 87 shared-trough conflicts, 51 re-snapped) and Mendahara
(305 duplicates; 108 conflicts, 41 re-snapped); `canals_snapped_lidar2m.gpkg` written in both. DeltaDTM S2 runs done in both.
2 m runs: Tebing Tinggi refused by the Stage 3 memory guard (9.3 GB needed, budget 8 GB); Mendahara on the KLH lines spent 45 min in
WhiteboxTools BreachDepressionsLeastCost while paging (4.3 GB private, 0.5 GB resident) and was stopped by hand. Laptop limit for the
5-sub-KHG design at 2 m: about 100 M cells (Mempawah fits). Mendahara, Tebing Tinggi and Pulau Padang need a larger machine (GCP
n2-highmem-8, 64 GB, Jakarta: $0.70/h on demand, $0.36/h spot, third-party price list of 2026-12-11) or the DTI UGM server.
Rerun on that machine: `python lidar2m_test.py run --khg <folder> --only lidar2m_klh lidar2m_snap`.

## Results

Batch of 2026-12-11/12: 48 of 48 runs exit 0 (`results/canal_pilot_runs.csv`, `_estimate.csv`, `_items.csv`). Whole KHG = designed + estimated.
- R1: S1 cuts whole-KHG budget 7-58 % (median about 20 %); S2 multiplies it 1.4-8x (Kampar-Gaung 7.5-8x, 11,147 km tertiary).
  S3 is within a few % of S2.
- R2 (DeltaDTM ratio within +-20 % of LiDAR in >= 5 of 6 KHG, blocks and budget): S1 passes (5/6), S2 fails (3/6), S3 fails (2/6).
  Off: Mendahara S2/S3 blocks (+45/+55 %), Pulau Padang S2/S3 blocks (+23/+27 %), Saleh-Sugihan all settings, Sugihan-Lumpur S3 blocks
  (+23 %). Budget ratios agree within 17 % everywhere; the block counts differ.
- Saleh-Sugihan is not comparable between DEMs: the 2020 LiDAR has no data over 88 % of a 721 km² block of protected forest in the
  north (manifest says 98.3 % cover; that figure is wrong), so the LiDAR delineation covers 1,173 of 1,897 km² and every LiDAR run
  designs a smaller KHG. The DeltaDTM runs are sound: nearly all sub-KHG are protected, get canal closure (backfilling) and therefore
  no estimated blocks. Without Saleh-Sugihan, R2 reads S1 5/5, S2 3/5, S3 2/5: the outcome does not change.
- R3 (cascade vs design on the designed sub-KHG, LiDAR, tertiary blocks, +-30 % in 4 of 6): fails in 6 of 6 for S2 and S3; the cascade
  places 2.7-9x the tertiary blocks the design keeps. It also over-counts in S0 (all classes, 2-5.5x the kept count in all six KHG).
  The cascade tracks the head-rule count before the 90 %-of-rewetting thinning more closely (-12 % to +205 %), so the gap is mostly that
  thinning step, which the estimate does not apply.
- Caveat: four of six KHG use KLHK 25 m (Saleh-Sugihan 20 m) DEMs as "LiDAR"; for tertiary canals see the 2 m section above.
