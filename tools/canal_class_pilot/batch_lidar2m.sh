#!/usr/bin/env bash
# 2 m LiDAR S2 test on the other KHG with team LiDAR, one heavy job at a time: move the canal lines, then three design runs.
# Usage (Git Bash, from this folder):  bash batch_lidar2m.sh > results/batch_lidar2m.log 2>&1
set -u
cd "$(dirname "$0")"
WS=$(cd ../../.. && pwd -W)
export REPEAT_DATA=$WS/_data REPEAT_KHG=$WS/_khg GDAL_CACHEMAX=256
MAIN="$WS/.venv/Scripts/python.exe"
PY="$WS/repeat-pump/.venv/Scripts/python.exe"
for K in 14.10.03_pulau_tebing_tinggi 15.05-07-10.01_mendahara_batanghari; do
  C=${K%%_*}
  echo "== $K snap $(date)"
  "$MAIN" -W ignore -u snap_canals.py --khg "$K" > "results/snap_$C.log" 2>&1 || { echo "snap failed"; tail -5 "results/snap_$C.log"; continue; }
  grep -E "duplicates|shared|junctions|conflation|dangling" "results/snap_$C.log"
  env -u PYTHONPATH "$PY" lidar2m_test.py run --khg "$K"
done
echo "end $(date)"
