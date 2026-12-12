"""Download MapBiomas Indonesia Collection 5 (classification_2014, classification_2025) for the pilot KHGs as 30 m GeoTIFFs.
Output: _data/forest_type/mapbiomas_c5_<year>_<code>.tif, one band per year (the 50 MB request limit), uint8, EPSG:4326."""
import json
import sys
import time
import urllib.request

import ee
import pyogrio

MB = "projects/mapbiomas-public/assets/indonesia/lulc/collection5/mapbiomas_indonesia_collection5_coverage_v1"
OUT = "D:/Github/_repeat-project/_data/forest_type/mapbiomas_c5_{}_{}.tif"
ee.Initialize(project="ee-danylaksono")
k = pyogrio.read_dataframe("D:/Github/_repeat-project/_exports/KLH_kawasan_hutan_337KHG_20261207/RE-PEAT_337KHG_spasial_kawasan_hutan.gpkg",
                           layer="khg_337", columns=["khg_code"]).to_crs(4326)
for code in sys.argv[1:]:
    b = k[k.khg_code == code].total_bounds
    reg = ee.Geometry.Rectangle([b[0] - .01, b[1] - .01, b[2] + .01, b[3] + .01])
    for year in (2014, 2025):
        img = ee.Image(MB).select(f"classification_{year}").toUint8()
        url = img.getDownloadURL(dict(region=reg, scale=30, crs="EPSG:4326", format="GEO_TIFF"))
        for i in range(5):
            try:
                urllib.request.urlretrieve(url, OUT.format(year, code))
                break
            except Exception as e:                  # noqa: BLE001
                print("retry", i, e); time.sleep(60)
        print(code, OUT.format(year, code), flush=True)
