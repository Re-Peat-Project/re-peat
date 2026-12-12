"""Water by land holder per sub-KHG, from the delivered sub-KHG prioritisation (pilot; request of Prof. Trias, 2026-12-10).

    .venv/Scripts/python.exe -W ignore re-peat/tools/water_tenure/water_tenure.py climate   # Earth Engine, < 1 min (optional column)
    .venv/Scripts/python.exe -W ignore re-peat/tools/water_tenure/water_tenure.py build
    .venv/Scripts/python.exe -W ignore re-peat/tools/water_tenure/water_tenure.py figs

Pilot KHG: 16.02.01 Sugihan-Lumpur, 14.10.01 Pulau Padang, 15.05-07-10.01 Mendahara-Batanghari.

No groundwater model and no SiTMAT (D27: SiTMAT is not a reference; D28: the model no longer holds licence land, and its
water-table maps have no reference to be checked against). Everything per sub-KHG comes from what was delivered:
  units      337-KHG delivery, layer sub_khg (unit_id, kelas, peringkat, skor_urgensi, intervention)
  water      the adopted neraca air: climatic balance per sub-KHG (repeat-neraca-balance) as used in the delivered run,
             _data/run337_drive/reprice/<khg>/03_neraca/deltadtm/runs/balance/neraca_balance_unit.csv:
             u_wb_mean = P(1-I)(1-C) - ET, mm per month, mean 2018-2025 (CHIRPS rain, MOD16 ET; I interception by land cover,
             C 0.12 runoff); u_deficit_months = months per year with a negative balance; p_minus_et_mean_mm = P - ET;
             balance_stable_ok = the order of units holds across ET sources and years. Plus u_ndmi (Sentinel-2 dry-season
             moisture, the water indicator inside skor_urgensi) from the delivered unit_prioritas.csv.
  holder     every 100 m grid point (200 m for KHG > 3.000 km2) gets one class with repeat_prioritisation.national.tenure.classify:
             licence (oil palm, PBPH, PPHTR, mining) > forest area without licence > other land (APL, water); DMPG village land
             is a flag on top (a village can lie on any class). Same rule as the fire-by-tenure tables.
  optional   P - ET by holder inside each unit (CHIRPS and MOD16A2GF 2018-2025, June-September, 500 m): the part of the water
             difference that comes from land cover; extra columns only.
Who has more or less water: each holder's land takes the balance of the sub-KHG it lies in, so a holder is "drier" when its
land sits in sub-KHG with a lower balance and more deficit months; also its share in sub-KHG of kelas tinggi.
Outputs: _exports/water_tenure_pilot/ water_tenure_unit.csv (sub-KHG x holder), water_tenure_khg.csv (KHG x holder),
<code>/subkhg_water.csv, <code>/water_tenure_grid.parquet, <code>/water_tenure_map.png, water_tenure_summary.png.
"""
import argparse
import io
import os
import sys
import zipfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
import rasterio
import shapely

WS = Path("D:/Github/_repeat-project")
OUT = WS / "_exports/water_tenure_pilot"
GPKG = WS / "_exports/KLH_kawasan_hutan_337KHG_20261207/RE-PEAT_337KHG_spasial_kawasan_hutan.gpkg"
DELIV = WS / "_data/run337_drive/reprice"
CODES = {"16.02.01": "16.02.01_sugihan_lumpur", "14.10.01": "14.10.01_pulau_padang",
         "15.05-07-10.01": "15.05-07-10.01_mendahara_batanghari"}
YEARS = (2018, 2025)
HOLDERS = {"licence": "Licence", "forest": "Forest area (no licence)", "other_land": "Other land (APL)"}
for k, v in {"REPEAT_DATA": WS / "_data", "REPEAT_WORK": WS / "re-peat/reports", "REPEAT_HUB": WS / "re-peat",
             "SITMAT_PROCESSED": WS / "repeat-sitmat/sitmat_out/processed"}.items():
    os.environ.setdefault(k, str(v).replace("\\", "/"))          # needed by repeat_prioritisation's config loader only


def cfg():
    from repeat_prioritisation.national import land as L
    return L.load_cfg(str(WS / "repeat-prioritisation/configs/examples/national_profile.yaml"))


def khg_geom(code):
    k = pyogrio.read_dataframe(GPKG, layer="khg_337", where=f"khg_code = '{code}'")
    return shapely.make_valid(k.to_crs(4326).geometry.iloc[0])


