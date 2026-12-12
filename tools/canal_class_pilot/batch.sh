#!/usr/bin/env bash
# The whole canal-class pilot in one sequential batch (one heavy job at a time on the 16 GB laptop).
# Usage (Git Bash, from this folder):  bash batch.sh > batch.log 2>&1
set -u
cd "$(dirname "$0")"
WS=$(cd ../../.. && pwd -W)
export REPEAT_DATA=$WS/_data REPEAT_KHG=$WS/_khg GDAL_CACHEMAX=256
PY="$WS/repeat-pump/.venv/Scripts/python.exe"
MAIN="$WS/.venv/Scripts/python.exe"
echo "start $(date)"
# Pulau Padang has no LiDAR chain yet: delineation, neraca and prioritisation on the 10 m LiDAR (prepare_padang_lidar.py first)
[ -f "$REPEAT_KHG/14.10.01_pulau_padang/01_dem/inputs/lidar_padang2016_10m.tif" ] || "$MAIN" prepare_padang_lidar.py
(cd ../.. && "$MAIN" tools/khg_pipeline.py run --khg 14.10.01 --dem lidar --steps delineation neraca prioritisation)
echo "padang chain done $(date)"
env -u PYTHONPATH "$PY" run_pilot.py config
env -u PYTHONPATH "$PY" run_pilot.py run
echo "runs done $(date)"
env -u PYTHONPATH "$PY" run_pilot.py estimate
env -u PYTHONPATH "$PY" run_pilot.py collect
echo "end $(date)"
