"""The schema of the chain's settings: what can be set, where, with what type, unit, allowed values and default.

Three layers, merged in this order (later wins):
  pipeline.yaml (+ pipeline.local.yaml)  the national template: `Pipeline`
  sites/<folder>/khg.yaml                generated facts of one KHG (`init`, never edited): `KhgFile`
  sites/<folder>/overrides.yaml          hand-written exceptions of one KHG, each with a reason and a date: `Overrides`
`steps:` in overrides.yaml takes any key of the step sections of pipeline.yaml (dem_correction, delineation, neraca,
prioritisation, pump) for that KHG only. `pump.set` takes any key of repeat-pump's own run config (repeat_pump.core.config.Config,
checked with the pump's interpreter, since that package lives in the pump environment).

Used by `khg_pipeline.py config schema | show | validate | catalogue`. Every field carries an English title, an Indonesian label
(`label_id`) and a description; docs/21-configuration.md is generated from them, and a future settings API or web form reads the
same JSON Schema (`config schema`).
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
from pathlib import Path
from typing import Annotated, Any, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

Dem = Literal["lidar", "deltadtm", "demnas"]
StepName = Literal["inputs", "dem_inputs", "icesat2", "local_inputs", "dem_correction", "delineation", "deficit", "neraca",
                   "prioritisation", "pump", "layouts"]
PeatSource = Literal["modelled raster", "FEG 50k classes", "BBSDLP classes", "PEATGRIDS (low confidence)"]
STEP_SECTIONS = ("dem_correction", "delineation", "neraca", "prioritisation", "pump")


def _products(var: str, fallback: tuple) -> tuple:
    """Rain (P) or ET products the water balance can fetch: repeat_common.fetch_gee_balance.PRODUCTS, so the schema follows the code."""
    try:
        from repeat_common.fetch_gee_balance import PRODUCTS
        return tuple(k for k, v in PRODUCTS.items() if v.get("var") == var) or fallback
    except Exception:  # noqa: BLE001  (an environment without repeat-common: the products of 2026-11-11)
        return fallback


RainProduct = Literal[_products("P", ("chirps", "imerg", "terraclimate_pr"))]
EtProduct = Literal[_products("ET", ("wapor", "mod16", "mod16nrt", "terraclimate_aet"))]


def F(default=..., *, en: str, id: str, desc: str, unit: str | None = None, **kw):
    """A field with an English title, an Indonesian label and a description (and a unit, when there is one)."""
    extra = {"label_id": id, **({"unit": unit} if unit else {})}
    return Field(default, title=en, description=desc, json_schema_extra=extra, **kw)


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")       # unknown keys are typos: they fail instead of being silently ignored


# ---------------------------------------------------------------- national template (pipeline.yaml)

class NationalFile(_M):
    path: str = F(en="File", id="Berkas", desc="Path inside the data folder")
    layer: Optional[str] = F(None, en="Layer", id="Lapisan", desc="Layer of a multi-layer file (GeoPackage)")
    where: Optional[str] = F(None, en="Filter", id="Filter", desc="pandas query applied to the attribute table")
    field: Optional[str] = F(None, en="Field", id="Kolom", desc="Attribute used to select features")
    values: Optional[list[str]] = F(None, en="Values", id="Nilai", desc="Values of `field` that are kept")


class National(_M):
    boundary: NationalFile = F(en="KHG boundaries", id="Batas KHG", desc="KHG polygons (SK.129/MENLHK/2017), matched by registry code")
    canals: NationalFile = F(en="Canals", id="Kanal", desc="Canal lines with a class field (Kanal Primer / Sekunder / Tersier)")
    rivers: NationalFile = F(en="Rivers", id="Sungai", desc="River lines (RBI)")
    lakes: NationalFile = F(en="Lakes", id="Danau dan waduk", desc="Lakes and reservoirs (RBI)")
    blocks: NationalFile = F(en="Existing canal blocks", id="Sekat kanal eksisting", desc="Built canal blocks (BRGM)")
    burnt_area: NationalFile = F(en="Burnt area", id="Area terbakar", desc="Burnt-area polygons with year")
    protected: NationalFile = F(en="Protected peat function", id="Fungsi lindung gambut", desc="FEG polygons with the protection class")
    peat_depth_dirs: list[str] = F(en="Peat-depth raster folders", id="Folder raster kedalaman gambut",
                                   desc="Folders searched for one modelled peat-depth raster per KHG (found by overlap)")
    lidar_dirs: list[str] = F(en="LiDAR folders", id="Folder LiDAR", desc="Folders holding airborne LiDAR DTMs")


class Dems(_M):
    variants: list[Dem] = F(en="DEMs the chain knows", id="DEM yang dikenal", desc="Every DEM variant; the chain runs once per DEM")
    default: list[Dem] = F(en="DEMs run by default", id="DEM bawaan", desc="Variants run when `run` gets no --dem. DEMNAS is "
                           "optional: its sheets download only with the user's own Tanahair link (TANAHAIR_LINK)")
    min_cover_pct: float = F(en="Minimum DEM coverage", id="Cakupan DEM minimum", unit="%", gt=0, le=100,
                             desc="A variant runs only when its DEM covers at least this share of the KHG")

    @model_validator(mode="after")
    def _default_in_variants(self):
        bad = set(self.default) - set(self.variants)
        if bad:
            raise ValueError(f"default lists DEMs that are not variants: {sorted(bad)}")
        return self


class DemCorrection(_M):
    templates: str = F(en="Correction templates", id="Templat koreksi", desc="repeat-dem config per DEM; {dem} is replaced")
    icesat2_period: tuple[dt.date, dt.date] = F(en="ICESat-2 period", id="Periode ICESat-2",
                                                desc="First and last day of the ICESat-2 ATL08 ground points used")


class Delineation(_M):
    outlet_canal_classes: list[str] = F(en="Outlet canal classes", id="Kelas kanal outlet",
                                        desc="Canal classes whose ends become outlets of sub-KHG units")
    min_area_km2: Union[Literal["auto"], Annotated[float, Field(gt=0)]] = F(en="Minimum unit area", id="Luas unit minimum", unit="km²",
                                                    desc="Smallest sub-KHG unit; `auto` aims at 6-30 units per KHG")
    merge: Literal["adjacent", "flow"] = F(en="Merge rule", id="Aturan penggabungan",
                                           desc="Small pieces merge into the neighbour with the longest shared border (adjacent) "
                                                "or preferably across the divide (flow)")


MonthDay = Annotated[str, Field(pattern=r"^(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")]


class NeracaDeficit(_M):
    """repeat-neraca's `deficit:` section (repeat_neraca.deficit.DEFAULTS). Keys left empty keep the module's default."""
    dz_no_obs_cm: Union[None, Literal["observed"], Annotated[float, Field(ge=0)]] = F(
        None, en="Assumed water-table drop without stations", id="Asumsi penurunan TMA tanpa stasiun", unit="cm",
        desc="For a KHG without SiTMAT readings: empty skips the deficit (as before); a number is the assumed drop over the window; "
             "`observed` takes the median (and range) of the drops at the KHG with stations under the KHG root")
    dz_no_obs_band_cm: Optional[tuple[Annotated[float, Field(ge=0)], Annotated[float, Field(ge=0)]]] = F(
        None, en="Band of the assumed drop", id="Rentang asumsi penurunan TMA", unit="cm",
        desc="[low, high] for deficit_mm_low / _high; must hold dz_no_obs_cm")
    dz_observed_root: Optional[str] = F(None, en="Folder of the observed drops", id="Folder penurunan teramati",
                                        desc="Where `observed` looks for */03_neraca/runs/deficit/neraca_khg.csv (default: the KHG root)")
    start: Optional[MonthDay] = F(None, en="Deficit period start", id="Awal periode defisit", desc="MM-DD (module default 06-01)")
    end: Optional[MonthDay] = F(None, en="Deficit period end", id="Akhir periode defisit", desc="MM-DD (module default 10-31)")
    sy: Optional[float] = F(None, en="Specific yield", id="Specific yield", gt=0, lt=1, desc="Central Sy (module default 0.15)")
    sy_band: Optional[tuple[float, float]] = F(None, en="Specific yield band", id="Rentang specific yield",
                                               desc="[low, high] (module default [0.10, 0.20])")
    edge_days: Optional[int] = F(None, en="Edge days", id="Hari tepi", ge=1, desc="Days averaged at each end of the period (default 7)")
    min_station_coverage: Optional[float] = F(None, en="Minimum station coverage", id="Cakupan stasiun minimum", gt=0, le=1,
                                              desc="Share of days with readings a KHG needs (default 0.5)")
    wapor_bound: Optional[bool] = F(None, en="WaPOR in the band", id="WaPOR dalam rentang", desc="Use WaPOR ET as a band bound (default false)")

    @model_validator(mode="after")
    def _band(self):
        b, v = self.dz_no_obs_band_cm, self.dz_no_obs_cm
        if b is not None and b[0] > b[1]:
            raise ValueError("dz_no_obs_band_cm must be [low, high]")
        if b is not None and isinstance(v, (int, float)) and not b[0] <= v <= b[1]:
            raise ValueError("dz_no_obs_cm lies outside dz_no_obs_band_cm")
        return self


class Gwm(_M):
    """How the deficit step runs repeat-neraca's groundwater model (`python -m repeat_neraca.run`)."""
    tiers: list[Literal[1, 2]] = F([1], en="Tiers", id="Tingkat model", min_length=1,
                                   desc="1: one KHG-level curve (lumped); 2: the 2D groundwater solver, summarised per sub-KHG")
    res_m: Optional[float] = F(None, en="Tier 2 grid", id="Grid tingkat 2", unit="m", gt=0,
                               desc="Cell size of tier 2 (empty: registry neraca_grid_res_m, 500 m); keep it below the drain spacing")
    drawdown_m: Optional[list[Annotated[float, Field(gt=0)]]] = F(None, en="Canal drawdown", id="Penurunan muka air kanal", unit="m",
                                                                  desc="Canal level below the surface; tier 1 runs each, tier 2 the first "
                                                                       "(empty: registry canal_drawdown, 1.2 m)")
    classes: list[Literal["primary", "secondary", "tertiary"]] = F(["primary", "secondary", "tertiary"], en="Canal classes",
                                                                   id="Kelas kanal", min_length=1,
                                                                   desc="Canal classes that hold the canal level")
    k_multiplier: list[Annotated[float, Field(gt=0)]] = F([1.0], en="Transmissivity multiplier", id="Pengali transmisivitas",
                                                          min_length=1, desc="Scale of the peat transmissivity; tier 1 runs each, tier 2 the first")
    peat_table: Literal["urzainki2020", "tropical-small", "tropical-large"] = F(
        "urzainki2020", en="Peat hydraulic table", id="Tabel hidraulik gambut",
        desc="Storage and transmissivity of the peat: the repository table or the tropical sets of Urzainki et al. 2023")
    et_stress: Literal["none", "drained", "natural"] = F("none", en="Evaporation stress", id="Cekaman evaporasi",
                                                         desc="Evaporation falls as the water table deepens: off, drained or natural thresholds")
    registry: Optional[str] = F(None, en="Parameter registry", id="Registri parameter",
                                desc="Your copy of repeat_neraca/parameters.yaml (empty: the one in the package)")