def units(code):
    u = pyogrio.read_dataframe(GPKG, layer="sub_khg", where=f"khg_code = '{code}'",
                               columns=["unit_id", "kelas", "peringkat", "skor_urgensi", "intervention"]).to_crs(4326)
    d = DELIV / CODES[code]
    b = pd.read_csv(d / "03_neraca/deltadtm/runs/balance/neraca_balance_unit.csv")
    p = pd.read_csv(d / "04_prioritisation/deltadtm/unit_prioritas.csv")[["unit_id", "u_ndmi"]]
    u = u.merge(b[["unit_id", "u_wb_mean", "u_deficit_months", "p_minus_et_mean_mm", "balance_stable_ok"]], on="unit_id", how="left")
    return u.merge(p, on="unit_id", how="left")


# ---------------------------------------------------------------- optional: P - ET by land cover (Earth Engine)
def climate(codes):
    import ee
    import requests
    ee.Initialize(project="ee-danylaksono")
    y0, y1 = YEARS
    n = y1 - y0 + 1
    chirps = ee.ImageCollection("UCSB-CHG/CHIRPS/DAILY").filterDate(f"{y0}-01-01", f"{y1 + 1}-01-01").select("precipitation")
    mod = (ee.ImageCollection("MODIS/061/MOD16A2GF").filterDate(f"{y0}-01-01", f"{y1 + 1}-01-01").select("ET")
           .map(lambda i: i.updateMask(i.lt(32700))))                  # 32761-32767: water, urban, barren, cloud fill
    dry = ee.Filter.calendarRange(6, 9, "month")
    # ET band = mm per 8-day composite x 10; mean of the composites / 8 = mm per day, times the days of the period
    img = ee.Image.cat([
        chirps.sum().divide(n).rename("p_year"),
        chirps.filter(dry).sum().divide(n).rename("p_dry"),
        mod.mean().multiply(0.1 / 8 * 365.25).rename("et_year"),
        mod.filter(dry).mean().multiply(0.1 / 8 * 122).rename("et_dry"),
    ]).toFloat().unmask(-9999)
    for code in codes:
        b = khg_geom(code).buffer(0.05).bounds
        url = img.getDownloadURL({"region": ee.Geometry.Rectangle(list(b)), "scale": 500, "crs": "EPSG:4326", "format": "GEO_TIFF"})
        tif = requests.get(url, timeout=600).content
        if tif[:2] == b"PK":
            z = zipfile.ZipFile(io.BytesIO(tif)); tif = z.read([x for x in z.namelist() if x.endswith(".tif")][0])
        (OUT / code).mkdir(parents=True, exist_ok=True)
        (OUT / code / "climate_2018_2025.tif").write_bytes(tif)
        print(code, "climate raster", len(tif) // 1024, "kB", flush=True)


# ---------------------------------------------------------------- build
def grid(code, C):
    from repeat_prioritisation.national import overlay as O
    from repeat_prioritisation.national import tenure as T
    g = khg_geom(code)
    km2 = gpd.GeoSeries([g], crs=4326).to_crs(6933).area.iloc[0] / 1e6
    step_m = 100 if km2 < 3000 else 200
    utm = gpd.GeoSeries([g], crs=4326).estimate_utm_crs()
    gu = gpd.GeoSeries([g], crs=4326).to_crs(utm).iloc[0]
    x0, y0, x1, y1 = gu.bounds
    xs, ys = np.meshgrid(np.arange(x0 + step_m / 2, x1, step_m), np.arange(y0 + step_m / 2, y1, step_m))
    pts = gpd.GeoDataFrame(geometry=gpd.points_from_xy(xs.ravel(), ys.ravel()), crs=utm)
    pts = pts[pts.within(gu)].to_crs(4326).reset_index(drop=True)
    data, inp = Path(C["data"]), C["inputs"]
    kws, _ = O.read_forest_feg(C, g)
    lic = O._read(data / inp["licences"], g, ["IZIN_USAHA"])
    lic["cls"] = lic["IZIN_USAHA"].map(O.LIC_VALUE)
    dpg = O._read(data / inp["dmpg"], g, None)
    t = T.classify(pts, lic, kws, dpg)
    pts[["tenure", "sub", "dmpg"]] = t[["tenure", "sub", "dmpg"]].values
    pts["dmpg"] = pts.dmpg.astype(bool)
    pts["holder"] = pts.tenure.map(HOLDERS)
    pts["cell_km2"] = (step_m / 1000) ** 2
    u = units(code)
    j = gpd.sjoin(pts, u[["unit_id", "geometry"]], how="left", predicate="within")
    pts["unit_id"] = j[~j.index.duplicated()]["unit_id"].values
    f = OUT / code / "climate_2018_2025.tif"
    if f.exists():
        with rasterio.open(f) as s:
            v = np.array(list(s.sample(zip(pts.geometry.x, pts.geometry.y)))).astype(float)
        v[v <= -9990] = np.nan
        pts["wb_dry_px"] = v[:, 1] - v[:, 3]
        pts["et_dry_px"] = v[:, 3]
    pts["lon"], pts["lat"] = pts.geometry.x, pts.geometry.y
    return pd.DataFrame(pts.drop(columns="geometry")), u


def wavg(v, w):
    m = np.isfinite(v)
    return float(np.average(v[m], weights=w[m])) if m.any() and w[m].sum() > 0 else np.nan


def build(codes):
    C = cfg()
    UU, KK = [], []
    for code in codes:
        (OUT / code).mkdir(parents=True, exist_ok=True)
        p, u = grid(code, C)
        p.to_parquet(OUT / code / "water_tenure_grid.parquet")
        u.drop(columns="geometry").to_csv(OUT / code / "subkhg_water.csv", index=False)
        q = p[p.unit_id.notna()].copy()
        q["dmpg_km2"] = q.cell_km2 * q.dmpg
        agg = dict(area_km2=("cell_km2", "sum"), dmpg_km2=("dmpg_km2", "sum"))
        if "wb_dry_px" in q:
            agg.update(wb_dry_px_mm=("wb_dry_px", "mean"), et_dry_px_mm=("et_dry_px", "mean"))
        a = q.groupby(["unit_id", "holder"]).agg(**agg).reset_index()
        a["share_of_unit"] = a.area_km2 / a.groupby("unit_id").area_km2.transform("sum")
        a = a.merge(u.drop(columns="geometry"), on="unit_id", how="left")
        a.insert(0, "khg", code)
        UU.append(a)
        al = q.merge(u.drop(columns="geometry"), on="unit_id")
        for name, g in list(al.groupby("holder")) + [("DMPG village land (any holder)", al[al.dmpg]), ("All land", al)]:
            w = g.cell_km2.to_numpy()
            KK.append(dict(khg=code, holder=name, area_km2=w.sum(),
                           wb_mean_mm_month=wavg(g.u_wb_mean.to_numpy(float), w),
                           deficit_months=wavg(g.u_deficit_months.to_numpy(float), w),
                           p_minus_et_mm_month=wavg(g.p_minus_et_mean_mm.to_numpy(float), w),
                           ndmi=wavg(g.u_ndmi.to_numpy(float), w),
                           share_in_kelas_tinggi=w[g.kelas.astype(str).str.lower().str.contains("tinggi").to_numpy()].sum() / w.sum(),
                           urgency=wavg(g.skor_urgensi.to_numpy(float), w),
                           wb_dry_px_mm=wavg(g["wb_dry_px"].to_numpy(float), w) if "wb_dry_px" in g else np.nan,
                           balance_stable_ok=int(u.balance_stable_ok.fillna(0).max())))
        print(code, "units", len(u), "| holders km2", q.groupby("holder").cell_km2.sum().round(0).to_dict(),
              "| kelas", u.kelas.value_counts().to_dict(), flush=True)
    U, K = pd.concat(UU), pd.DataFrame(KK)
    U.round(4).to_csv(OUT / "water_tenure_unit.csv", index=False)
    K.round(4).to_csv(OUT / "water_tenure_khg.csv", index=False)
    pd.set_option("display.width", 250)
    print(K.round(3).to_string(index=False))


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent))
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["climate", "build", "figs", "web", "flow", "whom", "social", "habitat"])
    ap.add_argument("--codes", nargs="+", default=list(CODES))
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if a.step == "climate":
        climate(a.codes)
    elif a.step == "build":
        build(a.codes)
    elif a.step == "habitat":
        import habitat as HB
        HB.main(a.codes)
    elif a.step == "social":
        import village_social as VS
        VS.main(a.codes)
    elif a.step == "whom":
        import who_whom as WW
        WW.main(a.codes)
    elif a.step == "flow":
        import flow_map as FM
        FM.main(a.codes)
    elif a.step == "web":
        import export_web as EW
        EW.main(a.codes)
    else:
        import water_tenure_figs as WF
        WF.main(a.codes)
