"""Shared paths, theme and small helpers of the KHG profile atlas (annex of the 337-KHG report, for the World Bank)."""
import os, sys
from functools import lru_cache

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from _paths import WS, VERSION, VERSION_TEXT  # noqa: E402,F401

DATA = WS + "_data/"
R = DATA + "run337_drive/"
KLH = WS + f"_exports/KLH_kawasan_hutan_337KHG_{VERSION}/"
GPKG = KLH + "RE-PEAT_337KHG_spasial_kawasan_hutan.gpkg"
R3CSV = KLH + "R3_desa_337KHG/R3_desa_intervensi_337KHG.csv"
R3XLSX = KLH + "R3_desa_337KHG/R3_desa_intervensi_337KHG.xlsx"
HOLDERS = WS + "_exports/prioritisation_report/data/khg_holders.csv"
ASSETS = os.path.join(os.path.dirname(HERE), "report", "assets") + "/"
OUT = WS + "_exports/atlas_337KHG/build/"

# theme: the report and slide palette (report/figures.py), plus one colour per R
INK, TEAL, TEAL_D, LIGHT, MUTED, RULE = "#0d2621", "#1f8a7a", "#00594f", "#f3f5f4", "#4b5e59", "#d5dbd8"
ORANGE, RED, GREY = "#f4892a", "#e0475b", "#8c8c8c"
R1C, R2C, R3C = "#2a6f97", "#2e8b57", "#d9822b"          # rewetting (water), revegetation (green), revitalisation (amber)
R1L, R2L, R3L = "#e3eef5", "#e4f2ea", "#fbeedf"
FONT = "Plus Jakarta Sans"


def setup_mpl():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    fd = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Windows\Fonts")
    if os.path.isdir(fd):
        for f in os.listdir(fd):
            if f.lower().startswith("plusjakartasans") and f.lower().endswith(".ttf"):
                font_manager.fontManager.addfont(os.path.join(fd, f))
    plt.rcParams.update({"font.family": FONT, "font.size": 8, "axes.edgecolor": RULE, "axes.labelcolor": INK,
                         "xtick.color": MUTED, "ytick.color": MUTED, "text.color": INK, "axes.spines.top": False,
                         "axes.spines.right": False, "svg.fonttype": "none", "pdf.fonttype": 42})
    return plt


@lru_cache(maxsize=None)
def _khg():
    import geopandas as gpd
    return gpd.read_file(GPKG, layer="khg_337").set_index("khg_code")


def khg_geom(code):
    import shapely
    return shapely.make_valid(_khg().loc[code].geometry)


def khg_row(code):
    return _khg().loc[code]


def fmt(v, d=0):
    """Number in English style for the World Bank edition: 1,234.5."""
    if v is None or v != v:
        return "–"
    return f"{v:,.{d}f}"


def bn(v):
    """Rupiah billions as 'IDR 12.3 bn' (or trillions above 1,000 bn)."""
    if v is None or v != v:
        return "–"
    return f"IDR {v / 1000:,.2f} tn" if abs(v) >= 1000 else f"IDR {v:,.1f} bn"