class Neraca(_M):
    rain: RainProduct = F(en="Rainfall product", id="Produk curah hujan", desc="Rainfall source of the water balance")
    et: list[EtProduct] = F(en="Evapotranspiration products", id="Produk evapotranspirasi",
                                                    desc="ET sources; the balance reports each")
    start: dt.date = F(en="Start date", id="Tanggal mulai", desc="First day of the balance")
    end: dt.date = F(en="End date (exclusive)", id="Tanggal akhir (eksklusif)", desc="First day after the last complete dekad")
    workers: int = F(en="Parallel requests", id="Permintaan paralel", ge=1, le=32, desc="Parallel Earth Engine requests")
    source: Literal["gee", "open"] = F("gee", en="Rain and ET source", id="Sumber hujan dan ET",
                                       desc="Earth Engine, or the open archives (IRI CHIRPS, FAO WaPOR, LP DAAC MOD16, ESA WorldCover); same inputs")
    chirps_sources: list[Literal["iri", "chc"]] = F(["iri", "chc"], en="CHIRPS servers (open route)", id="Server CHIRPS (rute terbuka)",
                                                     min_length=1, desc="Open route: CHIRPS servers tried in order (IRI Data Library, "
                                                     "UCSB CHC); a server that fails is skipped for the rest of the run; one name turns the fallback off")
    window: tuple[dt.date, dt.date] = F(en="Deficit window", id="Jendela defisit", desc="SiTMAT window of the KHG deficit")
    deficit: NeracaDeficit = F(default_factory=NeracaDeficit, en="KHG deficit", id="Defisit KHG",
                               desc="repeat-neraca's deficit section, written to the deficit step's neraca.yaml")
    gwm: Gwm = F(default_factory=Gwm, en="Groundwater model", id="Model airtanah",
                 desc="Tiers and options of the groundwater model the deficit step runs")

    @model_validator(mode="after")
    def _order(self):
        if self.end <= self.start:
            raise ValueError("end must be after start")
        return self


