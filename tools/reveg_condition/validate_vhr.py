"""Independent check of the canopy-cover model: canopy cover of random 1-ha cells read from Google high-resolution imagery.

    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/validate_vhr.py sample      # cells + chip sheets
    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/validate_vhr.py score       # after readings are filled in

Sample: per KHG and per predicted method (full / enrichment / natural succession) N_PER random cells (seed 42) inside the burned
area of the revegetation sub-KHG, cells burned in 2026 left out. A cell is the 100 m square around the sampled point.
Reading protocol: 10 x 10 dot grid over the cell (dots 10 m apart); count the dots that fall on a tree crown (a distinct woody
crown with shadow; fern, grass and low shrub do not count). Canopy cover = dots on crowns / 100. Readers do not see the model
value (sheets show only the cell id). Readings go in vhr_readings.csv (cell_id, reader, dots_on_crown, imagery_note).
Imagery: Esri World Imagery, not Google: Google does not publish dates, and a pre-fire image would read as forest. Each cell's
acquisition date comes from the World_Imagery identify service (layer 0, "DATE (YYYYMMDD)"); only cells imaged after the cell's
last fire and from 2023 on are scored (vhr_score.json also reports all cells). Attribution: Imagery © Esri, Vantor (Maxar).
Outputs: _exports/reveg_condition_pilot/vhr/cells.csv, sheet_<n>.png; vhr_score.json.
"""
import argparse
import json
import os

import contextily as cx
import ee
import matplotlib
import numpy as np
import pandas as pd
from pyproj import Transformer

import pilot as P
import canopy_model as M

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

OUT = P.OUT + "vhr/"
N_PER = 17
N_CAND = 300
MIN_DATE = 20230101
PER_SHEET = 12


def sample():
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(OUT + "cells.csv"):                 # resume: keep the drawn sample, draw only missing sheets
        C = pd.read_csv(OUT + "cells.csv")
        return sheets(C)
    # Esri imagery in these KHG is mostly 2015-2017 (around the 2015 fires): draw many candidates and keep only cells imaged
    # from MIN_DATE on and after the cell's last fire, N_PER per KHG and method
    rows = []
    for code in P.CODES:
        img = ee.Image(f"{M.ASSET}/canopy_{M.sid(code)}")
        for m in (1, 2, 3):
            s = img.select(["method", "last"]).updateMask(img.select("method").eq(m)).stratifiedSample(
                numPoints=N_CAND, classBand="method", region=img.geometry(), scale=10, seed=M.SEED + m, geometries=True,
                tileScale=4).getInfo()["features"]
            kept = 0
            for f in s:
                lon, lat = f["geometry"]["coordinates"]
                d, res, sen = img_date(lon, lat)
                last = 2000 + int(f["properties"]["last"])
                if d and int(str(d)[:8]) >= MIN_DATE and int(str(d)[:4]) > last:
                    rows.append(dict(khg=code, method=m, last_fire=last, lon=lon, lat=lat, img_date=d, img_res_m=res, img_sensor=sen))
                    kept += 1
                    if kept == N_PER:
                        break
            print(code, m, "kept", kept, "of", len(s), "candidates", flush=True)
    C = pd.DataFrame(rows).sample(frac=1, random_state=M.SEED).reset_index(drop=True)      # shuffle: sheets mix classes
    C["cell_id"] = [f"c{i:03d}" for i in range(len(C))]
    C.to_csv(OUT + "cells.csv", index=False)
    sheets(C)


ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
IDENT = "https://services.arcgisonline.com/arcgis/rest/services/World_Imagery/MapServer/identify"


def img_date(lon, lat):
    import requests
    p = dict(geometry=f"{lon},{lat}", geometryType="esriGeometryPoint", sr=4326, layers="all:0", tolerance=1, returnGeometry="false",
             mapExtent=f"{lon - .001},{lat - .001},{lon + .001},{lat + .001}", imageDisplay="400,400,96", f="json")
    try:
        a = requests.get(IDENT, params=p, timeout=30).json()["results"][0]["attributes"]
        return a.get("DATE (YYYYMMDD)"), a.get("RESOLUTION (M)"), a.get("DESCRIPTION")
    except Exception:  # noqa: BLE001
        return None, None, None


