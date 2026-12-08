"""The steps of the full chain. Each step says whether it applies to a KHG (and DEM), whether its output is already there, and how to
run it: a list of commands, each (environment, argv, working directory). Configs the modules read are generated here into
re-peat/sites/<folder>/<dem>/ with ${REPEAT_KHG} / ${REPEAT_DATA} paths (tracked, portable); the DEM correction, whose tool does not
expand variables, also gets its expanded copy in the work folder.
"""
from __future__ import annotations

import glob
import os
from pathlib import Path

import yaml

from .config import HUB, Settings, expand

DELTADTM = "projects/sat-io/open-datasets/DELTARES/deltadtm_v1-1"     # Earth Engine asset of DeltaDTM v1.1 (dem_inputs)
TZ = {"Kalimantan Selatan": 8, "Papua Selatan": 9, "Papua": 9}          # WITA / WIT; the rest of the selected KHG are WIB (7)


class Ctx:
    """One KHG (and DEM) as the steps see it."""

    def __init__(self, s: Settings, kc: dict, dem: str | None = None):
        from repeat_common import khg as K
        self.s, self.kc, self.dem, self.K = s, kc, dem, K
        self.code, self.name, self.fname = kc["khg"]["code"], kc["khg"]["name"], kc["khg"]["folder"]
        self.kf = s.khg_root / self.fname
        self.site = HUB / "sites" / self.fname
        self.st = kc["settings"]

    def sd(self, step: str) -> Path:
        return self.K.step_dir(self.code, step, self.dem)

    def t(self, p) -> str:
        """A path as written in a tracked config: ${REPEAT_KHG}/..., ${REPEAT_DATA}/... or ${REPEAT_HUB}/..."""
        p = str(Path(p))
        for var, root in (("REPEAT_KHG", self.s.khg_root), ("REPEAT_DATA", self.s.data), ("REPEAT_HUB", HUB)):
            r = str(Path(root))
            if p.lower().startswith(r.lower()):
                return "${" + var + "}" + p[len(r):].replace("\\", "/")
        return p.replace("\\", "/")

    def variant(self) -> dict:
        return self.kc["dems"].get(self.dem) or {"skip": "not in khg.yaml"}

    def surface(self) -> Path | None:
        """The DTM of this variant: the LiDAR clip, or the corrected DeltaDTM / DEMNAS."""
        v = self.variant()
        if self.dem == "lidar":
            return Path(v["clip"]) if v.get("clip") and Path(v["clip"]).is_file() else None
        for p in (self.kf / "01_dem" / "processed" / self.dem / "dtm_smooth.tif",
                  self.kf / "01_dem" / "benchmark" / "04_processed" / self.dem / "dtm_smooth.tif"):
            if p.is_file():
                return p
        return None

    def first_dem(self) -> str | None:
        """The variant whose units the KHG-level neraca (the deficit) is set up on: the first that runs."""
        run = self.s["dems"].get("run") or self.s["dems"].get("default") or self.s["dems"]["variants"]   # only DEMs this run runs
        return next((d for d in self.s["dems"]["variants"] if d in run and not (self.kc["dems"].get(d) or {}).get("skip")), None)

    def local(self, rel: str) -> Path | None:
        """A file of the KHG's own copies in 00_inputs (local_inputs step), or None."""
        p = self.kf / "00_inputs" / rel
        return p if p.exists() else None

    def peat_depth(self) -> str | None:
        """The peat-depth raster: the KHG's copy when there is one, else the khg.yaml source."""
        loc = self.local("peat_depth.tif")
        return str(loc) if loc else (self.kc.get("peat_depth") or {}).get("path")

    def sitmat(self) -> str | None:
        """The SiTMAT folder the steps read: the KHG's clipped copy, else the national processed folder, else None (no SiTMAT
        on this machine: a peer without it, or an empty sitmat/ in Docker). With None the deficit is skipped and the
        prioritisation runs without the water-table indicators, instead of failing on a missing daily_long.csv."""
        loc = self.local("sitmat")
        if loc and (loc / "daily_long.csv").is_file():
            return self.t(loc)
        nat = (self.s.get("environment") or {}).get("SITMAT_PROCESSED")
        return "${SITMAT_PROCESSED}" if nat and (Path(nat) / "daily_long.csv").is_file() else None

    def icesat2(self) -> Path | None:
        loc = self.local("icesat2_atl08.gpkg")
        key = lambda n: self.K.slug(n).replace("_", "")      # fetch_icesat2 drops the spaces inside a name (PulauBengkalis)
        hits = [f for f in glob.glob(str(self.s.data / "icesat2" / "atl08_*.gpkg"))
                if key(Path(f).stem[6:].rsplit("_", 1)[0]) == key(self.name)]
        hit = Path(hits[0]) if hits else None
        # the local copy stands in for the data file (folder handed to a peer), unless the icesat2 step fetched a newer one
        if loc and (hit is None or hit.stat().st_mtime <= Path(loc).stat().st_mtime):
            return loc
        return hit