class Prioritisation(_M):
    years: dict[Literal["baseline", "validation", "elnino"], list[int]] = F(en="Years", id="Tahun",
                                                                            desc="Baseline, validation and El Niño years")
    ndmi_res_m: int = F(en="NDMI resolution", id="Resolusi NDMI", unit="m", gt=0, desc="Grid of the Sentinel-2 moisture index")
    ipg_canal_classes: list[str] = F(en="Canal classes for the IPG", id="Kelas kanal untuk IPG", desc="Canals counted in the drainage indicator")
    national_profile: str = F(en="National profile config", id="Konfigurasi profil nasional", desc="repeat-prioritisation national profile")


class Layouts(_M):
    papers: list[Literal["A0", "A1", "A2", "A3", "A4"]] = F(en="Paper sizes", id="Ukuran kertas", desc="KLH print layouts")
    orient: list[Literal["landscape", "portrait"]] = F(en="Orientation", id="Orientasi", desc="Page orientation")


class Pump(_M):
    tertiary: bool = F(en="Include tertiary canals", id="Sertakan kanal tersier", desc="Off by default, as in the KLH guide")
    layouts: Layouts = F(en="Print layouts", id="Tata letak cetak", desc="KLH print layouts (need QGIS)")
    set: dict[str, Any] = F(default_factory=dict, en="Pump run-config values", id="Nilai konfigurasi pompa",
                            desc="Any key of repeat-pump's run config, dotted (e.g. interventions.held_target: 0.6); wins over the "
                                 "template and the proposed defaults; checked against repeat_pump.core.config.Config")


class Pipeline(_M):
    workspace: str = F(en="Workspace", id="Ruang kerja", desc="Folder holding re-peat and the module repositories")
    data: str = F(en="Data folder", id="Folder data", desc="The shared data folder (REPEAT_DATA)")
    khg_root: str = F(en="KHG work folders", id="Folder kerja KHG", desc="Per-KHG work folders (REPEAT_KHG)")
    repos: dict[str, str] = F(en="Repositories", id="Repositori", desc="Module repositories (git URLs)")
    python: dict[Literal["main", "dem", "delineation", "pump", "qgis"], str] = F(en="Interpreters", id="Interpreter",
                                                                                  desc="Python of each environment")
    environment: dict[str, Optional[str]] = F(en="Environment", id="Variabel lingkungan", desc="Passed to every step (EE_PROJECT, ...)")
    khg_list: str = F(en="Selected KHG list", id="Daftar KHG terpilih", desc="CSV of the selected KHG")
    extra_khg: list[str] = F(default_factory=list, en="Extra KHG", id="KHG tambahan", desc="Codes added to the list")
    national: National
    dems: Dems
    steps: list[StepName] = F(en="Steps", id="Langkah", desc="The steps, in order")
    dem_correction: DemCorrection
    delineation: Delineation
    neraca: Neraca
    prioritisation: Prioritisation
    pump: Pump


