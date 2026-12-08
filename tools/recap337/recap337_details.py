"""Per-KHG details for the recap workbook, beyond the budget: water balance, quantities and counts.

For every KHG with a finished run (categories 1-2), from the run the recap uses (src_path, pump_dem):
  water balance  03_neraca/<dem>/runs/balance/neraca_balance.md (central ET product), neraca_balance_unit.csv (mean monthly
                 balance and deficit months per sub-KHG), neraca_balance_monthly.csv (calendar of the KHG mean, central
                 product: the months whose mean balance is negative);
  deficit 2026   03_neraca/runs/deficit/neraca_khg.csv (mm, m3, stations, window), where SiTMAT stations exist.
From sekat_estimate_place_items.csv: the quantities behind the budget (infill segments, wells, revegetation ha, pumps).
From the national GeoPackage: sub-KHG counts (all, detailed design, per intervention), existing blocks, computed blocks
by type (concrete / wooden).
Writes _data/run337_drive/recap337_details.csv (one row per KHG). Read by recap337_excel.py.
"""
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from _paths import WS  # noqa: E402
import io, os, re, zipfile
import numpy as np, pandas as pd

R = WS + "_data/run337_drive/"
GPKG = WS + "_exports/bpgm_337/RE-PEAT_337KHG_spasial.gpkg"
BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


class Src:
    def __init__(self, path):
        self.p = path.replace("\\", "/")
        if self.p.endswith(".zip"):
            self.z = zipfile.ZipFile(self.p)
            self.names = {n.split("/", 1)[1]: n for n in self.z.namelist() if "/" in n}
        else:
            self.z = None

    def read(self, rel):
        if self.z is not None:
            n = self.names.get(rel)
            return self.z.read(n) if n else None
        f = self.p.rstrip("/") + "/" + rel
        return open(f, "rb").read() if os.path.exists(f) else None


def one(code, path, dem):
    out = {"code": code}
    s = Src(path)
    md = s.read(f"03_neraca/{dem}/runs/balance/neraca_balance.md")
    if md:
        m = re.search(r"central: (\w+)", md.decode("utf-8", "replace"))
        out["et_sumber"] = {"mod16": "MOD16", "wapor": "WaPOR v3"}.get(m.group(1), m.group(1)) if m else None
    u = s.read(f"03_neraca/{dem}/runs/balance/neraca_balance_unit.csv")
    if u:
        u = pd.read_csv(io.BytesIO(u))
        out["neraca_mm_bulan"] = float(u.u_wb_mean.mean())
        out["bulan_defisit_per_tahun"] = float(u.u_deficit_months.mean())
    mo = s.read(f"03_neraca/{dem}/runs/balance/neraca_balance_monthly.csv")
    if mo is not None and out.get("et_sumber"):
        mo = pd.read_csv(io.BytesIO(mo))
        src = {"MOD16": "mod16", "WaPOR v3": "wapor"}.get(out["et_sumber"], out["et_sumber"])
        mo = mo[mo.et_source == src]
        mo["m"] = mo.month.str[5:7].astype(int)
        cal = mo.groupby(["month", "m"]).WB_mm.mean().groupby("m").mean()
        out["bulan_kering"] = ", ".join(BULAN[m - 1] for m in cal.index if cal[m] < 0) or "tidak ada"
    dk = s.read("03_neraca/runs/deficit/neraca_khg.csv")
    if dk:
        dk = pd.read_csv(io.BytesIO(dk))
        if len(dk) and pd.notna(dk.deficit_mm.iloc[0]):
            x = dk.iloc[0]
            out.update({"defisit_2026_mm": float(x.deficit_mm), "defisit_2026_juta_m3": float(x.deficit_m3) / 1e6,
                        "stasiun_sitmat": int(x.n_stations), "periode_defisit": f"{x.period_start} s.d. {x.period_end}"})
    return out


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor
    d = pd.read_pickle(R + "recap337_final.pkl")
    run = d[d.kat_id.astype(str).isin(["1", "2"])]
    with ProcessPoolExecutor(2) as ex:
        rows = list(ex.map(one, run.code, run.src_path.astype(str), run.pump_dem))
    det = pd.DataFrame(rows)
    # budget quantities
    it = pd.read_csv(R + "sekat_estimate_place_items.csv", dtype={"code": str})
    q = it.pivot_table(index="code", columns="item", values="quantity", aggfunc="sum")
    qmap = {"canal_infill_segments": "penimbunan_segmen", "deep_wells": "sumur_bor_unit", "revegetation_ha": "revegetasi_ha",
            "pump_units": "pompa_unit"}
    q = q[[c for c in qmap if c in q]].rename(columns=qmap)
    det = det.merge(q, left_on="code", right_index=True, how="left")
    # counts from the national GeoPackage
    import pyogrio
    sub = pyogrio.read_dataframe(GPKG, layer="sub_khg", read_geometry=False, columns=["khg_code", "desain_rinci", "intervention"])
    cnt = sub.groupby("khg_code").agg(sub_khg=("intervention", "size"),
                                       sub_khg_rinci=("desain_rinci", lambda s: int(s.astype(str).isin(["ya", "True", "1"]).sum())))
    names = {"block": "sub_sekat", "block_water": "sub_sekat_air", "block_wells": "sub_sekat_sumur", "close_canals": "sub_timbun",
             "revegetate_fire": "sub_revegetasi", "maintain": "sub_pantau"}
    iv = sub.pivot_table(index="khg_code", columns="intervention", values="desain_rinci", aggfunc="size", fill_value=0)
    iv = iv.rename(columns=names)[[c for c in names.values() if c in iv.rename(columns=names)]]
    ex_ = pyogrio.read_dataframe(GPKG, layer="sekat_eksisting", read_geometry=False, columns=["khg_code"]).khg_code.value_counts()
    th = pyogrio.read_dataframe(GPKG, layer="sekat_terhitung", read_geometry=False, columns=["khg_code", "sekat_type"])
    beton = th[th.sekat_type.astype(str).str.contains("beton|primary|reinforced", case=False)].khg_code.value_counts()
    allc = pd.DataFrame(index=d.code)
    allc = allc.join(cnt).join(iv)
    allc["sekat_eksisting"] = ex_.reindex(allc.index).fillna(0).astype(int)
    allc["sekat_terhitung_beton"] = beton.reindex(allc.index).fillna(0).astype(int)
    det = allc.reset_index().rename(columns={"index": "code"}).merge(det, on="code", how="left")
    det.to_csv(R + "recap337_details.csv", index=False)
    print(len(det), "rows |", det.et_sumber.value_counts(dropna=False).to_dict(), "| deficit:", int(det.defisit_2026_mm.notna().sum()),
          "| sub-KHG:", int(det.sub_khg.sum()))
