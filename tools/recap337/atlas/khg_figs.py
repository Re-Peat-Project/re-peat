"""Figures and facts of one KHG profile (4 pages: overview, rewetting, revegetation, revitalisation).

    python khg_figs.py CODE [CODE ...] [--workers 3]

Writes <OUT>/khg/<code>/: facts.json, map_overview.jpg, map_r1.jpg, map_r2.jpg, map_r3.jpg, locator.png and the charts
(*.svg). Reads the 20261207 deliverables (KLH GeoPackage, R3 village file, recap pickle and budget items) and the national
layers in _data (PPEG land cover and damage, burned area 2015-2026, WorldPop 2020, forest estate, licences, roads, rivers).
The satellite basemap comes from basemap.py (run it first).
"""
import json, math, os, sys
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (DATA, GPKG, R, R3CSV, R3XLSX, HOLDERS, OUT, INK, MUTED, RULE, LIGHT, TEAL, R1C, R2C, R3C,  # noqa: E402
                    R1L, R2L, R3L, ORANGE, RED, setup_mpl, khg_geom, khg_row, fmt)
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

PPEG = DATA + "ALL_Analysis_Integrasi_Tematik__PPEG_Indonesia__April_2026.gpkg"
LIC = DATA + "landstatus/ALL_Updade__IZIN_USAHA__PBPH_Perkebunan_HTRKM_Tambang__2025.gpkg"
KWS = DATA + "landstatus/KWSHUTAN_AR_250K_2023_Transcripted.gpkg"
POP = DATA + "population/idn_ppp_2020_1km_Aggregated_UNadj.tif"
EA = "EPSG:6933"
YEARS = list(range(2015, 2026))
ELNINO = {2015, 2019, 2023}

INTERV = {  # sub-KHG intervention: label, colour, R
    "close_canals": ("Close or backfill canals", "#7b6bb0", 1), "block": ("Canal blocks", "#3d8fc6", 1),
    "block_water": ("Blocks and water supply", "#1f5f8b", 1), "block_wells": ("Blocks and deep wells", "#5fb2c9", 1),
    "revegetate_fire": ("Revegetation and fire readiness", "#5aa469", 2), "maintain": ("Maintain and monitor", "#c9c4b5", 0)}
LC = [("Forest", lambda s: s.startswith("Hutan") and s != "Hutan Tanaman", "#3f7d4e"),
      ("Shrub, open or swamp", lambda s: s in {"Semak Belukar Rawa", "Semak Belukar", "Lahan Terbuka", "Rawa", "Savana/ Padang Rumput",
                                               "Savana/Padang Rumput"}, "#e5c35c"),
      ("Plantation", lambda s: s in ("Perkebunan", "Hutan Tanaman"), "#a45ba0"),
      ("Farmland", lambda s: s.startswith("Pertanian") or s == "Sawah", "#d99a6c"),
      ("Settlement", lambda s: s == "Permukiman", "#6d6d6d"), ("Water", lambda s: s == "Tubuh Air", "#8fb8d8")]
SKEG = [("Not damaged", "Tidak Rusak", "#cfe3d4"), ("Light", "Rusak Ringan", "#f2c57c"), ("Moderate", "Rusak Sedang", "#e8863a"),
        ("Heavy", "Rusak Berat", "#c0392b"), ("Very heavy", "Rusak Sangat Berat", "#7b1c12")]
BURN = [("Once", 1, "#f9c784"), ("Twice", 2, "#f08a4b"), ("3 times", 3, "#d1495b"), ("4+", 4, "#7e1f2e")]
KWSC = [("Conservation", ("Suaka", "Taman", "Cagar"), "#2f7d5b"), ("Protection forest", ("Hutan Lindung",), "#7fb28f"),
        ("Production forest", ("Hutan Produksi Tetap", "Hutan Produksi Terbatas"), "#c9d89b"),
        ("Convertible (HPK)", ("Hutan Produksi yang dapat di Konversi",), "#ead9a4"),
        ("Other land use (APL)", ("Areal Penggunaan Lain",), "#f4efe6")]
R3G = [("A", "Villages in rewetting areas", R1C), ("B", "Villages in revegetation areas", R2C), ("C", "Villages in maintained areas", "#b9b2a0")]
R1_ITEMS = [("sekat_terhitung", "Computed blocks", ("sekat_standard", "sekat_tertiary", "sekat_primary", "sekat_reinforced"), "#1f4e79"),
            ("sekat_perkiraan", "Estimated blocks", ("sekat_ipg_estimate", "sekat_ipg_estimate_primary"), "#4f8fc0"),
            ("penimbunan", "Canal infill", ("canal_infill_segments", "canal_closure_km"), "#8fb9dc"),
            ("sumur_bor", "Deep wells", ("deep_wells",), "#b9d6ec"), ("pompa", "Pumps and fuel", ("pump_units", "pump_fuel_l"), "#dfeaf3")]


# ------------------------------------------------------------------------------------------------------------- data
def read(path, bbox, **kw):
    import pyogrio
    try:
        return pyogrio.read_dataframe(path, bbox=bbox, **kw)
    except Exception:  # noqa: BLE001
        return None


def kl(layer, code, **kw):
    import pyogrio
    return pyogrio.read_dataframe(GPKG, layer=layer, where=f"khg_code = '{code}'", **kw)


def clip_area(g, geom, by=None):
    """Area (ha) of the polygons of g inside geom, optionally grouped by column `by` (equal-area CRS)."""
    import geopandas as gpd, shapely
    if g is None or not len(g):
        return pd.Series(dtype=float) if by else 0.0
    g = g[g.intersects(geom)].copy()
    edge = ~g.within(geom)
    g.loc[edge, "geometry"] = shapely.intersection(shapely.make_valid(g.loc[edge].geometry.values), geom)
    a = gpd.GeoSeries(g.geometry, crs=4326).to_crs(EA).area / 1e4
    return a.groupby(g[by].values).sum() if by else float(a.sum())


def lc_class(s):
    s = s if isinstance(s, str) else ""
    for name, f, _ in LC:
        if f(s):
            return name
    return "Other"


def kws_class(s):
    s = s if isinstance(s, str) else ""
    for name, keys, _ in KWSC:
        if any(k in s for k in keys):
            return name
    return None