SECTION_MODELS = {"dem_correction": DemCorrection, "delineation": Delineation, "neraca": Neraca,
                  "prioritisation": Prioritisation, "pump": Pump}


# ---------------------------------------------------------------- one KHG (khg.yaml, overrides.yaml)

class KhgId(_M):
    code: str = F(en="KHG code", id="Kode KHG", desc="Registry code without the KHG. prefix", pattern=r"^\d{2}[\d\-.]+$")
    name: str = F(en="Name", id="Nama", desc="KHG name as in the boundary file")
    folder: str = F(en="Work folder", id="Folder kerja", desc="Folder name under the KHG root")
    island: str = F("", en="Island", id="Pulau", desc="From the registry")
    province: str = F("", en="Province", id="Provinsi", desc="From the registry")
    kabupaten: str = F("", en="Regency", id="Kabupaten", desc="From the registry")
    role: str = F("national", en="Role", id="Peran", desc="main, reserve, extra or national")
    tz_hours: Optional[Literal[7, 8, 9]] = F(None, en="Time zone", id="Zona waktu", unit="UTC+h", desc="WIB 7, WITA 8, WIT 9")
    utm_epsg: Optional[int] = F(None, en="UTM zone", id="Zona UTM", desc="EPSG code of the KHG's UTM zone", ge=32600, le=32760)


class DemEntry(_M):
    product: Optional[str] = F(None, en="Product", id="Produk", desc="DEM product of the clip")
    clip: Optional[str] = F(None, en="Clip", id="Potongan", desc="The DEM clipped to the KHG (01_dem/inputs)")
    cover_pct: Optional[float] = F(None, en="Coverage", id="Cakupan", unit="%", ge=0, le=100, desc="Share of the KHG the DEM covers")
    sources: Optional[list[str]] = F(None, en="Source files", id="Berkas sumber", desc="Files the clip was made from")
    planned: Optional[bool] = F(None, en="Planned", id="Direncanakan", desc="True until the dem_inputs step has clipped the DEM")
    skip: Optional[str] = F(None, en="Skip (reason)", id="Lewati (alasan)", desc="The variant does not run, for this reason")


class PeatDepth(_M):
    source: Optional[PeatSource] = F(None, en="Source", id="Sumber", desc="Where the KHG's peat depth comes from")
    path: Optional[str] = F(None, en="Raster", id="Raster", desc="Peat-depth raster (modelled raster, or your own file)")
    scale: float = F(0.01, en="Scale to metres", id="Faktor ke meter", desc="Raster value x scale = depth in m (0.01 for cm)", gt=0)
    valid_share: Optional[float] = F(None, en="Valid share", id="Porsi valid", ge=0, le=1, desc="Share of the KHG with depth > 0")
    cover_share: Optional[float] = F(None, en="Class coverage", id="Cakupan kelas", ge=0, le=1, desc="Share covered by the class map")
    confidence: Optional[Literal["low"]] = F(None, en="Confidence", id="Tingkat keyakinan", desc="low for PEATGRIDS")
    note: Optional[str] = F(None, en="Note", id="Catatan", desc="Why the source differs from khg.yaml (e.g. a fallback)")

    @model_validator(mode="after")
    def _path_for_raster(self):
        if self.source == "modelled raster" and not self.path:
            raise ValueError("source 'modelled raster' needs a path")
        return self


class Canals(_M):
    class_field: str = F("KET_KANAL", en="Canal class field", id="Kolom kelas kanal", desc="Field with Kanal Primer / Sekunder / Tersier")


class KhgFile(_M):
    khg: KhgId
    dems: dict[Dem, DemEntry]
    peat_depth: Optional[PeatDepth] = None
    canals: Canals = Canals()
    facts: dict[str, Any] = F(default_factory=dict, en="Facts", id="Fakta", desc="From the availability table; no step reads them")
    overrides: dict[str, Any] = F(default_factory=dict, en="Legacy step overrides", id="Penimpaan lama",
                                  desc="Old place of step overrides; use overrides.yaml `steps`")


class StepOverrides(_M):
    """Partial step sections: any key of the pipeline.yaml section, for this KHG only (checked after merging)."""
    dem_correction: dict[str, Any] = {}
    delineation: dict[str, Any] = {}
    neraca: dict[str, Any] = {}
    prioritisation: dict[str, Any] = {}
    pump: dict[str, Any] = {}


class Overrides(_M):
    khg: dict[str, Any] = {}
    dems: dict[Dem, dict[str, Any]] = {}
    peat_depth: Optional[dict[str, Any]] = None
    canals: dict[str, Any] = {}
    steps: StepOverrides = StepOverrides()


# ---------------------------------------------------------------- checks

def errors(model, data: dict, where: str) -> list[str]:
    try:
        model.model_validate(data)
        return []
    except ValidationError as e:
        return [f"{where}: {'.'.join(str(x) for x in err['loc']) or '(top)'}: {err['msg']}" for err in e.errors()]