def sheets(C):
    if "img_date" not in C:
        d = [img_date(x, y) for x, y in zip(C.lon, C.lat)]
        C["img_date"], C["img_res_m"], C["img_sensor"] = [v[0] for v in d], [v[1] for v in d], [v[2] for v in d]
        C.to_csv(OUT + "cells.csv", index=False)
    t = Transformer.from_crs(4326, 3857, always_xy=True)
    for s0 in range(0, len(C), PER_SHEET):
        part = C.iloc[s0:s0 + PER_SHEET]
        if os.path.exists(OUT + f"sheet_{s0 // PER_SHEET + 1:02d}.png"):
            continue
        fig, axs = plt.subplots(3, 4, figsize=(16, 12.5), dpi=120)
        for ax in axs.flat:
            ax.axis("off")
        for ax, (_, c) in zip(axs.flat, part.iterrows()):
            X, Y = t.transform(c.lon, c.lat)
            k = 1 / np.cos(np.radians(c.lat))          # web-mercator metres per ground metre
            img = None
            for z in (19, 18, 17):                     # Google's finest zoom varies by place: take the finest that exists
                try:
                    img, ext = cx.bounds2img(X - 80 * k, Y - 80 * k, X + 80 * k, Y + 80 * k, zoom=z, n_connections=1,
                                             source=ESRI)
                    break
                except Exception:  # noqa: BLE001
                    continue
            if img is None:
                ax.set_title(f"{c.cell_id}: no imagery", fontsize=11)
                continue
            ax.imshow(img, extent=ext)
            ax.add_patch(plt.Rectangle((X - 50 * k, Y - 50 * k), 100 * k, 100 * k, fill=False, ec="yellow", lw=1.2))
            g = (np.arange(10) * 10 - 45) * k
            gx, gy = np.meshgrid(X + g, Y + g)
            ax.scatter(gx.ravel(), gy.ravel(), s=5, c="red", marker="+", linewidths=.7)
            ax.set_xlim(X - 80 * k, X + 80 * k); ax.set_ylim(Y - 80 * k, Y + 80 * k)
            ax.set_title(f"{c.cell_id}  (imaged {c.img_date})", fontsize=11)
        fig.suptitle("Count red + on tree crowns inside the yellow 1-ha square (100 dots). Imagery © Esri, Vantor", x=.01, ha="left")
        fig.tight_layout()
        fig.savefig(OUT + f"sheet_{s0 // PER_SHEET + 1:02d}.png", facecolor="white")
        plt.close(fig)
    print(len(C), "cells,", -(-len(C) // PER_SHEET), "sheets in", OUT)


def score():
    C = pd.read_csv(OUT + "cells.csv")
    R = pd.read_csv(OUT + "vhr_readings.csv")
    R = R.groupby("cell_id").dots_on_crown.mean().rename("dots").reset_index()
    D = C.merge(R, on="cell_id")
    D["vhr"] = D.dots / 100
    D["vhr_class"] = M.three(D.vhr.values)
    D["model_class"] = D.method - 1
    rep = dict(n=len(D), class_agreement=round(float((D.vhr_class == D.model_class).mean()), 3),
               vhr_cover_median_by_model_class=D.groupby("model_class").vhr.median().round(2).to_dict(),
               confusion=pd.crosstab(D.vhr_class, D.model_class).to_dict())
    json.dump(rep, open(P.OUT + "vhr_score.json", "w"), indent=1, default=str)
    print(json.dumps(rep, indent=1, default=str))
    print(pd.crosstab(D.vhr_class.rename("imagery (0 <25,1 25-50,2 >50)"), D.model_class.rename("model"), margins=True))


if __name__ == "__main__":
    ee.Initialize(project="ee-danylaksono")
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["sample", "score"])
    {"sample": sample, "score": score}[ap.parse_args().step]()