def load(code):
    import geopandas as gpd, shapely
    geom = khg_geom(code)
    x0, y0, x1, y1 = geom.bounds
    bb = (x0, y0, x1, y1)
    D = {"code": code, "geom": geom, "bbox": bb}
    for l in ("sub_khg", "kanal", "ruas_terbasahi", "kanal_timbun_kawasan", "sekat_terhitung", "sekat_perkiraan", "sekat_eksisting",
              "sekat_di_luar_khg", "pompa"):
        D[l] = kl(l, code)
    pp = read(PPEG, bb, columns=["LAHAN_GAMB", "PL_2022", "SKEG_2024"])
    if pp is not None and len(pp):
        pp = pp[shapely.contains_xy(geom, *shapely.get_coordinates(pp.geometry.representative_point()).T)].reset_index(drop=True)
    D["ppeg"] = pp
    D["burn"] = read(DATA + "burnt_area_2015_2026_Indonesia.gpkg", bb, columns=[f"BA_{y}" for y in YEARS] + ["BURN_FREQ"])
    D["rivers"] = read(DATA + "RBI_sungai.gpkg", bb, columns=[])
    rd = read(DATA + "Transportasi_Jalan_Detil.gpkg", bb, columns=["NAMA_UNSUR"])
    D["roads"] = rd[~rd.NAMA_UNSUR.fillna("").str.contains("Setapak|Pematang", case=False)] if rd is not None and len(rd) else rd
    D["kws"] = read(KWS, bb, columns=["Fungsi_KWS"])
    lic = read(LIC, bb, columns=["PERUSAHAAN", "IZIN_USAHA"])
    D["lic"] = lic[lic.IZIN_USAHA != "PPHKM"] if lic is not None and len(lic) else lic
    D["villages"] = gpd.read_file(R3CSV.replace(".csv", ".gpkg"), where=f"khg_code = '{code}'")
    D["villages_all"] = None
    if not len(D["villages"]):            # no R3 grouping (no intervention design): plain village boundaries for the map
        va = read(DATA + "batas_desa_indonesia_2023_KLH.gpkg", bb, columns=["DESA_2023"])
        if va is not None and len(va):
            a_in = clip_area(va.assign(_i=range(len(va))), geom, by="_i")
            D["villages_all"] = va.iloc[[int(i) for i, v in a_in.items() if v >= 5]]
    D["dmpg"] = read(DATA + "dpg/dmpg_villages_sitmat.gpkg", bb, layer="dmpg_villages", columns=["DESA"])
    return D


def pop_in(geom):
    """People inside the KHG from WorldPop 2020 (1 km cells weighted by the share of each cell inside)."""
    import rasterio
    from rasterio.features import rasterize
    from rasterio.windows import from_bounds as wfb
    x0, y0, x1, y1 = geom.bounds
    with rasterio.open(POP) as src:
        win = wfb(x0, y0, x1, y1, src.transform).round_offsets().round_lengths()
        a = src.read(1, window=win, boundless=True, fill_value=0).astype(float)
        tr = src.window_transform(win)
    a[a < 0] = 0
    # 10 x 10 subsampling of each cell for the share inside
    from affine import Affine
    k = 10
    m = rasterize([(geom, 1)], out_shape=(a.shape[0] * k, a.shape[1] * k), transform=tr * Affine.scale(1 / k), fill=0, dtype="uint8")
    share = m.reshape(a.shape[0], k, a.shape[1], k).mean(axis=(1, 3))
    return float((a * share).sum())