def pump_schema(pump_python: str) -> dict | None:
    """JSON Schema of repeat-pump's run config, from the pump interpreter (None when it cannot be run)."""
    code = "import json; from repeat_pump.core.config import Config; print(json.dumps(Config.model_json_schema()))"
    try:
        r = subprocess.run([pump_python, "-c", code], capture_output=True, text=True, timeout=120)
        return json.loads(r.stdout) if r.returncode == 0 else None
    except Exception:  # noqa: BLE001
        return None


def pump_key_ok(schema: dict, key: str) -> bool:
    """Whether a dotted key exists in the pump config schema (following $ref and Optional)."""
    defs = schema.get("$defs", {})

    def resolve(node):
        while True:
            if "$ref" in node:
                node = defs[node["$ref"].split("/")[-1]]
            elif "anyOf" in node:
                objs = [n for n in node["anyOf"] if "$ref" in n or n.get("type") == "object"]
                if not objs:
                    return node
                node = objs[0]
            else:
                return node

    node = schema
    for part in key.split("."):
        node = resolve(node)
        props = node.get("properties")
        if props is None:
            return bool(node.get("additionalProperties"))        # a free mapping (e.g. canal_class_map)
        if part not in props:
            return False
        node = props[part]
    return True


def validate_khg(s, code: str, pump_sch: dict | None = None) -> list[str]:
    """Problems of one KHG's merged settings: the three layers against the schema, files that must exist, pump keys."""
    import yaml
    from . import khgconf
    out = []
    p = khgconf.path_of(code)
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) if p.exists() else None
    if raw is None:
        return [f"{code}: khg.yaml missing (init --khg {code})"]
    out += errors(KhgFile, raw, f"{p.parent.name}/khg.yaml")
    for ovf in khgconf.override_files(p, raw["khg"]["code"]):
        out += errors(Overrides, yaml.safe_load(ovf.read_text(encoding="utf-8")) or {}, str(ovf))
    c = khgconf.load(s, code)
    for sec, model in SECTION_MODELS.items():
        out += errors(model, c["settings"][sec], f"{p.parent.name} merged {sec}")
    pd_ = c.get("peat_depth") or {}
    if pd_.get("note"):
        out.append(f"{p.parent.name}: note: peat_depth {pd_['note']}; using {pd_['source']}")
    if pd_.get("path") and not Path(pd_["path"]).is_file():
        out.append(f"{p.parent.name}: peat_depth.path not found: {pd_['path']}")
    for dem, e in (c.get("dems") or {}).items():
        if not (e or {}).get("skip") and (e or {}).get("clip") and not Path(e["clip"]).is_file() and dem != "lidar":
            out.append(f"{p.parent.name}: dems.{dem}.clip not found: {e['clip']} (run dem_inputs)")
    sets = (c["settings"]["pump"].get("set") or {})
    if sets and pump_sch is not None:
        out += [f"{p.parent.name}: pump.set.{k}: not a key of repeat-pump's run config" for k in sets if not pump_key_ok(pump_sch, k)]
    return out


def validate_template(s) -> list[str]:
    from .config import HUB
    import yaml
    raw = yaml.safe_load((HUB / "pipeline.yaml").read_text(encoding="utf-8"))
    out = errors(Pipeline, {**raw, **{k: s[k] for k in ("workspace", "data", "khg_root")}}, "pipeline.yaml")
    if (HUB / "pipeline.local.yaml").is_file():
        out += errors(Pipeline, dict(s), "pipeline.yaml + pipeline.local.yaml")
    for k, v in (s.get("national") or {}).items():
        if isinstance(v, dict) and v.get("path") and not (s.data / v["path"]).exists():
            out.append(f"national.{k}: not in the data folder: {v['path']}")
    return out


# ---------------------------------------------------------------- show: merged values with their layer

def _flat(d, prefix="") -> dict:
    out = {}
    for k, v in (d or {}).items():
        key = f"{prefix}{k}"
        if isinstance(v, dict) and v and k != "set":
            out.update(_flat(v, key + "."))
        else:
            out[key] = v
    return out


def show(s, code: str) -> list[tuple[str, Any, str]]:
    """(key, value, layer) of every setting the steps of this KHG read."""
    import yaml
    from .config import HUB
    from . import khgconf
    p = khgconf.path_of(code)
    layers = [("pipeline.yaml", yaml.safe_load((HUB / "pipeline.yaml").read_text(encoding="utf-8")) or {})]
    if (HUB / "pipeline.local.yaml").is_file():
        layers.append(("pipeline.local.yaml", yaml.safe_load((HUB / "pipeline.local.yaml").read_text(encoding="utf-8")) or {}))
    kh = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    import os
    if os.environ.get("REPEAT_SETTINGS") and Path(os.environ["REPEAT_SETTINGS"]).is_file():
        layers.append(("REPEAT_SETTINGS", yaml.safe_load(Path(os.environ["REPEAT_SETTINGS"]).read_text(encoding="utf-8")) or {}))
    ovs = [(f, yaml.safe_load(f.read_text(encoding="utf-8")) or {}) for f in khgconf.override_files(p, code)]
    origin = {}
    for name, raw in layers:
        for sec in (*STEP_SECTIONS, "dems"):
            for k in _flat({sec: raw.get(sec)}):
                origin[k] = name
    for k in _flat({x: kh.get(x) for x in ("khg", "dems", "peat_depth", "canals")}):
        origin[k] = "khg.yaml"
    for k in _flat({"steps": kh.get("overrides")}):
        origin[k.removeprefix("steps.")] = "khg.yaml (legacy overrides)"
    for f, ov in ovs:
        name = "overrides.yaml" if f.name == "overrides.yaml" else f"REPEAT_OVERRIDES/{f.name}"
        for k in _flat({x: v for x, v in ov.items() if x != "steps"}):
            origin[k] = name
        for k in _flat(ov.get("steps") or {}):
            origin[k] = f"{name} (steps)"
    c = khgconf.load(s, code)
    merged = {**{x: c.get(x) for x in ("khg", "peat_depth", "canals", "dems")}, **c["settings"],
              "run": {"dems": s["dems"].get("default") or s["dems"]["variants"]}}
    origin["run.dems"] = origin.get("dems.default", "pipeline.yaml")
    rows = []
    for k, v in _flat(merged).items():
        rows.append((k, v, origin.get(k) or next((o for ok, o in origin.items() if k.startswith(ok + ".")), "default")))
    return rows


