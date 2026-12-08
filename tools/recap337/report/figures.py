"""Figures of the 337-KHG methodology report (Bahasa Indonesia), from the recap and the national GeoPackage.

Reads  _data/run337_drive/recap337_final.pkl, _exports/bpgm_337/RE-PEAT_337KHG_spasial.gpkg,
       repeat-sitmat/assets/geo/adm1.geojson (province outlines), the DTM of the example KHG.
Writes re-peat/tools/recap337/report/figures/*.png and figures/angka.json (every number the text quotes).
  --lang en   English labels and number format, the figures of the slides and the English report, to figures/en/
              (angka.json untouched).
Budget totals that include revegetation and pumps (outside Perdirjen PPKL P.16/2022) carry that label in the figure.
Theme: the RE-PEAT launch video (Plus Jakarta Sans; ink #0d2621, teal #1f8a7a, light #f3f5f4, type colours A-E).
"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
from _paths import WS  # noqa: E402
import json, math, os
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

HERE = os.path.dirname(os.path.abspath(__file__))
# --lang en: English labels for the slides and the English report, written to figures/en/; angka.json untouched
EN = "--lang" in _sys.argv and _sys.argv[_sys.argv.index("--lang") + 1] == "en"
tr = lambda i, e: e if EN else i
OUT = os.path.join(HERE, "figures", "en") if EN else os.path.join(HERE, "figures")
os.makedirs(OUT, exist_ok=True)
R = WS + "_data/run337_drive/"
GPKG = WS + "_exports/bpgm_337/RE-PEAT_337KHG_spasial.gpkg"
ADM1 = WS + "repeat-sitmat/assets/geo/adm1.geojson"
EX1, EX2 = "15.05-07-10.01", "62.01.05"     # worked examples: Mendahara-Batanghari (Jambi), Kumai-Sekonyer (Kalteng)

# ------------------------------------------------------------------ theme
for f in os.listdir(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Windows\Fonts")) if os.name == "nt" else []:
    if f.lower().startswith("plusjakartasans"):
        font_manager.fontManager.addfont(os.path.join(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Windows\Fonts"), f))
INK, TEAL, TEAL_D, LIGHT, MUTED, RULE = "#0d2621", "#1f8a7a", "#00594f", "#f3f5f4", "#4b5e59", "#d5dbd8"
ORANGE, RED, GREY = "#f4892a", "#e0475b", "#8c8c8c"
TYPE = {"A": "#e0475b", "B": "#9b59b6", "C": "#f0a63a", "D": "#27a06b", "E": "#8c8c8c"}
TYPE_NAME = ({"A": "Quick action", "B": "Multi-party coordination", "C": "Medium urgency", "D": "Protect and monitor",
              "E": "Monitor"} if EN else
             {"A": "Aksi cepat", "B": "Koordinasi multipihak", "C": "Urgensi sedang", "D": "Lindungi dan pantau", "E": "Pantau"})
KAT = {"1": (tr("Desain sekat dan anggaran", "Block design and budget"), TEAL),
       "2": (tr("Selesai, tidak perlu sekat", "Finished, no blocks needed"), "#7cc4b8"),
       "3": (tr("Tanpa kanal primer/sekunder", "No primary/secondary canals"), ORANGE), "5": (tr("Kendala data", "Data constraint"), RED)}
plt.rcParams.update({"font.family": "Plus Jakarta Sans", "font.size": 9, "axes.edgecolor": RULE, "axes.labelcolor": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED, "text.color": INK, "axes.titleweight": "semibold",
                     "axes.titlesize": 10, "axes.titlelocation": "left", "axes.spines.top": False, "axes.spines.right": False,
                     "savefig.dpi": 220, "savefig.bbox": "tight", "figure.facecolor": "white"})
idn = ((lambda v, nd=0: f"{v:,.{nd}f}") if EN else
       (lambda v, nd=0: f"{v:,.{nd}f}".replace(",", "#").replace(".", ",").replace("#", ".")))


def logfmt(ax):
    fm = matplotlib.ticker.FuncFormatter(lambda v, _: idn(v, 0 if v >= 1 else (1 if v >= .1 else 2)))
    for a in (ax.xaxis, ax.yaxis):
        a.set_major_formatter(fm); a.set_minor_formatter(matplotlib.ticker.NullFormatter())


def save(fig, name):
    fig.savefig(os.path.join(OUT, name + ".png"))
    plt.close(fig)
    print("figure", name)


def load():
    d = pd.read_pickle(R + "recap337_final.pkl")
    d["kat_id"] = d.kat_id.astype(str)
    return d


# ------------------------------------------------------------------ numbers quoted in the text
def numbers(d):
    global DET
    DET = pd.read_csv(R + "recap337_details.csv", dtype={"code": str})
    k1 = d[d.kat_id == "1"]
    b = d[d.bpgmn_82 == "ya"]
    bk = b[b.kat_id == "1"]
    tot = float(k1.anggaran_miliar.sum())
    comp = {c: float(k1[c].sum()) for c in ("biaya_sekat_terhitung_miliar", "biaya_sekat_perkiraan_miliar", "biaya_penimbunan_miliar",
                                            "biaya_revegetasi_miliar", "biaya_sumur_bor_miliar", "biaya_pompa_miliar")}
    rpha = k1.anggaran_miliar * 1e9 / k1["Luas (ha)"]
    sl = d.dropna(subset=["kemiringan_piksel", "kemiringan_1km"])
    sl = sl[(sl.kemiringan_piksel > 0) & (sl.kemiringan_1km > 0)]
    n = {
        "n_khg": len(d), "luas_ha": float(d["Luas (ha)"].sum()),
        "n_kat": {k: int((d.kat_id == k).sum()) for k in KAT},
        "luas_kat": {k: float(d[d.kat_id == k]["Luas (ha)"].sum()) for k in KAT},
        "dem": d[d.kat_id.isin(["1", "2"])].pump_dem.value_counts().to_dict(),
        "sekat_terhitung": float(k1.sekat_terhitung.sum()), "sekat_perkiraan": float(k1.sekat_perkiraan.sum()),
        "sekat_perkiraan_awal": float(k1.sekat_perkiraan_awal.sum()),
        "sekat_di_luar_khg": float(d.sekat_terhitung_di_luar_khg.sum()) if "sekat_terhitung_di_luar_khg" in d else 0.0,
        "biaya_di_luar_khg_miliar": float(d.biaya_di_luar_khg_miliar.sum()) if "biaya_di_luar_khg_miliar" in d else 0.0,
        "sekat_di_luar_khg_tetangga": int((pd.read_csv(R + "sekat_outside_khg.csv").kelas == "di KHG tetangga").sum())
                                      if os.path.exists(R + "sekat_outside_khg.csv") else 0,
        "anggaran": tot, "anggaran_low": float(k1.anggaran_low_miliar.sum()), "anggaran_high": float(k1.anggaran_high_miliar.sum()),
        "anggaran_awal": float(k1.anggaran_awal_miliar.sum()), "komponen": comp,
        "rpha_median_juta": float(rpha.median() / 1e6), "rpha_q1_juta": float(rpha.quantile(.25) / 1e6), "rpha_q3_juta": float(rpha.quantile(.75) / 1e6),
        "slope_ratio_median": float((sl.kemiringan_piksel / sl.kemiringan_1km).median()), "n_slope": len(sl),
        "slope_px_median_m_km": float(sl.kemiringan_piksel.median() * 1000), "slope_1km_median_m_km": float(sl.kemiringan_1km.median() * 1000),
        "tipe": {t: {"n": int((d.tipe_nasional == t).sum()), "k1": int(((d.tipe_nasional == t) & (d.kat_id == "1")).sum()),
                     "anggaran": float(k1[k1.tipe_nasional == t].anggaran_miliar.sum()),
                     "sekat": float(k1[k1.tipe_nasional == t][["sekat_terhitung", "sekat_perkiraan"]].sum().sum())} for t in TYPE},
        "bpgmn": {"n": len(b), "n_k1": len(bk), "sekat_bpgmn": float(b.bpgmn_sekat.sum()), "timbun_bpgmn": float(b.bpgmn_timbun.sum()),
                  "target_ha": float(b.bpgmn_target_ha.sum()),
                  "sekat_kami": float(bk.sekat_terhitung.sum() + bk.sekat_perkiraan.sum()), "terhitung": float(bk.sekat_terhitung.sum()),
                  "perkiraan": float(bk.sekat_perkiraan.sum()), "anggaran": float(bk.anggaran_miliar.sum())},
        "deficit_khg": int(DET.defisit_2026_mm.notna().sum()),
        "perkiraan_kat2": float(d[d.kat_id == "2"].sekat_perkiraan.sum()),
        "et_sumber_det": DET.et_sumber.value_counts().to_dict(),
        "defisit_ex1": DET.set_index("code").loc[EX1, ["defisit_2026_mm", "defisit_2026_juta_m3", "stasiun_sitmat"]].to_dict(),
    }
    for code in (EX1, EX2):
        x = d[d.code == code].iloc[0]
        n[code] = {k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in x[[
            "Nama KHG", "Provinsi", "Luas (ha)", "pump_dem", "sekat_terhitung", "sekat_perkiraan", "sekat_perkiraan_awal", "kemiringan_piksel",
            "kemiringan_1km", "jarak_sekat_awal_m", "jarak_sekat_m", "anggaran_miliar", "anggaran_low_miliar", "anggaran_high_miliar",
            "biaya_sekat_terhitung_miliar", "biaya_sekat_perkiraan_miliar", "biaya_penimbunan_miliar", "biaya_revegetasi_miliar",
            "biaya_sumur_bor_miliar", "tipe_nasional", "intervensi_nasional", "peringkat_urgensi_337", "bpgmn_82", "bpgmn_sekat",
            "canal_primer_km", "canal_sekunder_km", "canal_tersier_km"]].items()}
    return n


# ------------------------------------------------------------------ national map
def fig_peta_nasional(d):
    import geopandas as gpd
    k = gpd.read_file(GPKG, layer="khg_337").merge(d[["code", "kat_id"]], left_on="khg_code", right_on="code", how="left")
    adm = gpd.read_file(ADM1).to_crs(4326)
    fig, ax = plt.subplots(figsize=(10, 4.4))
    adm.plot(ax=ax, color="#e9ecea", edgecolor="white", linewidth=0.3)
    for kid, (lab, col) in KAT.items():
        s = k[k.kat_id == kid]
        if len(s):
            s.plot(ax=ax, color=col, edgecolor=col, linewidth=0.4)
    ax.set_xlim(94.5, 141.5); ax.set_ylim(-11.2, 6.5); ax.set_axis_off()
    ax.legend(handles=[Patch(color=c, label=f"{lab} ({(d.kat_id == kid).sum()})") for kid, (lab, c) in KAT.items()],
              loc="lower left", frameon=False, fontsize=8.5, title=tr("Hasil analisis per KHG", "Result per KHG"), title_fontsize=9,
              alignment="left")
    save(fig, "peta_nasional")


# ------------------------------------------------------------------ DEM comparison (example 1, inside the LiDAR)
DEMDIR = WS + "_khg/15.05-07-10.01_mendahara_batanghari/01_dem/"


def fig_dem():
    """Small multiples of the elevation models on one window of Mendahara-Batanghari (EPSG:32748), same colour scale,
    and one transect across them. LiDAR 25 m (KLHK) is the reference; 'asli' = as delivered, 'terkoreksi' = after the
    RE-PEAT correction (canopy removed, adjusted to ICESat-2 ground heights, smoothed)."""
    import rasterio
    from rasterio.warp import reproject, Resampling
    X0, Y0, X1, Y1 = 352000, 9846000, 376000, 9870000        # 24 x 24 km
    RES = 50.0
    nx, ny = int((X1 - X0) / RES), int((Y1 - Y0) / RES)
    from rasterio.transform import from_origin
    dst_t = from_origin(X0, Y1, RES, RES)
    srcs = [("DEMNAS asli", DEMDIR + "benchmark/04_processed/demnas/dem_utm.tif"),
            ("DeltaDTM asli", DEMDIR + "benchmark/04_processed/deltadtm/dem_utm.tif"),
            ("LiDAR KLHK 25 m (rujukan)", DEMDIR + "inputs/lidar_jambi25m.tif"),
            ("DEMNAS terkoreksi", DEMDIR + "benchmark/04_processed/demnas/dtm_smooth.tif"),
            ("DeltaDTM terkoreksi (dipakai)", DEMDIR + "benchmark/04_processed/deltadtm/dtm_smooth.tif")]
    arr = {}
    for lab, f in srcs:
        a = np.full((ny, nx), np.nan, "float32")
        with rasterio.open(f) as ds:
            reproject(rasterio.band(ds, 1), a, dst_transform=dst_t, dst_crs="EPSG:32748", resampling=Resampling.average,
                      dst_nodata=np.nan)
        a[(a < -50) | (a > 500)] = np.nan
        arr[lab] = a
    show = (lambda k: {"DEMNAS asli": "DEMNAS original", "DeltaDTM asli": "DeltaDTM original",
                       "LiDAR KLHK 25 m (rujukan)": "LiDAR KLHK 25 m (reference)", "DEMNAS terkoreksi": "DEMNAS corrected",
                       "DeltaDTM terkoreksi (dipakai)": "DeltaDTM corrected (used)"}[k]) if EN else (lambda k: k)
    ref = arr["LiDAR KLHK 25 m (rujukan)"]
    vmin, vmax = np.nanpercentile(ref, 2), np.nanpercentile(ref, 98) + 2
    # transect: the row in the lower half of the window where every model has data along most of the line
    ok = np.all([np.isfinite(a) for a in arr.values()], axis=0).mean(axis=1)
    cand = [r for r in range(int(ny * .6), int(ny * .92)) if ok[r] >= .97 * ok[int(ny * .6):int(ny * .92)].max()]
    row = min(cand, key=lambda r: abs(r - ny * .75))
    fig = plt.figure(figsize=(10, 7.4))
    gs = fig.add_gridspec(3, 3, height_ratios=[1, 1, .78], hspace=.42, wspace=.06)
    order = ["DEMNAS asli", "DeltaDTM asli", "LiDAR KLHK 25 m (rujukan)", "DEMNAS terkoreksi", "DeltaDTM terkoreksi (dipakai)"]
    for k, lab in enumerate(order):
        ax = fig.add_subplot(gs[k // 3, k % 3])
        im = ax.imshow(arr[lab], cmap="terrain", vmin=vmin, vmax=vmax, extent=(0, 24, 0, 24), interpolation="nearest")
        ax.axhline(24 - row * RES / 1000, color=INK, lw=.8, ls="--")
        ax.set_title(show(lab), fontsize=9); ax.set_xticks([]); ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_visible(False)
    cax = fig.add_subplot(gs[1, 2])
    cax.set_axis_off()
    cb = fig.colorbar(im, ax=cax, orientation="horizontal", fraction=.12, pad=0, aspect=18, location="top")
    cb.set_label(tr("Elevasi (m)", "Elevation (m)")); cb.outline.set_visible(False)
    cax.text(0, .55, tr("Satu skala warna untuk semua peta.\nGaris putus-putus: lintasan pada grafik di bawah.\n"
                        "Jendela 24 × 24 km di KHG Mendahara–Batanghari, Jambi.",
                        "One colour scale for all maps.\nDashed line: transect in the chart below.\n"
                        "24 × 24 km window in KHG Mendahara–Batanghari, Jambi."),
             transform=cax.transAxes, fontsize=8, color=MUTED, va="top")
    ax = fig.add_subplot(gs[2, :])
    km = np.arange(nx) * RES / 1000
    sty = {"DEMNAS asli": ("#c58b4a", 1.0, "-"), "DeltaDTM asli": ("#9fb7c9", 1.0, "-"),
           "DEMNAS terkoreksi": (ORANGE, 1.6, "-"), "DeltaDTM terkoreksi (dipakai)": (TEAL, 2.0, "-"),
           "LiDAR KLHK 25 m (rujukan)": (INK, 1.6, "--")}
    for lab in ["DEMNAS asli", "DeltaDTM asli", "DEMNAS terkoreksi", "DeltaDTM terkoreksi (dipakai)", "LiDAR KLHK 25 m (rujukan)"]:
        c, lw, ls = sty[lab]
        ax.plot(km, arr[lab][row], color=c, lw=lw, ls=ls, label=show(lab))
    ax.set_xlabel(tr("Jarak sepanjang lintasan (km)", "Distance along the transect (km)"))
    ax.set_ylabel(tr("Elevasi (m)", "Elevation (m)"))
    ax.legend(frameon=False, fontsize=7.5, ncol=5, loc="upper center", bbox_to_anchor=(.5, -.42))
    ax.set_title(tr("Profil elevasi pada lintasan", "Elevation profile along the transect"), fontsize=9, pad=8)
    save(fig, "dem_banding")
    rmse = {lab: float(np.sqrt(np.nanmean((arr[lab][row] - ref[row]) ** 2))) for lab in order if lab != "LiDAR KLHK 25 m (rujukan)"}
    return {"rmse_lintasan_m": rmse}


# ------------------------------------------------------------------ estimated blocks along one canal of example 1
def fig_profil(d):
    import geopandas as gpd, rasterio, shapely
    from scipy.ndimage import uniform_filter, map_coordinates
    from rasterio.enums import Resampling
    _sys.path.insert(0, os.path.dirname(HERE))
    from sekat_estimate_place import cascade
    dtm = DEMDIR + "benchmark/04_processed/deltadtm/dtm_smooth.tif"
    est = gpd.read_file(GPKG, layer="sekat_perkiraan", where=f"khg_code='{EX1}'")
    units = gpd.read_file(GPKG, layer="sub_khg", where=f"khg_code='{EX1}'")
    can = gpd.read_file(GPKG, layer="kanal", where=f"khg_code='{EX1}' AND kelas_kanal IN ('Kanal Primer','Kanal Sekunder')")
    with rasterio.open(dtm) as ds:
        crs, aff, res_m, ny, nx = ds.crs, ds.transform, ds.res[0], ds.height, ds.width
        zfull = ds.read(1, masked=True).astype("float64").filled(np.nan)
        f = max(1, int(round(150.0 / res_m)))
        zc = ds.read(1, masked=True, out_shape=(max(1, ny // f), max(1, nx // f)), resampling=Resampling.average).astype("float64").filled(np.nan)
    est, units, can = est.to_crs(crs), units.to_crs(crs), can.to_crs(crs)
    kk = max(1, int(round(1000.0 / (f * res_m))))
    fin = np.isfinite(zc)
    zsm = uniform_filter(np.where(fin, zc, 0), kk, mode="nearest") / np.maximum(uniform_filter(fin.astype(float), kk, mode="nearest"), 1e-9)
    inv = ~aff
    best = None
    for uid in est.subkhg_id.unique():
        poly = units[units.unit_id.astype(str) == str(uid).split("_")[-1]]
        if poly.empty:
            poly = units[units.unit_id.astype(str) == str(uid)]
        if poly.empty:
            continue
        seg = gpd.clip(can, poly)
        for cls, g in seg.groupby("kelas_kanal"):
            u = shapely.unary_union(g.geometry.values)
            u = shapely.line_merge(u) if u.geom_type == "MultiLineString" else u
            for ln in [x for x in getattr(u, "geoms", [u]) if x.geom_type == "LineString"]:
                if not 6000 < ln.length < 16000:
                    continue
                near = est[est.distance(ln) < 20]
                if best is None or len(near) > best[0]:
                    best = (len(near), ln, cls, uid)
    _, ln, cls, uid = best
    dist = np.arange(0, ln.length, res_m)
    pts = shapely.line_interpolate_point(ln, dist)
    cf, rf = inv * (shapely.get_x(pts), shapely.get_y(pts))
    zraw = map_coordinates(np.where(np.isfinite(zfull), zfull, np.nanmean(zfull)), [np.asarray(rf) - .5, np.asarray(cf) - .5], order=1)
    zs = map_coordinates(zsm, [np.asarray(rf) * zc.shape[0] / ny - .5, np.asarray(cf) * zc.shape[1] / nx - .5], order=1, mode="nearest")
    if zs[0] > zs[-1]:
        zs, zraw = zs[::-1], zraw[::-1]
    idx, why = cascade(zs, res_m, 0.4, 50, 2000, [])
    idx, why = np.asarray(idx, int), np.asarray(why)
    km = dist / 1000
    fig, ax = plt.subplots(figsize=(10, 3.9))
    lo, hi = math.floor(np.nanmin(zs) / .4) * .4, math.ceil(np.nanmax(zs) / .4) * .4
    for c in np.arange(lo, hi + .01, .4):
        ax.axhline(c, color="#c9a227", lw=.7, ls=(0, (4, 3)), zorder=1)
        ax.text(km[-1] * 1.005, c, f"{idn(c, 1)} m", fontsize=7, color="#9a7b12", va="center")
    ax.plot(km, zraw, color="#8fb3d9", lw=.9, zorder=2, label=tr("Muka tanah dari DTM (sel 30 m)", "Ground surface from the DTM (30 m cells)"))
    ax.plot(km, zs, color=INK, lw=2.2, zorder=3, label=tr("Muka tanah dirata-ratakan 1 km (dipakai aturan)",
                                                          "Ground surface averaged over 1 km (used by the rule)"))
    ax.plot([], [], color="#c9a227", lw=.8, ls=(0, (4, 3)), label=tr("Garis kontur setiap 0,4 m", "Contour every 0.4 m"))
    ax.scatter([0], [zs[0]], marker="v", s=80, color=RED, edgecolor="white", lw=.6, zorder=5,
               label=tr("Sekat outlet (ujung hilir)", "Outlet block (downstream end)"))
    c_ = idx[why == "contour"]
    m_ = idx[why == "max_spacing"]
    ax.scatter(km[c_], zs[c_], marker="v", s=80, color=ORANGE, edgecolor="white", lw=.6, zorder=5,
               label=tr("Sekat: muka tanah melintasi kontur 0,4 m", "Block: ground crosses a 0.4 m contour"))
    if len(m_):
        ax.scatter(km[m_], zs[m_], marker="v", s=80, color="#f7c08a", edgecolor=ORANGE, lw=.8, zorder=5,
                   label=tr("Sekat: 2 km tanpa melintasi kontur", "Block: 2 km without crossing a contour"))
    ax.set_xlabel(tr("Jarak sepanjang kanal dari ujung hilir (km)", "Distance along the canal from the downstream end (km)"))
    ax.set_ylabel(tr("Elevasi (m)", "Elevation (m)"))
    cls_ = cls.lower().replace("kanal ", "")
    cls_ = {"primer": "primary", "sekunder": "secondary", "tersier": "tertiary"}.get(cls_, cls_) if EN else cls_
    ax.set_title(tr(f"Sekat perkiraan pada satu kanal {cls_} ({idn(ln.length / 1000, 1)} km), KHG {d[d.code == EX1]['Nama KHG'].iloc[0]}",
                    f"Estimated blocks on one {cls_} canal ({idn(ln.length / 1000, 1)} km), KHG {d[d.code == EX1]['Nama KHG'].iloc[0]}"))
    ax.set_xlim(0, km[-1])
    ax.set_ylim(min(np.nanpercentile(zraw, 1), zs.min()) - .25, max(np.nanpercentile(zraw, 99.5), zs.max()) + .9)
    ax.legend(loc="upper left", frameon=False, fontsize=7.8, ncol=2)
    save(fig, "profil_kaskade")
    return {"panjang_km": ln.length / 1000, "n_sekat": len(idx) + 1, "n_kontur": int(len(c_)), "n_maks": int(len(m_)),
            "kelas": cls, "naik_m": float(zs.max() - zs[0])}


# ------------------------------------------------------------------ computed blocks: canal rise and the 90 % selection
RUN1 = R + "reprice/15.05-07-10.01_mendahara_batanghari/05_pump/deltadtm/"
if os.path.exists(R + "rerun_outside/15.05-07-10.01_mendahara_batanghari/05_pump/deltadtm/run_report.json"):   # the canonical run since 7 Dec
    RUN1 = R + "rerun_outside/15.05-07-10.01_mendahara_batanghari/05_pump/deltadtm/"


def fig_terhitung():
    """From the example-1 run itself (05_pump/deltadtm): head-rule blocks, their canal-rise gain and the 90 % selection
    (layers sekat_proposed = kept, sekat_low_benefit = dropped, canal_profiles = land along each canal, run_report.json)."""
    import pyogrio
    g = RUN1 + "mendahara_batanghari.gpkg"
    rr = json.load(open(RUN1 + "run_report.json", encoding="utf-8"))
    kept = pyogrio.read_dataframe(g, layer="sekat_proposed", read_geometry=False)
    low = pyogrio.read_dataframe(g, layer="sekat_low_benefit", read_geometry=False)
    allb = pd.concat([kept.assign(kept=True), low.assign(kept=False)]).sort_values("benefit_rank")
    drop = float(rr["config"]["sekat"]["balance_drawdown_m"]); dA = float(rr["config"]["sekat"]["dA_m"])
    # the canal with the most head-rule blocks, both kept and dropped
    cnt = allb.groupby("canal_id").agg(n=("kept", "size"), k=("kept", "sum"))
    cnt = cnt[(cnt.k >= 2) & (cnt.n - cnt.k >= 1)].sort_values("n", ascending=False)
    cid = cnt.index[0]
    prof = pyogrio.read_dataframe(g, layer="canal_profiles", read_geometry=False, where=f"canal_id='{cid}'").sort_values("station_m")
    s, z = prof.station_m.to_numpy(), prof.z_land_m.to_numpy()
    b = allb[allb.canal_id == cid]
    # downstream = the lower end; each block holds water at (its land level - dA) and raises the lower canal stations
    # upstream of it, never above the land (the canal-rise rule of the balance step; this canal only, for illustration)
    up_is_plus = z[: max(3, len(z) // 20)].mean() < z[-max(3, len(z) // 20):].mean()
    base = z - drop

    def level(blocks):
        lv = base.copy()
        for _, bb in blocks.iterrows():
            crest = bb.z_land_m - dA
            m = (s >= bb.chainage_m) if up_is_plus else (s <= bb.chainage_m)
            lv = np.where(m & (lv < crest), np.minimum(crest, z), lv)
        return lv
    lv_k, lv_all = level(b[b.kept]), level(b)
    x = (s - s.min()) / 1000 if up_is_plus else (s.max() - s) / 1000
    o = np.argsort(x)
    x, z, base, lv_k, lv_all = x[o], z[o], base[o], lv_k[o], lv_all[o]
    pos = lambda c: ((c - s.min()) if up_is_plus else (s.max() - c)) / 1000
    fig = plt.figure(figsize=(10, 6.6))
    gs = fig.add_gridspec(2, 1, height_ratios=[1.15, 1], hspace=.42)
    ax = fig.add_subplot(gs[0])
    ax.fill_between(x, base, lv_k, where=lv_k > base + 1e-3, color="#5fb6e3", alpha=.55, lw=0, zorder=2,
                    label=tr("Kenaikan muka air kanal oleh sekat terpilih", "Canal water-level rise from the selected blocks"))
    ax.fill_between(x, lv_k, lv_all, where=lv_all > lv_k + 1e-3, color="#bfe3f5", alpha=.9, lw=0, zorder=2,
                    label=tr("Tambahan bila semua sekat dibangun", "Additional rise if every candidate were built"))
    ax.plot(x, z, color="#6b4f2a", lw=2, zorder=3, label=tr("Muka tanah di tepi kanal", "Ground surface at the canal bank"))
    ax.plot(x, base, color="#2b6cb0", lw=1, ls="--", zorder=3,
            label=tr(f"Muka air kanal musim kemarau tanpa sekat ({idn(drop, 1)} m di bawah tanah)",
                     f"Dry-season canal level without blocks ({idn(drop, 1)} m below ground)"))
    bk, bl = b[b.kept], b[~b.kept]
    ax.scatter(pos(bk.chainage_m), bk.z_land_m, marker="^", s=90, color=RED, edgecolor="white", lw=.6, zorder=5,
               label=tr("Sekat terpilih", "Selected block"))
    ax.scatter(pos(bl.chainage_m), bl.z_land_m, marker="^", s=80, facecolor="white", edgecolor=GREY, lw=1.2, zorder=5,
               label=tr("Sekat usulan yang tidak dipilih (manfaat kecil)", "Candidate not selected (small benefit)"))
    ax.set_xlim(0, x.max()); ax.set_ylim(np.nanmin(base) - .3, np.nanmax(z) + .9)
    ax.set_xlabel(tr("Jarak sepanjang kanal dari ujung hilir (km)", "Distance along the canal from the downstream end (km)"))
    ax.set_ylabel(tr("Elevasi (m)", "Elevation (m)"))
    ax.set_title(tr(f"A. Kenaikan muka air pada satu kanal ({idn((s.max() - s.min()) / 1000, 1)} km)",
                    f"A. Water-level rise along one canal ({idn((s.max() - s.min()) / 1000, 1)} km)"))
    ax.legend(loc="upper left", frameon=False, fontsize=7.6, ncol=2)
    ax2 = fig.add_subplot(gs[1])
    n = np.arange(1, len(allb) + 1)
    ax2.bar(n, allb.gain_m2 / 1000, color=np.where(allb.kept, RED, "#c9c9c9"), width=1.0, lw=0)
    ax2.set_ylabel(tr("Tambahan kenaikan per sekat\n(ribu m², kenaikan × panjang)", "Added rise per block\n(thousand m², rise × length)"),
                   fontsize=8)
    ax3 = ax2.twinx()
    ax3.plot(n, allb.cum_share * 100, color=INK, lw=1.8)
    nk = int(allb.kept.sum())
    ax3.axhline(90, color=MUTED, ls="--", lw=.8); ax3.axvline(nk + .5, color=MUTED, ls="--", lw=.8)
    sk = idn(100 * rr['sekat_balance']['share_kept'])
    ax3.text(nk + 3, 60, tr(f"{nk} sekat terpilih memberi\n{sk}% kenaikan dari\n{len(allb)} sekat usulan",
                            f"{nk} selected blocks give\n{sk}% of the rise of\n{len(allb)} candidates"), fontsize=8.5, color=INK)
    ax3.set_ylim(0, 105); ax3.set_ylabel(tr("Kumulatif (% kenaikan total)", "Cumulative (% of total rise)"), fontsize=8)
    ax3.spines["right"].set_visible(True)
    ax2.set_xlim(0, len(allb) + 1)
    ax2.set_xlabel(tr("Sekat usulan, diurutkan dari tambahan kenaikan terbesar", "Candidate blocks, ordered by largest added rise"))
    ax2.set_title(tr("B. Memilih sekat: diurutkan menurut tambahan kenaikan muka air, berhenti pada 90%",
                     "B. Selecting blocks: ordered by added water-level rise, stopping at 90%"))
    save(fig, "sekat_terhitung")
    opt = pyogrio.read_dataframe(g, layer="qa_optimisation", read_geometry=False)
    best = opt.sort_values("benefit", ascending=False).iloc[0]
    return {"canal_id": cid, "usulan": len(allb), "terpilih": nk, "share_kept": rr["sekat_balance"]["share_kept"],
            "rise_all_m2": rr["sekat_balance"]["rise_m2_all"], "rise_kept_m2": rr["sekat_balance"]["rise_m2_kept"],
            "eksisting": int(rr["counts"]["7"]["existing"]), "subkhg": int(rr["counts"]["1"]["subkhg_selected"]),
            "opt_n": int(best.blocks), "opt_method": best.method, "opt_vs_random": float(best.benefit_vs_random),
            "opt_share": float(best.benefit / rr["sekat_balance"]["rise_m2_kept"])}


# ------------------------------------------------------------------ example maps
def fig_contoh(d, code, name, figsize=(10, 7.2)):
    import geopandas as gpd
    w = f"khg_code='{code}'"
    khg = gpd.read_file(GPKG, layer="khg_337", where=w)
    utm = khg.estimate_utm_crs()
    khg = khg.to_crs(utm)
    units = gpd.read_file(GPKG, layer="sub_khg", where=w).to_crs(utm)
    can = gpd.read_file(GPKG, layer="kanal", where=w).to_crs(utm)
    t = gpd.read_file(GPKG, layer="sekat_terhitung", where=w).to_crs(utm)
    p = gpd.read_file(GPKG, layer="sekat_perkiraan", where=w).to_crs(utm)
    e = gpd.read_file(GPKG, layer="sekat_eksisting", where=w).to_crs(utm)
    fig = plt.figure(figsize=figsize)
    gsm = fig.add_gridspec(1, 2, width_ratios=[1, .27], wspace=.02)
    ax, lax = fig.add_subplot(gsm[0]), fig.add_subplot(gsm[1])
    lax.set_axis_off()
    cls_col = {"tinggi": "#f3b47f", "sedang": "#fbe0c4", "rendah": "#f6f7f6"}
    kel = units.kelas.astype(str).str.lower().str.split(": ").str[-1]
    for c, col in cls_col.items():
        sel = units[kel == c]
        if len(sel):
            sel.plot(ax=ax, color=col, edgecolor="#c9d1ce", lw=.6, zorder=1)
    rest = units[~kel.isin(cls_col)]
    if len(rest):
        rest.plot(ax=ax, color="#f6f7f6", edgecolor="#c9d1ce", lw=.6, zorder=1)
    dr = units[units.desain_rinci.astype(str).isin(["ya", "True", "1"])]
    if len(dr):          # outline drawn under the canals and blocks
        dr.boundary.plot(ax=ax, color=TEAL_D, lw=1.6, zorder=2)
    for k_, lw, col in (("Kanal Tersier", .25, "#c4cbc8"), ("Kanal Sekunder", .6, "#6f8f99"), ("Kanal Primer", 1.1, "#2f5866")):
        sel = can[can.kelas_kanal == k_]
        if len(sel):
            sel.plot(ax=ax, color=col, lw=lw, zorder=3)
    khg.boundary.plot(ax=ax, color=INK, lw=1, zorder=4)
    if len(e):
        e.plot(ax=ax, marker="s", markersize=8, color=GREY, edgecolor="white", lw=.3, zorder=10)
    if len(p):
        p.plot(ax=ax, marker="o", markersize=16, color=ORANGE, edgecolor="white", lw=.4, zorder=11)
    if len(t):
        t.plot(ax=ax, marker="^", markersize=40, color=RED, edgecolor="white", lw=.5, zorder=12)
    ax.set_axis_off()
    x0, x1 = ax.get_xlim(); y0, y1 = ax.get_ylim()
    L = 10 ** math.floor(math.log10((x1 - x0) / 5))
    L = L * (2 if (x1 - x0) / L > 12 else 1)
    ax.plot([x0 + (x1 - x0) * .03, x0 + (x1 - x0) * .03 + L], [y0 + (y1 - y0) * .03] * 2, color=INK, lw=2.5, zorder=13)
    ax.text(x0 + (x1 - x0) * .03 + L / 2, y0 + (y1 - y0) * .045, f"{idn(L / 1000)} km", ha="center", fontsize=8)
    ax.annotate(tr("U", "N"), xy=(x1 - (x1 - x0) * .03, y1 - (y1 - y0) * .03), xytext=(x1 - (x1 - x0) * .03, y1 - (y1 - y0) * .11),
                ha="center", fontsize=9, fontweight="bold", arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.2))
    groups = [
        (tr("Sekat", "Canal blocks"),
         [Line2D([], [], marker="^", ls="", color=RED, markersize=8, label=tr(f"Sekat terhitung ({len(t)})", f"Computed blocks ({len(t)})")),
          Line2D([], [], marker="o", ls="", color=ORANGE, markersize=6, label=tr(f"Sekat perkiraan ({len(p)})", f"Estimated blocks ({len(p)})")),
          Line2D([], [], marker="s", ls="", color=GREY, markersize=5, label=tr(f"Sekat yang sudah ada ({len(e)})", f"Existing blocks ({len(e)})"))]),
        (tr("Kanal", "Canals"), [Line2D([], [], color="#2f5866", lw=1.4, label=tr("Primer", "Primary")),
                                 Line2D([], [], color="#6f8f99", lw=.9, label=tr("Sekunder", "Secondary")),
                                 Line2D([], [], color="#c4cbc8", lw=.9, label=tr("Tersier", "Tertiary"))]),
        (tr("Prioritas sub-KHG", "Sub-KHG priority"),
         [Patch(color=cls_col["tinggi"], label=tr("Tinggi", "High")), Patch(color=cls_col["sedang"], label=tr("Sedang", "Medium")),
          Patch(facecolor=cls_col["rendah"], edgecolor="#c9d1ce", label=tr("Rendah", "Low")),
          Line2D([], [], color=TEAL_D, lw=1.6, label=tr("Didesain rinci (garis tepi)", "Detailed design (outline)"))]),
    ]
    yy = .97
    for title, hs in groups:
        lg = lax.legend(handles=hs, title=title, loc="upper left", bbox_to_anchor=(0, yy), frameon=False, fontsize=8.3,
                        title_fontsize=8.8, alignment="left", borderaxespad=0)
        lg.get_title().set_fontweight("semibold")
        lax.add_artist(lg)
        yy -= .075 + .045 * len(hs)
    save(fig, name)
    return {"n_sub": len(units), "n_rinci": len(dr), "eksisting": len(e)}


# ------------------------------------------------------------------ budget components
OUTSIDE_STD = ("biaya_revegetasi_miliar", "biaya_pompa_miliar")      # not in Perdirjen PPKL P.16/2022: labelled wherever totalled


def fig_anggaran(d):
    k1 = d[d.kat_id == "1"]
    comp = [(tr("Penimbunan kanal", "Canal infill"), "biaya_penimbunan_miliar", "#5b6b66"),
            (tr("Sekat perkiraan", "Estimated blocks"), "biaya_sekat_perkiraan_miliar", ORANGE),
            (tr("Revegetasi", "Revegetation"), "biaya_revegetasi_miliar", "#27a06b"),
            (tr("Sekat terhitung", "Computed blocks"), "biaya_sekat_terhitung_miliar", RED),
            (tr("Sumur bor", "Deep wells"), "biaya_sumur_bor_miliar", "#3b8ff0"), (tr("Pompa", "Pumps"), "biaya_pompa_miliar", "#9b59b6")]
    v = [k1[c].sum() / 1000 for _, c, _ in comp]
    tot = sum(v)
    fig, ax = plt.subplots(figsize=(10, 3.2))
    y = np.arange(len(comp))[::-1]
    out = [c in OUTSIDE_STD for _, c, _ in comp]
    bars = ax.barh(y, v, color=[c for *_, c in comp], height=.62)
    for b_, o in zip(bars, out):
        if o:
            b_.set_hatch("////"); b_.set_edgecolor("white"); b_.set_linewidth(0)
    for yi, vi, o in zip(y, v, out):
        amt = (tr(f"Rp {idn(vi, 2)} T", f"IDR {idn(vi, 2)} trillion") if vi >= .01 else
               tr(f"Rp {idn(vi * 1000, 1)} miliar", f"IDR {idn(vi * 1000, 1)} billion"))
        ax.text(vi + tot * .01, yi, f"{amt}  ({idn(100 * vi / tot)}%)"
                + (tr("  · estimasi tambahan, di luar standar", "  · outside the cost standard") if o else ""),
                va="center", fontsize=8.5, color=INK, fontweight="semibold" if o else "normal")
    ax.set_yticks(y, [n for n, *_ in comp]); ax.set_xlim(0, max(v) * 1.35)
    ax.set_xlabel(tr("Rp triliun (nilai tengah)", "IDR trillion (middle value)"))
    lo, hi = idn(k1.anggaran_low_miliar.sum() / 1000, 1), idn(k1.anggaran_high_miliar.sum() / 1000, 1)
    ax.set_title(tr(f"Anggaran {len(k1)} KHG menurut komponen: Rp {idn(tot, 2)} T (rentang Rp {lo}–{hi} T)",
                    f"Budget of {len(k1)} KHG by component: IDR {idn(tot, 2)} trillion (range IDR {lo}–{hi} trillion)"))
    ax.spines["left"].set_visible(False); ax.tick_params(axis="y", length=0)
    save(fig, "anggaran_komponen")


# ------------------------------------------------------------------ national type A-E
def fig_tipe(d):
    k1 = d[d.kat_id == "1"]
    ts = [t for t in TYPE if (d.tipe_nasional == t).any()]
    fig, (a1, a2, a3) = plt.subplots(1, 3, figsize=(10, 2.9))
    for ax, vals, lab, fmt in ((a1, [(d.tipe_nasional == t).sum() for t in ts], tr("Jumlah KHG", "Number of KHG"), lambda v: idn(v)),
                               (a2, [k1[k1.tipe_nasional == t][["sekat_terhitung", "sekat_perkiraan"]].sum().sum() for t in ts],
                                tr("Sekat (terhitung + perkiraan)", "Blocks (computed + estimated)"), lambda v: idn(v)),
                               (a3, [k1[k1.tipe_nasional == t].anggaran_miliar.sum() / 1000 for t in ts],
                                tr("Anggaran (Rp triliun)*", "Budget (IDR trillion)*"), lambda v: idn(v, 1))):
        b = ax.bar([f"{t}" for t in ts], vals, color=[TYPE[t] for t in ts], width=.65)
        for bb, v in zip(b, vals):
            ax.text(bb.get_x() + bb.get_width() / 2, v + max(vals) * .02, fmt(v), ha="center", fontsize=8.5)
        ax.set_title(lab, fontsize=9.5); ax.set_yticks([]); ax.spines["left"].set_visible(False)
        ax.set_ylim(0, max(vals) * 1.15)
    fig.legend(handles=[Patch(color=TYPE[t], label=f"{t}: {TYPE_NAME[t]}") for t in ts], loc="lower center", ncol=5, frameon=False,
               fontsize=8, bbox_to_anchor=(.5, -.08))
    fig.text(.99, -.13, tr("* termasuk revegetasi dan pompa: estimasi tambahan, di luar standar",
                           "* includes revegetation and pumps, outside the cost standard"), ha="right", fontsize=7.5, color=MUTED)
    fig.tight_layout(rect=(0, .06, 1, 1))
    save(fig, "tipe_nasional")


# ------------------------------------------------------------------ climatic water balance per sub-KHG (example 1)
# the team's own Mendahara run with MOD16 as the central ET (the recap's run of this KHG has WaPOR only; see et_sources)
NERACA1 = WS + "_khg/15.05-07-10.01_mendahara_batanghari/03_neraca/deltadtm/runs/balance/neraca_map.gpkg"


def et_sources(d):
    """Which evapotranspiration product was central in the water balance of each finished KHG run (neraca_balance.md)."""
    import re, zipfile, collections
    cnt = collections.Counter()
    for _, x in d[d.kat_id.isin(["1", "2"])].iterrows():
        p_, dem, txt = str(x.src_path).replace("\\", "/"), x.pump_dem, ""
        rel = f"03_neraca/{dem}/runs/balance/neraca_balance.md"
        try:
            if p_.endswith(".zip"):
                z = zipfile.ZipFile(p_)
                nm = [a for a in z.namelist() if a.endswith(rel)]
                txt = z.read(nm[0]).decode("utf-8", "replace") if nm else ""
            elif os.path.exists(p_.rstrip("/") + "/" + rel):
                txt = open(p_.rstrip("/") + "/" + rel, encoding="utf-8").read()
        except Exception:
            txt = ""
        m = re.search(r"central: (\w+)", txt)
        cnt[m.group(1) if m else "tidak diketahui"] += 1
    return dict(cnt)
BULAN3_ID = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
BULAN3 = (["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"] if EN else BULAN3_ID)


def fig_neraca(C=0.12):
    """A: the terms of the balance for one sub-KHG, mean month 2018-2025. P is recovered from the run's own outputs:
    P - ET (p_minus_et_mean_mm) and NA (u_wb_mean) with NA = P(1-I)(1-C) - ET give P = ((P-ET) - NA) / (1 - (1-I)(1-C)).
    B: monthly balance per sub-KHG (wb_m01..wb_m12). C: deficit months per year per sub-KHG."""
    import geopandas as gpd
    u = gpd.read_file(NERACA1, layer="neraca_units")
    u = u[u.n_years > 0].copy()
    mcols = [f"wb_m{m:02d}" for m in range(1, 13)]
    ex = u.sort_values("u_deficit_months", ascending=False).iloc[len(u) // 2]       # a typical unit
    I, NA, PmE = float(ex.interception_share), float(ex.u_wb_mean), float(ex.p_minus_et_mean_mm)
    P = (PmE - NA) / (1 - (1 - I) * (1 - C))
    ET = P - PmE
    Ii, Rr = P * I, P * (1 - I) * C
    fig = plt.figure(figsize=(10, 7.2))
    gs = fig.add_gridspec(2, 2, width_ratios=[1, 1.15], height_ratios=[1, 1], hspace=.45, wspace=.28)
    # A waterfall
    ax = fig.add_subplot(gs[0, 0])
    steps = [(tr("Hujan\n(P)", "Rainfall\n(P)"), P, "#3b8ff0"), (tr("Intersepsi\n(P × I)", "Interception\n(P × I)"), -Ii, "#7cc4b8"),
             (tr("Limpasan\n(× C)", "Runoff\n(× C)"), -Rr, "#9fb7c9"),
             (tr("Evapo-\ntranspirasi", "Evapo-\ntranspiration"), -ET, ORANGE)]
    lvl = 0
    for i, (lab, v, col) in enumerate(steps):
        bottom = lvl if v > 0 else lvl + v
        ax.bar(i, abs(v), bottom=bottom, color=col, width=.62)
        ax.text(i, lvl + v + (5 if v > 0 else -5), ("" if v > 0 else "−") + idn(abs(v)), ha="center",
                va="bottom" if v > 0 else "top", fontsize=8.5)
        lvl += v
    ax.bar(4, NA, color=TEAL, width=.62); ax.text(4, NA + 5, idn(NA), ha="center", va="bottom", fontsize=8.5, fontweight="semibold")
    ax.set_xticks(range(5), [x[0] for x in steps] + [tr("Neraca\n(NA)", "Balance\n(NA)")], fontsize=7.8)
    ax.set_ylabel(tr("mm per bulan", "mm per month")); ax.set_ylim(0, P * 1.15)
    ax.set_title(tr(f"A. Suku-suku neraca, satu sub-KHG\n(rata-rata bulanan 2018–2025; I = {idn(100 * I)}%, C = {idn(C, 2)})",
                 f"A. Terms of the balance, one sub-KHG\n(monthly mean 2018–2025; I = {idn(100 * I)}%, C = {idn(C, 2)})"), fontsize=9)
    # C map
    axm = fig.add_subplot(gs[0, 1])
    uu = u.to_crs(u.estimate_utm_crs())
    vmin, vmax = np.floor(uu.u_deficit_months.min() * 4) / 4, np.ceil(uu.u_deficit_months.max() * 4) / 4
    uu.plot(ax=axm, column="u_deficit_months", cmap="YlOrRd", vmin=vmin, vmax=vmax, edgecolor="white", lw=.4,
            legend=True, legend_kwds={"label": tr("Bulan defisit per tahun", "Deficit months per year"), "shrink": .75})
    uu[uu.unit_id == ex.unit_id].boundary.plot(ax=axm, color=INK, lw=1.6)
    axm.set_axis_off()
    axm.set_title(tr("B. Rata-rata bulan defisit per tahun, tiap sub-KHG\n(garis hitam: sub-KHG pada panel A)",
                  "B. Mean deficit months per year, each sub-KHG\n(black outline: the sub-KHG in panel A)"), fontsize=9)
    # B calendar
    ax2 = fig.add_subplot(gs[1, :])
    x = np.arange(12)
    for _, r in u.iterrows():
        ax2.plot(x, r[mcols].astype(float).values, color="#c4cbc8", lw=.7, zorder=1)
    mean = u[mcols].astype(float).mean().values
    ax2.plot(x, r[mcols].astype(float).values * np.nan, color="#c4cbc8", lw=.7, label=tr("Tiap sub-KHG", "Each sub-KHG"))
    ax2.plot(x, mean, color=TEAL_D, lw=2.4, zorder=3, label=tr("Rata-rata KHG", "KHG mean"))
    ax2.plot(x, ex[mcols].astype(float).values, color=INK, lw=1.3, ls="--", zorder=3, label=tr("Sub-KHG pada panel A", "Sub-KHG in panel A"))
    ax2.axhline(0, color=INK, lw=.8)
    ax2.fill_between(x, np.minimum(mean, 0), 0, color=RED, alpha=.25, lw=0, zorder=2, label=tr("Bulan defisit (NA < 0)", "Deficit month (NA < 0)"))
    ax2.set_xticks(x, BULAN3); ax2.set_ylabel(tr("Neraca (mm per bulan)", "Balance (mm per month)"))
    ax2.legend(frameon=False, fontsize=8, ncol=4, loc="upper center")
    ax2.set_title(tr("C. Kalender neraca air bulanan, rata-rata 2018–2025", "C. Monthly water balance calendar, mean 2018–2025"), fontsize=9)
    save(fig, "neraca_iklim")
    dm = [BULAN3_ID[i] for i in range(12) if mean[i] < 0]
    return {"P": P, "I": I, "ET": ET, "NA": NA, "int_mm": Ii, "runoff_mm": Rr, "n_sub": len(u), "bulan_defisit": dm,
            "defisit_min": float(u.u_deficit_months.min()), "defisit_max": float(u.u_deficit_months.max())}


if __name__ == "__main__" and EN:          # the slide and report figures; numbers stay in figures/angka.json
    d = load()
    fig_peta_nasional(d)
    fig_dem()
    fig_neraca()
    fig_profil(d)
    fig_terhitung()
    fig_contoh(d, EX1, "contoh_mendahara")
    fig_contoh(d, EX2, "contoh_kumai", figsize=(10, 6.2))
    fig_anggaran(d)
    fig_tipe(d)
elif __name__ == "__main__":
    d = load()
    n = numbers(d)
    fig_peta_nasional(d)
    n["dem"] = {**n.get("dem", {}), **fig_dem()}
    n["neraca"] = fig_neraca()
    n["profil"] = fig_profil(d)
    n["terhitung"] = fig_terhitung()
    n["contoh1"] = fig_contoh(d, EX1, "contoh_mendahara")
    n["contoh2"] = fig_contoh(d, EX2, "contoh_kumai", figsize=(10, 6.2))
    fig_anggaran(d)
    fig_tipe(d)
    json.dump(n, open(os.path.join(OUT, "angka.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=float)
    print("angka.json written")