def facts(D, rec, items, r3cost, holders, longk):
    import shapely
    code, geom = D["code"], D["geom"]
    k = khg_row(code)
    r = rec.loc[code]
    sub = D["sub_khg"]
    f = {"code": code, "name": k.khg_nama, "province": k.provinsi, "area_ha": float(k.luas_ha), "category": r.kat_id,
         "category_reason": r.alasan if isinstance(r.alasan, str) else "", "type": k.nama_tipe, "type_id": k.tipe_nasional,
         "national_intervention": k.intervensi_nasional, "rank_urgency_337": None if pd.isna(k.peringkat_urgensi_337) else int(k.peringkat_urgensi_337),
         "n_sub_khg": int(len(sub)), "n_sub_khg_detailed": int(sub.sekat_analysed.fillna(False).astype(bool).sum()) if len(sub) else 0}
    pp = D["ppeg"]
    f["peat_ha"] = float(pp[pp.LAHAN_GAMB.eq("LAHAN GAMBUT")].to_crs(EA).area.sum() / 1e4) if pp is not None and len(pp) else None
    # forest estate split (kawasan_337KHG_long.csv)
    kk = longk[longk.khg_code == code].groupby("status").luas_ha.sum()
    f["kawasan_ha"] = {s: float(kk.get(s, 0.0)) for s in ("Kawasan hutan", "APL", "Lainnya")}
    # interventions (area by class)
    ia = sub.groupby("intervention").area_km2.sum() * 100 if len(sub) else pd.Series(dtype=float)
    f["intervention_ha"] = {c: float(ia.get(c, 0.0)) for c in INTERV}
    # ---- R1
    f["canal_km"] = {"Primary": float(k.kanal_primer_km or 0), "Secondary": float(k.kanal_sekunder_km or 0), "Tertiary": float(k.kanal_tersier_km or 0)}
    f["wetted_km"] = float(D["ruas_terbasahi"].length_m.sum() / 1000) if len(D["ruas_terbasahi"]) else 0.0
    # canals in the backfill (close_canals) sub-KHG, all classes, from the map layer; the budget prices one 50 m fill segment per
    # 500 m of primary and secondary canal (canal density x peat area), so its km basis is segments x 0.5 km
    f["infill_layer_km"] = float(D["kanal_timbun_kawasan"].panjang_m.sum() / 1000) if len(D["kanal_timbun_kawasan"]) else 0.0
    f["blocks"] = {"Existing": int(len(D["sekat_eksisting"])), "Computed": int(r.sekat_terhitung or 0) if r.kat_id == "1" else 0,
                   "Estimated": int(r.sekat_perkiraan or 0) if r.kat_id == "1" else 0}
    f["blocks_set_apart"] = int(len(D["sekat_di_luar_khg"]))
    f["pumps"] = int(len(D["pompa"]))
    it = items[items.code == code]
    qty = it.groupby("item").quantity.sum()
    f["deep_wells"] = float(qty.get("deep_wells", 0))
    f["infill_segments"] = float(qty.get("canal_infill_segments", 0))
    f["infill_km"] = f["infill_segments"] * .5
    f["revegetation_ha"] = float(qty.get("revegetation_ha", 0))
    det = sub[sub.sekat_analysed.fillna(False).astype(bool)] if len(sub) else sub
    f["held"] = [{"unit": str(u.unit_id), "held_m3": float(u.held_m3 or 0), "deficit_m3": float(u.deficit_m3 or 0)}
                 for u in det.itertuples() if pd.notna(u.deficit_m3) and u.deficit_m3 > 0]
    # budget by R (IDR bn, low/mid/high); category 1 only, as in the recap
    def grp(names):
        g = it[it.item.isin(names)]
        return [float(g.cost_low_idr.sum() / 1e9), float(g.cost_idr.sum() / 1e9), float(g.cost_high_idr.sum() / 1e9)]
    on = r.kat_id == "1"
    f["budget_r1"] = {key: (grp(names) if on else [0, 0, 0]) for key, _, names, _ in R1_ITEMS}
    f["budget_r2"] = {"revegetasi": grp(["revegetation_ha"]) if on else [0, 0, 0]}
    rc = r3cost.get(code)
    f["budget_r3"] = rc or {"paket": [0, 0, 0], "pendampingan": [0, 0, 0]}
    f["budget_total_recap"] = [float(r.anggaran_low_miliar or 0), float(r.anggaran_miliar or 0), float(r.anggaran_high_miliar or 0)] if on else [0, 0, 0]
    # ---- R2
    b = D["burn"]
    if b is not None and len(b):
        f["burned_ha_year"] = {str(y): clip_area(b[b[f"BA_{y}"].notna()], geom) for y in YEARS}
        f["burned_ever_ha"] = clip_area(b, geom)
        bf = b.BURN_FREQ.fillna("").str.extract(r"(\d+)")[0].astype(float)
        f["burned_2plus_ha"] = clip_area(b[bf >= 2], geom)
    else:
        f["burned_ha_year"], f["burned_ever_ha"], f["burned_2plus_ha"] = {str(y): 0.0 for y in YEARS}, 0.0, 0.0
    if pp is not None and len(pp):
        pk = pp[pp.LAHAN_GAMB.eq("LAHAN GAMBUT")]
        a = pk.to_crs(EA).area / 1e4
        f["landcover_peat_ha"] = a.groupby(pk.PL_2022.map(lc_class).values).sum().to_dict()
        f["damage_peat_ha"] = a.groupby(pk.SKEG_2024.fillna("–").values).sum().to_dict()
    else:
        f["landcover_peat_ha"], f["damage_peat_ha"] = {}, {}
    # ---- R3
    v = D["villages"]
    grpv = v.kelompok_r3.str[0] if len(v) else pd.Series(dtype=str)
    f["villages"] = {g: int((grpv == g).sum()) for g, *_ in R3G}
    f["villages_target"] = int(v.desa_target.astype(bool).sum()) if len(v) else 0
    f["villages_dmpg"] = int(v.desa_dmpg_dpg.astype(bool).sum()) if len(v) else 0
    f["people"] = {g: float(v[grpv == g].penduduk_dalam_khg.sum()) for g, *_ in R3G} if len(v) else {g: 0.0 for g, *_ in R3G}
    h = holders[holders.khg_code == "KHG." + code].sort_values("peat_ha", ascending=False)
    f["holders"] = [{"holder": x.holder, "licence": x.licence, "peat_ha": float(x.peat_ha), "damaged_ha": float(x.damaged_ha)}
                    for x in h.itertuples()]
    f["n_villages_inside"] = int(len(v))
    if not len(v):
        f["villages_no_group"] = int(len(D["villages_all"])) if D.get("villages_all") is not None else 0
        f["people_total"] = pop_in(geom)
    else:
        f["villages_no_group"] = 0
        f["people_total"] = float(sum(f["people"].values()))
    return f