# ---------------------------------------------------------------- the JSON Schema and the catalogue

def json_schema() -> dict:
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "title": "RE-PEAT chain settings",
            "pipeline": Pipeline.model_json_schema(), "khg": KhgFile.model_json_schema(),
            "overrides": Overrides.model_json_schema()}


def _allowed(prop: dict, defs: dict) -> str:
    def enum_of(n):
        if "$ref" in n:
            n = defs.get(n["$ref"].split("/")[-1], {})
        if "enum" in n:
            return n["enum"]
        if "const" in n:
            return [n["const"]]
        for k in ("items", "anyOf"):
            if k in n:
                vals = []
                for x in (n[k] if isinstance(n[k], list) else [n[k]]):
                    vals += enum_of(x) or []
                if vals:
                    return vals
        return None
    def bounds_of(n):
        b = [f"{s} {n[k]}" for k, s in (("minimum", "≥"), ("exclusiveMinimum", ">"), ("maximum", "≤")) if k in n]
        for x in n.get("anyOf", []):
            b += bounds_of(x)
        return b
    e = enum_of(prop)
    parts = ([", ".join(map(str, e))] if e else []) + bounds_of(prop)
    return "; or ".join(parts) if e and len(parts) > 1 else "; ".join(parts)


def catalogue() -> str:
    """docs/21-configuration.md: every setting of the three layers, generated from this module, with the values pipeline.yaml
    holds now (tracked file only, before pipeline.local.yaml)."""
    import yaml
    from .config import HUB
    current = _flat(yaml.safe_load((HUB / "pipeline.yaml").read_text(encoding="utf-8")) or {})
    L = ["# Configuration of the chain", "",
         "Generated by `python tools/khg_pipeline.py config catalogue` from `tools/pipeline/schema.py`; do not edit by hand.", "",
         "Three layers, later wins: `pipeline.yaml` (+ `pipeline.local.yaml`, not tracked) for all KHG; `sites/<folder>/khg.yaml`, "
         "generated by `init` and never edited; `sites/<folder>/overrides.yaml`, hand-written exceptions with a reason and a date. "
         "In `overrides.yaml`, `steps:` takes any key of the step sections below for that KHG only, e.g. "
         "`steps: {delineation: {min_area_km2: 50}, pump: {set: {interventions.held_target: 0.6}}}`. "
         "`pump.set` takes any key of repeat-pump's run config (`repeat_pump.core.config.Config`).", "",
         "Check a KHG before running: `config validate --khg <code>`; see what applies and from which file: `config show --khg <code>`.", ""]
    for title, model, prefix in (("National template: pipeline.yaml", Pipeline, ""),
                                 ("One KHG: khg.yaml (generated) and overrides.yaml (hand-written)", KhgFile, "")):
        sch = model.model_json_schema()
        defs = sch.get("$defs", {})
        col = "Value in pipeline.yaml" if model is Pipeline else "Default"
        L += [f"## {title}", "", f"| Key | Setting | Label (ID) | Unit | Allowed | {col} | Meaning |", "|---|---|---|---|---|---|---|"]
        for key, en, idl, unit, allowed, default, desc in _flat_rows(model, prefix, sch, defs):
            if model is Pipeline:
                v = current.get(key, {k[len(key) + 1:]: x for k, x in current.items() if k.startswith(key + ".")} or None)
                if key in ("workspace", "data", "khg_root", "repos", "python", "environment"):
                    v = "machine-specific (pipeline.local.yaml)" if key in ("python", "environment") else v
            else:
                v = default
            val = ("required" if v is _REQ else v if isinstance(v, str) and v.startswith("machine")
                   else json.dumps(v, default=str, ensure_ascii=False))
            val = val.replace("|", "\\|")
            L.append(f"| `{key}` | {en} | {idl} | {unit} | {allowed} | {val[:120]} | {desc} |")
        L.append("")
    return "\n".join(L) + "\n"


_REQ = object()     # marks a required field in the catalogue rows


