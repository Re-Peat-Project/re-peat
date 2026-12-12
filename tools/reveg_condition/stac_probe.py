"""Probe of cloud-native Sentinel-2 L2A sources (no Earth Engine): item counts for the 2026 dry season over one pilot KHG and the
time to read a small window. Usage: python stac_probe.py"""
import time

import numpy as np
import planetary_computer as pc
import pystac_client
import rasterio
from rasterio.warp import transform_bounds
from rasterio.windows import from_bounds

BBOX = [105.25, -3.35, 105.55, -3.05]          # part of Sungai Sugihan - Sungai Lumpur (16.02.01)
DATES = "2026-06-01/2026-10-31"
SRC = {
    "Earth Search (AWS, Element84) sentinel-2-c1-l2a": ("https://earth-search.aws.element84.com/v1", "sentinel-2-c1-l2a", None, "nir"),
    "Planetary Computer (Microsoft) sentinel-2-l2a": ("https://planetarycomputer.microsoft.com/api/stac/v1", "sentinel-2-l2a", pc.sign_inplace, "B08"),
    "Copernicus Data Space (ESA) sentinel-2-l2a": ("https://stac.dataspace.copernicus.eu/v1", "sentinel-2-l2a", None, "B08_10m"),
}
for name, (url, col, mod, band) in SRC.items():
    t0 = time.time()
    try:
        cat = pystac_client.Client.open(url, modifier=mod) if mod else pystac_client.Client.open(url)
        items = list(cat.search(collections=[col], bbox=BBOX, datetime=DATES, max_items=500).items())
        cc = [i.properties.get("eo:cloud_cover") for i in items]
        last = max(i.datetime for i in items) if items else None
        msg = f"{len(items)} items, median cloud {np.nanmedian([c for c in cc if c is not None]):.0f}%, newest {last:%Y-%m-%d}" if items else "0 items"
        print(f"{name}: {msg}  (search {time.time() - t0:.1f}s)", flush=True)
        if items:
            it = sorted(items, key=lambda i: i.properties.get("eo:cloud_cover", 100))[0]
            href = it.assets[band].href if band in it.assets else None
            print("   assets:", sorted(it.assets)[:14])
            if href:
                t1 = time.time()
                with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", AWS_NO_SIGN_REQUEST="YES"):
                    with rasterio.open(href) as s:
                        b = transform_bounds(4326, s.crs, 105.40, -3.25, 105.43, -3.22)
                        a = s.read(1, window=from_bounds(*b, s.transform))
                print(f"   read {band} 3x3 km window {a.shape} in {time.time() - t1:.1f}s, median {np.median(a):.0f}")
    except Exception as e:  # noqa: BLE001
        print(f"{name}: FAILED {str(e)[:200]}")