# ------------------------------------------------------------------------------------------------------------- maps
class Map:
    """A lon/lat map of the KHG on the satellite basemap; overlays clipped to the KHG, the outside veiled."""

    def __init__(self, D, ax, mode="dim", veil=.55):
        import matplotlib.image as mpimg
        self.D, self.ax = D, ax
        meta = json.load(open(OUT + f"basemap/{D['code']}.json"))
        X0, Y0, X1, Y1 = meta["bounds"]
        self.ext = (X0, X1, Y0, Y1)
        self.kx = math.cos(math.radians((Y0 + Y1) / 2))
        img = mpimg.imread(OUT + f"basemap/{D['code']}.jpg").astype(float) / 255
        if mode == "dim":            # desaturated and lightened, so the data layers carry the colour
            gry = img.mean(axis=2, keepdims=True)
            img = .35 * img + .65 * gry
            img = img * .62 + .38
        elif mode == "light":
            img = img * .35 + .65
        self.img = img
        ax.imshow(img, extent=self.ext, origin="upper", zorder=0, interpolation="bilinear")
        self.veil(veil)
        ax.set_xlim(X0, X1); ax.set_ylim(Y0, Y1); ax.set_aspect(1 / self.kx); ax.set_axis_off()
        self._clip = None

    def path(self):
        from matplotlib.path import Path as MPath
        verts, codes = [], []
        for p in getattr(self.D["geom"], "geoms", [self.D["geom"]]):
            if p.geom_type != "Polygon":
                continue
            for ring in [p.exterior, *p.interiors]:
                c = np.asarray(ring.coords)
                verts += c.tolist(); codes += [MPath.MOVETO] + [MPath.LINETO] * (len(c) - 2) + [MPath.CLOSEPOLY]
        return MPath(verts, codes)

    def veil(self, alpha):
        """White veil outside the KHG (box minus the KHG, drawn as polygons: no ring-orientation tricks)."""
        import geopandas as gpd, shapely
        if alpha <= 0:
            return
        X0, X1, Y0, Y1 = self.ext
        out = shapely.box(X0, Y0, X1, Y1).difference(self.D["geom"].buffer(0))
        gpd.GeoSeries([out], crs=4326).plot(ax=self.ax, facecolor="white", edgecolor="none", alpha=alpha, zorder=6, aspect=None)

    def clip(self, arts):
        from matplotlib.patches import PathPatch
        cp = PathPatch(self.path(), transform=self.ax.transData)
        for a in arts:
            a.set_clip_path(cp)

    def plot(self, g, z=3, clip=True, **kw):
        if g is None or not len(g):
            return
        ax = self.ax
        c0, l0 = len(ax.collections), len(ax.lines)
        g.plot(ax=ax, aspect=None, zorder=z, **kw)
        if clip:
            self.clip(list(ax.collections)[c0:] + list(ax.lines)[l0:])

    def raster(self, layers, z=2, alpha=1.0):
        """Fill polygons on a grid: layers = [(GeoDataFrame, colour)]; drawn inside the KHG only."""
        from matplotlib.colors import to_rgba
        from rasterio.features import rasterize
        from rasterio.transform import from_bounds
        X0, X1, Y0, Y1 = self.ext
        NX = 1100
        NY = max(60, int(NX * (Y1 - Y0) / ((X1 - X0) * self.kx)))
        if NY > 1500:
            NX, NY = int(NX * 1500 / NY), 1500
        tr = from_bounds(X0, Y0, X1, Y1, NX, NY)
        img = np.zeros((NY, NX, 4))
        for g, c in layers:
            if g is None or not len(g):
                continue
            m = rasterize([(x, 1) for x in g.geometry.values if x is not None and not x.is_empty], out_shape=(NY, NX), transform=tr,
                          fill=0, dtype="uint8").astype(bool)
            img[m] = to_rgba(c, alpha)
        im = self.ax.imshow(img, extent=self.ext, origin="upper", zorder=z, interpolation="nearest")
        self.clip([im])

    def outline(self, color=INK, lw=1.1, z=8):
        import geopandas as gpd
        gpd.GeoSeries([self.D["geom"]], crs=4326).boundary.plot(ax=self.ax, color=color, linewidth=lw, aspect=None, zorder=z)

    def furniture(self, attribution=True, scale=True, loc="lower left"):
        ax = self.ax
        X0, X1, Y0, Y1 = self.ext
        if scale:
            wkm = (X1 - X0) * self.kx * 111.32
            L = [1, 2, 5, 10, 20, 25, 50, 100][np.searchsorted([1, 2, 5, 10, 20, 25, 50, 100], wkm / 5)]
            L = min(L, 100)
            dx = L / (111.32 * self.kx)
            xa, ya = X0 + (X1 - X0) * .04, Y0 + (Y1 - Y0) * .035
            ax.plot([xa, xa + dx], [ya, ya], color=INK, lw=3, solid_capstyle="butt", zorder=12)
            ax.plot([xa, xa + dx], [ya, ya], color="white", lw=1.2, solid_capstyle="butt", zorder=12, dashes=(4, 4))
            ax.text(xa + dx / 2, ya + (Y1 - Y0) * .015, f"{L} km", ha="center", va="bottom", fontsize=6.5, color=INK, zorder=12,
                    bbox=dict(boxstyle="round,pad=.15", fc="white", ec="none", alpha=.75))
            ax.annotate("N", xy=(.955, .975), xytext=(.955, .90), xycoords="axes fraction", textcoords="axes fraction",
                        ha="center", va="top", fontsize=7, weight="bold", color=INK, zorder=12,
                        arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.2, mutation_scale=9))
        if attribution:
            ax.text(X1 - (X1 - X0) * .01, Y0 + (Y1 - Y0) * .01, "Imagery © Google", ha="right", va="bottom", fontsize=5.5,
                    color="#555", zorder=12, bbox=dict(boxstyle="round,pad=.12", fc="white", ec="none", alpha=.7))


def legend(fig, handles, labels, y=0.005, ncol=4, fs=6.8, x=.5, title=None):
    fig.legend(handles, labels, loc="lower center", bbox_to_anchor=(x, y), ncol=ncol, frameon=False, fontsize=fs,
               handlelength=1.4, columnspacing=1.2, handletextpad=.5, title=title, title_fontsize=fs)


def canal_lines(M, D, scale=1.0, alpha=1.0, z=4):
    kn = D["kanal"]
    if kn is None or not len(kn):
        return
    for cls, lw, c in (("tersier", .3, "#6f8f99"), ("sekunder", .7, "#24527f"), ("primer", 1.2, "#0b2a4a")):
        M.plot(kn[kn.kelas_kanal.astype(str).str.lower().str.contains(cls)], z=z, color=c, linewidth=lw * scale, alpha=alpha)


def map_figure(w_mm, h_mm, legend_mm=14):
    plt = setup_mpl()
    fig = plt.figure(figsize=(w_mm / 25.4, h_mm / 25.4))
    lf = legend_mm / h_mm
    return plt, fig, lf


def fit_axes(fig, D, box):
    """Axes inside box (fig fractions x, y, w, h) with the basemap's aspect, centred."""
    meta = json.load(open(OUT + f"basemap/{D['code']}.json"))
    X0, Y0, X1, Y1 = meta["bounds"]
    kx = math.cos(math.radians((Y0 + Y1) / 2))
    W, H = fig.get_size_inches()
    bx, by, bw, bh = box
    ar = ((X1 - X0) * kx) / (Y1 - Y0)
    if (bw * W) / (bh * H) > ar:
        w = bh * H * ar / W
        return fig.add_axes([bx + (bw - w) / 2, by, w, bh])
    h = bw * W / ar / H
    return fig.add_axes([bx, by + (bh - h) / 2, bw, h])


def aspect(D):
    meta = json.load(open(OUT + f"basemap/{D['code']}.json"))
    X0, Y0, X1, Y1 = meta["bounds"]
    return (X1 - X0) * math.cos(math.radians((Y0 + Y1) / 2)) / (Y1 - Y0)


def panels(n_small, ar, leg=.085):
    """Boxes (fig fractions) for one main map and n_small small maps, each with room for its legend below.
    Tall KHG (ar < 0.85): main map on the left, small maps stacked on the right. Otherwise: main map on top, small maps in a row."""
    if ar < .85:
        main = (0, leg + .02, .60, 1 - leg - .05)
        h = (1 - .02) / n_small
        smalls = [(.62, 1 - (i + 1) * h + leg, .38, h - leg - .045) for i in range(n_small)]
    else:
        main = (0, .38 + leg, 1, .62 - leg - .03)
        w = 1 / n_small
        smalls = [(i * w + .01, leg, w - .02, .38 - leg - .045) for i in range(n_small)]
    return main, smalls


def grid4(ar, leg=.075):
    """Four equal panels with legend room: one row of four for tall KHG, 2 x 2 otherwise."""
    h = .5
    return [(c * .5 + .005, (1 - r) * h + leg, .49, h - leg - .05) for r in range(2) for c in range(2)]