def _flat_rows(model, prefix, sch, defs):
    """Fields of a model, descending into nested models (their own titled fields)."""
    out = []
    for name, f in model.model_fields.items():
        key = f"{prefix}{name}"
        ann = f.annotation
        args = getattr(ann, "__args__", None) or (ann,)
        nested = next((a for a in args if isinstance(a, type) and issubclass(a, BaseModel)), None)
        if getattr(ann, "__origin__", None) is dict and nested is not None:     # dict[Dem, Model]: fields under key.<dem>
            key = key + ".<dem>"
        if nested is NationalFile:                 # one row per national file: path, layer, where, field, values together
            ex = f.json_schema_extra or {}
            out.append((key, f.title or name, ex.get("label_id", ""), "", "path, layer, where, field, values", _REQ, f.description or ""))
            continue
        if nested is not None:
            nsch = defs.get(nested.__name__, nested.model_json_schema())
            out += _flat_rows(nested, key + ".", nsch, defs)
            continue
        ex = f.json_schema_extra or {}
        prop = (sch.get("properties") or {}).get(name, {})
        default = _REQ if f.is_required() else f.get_default(call_default_factory=True)
        out.append((key, f.title or name, ex.get("label_id", ""), ex.get("unit", ""), _allowed(prop, defs), default, f.description or ""))
    return out


# ---------------------------------------------------------------- complete examples (docs/config/), generated

_MACHINE = ("workspace", "data", "khg_root", "repos", "python", "environment")      # set per machine, not in a peer's settings


def _yv(v) -> str:
    import yaml
    return yaml.safe_dump(v, default_flow_style=True, allow_unicode=True, width=1000).strip().removesuffix("...").strip()


def _comment(f, allowed: str) -> str:
    ex = f.json_schema_extra or {}
    bits = [f"{f.title} ({ex.get('label_id', '')})" if f.title else "", f.description or ""]
    if ex.get("unit"):
        bits.append(f"Unit: {ex['unit']}.")
    if allowed:
        bits.append(f"Allowed: {allowed}.")
    return " ".join(b for b in bits if b).replace("\n", " ")


def _example_lines(model, current: dict, indent: int, skip=()) -> list[str]:
    """Commented YAML of every field of model, with the value it has now (current) or its default."""
    sch = model.model_json_schema()
    defs = sch.get("$defs", {})
    out = []
    pad = "  " * indent
    for name, f in model.model_fields.items():
        if name in skip:
            continue
        ann = f.annotation
        args = getattr(ann, "__args__", None) or (ann,)
        nested = next((a for a in args if isinstance(a, type) and issubclass(a, BaseModel)), None)
        cur = (current or {}).get(name)
        if nested is not None and nested is not NationalFile and getattr(ann, "__origin__", None) is not dict:
            out.append(f"{pad}# {_comment(f, '')}".rstrip() if f.title else "")
            out.append(f"{pad}# {name}:")
            out += _example_lines(nested, cur or {}, indent + 1)
            continue
        if cur is None and not f.is_required():
            cur = f.get_default(call_default_factory=True)
        prop = (sch.get("properties") or {}).get(name, {})
        out.append(f"{pad}# {_comment(f, _allowed(prop, defs))}")
        out.append(f"{pad}# {name}: {_yv(cur)}")
    return [x for x in out if x != ""]


def example_settings() -> str:
    """docs/config/settings.example.yaml: every national setting a user may change, commented out, at today's value."""
    import yaml
    from .config import HUB
    raw = yaml.safe_load((HUB / "pipeline.yaml").read_text(encoding="utf-8")) or {}
    head = ["# Every national setting of the chain, at the value pipeline.yaml holds now. Generated by",
            "# `python tools/khg_pipeline.py config catalogue` from tools/pipeline/schema.py; do not edit by hand.",
            "#",
            "# Use: copy the lines you want to change into your own settings file, remove the leading '# ' and set the value.",
            "#   Docker (docs/22): REPEAT_DIR/config/settings.yaml      a workstation: re-peat/pipeline.local.yaml",
            "# Anything you leave out keeps the value below. Check with `config validate`, see the result with `config show --khg <code>`.",
            "# Keys of the pump's own run config go under pump.set: docs/config/pump-settings.md lists them all.",
            "# Machine settings (workspace, data, khg_root, python, environment) are left out: the container sets them.", ""]
    return "\n".join(head + _example_lines(Pipeline, raw, 0, skip=_MACHINE)) + "\n"


def example_overrides() -> str:
    """docs/config/overrides.example.yaml: every per-KHG setting, commented out."""
    import yaml
    from .config import HUB
    raw = yaml.safe_load((HUB / "pipeline.yaml").read_text(encoding="utf-8")) or {}
    L = ["# Every setting one KHG can change. Generated by `python tools/khg_pipeline.py config catalogue`; do not edit by hand.",
         "#",
         "# Use: a file per KHG with only the lines you change, '# ' removed, and why and when as a comment:",
         "#   Docker (docs/22): REPEAT_DIR/config/overrides/<code>.yaml (e.g. 14.08.04.yaml)",
         "#   in the repository (tracked, shared with the team): re-peat/sites/<folder>/overrides.yaml",
         "# They win over pipeline.yaml, your settings file and the generated khg.yaml. After a change, rerun from the first step",
         "# it affects: `run --khg <code> --from <step>` (docs/23-configuring-a-run.md).",
         "",
         "# ---- the KHG's own data: these replace the values of the generated sites/<folder>/khg.yaml",
         "# peat_depth:"]
    L += _example_lines(PeatDepth, {"source": "modelled raster", "path": "${REPEAT_DATA}/my_peat_depth.tif", "scale": 0.01}, 1,
                        skip=("valid_share", "cover_share", "confidence", "note"))
    L += ["# dems:                            # per DEM variant: lidar, deltadtm, demnas",
          "#   lidar:"]
    L += _example_lines(DemEntry, {"skip": "LiDAR left out of this test (2026-11-11)"}, 2, skip=("product", "cover_pct", "sources", "planned"))
    L += ["# canals:"]
    L += _example_lines(Canals, {}, 1)
    L += ["", "# ---- step settings for this KHG only: any key of the step sections of pipeline.yaml (values below are the national ones)",
          "# steps:"]
    for sec, model in SECTION_MODELS.items():
        L += [f"#   {sec}:"]
        L += _example_lines(model, raw.get(sec) or {}, 2)
    return "\n".join(L) + "\n"