def _write(path: Path, header: str, body: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(header + yaml.safe_dump(body, sort_keys=False, allow_unicode=True, width=160), encoding="utf-8")
    return path


GEN = "# Generated by `python tools/khg_pipeline.py` from sites/{f}/khg.yaml and pipeline.yaml; rerunning rewrites it.\n"


class Step:
    name, per_dem, env = "", False, "main"
    optional = False            # a failure is recorded as "not available" (note file) and does not stop the later steps

    def applies(self, c: Ctx) -> str:
        """'' when the step runs for this KHG / DEM, else the reason it does not."""
        return c.variant().get("skip", "") if self.per_dem else ""

    def done(self, c: Ctx) -> bool:
        raise NotImplementedError

    def commands(self, c: Ctx) -> list[tuple[str, list[str], Path]]:
        raise NotImplementedError


class Inputs(Step):
    name = "inputs"

    def done(self, c):
        return all((c.kf / "00_inputs" / f).is_file() for f in ("khg.gpkg", "canals.gpkg", "rivers.gpkg", "blocks.gpkg"))

    def commands(self, c):
        n = c.s["national"]
        b = c.kf / "00_inputs" / "_boundary.gpkg"
        prep = ["-c", "import sys; sys.path.insert(0, r'%s'); from pipeline.steps import write_boundary; write_boundary(r'%s', r'%s')"
                % (HUB / "tools", c.code, b)]
        args = ["-m", "repeat_prioritisation.subkhg.prepare_inputs", "--khg-shp", str(b), "--khg-id", c.code, "--out", str(c.kf / "00_inputs"),
                "--canals", str(c.s.data / n["canals"]["path"]), "--rivers", str(c.s.data / n["rivers"]["path"]),
                "--lakes", str(c.s.data / n["lakes"]["path"]), "--blocks", str(c.s.data / n["blocks"]["path"]), "--blocks-where", n["blocks"]["where"]]
        return [("main", prep, HUB), ("main", args, HUB)]


def write_boundary(code: str, out: str) -> None:
    """The KHG polygon from the national boundary file (by registry code) for prepare_inputs."""
    import geopandas as gpd
    from repeat_common import gee, khg as K
    from repeat_common.fetch_gee_balance import khg_unit
    from .config import load
    s = load()
    b = gpd.read_file(s.data / s["national"]["boundary"]["path"], layer=gee.BOUNDARY[1])
    u = khg_unit(b, gee.BOUNDARY[2], K.lookup(code))
    if u.empty:
        raise SystemExit(f"{code} not in the boundary file")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    u.to_file(out, driver="GPKG")


class DemInputs(Step):
    name, env = "dem_inputs", "dem"

    def done(self, c):
        return (c.kf / "01_dem" / "inputs" / "manifest.csv").is_file()

    def commands(self, c):
        """DeltaDTM fetched from 4TU when the data folder has no window for the KHG; DEMNAS sheets fetched only when the
        DEMNAS variant is asked for and TANAHAIR_LINK holds the user's own Tanahair link (never stored); then the clips."""
        run = c.s["dems"].get("run") or c.s["dems"].get("default") or c.s["dems"]["variants"]
        cmds = []
        if "deltadtm" in run:
            slug = "_".join(w.capitalize() for w in c.K.slug(c.name).split("_"))     # as prepare_khg_dem.py looks it up
            rel = f"dem/open/deltadtm/deltadtm_v1-1_{slug}.tif"
            if not (c.s.data / rel).is_file():        # from the publisher (4TU), equal to the Earth Engine copy DELTADTM
                cmds.append(("main", ["-m", "repeat_common.fetch_deltadtm", "--khg", c.name, "--out", rel, str(c.s.data)], HUB))
        if "demnas" in run and os.environ.get("TANAHAIR_LINK"):
            cmds.append(("main", ["-m", "repeat_common.fetch_demnas", "--khg", c.name, str(c.s.data)], HUB))
        cmds.append(("dem", ["script/prepare_khg_dem.py", "--khg", c.name, *([] if "demnas" in run else ["--no-demnas"])],
                     c.s.ws / "repeat-dem"))
        return cmds


class Icesat2(Step):
    name = "icesat2"

    def applies(self, c):
        return "" if any(not (c.kc["dems"].get(d) or {}).get("skip") for d in ("deltadtm", "demnas")) else "no DeltaDTM / DEMNAS variant"

    def done(self, c):
        return c.icesat2() is not None

    def commands(self, c):
        t0, t1 = c.st["dem_correction"]["icesat2_period"]                 # into the data folder; local_inputs copies it into 00_inputs
        return [("main", ["-m", "repeat_common.fetch_icesat2", "--khg", c.name, "--t0", t0, "--t1", t1, str(c.s.data)], HUB)]


class LocalInputs(Step):
    """The KHG's own copies of every nationwide input (pipeline/localize.py), so the folder runs without the data folder."""
    name = "local_inputs"

    def done(self, c):
        return (c.kf / "00_inputs" / "local_manifest.csv").is_file()

    def commands(self, c):
        code = ("import sys; sys.path.insert(0, r'%s'); from pipeline.steps import run_localize; run_localize(r'%s')" % (HUB / "tools", c.code))
        return [("main", ["-c", code], HUB)]


def run_localize(code: str) -> None:
    from .config import load
    from . import khgconf, localize
    s = load()
    kc = khgconf.load(s, code)
    c = Ctx(s, kc)
    sit = s.get("environment", {}).get("SITMAT_PROCESSED")
    out = localize.localize(s.data, c.kf, kc.get("peat_depth"), c.icesat2(), Path(sit) if sit else None)
    print(f"wrote {out}")


class DemCorrection(Step):
    name, per_dem, env = "dem_correction", True, "dem"

    def applies(self, c):
        return "LiDAR is used as delivered" if c.dem == "lidar" else super().applies(c)

    def done(self, c):
        return c.surface() is not None

    def commands(self, c):
        tpl = HUB / c.st["dem_correction"]["templates"].format(dem=c.dem)
        out = c.kf / "01_dem" / "processed" / c.dem
        ground = c.icesat2()
        if ground is None:
            raise SystemExit("no ICESat-2 points (run the icesat2 step)")
        text = tpl.read_text(encoding="utf-8")
        vals = {"{dem}": c.t(c.variant()["clip"]), "{aoi}": c.t(c.kf / "00_inputs" / "khg.gpkg"), "{out}": c.t(out), "{ground_points}": c.t(ground)}
        for k, v in vals.items():
            text = text.replace(k, v)
        tracked = c.site / c.dem / "dem_correction.yaml"
        tracked.parent.mkdir(parents=True, exist_ok=True)
        tracked.write_text(GEN.format(f=c.fname) + text, encoding="utf-8")
        run = out / "config.yaml"                         # tiled_dtm.py does not expand ${...}
        out.mkdir(parents=True, exist_ok=True)
        run.write_text(expand(text, {"REPEAT_KHG": str(c.s.khg_root), "REPEAT_DATA": str(c.s.data)}), encoding="utf-8")
        return [("dem", ["script/tiled_dtm.py", "--config", str(run)], c.s.ws / "repeat-dem")]


class Delineation(Step):
    name, per_dem, env = "delineation", True, "delineation"

    def done(self, c):
        return (c.sd("02_delineation") / "subkhg_units.gpkg").is_file()

    def config(self, c) -> Path:
        surf = c.surface()
        if surf is None:
            raise SystemExit(f"no {c.dem} surface (run dem_correction)")
        d = c.st["delineation"]
        f = c.fname
        body = {"khg": f"${{REPEAT_KHG}}/{f}/00_inputs/khg.gpkg", "khg_id_field": "khg_id", "cache_dir": f"${{REPEAT_KHG}}/{f}/cache/delineation_{c.dem}",
                "out": c.t(c.sd("02_delineation")), "rasters": {"dtm": c.t(surf)},
                "vectors": {"canals": f"${{REPEAT_KHG}}/{f}/00_inputs/canals.gpkg", "rivers": f"${{REPEAT_KHG}}/{f}/00_inputs/rivers.gpkg"},
                "units": {"subkhg": {"canal_class_field": c.kc["canals"]["class_field"], "outlet_canal_classes": d["outlet_canal_classes"],
                                     "min_area_km2": d["min_area_km2"], "merge": d["merge"]}}}
        return _write(c.site / c.dem / "delineate.yaml", GEN.format(f=f) + f"# {c.name}, DEM {c.dem}: sub-KHG delineation (repeat-delineation).\n", body)

    def commands(self, c):
        return [("delineation", ["-m", "repeat_delineation", "--config", str(self.config(c))], c.s.ws / "repeat-delineation")]


class Neraca(Step):
    name, per_dem = "neraca", True

    def done(self, c):
        return (c.sd("03_neraca") / "runs" / "balance" / "neraca_map.gpkg").is_file()

    def commands(self, c):
        n = c.st["neraca"]
        return [("main", ["-m", "repeat_neraca.batch", "--khg", c.code, "--dem", c.dem, "--rain", n["rain"], "--et", ",".join(n["et"]),
                          "--start", n["start"], "--end", n["end"], "--workers", str(n["workers"]), "--source", n.get("source", "gee"),
                          "--chirps-sources", ",".join(n.get("chirps_sources") or ["iri", "chc"])], HUB)]


class Deficit(Step):
    name = "deficit"
    optional = True             # needs SiTMAT stations inside the KHG (concessions only), or neraca.deficit.dz_no_obs_cm (an assumed
                                # drop); without either the chain runs without a deficit. neraca.gwm sets the groundwater model's options

    def applies(self, c):
        return "" if c.first_dem() else "no DEM variant"

    def note(self, c) -> Path:
        return c.kf / "03_neraca" / "runs" / "deficit" / "NOT_AVAILABLE.txt"

    def done(self, c):
        return (c.kf / "03_neraca" / "runs" / "deficit" / "neraca_khg.csv").is_file() or self.note(c).is_file()

    @staticmethod
    def deficit_keys(c) -> dict:
        """neraca.deficit without the empty keys: the module keeps its own defaults for those."""
        return {k: v for k, v in (c.st["neraca"].get("deficit") or {}).items() if v is not None}

    def config(self, c) -> Path:
        dfc = self.deficit_keys(c)
        if c.sitmat() is None and dfc.get("dz_no_obs_cm") is None:
            raise SystemExit("no SiTMAT on this machine (sitmat/ empty or SITMAT_PROCESSED missing) and neraca.deficit.dz_no_obs_cm "
                             "is not set; the chain goes on without a deficit")
        d0 = c.first_dem()
        c0 = Ctx(c.s, c.kc, d0)
        surf = c0.surface()
        if surf is None or not (c0.sd("02_delineation") / "subkhg_units.gpkg").is_file():
            raise SystemExit(f"the deficit is set up on the {d0} variant: run its dem_correction and delineation first")
        n, f = c.st["neraca"], c.fname
        cls = c.kc["canals"]["class_field"]
        body = {"name": f.split("_", 1)[1], "khg_id": c.code, "khg": f"${{REPEAT_KHG}}/{f}/00_inputs/khg.gpkg", "dtm": c.t(surf),
                **({"peat_depth": {"path": c.t(c.peat_depth()), "scale": c.kc["peat_depth"]["scale"]}} if c.peat_depth() else {}),
                "canals": {"path": f"${{REPEAT_KHG}}/{f}/00_inputs/canals.gpkg", "class_field": cls,
                           "classes": {"primary": ["Kanal Primer"], "secondary": ["Kanal Sekunder"], "tertiary": ["Kanal Tersier"]}},
                "units": c.t(c0.sd("02_delineation") / "subkhg_units.gpkg"), "inputs_dir": f"${{REPEAT_KHG}}/{f}/03_neraca/inputs",
                "forcing_window": "calibration", "evaporation": "E_era5_mm",
                "forcing_direct": {"cache_dir": f"${{REPEAT_KHG}}/{f}/cache/{c.code}/neraca", "start": n["window"][0], "end": n["window"][1],
                                   "tz_hours": c.kc["khg"].get("tz_hours") or TZ.get(c.kc["khg"].get("province"), 7)},
                **({"stations": {"tma": {"path": c.sitmat()}, "start": n["window"][0], "end": n["window"][1]}} if c.sitmat() else {}),
                **({"deficit": dfc} if dfc else {})}
        what = "SiTMAT stations" if c.sitmat() else f"no SiTMAT, water-table drop assumed: {dfc['dz_no_obs_cm']}"
        return _write(c.site / "neraca.yaml", GEN.format(f=f) + f"# {c.name}: KHG deficit ({what}, ERA5); set up on the {d0} variant's units.\n", body)

    @staticmethod
    def gwm_args(c) -> list[str]:
        """repeat_neraca.run options from neraca.gwm (empty values keep the registry's)."""
        g = c.st["neraca"].get("gwm") or {}
        a = [x for t in (g.get("tiers") or [1]) for x in ("--tier", str(t))]
        a += ["--classes", ",".join(g.get("classes") or ["primary", "secondary", "tertiary"])]
        num = lambda v: ",".join(f"{float(x):g}" for x in (v if isinstance(v, list) else [v]))   # noqa: E731
        if g.get("res_m"):
            a += ["--res", f"{float(g['res_m']):g}"]
        if g.get("drawdown_m"):
            a += ["--drawdown", num(g["drawdown_m"])]
        if g.get("k_multiplier"):
            a += ["--k-multiplier", num(g["k_multiplier"])]
        for key, opt in (("peat_table", "--peat-table"), ("et_stress", "--et-stress"), ("registry", "--registry")):
            if g.get(key):
                a += [opt, str(g[key])]
        return a

    def commands(self, c):
        cfg = str(self.config(c))
        out = c.kf / "03_neraca" / "runs" / "deficit"
        stations = [("main", ["-m", "repeat_neraca.stations", "--config", cfg], HUB)] if c.sitmat() else []
        return stations + [("main", ["-m", "repeat_neraca.run", "--config", cfg, *self.gwm_args(c), "--out", str(out)], HUB)]


class Prioritisation(Step):
    name, per_dem = "prioritisation", True

    def done(self, c):
        return bool(list(c.sd("04_prioritisation").glob("**/unit_prioritas.gpkg")))

    def config(self, c) -> Path:
        surf = c.surface()
        p, f, n = c.st["prioritisation"], c.fname, c.s["national"]
        rasters = {"dtm": c.t(surf)}
        if c.peat_depth():
            rasters["peat_depth"] = c.t(c.peat_depth())
        feg = c.local("feg_protected.gpkg")
        nl_cfg = self.national_layers(c)
        body = {"khg": f"${{REPEAT_KHG}}/{f}/00_inputs/khg.gpkg", "khg_id_field": "khg_id",
                "units": {"mode": "vector", "path": c.t(c.sd("02_delineation") / "subkhg_units.gpkg")}, "years": p["years"],
                "cache_dir": f"${{REPEAT_KHG}}/{f}/cache", "out": c.t(c.sd("04_prioritisation")), "rasters": rasters,
                "params": {"peat_depth_scale": (c.kc.get("peat_depth") or {}).get("scale", 0.01), "ipg_canal_class_field": c.kc["canals"]["class_field"],
                           "ipg_canal_classes": p["ipg_canal_classes"]},
                "vectors": {"canals": f"${{REPEAT_KHG}}/{f}/00_inputs/canals.gpkg", "rivers": f"${{REPEAT_KHG}}/{f}/00_inputs/rivers.gpkg",
                            "blocks": f"${{REPEAT_KHG}}/{f}/00_inputs/blocks.gpkg",
                            "protected": {"path": c.t(feg) if feg else "${REPEAT_DATA}/" + n["protected"]["path"], "field": n["protected"]["field"],
                                          "values": n["protected"]["values"]}},
                "tma": {"path": c.sitmat(), "period": c.st["neraca"]["window"]},
                "sources": {"ndmi": {"res_m": p["ndmi_res_m"]}, "burned": {"enabled": False}, "firms": {"enabled": False}, "deficit": {"enabled": False}},
                "extra_indicators": [c.t(c.sd("03_neraca") / "runs" / "balance" / "neraca_balance_unit.csv")],
                "scoring": {"ranksum_columns": {"u_wb_daily_mean": "p_minus_et_mean_mm"}, "ranksum_weights": {"u_deficit_months": 0}},
                "priority_export": {"neraca_khg": f"${{REPEAT_KHG}}/{f}/03_neraca/runs/deficit/neraca_khg.csv"
                                    if (c.kf / "03_neraca" / "runs" / "deficit" / "neraca_khg.csv").is_file() else None, "design_period_days": None},
                "national_layers": {"config": c.t(nl_cfg)}}
        return _write(c.site / c.dem / "subkhg.yaml", GEN.format(f=f) + f"# {c.name}, DEM {c.dem}: sub-KHG prioritisation (repeat-prioritisation).\n", body)

    def national_layers(self, c) -> Path:
        """The national profile config the national layers read: the shared one, with its data folder set to the KHG's clipped
        copies (00_inputs/national) when they exist."""
        src = Path(c.st["prioritisation"]["national_profile"])
        nat = c.local("national")
        if not nat:
            return src
        cfg = yaml.safe_load(src.read_text(encoding="utf-8"))
        cfg["data"] = c.t(nat)
        peat = cfg.setdefault("peat", {})
        from .localize import NATIONAL_RASTERS
        for k, name in NATIONAL_RASTERS.items():
            peat[k] = c.t(nat / name)
        if cfg.get("tma"):
            cfg["tma"]["path"] = c.sitmat()
        return _write(c.site / "national_layers.yaml", GEN.format(f=c.fname) + f"# {c.name}: the national profile settings of {src.name}, "
                      "reading the KHG's clipped national files (00_inputs/national).\n", cfg)

    def commands(self, c):
        return [("main", ["-m", "repeat_prioritisation.subkhg.run", "--config", str(self.config(c))], c.s.ws / "repeat-prioritisation")]


def _yaml_value(v) -> str:
    """A value of pump.set as khg_run_config.py --set reads it back (YAML flow style, one line)."""
    return yaml.safe_dump(v, default_flow_style=True, allow_unicode=True).strip().removesuffix("...").strip()


def _peat_units(c) -> str | None:
    """Units of the KHG's peat depth raster for repeat-pump, from the merged peat_depth.scale (khg.yaml, then overrides): 0.01 is cm,
    1 is m. repeat-pump cannot tell on its own: it sees only 00_inputs/peat_depth.tif, a window of the source in the source's units,
    and took it as cm, so a raster in metres (scale 1) reached the pump 100 times too shallow. None (no peat raster, or another
    scale): nothing is set and repeat-pump keeps its own choice."""
    if not c.peat_depth():
        return None
    scale = float((c.kc.get("peat_depth") or {}).get("scale", 0.01))
    return "cm" if abs(scale - 0.01) < 1e-9 else ("m" if abs(scale - 1.0) < 1e-9 else None)


class Pump(Step):
    name, per_dem, env = "pump", True, "pump"

    def done(self, c):
        return (c.sd("05_pump") / "report.html").is_file()

    def commands(self, c):
        cfg = c.sd("05_pump") / "run_config.yaml"
        # --overwrite: the step runs only when forced or unfinished, and then the config (and its copy of the preset) must
        # come from the current settings; a kept config would rerun with the defaults of its first run
        gen = ["scripts/khg_run_config.py", str(c.kf), "--dem", c.dem, "--dtm", str(c.surface()), "--overwrite"] + \
              (["--tertiary"] if c.st["pump"].get("tertiary") else []) + \
              [a for u in [_peat_units(c)] if u for a in ("--set", f"inputs.peat_depth.units={u}")] + \
              [a for k, v in sorted((c.st["pump"].get("set") or {}).items()) for a in ("--set", f"{k}={_yaml_value(v)}")]
        run = ["-m", "repeat_pump.cli", "run", "--config", str(cfg), "--accept", "2", "--accept", "6", "--accept", "9"]
        return [("pump", gen, c.s.ws / "repeat-pump"), ("pump", run, c.s.ws / "repeat-pump"),
                ("pump", ["-m", "repeat_pump.cli", "report-html", "--config", str(cfg)], c.s.ws / "repeat-pump")]


class Layouts(Step):
    name, per_dem, env = "layouts", True, "qgis"

    def applies(self, c):
        return super().applies(c) or ("" if c.s["python"].get("qgis") else "python.qgis is not set")

    def done(self, c):
        return bool(list((c.sd("05_pump") / "layouts").glob("layout_*.png")))

    def commands(self, c):
        lo = c.st["pump"]["layouts"]
        return [("qgis", ["scripts/make_layouts.py", "--config", str(c.sd("05_pump") / "run_config.yaml"), "--out", str(c.sd("05_pump") / "layouts"),
                          "--papers", *lo["papers"], "--orient", *lo["orient"], "--pdf"], c.s.ws / "repeat-pump")]


STEPS = {s.name: s for s in (Inputs(), DemInputs(), Icesat2(), LocalInputs(), DemCorrection(), Delineation(), Neraca(), Deficit(), Prioritisation(), Pump(), Layouts())}