def map_overview(D, f, out):
    from matplotlib.lines import Line2D
    plt, fig, lf = map_figure(160, 150, 0)
    ax = fit_axes(fig, D, (0, 0, 1, 1))
    M = Map(D, ax, mode="natural", veil=.35)
    sub = D["sub_khg"]
    M.plot(sub.boundary if len(sub) else None, z=5, color="white", linewidth=.5, alpha=.9) if False else None
    if len(sub):
        import geopandas as gpd
        M.plot(gpd.GeoDataFrame(geometry=sub.boundary, crs=4326), z=5, color="white", linewidth=.45, alpha=.85)
    M.outline(color="#ffd23f", lw=1.6)
    M.furniture()
    fig.savefig(out, dpi=200, pil_kwargs={"quality": 82})
    plt.close(fig)


def map_r1(D, f, out):
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    import geopandas as gpd
    plt, fig, lf = map_figure(160, 150)
    ax = fit_axes(fig, D, (0, lf + .01, 1, 1 - lf - .01))
    has_canals = f["canal_km"]["Primary"] + f["canal_km"]["Secondary"] > 0
    M = Map(D, ax, mode="dim" if has_canals else "natural", veil=.5)
    sub = D["sub_khg"]
    if len(sub):
        M.raster([(sub[sub.intervention == c], col) for c, (_, col, _) in INTERV.items()], z=2, alpha=.42)
        M.plot(gpd.GeoDataFrame(geometry=sub.boundary, crs=4326), z=3, color="white", linewidth=.35)
    canal_lines(M, D)
    M.plot(D["kanal_timbun_kawasan"], z=5, color="#8b5e3c", linewidth=1.0, alpha=.9)
    M.plot(D["ruas_terbasahi"], z=6, color="#00b4d8", linewidth=1.8, alpha=.95)
    M.plot(D["sekat_eksisting"], z=7, marker="s", markersize=2, color="#7a7a7a", alpha=.8, clip=False)
    M.plot(D["sekat_perkiraan"], z=8, marker="o", markersize=4, color=ORANGE, edgecolor="white", linewidth=.2, clip=False)
    M.plot(D["sekat_terhitung"], z=9, marker="^", markersize=12, color=RED, edgecolor="white", linewidth=.35, clip=False)
    M.plot(D["pompa"], z=10, marker="*", markersize=40, color="#111", edgecolor="white", linewidth=.4, clip=False)
    M.outline()
    M.furniture()
    if not has_canals:
        ax.text(.5, .015, "No primary or secondary canals in the national canal map: no canal-block design",
                transform=ax.transAxes, ha="center", va="bottom", fontsize=7.5, color=INK, zorder=13,
                bbox=dict(boxstyle="round,pad=.35", fc="white", ec=RULE))
    present = [c for c in INTERV if f["intervention_ha"].get(c, 0) > 0]
    ck = f["canal_km"]
    cand = [(ck["Primary"] > 0, Line2D([], [], color="#0b2a4a", lw=1.4), "Primary canal"),
            (ck["Secondary"] > 0, Line2D([], [], color="#24527f", lw=.8), "Secondary canal"),
            (ck["Tertiary"] > 0, Line2D([], [], color="#6f8f99", lw=.5), "Tertiary canal"),
            (f["wetted_km"] > 0, Line2D([], [], color="#00b4d8", lw=2), "Canal raised by blocks"),
            (f["infill_layer_km"] > 0, Line2D([], [], color="#8b5e3c", lw=1.2), "Canal in backfill areas"),
            (len(D["sekat_terhitung"]) > 0, Line2D([], [], marker="^", ls="", color=RED, markersize=5), "Computed block"),
            (len(D["sekat_perkiraan"]) > 0, Line2D([], [], marker="o", ls="", color=ORANGE, markersize=4), "Estimated block"),
            (len(D["sekat_eksisting"]) > 0, Line2D([], [], marker="s", ls="", color="#7a7a7a", markersize=3), "Existing block"),
            (f["pumps"] > 0, Line2D([], [], marker="*", ls="", color="#111", markersize=7), "Pump station")]
    hs = [h for ok, h, _ in cand if ok]
    ls = [l for ok, _, l in cand if ok]
    hs += [Patch(color=INTERV[c][1], alpha=.45) for c in present]
    ls += [INTERV[c][0] for c in present]
    legend(fig, hs, ls, ncol=4)
    fig.savefig(out, dpi=200, pil_kwargs={"quality": 82})
    plt.close(fig)


def map_r2(D, f, out):
    from matplotlib.patches import Patch
    import geopandas as gpd
    plt, fig, lf = map_figure(160, 150, 0)
    main, smalls = panels(2, aspect(D))
    ax = fit_axes(fig, D, main)
    M = Map(D, ax, mode="dim", veil=.5)
    b = D["burn"]
    if b is not None and len(b):
        bf = b.BURN_FREQ.fillna("").str.extract(r"(\d+)")[0].astype(float).fillna(0)
        M.raster([(b[(bf >= v) if v == 4 else (bf == v)], c) for _, v, c in BURN], z=2, alpha=.9)
    sub = D["sub_khg"]
    rv = sub[sub.intervention == "revegetate_fire"] if len(sub) else sub
    if len(rv):
        M.plot(gpd.GeoDataFrame(geometry=rv.boundary, crs=4326), z=5, color=R2C, linewidth=1.4)
    M.outline(); M.furniture()
    ax.set_title("Fire history and revegetation areas", fontsize=7.5, loc="left", color=INK, weight="bold", pad=2)
    hs = [Patch(color=c) for *_, c in BURN] + [Patch(facecolor="none", edgecolor=R2C, lw=1.4)]
    ls = [f"Burned {l.lower()}" if i == 0 else l for i, (l, *_) in enumerate(BURN)] + ["Sub-KHG to revegetate"]
    ax.legend(hs, ls, loc="upper center", bbox_to_anchor=(.5, -.01), ncol=3, frameon=False, fontsize=6.2, handlelength=1.2,
              title="Times burned 2015–2026", title_fontsize=6.2, columnspacing=1)
    pp = D["ppeg"]
    for i, (title, kind) in enumerate((("Land cover 2022", "lc"), ("Peat damage 2024 (SKEG)", "skeg"))):
        ax2 = fit_axes(fig, D, smalls[i])
        M2 = Map(D, ax2, mode="light", veil=.7)
        if pp is not None and len(pp):
            pk = pp[pp.LAHAN_GAMB.eq("LAHAN GAMBUT")] if kind == "skeg" else pp
            if kind == "lc":
                cls = pk.PL_2022.map(lc_class)
                M2.raster([(pk[cls == n], c) for n, _, c in LC], alpha=.95)
            else:
                M2.raster([(pk[pk.SKEG_2024.eq(v)], c) for _, v, c in SKEG], alpha=.95)
        M2.outline(lw=.7); M2.furniture(scale=False, attribution=False)
        ax2.set_title(title, fontsize=7.5, loc="left", color=INK, weight="bold", pad=2)
        items = [(n, c) for n, _, c in LC] if kind == "lc" else [(n, c) for n, _, c in SKEG]
        ax2.legend([Patch(color=c) for _, c in items], [n for n, _ in items], loc="upper center", bbox_to_anchor=(.5, -.01), ncol=3,
                   frameon=False, fontsize=5.6, handlelength=1, columnspacing=.7)
    fig.text(.99, .003, "Imagery © Google", ha="right", va="bottom", fontsize=5.2, color="#555")
    fig.savefig(out, dpi=200, pil_kwargs={"quality": 82})
    plt.close(fig)


