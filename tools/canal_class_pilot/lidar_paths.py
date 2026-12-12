"""Team 2 m LiDAR DTM per KHG (_data/lidar_team, inventory in _data/lidar_team/dtm_inventory.json). No third-party imports, so both
the workspace .venv and repeat-pump/.venv can use it."""
import os
from pathlib import Path

WS = Path(__file__).resolve().parents[3]
DATA = Path(os.environ.get("REPEAT_DATA", WS / "_data"))
DTM = {"61.02-08.01_mempawah_peniti": DATA / "lidar_team/61.02-08.01_mempawah_peniti/unpacked/mempawah_2mb.tif",
       "15.05-07-10.01_mendahara_batanghari": DATA / "lidar_team/15.05-07-10.01_mendahara_batanghari/unpacked/bhi_2m.tif",
       "14.10.03_pulau_tebing_tinggi": DATA / "lidar_team/14.10.03_pulau_tebing_tinggi/unpacked/tbt_2M.tif",
       "14.10.01_pulau_padang": DATA / "lidar_team/14.10.01_pulau_padang/unpacked/DTM_2mFloat.tif"}
