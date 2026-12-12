"""2 m LiDAR design test (setting S2: primary + secondary + tertiary in the network, all blocked), per KHG with a team 2 m LiDAR.

Three runs on the same five sub-KHG (DeltaDTM delineation and priority, the chain's national pump settings):
  deltadtm_klh   DeltaDTM 30 m, KLH canal lines              (the 337 way, reference)
  lidar2m_klh    team LiDAR 2 m, KLH canal lines             (resolution only)
  lidar2m_snap   team LiDAR 2 m, lines moved onto the LiDAR troughs (snap_canals.py, run it first)
Started on Mempawah-Peniti (memory and time at 2 m on the laptop); extended 2026-12-12 to the other KHG with team LiDAR.
LiDAR vertical_rmse_m is set to 0.15 m (typical airborne LiDAR DTM on open ground; not stated in the delivery: an assumption).

    python lidar2m_test.py config [--khg 61.02-08.01_mempawah_peniti]
    python lidar2m_test.py run    [--khg ...] [--only lidar2m_snap ...]
Runs go to $REPEAT_KHG/<folder>/05_pump/canal_pilot/lidar2m_test/<variant>/.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import run_pilot as rp
from lidar_paths import DTM


def variants(folder):
    lidar = Path(DTM[folder]).as_posix()
    snap = (rp.KHG / folder / "00_inputs/canals_snapped_lidar2m.gpkg").as_posix()
    base = [f"inputs.dtm.path={lidar}", "inputs.dtm.source=lidar", "inputs.dtm.vertical_rmse_m=0.15"]
    return {"deltadtm_klh": [], "lidar2m_klh": base, "lidar2m_snap": base + [f"inputs.canals.path={snap}", "inputs.canals.layer=canals"]}


def root(folder):
    return rp.KHG / folder / "05_pump/canal_pilot/lidar2m_test"


def config(folder):
    sys.path.insert(0, str(rp.PUMP / "scripts"))
    sys.path.insert(0, str(rp.PUMP / "qgis_plugin"))
    import khg_run_config as krc
    from repeat_pump_qgis import runconfig
    st = rp.CFG["settings"]["S2"]
    dtm, sets = rp.plan_args(folder, "deltadtm")
    for v, extra in variants(folder).items():
        out = root(folder) / v
        out.mkdir(parents=True, exist_ok=True)
        data, missing = krc.run_config(rp.KHG / folder, False, "deltadtm", dtm)
        name = Path(data["run"]["output_gpkg"]).name
        runconfig.attach_preset(data, out, krc.PRESET)
        krc.apply_sets(data, sets + [f"run.output_gpkg={(out / name).as_posix()}", f"topology.canal_classes={json.dumps(st['canal_classes'])}",
                                     f"sekat.block_classes={json.dumps(st['block_classes'])}"] + extra)
        runconfig.write_run_config(data, out / "run_config.yaml")
        print(folder, v, out / "run_config.yaml", missing or "")


def run(folder, only):
    for v in variants(folder):
        if only and v not in only:
            continue
        d = root(folder) / v
        t0 = time.time()
        with open(d / "pilot_run.log", "w", encoding="utf-8") as log:
            r = subprocess.run([str(rp.PUMP_PY), "-m", "repeat_pump.cli", "run", "--config", str(d / "run_config.yaml"), "--accept", "2",
                                "--accept", "6", "--accept", "9"], cwd=rp.PUMP, stdout=log, stderr=subprocess.STDOUT,
                               env={k: x for k, x in rp.os.environ.items() if k != "PYTHONPATH"})
        print(f"{folder} {v}: exit {r.returncode} in {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["config", "run"])
    ap.add_argument("--khg", default="61.02-08.01_mempawah_peniti")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    config(a.khg) if a.cmd == "config" else run(a.khg, a.only)