def map_r3(D, f, out):
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    import geopandas as gpd
    plt, fig, lf = map_figure(160, 150, 0)
    boxes = grid4(aspect(D))
    titles = ["a  Villages by R3 group", "b  People (WorldPop 2020)", "c  Forest estate and licences", "d  Satellite view, roads"]
    v = D["villages"]
    for k, (box, title) in enumerate(zip(boxes, titles)):
        ax = fit_axes(fig, D, box)
        M = Map(D, ax, mode="natural" if k == 3 else "light", veil=.55 if k != 3 else .3)
        if k == 0:
            if len(v):
                for g, _, c in R3G:
                    M.plot(v[v.kelompok_r3.str[0] == g], z=3, color=c, alpha=.55, edgecolor="white", linewidth=.3, clip=False)
                dm = v[v.desa_dmpg_dpg.astype(bool)]
                if len(dm):
                    M.plot(gpd.GeoDataFrame(geometry=dm.representative_point(), crs=4326), z=6, marker="o", markersize=10,
                           facecolor="white", edgecolor=INK, linewidth=.7, clip=False)
            elif D.get("villages_all") is not None and len(D["villages_all"]):
                M.plot(gpd.GeoDataFrame(geometry=D["villages_all"].boundary, crs=4326), z=3, color="#6b6b6b", linewidth=.5, clip=False)
            lg = [Patch(color=c, alpha=.6) for *_, c in R3G] + [Line2D([], [], marker="o", ls="", mfc="white", mec=INK, markersize=4)]
            ax.legend(lg, [n for _, n, _ in R3G] + ["DMPG / DPG village"], loc="upper center", bbox_to_anchor=(.5, -.01), ncol=2,
                      frameon=False, fontsize=5.4, handlelength=1, columnspacing=.6)
        elif k == 1:
            import rasterio
            from rasterio.windows import from_bounds as wfb
            X0, X1, Y0, Y1 = M.ext
            with rasterio.open(POP) as src:
                win = wfb(X0, Y0, X1, Y1, src.transform).round_offsets().round_lengths()
                a = src.read(1, window=win, boundless=True, fill_value=0).astype(float)
                ext = rasterio.windows.bounds(win, src.transform)
            a[a < 0] = 0
            from matplotlib.colors import LinearSegmentedColormap, LogNorm
            cm = LinearSegmentedColormap.from_list("pop", ["#fff3e0", "#f6b26b", "#d9822b", "#8c3b0a", "#3b1405"])
            am = np.ma.masked_less(a, 1)
            im = ax.imshow(am, extent=(ext[0], ext[2], ext[1], ext[3]), origin="upper", cmap=cm, norm=LogNorm(1, max(10, a.max())),
                           zorder=2, interpolation="nearest", alpha=.9)
            M.clip([im])
            cax = ax.inset_axes([.2, -.045, .6, .025])
            cb = fig.colorbar(im, cax=cax, orientation="horizontal")
            cb.ax.tick_params(labelsize=5.5, length=2); cb.outline.set_visible(False)
            cb.set_label("people per km² (log scale)", fontsize=5.6)
        elif k == 2:
            kw = D["kws"]
            if kw is not None and len(kw):
                cls = kw.Fungsi_KWS.map(kws_class)
                M.raster([(kw[cls == n], c) for n, _, c in KWSC], alpha=.9)
            lic = D["lic"]
            if lic is not None and len(lic):
                M.plot(gpd.GeoDataFrame(geometry=lic.boundary, crs=4326), z=5, color="#6a1b9a", linewidth=.7)
            ax.legend([Patch(color=c) for *_, c in KWSC] + [Patch(facecolor="none", edgecolor="#6a1b9a")],
                      [n for n, *_ in KWSC] + ["Business licence"], loc="upper center", bbox_to_anchor=(.5, -.01), ncol=2, frameon=False,
                      fontsize=5.4, handlelength=1, columnspacing=.6)
        else:
            M.plot(D["roads"], z=4, color="#ffb703", linewidth=.6, alpha=.95)
            M.plot(D["rivers"], z=3, color="#7fc8f8", linewidth=.5, alpha=.8)
            ax.legend([Line2D([], [], color="#ffb703", lw=1), Line2D([], [], color="#7fc8f8", lw=1), Line2D([], [], color="#555", lw=1)],
                      ["Road", "River", "KHG boundary (white)"],
                      loc="upper center", bbox_to_anchor=(.5, -.01), ncol=3, frameon=False, fontsize=5.4)
        M.outline(lw=.8, color="white" if k == 3 else INK)
        M.furniture(scale=(k == 0), attribution=False)
        ax.set_title(title, fontsize=7.5, loc="left", color=INK, weight="bold", pad=2)
    fig.text(.99, .003, "Imagery © Google", ha="right", va="bottom", fontsize=5.2, color="#555")
    fig.savefig(out, dpi=200, pil_kwargs={"quality": 82})
    plt.close(fig)


