"""Satellite basemap per KHG from Google satellite tiles (owner's choice, 8 Dec 2026; cited on every map as
"Imagery © Google"). Cached as <OUT>/basemap/<code>.jpg plus <code>.json (bounds in EPSG:4326).

The extent is the KHG box plus PAD of its size on every side. Tiles are fetched in Web Mercator at the zoom that gives about
PX pixels along the longer side, then warped to EPSG:4326 (the maps are drawn in lon/lat).
Usage: python basemap.py CODE [CODE ...] [--workers 4]
"""
import json, os, sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import OUT, khg_geom  # noqa: E402

PAD, PX = 0.04, 1800
URL = "https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}"
ATTRIBUTION = "Imagery © Google"


def bounds_of(code):
    g = khg_geom(code)
    x0, y0, x1, y1 = g.bounds
    p = max(x1 - x0, y1 - y0) * PAD
    return (x0 - p, y0 - p, x1 + p, y1 + p)


def one(code):
    import math
    import contextily as cx
    from PIL import Image
    d = OUT + "basemap/"
    os.makedirs(d, exist_ok=True)
    jpg, meta = d + f"{code}.jpg", d + f"{code}.json"
    if os.path.exists(jpg) and os.path.exists(meta) and json.load(open(meta)).get("source", "").startswith("Google"):
        return code, "cached"
    X0, Y0, X1, Y1 = bounds_of(code)
    span = max((X1 - X0) * math.cos(math.radians((Y0 + Y1) / 2)), Y1 - Y0)
    z = int(max(6, min(17, round(math.log2(PX / 256 * 360 / span)))))
    err = None
    for zz in (z, z - 1, z - 2):          # a missing tile (404) at the finest zoom: one level coarser
        try:
            # n_connections=1: contextily's own parallel download clashes with the thread pool of this script
            img, ext = cx.bounds2img(X0, Y0, X1, Y1, zoom=zz, source=URL, ll=True, n_connections=1, max_retries=4, wait=2)
            img, ext = cx.warp_tiles(img, ext, t_crs="EPSG:4326")
            z = zz
            break
        except Exception as e:  # noqa: BLE001
            err = e
    else:
        return code, f"FAILED {err}"
    im = Image.fromarray(img[..., :3])
    ex0, ex1, ey0, ey1 = ext                      # tiles extend beyond the box: crop to it
    W, H = im.size
    box = (int((X0 - ex0) / (ex1 - ex0) * W), int((ey1 - Y1) / (ey1 - ey0) * H),
           int((X1 - ex0) / (ex1 - ex0) * W), int((ey1 - Y0) / (ey1 - ey0) * H))
    im = im.crop((max(0, box[0]), max(0, box[1]), min(W, box[2]), min(H, box[3])))
    if max(im.size) > PX * 1.3:
        f = PX * 1.3 / max(im.size)
        im = im.resize((int(im.size[0] * f), int(im.size[1] * f)), Image.LANCZOS)
    im.save(jpg, quality=85)
    json.dump({"bounds": [X0, Y0, X1, Y1], "zoom": z, "size": im.size, "source": "Google satellite tiles",
               "attribution": ATTRIBUTION}, open(meta, "w"))
    return code, f"ok z{z} {im.size}"


if __name__ == "__main__":
    a = sys.argv[1:]
    w = int(a[a.index("--workers") + 1]) if "--workers" in a else 4
    skip = {a[a.index("--workers") + 1]} if "--workers" in a else set()
    codes = [c for c in a if not c.startswith("--") and c not in skip]
    with ThreadPoolExecutor(w) as ex:
        for code, st in ex.map(one, codes):
            print(code, st, flush=True)