_PUMP_FIELDS = r"""
import json, typing
from pydantic import BaseModel
from repeat_pump.core.config import Config
def walk(m, pre):
    for n, f in m.model_fields.items():
        ann = f.annotation
        args = typing.get_args(ann) or (ann,)
        sub = next((a for a in args if isinstance(a, type) and issubclass(a, BaseModel)), None)
        if sub is not None and typing.get_origin(ann) not in (list, dict):
            yield from walk(sub, pre + n + ".")
        else:
            d = None if f.is_required() else f.get_default(call_default_factory=True)
            t = str(ann).replace("typing.", "").replace("<class '", "").replace("'>", "")
            yield {"key": pre + n, "type": t, "default": d, "required": f.is_required()}
print(json.dumps(list(walk(Config, "")), default=str))
"""


def _preset(path: Path) -> dict:
    """dotted key -> (value text, comment) of the pump's proposed_defaults.yaml, comments joined over continuation lines."""
    import re
    out, stack, last = {}, [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^(\s*)([A-Za-z_]\w*):\s*(.*?)\s*(?:#\s?(.*))?$", line)
        if m and not line.lstrip().startswith("#"):
            ind = len(m.group(1)) // 2
            stack = stack[:ind] + [m.group(2)]
            val = m.group(3)
            if val:
                last = ".".join(stack)
                out[last] = [val, (m.group(4) or "").strip()]
            else:
                last = None
        elif last and re.match(r"^\s+#\s", line):
            out[last][1] += " " + line.strip().lstrip("#").strip()
    return out


def pump_settings_md(s) -> str | None:
    """docs/config/pump-settings.md: every key of repeat-pump's run config that pump.set can take."""
    r = subprocess.run([s.python("pump"), "-c", _PUMP_FIELDS], capture_output=True, text=True, timeout=180)
    if r.returncode != 0:
        return None
    rows = json.loads(r.stdout)
    preset = _preset(s.ws / "repeat-pump" / "configs" / "proposed_defaults.yaml")
    chain = {"run.name", "run.output_gpkg", "run.crs", "run.auto_reproject"}
    import yaml
    from .config import HUB
    national = ((yaml.safe_load((HUB / "pipeline.yaml").read_text(encoding="utf-8")) or {}).get("pump") or {}).get("set") or {}
    builder = {   # what repeat-pump/scripts/khg_run_config.py fills from the KHG folder (before pump.set is applied)
        "run.subkhg_selection.mode": "`top_n`", "run.subkhg_selection.n": "`3`",
        "topology.canal_classes": "`[primer, sekunder]` (`pump.tertiary: true` adds tersier)",
        "topology.canal_class_map": "from the canal layer's class values", "pumping.enabled": "true when the rivers carry a dry-season level",
        "optimise.et_mm_day": "MOD16 June-September of the KHG", "inputs.moisture.higher_is_wetter": "`true`"}
    L = ["# Pump settings (repeat-pump run config)", "",
         "Generated by `python tools/khg_pipeline.py config catalogue` from `repeat_pump.core.config.Config` and",
         "`repeat-pump/configs/proposed_defaults.yaml`; do not edit by hand.", "",
         "Any key below goes under `pump.set` (dotted), nationally or for one KHG:", "",
         "```yaml", "pump:", "  set:", "    optimise.n_blocks: 15", "    interventions.held_target: 0.6", "```", "",
         "Precedence: your `pump.set` > the chain's (column *Chain*) > the proposed defaults (column *Proposed*,",
         "filled only where the run config leaves a value empty) > the model default. *Proposed* values are suggestions, not team",
         "decisions; each comment says how sure it is (HIGH, MED, LOW, POLICY) and where it comes from.",
         "`inputs.*` and the run's name, output file and CRS are set by the chain from the KHG folder and are not listed.", "",
         "Column *Chain* is what the chain sets for every KHG: `pipeline.yaml` `pump.set` (bold) wins over what the config builder",
         "fills from the KHG folder.", "",
         "| Key | Type | Model default | Proposed | Chain | Note |", "|---|---|---|---|---|---|"]
    for row in rows:
        k = row["key"]
        if k.startswith("inputs.") or k in chain:
            continue
        pv, note = preset.get(k, ["", ""])
        d = "required" if row["required"] else json.dumps(row["default"], default=str, ensure_ascii=False)
        ch = f"**`{_yv(national[k])}`**" if k in national else builder.get(k, "")
        cells = [f"`{k}`", row["type"], d, f"`{pv}`" if pv else "", ch, note]
        L.append("| " + " | ".join(c.replace("|", "\\|") for c in cells) + " |")
    return "\n".join(L) + "\n"