def locator(D, out, allk):
    plt = setup_mpl()
    fig = plt.figure(figsize=(1.9, .85))
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_axis_off()
    import geopandas as gpd
    ctx = gpd.read_file(DATA + "basemap/locator_context.gpkg", layer="provinces_idn")
    ctx.plot(ax=ax, color="#e4e7e5", edgecolor="white", linewidth=.2)
    allk.plot(ax=ax, color="#9fb3ad", linewidth=0)
    c = D["geom"].centroid
    ax.plot(c.x, c.y, "o", ms=5, mfc=RED, mec="white", mew=.8)
    ax.set_xlim(94.5, 141.5); ax.set_ylim(-11.5, 6.5); ax.set_aspect("equal")
    fig.savefig(out, dpi=220, transparent=True)
    plt.close(fig)


# ------------------------------------------------------------------------------------------------------------- charts
def svg(fig, out):
    fig.savefig(out, format="svg", transparent=True)


def hbars(out, labels, values, colors, w=105, h=34, unit="", title=None, fmtv=lambda v: fmt(v), note=None):
    plt = setup_mpl()
    fig, ax = plt.subplots(figsize=(w / 25.4, h / 25.4))
    y = np.arange(len(labels))[::-1]
    vmax = max(values) if len(values) and max(values) > 0 else 1
    ax.barh(y, values, color=colors, height=.62)
    for yi, v in zip(y, values):
        ax.text(v + vmax * .015, yi, fmtv(v) + unit, va="center", fontsize=7, color=INK)
    ax.set_yticks(y); ax.set_yticklabels(labels, fontsize=7)
    ax.set_xlim(0, vmax * 1.28); ax.set_xticks([]); ax.spines["bottom"].set_visible(False); ax.spines["left"].set_color(RULE)
    ax.tick_params(axis="y", length=0)
    if note:
        ax.text(1, -.08, note, transform=ax.transAxes, ha="right", va="top", fontsize=6, color=MUTED)
    fig.tight_layout(pad=.3)
    svg(fig, out); plt.close(fig)


def chart_burn(out, f, w=105, h=34):
    plt = setup_mpl()
    fig, ax = plt.subplots(figsize=(w / 25.4, h / 25.4))
    yrs = [int(y) for y in f["burned_ha_year"]]
    v = [f["burned_ha_year"][str(y)] for y in yrs]
    cols = [RED if y in ELNINO else "#e8a87c" for y in yrs]
    ax.bar(yrs, v, color=cols, width=.72)
    vmax = max(v) if max(v) > 0 else 1
    for x, val in zip(yrs, v):
        if val >= vmax * .08:
            ax.text(x, val + vmax * .02, fmt(val), ha="center", va="bottom", fontsize=5.6, color=INK)
    ax.set_xticks(yrs); ax.set_xticklabels([f"'{str(y)[2:]}" for y in yrs], fontsize=6.5)
    ax.set_yticks([]); ax.spines["left"].set_visible(False); ax.set_ylim(0, vmax * 1.18)
    if max(v) == 0:
        ax.text(.5, .5, "No burned area recorded 2015–2025", transform=ax.transAxes, ha="center", fontsize=7.5, color=MUTED)
    fig.tight_layout(pad=.3)
    svg(fig, out); plt.close(fig)


def chart_stack100(out, parts, w=105, h=15, label_min=.07):
    """One 100% bar: parts = [(label, value, colour)], labels inside segments that are wide enough."""
    plt = setup_mpl()
    fig, ax = plt.subplots(figsize=(w / 25.4, h / 25.4))
    tot = sum(v for _, v, _ in parts) or 1
    x = 0
    for lab, v, c in parts:
        s = v / tot
        ax.barh(0, s, left=x, color=c, height=.8, edgecolor="white", linewidth=.6)
        if s >= label_min:
            dark = c.lower() in ("#1f4e79", "#7b1c12", "#c0392b", "#3f7d4e", "#a45ba0", "#6d6d6d", R1C, R2C, R3C, "#2f7d5b", "#0b2a4a")
            ax.text(x + s / 2, 0, f"{lab}\n{s * 100:.0f}%", ha="center", va="center", fontsize=6, color="white" if dark else INK)
        x += s
    ax.set_xlim(0, 1); ax.set_axis_off()
    fig.tight_layout(pad=.1)
    svg(fig, out); plt.close(fig)


def chart_held(out, f, w=105, h=29):
    plt = setup_mpl()
    fig, ax = plt.subplots(figsize=(w / 25.4, h / 25.4))
    rows = sorted(f["held"], key=lambda r: -r["deficit_m3"])[:7]
    if not rows:
        ax.text(.5, .5, "No sub-KHG with a detailed block design", ha="center", va="center", fontsize=7.5, color=MUTED,
                transform=ax.transAxes)
        ax.set_axis_off()
    else:
        y = np.arange(len(rows))[::-1]
        d = np.array([r["deficit_m3"] for r in rows]) / 1e6
        hd = np.array([r["held_m3"] for r in rows]) / 1e6
        ax.barh(y, d, color="#e9eef2", height=.7, label="Dry-season water deficit")
        ax.barh(y, np.minimum(hd, d), color=R1C, height=.38, label="Water the blocks hold")
        for yi, a, b in zip(y, hd, d):
            ax.text(max(a, b) + d.max() * .02, yi, f"{min(a / b, 9.99) * 100:.0f}%", va="center", fontsize=6, color=INK)
        ax.set_yticks(y); ax.set_yticklabels([r["unit"].split("_")[-1] for r in rows], fontsize=6)
        ax.set_xlim(0, d.max() * 1.18); ax.tick_params(axis="y", length=0)
        ax.set_xlabel("million m³", fontsize=6.5); ax.tick_params(axis="x", labelsize=6)
        ax.legend(fontsize=6, frameon=False, loc="lower right", handlelength=1)
    fig.tight_layout(pad=.3)
    svg(fig, out); plt.close(fig)


def chart_budget(out, parts, total_lmh, w=168, h=9):
    """The budget band: one bar of the R's components (mid values); the low-high range of the total as a whisker under it."""
    plt = setup_mpl()
    fig, ax = plt.subplots(figsize=(w / 25.4, h / 25.4))
    lo, mid, hi = total_lmh
    scale = max(hi, mid, 1e-9)
    x = 0
    dark = ("#1f4e79", "#4f8fc0", R2C, R3C)
    for lab, v, c in parts:
        if v <= 0:
            continue
        ax.barh(0, v, left=x, color=c, height=.7, edgecolor="white", linewidth=.8)
        if v / scale > .12:
            ax.text(x + v / 2, 0, lab, ha="center", va="center", fontsize=7.2, color="white" if c in dark else INK)
        x += v
    if hi > lo:
        ax.plot([lo, hi], [-.55, -.55], color=INK, lw=.8)
        for e_ in (lo, hi):
            ax.plot([e_, e_], [-.66, -.44], color=INK, lw=.8)
    ax.set_xlim(0, scale * 1.01); ax.set_ylim(-.75, .4); ax.set_axis_off()
    fig.subplots_adjust(0, 0, 1, 1)
    svg(fig, out); plt.close(fig)


