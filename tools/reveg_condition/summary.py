"""Pilot summary: revegetation-area condition per KHG, what still needs planting, and the share inside licences.
    .venv/Scripts/python.exe -W ignore re-peat/tools/reveg_condition/summary.py   (after pilot.py)"""
import json
import numpy as np
import pandas as pd
import geopandas as gpd

WS = "D:/Github/_repeat-project/"
OUT = WS + "_exports/reveg_condition_pilot/"
rows = []
for code in json.load(open(OUT + "pilot_meta.json")):
    f = json.load(open(f"{WS}_exports/atlas_337KHG/build/khg/{code}/facts.json", encoding="utf-8"))
    p = gpd.read_file(f"{OUT}{code}/points.gpkg")
    r = p[p.stratum == "reveg"]
    A, n = r.weight_ha.sum(), len(r)
    lic = r.IZIN_USAHA.fillna("NON KONSESI") != "NON KONSESI"
    def ha(mask):
        s = mask.mean(); se = np.sqrt(s * (1 - s) / n)
        return round(s * A), round(max(s - 1.96 * se, 0) * A), round((s + 1.96 * se) * A)
    plant = r.condition.isin(["A", "B"])
    row = dict(khg=code, name=f["name"], budget_reveg_ha=round(f["revegetation_ha"]), budget_r2_mid_bn=round(f["budget_r2"]["revegetasi"][1], 1),
               burned_in_reveg_ha=round(A), burned_2plus_share=round((r.times_burned >= 2).mean(), 2), in_licence_share=round(lic.mean(), 2))
    for c in "ABCDEF":
        row[f"{c}_ha"] = ha(r.condition == c)[0]
    row["plant_full_ha"], row["plant_full_low"], row["plant_full_high"] = ha(plant)
    row["plant_full_outside_licence_ha"] = ha(plant & ~lic)[0]
    row["enrich_C_ha"] = ha(r.condition == "C")[0]
    row["no_planting_DEF_ha"] = ha(r.condition.isin(["D", "E", "F"]))[0]
    row["plant_full_share"] = round(plant.mean(), 3)
    rows.append(row)
S = pd.DataFrame(rows)
S.to_csv(OUT + "pilot_summary.csv", index=False)
print(S.T.to_string())