# ------------------------------------------------------------------------------------------------------------- driver
_SHARED = {}


def shared():
    if not _SHARED:
        import geopandas as gpd
        rec = pd.read_pickle(R + "recap337_final.pkl").set_index("code")
        items = pd.read_csv(R + "sekat_estimate_place_items.csv", dtype={"code": str})
        x = pd.read_excel(R3XLSX, sheet_name="Biaya R3 - per KHG")
        r3 = {str(r["Kode KHG"]): {"paket": [r["Paket (Rp miliar, rendah)"], r["Paket (Rp miliar, tengah)"], r["Paket (Rp miliar, tinggi)"]],
                                   "pendampingan": [r["Pendampingan (Rp miliar, rendah)"], r["Pendampingan (Rp miliar, tengah)"],
                                                    r["Pendampingan (Rp miliar, tinggi)"]]} for _, r in x.iterrows()}
        holders = pd.read_csv(HOLDERS)
        longk = pd.read_csv(GPKG.rsplit("/", 1)[0] + "/kawasan_337KHG_long.csv", dtype={"khg_code": str})
        allk = gpd.read_file(GPKG, layer="khg_337", columns=["khg_code"])
        allk["geometry"] = allk.geometry.simplify(.02)
        _SHARED.update(rec=rec, items=items, r3=r3, holders=holders, longk=longk, allk=allk)
    return _SHARED


def build(code):
    import traceback
    try:
        S = shared()
        d = OUT + f"khg/{code}/"
        os.makedirs(d, exist_ok=True)
        D = load(code)
        f = facts(D, S["rec"], S["items"], S["r3"], S["holders"], S["longk"])
        json.dump(f, open(d + "facts.json", "w"), indent=1, default=float)
        map_overview(D, f, d + "map_overview.jpg")
        map_r1(D, f, d + "map_r1.jpg")
        map_r2(D, f, d + "map_r2.jpg")
        map_r3(D, f, d + "map_r3.jpg")
        locator(D, d + "locator.png", S["allk"])
        # charts
        ck = f["canal_km"]
        hbars(d + "c_canals.svg", ["Primary", "Secondary", "Tertiary", "Raised by blocks", "Backfill basis"],
              [ck["Primary"], ck["Secondary"], ck["Tertiary"], f["wetted_km"], f["infill_km"]],
              ["#0b2a4a", "#24527f", "#6f8f99", "#00b4d8", "#8b5e3c"], unit=" km", h=27)
        bl = f["blocks"]
        hbars(d + "c_blocks.svg", ["Existing (built)", "Computed (design)", "Estimated (IPG rule)"],
              [bl["Existing"], bl["Computed"], bl["Estimated"]], ["#8a8a8a", RED, ORANGE], h=17)
        chart_held(d + "c_held.svg", f)
        chart_burn(d + "c_burn.svg", f)
        lc = f["landcover_peat_ha"]
        chart_stack100(d + "c_landcover.svg", [(n, lc.get(n, 0), c) for n, _, c in LC] + [("Other", lc.get("Other", 0), "#d9d9d9")])
        dm = f["damage_peat_ha"]
        chart_stack100(d + "c_damage.svg", [(n, dm.get(v, 0), c) for n, v, c in SKEG])
        vg = f["villages"]
        hbars(d + "c_villages.svg", [n for _, n, _ in R3G], [vg[g] for g, *_ in R3G], [c for *_, c in R3G], h=19)
        pe = f["people"]
        hbars(d + "c_people.svg", [n.replace("Villages", "People") for _, n, _ in R3G], [pe[g] for g, *_ in R3G],
              [c for *_, c in R3G], h=19)
        ka = f["kawasan_ha"]
        chart_stack100(d + "c_kawasan.svg", [("Forest estate", ka["Kawasan hutan"], "#2f7d5b"), ("APL", ka["APL"], "#e8dcc3"),
                                             ("Other", ka["Lainnya"], "#d9d9d9")], h=12)
        ia = f["intervention_ha"]
        chart_stack100(d + "c_interv.svg", [(INTERV[c][0], ia.get(c, 0), INTERV[c][1]) for c in INTERV], h=12, label_min=.2)
        b1 = f["budget_r1"]
        lo = sum(v[0] for v in b1.values()); mi = sum(v[1] for v in b1.values()); hi = sum(v[2] for v in b1.values())
        chart_budget(d + "b_r1.svg", [(lab, b1[k][1], c) for k, lab, _, c in R1_ITEMS], (lo, mi, hi))
        b2 = f["budget_r2"]["revegetasi"]
        chart_budget(d + "b_r2.svg", [("Revegetation", b2[1], R2C)], tuple(b2))
        b3 = f["budget_r3"]
        chart_budget(d + "b_r3.svg", [("Livelihood packages", b3["paket"][1], R3C), ("Village facilitation", b3["pendampingan"][1], "#f3c08a")],
                     (b3["paket"][0] + b3["pendampingan"][0], b3["paket"][1] + b3["pendampingan"][1], b3["paket"][2] + b3["pendampingan"][2]))
        tot = [mi, b2[1], b3["paket"][1] + b3["pendampingan"][1]]
        chart_stack100(d + "c_3r.svg", [("Rewetting", tot[0], R1C), ("Revegetation", tot[1], R2C), ("Revitalisation", tot[2], R3C)],
                       h=12, label_min=.16)
        return code, "ok"
    except Exception as e:  # noqa: BLE001
        return code, "FAILED " + "".join(traceback.format_exception(e))[-1500:]


if __name__ == "__main__":
    a = sys.argv[1:]
    w = int(a[a.index("--workers") + 1]) if "--workers" in a else 1
    skip = {a[a.index("--workers") + 1]} if "--workers" in a else set()
    codes = [c for c in a if not c.startswith("--") and c not in skip]
    if w == 1:
        for c in codes:
            print(*build(c), flush=True)
    else:
        with ProcessPoolExecutor(w) as ex:
            for c, st in ex.map(build, codes):
                print(c, st, flush=True)
